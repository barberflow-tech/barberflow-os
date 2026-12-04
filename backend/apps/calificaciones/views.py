from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.barberias.models import barberia_de
from apps.barberos.context import barbero_de
from apps.barberos.models import Barbero
from apps.usuarios.models import Rol
from apps.usuarios.permissions import HasRole, SoloAdministrador, SoloBarbero

from . import services
from .serializers import (
    CalificacionSerializer,
    CalificarSerializer,
    ReputacionSerializer,
)


class CitaNoCalificable(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "Solo puedes calificar citas finalizadas."
    default_code = "cita_no_calificable"


class YaCalificada(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = {"detail": "Esta cita ya fue calificada.", "code": "ALREADY_RATED"}
    default_code = "ya_calificada"


class CalificarCitaView(APIView):
    """POST /api/v1/appointments/{id}/rating: el cliente califica su cita finalizada.

    Body: {"stars": 1 a 5, "comment": "opcional, hasta 300 caracteres"}. 401 sin
    sesión, 403 si no es cliente, 400 si el cuerpo no es válido, 404 si la cita no
    existe o no es suya, y 409 si no está finalizada o ya fue calificada.
    """

    permission_classes = [HasRole(Rol.CLIENTE)]

    def post(self, request, cita_id: int):
        entrada = CalificarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        try:
            calificacion = services.calificar_cita(
                cita_id=cita_id,
                usuario=request.user,
                estrellas=datos["stars"],
                comentario=datos.get("comment", ""),
            )
        except services.CitaNoEncontradaError as exc:
            raise NotFound(str(exc)) from exc
        except services.EstadoNoCalificableError as exc:
            raise CitaNoCalificable(str(exc)) from exc
        except services.YaCalificadaError as exc:
            raise YaCalificada() from exc
        return Response(
            CalificacionSerializer(calificacion).data, status=status.HTTP_201_CREATED
        )


class PuntajesBarberosView(APIView):
    """GET /api/v1/scores/barbers: reputación de los barberos activos de la barbería."""

    permission_classes = [SoloAdministrador]

    def get(self, request):
        barberia = barberia_de(request.user)
        if barberia is None:
            raise PermissionDenied("El administrador no pertenece a ninguna barbería.")
        reputaciones = services.reputaciones_de_barberia(barberia)
        return Response(ReputacionSerializer(reputaciones, many=True).data)


def _barbero_vinculado(usuario) -> Barbero:
    barbero = barbero_de(usuario)
    barberia = barberia_de(usuario)
    if barbero is None or barberia is None or barbero.barberia_id != barberia.pk:
        raise PermissionDenied("Tu cuenta no está vinculada a un barbero activo.")
    return barbero


class MiReputacionView(APIView):
    """GET /api/v1/barbers/me/score: el barbero consulta su propia reputación."""

    permission_classes = [SoloBarbero]

    def get(self, request):
        barbero = _barbero_vinculado(request.user)
        return Response(
            ReputacionSerializer(services.reputacion_del_barbero(barbero)).data
        )
