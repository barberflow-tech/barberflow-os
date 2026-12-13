import logging

from django.db import DatabaseError
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import (
    APIException,
    NotFound,
    PermissionDenied,
    ValidationError,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.barberias.models import barberia_de
from apps.barberos.context import barbero_de
from apps.barberos.models import Barbero
from apps.calificaciones.services_enlace import avisar_cobro
from apps.inventario.serializers import AlertaInventarioSerializer
from apps.usuarios.permissions import SoloAdministrador, SoloBarbero

from . import metricas, nomina, services
from .cierre_caja import (
    CajaSinMovimientosError,
    FechaCierreInvalidaError,
    cerrar_caja,
)
from .models import CierreCaja, EstadoComision, EstadoPago
from .serializers import (
    CierreCajaSerializer,
    CitaPorCobrarSerializer,
    CrearPagoSerializer,
    DashboardAnaliticoSerializer,
    DashboardQuerySerializer,
    DetalleComisionSerializer,
    FechaCierreSerializer,
    NominaBarberoSerializer,
    PagoAdminResumenSerializer,
    PagoResumenSerializer,
    PagosDelDiaQuerySerializer,
    RangoNominaSerializer,
    ReciboSerializer,
    ResumenDiarioQuerySerializer,
    ResumenDiarioSerializer,
    SaldoBarberoSerializer,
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
    (la referencia es opcional y solo con tarjeta). Responde 201 con el recibo y
    `inventory_alerts`: los insumos sin existencias suficientes (HU-14). Ya
    confirmado el cobro, se envía al cliente el enlace para calificar (HU-18); un
    fallo del correo no cambia la respuesta.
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
        except services.JornadaCerradaError as exc:
            return Response(
                {"detail": str(exc), "code": "cash_day_closed"},
                status=status.HTTP_409_CONFLICT,
            )
        except DatabaseError as exc:
            # registrar_pago ya hizo ROLLBACK; se responde JSON en vez de un 500 HTML.
            logger.exception("Fallo al registrar el pago")
            raise ErrorAlRegistrarPago() from exc

        avisar_cobro(pago.appointment_id)
        recibo = ReciboSerializer(pago).data
        alertas = pago.alertas_inventario.select_related("producto")
        recibo["inventory_alerts"] = AlertaInventarioSerializer(alertas, many=True).data
        return Response(recibo, status=status.HTTP_201_CREATED)


class ResumenDiarioView(AdministradorDeBarberiaView):
    """Detalle y totales de los cobros del día solicitado en hora de Bogotá."""

    def get(self, request) -> Response:
        barberia = self.barberia_administrada(request)
        consulta = ResumenDiarioQuerySerializer(data=request.query_params.dict())
        consulta.is_valid(raise_exception=True)
        resumen = services.resumir_pagos_del_dia(
            barberia, consulta.validated_data.get("date")
        )
        return Response(ResumenDiarioSerializer(resumen).data)


class DashboardAnaliticoView(AdministradorDeBarberiaView):
    """GET /api/v1/analytics/dashboard?days=30: métricas de los últimos 30 días.

    Ingresos, servicios más vendidos y barbero con más ingresos, calculados con
    los cobros de la barbería del administrador (HU-16). 401 sin sesión, 403 si
    no es administrador o no tiene barbería y 400 si `days` no es 30. Sin cobros
    responde 200 con las listas vacías. La respuesta no se guarda en caché.
    """

    def get(self, request) -> Response:
        barberia = self.barberia_administrada(request)
        DashboardQuerySerializer(data=request.query_params).is_valid(
            raise_exception=True
        )
        resumen = metricas.resumir_dashboard(barberia)
        respuesta = Response(DashboardAnaliticoSerializer(resumen).data)
        respuesta["Cache-Control"] = "no-store"
        return respuesta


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


class NominaView(AdministradorDeBarberiaView):
    def get(self, request):
        barberia = self.barberia_administrada(request)
        rango = RangoNominaSerializer(data=request.query_params)
        rango.is_valid(raise_exception=True)
        filas = nomina.listar_nomina(barberia, **rango.validated_data)
        return Response(NominaBarberoSerializer(filas, many=True).data)


class ComisionesBarberoView(AdministradorDeBarberiaView):
    def get(self, request, barbero_id: int):
        barberia = self.barberia_administrada(request)
        barbero = get_object_or_404(Barbero, pk=barbero_id, barberia=barberia)
        rango = RangoNominaSerializer(data=request.query_params)
        rango.is_valid(raise_exception=True)
        comisiones = nomina.listar_comisiones(barbero, **rango.validated_data)
        return Response(DetalleComisionSerializer(comisiones, many=True).data)


class MiSaldoBarberoView(APIView):
    permission_classes = [SoloBarbero]

    def get(self, request):
        barbero = barbero_de(request.user)
        barberia = barberia_de(request.user)
        if barbero is None or barberia is None or barberia.pk != barbero.barberia_id:
            raise PermissionDenied("Tu cuenta no está vinculada a un barbero activo.")

        comisiones = list(nomina.listar_comisiones(barbero))
        saldo = sum(
            comision.commission_amount
            for comision in comisiones
            if comision.status == EstadoComision.PENDING
        )
        datos = {"pending_balance": saldo, "commissions": comisiones}
        return Response(SaldoBarberoSerializer(datos).data)


class CierreCajaView(AdministradorDeBarberiaView):
    """/api/v1/cash-closings: consulta (GET) o confirma (POST) el cierre de un día.

    GET ?date=YYYY-MM-DD responde el cierre o 404 si ese día sigue abierto.
    POST {"date": "YYYY-MM-DD"} cierra el día y liquida sus comisiones; repetirlo
    devuelve el mismo cierre. 400 con fecha inválida o futura, y 409
    (`cash_day_without_payments`) si no hay cobros que cerrar.
    """

    def get(self, request) -> Response:
        barberia = self.barberia_administrada(request)
        consulta = FechaCierreSerializer(data=request.query_params)
        consulta.is_valid(raise_exception=True)
        cierre = CierreCaja.objects.filter(
            barberia=barberia, dia=consulta.validated_data["date"]
        ).first()
        if cierre is None:
            raise NotFound("La caja de ese día no se ha cerrado.")
        return Response(CierreCajaSerializer(cierre).data)

    def post(self, request) -> Response:
        self.barberia_administrada(request)
        entrada = FechaCierreSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        try:
            cierre = cerrar_caja(
                administrador=request.user, dia=entrada.validated_data["date"]
            )
        except FechaCierreInvalidaError as exc:
            raise ValidationError({"date": [str(exc)]}) from exc
        except CajaSinMovimientosError as exc:
            return Response(
                {"detail": str(exc), "code": "cash_day_without_payments"},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(CierreCajaSerializer(cierre).data)
