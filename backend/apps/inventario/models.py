"""Inventario de insumos y su descuento al cobrar (HU-14 / SCRUM-105).

Un servicio consume uno o varios productos (`InsumoServicio`). Al cobrar la
cita, `services.descontar_insumos` baja las existencias dentro de la misma
transaccion del pago y deja un `MovimientoInventario` por producto. Si no
alcanza, descuenta lo que hay (nunca queda negativo) y crea una
`AlertaInventario` con lo que falto.

Las restricciones de PostgreSQL son la ultima red: aunque algun camino se salte
el servicio, la base rechaza stock negativo y un doble consumo del mismo pago.
"""

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

UNIDAD_POR_DEFECTO = "und"


class Producto(models.Model):
    """Producto del inventario de una barberia; el stock son unidades enteras."""

    barberia = models.ForeignKey(
        "barberias.Barberia", on_delete=models.PROTECT, related_name="productos"
    )
    name = models.CharField(max_length=150)
    unit = models.CharField(max_length=20, default=UNIDAD_POR_DEFECTO)
    # PositiveIntegerField crea en PostgreSQL el CHECK (stock >= 0).
    stock = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "pk"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "barberia",
                name="producto_nombre_unico_por_barberia",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.stock} {self.unit})"


class InsumoServicio(models.Model):
    """Unidades de un producto que consume un servicio cada vez que se cobra."""

    servicio = models.ForeignKey(
        "catalogo.Servicio", on_delete=models.PROTECT, related_name="insumos"
    )
    producto = models.ForeignKey(
        Producto, on_delete=models.PROTECT, related_name="insumos"
    )
    quantity = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["servicio_id", "producto_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["servicio", "producto"], name="insumo_unico_por_servicio"
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0), name="insumo_cantidad_positiva"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.servicio_id} consume {self.quantity} de {self.producto_id}"


class MovimientoInventario(models.Model):
    """Rastro de cada cambio de existencias: un consumo al cobrar o un ajuste.

    El consumo copia lo que pedia la configuracion (`requested`) y lo que de
    verdad se desconto (`applied`): cambiar el insumo despues no altera el
    historial. El ajuste manual solo guarda el stock antes y despues.
    """

    class Tipo(models.TextChoices):
        CONSUMPTION = "CONSUMPTION", "Consumo por cobro"
        ADJUSTMENT = "ADJUSTMENT", "Ajuste manual"

    producto = models.ForeignKey(
        Producto, on_delete=models.PROTECT, related_name="movimientos"
    )
    barberia = models.ForeignKey(
        "barberias.Barberia",
        on_delete=models.PROTECT,
        related_name="movimientos_inventario",
    )
    kind = models.CharField(max_length=11, choices=Tipo.choices)
    payment = models.ForeignKey(
        "finanzas.Pago",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="movimientos_inventario",
    )
    requested = models.PositiveIntegerField(null=True, blank=True)
    applied = models.PositiveIntegerField(null=True, blank=True)
    stock_before = models.PositiveIntegerField()
    stock_after = models.PositiveIntegerField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="movimientos_inventario",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            # Un pago descuenta cada producto una sola vez.
            models.UniqueConstraint(
                fields=["payment", "producto"],
                condition=Q(kind="CONSUMPTION"),
                name="consumo_unico_por_pago_y_producto",
            ),
            models.CheckConstraint(
                condition=Q(
                    kind="CONSUMPTION",
                    payment__isnull=False,
                    requested__isnull=False,
                    applied__isnull=False,
                    applied__lte=F("requested"),
                    stock_after=F("stock_before") - F("applied"),
                )
                | Q(
                    kind="ADJUSTMENT",
                    payment__isnull=True,
                    requested__isnull=True,
                    applied__isnull=True,
                ),
                name="movimiento_coherente_con_su_tipo",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind} de {self.producto_id}: {self.stock_before} -> {self.stock_after}"


class AlertaInventario(models.Model):
    """Aviso de que un cobro no encontro existencias suficientes de un producto."""

    movement = models.OneToOneField(
        MovimientoInventario, on_delete=models.PROTECT, related_name="alerta"
    )
    producto = models.ForeignKey(
        Producto, on_delete=models.PROTECT, related_name="alertas"
    )
    # Copias del movimiento: permiten consultar por negocio o por pago sin joins.
    barberia = models.ForeignKey(
        "barberias.Barberia",
        on_delete=models.PROTECT,
        related_name="alertas_inventario",
    )
    payment = models.ForeignKey(
        "finanzas.Pago", on_delete=models.PROTECT, related_name="alertas_inventario"
    )
    missing = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(missing__gt=0), name="alerta_faltante_positivo"
            ),
        ]

    def __str__(self) -> str:
        return (
            f"Faltan {self.missing} de {self.producto_id} en el pago {self.payment_id}"
        )
