"""Casos de uso de finanzas (HU-11): cobro de la cita, recibo y estado de pago.

La logica de negocio vive aqui y no en las views: la view solo traduce
HTTP <-> llamadas a este modulo.
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import AbstractBaseUser
from django.db import IntegrityError, transaction
from django.db.models import Count, F, QuerySet, Sum, Window
from django.utils import timezone

from apps.barberias.models import Barberia, barberia_de
from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.barberos.models import Barbero
from apps.citas.models import Cita
from apps.inventario.services import descontar_insumos
from apps.pagos.models import Abono, EstadoAbono
from apps.usuarios.models import Rol, nombre_de, rol_de

from .comisiones import calcular_monto_comision
from .models import (
    CierreCaja,
    Comision,
    ContadorRecibo,
    EstadoComision,
    EstadoPago,
    Pago,
)

LONGITUD_NOMBRE = 150


class FinanzasError(Exception):
    """Error de negocio de finanzas."""


class CitaNoEncontradaError(FinanzasError):
    """La cita no existe o no pertenece a la barberia del administrador."""


class CitaNoCobrableError(FinanzasError):
    """Solo se cobra una cita COMPLETED; `estado_cita` dice en cual esta."""

    def __init__(self, estado_cita: str) -> None:
        super().__init__("Solo se puede cobrar una cita completada.")
        self.estado_cita = estado_cita


class PagoYaRegistradoError(FinanzasError):
    """La cita ya fue cobrada: no se crea un segundo pago ni otro recibo."""


class JornadaCerradaError(FinanzasError):
    """El día del cobro ya fue cerrado."""


def bloquear_barberia_financiera(barberia: Barberia) -> None:
    """Serializa cobros y cierres, incluso antes del primer cobro del negocio."""
    Barberia.objects.select_for_update(no_key=True).only("pk").get(pk=barberia.pk)


class ReciboNoEncontradoError(FinanzasError):
    """El recibo no existe o es de otra barberia (no se revela cual de las dos)."""


class SinAccesoAlReciboError(FinanzasError):
    """El usuario no es el cliente de la cita ni administrador de la barberia."""


def formatear_codigo_recibo(numero: int) -> str:
    """Codigo impreso del recibo: 123 -> «R-000123»."""
    return f"R-{numero:06d}"


def monto_abonado(cita: Cita) -> Decimal:
    """Monto del abono APROBADO de la cita (HU-20); cero si no tiene o sigue pendiente.

    Un abono pendiente, vencido o cancelado no cuenta: solo el pagado hace que
    `estado_de_pago` devuelva `PARTIAL`. Una cita sin guardar no tiene abono.
    """
    if cita.pk is None:
        return Decimal("0")
    monto = (
        Abono.objects.filter(cita_id=cita.pk, status=EstadoAbono.APPROVED)
        .values_list("amount", flat=True)
        .first()
    )
    return monto if monto is not None else Decimal("0")


def abono_aplicado(cita: Cita) -> Decimal:
    """Parte del precio ya pagada con un abono APROBADO (HU-20), sin pasar del precio.

    Lee la relacion `cita.abono`: en una lista hay que traerla con `select_related`.
    """
    abono = getattr(cita, "abono", None)
    if abono is None or abono.status != EstadoAbono.APPROVED:
        return Decimal("0")
    return min(abono.amount, cita.price)


def estado_de_pago(cita: Cita) -> EstadoPago:
    """PAID si la cita ya se cobro, PARTIAL si solo hay abono y PENDING si no hay nada."""
    if cita.status == Cita.Estado.PAID:
        return EstadoPago.PAID
    if monto_abonado(cita) > 0:
        return EstadoPago.PARTIAL
    return EstadoPago.PENDING


def nombre_del_cliente(cita: Cita) -> str:
    """Nombre del cliente: el de su cuenta o, si reservo sin cuenta, su contacto."""
    cliente = cita.client
    if cliente is None:
        return cita.contact_name[:LONGITUD_NOMBRE]
    nombre = nombre_de(cliente) or cita.contact_name or cliente.email
    return nombre[:LONGITUD_NOMBRE]


def _bloquear_cita_de_barberia(cita_id: int, barberia: Barberia) -> Cita:
    """SELECT ... FOR UPDATE de la cita; debe llamarse dentro de `atomic()`.

    Filtra por barberia: la cita de otro negocio se trata como inexistente.
    `of=("self",)` bloquea solo la fila de la cita (los joins a cliente y
    perfil son opcionales y PostgreSQL no permite bloquear ese lado).
    """
    cita = (
        Cita.objects.select_for_update(of=("self",))
        .select_related("barberia", "service", "barber", "client__perfil")
        .filter(pk=cita_id, barberia=barberia)
        .first()
    )
    if cita is None:
        raise CitaNoEncontradaError("La cita no existe.")
    return cita


def validar_cita_cobrable(cita: Cita) -> None:
    """Solo una cita COMPLETED se cobra; PAID es un doble cobro y el resto, no cobrable."""
    if cita.status == Cita.Estado.COMPLETED:
        return
    if cita.status == Cita.Estado.PAID:
        raise PagoYaRegistradoError("La cita ya fue pagada.")
    raise CitaNoCobrableError(cita.status)


def siguiente_numero_recibo(barberia: Barberia) -> int:
    """Toma el siguiente numero de recibo de la barberia; dentro de `atomic()`.

    Bloquea la fila del contador hasta el COMMIT, asi dos cobros de la misma
    barberia se turnan y nunca reciben el mismo numero. Como el incremento viaja
    en la transaccion del pago, un rollback devuelve el numero: no hay saltos.
    """
    ContadorRecibo.objects.get_or_create(barberia=barberia)
    contador = ContadorRecibo.objects.select_for_update().get(barberia=barberia)
    contador.last_number += 1
    contador.save(update_fields=["last_number"])
    return contador.last_number


def _crear_pago(
    *,
    cita: Cita,
    administrador: AbstractBaseUser,
    metodo: str,
    referencia: str,
    momento: datetime,
) -> Pago:
    """Crea el pago con el monto de la cita y los nombres que se imprimen."""
    return Pago.objects.create(
        barberia=cita.barberia,
        appointment=cita,
        amount=cita.price,
        deposit_amount=abono_aplicado(cita),
        method=metodo,
        card_reference=referencia if metodo == Pago.Metodo.CARD else "",
        collected_by=administrador,
        paid_at=momento,
        receipt_number=siguiente_numero_recibo(cita.barberia),
        client_name=nombre_del_cliente(cita),
        service_name=cita.service.name,
        barber_name=cita.barber.name,
        barberia_name=cita.barberia.name,
    )


def _crear_comision(pago: Pago, barbero: Barbero) -> Comision:
    """Crea la comision del pago con el porcentaje vigente del barbero (HU-12).

    Copia el porcentaje y la base: el historial no cambia si luego cambia el
    porcentaje. Se llama dentro de la transaccion del cobro y usa `create`, no
    `get_or_create`: un duplicado debe fallar, no pasar desapercibido.
    """
    porcentaje = barbero.commission_percent
    return Comision.objects.create(
        payment=pago,
        barber=barbero,
        barberia=pago.barberia,
        percentage_applied=porcentaje,
        base_amount=pago.amount,
        commission_amount=calcular_monto_comision(pago.amount, porcentaje),
    )


def _marcar_cita_pagada(cita: Cita) -> None:
    cita.status = Cita.Estado.PAID
    cita.save(update_fields=["status", "updated_at"])


def registrar_pago(
    *,
    cita_id: int,
    barberia: Barberia,
    administrador: AbstractBaseUser,
    metodo: str,
    referencia: str = "",
    ahora: datetime | None = None,
) -> Pago:
    """Cobra una cita COMPLETED de forma atomica: crea el pago y la deja PAID (HU-11).

    Todo ocurre en una sola `transaction.atomic()`: o se guardan el pago, su
    numero de recibo, la comision del barbero (HU-12), el descuento de insumos
    (HU-14) y el cambio de estado, o no se guarda nada.

    Doble cobro y carreras, en tres capas:
    1. Se bloquea la fila de la cita (FOR UPDATE). Un segundo cobro espera, y al
       despertar relee la fila ya confirmada: ve PAID y se rechaza.
    2. Se valida el estado con la cita bloqueada, antes de tocar el contador:
       un cobro rechazado no consume numero de recibo.
    3. La BD tiene la cita unica en Pago, como respaldo si algun camino se
       salta el bloqueo.

    La comision se crea justo despues del pago y antes de marcar la cita PAID:
    ese `save()` recalcula SmartGuard, asi que lo que puede fallar va antes. El
    barbero ya viene cargado con la cita; no se bloquea su fila.

    El descuento de insumos tambien va antes de marcar la cita: si no hay
    existencias descuenta hasta 0 y deja una alerta, sin detener el cobro.

    Orden de bloqueos: cita, barbería, contador y productos (por `pk`). El
    cierre comparte el bloqueo de barbería y no bloquea citas.
    `ahora` lo inyectan las pruebas para fijar la fecha del pago.
    """
    try:
        with transaction.atomic():
            cita = _bloquear_cita_de_barberia(cita_id, barberia)
            validar_cita_cobrable(cita)
            bloquear_barberia_financiera(barberia)
            momento = ahora or timezone.now()
            dia = timezone.localdate(momento, ZONA_HORARIA_BARBERIA)
            if CierreCaja.objects.filter(barberia=barberia, dia=dia).exists():
                raise JornadaCerradaError(
                    "La caja ya está cerrada para el día del cobro."
                )
            pago = _crear_pago(
                cita=cita,
                administrador=administrador,
                metodo=metodo,
                referencia=referencia,
                momento=momento,
            )
            _crear_comision(pago, cita.barber)
            descontar_insumos(pago, cita.service)
            _marcar_cita_pagada(cita)
            return pago
    except IntegrityError as exc:
        # Se captura fuera del atomic: la transaccion ya hizo ROLLBACK.
        if Pago.objects.filter(appointment_id=cita_id).exists():
            raise PagoYaRegistradoError("La cita ya fue pagada.") from exc
        raise


def _comisiones_pendientes() -> QuerySet[Comision]:
    return Comision.objects.filter(status=EstadoComision.PENDING)


def saldo_pendiente(barbero: Barbero) -> Decimal:
    """Saldo del barbero: la suma de sus comisiones PENDING (cero si no tiene).

    Se calcula al consultar y no se guarda, asi nunca se desfasa del detalle.
    """
    suma = (
        _comisiones_pendientes()
        .filter(barber=barbero)
        .aggregate(total=Sum("commission_amount"))
    )
    return suma["total"] or Decimal("0")


def saldos_pendientes_por_barbero(barberia: Barberia) -> dict[int, Decimal]:
    """Saldo pendiente de cada barbero de la barberia que tenga comisiones PENDING."""
    filas = (
        _comisiones_pendientes()
        .filter(barberia=barberia)
        .values("barber_id")
        .annotate(total=Sum("commission_amount"))
        .order_by("barber_id")
    )
    return {fila["barber_id"]: fila["total"] for fila in filas}


def listar_citas_por_cobrar(barberia: Barberia) -> QuerySet[Cita]:
    """Citas completadas de la barberia que aun no se cobran, las mas antiguas primero."""
    return (
        Cita.objects.filter(barberia=barberia, status=Cita.Estado.COMPLETED)
        .select_related("client__perfil", "service", "barber", "abono")
        .order_by("start_at", "pk")
    )


def _limites_del_dia(dia: date) -> tuple[datetime, datetime]:
    """Inicio (incluido) y fin (excluido) del dia en la hora local de la barberia."""
    inicio = datetime.combine(dia, time.min, tzinfo=ZONA_HORARIA_BARBERIA)
    return inicio, inicio + timedelta(days=1)


def listar_pagos_del_dia(barberia: Barberia, dia: date | None = None) -> QuerySet[Pago]:
    """Pagos de la barberia en `dia` (hoy por defecto), segun su hora local."""
    inicio, fin = _limites_del_dia(
        dia or timezone.localdate(timezone=ZONA_HORARIA_BARBERIA)
    )
    return Pago.objects.filter(barberia=barberia, paid_at__gte=inicio, paid_at__lt=fin)


def resumir_pagos_del_dia(barberia: Barberia, dia: date | None = None):
    """Detalle y totales en la misma consulta, aun si se registran cobros en paralelo.

    `total_amount` es el ingreso de los servicios; cada metodo suma solo lo recibido
    en caja y `deposit_total` lo que ya estaba abonado.
    """
    dia = dia or timezone.localdate(timezone=ZONA_HORARIA_BARBERIA)
    pagos = list(
        listar_pagos_del_dia(barberia, dia)
        .select_related("collected_by__perfil")
        .annotate(
            total_del_dia=Window(Sum("amount")),
            cantidad_del_dia=Window(Count("pk")),
            abonos_del_dia=Window(Sum("deposit_amount")),
            total_del_metodo=Window(
                Sum(F("amount") - F("deposit_amount")), partition_by="method"
            ),
            cantidad_del_metodo=Window(Count("pk"), partition_by="method"),
        )
    )
    por_metodo = {
        metodo: {"count": 0, "total": Decimal("0")} for metodo in Pago.Metodo.values
    }
    for pago in pagos:
        por_metodo[pago.method] = {
            "count": pago.cantidad_del_metodo,
            "total": pago.total_del_metodo,
        }
    return {
        "date": dia,
        "currency": "COP",
        "summary": {
            "total_transactions": pagos[0].cantidad_del_dia if pagos else 0,
            "total_amount": pagos[0].total_del_dia if pagos else Decimal("0"),
            "deposit_total": pagos[0].abonos_del_dia if pagos else Decimal("0"),
            "by_method": por_metodo,
        },
        "transactions": pagos,
    }


def listar_mis_pagos(usuario: AbstractBaseUser) -> QuerySet[Pago]:
    """Pagos de las citas que el usuario reservo con su propia cuenta."""
    return Pago.objects.filter(appointment__client=usuario)


def obtener_recibo(*, pago_id: int, usuario: AbstractBaseUser) -> Pago:
    """Devuelve el pago si el usuario puede ver su recibo.

    Lo ve el cliente dueño de la cita y el administrador de la misma barberia.
    Un administrador de otra barberia recibe «no encontrado» (no se le revela
    que existe); cualquier otro usuario, «sin acceso».
    """
    pago = Pago.objects.select_related("appointment").filter(pk=pago_id).first()
    if pago is None:
        raise ReciboNoEncontradoError("El recibo no existe.")
    if pago.appointment.client_id == usuario.pk:
        return pago
    if rol_de(usuario) != Rol.ADMIN:
        raise SinAccesoAlReciboError("No tienes acceso a este recibo.")
    barberia = barberia_de(usuario)
    if barberia is None or barberia.pk != pago.barberia_id:
        raise ReciboNoEncontradoError("El recibo no existe.")
    return pago
