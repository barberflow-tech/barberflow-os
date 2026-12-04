"""El cliente cancela su retencion dentro del plazo (HU-20 / SCRUM-92).

Cancelar una cita en espera de abono se trata como una expiracion: no hay abono
pagado, asi que no es cancelacion tardia ni cambia el puntaje. Prueban
`apps.citas.services.cancelar_cita` y `POST /api/v1/appointments/{id}/cancel`.
"""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.citas import services
from apps.citas.models import Cita
from apps.pagos.models import EstadoAbono
from apps.pagos.services_abono import aplicar_resultado
from apps.puntajes.services import recalcular_puntaje_cliente

pytestmark = pytest.mark.django_db
VISITANTE = {"contacto_nombre": "Pedro Gomez", "contacto_celular": "3001234567"}


def test_cancelar_la_retencion_libera_la_franja_y_cierra_el_abono(escenario_abono):
    e = escenario_abono
    cliente, cita, abono = e.retener()

    cancelada = services.cancelar_cita(cita_id=cita.pk, usuario=cliente)

    abono.refresh_from_db()
    assert cancelada.status == Cita.Estado.CANCELLED
    assert cancelada.cancelled_at is not None
    assert cancelada.late_cancellation is False
    assert abono.status == EstadoAbono.CANCELLED
    assert e.reservar(None, inicio=cita.start_at, **VISITANTE).pk != cita.pk


def test_cancelar_una_retencion_cercana_no_es_tardia(escenario_abono):
    e = escenario_abono
    cliente, cita, _ = e.retener(inicio=timezone.now() + timedelta(hours=1))

    cancelada = services.cancelar_cita(cita_id=cita.pk, usuario=cliente)

    assert cancelada.late_cancellation is False


def test_cancelar_la_retencion_no_cambia_el_puntaje(escenario_abono):
    e = escenario_abono
    cliente, cita, _ = e.retener()
    antes = recalcular_puntaje_cliente(cliente.pk)[0].valor

    services.cancelar_cita(cita_id=cita.pk, usuario=cliente)

    assert recalcular_puntaje_cliente(cliente.pk)[0].valor == antes == 45


def test_tras_cancelar_puede_retener_otra_franja_de_inmediato(escenario_abono):
    e = escenario_abono
    cliente, cita, _ = e.retener(inicio=e.inicio(2, 10))
    services.cancelar_cita(cita_id=cita.pk, usuario=cliente)

    nueva = e.reservar(cliente, inicio=e.inicio(3, 10))

    assert nueva.status == Cita.Estado.AWAITING_DEPOSIT


def test_otro_usuario_no_puede_cancelar_la_retencion(escenario_abono):
    e = escenario_abono
    _, cita, _ = e.retener()

    with pytest.raises(services.NoEsPropietarioError):
        services.cancelar_cita(cita_id=cita.pk, usuario=e.nuevo_cliente("otro"))

    cita.refresh_from_db()
    assert cita.status == Cita.Estado.AWAITING_DEPOSIT


def test_cancelar_dos_veces_se_rechaza_la_segunda(escenario_abono):
    e = escenario_abono
    cliente, cita, _ = e.retener()
    services.cancelar_cita(cita_id=cita.pk, usuario=cliente)

    with pytest.raises(services.EstadoCitaInvalidoError):
        services.cancelar_cita(cita_id=cita.pk, usuario=cliente)


def test_cancelar_con_el_plazo_vencido_cuenta_como_expiracion(escenario_abono):
    e = escenario_abono
    cliente, cita, abono = e.retener()
    e.vencer(abono)

    cancelada = services.cancelar_cita(cita_id=cita.pk, usuario=cliente)

    abono.refresh_from_db()
    assert cancelada.late_cancellation is False
    assert abono.status == EstadoAbono.EXPIRED


def test_el_pago_que_llega_despues_de_cancelar_no_revive_la_cita(escenario_abono):
    e = escenario_abono
    cliente, cita, abono = e.retener()
    services.cancelar_cita(cita_id=cita.pk, usuario=cliente)

    resultado = aplicar_resultado(abono.reference, EstadoAbono.APPROVED)

    cita.refresh_from_db()
    assert resultado.status == EstadoAbono.CANCELLED
    assert cita.status == Cita.Estado.CANCELLED


def test_una_retencion_sigue_sin_poderse_reprogramar(escenario_abono):
    e = escenario_abono
    cliente, cita, _ = e.retener()

    with pytest.raises(services.EstadoCitaInvalidoError):
        services.reprogramar_cita(
            cita_id=cita.pk, usuario=cliente, nuevo_inicio=e.inicio(4, 10)
        )


def test_cancelar_una_cita_ya_pagada_sigue_la_regla_normal_de_antelacion(
    escenario_abono,
):
    e = escenario_abono
    cliente, cita, abono = e.retener(inicio=timezone.now() + timedelta(hours=1))
    aplicar_resultado(abono.reference, EstadoAbono.APPROVED)

    cancelada = services.cancelar_cita(cita_id=cita.pk, usuario=cliente)

    assert cancelada.late_cancellation is True  # falta 1 h: menos que la minima


def test_la_api_cancela_la_retencion(escenario_abono, api_de):
    e = escenario_abono
    cliente, cita, _ = e.retener()

    respuesta = api_de(cliente).post(f"/api/v1/appointments/{cita.pk}/cancel")

    assert respuesta.status_code == 200, respuesta.content
    assert respuesta.json()["status"] == "CANCELLED"
    assert respuesta.json()["late_cancellation"] is False
