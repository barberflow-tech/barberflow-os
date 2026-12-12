"""Enlace para calificar el servicio, enviado una sola vez tras el cobro (HU-18 / SCRUM-120).

El enlace lleva al perfil del cliente, donde ya está el botón «Calificar» de SCRUM-99:
no lleva ningún identificador ni token, y calificar sigue exigiendo sesión y que la
cita sea del propio cliente. Solo reciben el correo los clientes con cuenta; un
visitante no tiene correo y no puede calificar.

Sin duplicados, en tres capas: (1) la cita se procesa con su fila bloqueada
(SKIP LOCKED), así que dos procesos no la reclaman a la vez; (2) el estado del envío
se guarda en la base y solo se reclama lo pendiente o lo fallido; (3)
`EnvioEnlaceEvaluacion` tiene la cita como clave única.

El correo se envía fuera de la transacción de reclamo y después de confirmado el
cobro. Un fallo del proveedor deja el envío `FAILED` y se reintenta con
`reintentar_envios`, con un máximo de intentos y una espera entre ellos. Un envío
que se quedó `SENDING` (el proceso murió) no se reenvía: no se sabe si el correo
salió, y Jira pide uno solo. `contar_atascados` permite revisarlos.
"""

import logging
from collections import Counter
from datetime import datetime, timedelta

from django.conf import settings
from django.db import DatabaseError, models, transaction
from django.utils import timezone
from django.utils.html import escape

from apps.citas.models import Cita
from apps.citas.services import _correo_de
from apps.notificaciones.models import EmailDelivery
from apps.notificaciones.services import send_notification_email

from .models import EnvioEnlaceEvaluacion

logger = logging.getLogger(__name__)

Estado = EnvioEnlaceEvaluacion.Estado

MAXIMO_DE_INTENTOS = 3
ESPERA_ENTRE_INTENTOS = timedelta(minutes=10)
# Un envío que sigue `SENDING` pasado este tiempo se considera atascado.
VIGENCIA_DEL_RECLAMO = timedelta(minutes=15)


class ResultadoEnvio(models.TextChoices):
    """Qué pasó al procesar una cita."""

    ENVIADO = "ENVIADO", "Enviado"
    FALLIDO = "FALLIDO", "Fallido"
    SIN_CANAL = "SIN_CANAL", "Sin correo"
    OMITIDO = "OMITIDO", "Omitido"
    ERROR = "ERROR", "Error de base de datos"


def enlace_de_evaluacion() -> str:
    """Página donde el cliente califica sus citas pagadas: su perfil."""
    return f"{settings.FRONTEND_URL}/perfil"


def _mensaje(cita: Cita) -> tuple[str, str, str]:
    """Asunto, texto y HTML del correo: solo servicio y barbero, nada financiero."""
    servicio, barbero = cita.service.name, cita.barber.name
    enlace = enlace_de_evaluacion()
    asunto = f"¿Cómo te fue con tu {servicio}?"
    texto = (
        f"Hola,\n\nGracias por visitarnos. Tu {servicio} con {barbero} ya quedó "
        "registrado.\n\nCuéntanos cómo te fue: entra a tu perfil y pulsa "
        f"«Calificar» en la cita.\n{enlace}"
    )
    html = (
        '<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto">'
        f"<h2>¿Cómo te fue con tu {escape(servicio)}?</h2>"
        f"<p>Gracias por visitarnos. Tu {escape(servicio)} con {escape(barbero)} "
        "ya quedó registrado.</p>"
        f'<p><a href="{escape(enlace)}">Calificar mi cita</a></p></div>'
    )
    return asunto, texto, html


def _cita_pagada(cita_id: int) -> Cita | None:
    """La cita pagada con su fila bloqueada; None si no existe o la tiene otro proceso."""
    return (
        Cita.objects.select_for_update(skip_locked=True, of=("self",))
        .select_related("client", "service", "barber")
        .filter(pk=cita_id, status=Cita.Estado.PAID)
        .first()
    )


def _puede_reclamarse(envio: EnvioEnlaceEvaluacion, ahora: datetime) -> bool:
    """Solo se reclama lo pendiente, o un fallo con intentos y espera cumplidos."""
    if envio.status == Estado.PENDING:
        return True
    if envio.status != Estado.FAILED:
        return False
    espera_cumplida = ahora - envio.claimed_at >= ESPERA_ENTRE_INTENTOS
    return envio.attempts < MAXIMO_DE_INTENTOS and espera_cumplida


def _reclamar_envio(
    cita_id: int, ahora: datetime
) -> EnvioEnlaceEvaluacion | ResultadoEnvio:
    """Reserva el envío en una transacción corta, o dice por qué no hay que enviar."""
    with transaction.atomic():
        cita = _cita_pagada(cita_id)
        if cita is None:
            return ResultadoEnvio.OMITIDO
        if not _correo_de(cita):
            return ResultadoEnvio.SIN_CANAL
        envio, _ = EnvioEnlaceEvaluacion.objects.get_or_create(appointment=cita)
        if not _puede_reclamarse(envio, ahora):
            return ResultadoEnvio.OMITIDO
        envio.status = Estado.SENDING
        envio.claimed_at = ahora
        envio.attempts += 1
        envio.save(update_fields=["status", "claimed_at", "attempts"])
        envio.appointment = cita
        return envio


def _enviar_y_cerrar(envio: EnvioEnlaceEvaluacion) -> ResultadoEnvio:
    """Envía el correo y deja el resultado en el registro del envío."""
    cita = envio.appointment
    asunto, texto, html = _mensaje(cita)
    entrega = send_notification_email(
        recipient=_correo_de(cita), subject=asunto, body=texto, html_body=html
    )
    envio.delivery = entrega
    aceptado = entrega.status == EmailDelivery.Status.SENT
    envio.status = Estado.SENT if aceptado else Estado.FAILED
    envio.sent_at = (entrega.sent_at or timezone.now()) if aceptado else None
    envio.save(update_fields=["status", "sent_at", "delivery"])
    return ResultadoEnvio.ENVIADO if aceptado else ResultadoEnvio.FALLIDO


def enviar_enlace_de_evaluacion(
    cita_id: int, *, ahora: datetime | None = None
) -> ResultadoEnvio:
    """Envía el enlace de una cita pagada a su cliente, como máximo una vez.

    `ahora` lo inyectan las pruebas para simular el paso del tiempo.
    """
    reclamado = _reclamar_envio(cita_id, ahora or timezone.now())
    if isinstance(reclamado, ResultadoEnvio):
        return reclamado
    return _enviar_y_cerrar(reclamado)


def avisar_cobro(cita_id: int) -> None:
    """Envía el enlace tras un cobro confirmado sin que un fallo llegue al cajero.

    Se llama después de confirmar el pago: ningún error de aquí puede deshacerlo
    ni cambiar la respuesta del cobro, así que se registra y se sigue.
    """
    try:
        enviar_enlace_de_evaluacion(cita_id)
    except Exception:
        logger.exception("No se pudo enviar el enlace de la cita %s", cita_id)


def _envios_a_reintentar(ahora: datetime) -> list[int]:
    """Citas con un envío fallido que ya cumplió la espera y aún tiene intentos."""
    fallidos = EnvioEnlaceEvaluacion.objects.filter(
        status=Estado.FAILED,
        attempts__lt=MAXIMO_DE_INTENTOS,
        claimed_at__lte=ahora - ESPERA_ENTRE_INTENTOS,
    )
    return list(
        fallidos.order_by("claimed_at", "pk").values_list("appointment_id", flat=True)
    )


def reintentar_envios(*, ahora: datetime | None = None) -> Counter:
    """Reintenta los envíos fallidos y cuenta los resultados por tipo.

    Es seguro ejecutarlo cuantas veces se quiera: cada envío se reclama con su
    cita bloqueada y solo si ya cumplió la espera. Un error de base de datos en
    una cita se registra, se cuenta y no impide procesar las demás.
    """
    momento = ahora or timezone.now()
    resumen = Counter()
    for cita_id in _envios_a_reintentar(momento):
        try:
            resultado = enviar_enlace_de_evaluacion(cita_id, ahora=momento)
        except DatabaseError:
            logger.exception("Fallo al reintentar el enlace de la cita %s", cita_id)
            resultado = ResultadoEnvio.ERROR
        resumen[resultado] += 1
    return resumen


def contar_atascados(*, ahora: datetime | None = None) -> int:
    """Envíos que siguen `SENDING` pasado el tiempo de reclamo: hay que revisarlos."""
    limite = (ahora or timezone.now()) - VIGENCIA_DEL_RECLAMO
    return EnvioEnlaceEvaluacion.objects.filter(
        status=Estado.SENDING, claimed_at__lte=limite
    ).count()
