"""Modelos de finanzas: el pago de una cita (HU-11) y la comision del barbero (HU-12).

El recibo no tiene tabla propia: es la vista de solo lectura de un `Pago`, que
guarda una copia de los nombres que se imprimen (cliente, servicio, barbero y
barberia) para que un recibo emitido no cambie si luego se renombra el catalogo.

La `Comision` se crea junto con el pago, en su misma transaccion, y guarda una
copia del porcentaje y de la base: cambiar el porcentaje del barbero despues no
altera las comisiones ya generadas.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models.functions import Round


class EstadoPago(models.TextChoices):
    """Estado de pago de una cita. Se calcula, no se guarda (`estado_de_pago`)."""

    PENDING = "PENDING", "Pendiente de pago"
    PARTIAL = "PARTIAL", "Abonada"
    PAID = "PAID", "Pagada"


class ContadorRecibo(models.Model):
    """Ultimo numero de recibo emitido por una barberia.

    Su fila se bloquea (SELECT ... FOR UPDATE) dentro de la misma transaccion que
    crea el pago: el incremento y el pago se confirman o se deshacen juntos, asi
    la numeracion no deja saltos ni repite numeros.
    """

    barberia = models.OneToOneField(
        "barberias.Barberia",
        on_delete=models.PROTECT,
        related_name="contador_recibos",
    )
    last_number = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return f"{self.barberia}: recibo {self.last_number}"


class CierreCaja(models.Model):
    """Cifras definitivas de un día de caja. PostgreSQL impide editarlas o borrarlas."""

    barberia = models.ForeignKey(
        "barberias.Barberia", on_delete=models.PROTECT, related_name="cierres_caja"
    )
    administrador = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cierres_caja"
    )
    dia = models.DateField()
    cerrado_at = models.DateTimeField()
    confirmado = models.BooleanField(default=False, editable=False)
    total_ingresos = models.DecimalField(max_digits=18, decimal_places=2)
    total_comisiones = models.DecimalField(max_digits=18, decimal_places=0)
    comisiones_por_barbero = models.JSONField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["barberia", "dia"], name="cierre_unico_por_barberia_dia"
            ),
            models.CheckConstraint(
                condition=models.Q(total_ingresos__gte=0, total_comisiones__gte=0),
                name="cierre_totales_no_negativos",
            ),
        ]


class Pago(models.Model):
    """Cobro de una cita completada: una cita tiene como maximo un pago."""

    class Metodo(models.TextChoices):
        CASH = "CASH", "Efectivo"
        CARD = "CARD", "Tarjeta"

    barberia = models.ForeignKey(
        "barberias.Barberia", on_delete=models.PROTECT, related_name="pagos"
    )
    cierre = models.ForeignKey(
        CierreCaja,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="pagos",
    )
    appointment = models.OneToOneField(
        "citas.Cita", on_delete=models.PROTECT, related_name="payment"
    )
    # Copia de `cita.price` al cobrar: el catalogo no altera el historico (HU-10).
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    # Parte de `amount` que ya estaba pagada con el abono (HU-20): en caja solo se
    # recibe la diferencia, con el metodo indicado abajo.
    deposit_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0")
    )
    method = models.CharField(max_length=4, choices=Metodo.choices)
    # Referencia del voucher del datafono. El cobro con tarjeta se hace fuera del
    # sistema: aqui solo se registra.
    card_reference = models.CharField(max_length=60, blank=True, default="")
    collected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="pagos_cobrados",
    )
    paid_at = models.DateTimeField()
    receipt_number = models.PositiveIntegerField()
    # Datos impresos en el recibo, congelados al cobrar.
    client_name = models.CharField(max_length=150)
    service_name = models.CharField(max_length=150)
    barber_name = models.CharField(max_length=150)
    barberia_name = models.CharField(max_length=150)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-paid_at", "-pk"]
        indexes = [
            models.Index(
                fields=["barberia", "paid_at"], name="pago_barberia_fecha_idx"
            ),
        ]
        constraints = [
            # Respaldo en BD de la numeracion: aunque algun camino se salte el
            # contador, PostgreSQL rechaza un numero repetido en la barberia.
            models.UniqueConstraint(
                fields=["barberia", "receipt_number"],
                name="pago_numero_unico_por_barberia",
            ),
            models.CheckConstraint(
                condition=models.Q(receipt_number__gt=0),
                name="pago_numero_positivo",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gte=0),
                name="pago_monto_no_negativo",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    deposit_amount__gte=0, deposit_amount__lte=models.F("amount")
                ),
                name="pago_abono_dentro_del_monto",
            ),
            # La referencia del datafono solo existe en pagos con tarjeta.
            models.CheckConstraint(
                condition=models.Q(method="CARD") | models.Q(card_reference=""),
                name="pago_referencia_solo_tarjeta",
            ),
        ]

    @property
    def collected_amount(self) -> Decimal:
        """Lo recibido en caja: el monto del servicio menos el abono ya pagado."""
        return self.amount - self.deposit_amount

    def __str__(self) -> str:
        return f"Pago {self.receipt_number} de la cita {self.appointment_id}"


class EstadoComision(models.TextChoices):
    PENDING = "PENDING", "Pendiente"
    SETTLED = "SETTLED", "Liquidada"


class Comision(models.Model):
    """Comision que gana el barbero por un pago: una sola por pago.

    El porcentaje y la base se copian al cobrar y no se vuelven a calcular: el
    historial no cambia aunque despues cambie el porcentaje del barbero. El saldo
    pendiente del barbero es la suma de sus comisiones PENDING (se calcula, no se
    guarda). El nombre del servicio, el cliente y la fecha se leen del `Pago`.
    """

    payment = models.OneToOneField(
        Pago, on_delete=models.PROTECT, related_name="commission"
    )
    cierre = models.ForeignKey(
        CierreCaja,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="comisiones",
    )
    barber = models.ForeignKey(
        "barberos.Barbero", on_delete=models.PROTECT, related_name="comisiones"
    )
    # Copia de `pago.barberia`: permite consultar por negocio sin un join.
    barberia = models.ForeignKey(
        "barberias.Barberia", on_delete=models.PROTECT, related_name="comisiones"
    )
    percentage_applied = models.DecimalField(max_digits=5, decimal_places=2)
    base_amount = models.DecimalField(max_digits=10, decimal_places=2)
    # Pesos enteros: la escala 0 impide guardar centavos.
    commission_amount = models.DecimalField(max_digits=10, decimal_places=0)
    status = models.CharField(
        max_length=16,
        choices=EstadoComision.choices,
        default=EstadoComision.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(
                fields=["barberia", "barber", "status"],
                name="comision_barberia_barbero_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    percentage_applied__gte=0, percentage_applied__lte=100
                ),
                name="comision_porcentaje_valido",
            ),
            models.CheckConstraint(
                condition=models.Q(base_amount__gte=0),
                name="comision_base_no_negativa",
            ),
            models.CheckConstraint(
                condition=models.Q(commission_amount__gte=0),
                name="comision_monto_no_negativo",
            ),
            models.CheckConstraint(
                condition=models.Q(status=EstadoComision.PENDING, cierre__isnull=True)
                | models.Q(status=EstadoComision.SETTLED, cierre__isnull=False),
                name="comision_estado_acorde_al_cierre",
            ),
            # Respaldo de la formula: ROUND de PostgreSQL redondea la mitad hacia
            # arriba con valores positivos, igual que `calcular_monto_comision`.
            models.CheckConstraint(
                condition=models.Q(
                    commission_amount=Round(
                        models.F("base_amount")
                        * models.F("percentage_applied")
                        / models.Value(Decimal("100"))
                    )
                ),
                name="comision_monto_coincide_con_formula",
            ),
        ]

    def __str__(self) -> str:
        return f"Comision de {self.barber_id} por el pago {self.payment_id}"
