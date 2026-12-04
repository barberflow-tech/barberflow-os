"""Concurrencia real de la calificacion contra PostgreSQL (HU-19 / SCRUM-99).

Usan django_db(transaction=True): cada hilo abre su propia conexion y hace
COMMIT de verdad (ver test_concurrencia_abono.py). Prueban que dos peticiones
simultaneas sobre la misma cita dejan una sola calificacion.
"""

import threading

import pytest
from django.db import connection

from apps.calificaciones import services
from apps.calificaciones.models import Calificacion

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


def test_dos_calificaciones_simultaneas_de_la_misma_cita_dejan_una(
    escenario_calificacion,
):
    e = escenario_calificacion
    cita = e.cita()

    resultados = ejecutar_a_la_vez(
        [
            lambda: services.calificar_cita(
                cita_id=cita.pk, usuario=e.cliente, estrellas=5
            ),
            lambda: services.calificar_cita(
                cita_id=cita.pk, usuario=e.cliente, estrellas=1
            ),
        ]
    )

    creadas = [r for r in resultados if isinstance(r, Calificacion)]
    rechazadas = [r for r in resultados if isinstance(r, services.YaCalificadaError)]
    assert len(creadas) == 1, resultados
    assert len(rechazadas) == 1, resultados
    assert Calificacion.objects.filter(appointment=cita).count() == 1


def test_calificar_citas_distintas_a_la_vez_no_se_bloquea(escenario_calificacion):
    e = escenario_calificacion
    citas = [e.cita() for _ in range(3)]

    resultados = ejecutar_a_la_vez(
        [
            lambda cita=cita: services.calificar_cita(
                cita_id=cita.pk, usuario=e.cliente, estrellas=4
            )
            for cita in citas
        ]
    )

    assert None not in resultados, resultados  # ningun hilo quedo esperando
    assert all(isinstance(r, Calificacion) for r in resultados), resultados
    assert Calificacion.objects.count() == 3
