from datetime import datetime
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.citas.models import BloqueoAgenda, Cita

from .models import Abono, EstadoAbono
from .pasarela import PasarelaPagos, PasarelaSimulada


@transaction.atomic
def crear_abono(
    *,
    cita_id: int,
    barberia_id: int,
    monto: Decimal,
    expira_en: datetime,
    pasarela: PasarelaPagos | None = None,
) -> Abono:
    """Punto de integración para la reserva que ya determinó monto y retención."""
    cita = Cita.objects.select_for_update().get(pk=cita_id, barberia_id=barberia_id)
    existente = Abono.objects.filter(cita=cita).first()
    if existente is not None:
        if existente.amount != monto or existente.expires_at != expira_en:
            raise ValidationError("La cita ya tiene un abono con otros datos.")
        return existente

    if cita.client_id is None or cita.status != Cita.Estado.PENDING:
        raise ValidationError("La cita no puede iniciar un abono.")
    if not monto.is_finite() or not 0 < monto <= cita.price:
        raise ValidationError("El monto del abono no es válido.")
    if timezone.is_naive(expira_en) or not timezone.now() < expira_en <= cita.start_at:
        raise ValidationError("La retención debe vencer antes de que inicie la cita.")

    abono = Abono(cita=cita, amount=monto, expires_at=expira_en)
    abono.full_clean(exclude=["reference"])
    adaptador = pasarela if pasarela is not None else PasarelaSimulada()
    abono.reference = adaptador.crear_cobro(cita_id=cita.pk, monto=monto)
    abono.save()
    cita.status = Cita.Estado.AWAITING_DEPOSIT
    cita.save(update_fields=["status", "updated_at"])
    return abono


@transaction.atomic
def aplicar_resultado(
    referencia: str, estado: EstadoAbono, *, ahora: datetime | None = None
) -> Abono:
    if estado not in (EstadoAbono.APPROVED, EstadoAbono.REJECTED, EstadoAbono.EXPIRED):
        raise ValueError("El estado informado no es un resultado de pago.")

    # Adquirir los bloqueos en el mismo orden que al crear el abono.
    candidato = Abono.objects.only("cita_id").get(reference=referencia)
    cita = Cita.objects.select_for_update().get(pk=candidato.cita_id)
    abono = Abono.objects.select_for_update().get(pk=candidato.pk)
    if abono.status != EstadoAbono.PENDING:
        return abono

    momento = ahora if ahora is not None else timezone.now()
    retenida = cita.status == Cita.Estado.AWAITING_DEPOSIT
    if not retenida or momento >= min(abono.expires_at, cita.start_at):
        estado = EstadoAbono.EXPIRED
    elif estado == EstadoAbono.APPROVED:
        bloqueos = BloqueoAgenda.objects.solapados(
            cita.barber, cita.start_at, cita.end_at
        )
        if bloqueos.exists():
            estado = EstadoAbono.REJECTED

    if retenida:
        if estado == EstadoAbono.APPROVED:
            cita.status = Cita.Estado.CONFIRMED
            cita.save(update_fields=["status", "updated_at"])
        else:
            cita.status = Cita.Estado.CANCELLED
            cita.cancelled_at = momento
            cita.save(update_fields=["status", "cancelled_at", "updated_at"])

    abono.status = estado
    abono.save(update_fields=["status"])
    return abono


def expirar_abonos(*, ahora: datetime | None = None) -> None:
    momento = ahora if ahora is not None else timezone.now()
    referencias = list(
        Abono.objects.filter(status=EstadoAbono.PENDING, expires_at__lte=momento)
        .order_by("expires_at", "pk")
        .values_list("reference", flat=True)
    )
    for referencia in referencias:
        aplicar_resultado(referencia, EstadoAbono.EXPIRED, ahora=momento)
