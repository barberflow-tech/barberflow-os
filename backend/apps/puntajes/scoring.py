"""Fórmulas de SmartGuard independientes de la base de datos (SCRUM-87)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from numbers import Integral
from typing import TypedDict

import pandas as pd

VENTANA = timedelta(days=180)
VENTANA_PESO_COMPLETO = timedelta(days=90)
PESOS = {"late_cancellation": 15, "no_show": 25, "completed": -5}
DIVISOR_PESO_HISTORICO = 2
PUNTAJE_MAXIMO = 100
NIVELES_RIESGO = ((30, "Bajo"), (60, "Medio"), (PUNTAJE_MAXIMO, "Alto"))

NOTA_MINIMA = 1
NOTA_MAXIMA = 5
MINIMO_CALIFICACIONES = 5
PESO_PROMEDIO_PREVIO = 5
PROMEDIO_PREVIO = Decimal("3.5")
NIVELES_REPUTACION = (
    (49, "En revisión"),
    (74, "Bueno"),
    (PUNTAJE_MAXIMO, "Excelente"),
)
SIN_CALIFICACIONES = "Sin suficientes calificaciones"


class EventoRiesgo(TypedDict):
    type: str
    date: datetime


@dataclass(frozen=True)
class ReputacionBarbero:
    valor: int | None
    nivel: str


def _puntaje(valor: Decimal) -> int:
    acotado = min(max(valor, 0), PUNTAJE_MAXIMO)
    return int(Decimal(acotado).quantize(Decimal("1"), ROUND_HALF_UP))


def calcular_riesgo(eventos: Iterable[EventoRiesgo], ahora: datetime) -> int:
    """Puntúa eventos normalizados del cliente, con fecha de corte explícita."""
    limite = ahora - VENTANA
    # Sumar en unidades enteras de medio punto conserva el redondeo al final.
    unidades = (
        PESOS[evento["type"]]
        * (
            1
            if ahora - evento["date"] > VENTANA_PESO_COMPLETO
            else DIVISOR_PESO_HISTORICO
        )
        for evento in eventos
        if limite <= evento["date"] <= ahora
    )
    total = int(pd.Series(list(unidades), dtype="int64").sum())
    return _puntaje(Decimal(total) / DIVISOR_PESO_HISTORICO)


def _nivel(valor: int, niveles: tuple[tuple[int, str], ...]) -> str:
    return next(
        (nombre for limite, nombre in niveles if valor <= limite), niveles[-1][1]
    )


def nivel_cliente(valor: int) -> str:
    return _nivel(valor, NIVELES_RIESGO)


def calcular_reputacion(calificaciones: Iterable[int]) -> ReputacionBarbero:
    """Calcula la reputación informativa con un promedio ajustado por volumen."""
    notas = list(calificaciones)
    if any(
        isinstance(nota, bool)
        or not isinstance(nota, Integral)
        or not NOTA_MINIMA <= nota <= NOTA_MAXIMA
        for nota in notas
    ):
        raise ValueError("Las calificaciones deben ser enteros del 1 al 5.")
    cantidad = len(notas)
    if cantidad < MINIMO_CALIFICACIONES:
        return ReputacionBarbero(None, SIN_CALIFICACIONES)

    suma = int(pd.Series(notas, dtype="int64").sum())
    promedio = (suma + PESO_PROMEDIO_PREVIO * PROMEDIO_PREVIO) / (
        cantidad + PESO_PROMEDIO_PREVIO
    )
    valor = _puntaje(
        (promedio - NOTA_MINIMA) * PUNTAJE_MAXIMO / (NOTA_MAXIMA - NOTA_MINIMA)
    )
    return ReputacionBarbero(valor, _nivel(valor, NIVELES_REPUTACION))
