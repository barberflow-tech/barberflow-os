from rest_framework import serializers

from apps.puntajes.scoring import nivel_cliente

from .models import Abono


class AbonoSerializer(serializers.ModelSerializer):
    """El abono tal como lo ve quien reserva o lo registra (HU-20, SCRUM-92).

    `risk_score` y `risk_level` son los del momento en que se exigio el abono.
    """

    risk_level = serializers.SerializerMethodField()

    class Meta:
        model = Abono
        fields = [
            "reference",
            "amount",
            "expires_at",
            "status",
            "source",
            "risk_score",
            "risk_level",
        ]
        read_only_fields = fields

    def get_risk_level(self, abono: Abono) -> str | None:
        if abono.risk_score is None:
            return None
        return nivel_cliente(abono.risk_score)
