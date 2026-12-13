"""Concurrencia real del enlace de evaluación contra PostgreSQL (SCRUM-120).

Usan django_db(transaction=True): cada hilo abre su propia conexión y sus
transacciones hacen COMMIT de verdad (ver test_concurrencia_recordatorios.py).
La garantía del diseño: la cita se reclama con su fila bloqueada (SKIP LOCKED), el
estado del envío vive en la base y la cita es clave única del registro.
"""

import threading
from collections import Counter
from datetime import timedelta

import pytest
from django.core import mail
from django.db import connection
from django.utils import timezone

from apps.calificaciones.models import EnvioEnlaceEvaluacion
from apps.calificaciones.services_enlace import (
    ESPERA_ENTRE_INTENTOS,
    ResultadoEnvio,
    enviar_enlace_de_evaluacion,
    reintentar_envios,
)
from apps.citas.models import Cita
from apps.finanzas.models import Pago

PAGOS = "/api/v1/payments"
Estado = EnvioEnlaceEvaluacion.Estado


def en_paralelo(tarea, hilos: int = 2) -> list:
    """Corre `tarea` en `hilos` hilos que arrancan a la vez y junta sus resultados."""
    barrera = threading.Barrier(hilos)
    resultados = []

    def ejecutar():
        try:
            barrera.wait()
            resultados.append(tarea())
        finally:
            connection.close()

    procesos = [threading.Thread(target=ejecutar) for _ in range(hilos)]
    for proceso in procesos:
        proceso.start()
    for proceso in procesos:
        proceso.join(timeout=30)
    return resultados


@pytest.fixture
def cita_pagada(escenario_cobro):
    return escenario_cobro.crear_cita(estado=Cita.Estado.PAID)


@pytest.mark.django_db(transaction=True)
def test_dos_procesos_envian_el_enlace_una_sola_vez(cita_pagada):
    resultados = en_paralelo(lambda: enviar_enlace_de_evaluacion(cita_pagada.pk))

    assert len(resultados) == 2
    assert Counter(resultados)[ResultadoEnvio.ENVIADO] == 1
    assert len(mail.outbox) == 1
    envio = EnvioEnlaceEvaluacion.objects.get(appointment=cita_pagada)
    assert (envio.status, envio.attempts) == (Estado.SENT, 1)


@pytest.mark.django_db(transaction=True)
def test_muchos_procesos_a_la_vez_siguen_enviando_un_solo_correo(cita_pagada):
    resultados = en_paralelo(lambda: enviar_enlace_de_evaluacion(cita_pagada.pk), 6)

    assert len(resultados) == 6
    assert Counter(resultados)[ResultadoEnvio.ENVIADO] == 1
    assert len(mail.outbox) == 1
    assert EnvioEnlaceEvaluacion.objects.filter(appointment=cita_pagada).count() == 1


@pytest.mark.django_db(transaction=True)
def test_dos_reintentos_simultaneos_envian_un_solo_correo(cita_pagada, settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST, settings.EMAIL_PORT = "localhost", 1
    assert enviar_enlace_de_evaluacion(cita_pagada.pk) == ResultadoEnvio.FALLIDO
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    despues = timezone.now() + ESPERA_ENTRE_INTENTOS + timedelta(seconds=1)

    resumenes = en_paralelo(lambda: reintentar_envios(ahora=despues))

    assert len(resumenes) == 2
    assert sum(r[ResultadoEnvio.ENVIADO] for r in resumenes) == 1
    assert len(mail.outbox) == 1
    envio = EnvioEnlaceEvaluacion.objects.get(appointment=cita_pagada)
    assert (envio.status, envio.attempts) == (Estado.SENT, 2)


@pytest.mark.django_db(transaction=True)
def test_dos_cobros_simultaneos_cobran_y_envian_una_sola_vez(escenario_cobro, api_de):
    e = escenario_cobro
    cita = e.crear_cita()

    def cobrar():
        cuerpo = {"appointment": cita.pk, "method": "CASH"}
        return api_de(e.admin).post(PAGOS, cuerpo, format="json").status_code

    estados = en_paralelo(cobrar)

    assert sorted(estados) == [201, 409]
    assert Pago.objects.filter(appointment=cita).count() == 1
    assert len(mail.outbox) == 1
    assert EnvioEnlaceEvaluacion.objects.filter(appointment=cita).count() == 1
