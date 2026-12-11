"""Métricas del dashboard analítico: los últimos 30 días de cobros (HU-16).

La única fuente es `Pago`, igual que el historial de caja (HU-13) y el cierre
(HU-15): un abono solo cuenta dentro del pago del checkout, y una cita sin
cobrar no es una venta. Todo se agrega en PostgreSQL, en tres consultas que no
crecen con la cantidad de cobros.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db.models import Count, DateField, F, QuerySet, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from apps.barberias.models import Barberia
from apps.barberos.jornada import ZONA_HORARIA_BARBERIA

from .models import Pago

DIAS_DEL_PERIODO = 30
MESES = (
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
)


def ventana_de_30_dias(ahora: datetime) -> tuple[datetime, datetime]:
    """Inicio y fin del periodo; los dos límites se incluyen."""
    return ahora - timedelta(days=DIAS_DEL_PERIODO), ahora


def pagos_del_periodo(
    barberia: Barberia, inicio: datetime, fin: datetime
) -> QuerySet[Pago]:
    # La cita también se filtra por barbería: defensa extra, como en la nómina.
    return Pago.objects.filter(
        barberia=barberia,
        appointment__barberia=barberia,
        paid_at__gte=inicio,
        paid_at__lte=fin,
    )


def nombre_del_mes(fecha: date) -> str:
    return f"{MESES[fecha.month - 1]} {fecha.year}"


def ingresos_por_mes(pagos: QuerySet[Pago]) -> list[dict]:
    """Ingresos de cada mes con cobros, según el calendario de Bogotá."""
    mes = TruncMonth("paid_at", output_field=DateField(), tzinfo=ZONA_HORARIA_BARBERIA)
    filas = pagos.values(mes=mes).annotate(total=Sum("amount")).order_by("mes")
    return [
        {
            "mes": nombre_del_mes(fila["mes"]),
            "inicio_del_mes": fila["mes"],
            "total": fila["total"],
        }
        for fila in filas
    ]


def servicios_mas_vendidos(pagos: QuerySet[Pago]) -> list[dict]:
    """Ventas e ingresos por servicio: primero el más vendido."""
    filas = (
        pagos.values(
            servicio_id=F("appointment__service_id"),
            servicio=F("appointment__service__name"),
        )
        .annotate(ventas=Count("pk"), ingresos=Sum("amount"))
        .order_by("-ventas", "-ingresos", "servicio_id")
    )
    return list(filas)


def productividad_de_barberos(pagos: QuerySet[Pago]) -> list[dict]:
    """Servicios cobrados e ingresos por barbero: primero el de más ingresos."""
    filas = (
        pagos.values(
            barbero_id=F("appointment__barber_id"),
            barbero=F("appointment__barber__name"),
        )
        .annotate(servicios=Count("pk"), ingresos=Sum("amount"))
        .order_by("-ingresos", "-servicios", "barbero_id")
    )
    return list(filas)


def resumir_dashboard(barberia: Barberia, ahora: datetime | None = None) -> dict:
    """Las métricas de los últimos 30 días de la barbería, listas para serializar."""
    inicio, fin = ventana_de_30_dias(ahora or timezone.now())
    pagos = pagos_del_periodo(barberia, inicio, fin)
    meses = ingresos_por_mes(pagos)
    barberos = productividad_de_barberos(pagos)
    return {
        "dias": DIAS_DEL_PERIODO,
        "periodo": {
            "inicio": inicio,
            "fin": fin,
            "zona_horaria": ZONA_HORARIA_BARBERIA.key,
        },
        "moneda": "COP",
        "ingresos_totales": sum((mes["total"] for mes in meses), Decimal("0")),
        "ingresos_por_mes": meses,
        "servicios_mas_vendidos": servicios_mas_vendidos(pagos),
        "barbero_mas_productivo": barberos[0] if barberos else None,
        "productividad_de_barberos": barberos,
    }
