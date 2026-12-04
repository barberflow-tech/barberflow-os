"""Reglas puras de la reputacion del barbero (HU-19 / SCRUM-99).

Prueban `apps.calificaciones.reputacion` sin base de datos. Los niveles y el
minimo de notas salen de `apps.puntajes.scoring` (SCRUM-87).
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.calificaciones.reputacion import RECIENTES, promedio_de, resumir_reputacion

SIN_CALIFICACIONES = "Sin suficientes calificaciones"


def filas(*notas: int) -> list[dict]:
    """Calificaciones de la mas nueva a la mas antigua, como las entrega el servicio."""
    return [
        {"stars": nota, "comment": f"nota {n}", "date": date(2026, 12, 3)}
        for n, nota in enumerate(notas)
    ]


@pytest.mark.parametrize(
    "notas, esperado",
    [
        ([5, 4, 4], "4.33"),
        ([5, 4], "4.50"),
        ([5, 5, 5], "5.00"),
        ([5, 4, 4, 4, 4, 4, 4, 4], "4.13"),  # 4,125 sube al centavo siguiente
        ([1, 1, 2], "1.33"),
    ],
)
def test_el_promedio_va_a_dos_decimales_con_la_mitad_hacia_arriba(notas, esperado):
    assert promedio_de(notas) == Decimal(esperado)


def test_sin_notas_no_hay_promedio():
    assert promedio_de([]) is None


@pytest.mark.parametrize("cantidad", [0, 1, 4])
def test_con_menos_de_cinco_notas_no_se_muestra_nada_salvo_la_cantidad(cantidad):
    resumen = resumir_reputacion(filas(*[5] * cantidad))

    assert resumen == {
        "score": None,
        "level": SIN_CALIFICACIONES,
        "average": None,
        "ratings_count": cantidad,
        "recent_ratings": [],
    }


@pytest.mark.parametrize(
    "notas, puntaje, nivel",
    [
        ([5] * 5, 81, "Excelente"),
        ([3] * 5, 56, "Bueno"),
        ([1] * 5, 31, "En revisión"),
        ([5, 5, 4, 4, 5, 3, 5, 4], 76, "Excelente"),  # 8 notas, promedio 4,375
    ],
)
def test_con_cinco_o_mas_notas_se_aplican_la_formula_y_los_niveles_de_scrum_87(
    notas, puntaje, nivel
):
    resumen = resumir_reputacion(filas(*notas))

    assert (resumen["score"], resumen["level"]) == (puntaje, nivel)
    assert resumen["ratings_count"] == len(notas)


def test_el_resumen_incluye_el_promedio_cuando_hay_suficientes_notas():
    resumen = resumir_reputacion(filas(5, 5, 4, 4, 5, 3, 5, 4))

    assert resumen["average"] == Decimal("4.38")


def test_las_recientes_son_las_mas_nuevas_y_no_pasan_del_limite():
    recibidas = filas(*[5] * (RECIENTES + 2))

    resumen = resumir_reputacion(recibidas)

    assert resumen["recent_ratings"] == recibidas[:RECIENTES]
    assert resumen["ratings_count"] == RECIENTES + 2


def test_las_recientes_solo_llevan_estrellas_comentario_y_fecha():
    resumen = resumir_reputacion(filas(*[4] * 5))

    for reciente in resumen["recent_ratings"]:
        assert set(reciente) == {"stars", "comment", "date"}
