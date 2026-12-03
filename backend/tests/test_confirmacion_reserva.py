"""Al reservar, el riesgo del cliente decide si la cita nace confirmada."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.barberias.models import Barberia
from apps.barberos.models import Barbero
from apps.catalogo.models import Servicio
from apps.citas.models import Cita
from apps.citas.services import crear_cita

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def pasarela_configurada(settings):
    # El abono se cobra con la pasarela simulada, que exige este token.
    settings.PASARELA_WEBHOOK_TOKEN = "token-ficticio-scrum92"


@pytest.fixture
def barbero():
    barberia = Barberia.objects.create(name="Barberia Centro")
    return Barbero.objects.create(barberia=barberia, name="Juan")


@pytest.fixture
def servicio(barbero):
    return Servicio.objects.create(
        barberia=barbero.barberia,
        name="Corte",
        price=Decimal("25000.00"),
        duration_minutes=30,
    )


@pytest.fixture
def cliente(django_user_model):
    return django_user_model.objects.create_user(username="cliente", password="x")


def cancelar_tarde(cliente, barbero, servicio, veces):
    """Historial: `veces` cancelaciones tardías recientes (15 puntos cada una)."""
    for dia in range(1, veces + 1):
        inicio = timezone.now() - timedelta(days=dia)
        Cita.objects.create(
            barberia=barbero.barberia,
            client=cliente,
            barber=barbero,
            service=servicio,
            start_at=inicio,
            end_at=inicio + timedelta(minutes=30),
            price=servicio.price,
            status=Cita.Estado.CANCELLED,
            cancelled_at=inicio - timedelta(minutes=30),
            late_cancellation=True,
        )


def reservar(cliente, barbero, servicio, **contacto):
    inicio = (timezone.now() + timedelta(days=1)).replace(
        hour=15, minute=0, second=0, microsecond=0
    )
    return crear_cita(
        cliente=cliente,
        barberia=barbero.barberia,
        barbero_id=barbero.pk,
        servicio_id=servicio.pk,
        inicio=inicio,
        **contacto,
    )


@pytest.mark.parametrize(
    "cancelaciones, estado",
    [
        (0, Cita.Estado.CONFIRMED),
        # Dos cancelaciones tardías dan exactamente 30, que aún no es riesgo.
        (2, Cita.Estado.CONFIRMED),
        # Con 45 puntos supera el umbral: la cita espera el abono (SCRUM-92).
        (3, Cita.Estado.AWAITING_DEPOSIT),
    ],
)
def test_el_riesgo_decide_si_la_reserva_queda_confirmada(
    cliente, barbero, servicio, cancelaciones, estado
):
    # Dado un cliente con ese historial
    cancelar_tarde(cliente, barbero, servicio, cancelaciones)

    # Cuando reserva
    cita = reservar(cliente, barbero, servicio)

    # Entonces con 30 puntos o menos queda confirmada y con más, en espera de abono
    assert cita.status == estado


def test_el_visitante_sin_cuenta_queda_confirmado(barbero, servicio):
    cita = reservar(
        None, barbero, servicio, contacto_nombre="Ana", contacto_celular="3000000000"
    )

    assert cita.status == Cita.Estado.CONFIRMED
