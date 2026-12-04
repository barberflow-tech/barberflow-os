"""Reglas puras del abono SmartGuard (HU-20, SCRUM-92).

Son funciones sin base de datos: asi se prueban y se reutilizan sin ella. La
formula del monto vive solo aqui; nadie mas la recalcula.
"""

from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

PESO = Decimal("1")
CIEN = Decimal("100")


def requiere_abono(puntaje: int, umbral: int) -> bool:
    """El abono se exige solo con un puntaje MAYOR al umbral (30 exacto no)."""
    return puntaje > umbral


def calcular_monto_abono(precio: Decimal, porcentaje: Decimal) -> Decimal:
    """Abono = precio x porcentaje / 100, al peso entero (mitad hacia arriba).

    Solo acepta `Decimal`: un `float` arrastra error binario, y el `round()` de
    Python redondea la mitad al par (12500,5 daria 12500) y no hacia arriba.
    """
    if not isinstance(precio, Decimal) or not isinstance(porcentaje, Decimal):
        raise TypeError("El precio y el porcentaje deben ser Decimal.")
    return (precio * porcentaje / CIEN).quantize(PESO, rounding=ROUND_HALF_UP)


def calcular_vencimiento(ahora: datetime, inicio: datetime, minutos: int) -> datetime:
    """Hasta cuando se retiene la franja: `minutos` desde ahora, sin pasar del inicio.

    Una cita que empieza antes de que termine la retencion no puede esperar mas
    que su propio inicio.
    """
    return min(ahora + timedelta(minutes=minutos), inicio)
