from datetime import datetime, timedelta, timezone

import pytest

from apps.puntajes import scoring
from apps.puntajes.scoring import calcular_riesgo, nivel_cliente


@pytest.mark.parametrize(
    "tipos,valor",
    [
        ([], 0),
        (["completed"], 0),
        (["late_cancellation", "late_cancellation"], 30),
        (["no_show", "late_cancellation"], 40),
        (["no_show", "late_cancellation", "completed"], 35),
        (["no_show"] * 5, 100),
    ],
)
def test_calcular_riesgo(tipos, valor):
    ahora = datetime(2026, 11, 29, tzinfo=timezone.utc)
    eventos = [{"type": tipo, "date": ahora - timedelta(days=1)} for tipo in tipos]
    assert calcular_riesgo(eventos, ahora) == valor


@pytest.mark.parametrize(
    "valor,nivel",
    [
        (0, "Bajo"),
        (30, "Bajo"),
        (31, "Medio"),
        (60, "Medio"),
        (61, "Alto"),
        (100, "Alto"),
    ],
)
def test_nivel_cliente(valor, nivel):
    assert nivel_cliente(valor) == nivel


@pytest.mark.parametrize(
    "dias,valor",
    [(0, 25), (90, 25), (91, 13), (180, 13), (181, 0), (-1, 0)],
)
def test_calcular_riesgo_respeta_ventana_y_redondeo(dias, valor):
    ahora = datetime(2026, 11, 29, tzinfo=timezone.utc)
    eventos = ({"type": "no_show", "date": ahora - timedelta(days=dias)} for _ in [0])
    assert calcular_riesgo(eventos, ahora) == valor


@pytest.mark.parametrize(
    "notas,valor,nivel",
    [
        ([], None, "Sin suficientes calificaciones"),
        ([5, 4, 5], None, "Sin suficientes calificaciones"),
        ([1] * 5, 31, "En revisión"),
        ([3] * 5, 56, "Bueno"),
        ([5] * 5, 81, "Excelente"),
        ([3, 3, 2, 2, 2], 49, "En revisión"),
        ([5, 5, 4, 4, 4], 74, "Bueno"),
    ],
)
def test_calcular_reputacion(notas, valor, nivel):
    resultado = scoring.calcular_reputacion(iter(notas))
    assert (resultado.valor, resultado.nivel) == (valor, nivel)


@pytest.mark.parametrize("nota", [0, 6, 3.5, None, "5", True])
def test_calcular_reputacion_rechaza_calificaciones_invalidas(nota):
    with pytest.raises(ValueError, match="enteros del 1 al 5"):
        scoring.calcular_reputacion([5, 4, 3, 2, nota])
