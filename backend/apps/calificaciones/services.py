"""Calificar citas y calcular la reputación de los barberos (HU-19 / SCRUM-99).

La reputación se calcula al consultar, a partir de las calificaciones: no se guarda
ningún puntaje, así que la lectura siguiente a una calificación ya la incluye.
"""

from collections import defaultdict

from django.db import IntegrityError, transaction
from django.db.models import Count, Sum
from django.utils import timezone

from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.barberos.models import Barbero
from apps.citas.models import Cita

from .models import Calificacion
from .reputacion import resumir_rating_publico, resumir_reputacion

ESTADOS_CALIFICABLES = (Cita.Estado.COMPLETED, Cita.Estado.PAID)


class CalificacionError(Exception):
    """Base de los errores de dominio de las calificaciones."""


class CitaNoEncontradaError(CalificacionError):
    pass


class EstadoNoCalificableError(CalificacionError):
    pass


class YaCalificadaError(CalificacionError):
    pass


def _cita_del_cliente(cita_id: int, usuario) -> Cita:
    """La cita del usuario, bloqueada; una ajena responde igual que una inexistente."""
    cita = Cita.objects.select_for_update().filter(pk=cita_id, client=usuario).first()
    if cita is None:
        raise CitaNoEncontradaError("La cita no existe.")
    return cita


def _validar_calificable(cita: Cita) -> None:
    if cita.status not in ESTADOS_CALIFICABLES:
        raise EstadoNoCalificableError("Solo puedes calificar citas finalizadas.")
    if Calificacion.objects.filter(appointment=cita).exists():
        raise YaCalificadaError("Esta cita ya fue calificada.")


@transaction.atomic
def calificar_cita(
    *, cita_id: int, usuario, estrellas: int, comentario: str = ""
) -> Calificacion:
    """Califica una cita finalizada del propio cliente, una sola vez.

    Con la cita bloqueada se comprueban propiedad, estado y que no esté calificada.
    El cliente y el barbero salen de la cita, nunca de la petición. Si dos
    peticiones coinciden, la restricción única de la base deja pasar solo una.
    """
    cita = _cita_del_cliente(cita_id, usuario)
    _validar_calificable(cita)
    try:
        with transaction.atomic():
            return Calificacion.objects.create(
                appointment=cita,
                client=usuario,
                barber_id=cita.barber_id,
                stars=estrellas,
                comment=comentario,
            )
    except IntegrityError as exc:
        raise YaCalificadaError("Esta cita ya fue calificada.") from exc


def _fila_anonima(calificacion: dict) -> dict:
    """Solo estrellas, comentario y día: nada que identifique al cliente ni a la cita."""
    momento = timezone.localtime(calificacion["created_at"], ZONA_HORARIA_BARBERIA)
    return {
        "stars": calificacion["stars"],
        "comment": calificacion["comment"],
        "date": momento.date(),
    }


def _calificaciones_por_barbero(barberos_ids: list[int]) -> dict[int, list[dict]]:
    """Calificaciones anónimas de cada barbero, de la más nueva a la más antigua."""
    filas = (
        Calificacion.objects.filter(barber_id__in=barberos_ids)
        .order_by("-created_at", "-pk")
        .values("barber_id", "stars", "comment", "created_at")
    )
    por_barbero: dict[int, list[dict]] = defaultdict(list)
    for fila in filas:
        por_barbero[fila["barber_id"]].append(_fila_anonima(fila))
    return por_barbero


def _reputacion(barbero: Barbero, calificaciones: list[dict]) -> dict:
    return {
        "barber_id": barbero.pk,
        "name": barbero.name,
        **resumir_reputacion(calificaciones),
    }


def reputacion_del_barbero(barbero: Barbero) -> dict:
    """Reputación del barbero; sin suficientes notas no muestra resultado."""
    calificaciones = _calificaciones_por_barbero([barbero.pk])[barbero.pk]
    return _reputacion(barbero, calificaciones)


def ratings_publicos(barberos_ids: list[int]) -> dict[int, dict]:
    """Rating público de cada barbero pedido, con una sola consulta agrupada.

    La base cuenta y suma las estrellas; aquí solo se dividen dos enteros por
    barbero. Quien no tiene notas no aparece en la consulta y cuenta como cero.
    """
    filas = (
        Calificacion.objects.filter(barber_id__in=barberos_ids)
        .values("barber_id")
        .annotate(cantidad=Count("pk"), suma=Sum("stars"))
        .order_by("barber_id")
    )
    totales = {fila["barber_id"]: (fila["cantidad"], fila["suma"]) for fila in filas}
    return {
        barbero_id: resumir_rating_publico(*totales.get(barbero_id, (0, 0)))
        for barbero_id in barberos_ids
    }


def reputaciones_de_barberia(barberia) -> list[dict]:
    """Reputación de cada barbero activo de la barbería, en una sola consulta de notas."""
    barberos = list(
        Barbero.objects.filter(barberia=barberia, is_active=True).order_by("name", "pk")
    )
    calificaciones = _calificaciones_por_barbero([barbero.pk for barbero in barberos])
    return [_reputacion(barbero, calificaciones[barbero.pk]) for barbero in barberos]
