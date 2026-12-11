"""GET /api/v1/analytics/dashboard: métricas de los últimos 30 días (SCRUM-113).

El contrato lo consume `frontend/src/lib/dashboardApi.ts` (SCRUM-114): sus
claves no cambian y las nuevas (`period`, `total_income`, ids...) solo se suman.
"""

from datetime import datetime, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.finanzas import metricas, services
from apps.finanzas.models import Pago

URL = "/api/v1/analytics/dashboard"
CLAVES = {
    "period_days",
    "period",
    "currency",
    "total_income",
    "monthly_income",
    "top_services",
    "most_productive_barber",
    "barbers_productivity",
}


@pytest.fixture
def consultar(escenario_metricas, api_de):
    api = api_de(escenario_metricas.admin)

    def _consultar(**parametros):
        return api.get(URL, parametros)

    return _consultar


def hace(**tiempo):
    return timezone.now() - timedelta(**tiempo)


def test_un_cobro_en_la_caja_se_refleja_en_el_dashboard(escenario_metricas, api_de):
    e = escenario_metricas
    api = api_de(e.admin)
    cita = e.crear_cita()

    cobro = api.post(
        "/api/v1/payments", {"appointment": cita.pk, "method": "CASH"}, format="json"
    )
    datos = api.get(URL, {"days": 30}).json()

    hoy = timezone.localdate(timezone=ZONA_HORARIA_BARBERIA)
    barbero = {
        "barber_id": e.barbero.pk,
        "barber_name": "Juan",
        "services_count": 1,
        "revenue": "25000.00",
    }
    assert cobro.status_code == 201
    assert datos["total_income"] == "25000.00"
    assert datos["monthly_income"] == [
        {
            "month": metricas.nombre_del_mes(hoy),
            "month_start": hoy.replace(day=1).isoformat(),
            "total": "25000.00",
        }
    ]
    assert datos["top_services"] == [
        {
            "service_id": e.servicio.pk,
            "service_name": "Corte Clasico",
            "count": 1,
            "total_amount": "25000.00",
        }
    ]
    assert datos["most_productive_barber"] == barbero
    assert datos["barbers_productivity"] == [barbero]


def test_la_respuesta_trae_las_claves_del_contrato_y_el_periodo(
    escenario_metricas, consultar
):
    escenario_metricas.cobrar_en(hace(days=1))

    datos = consultar().json()
    inicio = datetime.fromisoformat(datos["period"]["start"])
    fin = datetime.fromisoformat(datos["period"]["end"])

    assert set(datos) == CLAVES
    assert datos["period_days"] == 30
    assert datos["currency"] == "COP"
    assert datos["period"]["timezone"] == "America/Bogota"
    assert fin - inicio == timedelta(days=30)
    assert set(datos["monthly_income"][0]) == {"month", "month_start", "total"}


def test_la_respuesta_no_expone_datos_del_cliente_ni_de_la_tarjeta(
    escenario_metricas, consultar
):
    e = escenario_metricas
    cita = e.crear_cita()
    services.registrar_pago(
        cita_id=cita.pk,
        barberia=e.barberia,
        administrador=e.admin,
        metodo=Pago.Metodo.CARD,
        referencia="VOUCHER-123",
        ahora=hace(days=1),
    )

    contenido = consultar().content.decode()

    assert "VOUCHER-123" not in contenido
    assert e.cliente.email not in contenido
    assert "client" not in contenido


def test_la_respuesta_no_se_guarda_en_cache(consultar):
    assert consultar()["Cache-Control"] == "no-store"


# DRF trata `?days=` vacío como ausente: también toma los 30 días.
@pytest.mark.parametrize("parametros", [{}, {"days": "30"}, {"days": ""}])
def test_sin_days_o_con_30_responde_200(consultar, parametros):
    assert consultar(**parametros).status_code == 200


@pytest.mark.parametrize("dias", ["7", "365", "-1", "abc", "30.5"])
def test_un_periodo_distinto_de_30_dias_responde_400(consultar, dias):
    respuesta = consultar(days=dias)

    assert respuesta.status_code == 400
    assert "days" in respuesta.json()


def test_sin_cobros_responde_200_con_la_estructura_vacia(consultar):
    datos = consultar().json()
    datos.pop("period")

    assert datos == {
        "period_days": 30,
        "currency": "COP",
        "total_income": "0.00",
        "monthly_income": [],
        "top_services": [],
        "most_productive_barber": None,
        "barbers_productivity": [],
    }


def test_un_administrador_sin_barberia_recibe_403(make_user, api_de):
    sin_barberia = make_user("admin", email="admin-sin-barberia@barberflow.test")

    assert api_de(sin_barberia).get(URL).status_code == 403


def test_pedir_otra_barberia_por_parametro_no_cambia_los_datos(
    escenario_metricas, otra_barberia, consultar
):
    e = escenario_metricas
    ajena = e.crear_cita(
        barberia=otra_barberia.barberia,
        barbero=otra_barberia.barbero,
        servicio=otra_barberia.servicio,
    )
    services.registrar_pago(
        cita_id=ajena.pk,
        barberia=otra_barberia.barberia,
        administrador=otra_barberia.admin,
        metodo=Pago.Metodo.CASH,
        ahora=hace(days=1),
    )
    e.cobrar_en(hace(days=1))

    datos = consultar(barberia=otra_barberia.barberia.pk).json()

    assert datos["total_income"] == "25000.00"
    assert [fila["service_name"] for fila in datos["top_services"]] == ["Corte Clasico"]


@pytest.mark.parametrize("metodo", ["post", "put", "patch", "delete"])
def test_solo_se_permite_consultar(escenario_metricas, api_de, metodo):
    api = api_de(escenario_metricas.admin)

    assert getattr(api, metodo)(URL).status_code == 405


def cobrar_varias_veces(e, veces, **cita):
    for _ in range(veces):
        e.cobrar_en(hace(days=1), **cita)


def test_tres_cobros_de_50_30_y_20_mil_suman_100_mil(escenario_metricas, consultar):
    e = escenario_metricas
    for nombre, precio in (("A", "50000"), ("B", "30000"), ("C", "20000")):
        e.cobrar_en(hace(days=1), servicio=e.nuevo_servicio(nombre, precio))

    assert consultar().json()["total_income"] == "100000.00"


def test_el_servicio_con_cinco_ventas_va_primero(escenario_metricas, consultar):
    e = escenario_metricas
    for nombre, ventas in (("C", 1), ("B", 3), ("A", 5)):
        cobrar_varias_veces(e, ventas, servicio=e.nuevo_servicio(nombre))

    servicios = consultar().json()["top_services"]

    assert [(fila["service_name"], fila["count"]) for fila in servicios] == [
        ("A", 5),
        ("B", 3),
        ("C", 1),
    ]


def test_el_barbero_con_ocho_servicios_pagados_es_el_mas_productivo(
    escenario_metricas, consultar
):
    e = escenario_metricas
    cobrar_varias_veces(e, 5, barbero=e.nuevo_barbero("Barbero B"))
    cobrar_varias_veces(e, 8, barbero=e.nuevo_barbero("Barbero A"))

    mejor = consultar().json()["most_productive_barber"]

    assert (mejor["barber_name"], mejor["services_count"]) == ("Barbero A", 8)
    assert mejor["revenue"] == "200000.00"


def test_consultar_el_dashboard_solo_lee_y_no_modifica_los_pagos(
    escenario_metricas, consultar
):
    e = escenario_metricas
    e.cobrar_en(hace(days=1))
    antes = list(Pago.objects.values())

    with CaptureQueriesContext(connection) as consultas:
        respuesta = consultar()

    assert respuesta.status_code == 200
    assert list(Pago.objects.values()) == antes
    assert all(
        consulta["sql"].lstrip().upper().startswith("SELECT")
        for consulta in consultas.captured_queries
    )
