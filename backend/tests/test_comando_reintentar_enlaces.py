"""Comando reintentar_enlaces_evaluacion (SCRUM-120).

Reenvía solo los envíos fallidos que ya esperaron lo suficiente. Nunca toca los
enviados ni los que se quedaron enviando, y termina con error únicamente si hubo
fallos de base de datos.
"""

from datetime import timedelta
from io import StringIO
from unittest import mock

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from django.utils import timezone

from apps.calificaciones.models import EnvioEnlaceEvaluacion
from apps.calificaciones.services_enlace import (
    ESPERA_ENTRE_INTENTOS,
    MAXIMO_DE_INTENTOS,
    VIGENCIA_DEL_RECLAMO,
)
from apps.citas.models import Cita

Estado = EnvioEnlaceEvaluacion.Estado
LARGA_ESPERA = ESPERA_ENTRE_INTENTOS + timedelta(minutes=1)


def correr() -> str:
    salida = StringIO()
    call_command("reintentar_enlaces_evaluacion", stdout=salida)
    return salida.getvalue()


def envio(e, estado, *, intentos=1, hace=LARGA_ESPERA) -> EnvioEnlaceEvaluacion:
    cita = e.crear_cita(estado=Cita.Estado.PAID)
    return EnvioEnlaceEvaluacion.objects.create(
        appointment=cita,
        status=estado,
        attempts=intentos,
        claimed_at=timezone.now() - hace,
    )


def test_reenvia_el_envio_fallido_que_ya_espero(escenario_cobro, mailoutbox):
    fallido = envio(escenario_cobro, Estado.FAILED)

    salida = correr()

    assert "Enviados: 1" in salida
    assert len(mailoutbox) == 1
    fallido.refresh_from_db()
    assert (fallido.status, fallido.attempts) == (Estado.SENT, 2)


def test_no_reenvia_antes_de_la_espera(escenario_cobro, mailoutbox):
    fallido = envio(escenario_cobro, Estado.FAILED, hace=timedelta(minutes=2))

    salida = correr()

    assert "Enviados: 0" in salida
    assert len(mailoutbox) == 0
    fallido.refresh_from_db()
    assert (fallido.status, fallido.attempts) == (Estado.FAILED, 1)


def test_no_reintenta_pasado_el_maximo_de_intentos(escenario_cobro, mailoutbox):
    agotado = envio(escenario_cobro, Estado.FAILED, intentos=MAXIMO_DE_INTENTOS)

    correr()

    assert len(mailoutbox) == 0
    agotado.refresh_from_db()
    assert agotado.attempts == MAXIMO_DE_INTENTOS


def test_nunca_reenvia_uno_ya_enviado(escenario_cobro, mailoutbox):
    envio(escenario_cobro, Estado.SENT, hace=timedelta(days=2))

    correr()

    assert len(mailoutbox) == 0


def test_un_fallo_que_persiste_se_cuenta_y_queda_fallido(escenario_cobro, settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST, settings.EMAIL_PORT = "localhost", 1
    fallido = envio(escenario_cobro, Estado.FAILED)

    salida = correr()

    assert "Fallidos otra vez: 1" in salida
    fallido.refresh_from_db()
    assert (fallido.status, fallido.attempts) == (Estado.FAILED, 2)


def test_avisa_de_los_envios_atascados_sin_reenviarlos(escenario_cobro, mailoutbox):
    atascado = envio(
        escenario_cobro, Estado.SENDING, hace=VIGENCIA_DEL_RECLAMO + LARGA_ESPERA
    )

    salida = correr()

    assert "Atascados para revisar: 1" in salida
    assert len(mailoutbox) == 0
    atascado.refresh_from_db()
    assert (atascado.status, atascado.attempts) == (Estado.SENDING, 1)


def test_sin_pendientes_termina_en_ceros(escenario_cobro):
    salida = correr()

    assert "Enviados: 0" in salida
    assert "Atascados para revisar: 0" in salida


def test_ejecutarlo_dos_veces_no_duplica_el_correo(escenario_cobro, mailoutbox):
    envio(escenario_cobro, Estado.FAILED)

    correr()
    correr()

    assert len(mailoutbox) == 1


def test_un_error_de_base_de_datos_hace_fallar_el_comando(escenario_cobro):
    envio(escenario_cobro, Estado.FAILED)
    ruta = "apps.calificaciones.services_enlace.enviar_enlace_de_evaluacion"

    with mock.patch(ruta, side_effect=DatabaseError("sin conexión")):
        with pytest.raises(CommandError, match="errores de base de datos"):
            correr()
