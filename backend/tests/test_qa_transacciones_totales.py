"""SCRUM-103 / HU-13: QA de las transacciones del dia y sus totales.

Prueba lo que entrego SUB-13-A (SCRUM-101): GET /api/v1/payments/daily-summary
y el listado GET /api/v1/payments, desde el punto de vista del administrador
que cuadra la caja. Se enfoca en los cuatro puntos de la subtarea:

1. Totales por metodo: un conjunto de cobros de ejemplo da los totales que se
   calculan a mano, y el resumen es coherente con su propio detalle.
2. Cambio de dia en hora de Colombia: un cobro de las 7 p. m. en adelante ya es
   del dia siguiente en UTC, pero tiene que quedar en el dia de Bogota.
3. Aislamiento entre barberias: ni el detalle ni los totales mezclan negocios.
4. Permisos: solo el administrador de una barberia activa.

Los cobros con fecha fija se registran con el servicio `registrar_pago(ahora=)`
(no hay forma de fijar la hora por HTTP); el flujo completo de cobro y consulta
va por HTTP con un JWT real, como lo usa el frontend.

Las rutas y los nombres de campos viven en CONTRATO.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.barberias.models import Membresia
from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.finanzas import services
from apps.finanzas.models import Pago

pytestmark = pytest.mark.django_db

CONTRATO = {
    "resumen": "/api/v1/payments/daily-summary",
    "pagos": "/api/v1/payments",
    "efectivo": "CASH",
    "tarjeta": "CARD",
    "moneda": "COP",
}

FECHA = "2026-11-20"
DIA = datetime(2026, 11, 20).date()
URLS_CONSULTA = [CONTRATO["resumen"], CONTRATO["pagos"]]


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


def hora_bogota(dia=20, hora=10, minuto=0, segundo=0):
    return datetime(2026, 11, dia, hora, minuto, segundo, tzinfo=ZONA_HORARIA_BARBERIA)


@pytest.fixture
def cobrar(escenario_cobro):
    """`cobrar(metodo, precio, cuando, negocio, admin)`: cita COMPLETED cobrada."""

    def _cobrar(
        metodo=CONTRATO["efectivo"],
        precio="25000.00",
        cuando=None,
        negocio=None,
        admin=None,
    ):
        negocio = negocio or escenario_cobro
        cita = escenario_cobro.crear_cita(
            barberia=negocio.barberia,
            barbero=negocio.barbero,
            servicio=negocio.servicio,
        )
        cita.price = Decimal(precio)
        cita.save(update_fields=["price"])
        return services.registrar_pago(
            cita_id=cita.pk,
            barberia=negocio.barberia,
            administrador=admin or negocio.admin,
            metodo=metodo,
            ahora=cuando or hora_bogota(),
        )

    return _cobrar


def resumen(usuario, fecha=FECHA, **parametros):
    if fecha is not None:
        parametros["date"] = fecha
    return api_jwt(usuario).get(CONTRATO["resumen"], parametros)


def ids(respuesta_json):
    return [fila["id"] for fila in respuesta_json["transactions"]]


# ---------------------------------------------------------------------------
# 1. Totales por metodo
# ---------------------------------------------------------------------------

COBROS_DE_EJEMPLO = [
    ("CASH", "25000.00", 8, 15),
    ("CARD", "40000.00", 9, 30),
    ("CASH", "18000.00", 11, 0),
    ("CARD", "15000.50", 13, 45),
    ("CASH", "32500.00", 16, 20),
    ("CASH", "12000.00", 18, 59),
]


def test_conjunto_de_ejemplo_da_los_totales_esperados(escenario_cobro, cobrar):
    """Dado un conjunto de cobros de ejemplo, los totales coinciden con lo esperado."""
    for metodo, precio, hora, minuto in COBROS_DE_EJEMPLO:
        cobrar(metodo, precio, hora_bogota(hora=hora, minuto=minuto))

    respuesta = resumen(escenario_cobro.admin)

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["date"] == FECHA
    assert datos["currency"] == CONTRATO["moneda"]
    # Calculado a mano: efectivo 25000 + 18000 + 32500 + 12000 = 87500 (4 cobros);
    # tarjeta 40000 + 15000,50 = 55000,50 (2 cobros); total 142500,50 (6 cobros).
    assert datos["summary"] == {
        "total_transactions": 6,
        "total_amount": "142500.50",
        "deposit_total": "0.00",
        "by_method": {
            "CASH": {"count": 4, "total": "87500.00"},
            "CARD": {"count": 2, "total": "55000.50"},
        },
    }


def test_resumen_es_coherente_con_su_propio_detalle(escenario_cobro, cobrar):
    for metodo, precio, hora, minuto in COBROS_DE_EJEMPLO:
        cobrar(metodo, precio, hora_bogota(hora=hora, minuto=minuto))

    datos = resumen(escenario_cobro.admin).json()
    filas = datos["transactions"]
    totales = datos["summary"]

    assert len(filas) == totales["total_transactions"]
    assert sum(Decimal(f["amount"]) for f in filas) == Decimal(totales["total_amount"])
    for metodo, valores in totales["by_method"].items():
        del_metodo = [f for f in filas if f["method"] == metodo]
        assert len(del_metodo) == valores["count"]
        assert sum(Decimal(f["amount"]) for f in del_metodo) == Decimal(
            valores["total"]
        )
    assert sum(v["count"] for v in totales["by_method"].values()) == len(filas)
    assert sum(Decimal(v["total"]) for v in totales["by_method"].values()) == Decimal(
        totales["total_amount"]
    )


def test_cada_fila_trae_metodo_servicio_barbero_y_quien_cobro(escenario_cobro, cobrar):
    pago = cobrar(CONTRATO["tarjeta"], "40000.00")

    (fila,) = resumen(escenario_cobro.admin).json()["transactions"]

    assert fila["id"] == pago.pk
    assert fila["method"] == "CARD"
    assert fila["amount"] == "40000.00"
    assert fila["service_name"] == escenario_cobro.servicio.name
    assert fila["barber_name"] == escenario_cobro.barbero.name
    assert fila["collected_by"] == escenario_cobro.admin.pk
    assert fila["collected_by_name"]


def test_solo_efectivo_deja_la_tarjeta_en_cero(escenario_cobro, cobrar):
    cobrar(CONTRATO["efectivo"], "20000.00")
    cobrar(CONTRATO["efectivo"], "30000.00", hora_bogota(hora=12))

    por_metodo = resumen(escenario_cobro.admin).json()["summary"]["by_method"]

    assert por_metodo["CASH"] == {"count": 2, "total": "50000.00"}
    assert por_metodo["CARD"] == {"count": 0, "total": "0.00"}


def test_cita_completada_sin_cobrar_no_cuenta(escenario_cobro, cobrar):
    cobrar()
    escenario_cobro.crear_cita()  # COMPLETED, pero nadie la cobro

    datos = resumen(escenario_cobro.admin).json()

    assert datos["summary"]["total_transactions"] == 1
    assert datos["summary"]["total_amount"] == "25000.00"


def test_doble_cobro_rechazado_no_cambia_los_totales(escenario_cobro, cobrar):
    pago = cobrar()

    with pytest.raises(services.PagoYaRegistradoError):
        services.registrar_pago(
            cita_id=pago.appointment_id,
            barberia=escenario_cobro.barberia,
            administrador=escenario_cobro.admin,
            metodo=CONTRATO["tarjeta"],
            ahora=hora_bogota(hora=12),
        )

    datos = resumen(escenario_cobro.admin).json()
    assert ids(datos) == [pago.pk]
    assert datos["summary"]["by_method"]["CARD"] == {"count": 0, "total": "0.00"}


def test_dos_administradores_cobran_y_cada_fila_dice_quien(
    escenario_cobro, cobrar, make_user
):
    caja = make_user("admin", email="caja-scrum103@barberflow.test")
    caja.perfil.full_name = "Laura Caja"
    caja.perfil.save(update_fields=["full_name"])
    Membresia.objects.create(user=caja, barberia=escenario_cobro.barberia)

    del_dueno = cobrar(CONTRATO["efectivo"], "25000.00", hora_bogota(hora=9))
    de_caja = cobrar(CONTRATO["tarjeta"], "30000.00", hora_bogota(hora=10), admin=caja)

    # Los dos administradores ven lo mismo: es la caja de la barberia, no la suya.
    vista_dueno = resumen(escenario_cobro.admin).json()
    vista_caja = resumen(caja).json()
    assert vista_dueno == vista_caja
    filas = {fila["id"]: fila for fila in vista_dueno["transactions"]}
    assert filas[de_caja.pk]["collected_by"] == caja.pk
    assert filas[de_caja.pk]["collected_by_name"] == "Laura Caja"
    assert filas[del_dueno.pk]["collected_by"] == escenario_cobro.admin.pk
    assert vista_dueno["summary"]["total_amount"] == "55000.00"


def test_flujo_completo_por_http_cobrar_y_consultar_hoy(escenario_cobro):
    """Cobro real por POST /payments y consulta del dia de hoy, todo con JWT."""
    api = api_jwt(escenario_cobro.admin)
    efectivo = escenario_cobro.crear_cita()
    tarjeta = escenario_cobro.crear_cita()

    r1 = api.post(
        CONTRATO["pagos"],
        {"appointment": efectivo.pk, "method": CONTRATO["efectivo"]},
        format="json",
    )
    r2 = api.post(
        CONTRATO["pagos"],
        {
            "appointment": tarjeta.pk,
            "method": CONTRATO["tarjeta"],
            "reference": "VOUCHER-103",
        },
        format="json",
    )
    assert r1.status_code == 201, r1.content
    assert r2.status_code == 201, r2.content

    hoy = timezone.localdate(timezone=ZONA_HORARIA_BARBERIA).isoformat()
    datos = resumen(escenario_cobro.admin, fecha=None).json()

    assert datos["date"] == hoy
    assert datos["summary"] == {
        "total_transactions": 2,
        "total_amount": "50000.00",
        "deposit_total": "0.00",
        "by_method": {
            "CASH": {"count": 1, "total": "25000.00"},
            "CARD": {"count": 1, "total": "25000.00"},
        },
    }
    assert sorted(ids(datos)) == sorted([r1.json()["id"], r2.json()["id"]])


def test_listado_y_resumen_traen_los_mismos_cobros(escenario_cobro, cobrar):
    for metodo, precio, hora, minuto in COBROS_DE_EJEMPLO:
        cobrar(metodo, precio, hora_bogota(hora=hora, minuto=minuto))
    cobrar(cuando=hora_bogota(dia=21, hora=9))  # otro dia: en ninguno de los dos

    api = api_jwt(escenario_cobro.admin)
    listado = api.get(CONTRATO["pagos"], {"date": FECHA})
    datos = resumen(escenario_cobro.admin).json()

    assert listado.status_code == 200
    assert sorted(f["id"] for f in listado.json()) == sorted(ids(datos))
    assert len(ids(datos)) == len(COBROS_DE_EJEMPLO)


# ---------------------------------------------------------------------------
# 2. Cambio de dia en hora de Colombia (UTC-5, sin horario de verano)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "hora,minuto,segundo",
    [(19, 0, 0), (19, 30, 0), (21, 15, 0), (23, 59, 59)],
    ids=["19:00", "19:30", "21:15", "23:59:59"],
)
def test_cobro_de_la_noche_es_del_dia_de_bogota_no_del_de_utc(
    escenario_cobro, cobrar, hora, minuto, segundo
):
    """Desde las 7 p. m. en Bogota ya es el dia siguiente en UTC."""
    cuando = hora_bogota(hora=hora, minuto=minuto, segundo=segundo)
    assert cuando.astimezone(UTC).date().isoformat() == "2026-11-21"
    pago = cobrar(cuando=cuando)

    del_dia = resumen(escenario_cobro.admin).json()
    siguiente = resumen(escenario_cobro.admin, fecha="2026-11-21").json()

    assert ids(del_dia) == [pago.pk]
    assert del_dia["summary"]["total_amount"] == "25000.00"
    assert ids(siguiente) == []
    assert siguiente["summary"]["total_amount"] == "0.00"


def test_borde_de_medianoche_en_bogota(escenario_cobro, cobrar):
    antes = cobrar(cuando=hora_bogota(dia=20, hora=23, minuto=59, segundo=59))
    despues = cobrar(CONTRATO["tarjeta"], cuando=hora_bogota(dia=21, hora=0))

    dia_20 = resumen(escenario_cobro.admin).json()
    dia_21 = resumen(escenario_cobro.admin, fecha="2026-11-21").json()

    assert ids(dia_20) == [antes.pk]
    assert dia_20["summary"]["by_method"]["CARD"]["count"] == 0
    assert ids(dia_21) == [despues.pk]
    assert dia_21["summary"]["by_method"]["CARD"] == {"count": 1, "total": "25000.00"}


def test_madrugada_utc_no_se_cuela_en_el_dia(escenario_cobro, cobrar):
    """00:00 a 04:59 UTC del dia 20 todavia es el dia 19 en Bogota."""
    del_19 = cobrar(cuando=datetime(2026, 11, 20, 4, 59, tzinfo=UTC))
    del_20 = cobrar(cuando=datetime(2026, 11, 20, 5, 0, tzinfo=UTC))

    assert ids(resumen(escenario_cobro.admin).json()) == [del_20.pk]
    assert ids(resumen(escenario_cobro.admin, fecha="2026-11-19").json()) == [del_19.pk]


@pytest.mark.parametrize("hora", [19, 20, 22, 23])
def test_hoy_por_defecto_en_la_noche_sigue_siendo_el_dia_de_bogota(
    escenario_cobro, cobrar, monkeypatch, hora
):
    """Sin ?date, a las 8 p. m. de Bogota el resumen no salta al dia de UTC."""
    pago = cobrar(cuando=hora_bogota(hora=18))
    ahora = hora_bogota(hora=hora, minuto=30).astimezone(UTC)
    monkeypatch.setattr(timezone, "now", lambda: ahora)

    datos = resumen(escenario_cobro.admin, fecha=None).json()

    assert datos["date"] == FECHA
    assert ids(datos) == [pago.pk]


def test_los_totales_de_dos_dias_seguidos_no_se_mezclan(escenario_cobro, cobrar):
    cobrar(CONTRATO["efectivo"], "10000.00", hora_bogota(dia=20, hora=20))
    cobrar(CONTRATO["tarjeta"], "20000.00", hora_bogota(dia=21, hora=8))
    cobrar(CONTRATO["efectivo"], "30000.00", hora_bogota(dia=21, hora=19, minuto=5))

    dia_20 = resumen(escenario_cobro.admin).json()["summary"]
    dia_21 = resumen(escenario_cobro.admin, fecha="2026-11-21").json()["summary"]

    assert dia_20["total_amount"] == "10000.00"
    assert dia_21["total_amount"] == "50000.00"
    assert dia_21["by_method"]["CASH"] == {"count": 1, "total": "30000.00"}
    assert dia_21["by_method"]["CARD"] == {"count": 1, "total": "20000.00"}


def test_hora_del_detalle_viene_en_hora_de_bogota(escenario_cobro, cobrar):
    cobrar(cuando=hora_bogota(hora=19, minuto=45))

    (fila,) = resumen(escenario_cobro.admin).json()["transactions"]

    assert fila["paid_at"] == "2026-11-20T19:45:00-05:00"


# ---------------------------------------------------------------------------
# 3. Aislamiento entre barberias
# ---------------------------------------------------------------------------


@pytest.fixture
def dos_barberias_con_cobros(escenario_cobro, otra_barberia, cobrar):
    propios = [
        cobrar(CONTRATO["efectivo"], "25000.00", hora_bogota(hora=9)),
        cobrar(CONTRATO["tarjeta"], "40000.00", hora_bogota(hora=10)),
    ]
    ajenos = [
        cobrar(CONTRATO["tarjeta"], "70000.00", hora_bogota(hora=9), otra_barberia),
        cobrar(CONTRATO["efectivo"], "5000.00", hora_bogota(hora=11), otra_barberia),
        cobrar(CONTRATO["efectivo"], "5000.00", hora_bogota(hora=12), otra_barberia),
    ]
    return propios, ajenos


def test_cada_administrador_ve_solo_su_barberia(
    escenario_cobro, otra_barberia, dos_barberias_con_cobros
):
    propios, ajenos = dos_barberias_con_cobros

    mia = resumen(escenario_cobro.admin).json()
    otra = resumen(otra_barberia.admin).json()

    assert sorted(ids(mia)) == sorted(p.pk for p in propios)
    assert mia["summary"] == {
        "total_transactions": 2,
        "total_amount": "65000.00",
        "deposit_total": "0.00",
        "by_method": {
            "CASH": {"count": 1, "total": "25000.00"},
            "CARD": {"count": 1, "total": "40000.00"},
        },
    }
    assert sorted(ids(otra)) == sorted(p.pk for p in ajenos)
    assert otra["summary"] == {
        "total_transactions": 3,
        "total_amount": "80000.00",
        "deposit_total": "0.00",
        "by_method": {
            "CASH": {"count": 2, "total": "10000.00"},
            "CARD": {"count": 1, "total": "70000.00"},
        },
    }


@pytest.mark.parametrize("parametro", ["barberia_id", "barberia", "barbershop"])
def test_pedir_la_barberia_ajena_por_parametro_no_cambia_nada(
    escenario_cobro, otra_barberia, dos_barberias_con_cobros, parametro
):
    propios, _ = dos_barberias_con_cobros

    datos = resumen(
        escenario_cobro.admin, **{parametro: otra_barberia.barberia.pk}
    ).json()

    assert sorted(ids(datos)) == sorted(p.pk for p in propios)
    assert datos["summary"]["total_amount"] == "65000.00"


def test_listado_de_pagos_tambien_esta_aislado(
    escenario_cobro, otra_barberia, dos_barberias_con_cobros
):
    propios, ajenos = dos_barberias_con_cobros

    listado = api_jwt(otra_barberia.admin).get(CONTRATO["pagos"], {"date": FECHA})

    assert listado.status_code == 200
    assert sorted(f["id"] for f in listado.json()) == sorted(p.pk for p in ajenos)


def test_admin_ajeno_no_puede_cobrar_una_cita_de_otra_barberia(
    escenario_cobro, otra_barberia
):
    cita = escenario_cobro.crear_cita()

    respuesta = api_jwt(otra_barberia.admin).post(
        CONTRATO["pagos"],
        {"appointment": cita.pk, "method": CONTRATO["efectivo"]},
        format="json",
    )

    assert respuesta.status_code == 404
    assert not Pago.objects.filter(appointment=cita).exists()
    assert resumen(otra_barberia.admin, fecha=None).json()["transactions"] == []


# ---------------------------------------------------------------------------
# 4. Permisos
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("url", URLS_CONSULTA)
def test_visitante_sin_sesion_recibe_401(url):
    assert api_jwt().get(url, {"date": FECHA}).status_code == 401


@pytest.mark.parametrize("url", URLS_CONSULTA)
def test_token_invalido_recibe_401(url):
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION="Bearer token-que-no-existe")
    assert api.get(url, {"date": FECHA}).status_code == 401


@pytest.mark.parametrize("url", URLS_CONSULTA)
def test_cliente_recibe_403(escenario_cobro, cobrar, url):
    cobrar()
    respuesta = api_jwt(escenario_cobro.cliente).get(url, {"date": FECHA})
    assert respuesta.status_code == 403


@pytest.mark.parametrize("url", URLS_CONSULTA)
def test_barbero_de_la_misma_barberia_recibe_403(
    escenario_cobro, cobrar, make_user, url
):
    cuenta = make_user("barbero", email="barbero-scrum103@barberflow.test")
    Membresia.objects.create(user=cuenta, barberia=escenario_cobro.barberia)
    escenario_cobro.barbero.user = cuenta
    escenario_cobro.barbero.save(update_fields=["user"])
    cobrar()

    assert api_jwt(cuenta).get(url, {"date": FECHA}).status_code == 403


@pytest.mark.parametrize("url", URLS_CONSULTA)
def test_admin_sin_barberia_recibe_403(make_user, url):
    huerfano = make_user("admin", email="sin-barberia@barberflow.test")
    assert api_jwt(huerfano).get(url, {"date": FECHA}).status_code == 403


@pytest.mark.parametrize("url", URLS_CONSULTA)
def test_admin_de_barberia_inactiva_recibe_403(escenario_cobro, url):
    barberia = escenario_cobro.barberia
    barberia.is_active = False
    barberia.save(update_fields=["is_active"])

    respuesta = api_jwt(escenario_cobro.admin).get(url, {"date": FECHA})

    assert respuesta.status_code == 403


@pytest.mark.parametrize("metodo", ["post", "put", "patch", "delete"])
def test_el_resumen_es_solo_lectura(escenario_cobro, cobrar, metodo):
    cobrar()

    respuesta = getattr(api_jwt(escenario_cobro.admin), metodo)(
        CONTRATO["resumen"], {}, format="json"
    )

    assert respuesta.status_code == 405
    assert Pago.objects.count() == 1


@pytest.mark.parametrize(
    "fecha", ["hoy", "20-11-2026", "2026-11-31", "2026/11/20", " 2026-11-20"]
)
def test_fecha_mal_escrita_recibe_400(escenario_cobro, fecha):
    respuesta = resumen(escenario_cobro.admin, fecha=fecha)

    assert respuesta.status_code == 400
    assert "date" in respuesta.json()


def test_fecha_sin_cobros_devuelve_ceros_no_error(escenario_cobro, cobrar):
    cobrar()
    lejana = (DIA - timedelta(days=365)).isoformat()

    datos = resumen(escenario_cobro.admin, fecha=lejana).json()

    assert datos["date"] == lejana
    assert datos["summary"]["total_transactions"] == 0
    assert datos["summary"]["total_amount"] == "0.00"
    assert datos["transactions"] == []
