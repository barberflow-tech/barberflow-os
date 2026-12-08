"""SCRUM-111 / HU-15: QA del cierre de caja y la liquidacion de barberos.

Prueba lo que entrego SUB-15-B (SCRUM-109): GET y POST /api/v1/cash-closings,
desde el punto de vista del administrador que cierra el dia. Cubre los cuatro
puntos de la subtarea:

1. Cifras del reporte: un conjunto de cobros de ejemplo con varios barberos y
   porcentajes da los ingresos y las comisiones que se calculan a mano, y el
   reporte cuadra con el historial del dia (HU-13) y no cambia despues.
2. Doble cierre: repetir, otro administrador o dos cierres al mismo tiempo
   devuelven el mismo cierre y no liquidan dos veces.
3. Cierre sin movimientos: 409 y el dia queda abierto.
4. Permisos: solo el administrador de una barberia activa, y cada barberia
   cierra solo lo suyo.

Los cobros con fecha fija se registran con `registrar_pago(ahora=)`; el cierre
y la consulta van por HTTP con un JWT real, como lo usa el frontend.
Las rutas y los nombres de campos viven en CONTRATO.
"""

import threading
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.barberias.models import Barberia, Membresia
from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.barberos.models import Barbero
from apps.finanzas import services
from apps.finanzas.models import CierreCaja, Comision, EstadoComision, Pago

pytestmark = pytest.mark.django_db

CONTRATO = {
    "cierres": "/api/v1/cash-closings",
    "resumen": "/api/v1/payments/daily-summary",
    "pagos": "/api/v1/payments",
    "saldo_barbero": "/api/v1/barbers/me/balance",
    "sin_movimientos": "cash_day_without_payments",
    "dia_cerrado": "cash_day_closed",
}

FECHA = "2026-11-20"
SIGUIENTE = "2026-11-21"


@pytest.fixture(autouse=True)
def limpiar_throttle():
    cache.clear()
    yield
    cache.clear()


def api_jwt(usuario=None):
    api = APIClient()
    if usuario is not None:
        token = AccessToken.for_user(usuario)
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return api


def hora_bogota(dia=20, hora=10, minuto=0):
    return datetime(2026, 11, dia, hora, minuto, tzinfo=ZONA_HORARIA_BARBERIA)


def hoy():
    return timezone.localdate(timezone=ZONA_HORARIA_BARBERIA).isoformat()


def cerrar(usuario, fecha=FECHA):
    return api_jwt(usuario).post(CONTRATO["cierres"], {"date": fecha}, format="json")


def consultar(usuario, fecha=FECHA):
    return api_jwt(usuario).get(CONTRATO["cierres"], {"date": fecha})


@pytest.fixture
def caja(escenario_cobro, make_user):
    """La barberia del catalogo con dos barberos con cuenta y porcentaje.

    Juan (el de escenario_cobro) cobra 40 %; Pedro cobra 12,5 %.
    """
    e = escenario_cobro
    e.barbero.commission_percent = Decimal("40")
    e.barbero.user = make_user("barbero", email="juan-scrum111@barberflow.test")
    e.barbero.save(update_fields=["commission_percent", "user"])
    Membresia.objects.create(user=e.barbero.user, barberia=e.barberia)

    cuenta_pedro = make_user("barbero", email="pedro-scrum111@barberflow.test")
    Membresia.objects.create(user=cuenta_pedro, barberia=e.barberia)
    e.pedro = Barbero.objects.create(
        barberia=e.barberia,
        name="Pedro",
        user=cuenta_pedro,
        commission_percent=Decimal("12.5"),
    )
    return e


@pytest.fixture
def cobrar(caja):
    """`cobrar(barbero, precio, metodo, cuando, negocio)`: cita cobrada."""

    def _cobrar(barbero=None, precio="25000", metodo="CASH", cuando=None, negocio=None):
        negocio = negocio or caja
        cita = caja.crear_cita(
            barberia=negocio.barberia,
            barbero=barbero or negocio.barbero,
            servicio=negocio.servicio,
        )
        cita.price = Decimal(precio)
        cita.save(update_fields=["price"])
        return services.registrar_pago(
            cita_id=cita.pk,
            barberia=negocio.barberia,
            administrador=negocio.admin,
            metodo=metodo,
            ahora=cuando or hora_bogota(),
        )

    return _cobrar


@pytest.fixture
def dia_de_ejemplo(caja, cobrar):
    """Cinco cobros del 20 de noviembre, calculados a mano.

    Juan (40 %):    25000 efectivo -> 10000; 40000 tarjeta -> 16000
    Pedro (12,5 %): 18500 efectivo -> 2312,5 -> 2313 (mitad hacia arriba)
                    30000 tarjeta  -> 3750; 12000 efectivo -> 1500
    Ingresos: 125500. Comisiones: Juan 26000, Pedro 7563, total 33563.
    """
    cobrar(caja.barbero, "25000", "CASH", hora_bogota(hora=9))
    cobrar(caja.barbero, "40000", "CARD", hora_bogota(hora=11))
    cobrar(caja.pedro, "18500", "CASH", hora_bogota(hora=12))
    cobrar(caja.pedro, "30000", "CARD", hora_bogota(hora=15))
    cobrar(caja.pedro, "12000", "CASH", hora_bogota(hora=18, minuto=59))
    return caja


def por_barbero(datos):
    return {fila["barber_name"]: fila for fila in datos["commissions_by_barber"]}


# ---------------------------------------------------------------------------
# 1. Cifras del reporte
# ---------------------------------------------------------------------------


def test_cifras_del_reporte_coinciden_con_el_calculo_a_mano(dia_de_ejemplo):
    respuesta = cerrar(dia_de_ejemplo.admin)

    assert respuesta.status_code == 200, respuesta.content
    datos = respuesta.json()
    assert datos["date"] == FECHA
    assert datos["barbershop_name"] == dia_de_ejemplo.barberia.name
    assert datos["total_transactions"] == 5
    assert Decimal(datos["total_income"]) == Decimal("125500")
    assert Decimal(datos["total_commissions"]) == Decimal("33563")
    filas = por_barbero(datos)
    assert set(filas) == {"Juan", "Pedro"}
    assert Decimal(filas["Juan"]["amount"]) == Decimal("26000")
    assert Decimal(filas["Pedro"]["amount"]) == Decimal("7563")
    assert filas["Juan"]["barber_id"] == dia_de_ejemplo.barbero.pk
    assert filas["Pedro"]["barber_id"] == dia_de_ejemplo.pedro.pk


def test_las_comisiones_por_barbero_suman_el_total(dia_de_ejemplo):
    datos = cerrar(dia_de_ejemplo.admin).json()

    suma = sum(Decimal(f["amount"]) for f in datos["commissions_by_barber"])
    assert suma == Decimal(datos["total_commissions"])


def test_el_reporte_cuadra_con_el_historial_del_dia(dia_de_ejemplo):
    """Lo que dice el cierre (HU-15) es lo mismo que mostro el historial (HU-13)."""
    historial = api_jwt(dia_de_ejemplo.admin).get(CONTRATO["resumen"], {"date": FECHA})
    cierre = cerrar(dia_de_ejemplo.admin).json()

    resumen = historial.json()["summary"]
    assert Decimal(cierre["total_income"]) == Decimal(resumen["total_amount"])
    assert cierre["total_transactions"] == resumen["total_transactions"]


def test_cerrar_deja_en_cero_el_saldo_de_cada_barbero(dia_de_ejemplo):
    juan = dia_de_ejemplo.barbero.user
    pedro = dia_de_ejemplo.pedro.user
    antes = api_jwt(juan).get(CONTRATO["saldo_barbero"]).json()
    assert Decimal(antes["pending_balance"]) == Decimal("26000")

    cerrar(dia_de_ejemplo.admin)

    for cuenta in (juan, pedro):
        saldo = api_jwt(cuenta).get(CONTRATO["saldo_barbero"])
        assert saldo.status_code == 200
        assert Decimal(saldo.json()["pending_balance"]) == 0
    assert not Comision.objects.filter(status=EstadoComision.PENDING).exists()


def test_solo_entra_el_dia_de_bogota_y_la_barberia_propia(caja, cobrar, otra_barberia):
    del_dia = cobrar(caja.barbero, "25000", "CASH", hora_bogota(hora=19, minuto=30))
    cobrar(caja.barbero, "30000", "CASH", hora_bogota(dia=21, hora=0))
    cobrar(caja.barbero, "50000", "CASH", datetime(2026, 11, 20, 4, 59, tzinfo=UTC))
    cobrar(None, "70000", "CARD", hora_bogota(hora=10), negocio=otra_barberia)

    datos = cerrar(caja.admin).json()

    assert datos["total_transactions"] == 1
    assert Decimal(datos["total_income"]) == del_dia.amount
    assert Pago.objects.filter(cierre__isnull=False).count() == 1
    assert Pago.objects.get(pk=del_dia.pk).cierre_id == datos["id"]


def test_barbero_con_cero_por_ciento_no_suma_comision(caja, cobrar):
    caja.pedro.commission_percent = Decimal("0")
    caja.pedro.save(update_fields=["commission_percent"])
    cobrar(caja.barbero, "25000")
    cobrar(caja.pedro, "30000", cuando=hora_bogota(hora=11))

    datos = cerrar(caja.admin).json()

    assert Decimal(datos["total_income"]) == Decimal("55000")
    assert Decimal(datos["total_commissions"]) == Decimal("10000")
    pedro = por_barbero(datos).get("Pedro")
    assert pedro is None or Decimal(pedro["amount"]) == 0


def test_el_reporte_no_cambia_si_despues_cambian_precios_o_porcentajes(
    dia_de_ejemplo,
):
    original = cerrar(dia_de_ejemplo.admin).json()

    dia_de_ejemplo.barbero.commission_percent = Decimal("90")
    dia_de_ejemplo.barbero.name = "Juan Renombrado"
    dia_de_ejemplo.barbero.save(update_fields=["commission_percent", "name"])
    dia_de_ejemplo.servicio.price = Decimal("99000")
    dia_de_ejemplo.servicio.save(update_fields=["price"])

    despues = consultar(dia_de_ejemplo.admin)
    assert despues.status_code == 200
    assert despues.json() == original


def test_la_hora_del_cierre_viene_en_hora_de_bogota(dia_de_ejemplo):
    datos = cerrar(dia_de_ejemplo.admin).json()

    assert datos["closed_at"].endswith("-05:00")
    assert datos["closed_by_name"]


# ---------------------------------------------------------------------------
# 2. Doble cierre
# ---------------------------------------------------------------------------


def test_cerrar_dos_veces_devuelve_el_mismo_cierre(dia_de_ejemplo):
    primero = cerrar(dia_de_ejemplo.admin)
    segundo = cerrar(dia_de_ejemplo.admin)

    assert primero.status_code == segundo.status_code == 200
    assert primero.json() == segundo.json()
    assert CierreCaja.objects.count() == 1
    assert Comision.objects.filter(status=EstadoComision.SETTLED).count() == 5


def test_otro_admin_de_la_misma_barberia_recibe_el_cierre_ya_hecho(
    dia_de_ejemplo, make_user
):
    otro = make_user("admin", email="caja2-scrum111@barberflow.test")
    Membresia.objects.create(user=otro, barberia=dia_de_ejemplo.barberia)

    primero = cerrar(dia_de_ejemplo.admin).json()
    segundo = cerrar(otro)

    assert segundo.status_code == 200
    assert segundo.json() == primero
    assert CierreCaja.objects.get().administrador_id == dia_de_ejemplo.admin.pk


def test_consultar_antes_y_despues_del_cierre(dia_de_ejemplo):
    assert consultar(dia_de_ejemplo.admin).status_code == 404

    cerrado = cerrar(dia_de_ejemplo.admin).json()
    consultado = consultar(dia_de_ejemplo.admin)

    assert consultado.status_code == 200
    assert consultado.json() == cerrado


def test_no_se_puede_cobrar_en_un_dia_ya_cerrado(caja, cobrar):
    cobrar(caja.barbero, "25000", cuando=timezone.now())
    assert cerrar(caja.admin, hoy()).status_code == 200
    pendiente = caja.crear_cita()

    respuesta = api_jwt(caja.admin).post(
        CONTRATO["pagos"],
        {"appointment": pendiente.pk, "method": "CASH"},
        format="json",
    )

    assert respuesta.status_code == 409
    assert respuesta.json()["code"] == CONTRATO["dia_cerrado"]
    assert consultar(caja.admin, hoy()).json()["total_transactions"] == 1


def test_cerrar_un_dia_no_cierra_el_siguiente(caja, cobrar):
    cobrar(caja.barbero, "25000", cuando=hora_bogota(dia=20))
    del_21 = cobrar(caja.barbero, "30000", cuando=hora_bogota(dia=21))

    cerrar(caja.admin, FECHA)

    assert consultar(caja.admin, SIGUIENTE).status_code == 404
    segundo = cerrar(caja.admin, SIGUIENTE)
    assert segundo.status_code == 200
    assert Decimal(segundo.json()["total_income"]) == del_21.amount
    assert CierreCaja.objects.count() == 2


@pytest.mark.django_db(transaction=True)
def test_dos_cierres_al_mismo_tiempo_liquidan_una_sola_vez(dia_de_ejemplo):
    barrera = threading.Barrier(2)
    respuestas = []

    def cerrar_en_paralelo():
        try:
            barrera.wait(timeout=10)
            respuestas.append(cerrar(dia_de_ejemplo.admin))
        finally:
            connection.close()

    hilos = [threading.Thread(target=cerrar_en_paralelo) for _ in range(2)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(timeout=30)

    assert [r.status_code for r in respuestas] == [200, 200]
    assert respuestas[0].json() == respuestas[1].json()
    assert CierreCaja.objects.count() == 1
    assert Comision.objects.filter(status=EstadoComision.SETTLED).count() == 5
    assert Decimal(respuestas[0].json()["total_commissions"]) == Decimal("33563")


# ---------------------------------------------------------------------------
# 3. Cierre sin movimientos
# ---------------------------------------------------------------------------


def test_dia_sin_cobros_da_409_y_queda_abierto(caja):
    respuesta = cerrar(caja.admin)

    assert respuesta.status_code == 409
    assert respuesta.json()["code"] == CONTRATO["sin_movimientos"]
    assert not CierreCaja.objects.exists()
    assert consultar(caja.admin).status_code == 404


def test_citas_completadas_sin_cobrar_no_son_movimientos(caja):
    caja.crear_cita()
    caja.crear_cita()

    respuesta = cerrar(caja.admin)

    assert respuesta.status_code == 409
    assert respuesta.json()["code"] == CONTRATO["sin_movimientos"]


def test_cobros_de_otra_barberia_no_cuentan_como_movimientos(
    caja, cobrar, otra_barberia
):
    cobrar(None, "70000", cuando=hora_bogota(), negocio=otra_barberia)

    assert cerrar(caja.admin).status_code == 409
    assert not CierreCaja.objects.filter(barberia=caja.barberia).exists()


def test_despues_de_un_409_se_puede_cobrar_y_cerrar(caja, cobrar):
    assert cerrar(caja.admin).status_code == 409

    cobrar(caja.barbero, "25000")
    respuesta = cerrar(caja.admin)

    assert respuesta.status_code == 200
    assert respuesta.json()["total_transactions"] == 1


# ---------------------------------------------------------------------------
# 4. Permisos y validaciones
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("metodo", ["get", "post"])
def test_visitante_sin_sesion_recibe_401(metodo):
    respuesta = getattr(api_jwt(), metodo)(CONTRATO["cierres"], {"date": FECHA})
    assert respuesta.status_code == 401


@pytest.mark.parametrize("metodo", ["get", "post"])
def test_token_invalido_recibe_401(metodo):
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION="Bearer token-que-no-existe")
    assert getattr(api, metodo)(CONTRATO["cierres"], {"date": FECHA}).status_code == 401


@pytest.mark.parametrize("quien", ["cliente", "barbero"])
def test_cliente_y_barbero_no_pueden_cerrar_ni_consultar(dia_de_ejemplo, quien):
    usuario = (
        dia_de_ejemplo.cliente if quien == "cliente" else dia_de_ejemplo.barbero.user
    )

    assert cerrar(usuario).status_code == 403
    assert consultar(usuario).status_code == 403
    assert not CierreCaja.objects.exists()
    assert Comision.objects.filter(status=EstadoComision.PENDING).count() == 5


def test_admin_sin_barberia_recibe_403(dia_de_ejemplo, make_user):
    huerfano = make_user("admin", email="sin-barberia-111@barberflow.test")

    assert cerrar(huerfano).status_code == 403
    assert consultar(huerfano).status_code == 403
    assert not CierreCaja.objects.exists()


def test_admin_de_barberia_inactiva_recibe_403(dia_de_ejemplo):
    Barberia.objects.filter(pk=dia_de_ejemplo.barberia.pk).update(is_active=False)

    assert cerrar(dia_de_ejemplo.admin).status_code == 403
    assert not CierreCaja.objects.exists()


def test_admin_ajeno_cierra_solo_su_barberia(dia_de_ejemplo, cobrar, otra_barberia):
    cobrar(None, "70000", "CARD", hora_bogota(hora=10), negocio=otra_barberia)

    ajeno = cerrar(otra_barberia.admin)

    assert ajeno.status_code == 200
    assert ajeno.json()["barbershop_name"] == otra_barberia.barberia.name
    assert Decimal(ajeno.json()["total_income"]) == Decimal("70000")
    # La barberia del catalogo sigue abierta y con sus comisiones pendientes.
    assert consultar(dia_de_ejemplo.admin).status_code == 404
    assert (
        Comision.objects.filter(
            barberia=dia_de_ejemplo.barberia, status=EstadoComision.PENDING
        ).count()
        == 5
    )


def test_admin_ajeno_no_ve_el_cierre_de_otra_barberia(dia_de_ejemplo, otra_barberia):
    cerrar(dia_de_ejemplo.admin)

    assert consultar(otra_barberia.admin).status_code == 404


@pytest.mark.parametrize("metodo", ["put", "patch", "delete"])
def test_el_cierre_no_se_edita_ni_se_borra_por_la_api(dia_de_ejemplo, metodo):
    original = cerrar(dia_de_ejemplo.admin).json()

    respuesta = getattr(api_jwt(dia_de_ejemplo.admin), metodo)(
        CONTRATO["cierres"],
        {"date": FECHA, "total_income": "1"},
        format="json",
    )

    assert respuesta.status_code == 405
    assert consultar(dia_de_ejemplo.admin).json() == original


def test_no_se_puede_cerrar_manana(caja, cobrar):
    manana = (
        timezone.localdate(timezone=ZONA_HORARIA_BARBERIA) + timedelta(days=1)
    ).isoformat()

    respuesta = cerrar(caja.admin, manana)

    assert respuesta.status_code == 400
    assert "date" in respuesta.json()
    assert not CierreCaja.objects.exists()


@pytest.mark.parametrize("fecha", ["", "hoy", "20-11-2026", "2026-11-31"])
def test_fecha_invalida_recibe_400(caja, fecha):
    assert cerrar(caja.admin, fecha).status_code == 400
    assert consultar(caja.admin, fecha).status_code == 400
