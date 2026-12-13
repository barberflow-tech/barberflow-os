"""SCRUM-115 / HU-16: QA de las metricas del dashboard analitico.

Prueba lo que entrego SUB-16-B (SCRUM-113): GET /api/v1/analytics/dashboard,
desde el punto de vista del administrador que lo abre, con un JWT real. Cubre
los cuatro puntos de la subtarea:

1. Limites de los 30 dias: los dos extremos entran, un segundo por fuera no,
   y el mes de cada cobro se decide con el calendario de Bogota.
2. Sin datos: 200 con la estructura vacia, aunque haya citas sin cobrar o
   cobros fuera del periodo.
3. Empates: servicios (ventas, luego ingresos, luego id) y barberos
   (ingresos, luego servicios, luego id) salen siempre en el mismo orden.
4. Aislamiento entre barberias: cada administrador ve solo sus cobros, sus
   servicios y sus barberos, aunque pida otra barberia por parametro.

El "ahora" del dashboard se fija con `congelar(AHORA)`, que reemplaza solo el
reloj del modulo de metricas; los cobros se registran con
`registrar_pago(ahora=)` en momentos exactos. Las rutas y las claves viven en
CONTRATO.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.barberias.models import Barberia, Membresia
from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.barberos.models import Barbero
from apps.catalogo.models import Servicio
from apps.citas.models import Cita
from apps.finanzas import metricas, services
from apps.finanzas.models import Pago

pytestmark = pytest.mark.django_db

CONTRATO = {
    "dashboard": "/api/v1/analytics/dashboard",
    "claves": {
        "period_days",
        "period",
        "currency",
        "total_income",
        "monthly_income",
        "top_services",
        "most_productive_barber",
        "barbers_productivity",
    },
}

# 10 de diciembre de 2026, 3:00 p. m. en Bogota: el periodo arranca el 10 de
# noviembre a la misma hora.
AHORA = datetime(2026, 12, 10, 15, 0, tzinfo=ZONA_HORARIA_BARBERIA)
INICIO = AHORA - timedelta(days=30)
UN_SEGUNDO = timedelta(seconds=1)


@pytest.fixture(autouse=True)
def limpiar_throttle():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def congelar(monkeypatch):
    """El dashboard calcula con AHORA; el resto del sistema sigue con su reloj."""
    monkeypatch.setattr(metricas, "timezone", SimpleNamespace(now=lambda: AHORA))


def api_jwt(usuario=None):
    api = APIClient()
    if usuario is not None:
        token = AccessToken.for_user(usuario)
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return api


def dashboard(usuario, **parametros):
    return api_jwt(usuario).get(CONTRATO["dashboard"], parametros)


def bogota(mes, dia, hora=10, minuto=0, segundo=0, anio=2026):
    return datetime(anio, mes, dia, hora, minuto, segundo, tzinfo=ZONA_HORARIA_BARBERIA)


@pytest.fixture
def caja(escenario_metricas):
    """`cobrar(cuando, precio, servicio, barbero, negocio)`: un cobro en un momento exacto."""
    e = escenario_metricas

    def cobrar(cuando=None, precio=None, *, servicio=None, barbero=None, negocio=None):
        negocio = negocio or e
        cita = e.crear_cita(
            barberia=negocio.barberia,
            barbero=barbero or negocio.barbero,
            servicio=servicio or negocio.servicio,
        )
        if precio is not None:
            cita.price = Decimal(precio)
            cita.save(update_fields=["price"])
        return services.registrar_pago(
            cita_id=cita.pk,
            barberia=negocio.barberia,
            administrador=negocio.admin,
            metodo=Pago.Metodo.CASH,
            ahora=cuando or AHORA - timedelta(days=1),
        )

    e.cobrar = cobrar
    return e


def total(usuario) -> Decimal:
    return Decimal(dashboard(usuario).json()["total_income"])


# ---------------------------------------------------------------------------
# 1. Limites de los 30 dias
# ---------------------------------------------------------------------------


def test_el_primer_instante_del_periodo_cuenta(caja):
    caja.cobrar(INICIO, "11000")

    assert total(caja.admin) == Decimal("11000")


def test_un_segundo_antes_del_periodo_no_cuenta(caja):
    caja.cobrar(INICIO - UN_SEGUNDO, "11000")

    assert total(caja.admin) == Decimal("0")


def test_el_instante_de_la_consulta_cuenta(caja):
    caja.cobrar(AHORA, "13000")

    assert total(caja.admin) == Decimal("13000")


def test_un_cobro_posterior_a_la_consulta_no_cuenta(caja):
    caja.cobrar(AHORA + UN_SEGUNDO, "13000")

    assert total(caja.admin) == Decimal("0")


@pytest.mark.parametrize(
    "dias_atras,cuenta",
    [(0, True), (1, True), (29, True), (30, True), (31, False), (60, False)],
)
def test_solo_cuentan_los_ultimos_30_dias(caja, dias_atras, cuenta):
    caja.cobrar(AHORA - timedelta(days=dias_atras), "20000")

    assert total(caja.admin) == (Decimal("20000") if cuenta else Decimal("0"))


def test_los_cuatro_bordes_juntos_suman_solo_los_de_adentro(caja):
    caja.cobrar(INICIO - UN_SEGUNDO, "1000")
    caja.cobrar(INICIO, "10000")
    caja.cobrar(AHORA, "20000")
    caja.cobrar(AHORA + UN_SEGUNDO, "300000")

    datos = dashboard(caja.admin).json()

    assert Decimal(datos["total_income"]) == Decimal("30000")
    assert datos["top_services"][0]["count"] == 2
    assert datos["most_productive_barber"]["services_count"] == 2


def test_el_periodo_informado_es_de_30_dias_en_hora_de_bogota(caja):
    datos = dashboard(caja.admin).json()

    assert datos["period_days"] == 30
    assert datos["period"]["timezone"] == "America/Bogota"
    inicio = datetime.fromisoformat(datos["period"]["start"])
    fin = datetime.fromisoformat(datos["period"]["end"])
    assert fin - inicio == timedelta(days=30)
    assert fin == AHORA


def test_la_noche_del_30_de_noviembre_en_bogota_es_noviembre(caja):
    # 11:30 p. m. en Bogota ya es 1 de diciembre en UTC
    caja.cobrar(bogota(11, 30, 23, 30), "40000")
    caja.cobrar(bogota(12, 1, 0, 0), "15000")

    meses = dashboard(caja.admin).json()["monthly_income"]

    assert meses == [
        {"month": "Noviembre 2026", "month_start": "2026-11-01", "total": "40000.00"},
        {"month": "Diciembre 2026", "month_start": "2026-12-01", "total": "15000.00"},
    ]


def test_la_suma_de_los_meses_es_el_total(caja):
    caja.cobrar(bogota(11, 12), "18000")
    caja.cobrar(bogota(11, 28), "22000")
    caja.cobrar(bogota(12, 2), "35000")
    caja.cobrar(bogota(12, 9), "25000")

    datos = dashboard(caja.admin).json()

    suma_meses = sum(Decimal(m["total"]) for m in datos["monthly_income"])
    assert suma_meses == Decimal(datos["total_income"]) == Decimal("100000")
    suma_servicios = sum(Decimal(s["total_amount"]) for s in datos["top_services"])
    suma_barberos = sum(Decimal(b["revenue"]) for b in datos["barbers_productivity"])
    assert suma_servicios == suma_barberos == Decimal("100000")


@pytest.mark.parametrize("dias", ["7", "31", "0", "-30", "treinta"])
def test_un_periodo_distinto_de_30_dias_responde_400(caja, dias):
    assert dashboard(caja.admin, days=dias).status_code == 400


# ---------------------------------------------------------------------------
# 2. Sin datos
# ---------------------------------------------------------------------------

VACIO = {
    "period_days": 30,
    "currency": "COP",
    "total_income": "0.00",
    "monthly_income": [],
    "top_services": [],
    "most_productive_barber": None,
    "barbers_productivity": [],
}


def sin_periodo(respuesta):
    datos = respuesta.json()
    assert set(datos) == CONTRATO["claves"]
    datos.pop("period")
    return datos


def test_barberia_nueva_sin_nada_responde_200_vacio(caja):
    respuesta = dashboard(caja.admin)

    assert respuesta.status_code == 200
    assert sin_periodo(respuesta) == VACIO


@pytest.mark.parametrize(
    "estado",
    [
        Cita.Estado.PENDING,
        Cita.Estado.CONFIRMED,
        Cita.Estado.COMPLETED,
        Cita.Estado.CANCELLED,
        Cita.Estado.NO_SHOW,
    ],
)
def test_citas_sin_cobrar_no_son_ventas(caja, estado):
    caja.crear_cita(estado=estado)

    assert sin_periodo(dashboard(caja.admin)) == VACIO


def test_solo_cobros_viejos_o_futuros_da_la_estructura_vacia(caja):
    caja.cobrar(AHORA - timedelta(days=45), "50000")
    caja.cobrar(AHORA + timedelta(days=1), "50000")

    assert sin_periodo(dashboard(caja.admin)) == VACIO


def test_servicios_y_barberos_sin_cobros_no_aparecen(caja):
    caja.nuevo_servicio("Tinte", "60000")
    caja.nuevo_barbero("Luis")
    caja.cobrar(precio="25000")

    datos = dashboard(caja.admin).json()

    assert [s["service_name"] for s in datos["top_services"]] == ["Corte Clasico"]
    assert [b["barber_name"] for b in datos["barbers_productivity"]] == ["Juan"]


# ---------------------------------------------------------------------------
# 3. Empates
# ---------------------------------------------------------------------------


def nombres_servicios(usuario):
    return [s["service_name"] for s in dashboard(usuario).json()["top_services"]]


def nombres_barberos(usuario):
    return [b["barber_name"] for b in dashboard(usuario).json()["barbers_productivity"]]


def test_servicios_con_las_mismas_ventas_los_desempata_el_ingreso(caja):
    barato = caja.nuevo_servicio("Barato", "10000")
    caro = caja.nuevo_servicio("Caro", "50000")
    for servicio in (barato, barato, caro, caro):
        caja.cobrar(servicio=servicio)

    assert nombres_servicios(caja.admin) == ["Caro", "Barato"]


def test_mas_ventas_gana_aunque_otro_servicio_haya_facturado_mas(caja):
    barato = caja.nuevo_servicio("Barato", "10000")
    caro = caja.nuevo_servicio("Caro", "90000")
    for _ in range(3):
        caja.cobrar(servicio=barato)
    caja.cobrar(servicio=caro)

    assert nombres_servicios(caja.admin) == ["Barato", "Caro"]


def test_empate_total_de_servicios_lo_gana_el_de_menor_id(caja):
    primero = caja.nuevo_servicio("Zeta", "20000")
    segundo = caja.nuevo_servicio("Alfa", "20000")
    # Se cobran en orden inverso para que no gane el primero en cobrarse
    caja.cobrar(servicio=segundo)
    caja.cobrar(servicio=primero)

    assert nombres_servicios(caja.admin) == ["Zeta", "Alfa"]


def test_el_barbero_con_mas_ingresos_gana_aunque_haga_menos_servicios(caja):
    luis = caja.nuevo_barbero("Luis")
    for _ in range(3):
        caja.cobrar(precio="10000", barbero=caja.barbero)
    caja.cobrar(precio="45000", barbero=luis)

    datos = dashboard(caja.admin).json()

    assert datos["most_productive_barber"]["barber_name"] == "Luis"
    assert nombres_barberos(caja.admin) == ["Luis", "Juan"]


def test_barberos_con_los_mismos_ingresos_los_desempata_la_cantidad(caja):
    luis = caja.nuevo_barbero("Luis")
    caja.cobrar(precio="30000", barbero=caja.barbero)
    caja.cobrar(precio="15000", barbero=luis)
    caja.cobrar(precio="15000", barbero=luis)

    datos = dashboard(caja.admin).json()

    assert datos["most_productive_barber"]["barber_name"] == "Luis"
    assert datos["most_productive_barber"]["services_count"] == 2


def test_empate_total_de_barberos_lo_gana_el_de_menor_id(caja):
    luis = caja.nuevo_barbero("Luis")
    caja.cobrar(precio="20000", barbero=luis)
    caja.cobrar(precio="20000", barbero=caja.barbero)

    datos = dashboard(caja.admin).json()

    assert caja.barbero.pk < luis.pk
    assert datos["most_productive_barber"]["barber_id"] == caja.barbero.pk
    assert nombres_barberos(caja.admin) == ["Juan", "Luis"]


def test_el_orden_de_un_empate_no_cambia_entre_consultas(caja):
    for nombre in ("C", "B", "A"):
        caja.cobrar(servicio=caja.nuevo_servicio(nombre, "20000"))

    respuestas = [dashboard(caja.admin).json() for _ in range(3)]

    assert respuestas[0] == respuestas[1] == respuestas[2]


def test_un_barbero_inactivo_sigue_contando_lo_que_ya_cobro(caja):
    luis = caja.nuevo_barbero("Luis")
    caja.cobrar(precio="70000", barbero=luis)
    Barbero.objects.filter(pk=luis.pk).update(is_active=False)

    assert (
        dashboard(caja.admin).json()["most_productive_barber"]["barber_id"] == luis.pk
    )


def test_cambiar_el_precio_del_servicio_no_cambia_lo_ya_cobrado(caja):
    caja.cobrar()
    Servicio.objects.filter(pk=caja.servicio.pk).update(price=Decimal("99000"))

    assert total(caja.admin) == Decimal("25000")


# ---------------------------------------------------------------------------
# 4. Aislamiento entre barberias y permisos
# ---------------------------------------------------------------------------


@pytest.fixture
def dos_negocios(caja, otra_barberia):
    """Nuestra barberia: 2 cortes de 25 000. La otra: 1 corte de 30 000 y uno de 70 000."""
    caja.cobrar()
    caja.cobrar()
    caja.cobrar(negocio=otra_barberia)
    caja.cobrar(precio="70000", negocio=otra_barberia)
    caja.otra = otra_barberia
    return caja


def test_cada_admin_ve_solo_sus_cobros(dos_negocios):
    nuestro = dashboard(dos_negocios.admin).json()
    ajeno = dashboard(dos_negocios.otra.admin).json()

    assert Decimal(nuestro["total_income"]) == Decimal("50000")
    assert Decimal(ajeno["total_income"]) == Decimal("100000")
    assert [s["service_name"] for s in nuestro["top_services"]] == ["Corte Clasico"]
    assert [s["service_name"] for s in ajeno["top_services"]] == ["Corte Otra"]
    assert nuestro["most_productive_barber"]["barber_name"] == "Juan"
    assert ajeno["most_productive_barber"]["barber_name"] == "Pedro"


def test_ningun_id_ajeno_se_filtra_en_la_respuesta(dos_negocios):
    datos = dashboard(dos_negocios.admin).json()

    ids_servicios = {s["service_id"] for s in datos["top_services"]}
    ids_barberos = {b["barber_id"] for b in datos["barbers_productivity"]}
    assert dos_negocios.otra.servicio.pk not in ids_servicios
    assert dos_negocios.otra.barbero.pk not in ids_barberos


@pytest.mark.parametrize("parametro", ["barberia", "barbershop", "barbershop_id"])
def test_pedir_otra_barberia_por_parametro_no_cambia_nada(dos_negocios, parametro):
    pedido = dashboard(
        dos_negocios.admin, **{parametro: dos_negocios.otra.barberia.pk}
    ).json()

    assert Decimal(pedido["total_income"]) == Decimal("50000")


def test_un_pago_con_cita_de_otra_barberia_no_cruza_el_dashboard(dos_negocios):
    # Defensa extra: aunque un pago quedara mal amarrado, no se cuela
    ajeno = Pago.objects.filter(barberia=dos_negocios.otra.barberia).first()
    Pago.objects.filter(pk=ajeno.pk).update(
        barberia=dos_negocios.barberia, receipt_number=9999
    )

    assert total(dos_negocios.admin) == Decimal("50000")


def test_el_mismo_nombre_de_servicio_en_dos_barberias_no_se_mezcla(caja, otra_barberia):
    Servicio.objects.filter(pk=otra_barberia.servicio.pk).update(name="Corte Clasico")
    caja.cobrar()
    caja.cobrar(negocio=otra_barberia)

    datos = dashboard(caja.admin).json()

    assert datos["top_services"] == [
        {
            "service_id": caja.servicio.pk,
            "service_name": "Corte Clasico",
            "count": 1,
            "total_amount": "25000.00",
        }
    ]


def test_visitante_sin_sesion_recibe_401():
    assert api_jwt().get(CONTRATO["dashboard"]).status_code == 401


def test_token_invalido_recibe_401():
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION="Bearer token-que-no-existe")

    assert api.get(CONTRATO["dashboard"]).status_code == 401


def test_cliente_y_barbero_reciben_403(dos_negocios, make_user):
    cuenta_barbero = make_user("barbero", email="juan-scrum115@barberflow.test")
    Membresia.objects.create(user=cuenta_barbero, barberia=dos_negocios.barberia)

    assert dashboard(dos_negocios.cliente).status_code == 403
    assert dashboard(cuenta_barbero).status_code == 403


def test_admin_sin_barberia_recibe_403(caja, make_user):
    huerfano = make_user("admin", email="sin-barberia-115@barberflow.test")

    assert dashboard(huerfano).status_code == 403


def test_admin_de_barberia_inactiva_recibe_403(dos_negocios):
    Barberia.objects.filter(pk=dos_negocios.barberia.pk).update(is_active=False)

    assert dashboard(dos_negocios.admin).status_code == 403
    assert dashboard(dos_negocios.otra.admin).status_code == 200


def test_la_respuesta_no_se_guarda_en_cache(caja):
    respuesta = dashboard(caja.admin)

    assert respuesta.status_code == 200
    assert "no-store" in respuesta["Cache-Control"]
