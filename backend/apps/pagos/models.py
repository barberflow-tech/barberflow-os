from django.db import models


class EstadoAbono(models.TextChoices):
    PENDING = "PENDING", "Pendiente"
    APPROVED = "APPROVED", "Aprobado"
    REJECTED = "REJECTED", "Rechazado"
    EXPIRED = "EXPIRED", "Expirado"


class Abono(models.Model):
    cita = models.OneToOneField(
        "citas.Cita", on_delete=models.PROTECT, related_name="abono"
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(
        max_length=8, choices=EstadoAbono.choices, default=EstadoAbono.PENDING
    )
    reference = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="abono_monto_positivo"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=EstadoAbono.values),
                name="abono_estado_valido",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "expires_at"], name="abono_expira_idx")
        ]
