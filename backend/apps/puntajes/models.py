from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models
from django.utils import timezone


class Nivel(models.TextChoices):
    BAJO = "Bajo", "Bajo"
    MEDIO = "Medio", "Medio"
    ALTO = "Alto", "Alto"


class PuntajeCliente(models.Model):
    """Resultado privado global (barbería nula) o circunscrito a un negocio."""

    cliente = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    barberia = models.ForeignKey(
        "barberias.Barberia", on_delete=models.CASCADE, null=True
    )
    valor = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(100)]
    )
    nivel = models.CharField(max_length=5, choices=Nivel.choices, default=Nivel.BAJO)
    fecha_calculo = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(valor__gte=0, valor__lte=100),
                name="puntaje_cliente_valor_valido",
            ),
            models.CheckConstraint(
                condition=models.Q(nivel__in=Nivel.values),
                name="puntaje_cliente_nivel_valido",
            ),
            models.UniqueConstraint(
                fields=["cliente", "barberia"], name="puntaje_cliente_barberia_unico"
            ),
            models.UniqueConstraint(
                fields=["cliente"],
                condition=models.Q(barberia__isnull=True),
                name="puntaje_cliente_global_unico",
            ),
        ]
