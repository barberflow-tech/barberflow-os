import logging

from django.db import DatabaseError
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import (
    APIException,
    NotFound,
    PermissionDenied,
    ValidationError,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.barberias.models import barberia_de
from apps.barberos.context import barbero_de
from apps.barberos.models import Barbero
from apps.catalogo.context import obtener_barberia_catalogo
from apps.pagos.models import EstadoAbono
from apps.usuarios.models import Rol, nombre_de, rol_de
from apps.usuarios.permissions import HasRole, SoloBarbero

from . import services, services_ficha
from .models import BloqueoAgenda, Cita
from .serializers import (
    BloqueoAgendaSerializer,
    CitaAgendaBarberoSerializer,
    CitaCanceladaSerializer,
    CitaHistorialSerializer,
    CitaPerfilSerializer,
    CitaReservadaSerializer,
    CitaSerializer,
    CrearCitaSerializer,
    DisponibilidadQuerySerializer,
    DisponibilidadResponseSerializer,
    NotaClienteSerializer,
    ReprogramarCitaSerializer,
    VisitaClienteSerializer,
)

logger = logging.getLogger(__name__)


def barberia_para_reservar(usuario):
    """Barbería en la que el usuario puede ver disponibilidad y reservar.

    El personal usa la de su membresía. Un cliente (o un visitante sin
    cuenta) no tiene membresía, así que reserva en la barbería del catálogo,
    la misma que ve en GET /services: contexto temporal hasta que exista la
    selección de barbería. Cualquier otro usuario sin membresía recibe None.
    """
    if not usuario.is_authenticated:
        return obtener_barberia_catalogo()
    barberia = barberia_de(usuario)
    if barberia is None and rol_de(usuario) == Rol.CLIENTE:
        return obtener_barberia_catalogo()
    return barberia


class ReservaVisitanteThrottle(AnonRateThrottle):
    """Limita las reservas sin cuenta por IP (las autenticadas no se limitan)."""

    scope = "reserva_visitante"


class ReservaEnConflicto(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "La franja seleccionada ya no esta disponible."
    default_code = "franja_no_disponible"


class RetencionActiva(APIException):
    """El cliente ya retiene una franja de esta barberia esperando su abono (409).

    La respuesta lleva el abono pendiente para que la interfaz lo retome.
    """

    status_code = status.HTTP_409_CONFLICT
    default_code = "retencion_activa"

    def __init__(self, error: services.RetencionActivaError):
        super().__init__(
            detail={
                "detail": str(error),
                "code": "ACTIVE_DEPOSIT_HOLD",
                "deposit": {
                    "reference": error.referencia,
                    "amount": str(error.monto),
                    "expires_at": error.vence_en.isoformat(),
                },
            }
        )


class AbonoNoDisponible(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = (
        "No pudimos iniciar el cobro del abono. Intenta de nuevo en unos minutos."
    )
    default_code = "abono_no_disponible"


class ErrorAlGuardarCita(APIException):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = "No se pudo registrar la cita. Intenta de nuevo."
    default_code = "error_al_guardar_cita"


class CitaNoModificable(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "La cita ya no se puede modificar."
    default_code = "cita_no_modificable"


class ErrorAlCancelarCita(APIException):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = "No se pudo cancelar la cita. Intenta de nuevo."
    default_code = "error_al_cancelar_cita"


class ReprogramacionTardia(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = services.MENSAJE_REPROGRAMACION_TARDIA
    default_code = "reprogramacion_tardia"


class ErrorAlReprogramarCita(APIException):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = "No se pudo reprogramar la cita. Intenta de nuevo."
    default_code = "error_al_reprogramar_cita"


class CrearCitaView(APIView):
    """/api/v1/appointments: crea una cita (POST) o lista las del cliente (GET).

    GET exige sesion y devuelve las citas activas (PENDING o CONFIRMED) del
    usuario que aun no terminaron, de la mas proxima a la mas lejana: es lo que
    el perfil muestra para cancelar o reprogramar (HU-03). Incluye las retenidas
    cuyo abono aun se puede pagar (AWAITING_DEPOSIT, con `deposit`, HU-20).

    POST crea una cita: CONFIRMED, o AWAITING_DEPOSIT con el abono a pagar si el
    riesgo del cliente supera el umbral (HU-20; la respuesta trae `deposit_required`
    y `deposit`). Es publica: con sesion la cita queda a nombre del usuario (acotada a su
    barberia, 403 si no tiene) y guarda el contacto si se envia; sin sesion exige nombre y celular de contacto
    y se limita por IP. 409 si la franja esta ocupada o si el cliente ya retiene otra
    en esa barberia (`ACTIVE_DEPOSIT_HOLD`); 503 si no se puede cobrar el abono. Los
    errores usan el formato estandar de DRF ({"detail": ...} o errores por campo).
    """

    permission_classes = [AllowAny]
    throttle_classes = [ReservaVisitanteThrottle]

    def get_permissions(self):
        if self.request.method == "GET":
            return [IsAuthenticated()]
        return super().get_permissions()

    def get(self, request):
        ahora = timezone.now()
        # Una retencion solo se lista mientras su abono aun se puede pagar (HU-20).
        por_pagar = Q(
            status=Cita.Estado.AWAITING_DEPOSIT,
            start_at__gt=ahora,
            abono__status=EstadoAbono.PENDING,
            abono__expires_at__gt=ahora,
        )
        citas = (
            Cita.objects.filter(client=request.user, end_at__gt=ahora)
            .filter(
                Q(status__in=[Cita.Estado.PENDING, Cita.Estado.CONFIRMED]) | por_pagar
            )
            .select_related("service", "barber", "abono")
            .prefetch_related("barber__horarios")
            .order_by("start_at", "pk")
        )
        return Response(CitaPerfilSerializer(citas, many=True).data)

    def post(self, request):
        barberia = barberia_para_reservar(request.user)
        if barberia is None:
            raise PermissionDenied("El usuario no pertenece a ninguna barberia.")

        es_visitante = not request.user.is_authenticated
        entrada = CrearCitaSerializer(
            data=request.data, barberia=barberia, requiere_contacto=es_visitante
        )
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data

        try:
            cita = services.crear_cita(
                cliente=None if es_visitante else request.user,
                # Con sesión el contacto es opcional: el nombre y el celular que
                # el cliente confirma al reservar quedan en la cita.
                contacto_nombre=datos.get("contact_name", ""),
                contacto_celular=datos.get("contact_phone", ""),
                barberia=barberia,
                barbero_id=datos["barber"].pk,
                servicio_id=datos["service"].pk,
                inicio=datos["start_at"],
            )
        except services.FranjaNoDisponibleError as exc:
            raise ReservaEnConflicto(str(exc)) from exc
        except services.RetencionActivaError as exc:
            raise RetencionActiva(exc) from exc
        except services.AbonoNoDisponibleError as exc:
            # Falla cerrada: con riesgo alto no se reserva sin poder cobrar el abono.
            logger.error("No se pudo iniciar el cobro del abono: %s", exc)
            raise AbonoNoDisponible() from exc
        except (services.HorarioInvalidoError, services.RecursoInactivoError) as exc:
            # Estado que cambio entre la validacion y el bloqueo.
            raise ValidationError({"detail": str(exc)}) from exc
        except DatabaseError as exc:
            # crear_cita ya hizo ROLLBACK; se responde JSON en vez de un 500 HTML.
            logger.exception("Fallo al guardar la cita")
            raise ErrorAlGuardarCita() from exc

        return Response(
            CitaReservadaSerializer(cita).data, status=status.HTTP_201_CREATED
        )


class HistorialCitasView(APIView):
    """GET /api/v1/appointments/history: citas del cliente que ya no están activas.

    Exige sesión. Devuelve las que el cliente canceló y las que vencieron
    (PENDING o CONFIRMED con la hora ya pasada, o NO_SHOW), de la más reciente
    a la más antigua. Las completadas no entran: no se cancelaron ni se perdieron.
    """

    permission_classes = [IsAuthenticated]
    # Tope para que un historial largo no pese: el cliente ve lo más reciente.
    MAXIMO = 50

    def get(self, request):
        citas = (
            Cita.objects.filter(client=request.user)
            .filter(
                Q(status__in=[Cita.Estado.CANCELLED, Cita.Estado.NO_SHOW])
                | Q(
                    status__in=[Cita.Estado.PENDING, Cita.Estado.CONFIRMED],
                    end_at__lte=timezone.now(),
                )
            )
            .select_related("service", "barber")
            .prefetch_related("barber__horarios")
            .order_by("-start_at", "-pk")[: self.MAXIMO]
        )
        return Response(CitaHistorialSerializer(citas, many=True).data)


class CancelarCitaView(APIView):
    """POST /api/v1/appointments/{id}/cancel: el propietario cancela su cita.

    Sin cuerpo. Exige sesión (401) y ser el propietario (403); la cita
    inexistente da 404 y la que ya no se puede modificar, 409. Si falta la antelación mínima o
    menos se cancela igual y la respuesta marca `late_cancellation`.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, cita_id: int):
        try:
            cita = services.cancelar_cita(cita_id=cita_id, usuario=request.user)
        except services.CitaNoEncontradaError as exc:
            raise NotFound(str(exc)) from exc
        except services.NoEsPropietarioError as exc:
            raise PermissionDenied(str(exc)) from exc
        except services.EstadoCitaInvalidoError as exc:
            raise CitaNoModificable(str(exc)) from exc
        except DatabaseError as exc:
            # cancelar_cita ya hizo ROLLBACK; se responde JSON en vez de un 500 HTML.
            logger.exception("Fallo al cancelar la cita")
            raise ErrorAlCancelarCita() from exc

        return Response(CitaCanceladaSerializer(cita).data, status=status.HTTP_200_OK)


class ReprogramarCitaView(APIView):
    """POST /api/v1/appointments/{id}/reschedule: el propietario cambia la hora.

    Body: {"start_at": "<ISO 8601 con zona>"}. Mantiene barbero y servicio.
    401 sin sesión, 403 si no es el propietario, 404 si no existe, 400 si
    falta la antelación mínima o menos (`reprogramacion_tardia`) o la hora no es válida, y
    409 si la franja ya está ocupada o la cita ya no se puede modificar.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, cita_id: int):
        entrada = ReprogramarCitaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        try:
            cita = services.reprogramar_cita(
                cita_id=cita_id,
                usuario=request.user,
                nuevo_inicio=entrada.validated_data["start_at"],
            )
        except services.CitaNoEncontradaError as exc:
            raise NotFound(str(exc)) from exc
        except services.NoEsPropietarioError as exc:
            raise PermissionDenied(str(exc)) from exc
        except services.ReprogramacionTardiaError as exc:
            raise ReprogramacionTardia(str(exc)) from exc
        except services.FranjaNoDisponibleError as exc:
            raise ReservaEnConflicto(str(exc)) from exc
        except services.EstadoCitaInvalidoError as exc:
            raise CitaNoModificable(str(exc)) from exc
        except (services.HorarioInvalidoError, services.RecursoInactivoError) as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        except DatabaseError as exc:
            # reprogramar_cita ya hizo ROLLBACK; se responde JSON en vez de un 500 HTML.
            logger.exception("Fallo al reprogramar la cita")
            raise ErrorAlReprogramarCita() from exc

        return Response(CitaSerializer(cita).data, status=status.HTTP_200_OK)


class DisponibilidadView(APIView):
    """GET /api/v1/availability/: consulta los slots libres de un barbero (publico)."""

    permission_classes = [AllowAny]

    def get(self, request):
        barberia = barberia_para_reservar(request.user)

        if barberia is None:
            raise PermissionDenied("El usuario no pertenece a ninguna barbería.")

        entrada = DisponibilidadQuerySerializer(data=request.query_params)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data

        barbero = Barbero.objects.filter(
            pk=datos["barber"],
            barberia=barberia,
            is_active=True,
        ).first()

        if barbero is None:
            raise NotFound("El barbero solicitado no existe.")

        try:
            slots = services.obtener_slots_libres(
                barbero=barbero,
                fecha=datos["date"],
                duracion_minutos=datos["slot_duration"],
            )
        except ValueError as exc:
            raise ValidationError({"slot_duration": str(exc)}) from exc

        resultado = DisponibilidadResponseSerializer(
            {
                "barber": barbero.pk,
                "date": datos["date"],
                "slot_duration": datos["slot_duration"],
                "available_slots": slots,
            }
        )

        return Response(resultado.data, status=status.HTTP_200_OK)


class GestionBloqueosView(APIView):
    permission_classes = [HasRole(Rol.ADMIN)]

    def barberia_administrada(self, request):
        barberia = barberia_de(request.user)
        if barberia is None:
            raise PermissionDenied("El administrador no pertenece a ninguna barbería.")
        return barberia


class BloqueosAgendaView(GestionBloqueosView):
    def get(self, request):
        barberia = self.barberia_administrada(request)
        bloqueos = BloqueoAgenda.objects.filter(
            barber__barberia=barberia
        ).con_citas_afectadas()
        return Response(BloqueoAgendaSerializer(bloqueos, many=True).data)

    def post(self, request):
        barberia = self.barberia_administrada(request)
        entrada = BloqueoAgendaSerializer(data=request.data, barberia=barberia)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data

        try:
            bloqueo = services.crear_bloqueo(
                barberia=barberia,
                barbero_id=datos["barber"].pk,
                inicio=datos["start_at"],
                fin=datos["end_at"],
                motivo=datos["reason"],
            )
        except services.RecursoInactivoError as exc:
            raise ValidationError({"barber": str(exc)}) from exc

        # Fuera de la transaccion de crear_bloqueo: el aviso sale solo si el
        # bloqueo ya quedo confirmado, y un fallo de envio no lo deshace.
        services.notificar_citas_afectadas(bloqueo)
        bloqueo = BloqueoAgenda.objects.con_citas_afectadas().get(pk=bloqueo.pk)
        return Response(
            BloqueoAgendaSerializer(bloqueo).data, status=status.HTTP_201_CREATED
        )


class BloqueoAgendaDetalleView(GestionBloqueosView):
    def put(self, request, pk):
        barberia = self.barberia_administrada(request)
        bloqueo = get_object_or_404(BloqueoAgenda, pk=pk, barber__barberia=barberia)
        entrada = BloqueoAgendaSerializer(data=request.data, barberia=barberia)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data

        try:
            services.actualizar_bloqueo(
                bloqueo=bloqueo,
                barberia=barberia,
                barbero_id=datos["barber"].pk,
                inicio=datos["start_at"],
                fin=datos["end_at"],
                motivo=datos["reason"],
            )
        except services.RecursoInactivoError as exc:
            raise ValidationError({"barber": str(exc)}) from exc

        services.notificar_citas_afectadas(bloqueo)
        bloqueo = BloqueoAgenda.objects.con_citas_afectadas().get(pk=bloqueo.pk)
        return Response(BloqueoAgendaSerializer(bloqueo).data)

    def delete(self, request, pk):
        barberia = self.barberia_administrada(request)
        bloqueo = get_object_or_404(BloqueoAgenda, pk=pk, barber__barberia=barberia)
        bloqueo.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CitasAsignadasView(APIView):
    permission_classes = [SoloBarbero]

    def barbero_asignado(self, usuario) -> Barbero:
        barbero = barbero_de(usuario)
        barberia = barberia_de(usuario)
        if barbero is None or barberia is None or barbero.barberia_id != barberia.pk:
            raise PermissionDenied("Tu cuenta no está vinculada a un barbero activo.")
        return barbero


class AgendaBarberoView(CitasAsignadasView):
    def get(self, request):
        barbero = self.barbero_asignado(request.user)
        ahora = timezone.now()
        citas = services.listar_agenda_barbero(
            barbero,
            ahora,
            incluir_sin_cerrar=request.query_params.get("include_overdue") == "1",
        )
        datos = CitaAgendaBarberoSerializer(citas, many=True, context={"ahora": ahora})
        return Response(datos.data)


class CompletarCitaBarberoView(CitasAsignadasView):
    def post(self, request, cita_id: int):
        barbero = self.barbero_asignado(request.user)
        try:
            cita = services.completar_cita_barbero(cita_id=cita_id, barbero=barbero)
        except services.CitaNoEncontradaError as exc:
            raise NotFound(str(exc)) from exc
        except services.EstadoCitaInvalidoError as exc:
            raise CitaNoModificable(str(exc)) from exc
        return Response({"id": cita.pk, "status": cita.status})


class NoAsistioCitaBarberoView(CitasAsignadasView):
    def post(self, request, cita_id: int):
        barbero = self.barbero_asignado(request.user)
        try:
            cita = services.marcar_no_asistio_barbero(cita_id=cita_id, barbero=barbero)
        except services.CitaNoEncontradaError as exc:
            raise NotFound(str(exc)) from exc
        except services.EstadoCitaInvalidoError as exc:
            raise CitaNoModificable(str(exc)) from exc
        return Response({"id": cita.pk, "status": cita.status})


class FichaClienteView(APIView):
    """Base de la ficha del cliente (HU-17): barbero o admin, nunca el cliente."""

    permission_classes = [HasRole(Rol.BARBERO, Rol.ADMIN)]

    def cliente_atendido(self, request, cliente_id: int):
        barberia = barberia_de(request.user)
        if barberia is None:
            raise PermissionDenied("Tu cuenta no pertenece a una barbería activa.")
        barbero = None
        if rol_de(request.user) == Rol.BARBERO:
            barbero = barbero_de(request.user)
            if barbero is None or barbero.barberia_id != barberia.pk:
                raise PermissionDenied(
                    "Tu cuenta no está vinculada a un barbero activo."
                )
        try:
            cliente = services_ficha.obtener_cliente(int(cliente_id), barberia, barbero)
        except services_ficha.ClienteNoEncontradoError as exc:
            raise NotFound(str(exc)) from exc
        return cliente, barberia


class HistorialClienteView(FichaClienteView):
    def get(self, request, cliente_id: int) -> Response:
        cliente, barberia = self.cliente_atendido(request, cliente_id)
        visitas = services_ficha.listar_visitas(cliente, barberia)
        notas = services_ficha.listar_notas(cliente, barberia)
        return Response(
            {
                "client_id": cliente.pk,
                "client_name": nombre_de(cliente) or cliente.get_username(),
                "history": VisitaClienteSerializer(visitas, many=True).data,
                "notes": NotaClienteSerializer(notas, many=True).data,
            }
        )


class NotasClienteView(FichaClienteView):
    def post(self, request, cliente_id: int) -> Response:
        cliente, barberia = self.cliente_atendido(request, cliente_id)
        nota = NotaClienteSerializer(data=request.data)
        nota.is_valid(raise_exception=True)
        nota.save(client=cliente, barberia=barberia, author=request.user)
        return Response(nota.data, status=status.HTTP_201_CREATED)
