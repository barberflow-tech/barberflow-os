"""Concurrencia real del abono contra PostgreSQL (HU-20 / SCRUM-92).

Usan django_db(transaction=True): cada hilo abre su propia conexion y sus
transacciones hacen COMMIT de verdad (ver test_concurrencia_comision_pago.py).
Prueban `crear_cita`, `reprogramar_cita`, `aplicar_resultado` y `expirar_abonos`.
"""

import threading
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone

from apps.citas import services
from apps.citas.models import Cita
from apps.pagos.models import Abono, EstadoAbono
from apps.pagos.services_abono import aplicar_resultado, expirar_abonos

ESPERA_MAXIMA = 15

pytestmark = pytest.mark.django_db(transaction=True)


def ejecutar_a_la_vez(tareas) -> list:
    """Lanza cada tarea en su hilo, todas a la vez, y devuelve sus resultados.

    Cada resultado es el valor devuelto o la excepcion que lanzo la tarea; si un
    hilo no termina en el tiempo maximo (bloqueo mutuo) su resultado es None.
    """
    barrera = threading.Barrier(len(tareas))
    resultados: list = [None] * len(tareas)

    def correr(posicion, tarea):
        try:
            barrera.wait(ESPERA_MAXIMA)
            resultados[posicion] = tarea()
        except Exception as error:  # se devuelve para comprobarlo
            resultados[posicion] = error
        finally:
            connection.close()

    hilos = [
        threading.Thread(target=correr, args=(posicion, tarea), daemon=True)
        for posicion, tarea in enumerate(tareas)
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(ESPERA_MAXIMA)
    return resultados


def test_el_mismo_cliente_no_retiene_dos_franjas_de_la_misma_barberia_a_la_vez(
    escenario_abono,
):
    e = escenario_abono
    cliente = e.con_riesgo()
    otro_barbero = e.otro_barbero()

    resultados = ejecutar_a_la_vez(
        [
            lambda: e.reservar(cliente, inicio=e.inicio(2, 10)),
            lambda: e.reservar(cliente, inicio=e.inicio(2, 10), barbero=otro_barbero),
        ]
    )

    creadas = [r for r in resultados if isinstance(r, Cita)]
    rechazadas = [r for r in resultados if isinstance(r, services.RetencionActivaError)]
    assert len(creadas) == 1, resultados
    assert len(rechazadas) == 1, resultados
    retenidas = Cita.objects.filter(client=cliente, status=Cita.Estado.AWAITING_DEPOSIT)
    assert retenidas.count() == 1
    assert Abono.objects.count() == 1


def test_aprobar_y_expirar_a_la_vez_dejan_un_resultado_coherente(escenario_abono):
    e = escenario_abono
    _, cita, abono = e.retener()
    pasados_15_minutos = timezone.now() + timedelta(minutes=16)

    resultados = ejecutar_a_la_vez(
        [
            lambda: aplicar_resultado(abono.reference, EstadoAbono.APPROVED),
            lambda: expirar_abonos(ahora=pasados_15_minutos),
        ]
    )

    assert None not in resultados, resultados
    cita.refresh_from_db()
    abono.refresh_from_db()
    assert (cita.status, abono.status) in {
        (Cita.Estado.CONFIRMED, EstadoAbono.APPROVED),
        (Cita.Estado.CANCELLED, EstadoAbono.EXPIRED),
    }


def test_reservar_sobre_una_retencion_vencida_y_reprogramarla_no_se_bloquean(
    escenario_abono,
):
    e = escenario_abono
    cliente, cita, abono = e.retener()
    e.vencer(abono)
    otro = e.nuevo_cliente("otro")

    resultados = ejecutar_a_la_vez(
        [
            lambda: e.reservar(otro, inicio=cita.start_at),
            lambda: services.reprogramar_cita(
                cita_id=cita.pk, usuario=cliente, nuevo_inicio=e.inicio(4, 10)
            ),
        ]
    )

    assert None not in resultados, resultados  # ningun hilo quedo esperando
    permitidos = (
        Cita,
        services.FranjaNoDisponibleError,
        services.EstadoCitaInvalidoError,
    )
    assert all(isinstance(r, permitidos) for r in resultados), resultados
