"""Casos de uso del abono SmartGuard (HU-20, SCRUM-92).

Orden de bloqueos de todo el modulo: cita -> abono. `crear_cita` toma antes la
fila del barbero y `reprogramar_cita` toma la cita y luego el barbero, asi que la
expiracion que corre dentro de esas transacciones salta (SKIP LOCKED) las citas
ocupadas en vez de esperarlas: nunca puede formar un ciclo de espera.
"""

from datetime import datetime
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.citas.models import BloqueoAgenda, Cita

from .models import Abono, EstadoAbono, OrigenAbono
from .pasarela import PasarelaPagos, PasarelaSimulada


class AbonoError(Exception):
    """Error de negocio al gestionar un abono."""


class AbonoNoEncontradoError(AbonoError):
    """La referencia no existe o es de otra barberia (no se revela cual)."""


class AbonoNoRegistrableError(AbonoError):
    """El abono ya se cerro (rechazado, expirado o cancelado): no se registra."""


class AbonoVencidoError(AbonoError):
    """El plazo de la retencion ya paso: la franja se libera, no se confirma."""


def _vencimiento(abono: Abono, cita: Cita) -> datetime:
    """La retencion termina al vencer el plazo o al empezar la cita, lo que ocurra antes."""
    return min(abono.expires_at, cita.start_at)


@transaction.atomic
def crear_abono(
    *,
    cita_id: int,
    barberia_id: int,
    monto: Decimal,
    expira_en: datetime,
    puntaje: int | None = None,
    pasarela: PasarelaPagos | None = None,
) -> Abono:
    """Retiene la franja de la cita PENDING: pide el cobro y la deja en espera de abono.

    `puntaje` es el riesgo del cliente que exigio el abono; se congela en el abono.
    """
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

    abono = Abono(cita=cita, amount=monto, expires_at=expira_en, risk_score=puntaje)
    abono.full_clean(exclude=["reference"])
    adaptador = pasarela if pasarela is not None else PasarelaSimulada()
    abono.reference = adaptador.crear_cobro(cita_id=cita.pk, monto=monto)
    abono.save()
    cita.status = Cita.Estado.AWAITING_DEPOSIT
    cita.save(update_fields=["status", "updated_at"])
    return abono


def _aplicar_estado(
    cita: Cita, abono: Abono, estado: EstadoAbono, momento: datetime
) -> Abono:
    """Cierra el abono PENDING con `estado`; cita y abono deben venir ya bloqueados.

    Un resultado tardio (plazo vencido o cita ya no retenida) cuenta como EXPIRED.
    Aprobar confirma la cita, salvo que un bloqueo de agenda haya tomado el horario:
    entonces se rechaza. Rechazar o expirar cancela la cita SIN marcarla tardia, y
    con eso libera la franja.
    """
    if abono.status != EstadoAbono.PENDING:
        return abono

    retenida = cita.status == Cita.Estado.AWAITING_DEPOSIT
    if not retenida or momento >= _vencimiento(abono, cita):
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
    abono.save(update_fields=["status", "source", "registered_by"])
    return abono


@transaction.atomic
def aplicar_resultado(
    referencia: str, estado: EstadoAbono, *, ahora: datetime | None = None
) -> Abono:
    """Aplica el resultado que informa la pasarela (o la expiracion) a un abono."""
    if estado not in (EstadoAbono.APPROVED, EstadoAbono.REJECTED, EstadoAbono.EXPIRED):
        raise ValueError("El estado informado no es un resultado de pago.")

    # Adquirir los bloqueos en el mismo orden que al crear el abono.
    candidato = Abono.objects.only("cita_id").get(reference=referencia)
    cita = Cita.objects.select_for_update().get(pk=candidato.cita_id)
    abono = Abono.objects.select_for_update().get(pk=candidato.pk)
    momento = ahora if ahora is not None else timezone.now()
    return _aplicar_estado(cita, abono, estado, momento)


def expirar_abonos(*, ahora: datetime | None = None) -> int:
    """Expira todos los abonos vencidos y libera sus franjas; devuelve cuantos.

    Es lo que corre el comando periodico `expirar_abonos`. Es idempotente: un
    abono ya cerrado no se vuelve a tocar.
    """
    momento = ahora if ahora is not None else timezone.now()
    referencias = list(
        Abono.objects.filter(status=EstadoAbono.PENDING, expires_at__lte=momento)
        .order_by("expires_at", "pk")
        .values_list("reference", flat=True)
    )
    expiradas = 0
    for referencia in referencias:
        abono = aplicar_resultado(referencia, EstadoAbono.EXPIRED, ahora=momento)
        expiradas += abono.status == EstadoAbono.EXPIRED
    return expiradas


def expirar_retenciones_vencidas(
    *,
    barbero_id: int | None = None,
    cliente_id: int | None = None,
    ahora: datetime | None = None,
) -> int:
    """Libera las retenciones vencidas de un barbero o de un cliente, sin esperar al job.

    Es la capa perezosa de la expiracion: `crear_cita` la llama antes de revisar la
    agenda, asi una franja vencida nunca queda ocupada aunque el job no haya corrido.
    Una cita que otra transaccion tiene bloqueada se salta (SKIP LOCKED): no se
    espera, para no formar un ciclo con `reprogramar_cita` (cita -> barbero).
    """
    momento = ahora if ahora is not None else timezone.now()
    vencidas = Abono.objects.filter(
        status=EstadoAbono.PENDING,
        expires_at__lte=momento,
        cita__status=Cita.Estado.AWAITING_DEPOSIT,
    )
    if barbero_id is not None:
        vencidas = vencidas.filter(cita__barber_id=barbero_id)
    if cliente_id is not None:
        vencidas = vencidas.filter(cita__client_id=cliente_id)
    cita_ids = list(vencidas.values_list("cita_id", flat=True))

    expiradas = 0
    if not cita_ids:
        return expiradas
    with transaction.atomic():
        citas = (
            Cita.objects.select_for_update(skip_locked=True)
            .filter(pk__in=cita_ids)
            .order_by("pk")
        )
        for cita in citas:
            abono = Abono.objects.select_for_update().get(cita=cita)
            if abono.status == EstadoAbono.PENDING:
                _aplicar_estado(cita, abono, EstadoAbono.EXPIRED, momento)
                expiradas += 1
    return expiradas


def cancelar_retencion(cita: Cita, momento: datetime) -> Abono | None:
    """Cierra el abono de una cita en espera que el cliente cancela (HU-20).

    La cita ya viene bloqueada por `cancelar_cita` (orden cita -> abono) y es ese
    llamador quien la cancela. Con el plazo ya vencido cuenta como expiracion; si
    no, como cancelacion del cliente. Un pago que llegue despues no la revive.
    """
    abono = Abono.objects.select_for_update().filter(cita=cita).first()
    if abono is None or abono.status != EstadoAbono.PENDING:
        return abono
    vencido = momento >= _vencimiento(abono, cita)
    abono.status = EstadoAbono.EXPIRED if vencido else EstadoAbono.CANCELLED
    abono.save(update_fields=["status"])
    return abono


@transaction.atomic
def cancelar_pago(referencia: str, *, ahora: datetime | None = None) -> Abono:
    """El cliente abandona el pago: libera la franja sin penalizarlo (SCRUM-95).

    Solo actua sobre un abono PENDING con la cita todavia retenida, y lo decide con
    ambas filas bloqueadas: si un pago aprobado llego antes, la cita confirmada no
    se toca (por eso no se reutiliza `cancelar_cita`, que la cancelaria).
    """
    candidato = Abono.objects.only("cita_id").get(reference=referencia)
    cita = Cita.objects.select_for_update().get(pk=candidato.cita_id)
    abono = Abono.objects.select_for_update().get(pk=candidato.pk)
    if abono.status != EstadoAbono.PENDING:
        return abono

    momento = ahora if ahora is not None else timezone.now()
    if cita.status != Cita.Estado.AWAITING_DEPOSIT:
        return _aplicar_estado(cita, abono, EstadoAbono.EXPIRED, momento)

    abono = cancelar_retencion(cita, momento)
    cita.status = Cita.Estado.CANCELLED
    cita.cancelled_at = momento
    cita.save(update_fields=["status", "cancelled_at", "updated_at"])
    return abono


@transaction.atomic
def registrar_abono_manual(
    *,
    referencia: str,
    barberia,
    administrador,
    ahora: datetime | None = None,
) -> Abono:
    """El administrador registra un abono recibido fuera de la pasarela.

    Confirma la cita igual que una aprobacion de la pasarela y deja constancia de
    quien lo registro. Es idempotente: registrar un abono ya aprobado lo devuelve
    sin cambios. La referencia de otra barberia se trata como inexistente. Si un
    bloqueo de agenda tomo el horario, el abono queda REJECTED (ver `_aplicar_estado`).
    """
    candidato = (
        Abono.objects.filter(reference=referencia, cita__barberia=barberia)
        .only("cita_id")
        .first()
    )
    if candidato is None:
        raise AbonoNoEncontradoError("El abono no existe.")

    cita = Cita.objects.select_for_update().get(pk=candidato.cita_id)
    abono = Abono.objects.select_for_update().get(pk=candidato.pk)
    if abono.status == EstadoAbono.APPROVED:
        return abono
    if abono.status != EstadoAbono.PENDING:
        estado = abono.get_status_display().lower()
        raise AbonoNoRegistrableError(f"El abono ya está {estado}.")

    momento = ahora if ahora is not None else timezone.now()
    retenida = cita.status == Cita.Estado.AWAITING_DEPOSIT
    if not retenida or momento >= _vencimiento(abono, cita):
        raise AbonoVencidoError("El plazo del abono ya venció.")

    abono.source = OrigenAbono.MANUAL
    abono.registered_by = administrador
    return _aplicar_estado(cita, abono, EstadoAbono.APPROVED, momento)
