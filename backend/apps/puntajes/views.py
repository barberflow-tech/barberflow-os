from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.barberias.models import barberia_de
from apps.usuarios.models import Rol
from apps.usuarios.permissions import HasRole, SoloAdministrador

from .serializers import (
    FiltroNivelSerializer,
    MiPuntajeSerializer,
    PuntajeListadoSerializer,
)
from .services import listar_puntajes, recalcular_puntaje_cliente


class MiPuntajeView(APIView):
    permission_classes = [HasRole(Rol.CLIENTE)]

    def get(self, request):
        if "client_id" in request.query_params:
            raise PermissionDenied("Solo puedes consultar tu propio puntaje.")
        if request.query_params:
            raise ValidationError({"detail": "La consulta no admite parámetros."})
        puntaje, eventos = recalcular_puntaje_cliente(request.user.pk)
        puntaje.events = eventos
        return Response(MiPuntajeSerializer(puntaje).data)


class PuntajesClientesView(APIView):
    permission_classes = [SoloAdministrador]

    def get(self, request):
        barberia = barberia_de(request.user)
        if barberia is None:
            raise PermissionDenied("El administrador no pertenece a ninguna barbería.")
        parametros = request.query_params
        if set(parametros) - {"level"} or len(parametros.getlist("level")) > 1:
            raise ValidationError({"detail": "Usa un único filtro level."})
        filtro = FiltroNivelSerializer(data=parametros)
        filtro.is_valid(raise_exception=True)
        puntajes = listar_puntajes(barberia, filtro.validated_data.get("level"))
        return Response(PuntajeListadoSerializer(puntajes, many=True).data)
