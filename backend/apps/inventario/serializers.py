"""Serializers del inventario: solo forma de datos (HU-14 / SCRUM-105).

Los nombres siguen el contrato que ya consume el frontend
(`frontend/src/lib/inventarioApi.ts`): `stock`, `service_id`, `product_id`...
Las reglas de negocio viven en `services`.
"""

from rest_framework import serializers

from .models import UNIDAD_POR_DEFECTO, AlertaInventario, InsumoServicio, Producto

# Un ID mayor no cabe en un BigAutoField y una cantidad mayor no cabe en un
# PositiveIntegerField: se rechazan aqui y no en la base.
ID_MAXIMO = 999_999_999_999_999_999
ENTERO_MAXIMO = 2_147_483_647


class ProductoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Producto
        fields = ["id", "name", "unit", "stock"]
        read_only_fields = fields


class CrearProductoSerializer(serializers.Serializer):
    """Cuerpo de POST /inventory/products."""

    name = serializers.CharField(max_length=150, trim_whitespace=True)
    unit = serializers.CharField(
        max_length=20, trim_whitespace=True, default=UNIDAD_POR_DEFECTO
    )
    stock = serializers.IntegerField(min_value=0, max_value=ENTERO_MAXIMO, default=0)


class AjustarExistenciasSerializer(serializers.Serializer):
    """Cuerpo de PATCH /inventory/products/{id}.

    El frontend envia `stock` y `quantity` con el mismo valor; basta uno.
    """

    stock = serializers.IntegerField(
        min_value=0, max_value=ENTERO_MAXIMO, required=False
    )
    quantity = serializers.IntegerField(
        min_value=0, max_value=ENTERO_MAXIMO, required=False
    )

    def validate(self, attrs):
        valores = {attrs.get("stock"), attrs.get("quantity")} - {None}
        if not valores:
            raise serializers.ValidationError({"stock": "Indica la cantidad."})
        if len(valores) > 1:
            raise serializers.ValidationError(
                {"stock": "stock y quantity no coinciden."}
            )
        return {"stock": valores.pop()}


class InsumoServicioSerializer(serializers.ModelSerializer):
    service_id = serializers.IntegerField(source="servicio_id")
    service_name = serializers.CharField(source="servicio.name")
    product_id = serializers.IntegerField(source="producto_id")
    product_name = serializers.CharField(source="producto.name")

    class Meta:
        model = InsumoServicio
        fields = [
            "id",
            "service_id",
            "service_name",
            "product_id",
            "product_name",
            "quantity",
        ]
        read_only_fields = fields


class AsignarInsumoSerializer(serializers.Serializer):
    """Cuerpo de POST /inventory/service-supplies."""

    service_id = serializers.IntegerField(min_value=1, max_value=ID_MAXIMO)
    product_id = serializers.IntegerField(min_value=1, max_value=ID_MAXIMO)
    quantity = serializers.IntegerField(min_value=1, max_value=ENTERO_MAXIMO)


class AlertaInventarioSerializer(serializers.ModelSerializer):
    """Lo que la caja ve de una alerta al cobrar: el producto y lo que falto."""

    product_id = serializers.IntegerField(source="producto_id")
    product_name = serializers.CharField(source="producto.name")

    class Meta:
        model = AlertaInventario
        fields = ["product_id", "product_name", "missing"]
        read_only_fields = fields
