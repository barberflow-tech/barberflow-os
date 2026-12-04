"""Calificaciones de los clientes a sus barberos (HU-19 / SCRUM-99)."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

ESTRELLAS_MINIMAS = 1
ESTRELLAS_MAXIMAS = 5
LARGO_MAXIMO_COMENTARIO = 300


class Calificacion(models.Model):
    """Nota de 1 a 5 que un cliente da a su barbero por una cita finalizada.

    Es inmutable: no se edita ni se borra, y una cita admite una sola. `client` y
    `barber` los copia el servicio desde la cita; nunca vienen del cuerpo de la
    peticion. El cliente se guarda para la integridad, pero ninguna lectura lo
    expone: el barbero y el administrador solo ven estrellas, comentario y fecha.
    """

    appointment = models.OneToOneField(
        "citas.Cita", on_delete=models.PROTECT, related_name="rating"
    )
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="calificaciones_dadas",
    )
    barber = models.ForeignKey(
        "barberos.Barbero", on_delete=models.PROTECT, related_name="calificaciones"
    )
    stars = models.PositiveSmallIntegerField(
        validators=[
            MinValueValidator(ESTRELLAS_MINIMAS),
            MaxValueValidator(ESTRELLAS_MAXIMAS),
        ]
    )
    comment = models.CharField(
        max_length=LARGO_MAXIMO_COMENTARIO, blank=True, default=""
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(
                fields=["barber", "-created_at"], name="calificacion_barbero_fecha_idx"
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    stars__gte=ESTRELLAS_MINIMAS, stars__lte=ESTRELLAS_MAXIMAS
                ),
                name="calificacion_estrellas_validas",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.barber} {self.stars}★ (cita {self.appointment_id})"
