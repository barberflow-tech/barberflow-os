from rest_framework import serializers

from .models import (
    ESTRELLAS_MAXIMAS,
    ESTRELLAS_MINIMAS,
    LARGO_MAXIMO_COMENTARIO,
    Calificacion,
)


class CalificarSerializer(serializers.Serializer):
    """Cuerpo de POST /appointments/{id}/rating. Solo estrellas y comentario."""

    stars = serializers.IntegerField(
        min_value=ESTRELLAS_MINIMAS, max_value=ESTRELLAS_MAXIMAS
    )
    comment = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=True,
        max_length=LARGO_MAXIMO_COMENTARIO,
    )


class CalificacionSerializer(serializers.ModelSerializer):
    """Respuesta al calificar: no incluye al cliente ni al barbero."""

    class Meta:
        model = Calificacion
        fields = ["appointment", "stars", "comment", "created_at"]
        read_only_fields = fields


class CalificacionRecienteSerializer(serializers.Serializer):
    """Lo único que se muestra de una calificación a quien consulta una reputación."""

    stars = serializers.IntegerField()
    comment = serializers.CharField(allow_blank=True)
    date = serializers.DateField()


class RatingPublicoSerializer(serializers.Serializer):
    """Rating que ve cualquier visitante: promedio y cantidad, sin comentarios ni clientes.

    Bajo el mínimo de calificaciones `average` y `count` salen nulos.
    """

    average = serializers.DecimalField(max_digits=3, decimal_places=2, allow_null=True)
    count = serializers.IntegerField(allow_null=True)
    minimum_required = serializers.IntegerField()
    is_sufficient = serializers.BooleanField()


class ReputacionSerializer(serializers.Serializer):
    barber_id = serializers.IntegerField()
    name = serializers.CharField()
    score = serializers.IntegerField(allow_null=True)
    level = serializers.CharField()
    average = serializers.DecimalField(max_digits=3, decimal_places=2, allow_null=True)
    ratings_count = serializers.IntegerField()
    recent_ratings = CalificacionRecienteSerializer(many=True)
