import logging

from django.db import DatabaseError
from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.barberias.models import barberia_de
from apps.usuarios.permissions import SoloAdministrador

from . import services
from .models import EstadoPago
from .serializers import (
    CitaPorCobrarSerializer,
    CrearPagoSerializer,
    PagoAdminResumenSerializer,
    PagoResumenSerializer,
    PagosDelDiaQuerySerializer,
    ReciboSerializer,
)

logger = logging.getLogger(__name__)


class PagoYaRegistrado(APIException):
    """409: la cita ya esta pagada. Lleva `code` y `payment_status` para el cliente."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "La cita ya fue pagada."
    default_code = "payment_already_registered"

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(
            {
                "detail": detail or self.default_detail,
                "code": self.default_code,
                "payment_status": EstadoPago.PAID.value,
            }
        )


class CitaNoCobrable(APIException):
    """409: la cita no esta COMPLETED. Lleva `code` y el estado actual de la cita."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "Solo se puede cobrar una cita completada."
    default_code = "appointment_not_payable"

    def __init__(self, detail: str | None = None, estado_cita: str = "") -> None:
        super().__init__(
            {
                "detail": detail or self.default_detail,
                "code": self.default_code,
                "appointment_status": estado_cita,
            }
        )


class ErrorAlRegistrarPago(APIException):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = "No se pudo registrar el pago. Intenta de nuevo."
    default_code = "error_al_registrar_pago"


class FinanzasView(APIView):
    """GET /api/v1/admin/finanzas: punto de entrada protegido del módulo de finanzas.

    Por ahora solo fija el control de acceso de HU-09: los datos financieros
    (ingresos, reportes, métricas y exportaciones) son solo del administrador.
    Sin token responde 401, y con rol barbero o cliente, 403. Los datos reales
    llegan con el POS y las comisiones (Épica 3), que deben colgar de esta
    ruta o de otras con el mismo permiso.
    """

    permission_classes = [SoloAdministrador]

    def get(self, request):
        return Response({"detail": "Acceso concedido al módulo de finanzas."})


class AdministradorDeBarberiaView(APIView):
    """Base de las vistas de caja: solo el administrador, acotado a su barbería."""

    permission_classes = [SoloAdministrador]

    def barberia_administrada(self, request):
        barberia = barberia_de(request.user)
        if barberia is None:
            raise PermissionDenied("El administrador no pertenece a ninguna barbería.")
        return barberia


class PagosView(AdministradorDeBarberiaView):
    """/api/v1/payments: cobra una cita (POST) o lista los cobros del día (GET).

    POST body: {"appointment": id, "method": "CASH" | "CARD", "reference": "..."}
    (la referencia es opcional y solo con tarjeta). Responde 201 con el recibo.
    401 sin sesión, 403 si no es administrador, 404 si la cita no existe o es de
    otra barbería, y 409 si la cita ya está pagada (`payment_already_registered`)
    o no está completada (`appointment_not_payable`).

    GET ?date=YYYY-MM-DD lista los pagos de ese día (hoy por defecto).
    """

    def get(self, request):
        barberia = self.barberia_administrada(request)
        consulta = PagosDelDiaQuerySerializer(data=request.query_params)
        consulta.is_valid(raise_exception=True)
        pagos = services.listar_pagos_del_dia(
            barberia, consulta.validated_data.get("date")
        )
        return Response(PagoAdminResumenSerializer(pagos, many=True).data)

    def post(self, request):
        barberia = self.barberia_administrada(request)
        entrada = CrearPagoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data

        try:
            pago = services.registrar_pago(
                cita_id=datos["appointment"],
                barberia=barberia,
                administrador=request.user,
                metodo=datos["method"],
                referencia=datos.get("reference", ""),
            )
        except services.CitaNoEncontradaError as exc:
            raise NotFound(str(exc)) from exc
        except services.PagoYaRegistradoError as exc:
            raise PagoYaRegistrado(str(exc)) from exc
        except services.CitaNoCobrableError as exc:
            raise CitaNoCobrable(str(exc), exc.estado_cita) from exc
        except DatabaseError as exc:
            # registrar_pago ya hizo ROLLBACK; se responde JSON en vez de un 500 HTML.
            logger.exception("Fallo al registrar el pago")
            raise ErrorAlRegistrarPago() from exc

        return Response(ReciboSerializer(pago).data, status=status.HTTP_201_CREATED)


class PagosPendientesView(AdministradorDeBarberiaView):
    """GET /api/v1/payments/pending: citas completadas que esperan su cobro."""

    def get(self, request):
        barberia = self.barberia_administrada(request)
        citas = services.listar_citas_por_cobrar(barberia)
        return Response(CitaPorCobrarSerializer(citas, many=True).data)


class MisPagosView(APIView):
    """GET /api/v1/payments/mine: recibos de las citas que el usuario reservó."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        pagos = services.listar_mis_pagos(request.user)
        return Response(PagoResumenSerializer(pagos, many=True).data)


class ReciboView(APIView):
    """GET /api/v1/payments/{id}/receipt: datos del recibo de un pago.

    Lo ven el administrador de la barbería y el cliente dueño de la cita. 401 sin
    sesión, 403 para cualquier otro usuario y 404 si no existe (o es de otra
    barbería, para un administrador).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, pago_id: int):
        try:
            pago = services.obtener_recibo(pago_id=pago_id, usuario=request.user)
        except services.ReciboNoEncontradoError as exc:
            raise NotFound(str(exc)) from exc
        except services.SinAccesoAlReciboError as exc:
            raise PermissionDenied(str(exc)) from exc
        return Response(ReciboSerializer(pago).data)
