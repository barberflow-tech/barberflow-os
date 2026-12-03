from django.conf import settings
from rest_framework import serializers, status
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.permissions import BasePermission, IsAuthenticated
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
    cancelar_pago,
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


class PasarelaNoDisponible(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "La pasarela de pagos de pruebas no está disponible."
    default_code = "pasarela_no_disponible"


def _abono_propio(usuario, referencia: str) -> Abono:
    """El abono de una cita del usuario; uno ajeno responde igual que uno inexistente."""
    abono = Abono.objects.filter(reference=referencia, cita__client=usuario).first()
    if abono is None:
        raise NotFound("El abono no existe.")
    return abono


class ConsultarAbonoView(APIView):
    """GET /api/v1/deposits/{referencia}: el cliente consulta su abono (SCRUM-95)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, referencia: str):
        abono = _abono_propio(request.user, referencia)
        return Response(AbonoSerializer(abono).data)


class PagoClienteSerializer(serializers.Serializer):
    result = serializers.ChoiceField(
        choices=[EstadoAbono.APPROVED, EstadoAbono.REJECTED, EstadoAbono.CANCELLED]
    )


class PagarAbonoView(APIView):
    """POST /api/v1/deposits/{referencia}/pay: pago en la pasarela de pruebas (SCRUM-95).

    No cobra dinero real: el cliente dueno de la cita elige el resultado
    (`APPROVED`, `REJECTED` o `CANCELLED`). Disponible solo con la pasarela
    simulada configurada (503 si falta su token). Repetir un abono ya cerrado
    devuelve su estado sin cambiarlo.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, referencia: str):
        abono = _abono_propio(request.user, referencia)
        if not settings.PASARELA_WEBHOOK_TOKEN:
            raise PasarelaNoDisponible()
        entrada = PagoClienteSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = EstadoAbono(entrada.validated_data["result"])
        if resultado == EstadoAbono.CANCELLED:
            abono = cancelar_pago(abono.reference)
        else:
            abono = aplicar_resultado(abono.reference, resultado)
        return Response(AbonoSerializer(abono).data)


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
