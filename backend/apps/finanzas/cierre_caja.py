"""Consolidación diaria de caja y liquidación contable de comisiones (HU-15)."""

from datetime import date, datetime
from decimal import Decimal
from typing import TypedDict

from django.contrib.auth.models import AbstractBaseUser, AnonymousUser
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from apps.barberias.models import barberia_de
from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.usuarios.models import Rol, rol_de

from .models import CierreCaja, Comision, EstadoComision, Pago
from .services import FinanzasError, bloquear_barberia_financiera, listar_pagos_del_dia


class CajaSinMovimientosError(FinanzasError):
    """La fecha no tiene pagos definitivos elegibles."""


class FechaCierreInvalidaError(FinanzasError):
    """La fecha no corresponde a un día que pueda cerrarse."""


class ComisionesInconsistentesError(FinanzasError):
    """Una comisión no pertenece al mismo negocio que su pago y su barbero."""


class DetalleBarbero(TypedDict):
    barber_id: int
    barber_name: str
    amount: str


def desglose_del_cierre(cierre: CierreCaja) -> dict[str, Decimal]:
    """Donde esta el dinero de un cierre: efectivo, tarjeta y abonos previos.

    Los pagos de un cierre confirmado son inmutables, asi que se suman al consultar.
    """
    recibido = F("amount") - F("deposit_amount")
    totales = cierre.pagos.aggregate(
        cash_total=Sum(recibido, filter=Q(method=Pago.Metodo.CASH)),
        card_total=Sum(recibido, filter=Q(method=Pago.Metodo.CARD)),
        deposit_total=Sum("deposit_amount"),
    )
    return {clave: valor or Decimal("0") for clave, valor in totales.items()}


@transaction.atomic
def cerrar_caja(
    *,
    administrador: AbstractBaseUser | AnonymousUser,
    dia: date,
    ahora: datetime | None = None,
) -> CierreCaja:
    """Cierra un día local de Bogotá o devuelve su cierre si ya fue confirmado."""
    if rol_de(administrador) != Rol.ADMIN:
        raise PermissionDenied("Solo un administrador puede cerrar la caja.")
    barberia = barberia_de(administrador)
    if barberia is None:
        raise PermissionDenied("El administrador no pertenece a una barbería activa.")

    bloquear_barberia_financiera(barberia)
    existente = CierreCaja.objects.filter(barberia=barberia, dia=dia).first()
    if existente is not None:
        return existente

    momento = ahora or timezone.now()
    if dia > timezone.localdate(momento, ZONA_HORARIA_BARBERIA):
        raise FechaCierreInvalidaError("No se puede cerrar un día futuro.")

    pagos = listar_pagos_del_dia(barberia, dia).filter(cierre__isnull=True)
    total_ingresos = pagos.aggregate(total=Sum("amount"))["total"]
    if total_ingresos is None:
        raise CajaSinMovimientosError("No hay pagos para cerrar en esta fecha.")

    comisiones = Comision.objects.filter(
        payment__in=pagos, status=EstadoComision.PENDING
    )
    filas = comisiones.order_by(
        "barber_id", "-payment__paid_at", "-payment_id"
    ).values_list(
        "barber_id",
        "payment__barber_name",
        "commission_amount",
        "barberia_id",
        "barber__barberia_id",
    )
    nombres: dict[int, str] = {}
    importes: dict[int, Decimal] = {}
    for barbero_id, nombre, importe, negocio_comision, negocio_barbero in filas:
        if negocio_comision != barberia.pk or negocio_barbero != barberia.pk:
            raise ComisionesInconsistentesError(
                "La comisión y el pago son de negocios distintos."
            )
        nombres.setdefault(barbero_id, nombre)
        importes[barbero_id] = importes.get(barbero_id, Decimal("0")) + importe

    detalle: list[DetalleBarbero] = [
        {
            "barber_id": barbero_id,
            "barber_name": nombres[barbero_id],
            "amount": str(importe),
        }
        for barbero_id, importe in importes.items()
    ]
    cierre = CierreCaja.objects.create(
        barberia=barberia,
        administrador=administrador,
        dia=dia,
        cerrado_at=momento,
        total_ingresos=total_ingresos,
        total_comisiones=sum(importes.values(), Decimal("0")),
        comisiones_por_barbero=detalle,
    )
    pagos.update(cierre=cierre)
    Comision.objects.filter(
        barberia=barberia, payment__cierre=cierre, status=EstadoComision.PENDING
    ).update(cierre=cierre, status=EstadoComision.SETTLED, updated_at=momento)
    cierre.confirmado = True
    cierre.save(update_fields=["confirmado"])
    return cierre
