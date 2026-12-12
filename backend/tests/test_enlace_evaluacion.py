"""Servicio del enlace de evaluación (HU-18 / SCRUM-120).

Cubren el envío único, los estados del envío y la política de reintentos aprobada:
solo se reintenta un envío fallido, hasta 3 intentos y con 10 minutos de espera; un
envío que se quedó enviando no se reenvía, porque no se sabe si el correo salió.
"""

from datetime import datetime, timedelta
from datetime import timezone as zona_utc

from django.conf import settings as ajustes

from apps.calificaciones.models import EnvioEnlaceEvaluacion
from apps.calificaciones.services_enlace import (
    ESPERA_ENTRE_INTENTOS,
    VIGENCIA_DEL_RECLAMO,
    ResultadoEnvio,
    contar_atascados,
    enlace_de_evaluacion,
    enviar_enlace_de_evaluacion,
    reintentar_envios,
)
from apps.citas.models import Cita

AHORA = datetime(2026, 12, 11, 15, 0, tzinfo=zona_utc.utc)
Estado = EnvioEnlaceEvaluacion.Estado


def cita_pagada(e, **opciones) -> Cita:
    return e.crear_cita(estado=Cita.Estado.PAID, **opciones)


def con_proveedor_caido(settings) -> None:
    """Un SMTP que rechaza la conexión: el envío falla de verdad."""
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST, settings.EMAIL_PORT = "localhost", 1


def con_proveedor_sano(settings) -> None:
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"


def envio_de(cita) -> EnvioEnlaceEvaluacion:
    return EnvioEnlaceEvaluacion.objects.get(appointment=cita)


def registrar_envio(cita, estado, *, intentos=1, hace=timedelta(0)):
    return EnvioEnlaceEvaluacion.objects.create(
        appointment=cita, status=estado, attempts=intentos, claimed_at=AHORA - hace
    )


# --- Caso 1: envío exitoso ----------------------------------------------------


def test_envia_el_enlace_y_registra_el_envio(escenario_cobro, mailoutbox):
    e = escenario_cobro
    cita = cita_pagada(e)

    resultado = enviar_enlace_de_evaluacion(cita.pk, ahora=AHORA)

    assert resultado == ResultadoEnvio.ENVIADO
    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == [e.cliente.email]
    assert enlace_de_evaluacion() in mailoutbox[0].body
    envio = envio_de(cita)
    assert (envio.status, envio.attempts) == (Estado.SENT, 1)
    assert envio.sent_at is not None
    assert envio.delivery.recipient == e.cliente.email


def test_el_correo_nombra_el_servicio_y_el_barbero(escenario_cobro, mailoutbox):
    e = escenario_cobro
    enviar_enlace_de_evaluacion(cita_pagada(e).pk, ahora=AHORA)

    correo = mailoutbox[0]

    assert e.servicio.name in correo.subject
    assert e.barbero.name in correo.body


def test_el_correo_no_lleva_datos_financieros(escenario_cobro, mailoutbox):
    e = escenario_cobro
    enviar_enlace_de_evaluacion(cita_pagada(e).pk, ahora=AHORA)

    correo = mailoutbox[0]
    html = correo.alternatives[0][0]

    for texto in (correo.subject, correo.body, html):
        assert "25000" not in texto and "25.000" not in texto
        assert "recibo" not in texto.lower()


def test_el_enlace_es_el_perfil_y_no_lleva_identificadores(escenario_cobro):
    cita = cita_pagada(escenario_cobro)

    enlace = enlace_de_evaluacion()

    assert enlace == f"{ajustes.FRONTEND_URL}/perfil"
    assert str(cita.pk) not in enlace
    assert "?" not in enlace and "token" not in enlace


# --- Caso 2: envío único ------------------------------------------------------


def test_un_segundo_intento_no_envia_otro_correo(escenario_cobro, mailoutbox):
    cita = cita_pagada(escenario_cobro)
    enviar_enlace_de_evaluacion(cita.pk, ahora=AHORA)

    resultado = enviar_enlace_de_evaluacion(cita.pk, ahora=AHORA + timedelta(hours=1))

    assert resultado == ResultadoEnvio.OMITIDO
    assert len(mailoutbox) == 1
    assert EnvioEnlaceEvaluacion.objects.count() == 1
    assert envio_de(cita).attempts == 1


def test_un_envio_exitoso_nunca_se_reintenta(escenario_cobro, mailoutbox):
    cita = cita_pagada(escenario_cobro)
    registrar_envio(cita, Estado.SENT, hace=timedelta(days=1))

    assert not reintentar_envios(ahora=AHORA)
    assert len(mailoutbox) == 0


# --- Quién no recibe el enlace ------------------------------------------------


def test_el_visitante_no_tiene_correo_y_no_deja_registro(escenario_cobro, mailoutbox):
    cita = cita_pagada(escenario_cobro, visitante=True)

    resultado = enviar_enlace_de_evaluacion(cita.pk, ahora=AHORA)

    assert resultado == ResultadoEnvio.SIN_CANAL
    assert len(mailoutbox) == 0
    assert not EnvioEnlaceEvaluacion.objects.exists()


def test_un_cliente_sin_correo_no_recibe_nada(escenario_cobro, mailoutbox):
    e = escenario_cobro
    e.cliente.email = ""
    e.cliente.save(update_fields=["email"])

    resultado = enviar_enlace_de_evaluacion(cita_pagada(e).pk, ahora=AHORA)

    assert resultado == ResultadoEnvio.SIN_CANAL
    assert len(mailoutbox) == 0


def test_una_cita_sin_pagar_no_envia_el_enlace(escenario_cobro, mailoutbox):
    cita = escenario_cobro.crear_cita(estado=Cita.Estado.COMPLETED)

    resultado = enviar_enlace_de_evaluacion(cita.pk, ahora=AHORA)

    assert resultado == ResultadoEnvio.OMITIDO
    assert len(mailoutbox) == 0
    assert not EnvioEnlaceEvaluacion.objects.exists()


def test_una_cita_que_no_existe_se_omite(escenario_cobro, mailoutbox):
    assert enviar_enlace_de_evaluacion(999999, ahora=AHORA) == ResultadoEnvio.OMITIDO
    assert len(mailoutbox) == 0


# --- Caso 4: fallo del correo y reintentos ------------------------------------


def test_si_el_proveedor_falla_el_envio_queda_fallido(escenario_cobro, settings):
    con_proveedor_caido(settings)
    cita = cita_pagada(escenario_cobro)

    resultado = enviar_enlace_de_evaluacion(cita.pk, ahora=AHORA)

    assert resultado == ResultadoEnvio.FALLIDO
    envio = envio_de(cita)
    assert (envio.status, envio.attempts, envio.sent_at) == (Estado.FAILED, 1, None)
    assert envio.delivery.status == "failed"


def test_el_reintento_envia_el_correo_pasada_la_espera(
    escenario_cobro, settings, mailoutbox
):
    con_proveedor_caido(settings)
    cita = cita_pagada(escenario_cobro)
    enviar_enlace_de_evaluacion(cita.pk, ahora=AHORA)
    con_proveedor_sano(settings)

    resumen = reintentar_envios(ahora=AHORA + ESPERA_ENTRE_INTENTOS)

    assert resumen[ResultadoEnvio.ENVIADO] == 1
    assert len(mailoutbox) == 1
    envio = envio_de(cita)
    assert (envio.status, envio.attempts) == (Estado.SENT, 2)


def test_no_se_reintenta_antes_de_la_espera(escenario_cobro, settings, mailoutbox):
    con_proveedor_caido(settings)
    cita = cita_pagada(escenario_cobro)
    enviar_enlace_de_evaluacion(cita.pk, ahora=AHORA)
    con_proveedor_sano(settings)

    resumen = reintentar_envios(
        ahora=AHORA + ESPERA_ENTRE_INTENTOS - timedelta(seconds=1)
    )

    assert not resumen
    assert len(mailoutbox) == 0
    assert envio_de(cita).attempts == 1


def test_el_envio_se_abandona_tras_tres_intentos(escenario_cobro, settings):
    con_proveedor_caido(settings)
    cita = cita_pagada(escenario_cobro)
    enviar_enlace_de_evaluacion(cita.pk, ahora=AHORA)
    reintentar_envios(ahora=AHORA + ESPERA_ENTRE_INTENTOS * 1)
    reintentar_envios(ahora=AHORA + ESPERA_ENTRE_INTENTOS * 2)

    resumen = reintentar_envios(ahora=AHORA + ESPERA_ENTRE_INTENTOS * 3)

    assert not resumen
    envio = envio_de(cita)
    assert (envio.status, envio.attempts) == (Estado.FAILED, 3)


# --- Envío que se quedó enviando ----------------------------------------------


def test_un_envio_atascado_no_se_reenvia(escenario_cobro, mailoutbox):
    cita = cita_pagada(escenario_cobro)
    registrar_envio(cita, Estado.SENDING, hace=timedelta(hours=1))

    resultado = enviar_enlace_de_evaluacion(cita.pk, ahora=AHORA)

    assert resultado == ResultadoEnvio.OMITIDO
    assert not reintentar_envios(ahora=AHORA)
    assert len(mailoutbox) == 0
    assert envio_de(cita).attempts == 1


def test_cuenta_solo_los_envios_atascados_pasado_el_tiempo_de_reclamo(escenario_cobro):
    e = escenario_cobro
    registrar_envio(cita_pagada(e), Estado.SENDING, hace=VIGENCIA_DEL_RECLAMO)
    registrar_envio(cita_pagada(e), Estado.SENDING, hace=timedelta(minutes=5))
    registrar_envio(cita_pagada(e), Estado.SENT, hace=timedelta(days=1))

    assert contar_atascados(ahora=AHORA) == 1
