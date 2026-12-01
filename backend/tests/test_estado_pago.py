"""Codigo de estado de pago de una cita (HU-11): PENDING, PARTIAL y PAID.

Es un calculo sobre la cita: no necesita base de datos.
"""

from decimal import Decimal

import pytest

from apps.citas.models import Cita
from apps.finanzas import services
from apps.finanzas.models import EstadoPago


@pytest.mark.parametrize(
    "estado", [Cita.Estado.COMPLETED, Cita.Estado.CONFIRMED, Cita.Estado.PENDING]
)
def test_estado_pendiente_si_la_cita_no_tiene_pago(estado):
    assert services.estado_de_pago(Cita(status=estado)) == EstadoPago.PENDING


def test_estado_pagada_si_la_cita_esta_pagada():
    assert services.estado_de_pago(Cita(status=Cita.Estado.PAID)) == EstadoPago.PAID


def test_estado_abonada_si_hay_un_abono(monkeypatch):
    monkeypatch.setattr(services, "monto_abonado", lambda cita: Decimal("10000"))

    cita = Cita(status=Cita.Estado.COMPLETED)

    assert services.estado_de_pago(cita) == EstadoPago.PARTIAL


def test_estado_pagada_gana_sobre_el_abono(monkeypatch):
    monkeypatch.setattr(services, "monto_abonado", lambda cita: Decimal("10000"))

    assert services.estado_de_pago(Cita(status=Cita.Estado.PAID)) == EstadoPago.PAID


def test_el_abono_vale_cero_hasta_que_hu_20_lo_registre():
    assert services.monto_abonado(Cita()) == Decimal("0")


def test_los_codigos_de_estado_de_pago():
    assert {estado.value for estado in EstadoPago} == {"PENDING", "PARTIAL", "PAID"}
