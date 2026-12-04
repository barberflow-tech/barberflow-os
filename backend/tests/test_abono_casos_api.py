"""Casos de aceptacion del abono SmartGuard por la API (HU-20 / SCRUM-92).

Recorren con APIClient los nueve casos de la Etapa 5: quien paga abono, el pago,
la expiracion, la configuracion y el registro manual. Los puntajes salen de
historiales reales: una inasistencia suma 25 y una cancelacion tardia, 15.
"""

from datetime import time, timedelta
from decimal import Decimal

import pytest
from django.conf import settings as ajustes
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient

from apps.barberos.models import HorarioBarbero
from apps.catalogo.models import Servicio
from apps.citas.models import Cita
from apps.pagos.models import Abono
from apps.pagos.services_abono import expirar_abonos
from apps.puntajes.services import recalcular_puntaje_cliente

pytestmark = pytest.mark.django_db

CITAS = "/api/v1/appointments"
DISPONIBILIDAD = "/api/v1/availability/"
WEBHOOK = "/api/v1/deposits/webhook"
VISITANTE = {"contact_name": "Pedro Gomez", "contact_phone": "3001234567"}


@pytest.fixture
def e(escenario_abono):
    return escenario_abono


@pytest.fixture
def servicio(e):
    """El servicio de 50.000 del ejemplo de la HU."""
    return Servicio.objects.create(
        barberia=e.barberia,
        name="Corte premium",
        price=Decimal("50000"),
        duration_minutes=30,
    )


def con_puntaje_40(e, cliente):
    """Una inasistencia (25) y una cancelacion tardia (15) recientes."""
    e.con_riesgo(cliente, cancelaciones=1)
    inicio = timezone.now() - timedelta(days=5)
    Cita.objects.create(
        barberia=e.barberia,
        client=cliente,
        barber=e.barbero,
        service=e.servicio,
        start_at=inicio,
        end_at=inicio + timedelta(minutes=30),
        price=e.servicio.price,
        status=Cita.Estado.NO_SHOW,
    )
    assert recalcular_puntaje_cliente(cliente.pk)[0].valor == 40
    return cliente


def puntaje_de(cliente) -> int:
    return recalcular_puntaje_cliente(cliente.pk)[0].valor


def reservar(api_de, e, servicio, usuario=None, inicio=None, **contacto):
    cuerpo = {
        "barber": e.barbero.pk,
        "service": servicio.pk,
        "start_at": (inicio or e.inicio(2, 10)).isoformat(),
        **contacto,
    }
    return api_de(usuario).post(CITAS, cuerpo, format="json")


def reservar_con_abono(api_de, e, servicio, inicio=None):
    """Reserva de un cliente con puntaje 40: devuelve (cliente, respuesta)."""
    cliente = con_puntaje_40(e, e.cliente)
    return cliente, reservar(api_de, e, servicio, cliente, inicio)


def pagar(referencia: str, estado: str = "APPROVED"):
    return APIClient().post(
        WEBHOOK,
        {"reference": referencia, "status": estado},
        format="json",
        HTTP_X_WEBHOOK_TOKEN=ajustes.PASARELA_WEBHOOK_TOKEN,
    )


def vencer_retencion() -> int:
    """Corre la expiracion 16 minutos despues de la reserva."""
    return expirar_abonos(ahora=timezone.now() + timedelta(minutes=16))


def abrir_agenda(e, inicio) -> None:
    HorarioBarbero.objects.create(
        barbero=e.barbero,
        weekday=inicio.weekday(),
        open_time=time(9),
        close_time=time(17),
    )


def franja_libre(api_de, e, inicio) -> bool:
    respuesta = api_de().get(
        DISPONIBILIDAD,
        {
            "barber": e.barbero.pk,
            "date": inicio.date().isoformat(),
            "slot_duration": 30,
        },
    )
    franjas = respuesta.json()["available_slots"]
    return inicio in [parse_datetime(f["start_at"]) for f in franjas]


def comprobar_sin_abono(respuesta) -> None:
    assert respuesta.status_code == 201, respuesta.content
    datos = respuesta.json()
    assert datos["status"] == "CONFIRMED"
    assert datos["deposit_required"] is False
    assert datos["deposit"] is None
    assert not Abono.objects.exists()


# --- Casos 1 a 4: quien paga abono y quien no -------------------------------


def test_caso_1_puntaje_40_y_servicio_de_50000_exige_abono_de_25000(
    e, api_de, servicio
):
    _, respuesta = reservar_con_abono(api_de, e, servicio)

    datos = respuesta.json()
    assert respuesta.status_code == 201, respuesta.content
    assert datos["status"] == "AWAITING_DEPOSIT"
    assert datos["deposit_required"] is True
    assert datos["deposit"]["risk_score"] == 40
    assert Decimal(str(datos["deposit"]["amount"])) == Decimal("25000")


def test_caso_2_puntaje_30_no_exige_abono(e, api_de, servicio):
    cliente = e.con_riesgo(cancelaciones=2)
    assert puntaje_de(cliente) == 30

    comprobar_sin_abono(reservar(api_de, e, servicio, cliente))


def test_caso_3_cliente_nuevo_sin_puntaje_no_exige_abono(e, api_de, servicio):
    nuevo = e.nuevo_cliente("nuevo")

    comprobar_sin_abono(reservar(api_de, e, servicio, nuevo))


def test_caso_4_visitante_sin_cuenta_no_exige_abono(e, api_de, servicio):
    comprobar_sin_abono(reservar(api_de, e, servicio, **VISITANTE))


# --- Caso 5: pago exitoso ---------------------------------------------------


def test_caso_5_el_pago_exitoso_confirma_la_reserva(e, api_de, servicio):
    _, reserva = reservar_con_abono(api_de, e, servicio)
    referencia = reserva.json()["deposit"]["reference"]

    respuesta = pagar(referencia)

    assert respuesta.status_code == 200
    cita = Cita.objects.get(pk=reserva.json()["id"])
    assert cita.status == Cita.Estado.CONFIRMED


# --- Casos 6 y 7: no paga dentro de los 15 minutos --------------------------


def test_caso_6_antes_de_15_minutos_la_franja_sigue_retenida(e, api_de, servicio):
    inicio = e.inicio(2, 10)
    abrir_agenda(e, inicio)
    reservar_con_abono(api_de, e, servicio, inicio)

    expirar_abonos(ahora=timezone.now() + timedelta(minutes=14))

    assert not franja_libre(api_de, e, inicio)
    assert reservar(api_de, e, servicio, inicio=inicio, **VISITANTE).status_code == 409


def test_caso_6_sin_pago_a_los_15_minutos_la_reserva_se_cancela(e, api_de, servicio):
    _, reserva = reservar_con_abono(api_de, e, servicio)

    assert vencer_retencion() == 1

    cita = Cita.objects.get(pk=reserva.json()["id"])
    assert cita.status == Cita.Estado.CANCELLED


def test_caso_6_sin_pago_la_disponibilidad_se_libera(e, api_de, servicio):
    inicio = e.inicio(2, 10)
    abrir_agenda(e, inicio)
    reservar_con_abono(api_de, e, servicio, inicio)
    assert not franja_libre(api_de, e, inicio)

    vencer_retencion()

    assert franja_libre(api_de, e, inicio)
    nueva = reservar(api_de, e, servicio, inicio=inicio, **VISITANTE)
    assert nueva.status_code == 201


def test_caso_7_la_cancelacion_automatica_no_es_tardia(e, api_de, servicio):
    _, reserva = reservar_con_abono(api_de, e, servicio)

    vencer_retencion()

    cita = Cita.objects.get(pk=reserva.json()["id"])
    assert cita.late_cancellation is False
    assert cita.cancelled_at is not None


def test_caso_7_la_cancelacion_automatica_no_cambia_el_puntaje(e, api_de, servicio):
    cliente, _ = reservar_con_abono(api_de, e, servicio)

    vencer_retencion()

    assert puntaje_de(cliente) == 40


# --- Caso 8: configuracion --------------------------------------------------


def test_caso_8_el_umbral_es_configurable(e, api_de, servicio, settings):
    settings.SMARTGUARD_UMBRAL_RIESGO = 50
    cliente = con_puntaje_40(e, e.cliente)

    comprobar_sin_abono(reservar(api_de, e, servicio, cliente))


def test_caso_8_el_porcentaje_es_configurable(e, api_de, servicio, settings):
    settings.SMARTGUARD_PORCENTAJE_ABONO = Decimal("30")

    _, respuesta = reservar_con_abono(api_de, e, servicio)

    assert Decimal(str(respuesta.json()["deposit"]["amount"])) == Decimal("15000")


def test_caso_8_la_expiracion_es_configurable(e, api_de, servicio, settings):
    settings.SMARTGUARD_MINUTOS_RETENCION = 5
    antes = timezone.now()

    _, respuesta = reservar_con_abono(api_de, e, servicio)

    vence = parse_datetime(respuesta.json()["deposit"]["expires_at"])
    assert (
        antes + timedelta(minutes=5) <= vence <= timezone.now() + timedelta(minutes=5)
    )


def test_caso_8_un_porcentaje_invalido_no_cobra_a_ciegas(e, api_de, servicio, settings):
    settings.SMARTGUARD_PORCENTAJE_ABONO = Decimal("0")
    cliente = con_puntaje_40(e, e.cliente)

    with pytest.raises(ImproperlyConfigured):
        reservar(api_de, e, servicio, cliente)

    assert not Cita.objects.filter(status=Cita.Estado.AWAITING_DEPOSIT).exists()


# --- Caso 9: registro manual ------------------------------------------------


def test_caso_9_el_registro_manual_confirma_la_reserva(e, api_de, servicio):
    _, reserva = reservar_con_abono(api_de, e, servicio)
    referencia = reserva.json()["deposit"]["reference"]

    respuesta = api_de(e.admin).post(f"/api/v1/deposits/{referencia}/register")

    assert respuesta.status_code == 200, respuesta.content
    assert respuesta.json()["source"] == "MANUAL"
    cita = Cita.objects.get(pk=reserva.json()["id"])
    assert cita.status == Cita.Estado.CONFIRMED
