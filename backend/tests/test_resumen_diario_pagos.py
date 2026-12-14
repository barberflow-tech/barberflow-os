"""Historial de cobros de la barbería (HU-13 / SCRUM-101)."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.finanzas import services
from apps.finanzas.models import Pago
from apps.finanzas.serializers import ResumenDiarioQuerySerializer

URL = "/api/v1/payments/daily-summary"
FECHA = "2026-12-05"


def test_serializer_acepta_fecha_iso_y_permite_omitirla():
    con_fecha = ResumenDiarioQuerySerializer(data={"date": FECHA})
    sin_fecha = ResumenDiarioQuerySerializer(data={})

    assert con_fecha.is_valid()
    assert con_fecha.validated_data == {"date": date(2026, 12, 5)}
    assert sin_fecha.is_valid()
    assert sin_fecha.validated_data == {}


def hora_local(dia=5, hora=10, minuto=0):
    return datetime(2026, 12, dia, hora, minuto, tzinfo=ZONA_HORARIA_BARBERIA)


@pytest.fixture
def cobrar(escenario_cobro):
    def _cobrar(metodo=Pago.Metodo.CASH, importe="25000.00", cuando=None, negocio=None):
        negocio = negocio or escenario_cobro
        cita = escenario_cobro.crear_cita(
            barberia=negocio.barberia,
            barbero=negocio.barbero,
            servicio=negocio.servicio,
        )
        cita.price = Decimal(importe)
        cita.save(update_fields=["price"])
        return services.registrar_pago(
            cita_id=cita.pk,
            barberia=negocio.barberia,
            administrador=negocio.admin,
            metodo=metodo,
            ahora=cuando or hora_local(),
        )

    return _cobrar


@pytest.fixture
def consultar(escenario_cobro, api_de):
    api = api_de(escenario_cobro.admin)

    def _consultar(fecha=FECHA, **parametros):
        if fecha is not None:
            parametros["date"] = fecha
        return api.get(URL, parametros)

    return _consultar


def test_efectivo_y_tarjeta_con_precision_decimal_y_orden_estable(cobrar, consultar):
    efectivo = cobrar(importe="25000.10")
    tarjeta = cobrar(Pago.Metodo.CARD, "40000.20")
    mas_reciente = cobrar(importe="30000.30", cuando=hora_local(hora=11))

    respuesta = consultar()

    assert respuesta.status_code == 200
    resultado = respuesta.json()
    assert resultado["date"] == FECHA
    assert resultado["currency"] == "COP"
    assert resultado["summary"] == {
        "total_transactions": 3,
        "total_amount": "95000.60",
        "deposit_total": "0.00",
        "by_method": {
            "CASH": {"count": 2, "total": "55000.40"},
            "CARD": {"count": 1, "total": "40000.20"},
        },
    }
    assert [fila["id"] for fila in resultado["transactions"]] == [
        mas_reciente.pk,
        tarjeta.pk,
        efectivo.pk,
    ]
    fila = resultado["transactions"][1]
    assert fila["amount"] == "40000.20"
    assert fila["paid_at"] == "2026-12-05T10:00:00-05:00"
    assert fila["receipt_code"] == "R-000002"
    assert fila["method"] == "CARD"
    assert fila["method_label"] == "Tarjeta"


def test_dia_sin_cobros(consultar):
    respuesta = consultar()

    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "date": FECHA,
        "currency": "COP",
        "summary": {
            "total_transactions": 0,
            "total_amount": "0.00",
            "deposit_total": "0.00",
            "by_method": {
                "CASH": {"count": 0, "total": "0.00"},
                "CARD": {"count": 0, "total": "0.00"},
            },
        },
        "transactions": [],
    }


def test_barberia_ajena_no_aparece_en_detalle_ni_totales(
    cobrar, consultar, otra_barberia
):
    propio = cobrar()
    cobrar(Pago.Metodo.CARD, negocio=otra_barberia)

    respuesta = consultar(barberia_id=otra_barberia.barberia.pk)

    assert respuesta.status_code == 200
    resultado = respuesta.json()
    assert [fila["id"] for fila in resultado["transactions"]] == [propio.pk]
    assert resultado["summary"]["total_amount"] == "25000.00"
    assert resultado["summary"]["total_transactions"] == 1
    assert resultado["summary"]["by_method"]["CARD"] == {"count": 0, "total": "0.00"}


@pytest.mark.parametrize("rol", ["barbero", "cliente", "admin"])
def test_usuario_sin_acceso_recibe_403(api_de, make_user, rol):
    assert api_de(make_user(rol)).get(URL).status_code == 403


def test_admin_de_barberia_inactiva_recibe_403(escenario_cobro, consultar):
    barberia = escenario_cobro.barberia
    barberia.is_active = False
    barberia.save(update_fields=["is_active"])

    assert consultar().status_code == 403


def test_visitante_recibe_401(api_de):
    assert api_de().get(URL).status_code == 401


def test_hoy_se_calcula_en_bogota(cobrar, consultar, monkeypatch):
    pago = cobrar(cuando=hora_local(hora=23, minuto=59))
    cobrar(cuando=hora_local(dia=6, hora=0))
    ahora_utc = pago.paid_at.astimezone(UTC)
    monkeypatch.setattr(timezone, "now", lambda: ahora_utc)

    respuesta = consultar(fecha=None)

    assert respuesta.status_code == 200
    assert respuesta.json()["date"] == FECHA
    assert [fila["id"] for fila in respuesta.json()["transactions"]] == [pago.pk]


def test_intervalo_del_dia_incluye_inicio_y_excluye_fin(cobrar, consultar):
    cobrar(cuando=hora_local(4, 23, 59))
    inicio = cobrar(cuando=hora_local(5, 0))
    noche = cobrar(cuando=hora_local(5, 23, 59))
    dia_siguiente = cobrar(cuando=hora_local(6, 0))

    resultado = consultar().json()
    siguiente = consultar(fecha="2026-12-06").json()

    assert [fila["id"] for fila in resultado["transactions"]] == [noche.pk, inicio.pk]
    assert resultado["summary"]["total_amount"] == "50000.00"
    assert [fila["id"] for fila in siguiente["transactions"]] == [dia_siguiente.pk]
    assert siguiente["summary"]["total_amount"] == "25000.00"


@pytest.mark.parametrize(
    "fecha",
    ["", "2026-2-01", "2026-02-30", "05/12/2026", "2026-12-05T00:00:00", "9999-12-31"],
)
def test_fecha_invalida_recibe_400(consultar, fecha):
    respuesta = consultar(fecha=fecha)

    assert respuesta.status_code == 400
    assert "date" in respuesta.json()


def test_cobrador_del_pago_y_nombres_historicos(
    escenario_cobro, cobrar, consultar, make_user
):
    pago = cobrar()
    cobrador = make_user("admin", email="caja@barberflow.test")
    cobrador.perfil.full_name = "Andrea Caja"
    cobrador.perfil.save(update_fields=["full_name"])
    Pago.objects.filter(pk=pago.pk).update(collected_by=cobrador)
    escenario_cobro.servicio.name = "Servicio actualizado"
    escenario_cobro.servicio.save(update_fields=["name"])
    escenario_cobro.barbero.name = "Barbero actualizado"
    escenario_cobro.barbero.save(update_fields=["name"])

    (fila,) = consultar().json()["transactions"]

    assert fila["service_name"] == "Corte Clasico"
    assert fila["barber_name"] == "Juan"
    assert fila["collected_by"] == cobrador.pk
    assert fila["collected_by_name"] == "Andrea Caja"


def test_el_detalle_no_agrega_consultas_por_pago(
    escenario_cobro, cobrar, consultar, django_assert_num_queries
):
    cobrar()
    cobrar(Pago.Metodo.CARD)

    with django_assert_num_queries(2):
        respuesta = consultar()

    for fila in respuesta.json()["transactions"]:
        assert fila["collected_by_name"] == escenario_cobro.admin.email


def test_totales_incluyen_un_metodo_historico_fuera_del_catalogo(cobrar, consultar):
    pago = cobrar()
    Pago.objects.filter(pk=pago.pk).update(method="OTRO")

    resultado = consultar().json()

    assert resultado["summary"]["total_amount"] == "25000.00"
    assert resultado["summary"]["by_method"]["OTRO"] == {
        "count": 1,
        "total": "25000.00",
    }
