"""Reglas puras del abono SmartGuard (HU-20 / SCRUM-92): umbral, monto y retencion.

Prueban `apps.pagos.abonos` y `apps.pagos.configuracion` sin base de datos.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.pagos import configuracion
from apps.pagos.abonos import calcular_monto_abono, calcular_vencimiento, requiere_abono

AHORA = datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "precio, porcentaje, esperado",
    [
        ("50000", "50", "25000"),  # ejemplo de la HU
        ("33333", "50", "16667"),  # 16666,5 sube al peso siguiente
        ("25001", "50", "12501"),  # 12500,5 sube al peso siguiente
        ("30000", "50", "15000"),
        ("1", "50", "1"),  # 0,5 sube a 1
        ("0", "50", "0"),
        ("50000", "30", "15000"),  # el porcentaje es configurable
        ("10000.40", "50", "5000"),  # 5000,2 baja al peso
        ("50000.00", "100", "50000"),
    ],
)
def test_el_abono_es_el_porcentaje_del_precio_al_peso_entero(
    precio, porcentaje, esperado
):
    monto = calcular_monto_abono(Decimal(precio), Decimal(porcentaje))

    assert monto == Decimal(esperado)
    assert monto.as_tuple().exponent == 0


@pytest.mark.parametrize(
    "precio, porcentaje", [(50000, Decimal("50")), (50000.0, 50.0)]
)
def test_el_monto_solo_acepta_decimal(precio, porcentaje):
    with pytest.raises(TypeError):
        calcular_monto_abono(precio, porcentaje)


@pytest.mark.parametrize(
    "puntaje, exige",
    [(0, False), (29, False), (30, False), (31, True), (33, True), (100, True)],
)
def test_el_abono_se_exige_solo_con_mas_de_30(puntaje, exige):
    assert requiere_abono(puntaje, 30) is exige


def test_el_umbral_es_un_parametro():
    assert requiere_abono(50, 50) is False
    assert requiere_abono(51, 50) is True


def test_la_franja_se_retiene_15_minutos():
    inicio = AHORA + timedelta(days=1)

    assert calcular_vencimiento(AHORA, inicio, 15) == AHORA + timedelta(minutes=15)


def test_la_retencion_nunca_pasa_del_inicio_de_la_cita():
    inicio = AHORA + timedelta(minutes=10)

    assert calcular_vencimiento(AHORA, inicio, 15) == inicio


def test_si_la_cita_empieza_justo_a_los_15_minutos_vence_a_esa_hora():
    inicio = AHORA + timedelta(minutes=15)

    assert calcular_vencimiento(AHORA, inicio, 15) == inicio


def test_los_valores_por_defecto_son_30_50_y_15():
    assert configuracion.umbral_riesgo() == 30
    assert configuracion.porcentaje_abono() == Decimal("50")
    assert configuracion.minutos_retencion() == 15


def test_los_valores_salen_de_la_configuracion(settings):
    settings.SMARTGUARD_UMBRAL_RIESGO = 45
    settings.SMARTGUARD_PORCENTAJE_ABONO = Decimal("25")
    settings.SMARTGUARD_MINUTOS_RETENCION = 5

    assert configuracion.umbral_riesgo() == 45
    assert configuracion.porcentaje_abono() == Decimal("25")
    assert configuracion.minutos_retencion() == 5


@pytest.mark.parametrize(
    "ajuste, valor, funcion",
    [
        ("SMARTGUARD_UMBRAL_RIESGO", -1, configuracion.umbral_riesgo),
        ("SMARTGUARD_UMBRAL_RIESGO", 100, configuracion.umbral_riesgo),
        ("SMARTGUARD_PORCENTAJE_ABONO", Decimal("0"), configuracion.porcentaje_abono),
        (
            "SMARTGUARD_PORCENTAJE_ABONO",
            Decimal("101"),
            configuracion.porcentaje_abono,
        ),
        ("SMARTGUARD_MINUTOS_RETENCION", 0, configuracion.minutos_retencion),
    ],
)
def test_una_configuracion_invalida_se_rechaza(settings, ajuste, valor, funcion):
    setattr(settings, ajuste, valor)

    with pytest.raises(ImproperlyConfigured):
        funcion()
