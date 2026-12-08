"""Ficha del cliente: visitas anteriores y notas internas (HU-17, SCRUM-117)."""

from django.contrib.auth.models import AbstractBaseUser
from django.db.models import QuerySet
from django.utils import timezone

from apps.barberias.models import Barberia
from apps.barberos.models import Barbero

from .models import Cita, NotaCliente

# Solo las visitas que ocurrieron cuentan como "servicios tomados".
ESTADOS_VISITA = (Cita.Estado.COMPLETED, Cita.Estado.PAID)


class ClienteNoEncontradoError(Exception):
    """El cliente no existe o quien consulta no lo atiende (no se dice cual)."""


def obtener_cliente(
    cliente_id: int, barberia: Barberia, barbero: Barbero | None = None
) -> AbstractBaseUser:
    """Cliente con cuenta que tiene citas vigentes en la barberia.

    Con `barbero`, ademas debe tener alguna cita asignada a el. Sin `barbero`
    consulta el administrador, que ve a todos los de su barberia.
    """
    citas = Cita.objects.filter(barberia=barberia, client_id=cliente_id).exclude(
        status__in=(Cita.Estado.CANCELLED, Cita.Estado.AWAITING_DEPOSIT)
    )
    if barbero is not None:
        citas = citas.filter(barber=barbero)
    cita = citas.select_related("client__perfil").first()
    if cita is None:
        raise ClienteNoEncontradoError("No encontramos al cliente.")
    return cita.client


def listar_visitas(cliente: AbstractBaseUser, barberia: Barberia) -> QuerySet[Cita]:
    return (
        Cita.objects.filter(
            barberia=barberia,
            client=cliente,
            status__in=ESTADOS_VISITA,
            start_at__lte=timezone.now(),
        )
        .select_related("service")
        .order_by("-start_at", "-pk")
    )


def listar_notas(
    cliente: AbstractBaseUser, barberia: Barberia
) -> QuerySet[NotaCliente]:
    return NotaCliente.objects.filter(barberia=barberia, client=cliente)
