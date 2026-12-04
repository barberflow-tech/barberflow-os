"""Consultas de nómina sobre las comisiones registradas al cobrar."""

from datetime import date

from django.db.models import Count, Q, QuerySet, Sum
from django.db.models.functions import TruncDate

from apps.barberias.models import Barberia
from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.barberos.models import Barbero

from .models import Comision, EstadoComision


def _fecha_local(campo: str):
    return TruncDate(campo, tzinfo=ZONA_HORARIA_BARBERIA)


def _rango(desde: date | None, hasta: date | None) -> Q:
    filtro = Q()
    if desde is not None:
        filtro &= Q(fecha_pago__gte=desde)
    if hasta is not None:
        filtro &= Q(fecha_pago__lte=hasta)
    return filtro


def listar_nomina(
    barberia: Barberia, *, desde: date | None = None, hasta: date | None = None
) -> QuerySet[Barbero]:
    local = Q(comisiones__barberia=barberia, comisiones__payment__barberia=barberia)
    pendientes = local & Q(comisiones__status=EstadoComision.PENDING)
    periodo = local & _rango(desde, hasta)
    return (
        Barbero.objects.filter(barberia=barberia)
        .alias(fecha_pago=_fecha_local("comisiones__payment__paid_at"))
        .annotate(
            pending_balance=Sum(
                "comisiones__commission_amount", filter=pendientes, default=0
            ),
            period_total=Sum(
                "comisiones__commission_amount", filter=periodo, default=0
            ),
            services_count=Count("comisiones", filter=periodo),
        )
        .order_by("name", "pk")
    )


def listar_comisiones(
    barbero: Barbero, *, desde: date | None = None, hasta: date | None = None
) -> QuerySet[Comision]:
    return (
        Comision.objects.filter(
            barber=barbero,
            barberia_id=barbero.barberia_id,
            payment__barberia_id=barbero.barberia_id,
        )
        .alias(fecha_pago=_fecha_local("payment__paid_at"))
        .filter(_rango(desde, hasta))
        .select_related("payment")
        .order_by("-payment__paid_at", "-pk")
    )
