"""Modelos de finanzas (HU-11): el pago de una cita y el contador de recibos.

El recibo no tiene tabla propia: es la vista de solo lectura de un `Pago`, que
guarda una copia de los nombres que se imprimen (cliente, servicio, barbero y
barberia) para que un recibo emitido no cambie si luego se renombra el catalogo.
"""

from django.conf import settings
from django.db import models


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


class Pago(models.Model):
    """Cobro de una cita completada: una cita tiene como maximo un pago."""

    class Metodo(models.TextChoices):
        CASH = "CASH", "Efectivo"
        CARD = "CARD", "Tarjeta"

    barberia = models.ForeignKey(
        "barberias.Barberia", on_delete=models.PROTECT, related_name="pagos"
    )
    appointment = models.OneToOneField(
        "citas.Cita", on_delete=models.PROTECT, related_name="payment"
    )
    # Copia de `cita.price` al cobrar: el catalogo no altera el historico (HU-10).
    amount = models.DecimalField(max_digits=10, decimal_places=2)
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
            # La referencia del datafono solo existe en pagos con tarjeta.
            models.CheckConstraint(
                condition=models.Q(method="CARD") | models.Q(card_reference=""),
                name="pago_referencia_solo_tarjeta",
            ),
        ]

    def __str__(self) -> str:
        return f"Pago {self.receipt_number} de la cita {self.appointment_id}"
