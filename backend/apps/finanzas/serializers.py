"""Serializers de finanzas (HU-11): solo forma de datos, sin reglas de negocio.

Las reglas (estado de la cita, propiedad, numeracion) viven en `services`.
"""

from datetime import date

from rest_framework import serializers

from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.citas.models import Cita
from apps.usuarios.models import nombre_de

from . import metricas, services
from .cierre_caja import desglose_del_cierre
from .models import CierreCaja, EstadoPago, Pago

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


class ResumenDiarioQuerySerializer(PagosDelDiaQuerySerializer):
    def validate_date(self, dia: date) -> date:
        if self.initial_data["date"] != dia.isoformat():
            raise serializers.ValidationError("Usa el formato YYYY-MM-DD.")
        if dia == date.max:
            raise serializers.ValidationError("La fecha debe admitir un día siguiente.")
        return dia


class PagoResumenSerializer(serializers.ModelSerializer):
    """Pago tal como lo ve quien lo consulta en una lista (p. ej. «Mis recibos»)."""

    receipt_code = serializers.SerializerMethodField()
    method_label = serializers.CharField(source="get_method_display", read_only=True)
    payment_status = serializers.SerializerMethodField()
    collected_amount = serializers.DecimalField(
        max_digits=10, decimal_places=2, read_only=True
    )

    class Meta:
        model = Pago
        fields = [
            "id",
            "appointment",
            "receipt_code",
            "paid_at",
            "amount",
            "deposit_amount",
            "collected_amount",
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


class TransaccionDiariaSerializer(PagoAdminResumenSerializer):
    paid_at = serializers.DateTimeField(default_timezone=ZONA_HORARIA_BARBERIA)
    collected_by_name = serializers.SerializerMethodField()

    class Meta(PagoAdminResumenSerializer.Meta):
        fields = [
            *PagoAdminResumenSerializer.Meta.fields,
            "barber_name",
            "collected_by_name",
        ]
        read_only_fields = fields

    def get_collected_by_name(self, pago: Pago) -> str:
        cobrador = pago.collected_by
        return nombre_de(cobrador).strip() or cobrador.get_username()


class TotalPorMetodoSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    total = serializers.DecimalField(max_digits=None, decimal_places=2)


class TotalesDiariosSerializer(serializers.Serializer):
    total_transactions = serializers.IntegerField()
    total_amount = serializers.DecimalField(max_digits=None, decimal_places=2)
    deposit_total = serializers.DecimalField(max_digits=None, decimal_places=2)
    by_method = serializers.DictField(child=TotalPorMetodoSerializer())


class ResumenDiarioSerializer(serializers.Serializer):
    date = serializers.DateField()
    currency = serializers.CharField()
    summary = TotalesDiariosSerializer()
    transactions = TransaccionDiariaSerializer(many=True)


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
            "deposit_amount",
            "collected_amount",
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
    deposit_amount = serializers.SerializerMethodField()
    amount_due = serializers.SerializerMethodField()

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
            "deposit_amount",
            "amount_due",
            "payment_status",
        ]
        read_only_fields = fields

    def get_client_name(self, cita) -> str:
        return services.nombre_del_cliente(cita)

    def get_payment_status(self, cita) -> str:
        return services.estado_de_pago(cita)

    def get_deposit_amount(self, cita) -> str:
        return f"{services.abono_aplicado(cita):.2f}"

    def get_amount_due(self, cita) -> str:
        return f"{cita.price - services.abono_aplicado(cita):.2f}"


class RangoNominaSerializer(serializers.Serializer):
    def get_fields(self):
        return {
            "from": serializers.DateField(source="desde", required=False),
            "to": serializers.DateField(source="hasta", required=False),
        }

    def validate(self, attrs):
        desde = attrs.get("desde")
        hasta = attrs.get("hasta")
        if desde is not None and hasta is not None and desde > hasta:
            raise serializers.ValidationError(
                {"to": "La fecha final debe ser igual o posterior a la inicial."}
            )
        return attrs


class NominaBarberoSerializer(serializers.Serializer):
    barber_id = serializers.IntegerField(source="pk")
    name = serializers.CharField()
    commission_percent = serializers.DecimalField(max_digits=5, decimal_places=2)
    pending_balance = serializers.DecimalField(max_digits=None, decimal_places=0)
    period_total = serializers.DecimalField(max_digits=None, decimal_places=0)
    services_count = serializers.IntegerField()


class DetalleComisionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    date = serializers.DateTimeField(source="payment.paid_at")
    service_name = serializers.CharField(source="payment.service_name")
    client_name = serializers.CharField(source="payment.client_name")
    base_amount = serializers.DecimalField(max_digits=10, decimal_places=2)
    percent = serializers.DecimalField(
        source="percentage_applied", max_digits=5, decimal_places=2
    )
    amount = serializers.DecimalField(
        source="commission_amount", max_digits=10, decimal_places=0
    )


class SaldoBarberoSerializer(serializers.Serializer):
    pending_balance = serializers.DecimalField(max_digits=None, decimal_places=0)
    commissions = DetalleComisionSerializer(many=True)


class FechaCierreSerializer(serializers.Serializer):
    date = serializers.DateField()


class DesgloseCierreSerializer(serializers.Serializer):
    cash_total = serializers.DecimalField(max_digits=None, decimal_places=2)
    card_total = serializers.DecimalField(max_digits=None, decimal_places=2)
    deposit_total = serializers.DecimalField(max_digits=None, decimal_places=2)


class CierreCajaSerializer(serializers.ModelSerializer):
    """Cifras guardadas del cierre: lo que lleva el reporte que se imprime."""

    date = serializers.DateField(source="dia")
    closed_at = serializers.DateTimeField(
        source="cerrado_at", default_timezone=ZONA_HORARIA_BARBERIA
    )
    closed_by_name = serializers.SerializerMethodField()
    barbershop_name = serializers.CharField(source="barberia.name")
    total_income = serializers.DecimalField(
        source="total_ingresos", max_digits=18, decimal_places=2
    )
    total_transactions = serializers.IntegerField(source="pagos.count")
    total_commissions = serializers.DecimalField(
        source="total_comisiones", max_digits=18, decimal_places=0
    )
    commissions_by_barber = serializers.JSONField(source="comisiones_por_barbero")

    class Meta:
        model = CierreCaja
        fields = [
            "id",
            "date",
            "closed_at",
            "closed_by_name",
            "barbershop_name",
            "total_income",
            "total_transactions",
            "total_commissions",
            "commissions_by_barber",
        ]
        read_only_fields = fields

    def get_closed_by_name(self, cierre: CierreCaja) -> str:
        usuario = cierre.administrador
        return nombre_de(usuario).strip() or usuario.get_username()

    def to_representation(self, cierre: CierreCaja) -> dict:
        datos = super().to_representation(cierre)
        datos.update(DesgloseCierreSerializer(desglose_del_cierre(cierre)).data)
        return datos


class DashboardQuerySerializer(serializers.Serializer):
    """Parámetros de GET /api/v1/analytics/dashboard: el periodo solo es de 30 días."""

    days = serializers.ChoiceField(
        choices=[metricas.DIAS_DEL_PERIODO],
        required=False,
        default=metricas.DIAS_DEL_PERIODO,
    )


class PeriodoSerializer(serializers.Serializer):
    start = serializers.DateTimeField(source="inicio")
    end = serializers.DateTimeField(source="fin")
    timezone = serializers.CharField(source="zona_horaria")


class IngresoMensualSerializer(serializers.Serializer):
    month = serializers.CharField(source="mes")
    month_start = serializers.DateField(source="inicio_del_mes")
    total = serializers.DecimalField(max_digits=None, decimal_places=2)


class ServicioVendidoSerializer(serializers.Serializer):
    service_id = serializers.IntegerField(source="servicio_id")
    service_name = serializers.CharField(source="servicio")
    count = serializers.IntegerField(source="ventas")
    total_amount = serializers.DecimalField(
        source="ingresos", max_digits=None, decimal_places=2
    )


class ProductividadBarberoSerializer(serializers.Serializer):
    barber_id = serializers.IntegerField(source="barbero_id")
    barber_name = serializers.CharField(source="barbero")
    services_count = serializers.IntegerField(source="servicios")
    revenue = serializers.DecimalField(
        source="ingresos", max_digits=None, decimal_places=2
    )


class DashboardAnaliticoSerializer(serializers.Serializer):
    """Respuesta del dashboard: las claves que lee `dashboardApi.ts` y las nuevas."""

    period_days = serializers.IntegerField(source="dias")
    period = PeriodoSerializer(source="periodo")
    currency = serializers.CharField(source="moneda")
    total_income = serializers.DecimalField(
        source="ingresos_totales", max_digits=None, decimal_places=2
    )
    monthly_income = IngresoMensualSerializer(source="ingresos_por_mes", many=True)
    top_services = ServicioVendidoSerializer(source="servicios_mas_vendidos", many=True)
    most_productive_barber = ProductividadBarberoSerializer(
        source="barbero_mas_productivo", allow_null=True
    )
    barbers_productivity = ProductividadBarberoSerializer(
        source="productividad_de_barberos", many=True
    )
