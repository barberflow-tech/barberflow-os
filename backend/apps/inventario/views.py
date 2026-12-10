"""Inventario del administrador (HU-14 / SCRUM-105).

Solo el administrador, acotado a su barberia (401 sin sesion, 403 con otro
rol). Las vistas solo traducen HTTP <-> `services`.
"""

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from apps.finanzas.views import AdministradorDeBarberiaView

from . import services
from .serializers import (
    AjustarExistenciasSerializer,
    AsignarInsumoSerializer,
    CrearProductoSerializer,
    InsumoServicioSerializer,
    ProductoSerializer,
)


def conflicto(error: Exception, codigo: str) -> Response:
    return Response(
        {"detail": str(error), "code": codigo}, status=status.HTTP_409_CONFLICT
    )


class ProductosView(AdministradorDeBarberiaView):
    """GET y POST /api/v1/inventory/products: lista o crea productos."""

    def get(self, request):
        productos = services.listar_productos(self.barberia_administrada(request))
        return Response(ProductoSerializer(productos, many=True).data)

    def post(self, request):
        barberia = self.barberia_administrada(request)
        entrada = CrearProductoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        try:
            producto = services.crear_producto(
                barberia=barberia,
                nombre=datos["name"],
                unidad=datos["unit"],
                existencias=datos["stock"],
                usuario=request.user,
            )
        except services.ProductoDuplicadoError as exc:
            return conflicto(exc, "product_already_exists")
        return Response(
            ProductoSerializer(producto).data, status=status.HTTP_201_CREATED
        )


class ProductoView(AdministradorDeBarberiaView):
    """PATCH /api/v1/inventory/products/{id}: fija el stock contado a mano."""

    def patch(self, request, producto_id: int):
        barberia = self.barberia_administrada(request)
        entrada = AjustarExistenciasSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        try:
            producto = services.ajustar_existencias(
                producto_id=producto_id,
                barberia=barberia,
                existencias=entrada.validated_data["stock"],
                usuario=request.user,
            )
        except services.ProductoNoEncontradoError as exc:
            raise NotFound(str(exc)) from exc
        return Response(ProductoSerializer(producto).data)


class InsumosServicioView(AdministradorDeBarberiaView):
    """GET y POST /api/v1/inventory/service-supplies: que consume cada servicio."""

    def get(self, request):
        insumos = services.listar_insumos(self.barberia_administrada(request))
        return Response(InsumoServicioSerializer(insumos, many=True).data)

    def post(self, request):
        barberia = self.barberia_administrada(request)
        entrada = AsignarInsumoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        try:
            insumo = services.asignar_insumo(
                barberia=barberia,
                servicio_id=datos["service_id"],
                producto_id=datos["product_id"],
                cantidad=datos["quantity"],
            )
        except services.InsumoYaAsignadoError as exc:
            return conflicto(exc, "supply_already_assigned")
        except (
            services.ServicioNoEncontradoError,
            services.ProductoNoEncontradoError,
        ) as exc:
            raise NotFound(str(exc)) from exc
        return Response(
            InsumoServicioSerializer(insumo).data, status=status.HTTP_201_CREATED
        )
