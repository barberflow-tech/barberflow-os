from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Abono, EstadoAbono
from .pasarela import PasarelaSimulada
from .services_abono import aplicar_resultado


class TokenPasarelaValido(BasePermission):
    def has_permission(self, request, view) -> bool:
        return PasarelaSimulada().autenticar_webhook(
            request.headers.get("X-Webhook-Token", "")
        )


class ResultadoAbonoSerializer(serializers.Serializer):
    reference = serializers.CharField(max_length=64, trim_whitespace=False)
    status = serializers.ChoiceField(
        choices=[EstadoAbono.APPROVED, EstadoAbono.REJECTED, EstadoAbono.EXPIRED]
    )


class WebhookAbonoView(APIView):
    authentication_classes = []
    permission_classes = [TokenPasarelaValido]

    def post(self, request):
        entrada = ResultadoAbonoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        try:
            abono = aplicar_resultado(datos["reference"], EstadoAbono(datos["status"]))
        except Abono.DoesNotExist as exc:
            raise NotFound("Referencia de abono desconocida.") from exc
        return Response({"reference": abono.reference, "status": abono.status})
