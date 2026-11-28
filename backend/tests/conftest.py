"""Fixtures compartidas de las pruebas de finanzas (HU-11).

Solo agregan fixtures con nombre propio (`escenario_cobro`, `otra_barberia`,
`api_de`): no cambian ni reemplazan ninguno de los fixtures de otras pruebas.
"""

from datetime import timedelta
from decimal import Decimal
from itertools import count
from types import SimpleNamespace

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.barberias.models import Barberia, Membresia
from apps.barberos.models import Barbero
from apps.catalogo.context import obtener_barberia_catalogo
from apps.catalogo.models import Servicio
from apps.citas.models import Cita


def _fabrica_de_citas(barberia, barbero, servicio, cliente):
    """Devuelve `crear_cita(...)`: citas pasadas, de 30 min, que nunca se solapan."""
    horas_atras = count(1)

    def crear_cita(
        *,
        estado=Cita.Estado.COMPLETED,
        cliente=cliente,
        visitante=False,
        barberia=barberia,
        barbero=barbero,
        servicio=servicio,
    ):
        inicio = timezone.now() - timedelta(hours=2 * next(horas_atras))
        return Cita.objects.create(
            barberia=barberia,
            client=None if visitante else cliente,
            contact_name="Visitante Uno" if visitante else "",
            contact_phone="3001234567" if visitante else "",
            barber=barbero,
            service=servicio,
            start_at=inicio,
            end_at=inicio + timedelta(minutes=30),
            status=estado,
            price=servicio.price,
        )

    return crear_cita


@pytest.fixture
def escenario_cobro(make_user):
    """La barberia del catalogo con su administrador, un cliente, un barbero y un servicio."""
    barberia = obtener_barberia_catalogo()
    admin = make_user("admin")
    Membresia.objects.create(user=admin, barberia=barberia)
    cliente = make_user("cliente")
    barbero = Barbero.objects.create(barberia=barberia, name="Juan")
    servicio = Servicio.objects.create(
        barberia=barberia,
        name="Corte Clasico",
        price=Decimal("25000.00"),
        duration_minutes=30,
    )
    return SimpleNamespace(
        barberia=barberia,
        admin=admin,
        cliente=cliente,
        barbero=barbero,
        servicio=servicio,
        crear_cita=_fabrica_de_citas(barberia, barbero, servicio, cliente),
    )


@pytest.fixture
def otra_barberia(make_user):
    """Un segundo negocio, con su administrador, para probar el aislamiento."""
    barberia = Barberia.objects.create(name="Otra Barberia")
    admin = make_user("admin", email="admin-otra@barberflow.test")
    Membresia.objects.create(user=admin, barberia=barberia)
    barbero = Barbero.objects.create(barberia=barberia, name="Pedro")
    servicio = Servicio.objects.create(
        barberia=barberia,
        name="Corte Otra",
        price=Decimal("30000.00"),
        duration_minutes=30,
    )
    return SimpleNamespace(
        barberia=barberia, admin=admin, barbero=barbero, servicio=servicio
    )


@pytest.fixture
def api_de():
    """Devuelve `api_de(usuario)`: un APIClient autenticado (o anonimo si es None)."""

    def _api_de(usuario=None):
        api = APIClient()
        if usuario is not None:
            api.force_authenticate(user=usuario)
        return api

    return _api_de
