"""Formula de la comision del barbero (HU-12 / SCRUM-81).

Es una funcion pura: no necesita base de datos.
"""

from decimal import Decimal

import pytest

from apps.finanzas.comisiones import calcular_monto_comision


@pytest.mark.parametrize(
    ("base", "porcentaje", "esperado"),
    [
        ("50000", "40", "20000"),
        ("50000", "0", "0"),
        ("25000.00", "12.5", "3125"),
        ("33333", "33.33", "11110"),
        ("100", "100", "100"),
        # Mitad hacia arriba: round() de Python daria 6172 (redondea al par).
        ("12345", "50", "6173"),
        ("15", "50", "8"),
        ("1.00", "50", "1"),
        ("0.50", "100", "1"),
        ("0.40", "100", "0"),
    ],
)
def test_calcula_la_comision_al_peso_entero(base, porcentaje, esperado):
    # Dado un monto y un porcentaje, cuando se calcula, entonces se redondea
    # al peso entero con la mitad hacia arriba.
    monto = calcular_monto_comision(Decimal(base), Decimal(porcentaje))

    assert monto == Decimal(esperado)


def test_el_monto_no_tiene_decimales():
    # Dado un resultado fraccionario, cuando se calcula, entonces la escala es 0.
    monto = calcular_monto_comision(Decimal("12345.67"), Decimal("33.33"))

    assert monto.as_tuple().exponent == 0


@pytest.mark.parametrize(
    ("base", "porcentaje"),
    [
        (50000.0, Decimal("40")),
        (Decimal("50000"), 40.0),
        (50000, Decimal("40")),
        (Decimal("50000"), 40),
    ],
)
def test_rechaza_valores_que_no_son_decimal(base, porcentaje):
    # Dado un float o un int, cuando se calcula, entonces falla con TypeError.
    with pytest.raises(TypeError):
        calcular_monto_comision(base, porcentaje)
