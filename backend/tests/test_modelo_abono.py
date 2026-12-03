"""Restricciones de base de datos del abono y de la retencion (SCRUM-92).

Prueban `apps.pagos.models.Abono` y la restriccion `cita_una_retencion_por_cliente`
de `apps.citas.models.Cita`.
"""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.citas.models import Cita
from apps.pagos.models import Abono, EstadoAbono, OrigenAbono

pytestmark = pytest.mark.django_db


def abono_de(cita, **extra):
    datos = {
        "cita": cita,
        "amount": Decimal("12500"),
        "reference": f"sim-{cita.pk}",
        "expires_at": timezone.now() + timedelta(minutes=15),
    }
    return Abono.objects.create(**{**datos, **extra})


def test_un_abono_nuevo_nace_pendiente_de_la_pasarela_y_sin_puntaje(escenario_cobro):
    cita = escenario_cobro.crear_cita(estado=Cita.Estado.PENDING)

    abono = abono_de(cita)

    assert abono.status == EstadoAbono.PENDING
    assert abono.source == OrigenAbono.GATEWAY
    assert abono.risk_score is None
    assert abono.registered_by is None


def test_el_abono_acepta_el_estado_cancelado(escenario_cobro):
    cita = escenario_cobro.crear_cita(estado=Cita.Estado.PENDING)

    abono = abono_de(cita, status=EstadoAbono.CANCELLED)

    abono.refresh_from_db()
    assert abono.status == "CANCELLED"


@pytest.mark.parametrize("puntaje", [-1, 101])
def test_el_puntaje_congelado_esta_entre_0_y_100(escenario_cobro, puntaje):
    cita = escenario_cobro.crear_cita(estado=Cita.Estado.PENDING)

    with pytest.raises(IntegrityError), transaction.atomic():
        abono_de(cita, risk_score=puntaje)


def test_un_abono_manual_exige_quien_lo_registro(escenario_cobro):
    cita = escenario_cobro.crear_cita(estado=Cita.Estado.PENDING)

    with pytest.raises(IntegrityError), transaction.atomic():
        abono_de(cita, source=OrigenAbono.MANUAL)


def test_un_abono_manual_con_administrador_se_guarda(escenario_cobro):
    e = escenario_cobro
    cita = e.crear_cita(estado=Cita.Estado.PENDING)

    abono = abono_de(cita, source=OrigenAbono.MANUAL, registered_by=e.admin)

    assert abono.registered_by == e.admin


def test_un_cliente_no_puede_tener_dos_citas_en_espera_en_la_misma_barberia(
    escenario_cobro,
):
    e = escenario_cobro
    e.crear_cita(estado=Cita.Estado.AWAITING_DEPOSIT)

    with pytest.raises(IntegrityError) as error, transaction.atomic():
        e.crear_cita(estado=Cita.Estado.AWAITING_DEPOSIT)

    assert "cita_una_retencion_por_cliente_barberia" in str(error.value)


def test_un_cliente_puede_retener_en_barberias_distintas_a_la_vez(
    escenario_cobro, otra_barberia
):
    e, otra = escenario_cobro, otra_barberia
    e.crear_cita(estado=Cita.Estado.AWAITING_DEPOSIT)

    e.crear_cita(
        estado=Cita.Estado.AWAITING_DEPOSIT,
        barberia=otra.barberia,
        barbero=otra.barbero,
        servicio=otra.servicio,
    )

    assert Cita.objects.filter(status=Cita.Estado.AWAITING_DEPOSIT).count() == 2


@pytest.mark.parametrize(
    "otro_estado",
    [Cita.Estado.CONFIRMED, Cita.Estado.CANCELLED, Cita.Estado.PENDING],
)
def test_la_restriccion_solo_cuenta_las_citas_en_espera(escenario_cobro, otro_estado):
    e = escenario_cobro
    e.crear_cita(estado=Cita.Estado.AWAITING_DEPOSIT)

    e.crear_cita(estado=otro_estado)

    assert Cita.objects.filter(client=e.cliente).count() == 2


def test_dos_clientes_distintos_pueden_retener_a_la_vez(escenario_cobro, make_user):
    e = escenario_cobro
    otro = make_user("cliente", email="otro@barberflow.test")
    e.crear_cita(estado=Cita.Estado.AWAITING_DEPOSIT)

    e.crear_cita(estado=Cita.Estado.AWAITING_DEPOSIT, cliente=otro)

    assert Cita.objects.filter(status=Cita.Estado.AWAITING_DEPOSIT).count() == 2


def test_los_visitantes_no_chocan_con_la_restriccion(escenario_cobro):
    e = escenario_cobro

    e.crear_cita(estado=Cita.Estado.AWAITING_DEPOSIT, visitante=True)
    e.crear_cita(estado=Cita.Estado.AWAITING_DEPOSIT, visitante=True)

    assert Cita.objects.filter(client__isnull=True).count() == 2
