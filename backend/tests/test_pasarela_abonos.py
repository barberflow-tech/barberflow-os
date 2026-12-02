"""SCRUM-93: resultados del simulador y disponibilidad de la cita retenida."""

from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from django.utils.module_loading import import_string
from rest_framework.test import APIClient

from apps.barberos.models import HorarioBarbero
from apps.citas.models import Cita
from apps.citas.services import ZONA_HORARIA_BARBERIA, obtener_slots_libres

pytestmark = pytest.mark.django_db
WEBHOOK = "/api/v1/deposits/webhook"
TOKEN = "token-ficticio-scrum93"


@pytest.fixture(autouse=True)
def configurar_simulador(settings):
    settings.PASARELA_WEBHOOK_TOKEN = TOKEN


def notificar(referencia, estado, *, token=TOKEN):
    return APIClient().post(
        WEBHOOK,
        {"reference": referencia, "status": estado},
        format="json",
        HTTP_X_WEBHOOK_TOKEN=token,
    )


@pytest.fixture
def reserva(escenario_cobro):
    e = escenario_cobro
    dia = timezone.localdate(timezone=ZONA_HORARIA_BARBERIA) + timedelta(days=3)
    inicio = datetime.combine(dia, time(10), tzinfo=ZONA_HORARIA_BARBERIA)
    HorarioBarbero.objects.create(
        barbero=e.barbero,
        weekday=dia.weekday(),
        open_time=time(9),
        close_time=time(17),
    )
    cita = Cita.objects.create(
        barberia=e.barberia,
        barber=e.barbero,
        service=e.servicio,
        client=e.cliente,
        price=e.servicio.price,
        start_at=inicio,
        end_at=inicio + timedelta(minutes=30),
    )
    crear_abono = import_string("apps.pagos.services_abono.crear_abono")
    abono = crear_abono(
        cita_id=cita.pk,
        barberia_id=e.barberia.pk,
        monto=Decimal("12500.00"),
        expira_en=timezone.now() + timedelta(minutes=15),
    )
    cita.refresh_from_db()
    return cita, abono


def franja_libre(cita):
    slots = obtener_slots_libres(
        barbero=cita.barber,
        fecha=cita.start_at.astimezone(ZONA_HORARIA_BARBERIA).date(),
        duracion_minutos=30,
    )
    return any(slot["start_at"] == cita.start_at for slot in slots)


@pytest.mark.parametrize("token", ["", "incorrecto"])
def test_webhook_rechaza_token_invalido(token):
    # Dado un evento sin credenciales válidas, cuando llega, entonces se rechaza.
    respuesta = notificar("referencia-cualquiera", "APPROVED", token=token)
    assert respuesta.status_code == 403


def test_aprobacion_confirma_la_cita_una_vez(reserva):
    # Dada una franja retenida, dos entregas del mismo evento confirman una sola vez.
    cita, abono = reserva
    assert cita.status != Cita.Estado.CONFIRMED
    assert not franja_libre(cita)
    assert notificar(abono.reference, "APPROVED").status_code == 200
    cita.refresh_from_db()
    marca = cita.updated_at
    assert notificar(abono.reference, "APPROVED").status_code == 200
    cita.refresh_from_db()
    abono.refresh_from_db()
    assert cita.status == Cita.Estado.CONFIRMED
    assert cita.updated_at == marca
    assert abono.status == "APPROVED"
    assert not franja_libre(cita)


@pytest.mark.parametrize("estado", ["REJECTED", "EXPIRED"])
def test_resultado_negativo_libera_la_franja(reserva, estado):
    cita, abono = reserva
    assert not franja_libre(cita)
    assert notificar(abono.reference, estado).status_code == 200
    cita.refresh_from_db()
    abono.refresh_from_db()
    assert abono.status == estado
    assert cita.status == Cita.Estado.CANCELLED
    assert not cita.late_cancellation
    assert franja_libre(cita)


def test_aprobacion_tardia_no_revive_una_franja_reasignada(reserva, monkeypatch):
    cita, abono = reserva
    ahora = timezone.now() + timedelta(minutes=16)
    monkeypatch.setattr("django.utils.timezone.now", lambda: ahora)
    expirar_abonos = import_string("apps.pagos.services_abono.expirar_abonos")
    expirar_abonos(ahora=ahora)
    assert franja_libre(cita)
    nueva = Cita.objects.create(
        barberia=cita.barberia,
        barber=cita.barber,
        service=cita.service,
        client=cita.client,
        price=cita.price,
        start_at=cita.start_at,
        end_at=cita.end_at,
    )

    assert notificar(abono.reference, "APPROVED").status_code == 200
    cita.refresh_from_db()
    abono.refresh_from_db()
    nueva.refresh_from_db()
    assert cita.status == Cita.Estado.CANCELLED
    assert abono.status == "EXPIRED"
    assert nueva.status == Cita.Estado.PENDING
    assert not franja_libre(nueva)


def test_referencia_desconocida_no_confirma_la_cita(reserva):
    cita, abono = reserva
    assert notificar(f"{abono.reference}-ajena", "APPROVED").status_code == 404
    cita.refresh_from_db()
    abono.refresh_from_db()
    assert cita.status != Cita.Estado.CONFIRMED
    assert abono.status == "PENDING"


def test_vencimiento_se_aplica_aunque_no_haya_corrido_el_comando(reserva, monkeypatch):
    cita, abono = reserva
    monkeypatch.setattr("django.utils.timezone.now", lambda: abono.expires_at)
    respuesta = notificar(abono.reference, "APPROVED")
    assert respuesta.status_code == 200
    assert respuesta.json()["status"] == "EXPIRED"
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.CANCELLED
    assert franja_libre(cita)


def test_no_se_puede_solicitar_abono_para_otra_barberia(reserva, otra_barberia):
    cita, abono = reserva
    crear_abono = import_string("apps.pagos.services_abono.crear_abono")
    with pytest.raises(Cita.DoesNotExist):
        crear_abono(
            cita_id=cita.pk,
            barberia_id=otra_barberia.barberia.pk,
            monto=abono.amount,
            expira_en=abono.expires_at,
        )
    abono.refresh_from_db()
    assert abono.status == "PENDING"
