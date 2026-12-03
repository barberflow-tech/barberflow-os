from rest_framework import serializers, status
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.barberias.models import barberia_de
from apps.usuarios.permissions import SoloAdministrador

from .models import Abono, EstadoAbono
from .pasarela import PasarelaSimulada
from .serializers import AbonoSerializer
from .services_abono import (
    AbonoNoEncontradoError,
    AbonoNoRegistrableError,
    AbonoVencidoError,
    aplicar_resultado,
    registrar_abono_manual,
)


class AbonoNoRegistrable(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "El abono ya no se puede registrar."
    default_code = "abono_no_registrable"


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


class RegistrarAbonoManualView(APIView):
    """POST /api/v1/deposits/{referencia}/register: el administrador registra un abono.

    Para el pago que el cliente hizo en efectivo o por transferencia, fuera de la
    pasarela. Sin cuerpo. Solo el administrador (401/403), acotado a su barberia: la
    referencia de otro negocio es 404. 409 si el abono ya se cerro, si su plazo
    vencio o si un bloqueo de agenda tomo el horario. Registrar dos veces es
    idempotente.
    """

    permission_classes = [SoloAdministrador]

    def post(self, request, referencia: str):
        barberia = barberia_de(request.user)
        if barberia is None:
            raise PermissionDenied("El usuario no pertenece a ninguna barberia.")
        try:
            abono = registrar_abono_manual(
                referencia=referencia, barberia=barberia, administrador=request.user
            )
        except AbonoNoEncontradoError as exc:
            raise NotFound(str(exc)) from exc
        except (AbonoNoRegistrableError, AbonoVencidoError) as exc:
            raise AbonoNoRegistrable(str(exc)) from exc
        if abono.status != EstadoAbono.APPROVED:
            raise AbonoNoRegistrable(
                "El horario quedó bloqueado: el abono se rechazó y la cita se canceló."
            )
        return Response(AbonoSerializer(abono).data, status=status.HTTP_200_OK)
