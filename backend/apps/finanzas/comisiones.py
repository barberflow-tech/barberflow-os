"""Formula de la comision del barbero (HU-12, SCRUM-81).

Es una funcion pura: no toca la base de datos, asi se prueba y se reutiliza sin
ella. Es el unico lugar donde vive la formula; nadie mas la recalcula.
"""

from decimal import ROUND_HALF_UP, Decimal

PESO = Decimal("1")
CIEN = Decimal("100")


def calcular_monto_comision(base: Decimal, porcentaje: Decimal) -> Decimal:
    """Comision = base x porcentaje / 100, al peso entero (mitad hacia arriba).

    Solo acepta `Decimal`: un `float` arrastra error binario, y el `round()` de
    Python redondea la mitad al par (6172,5 daria 6172) y no hacia arriba.
    """
    if not isinstance(base, Decimal) or not isinstance(porcentaje, Decimal):
        raise TypeError("La base y el porcentaje deben ser Decimal.")
    return (base * porcentaje / CIEN).quantize(PESO, rounding=ROUND_HALF_UP)
