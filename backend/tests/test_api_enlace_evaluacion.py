"""El enlace de evaluación a través del cobro real, POST /api/v1/payments (SCRUM-120).

Un cobro confirmado envía el enlace una sola vez; un cobro que falla no envía nada;
y un fallo del correo nunca deshace el pago. También cubre la regresión de HU-11
(estado PAID, recibo y sin doble cobro) con el envío ya enganchado al cobro.
"""

from datetime import timedelta
from unittest import mock

import pytest
from django.utils import timezone

from apps.calificaciones.models import EnvioEnlaceEvaluacion
from apps.calificaciones.services_enlace import (
    ESPERA_ENTRE_INTENTOS,
    enlace_de_evaluacion,
    reintentar_envios,
)
from apps.citas.models import Cita
from apps.finanzas.models import Pago

PAGOS = "/api/v1/payments"
Estado = EnvioEnlaceEvaluacion.Estado


def cobrar(api_de, e, cita, metodo="CASH"):
    cuerpo = {"appointment": cita.pk, "method": metodo}
    return api_de(e.admin).post(PAGOS, cuerpo, format="json")


def envio_de(cita) -> EnvioEnlaceEvaluacion:
    return EnvioEnlaceEvaluacion.objects.get(appointment=cita)


def con_proveedor_caido(settings) -> None:
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST, settings.EMAIL_PORT = "localhost", 1


# --- Caso 1: envío exitoso ----------------------------------------------------


def test_el_cobro_envia_el_enlace_y_registra_el_envio(
    escenario_cobro, api_de, mailoutbox
):
    e = escenario_cobro
    cita = e.crear_cita()

    respuesta = cobrar(api_de, e, cita)

    assert respuesta.status_code == 201
    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == [e.cliente.email]
    assert enlace_de_evaluacion() in mailoutbox[0].body
    envio = envio_de(cita)
    assert (envio.status, envio.attempts) == (Estado.SENT, 1)
    assert envio.delivery.status == "sent"


def test_el_cobro_con_tarjeta_tambien_envia_el_enlace(
    escenario_cobro, api_de, mailoutbox
):
    e = escenario_cobro

    respuesta = cobrar(api_de, e, e.crear_cita(), metodo="CARD")

    assert respuesta.status_code == 201
    assert len(mailoutbox) == 1


def test_el_visitante_paga_sin_correo_y_sin_registro(
    escenario_cobro, api_de, mailoutbox
):
    e = escenario_cobro

    respuesta = cobrar(api_de, e, e.crear_cita(visitante=True))

    assert respuesta.status_code == 201
    assert len(mailoutbox) == 0
    assert not EnvioEnlaceEvaluacion.objects.exists()


# --- Caso 2: envío único ------------------------------------------------------


def test_repetir_el_cobro_no_envia_otro_enlace(escenario_cobro, api_de, mailoutbox):
    e = escenario_cobro
    cita = e.crear_cita()
    cobrar(api_de, e, cita)

    repetido = cobrar(api_de, e, cita)

    assert repetido.status_code == 409
    assert repetido.data["code"] == "payment_already_registered"
    assert len(mailoutbox) == 1
    assert EnvioEnlaceEvaluacion.objects.filter(appointment=cita).count() == 1
    assert envio_de(cita).attempts == 1


# --- Caso 3: pago fallido -----------------------------------------------------


@pytest.mark.parametrize(
    "estado", [Cita.Estado.PENDING, Cita.Estado.CONFIRMED, Cita.Estado.CANCELLED]
)
def test_una_cita_no_cobrable_no_envia_nada(
    escenario_cobro, api_de, mailoutbox, estado
):
    e = escenario_cobro
    cita = e.crear_cita(estado=estado)

    respuesta = cobrar(api_de, e, cita)

    assert respuesta.status_code == 409
    assert len(mailoutbox) == 0
    assert not EnvioEnlaceEvaluacion.objects.exists()
    assert not Pago.objects.exists()


def test_un_metodo_de_pago_invalido_no_envia_nada(escenario_cobro, api_de, mailoutbox):
    e = escenario_cobro
    cita = e.crear_cita()

    respuesta = cobrar(api_de, e, cita, metodo="CRIPTO")

    assert respuesta.status_code == 400
    assert len(mailoutbox) == 0
    assert not EnvioEnlaceEvaluacion.objects.exists()
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.COMPLETED


def test_cobrar_una_cita_inexistente_no_envia_nada(escenario_cobro, api_de, mailoutbox):
    e = escenario_cobro
    cuerpo = {"appointment": 999999, "method": "CASH"}

    respuesta = api_de(e.admin).post(PAGOS, cuerpo, format="json")

    assert respuesta.status_code == 404
    assert len(mailoutbox) == 0
    assert not EnvioEnlaceEvaluacion.objects.exists()


def test_un_usuario_sin_permiso_no_cobra_ni_envia_nada(
    escenario_cobro, api_de, mailoutbox
):
    e = escenario_cobro
    cita = e.crear_cita()

    respuesta = api_de(e.cliente).post(
        PAGOS, {"appointment": cita.pk, "method": "CASH"}, format="json"
    )

    assert respuesta.status_code == 403
    assert len(mailoutbox) == 0
    assert not EnvioEnlaceEvaluacion.objects.exists()


def test_sin_sesion_no_se_cobra_ni_se_envia_nada(escenario_cobro, api_de, mailoutbox):
    cita = escenario_cobro.crear_cita()

    respuesta = api_de().post(
        PAGOS, {"appointment": cita.pk, "method": "CASH"}, format="json"
    )

    assert respuesta.status_code in (401, 403)
    assert len(mailoutbox) == 0


# --- Caso 4: fallo del correo -------------------------------------------------


def test_si_el_correo_falla_el_pago_sigue_confirmado(escenario_cobro, api_de, settings):
    con_proveedor_caido(settings)
    e = escenario_cobro
    cita = e.crear_cita()

    respuesta = cobrar(api_de, e, cita)

    assert respuesta.status_code == 201
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.PAID
    assert Pago.objects.filter(appointment=cita).count() == 1
    envio = envio_de(cita)
    assert (envio.status, envio.attempts, envio.sent_at) == (Estado.FAILED, 1, None)
    assert envio.delivery.status == "failed"


def test_un_error_inesperado_del_envio_no_deshace_el_pago(
    escenario_cobro, api_de, mailoutbox, caplog
):
    e = escenario_cobro
    cita = e.crear_cita()
    ruta = "apps.calificaciones.services_enlace.enviar_enlace_de_evaluacion"

    with mock.patch(ruta, side_effect=RuntimeError("se cayó")):
        respuesta = cobrar(api_de, e, cita)

    assert respuesta.status_code == 201
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.PAID
    assert Pago.objects.filter(appointment=cita).count() == 1
    assert len(mailoutbox) == 0
    assert "No se pudo enviar el enlace" in caplog.text


def test_el_envio_fallido_se_recupera_despues_sin_duplicar(
    escenario_cobro, api_de, settings, mailoutbox
):
    con_proveedor_caido(settings)
    e = escenario_cobro
    cita = e.crear_cita()
    cobrar(api_de, e, cita)
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    despues = timezone.now() + ESPERA_ENTRE_INTENTOS + timedelta(seconds=1)

    reintentar_envios(ahora=despues)

    assert len(mailoutbox) == 1
    assert envio_de(cita).status == Estado.SENT
    assert Pago.objects.filter(appointment=cita).count() == 1


# --- Caso 13: regresión HU-11 -------------------------------------------------


def test_el_cobro_sigue_marcando_pagada_y_genera_el_recibo(
    escenario_cobro, api_de, mailoutbox
):
    e = escenario_cobro
    cita = e.crear_cita()

    respuesta = cobrar(api_de, e, cita)

    assert respuesta.status_code == 201
    cita.refresh_from_db()
    assert cita.status == Cita.Estado.PAID
    pago = Pago.objects.get(appointment=cita)
    assert pago.amount == cita.price
    recibo = api_de(e.admin).get(f"{PAGOS}/{pago.pk}/receipt")
    assert recibo.status_code == 200
    assert recibo.data["receipt_code"]


def test_la_respuesta_del_cobro_no_menciona_el_envio(escenario_cobro, api_de):
    e = escenario_cobro

    respuesta = cobrar(api_de, e, e.crear_cita())

    assert {"id", "receipt_code", "amount", "method"} <= set(respuesta.data)
    assert "evaluacion" not in str(respuesta.data).lower()


def test_no_hay_doble_cobro_ni_doble_pago(escenario_cobro, api_de):
    e = escenario_cobro
    cita = e.crear_cita()

    cobrar(api_de, e, cita)
    cobrar(api_de, e, cita)

    assert Pago.objects.filter(appointment=cita).count() == 1
