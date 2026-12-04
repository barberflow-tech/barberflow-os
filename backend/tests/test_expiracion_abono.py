"""Expiracion de la retencion y liberacion de la franja (HU-20 / SCRUM-92).

Prueban `apps.pagos.services_abono` (`expirar_abonos`,
`expirar_retenciones_vencidas`, `aplicar_resultado`), el comando de gestion
`expirar_abonos` y la liberacion perezosa que hace `crear_cita`.
"""

from datetime import time, timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.barberos.models import HorarioBarbero
from apps.citas import services
from apps.citas.models import Cita
from apps.pagos.models import EstadoAbono
from apps.pagos.services_abono import (
    aplicar_resultado,
    expirar_abonos,
    expirar_retenciones_vencidas,
)
from apps.puntajes.services import recalcular_puntaje_cliente

pytestmark = pytest.mark.django_db
VISITANTE = {"contacto_nombre": "Pedro Gomez", "contacto_celular": "3001234567"}


def en(minutos: int):
    return timezone.now() + timedelta(minutes=minutos)


def test_antes_de_15_minutos_la_cita_sigue_esperando(escenario_abono):
    e = escenario_abono
    _, cita, abono = e.retener()

    expiradas = expirar_abonos(ahora=en(14))

    cita.refresh_from_db()
    abono.refresh_from_db()
    assert expiradas == 0
    assert cita.status == Cita.Estado.AWAITING_DEPOSIT
    assert abono.status == EstadoAbono.PENDING


def test_pasados_15_minutos_la_cita_se_cancela_sola_sin_ser_tardia(escenario_abono):
    e = escenario_abono
    _, cita, abono = e.retener()

    expiradas = expirar_abonos(ahora=en(16))

    cita.refresh_from_db()
    abono.refresh_from_db()
    assert expiradas == 1
    assert cita.status == Cita.Estado.CANCELLED
    assert cita.cancelled_at is not None
    assert cita.late_cancellation is False
    assert abono.status == EstadoAbono.EXPIRED


def test_expirar_no_cambia_el_puntaje_del_cliente(escenario_abono):
    e = escenario_abono
    cliente, _, _ = e.retener()
    antes = recalcular_puntaje_cliente(cliente.pk)[0].valor

    expirar_abonos(ahora=en(16))

    despues = recalcular_puntaje_cliente(cliente.pk)[0].valor
    assert antes == despues == 45
    tardias = Cita.objects.filter(client=cliente, late_cancellation=True)
    assert tardias.count() == 3  # solo las del historial previo


def test_al_expirar_la_franja_queda_libre_para_otra_persona(escenario_abono):
    e = escenario_abono
    _, cita, _ = e.retener()

    expirar_abonos(ahora=en(16))

    nueva = e.reservar(None, inicio=cita.start_at, **VISITANTE)
    assert nueva.status == Cita.Estado.CONFIRMED


def test_expirar_dos_veces_no_cambia_nada(escenario_abono):
    e = escenario_abono
    e.retener()

    assert expirar_abonos(ahora=en(16)) == 1
    assert expirar_abonos(ahora=en(16)) == 0


def test_una_cita_cercana_expira_a_la_hora_en_que_empieza(escenario_abono):
    e = escenario_abono
    inicio = en(10)
    _, cita, _ = e.retener(inicio=inicio)

    assert expirar_abonos(ahora=inicio - timedelta(seconds=1)) == 0
    assert expirar_abonos(ahora=inicio) == 1
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.CANCELLED


def test_sin_que_corra_el_job_una_retencion_vencida_se_libera_al_reservar(
    escenario_abono,
):
    e = escenario_abono
    _, cita, abono = e.retener()
    e.vencer(abono)

    nueva = e.reservar(e.nuevo_cliente("otro"), inicio=cita.start_at)

    cita.refresh_from_db()
    abono.refresh_from_db()
    assert nueva.status == Cita.Estado.CONFIRMED
    assert cita.status == Cita.Estado.CANCELLED
    assert cita.late_cancellation is False
    assert abono.status == EstadoAbono.EXPIRED


def test_sin_que_corra_el_job_la_franja_vencida_aparece_libre(escenario_abono):
    e = escenario_abono
    inicio = e.inicio(2, 10)
    HorarioBarbero.objects.create(
        barbero=e.barbero,
        weekday=inicio.weekday(),
        open_time=time(9),
        close_time=time(17),
    )
    _, _, abono = e.retener(inicio=inicio)
    e.vencer(abono)

    slots = services.obtener_slots_libres(
        barbero=e.barbero, fecha=inicio.date(), duracion_minutos=30
    )

    assert any(slot["start_at"] == inicio for slot in slots)


def test_reservar_otra_franja_no_expira_una_retencion_vigente(escenario_abono):
    e = escenario_abono
    _, cita, abono = e.retener(inicio=e.inicio(2, 10))

    e.reservar(e.nuevo_cliente("otro"), inicio=e.inicio(2, 12))

    cita.refresh_from_db()
    abono.refresh_from_db()
    assert cita.status == Cita.Estado.AWAITING_DEPOSIT
    assert abono.status == EstadoAbono.PENDING


def test_la_aprobacion_que_llega_tarde_no_revive_la_cita(escenario_abono):
    e = escenario_abono
    _, cita, abono = e.retener()
    expirar_abonos(ahora=en(16))

    resultado = aplicar_resultado(abono.reference, EstadoAbono.APPROVED)

    cita.refresh_from_db()
    assert resultado.status == EstadoAbono.EXPIRED
    assert cita.status == Cita.Estado.CANCELLED


def test_la_expiracion_perezosa_solo_toca_el_barbero_o_el_cliente_pedido(
    escenario_abono,
):
    e = escenario_abono
    otro_barbero = e.otro_barbero()
    otro_cliente = e.con_riesgo(e.nuevo_cliente("otro"))
    _, cita_a, abono_a = e.retener()
    _, cita_b, abono_b = e.retener(
        cliente=otro_cliente, barbero=otro_barbero, inicio=e.inicio(3, 10)
    )
    e.vencer(abono_a)
    e.vencer(abono_b)

    expiradas = expirar_retenciones_vencidas(barbero_id=e.barbero.pk)

    cita_a.refresh_from_db()
    cita_b.refresh_from_db()
    assert expiradas == 1
    assert cita_a.status == Cita.Estado.CANCELLED
    assert cita_b.status == Cita.Estado.AWAITING_DEPOSIT


def test_el_comando_expira_los_abonos_vencidos_e_informa_cuantos(escenario_abono):
    e = escenario_abono
    _, cita, abono = e.retener()
    e.vencer(abono)
    salida = StringIO()

    call_command("expirar_abonos", stdout=salida)

    cita.refresh_from_db()
    assert cita.status == Cita.Estado.CANCELLED
    assert "Abonos expirados: 1" in salida.getvalue()
