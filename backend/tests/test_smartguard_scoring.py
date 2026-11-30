from datetime import datetime, timedelta, timezone

import pytest

from apps.puntajes.scoring import calcular_riesgo, nivel_cliente


@pytest.mark.parametrize(
    "tipos,valor",
    [
        ([], 0),
        (["completed"], 0),
        (["late_cancellation", "late_cancellation"], 30),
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
