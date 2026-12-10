"""Casos de uso del inventario (HU-14 / SCRUM-105).

`descontar_insumos` corre dentro de la transaccion del cobro (HU-11): si el
cobro hace ROLLBACK, el descuento, sus movimientos y sus alertas tambien. Se
llama solo desde `finanzas.services.registrar_pago`; no tiene endpoint propio.

Orden de bloqueos del cobro: cita, barberia, contador de recibos y, al final,
los productos por `pk`. El ajuste manual bloquea un solo producto, asi que no
forma ciclos con el cobro.
"""

import logging

from django.db import IntegrityError, transaction
from django.db.models import F, QuerySet
from django.utils import timezone

from apps.catalogo.models import Servicio

from .models import AlertaInventario, InsumoServicio, MovimientoInventario, Producto

logger = logging.getLogger(__name__)

Tipo = MovimientoInventario.Tipo


class InventarioError(Exception):
    """Error de negocio del inventario."""


class ProductoNoEncontradoError(InventarioError):
    """El producto no existe o es de otra barberia (no se revela cual)."""


class ServicioNoEncontradoError(InventarioError):
    """El servicio no existe o es de otra barberia."""


class ProductoDuplicadoError(InventarioError):
    """Ya hay un producto con ese nombre en la barberia."""


class InsumoYaAsignadoError(InventarioError):
    """El servicio ya consume ese producto."""


def listar_productos(barberia) -> QuerySet[Producto]:
    return Producto.objects.filter(barberia=barberia)


def crear_producto(*, barberia, nombre: str, unidad: str, existencias: int, usuario):
    """Crea el producto; si nace con existencias, deja su ajuste inicial."""
    try:
        with transaction.atomic():
            producto = Producto.objects.create(
                barberia=barberia, name=nombre, unit=unidad, stock=existencias
            )
            if existencias:
                _anotar_ajuste(producto, anterior=0, usuario=usuario)
    except IntegrityError as exc:
        raise ProductoDuplicadoError("Ya existe un producto con ese nombre.") from exc
    return producto


@transaction.atomic
def ajustar_existencias(*, producto_id: int, barberia, existencias: int, usuario):
    """Fija el stock contado a mano y deja el ajuste en el historial."""
    producto = (
        Producto.objects.select_for_update()
        .filter(pk=producto_id, barberia=barberia)
        .first()
    )
    if producto is None:
        raise ProductoNoEncontradoError("El producto no existe.")
    anterior = producto.stock
    if existencias == anterior:
        return producto
    producto.stock = existencias
    producto.save(update_fields=["stock", "updated_at"])
    _anotar_ajuste(producto, anterior=anterior, usuario=usuario)
    return producto


def listar_insumos(barberia) -> QuerySet[InsumoServicio]:
    return (
        InsumoServicio.objects.filter(producto__barberia=barberia)
        .select_related("servicio", "producto")
        .order_by("servicio__name", "producto__name", "pk")
    )


def asignar_insumo(*, barberia, servicio_id: int, producto_id: int, cantidad: int):
    """Indica cuantas unidades del producto consume el servicio al cobrarse."""
    servicio = Servicio.objects.filter(pk=servicio_id, barberia=barberia).first()
    if servicio is None:
        raise ServicioNoEncontradoError("El servicio no existe.")
    producto = Producto.objects.filter(pk=producto_id, barberia=barberia).first()
    if producto is None:
        raise ProductoNoEncontradoError("El producto no existe.")
    try:
        with transaction.atomic():
            return InsumoServicio.objects.create(
                servicio=servicio, producto=producto, quantity=cantidad
            )
    except IntegrityError as exc:
        raise InsumoYaAsignadoError("El servicio ya consume ese producto.") from exc


def descontar_insumos(pago, servicio: Servicio) -> list[AlertaInventario]:
    """Descuenta los insumos del servicio cobrado; debe llamarse dentro de `atomic()`.

    Nunca lanza por falta de existencias: descuenta lo que haya hasta 0 y
    devuelve una alerta por cada producto que no alcanzo. Un segundo descuento
    del mismo pago choca con `consumo_unico_por_pago_y_producto`.
    """
    insumos = list(InsumoServicio.objects.filter(servicio=servicio))
    if not insumos:
        return []
    productos = bloquear_productos([insumo.producto_id for insumo in insumos])
    alertas = []
    for insumo in insumos:
        movimiento = consumir(productos[insumo.producto_id], insumo, pago)
        if movimiento.applied < movimiento.requested:
            alertas.append(alertar_faltante(movimiento))
    return alertas


def bloquear_productos(ids: list[int]) -> dict[int, Producto]:
    """SELECT ... FOR UPDATE de los productos, siempre en orden de `pk`."""
    productos = Producto.objects.select_for_update().filter(pk__in=ids).order_by("pk")
    return {producto.pk: producto for producto in productos}


def consumir(producto: Producto, insumo: InsumoServicio, pago) -> MovimientoInventario:
    """Baja lo que pide el insumo, sin pasar de 0, y anota el movimiento."""
    anterior = producto.stock
    aplicado = min(anterior, insumo.quantity)
    if aplicado:
        Producto.objects.filter(pk=producto.pk).update(
            stock=F("stock") - aplicado, updated_at=timezone.now()
        )
        producto.stock = anterior - aplicado
    return MovimientoInventario.objects.create(
        producto=producto,
        barberia=pago.barberia,
        kind=Tipo.CONSUMPTION,
        payment=pago,
        requested=insumo.quantity,
        applied=aplicado,
        stock_before=anterior,
        stock_after=producto.stock,
        created_by=pago.collected_by,
    )


def alertar_faltante(movimiento: MovimientoInventario) -> AlertaInventario:
    faltante = movimiento.requested - movimiento.applied
    logger.warning(
        "Inventario insuficiente: faltan %s de %s en el pago %s",
        faltante,
        movimiento.producto.name,
        movimiento.payment_id,
    )
    return AlertaInventario.objects.create(
        movement=movimiento,
        producto=movimiento.producto,
        barberia=movimiento.barberia,
        payment=movimiento.payment,
        missing=faltante,
    )


def _anotar_ajuste(producto: Producto, *, anterior: int, usuario) -> None:
    MovimientoInventario.objects.create(
        producto=producto,
        barberia=producto.barberia,
        kind=Tipo.ADJUSTMENT,
        stock_before=anterior,
        stock_after=producto.stock,
        created_by=usuario,
    )
