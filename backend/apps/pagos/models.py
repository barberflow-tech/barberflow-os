from django.conf import settings
from django.db import models


class EstadoAbono(models.TextChoices):
    PENDING = "PENDING", "Pendiente"
    APPROVED = "APPROVED", "Aprobado"
    REJECTED = "REJECTED", "Rechazado"
    EXPIRED = "EXPIRED", "Expirado"
    # El cliente cancela su retencion antes de que venza (HU-20, SCRUM-92).
    CANCELLED = "CANCELLED", "Cancelado"


class OrigenAbono(models.TextChoices):
    GATEWAY = "GATEWAY", "Pasarela"
    # El administrador lo registra a mano: pago en efectivo o por transferencia.
    MANUAL = "MANUAL", "Registro manual"


class Abono(models.Model):
    cita = models.OneToOneField(
        "citas.Cita", on_delete=models.PROTECT, related_name="abono"
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(
        max_length=10, choices=EstadoAbono.choices, default=EstadoAbono.PENDING
    )
    reference = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    # Puntaje de riesgo que exigio el abono, congelado al reservar: no cambia aunque
    # el historial del cliente cambie despues. Nulo en abonos creados sin puntaje.
    risk_score = models.PositiveSmallIntegerField(null=True, blank=True)
    source = models.CharField(
        max_length=10, choices=OrigenAbono.choices, default=OrigenAbono.GATEWAY
    )
    # Administrador que lo registro a mano; solo existe en abonos MANUAL.
    registered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="abonos_registrados",
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="abono_monto_positivo"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=EstadoAbono.values),
                name="abono_estado_valido",
            ),
            models.CheckConstraint(
                condition=models.Q(risk_score__isnull=True)
                | models.Q(risk_score__lte=100),
                name="abono_puntaje_valido",
            ),
            models.CheckConstraint(
                condition=models.Q(source__in=OrigenAbono.values),
                name="abono_origen_valido",
            ),
            # Un registro manual siempre dice quien lo hizo.
            models.CheckConstraint(
                condition=models.Q(source=OrigenAbono.GATEWAY)
                | models.Q(registered_by__isnull=False),
                name="abono_manual_con_responsable",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "expires_at"], name="abono_expira_idx")
        ]
