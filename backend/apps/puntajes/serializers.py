from rest_framework import serializers

from .models import Nivel


class EventoSerializer(serializers.Serializer):
    appointment_id = serializers.IntegerField()
    type = serializers.CharField()
    date = serializers.DateTimeField()


class MiPuntajeSerializer(serializers.Serializer):
    score = serializers.IntegerField(source="valor")
    level = serializers.ChoiceField(source="nivel", choices=Nivel.choices)
    calculated_at = serializers.DateTimeField(source="fecha_calculo")
    events = EventoSerializer(many=True)


class PuntajeListadoSerializer(serializers.Serializer):
    client_id = serializers.IntegerField()
    email = serializers.EmailField()
    score = serializers.IntegerField()
    level = serializers.ChoiceField(choices=Nivel.choices)


class FiltroNivelSerializer(serializers.Serializer):
    level = serializers.ChoiceField(choices=Nivel.choices, required=False)
