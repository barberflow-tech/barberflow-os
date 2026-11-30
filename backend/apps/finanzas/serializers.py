"""Serializers de finanzas (HU-11): solo forma de datos, sin reglas de negocio.

Las reglas (estado de la cita, propiedad, numeracion) viven en `services`.
"""

from rest_framework import serializers

from apps.citas.models import Cita

from . import services
from .models import EstadoPago, Pago

# Un ID mayor no cabe en un BigAutoField: se rechaza aqui y no en la consulta.
ID_MAXIMO = 999_999_999_999_999_999


class CrearPagoSerializer(serializers.Serializer):
    """Payload de POST /api/v1/payments."""

    appointment = serializers.IntegerField(min_value=1, max_value=ID_MAXIMO)
    method = serializers.ChoiceField(choices=Pago.Metodo.choices)
    reference = serializers.CharField(
        required=False, allow_blank=True, trim_whitespace=True, max_length=60
    )

    def validate(self, attrs):
        if attrs["method"] != Pago.Metodo.CARD and attrs.get("reference"):
            raise serializers.ValidationError(
                {"reference": "La referencia solo aplica a pagos con tarjeta."}
            )
        return attrs


class PagosDelDiaQuerySerializer(serializers.Serializer):
    """Parametros de GET /api/v1/payments: `date` es opcional (hoy por defecto)."""

    date = serializers.DateField(required=False)


class PagoResumenSerializer(serializers.ModelSerializer):
    """Pago tal como lo ve quien lo consulta en una lista (p. ej. «Mis recibos»)."""

    receipt_code = serializers.SerializerMethodField()
    method_label = serializers.CharField(source="get_method_display", read_only=True)
    payment_status = serializers.SerializerMethodField()

    class Meta:
        model = Pago
        fields = [
            "id",
            "appointment",
            "receipt_code",
            "paid_at",
            "amount",
            "method",
            "method_label",
            "client_name",
            "service_name",
            "payment_status",
        ]
        read_only_fields = fields

    def get_receipt_code(self, pago) -> str:
        return services.formatear_codigo_recibo(pago.receipt_number)

    def get_payment_status(self, pago) -> str:
        # Tener Pago es estar pagada: no hace falta releer la cita.
        return EstadoPago.PAID


class PagoAdminResumenSerializer(PagoResumenSerializer):
    """Lo mismo para el administrador, con la referencia y quien cobro."""

    class Meta(PagoResumenSerializer.Meta):
        fields = [*PagoResumenSerializer.Meta.fields, "card_reference", "collected_by"]
        read_only_fields = fields


class ReciboSerializer(PagoResumenSerializer):
    """Datos del recibo: lo que se imprime, sin la referencia ni quien cobro."""

    class Meta(PagoResumenSerializer.Meta):
        fields = [
            "id",
            "appointment",
            "receipt_number",
            "receipt_code",
            "paid_at",
            "barberia_name",
            "client_name",
            "service_name",
            "barber_name",
            "amount",
            "method",
            "method_label",
            "payment_status",
        ]
        read_only_fields = fields


class CitaPorCobrarSerializer(serializers.ModelSerializer):
    """Cita completada que espera su cobro en la caja."""

    client_name = serializers.SerializerMethodField()
    service_name = serializers.CharField(source="service.name", read_only=True)
    barber_name = serializers.CharField(source="barber.name", read_only=True)
    payment_status = serializers.SerializerMethodField()

    class Meta:
        model = Cita
        fields = [
            "id",
            "client_name",
            "contact_phone",
            "service_name",
            "barber_name",
            "start_at",
            "end_at",
            "price",
            "payment_status",
        ]
        read_only_fields = fields

    def get_client_name(self, cita) -> str:
        return services.nombre_del_cliente(cita)

    def get_payment_status(self, cita) -> str:
        return services.estado_de_pago(cita)
