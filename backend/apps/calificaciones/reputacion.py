"""Reglas puras de la reputación del barbero (HU-19 / SCRUM-99).

No usan la base de datos. La fórmula, los niveles y el mínimo de notas son los de
SCRUM-87 y viven en `apps.puntajes.scoring`; aquí solo se arma lo que muestra la
API. Con menos notas que el mínimo no se muestra ningún resultado derivado de
ellas (puntaje, promedio ni calificaciones recientes), para que el barbero no
pueda deducir quién calificó.
"""

from decimal import ROUND_HALF_UP, Decimal

from apps.puntajes.scoring import MINIMO_CALIFICACIONES, calcular_reputacion

# Cuántas calificaciones recientes se muestran.
RECIENTES = 10
DOS_DECIMALES = Decimal("0.01")


def promedio_de_suma(suma: int, cantidad: int) -> Decimal:
    """Promedio simple a dos decimales (mitad hacia arriba) de una suma y su cantidad."""
    return (Decimal(suma) / cantidad).quantize(DOS_DECIMALES, ROUND_HALF_UP)


def promedio_de(notas: list[int]) -> Decimal | None:
    """Promedio simple a dos decimales (mitad hacia arriba); None sin notas."""
    if not notas:
        return None
    return promedio_de_suma(sum(notas), len(notas))


def resumir_rating_publico(cantidad: int, suma: int) -> dict:
    """Rating público de un barbero a partir de cuántas notas tiene y cuánto suman.

    Es el único dato que ve cualquier visitante: promedio y cantidad, nunca
    comentarios ni clientes. Con menos notas que el mínimo no se publica ni el
    promedio ni la cantidad, y tampoco se inventa un cero.
    """
    hay_suficientes = cantidad >= MINIMO_CALIFICACIONES
    return {
        "average": promedio_de_suma(suma, cantidad) if hay_suficientes else None,
        "count": cantidad if hay_suficientes else None,
        "minimum_required": MINIMO_CALIFICACIONES,
        "is_sufficient": hay_suficientes,
    }


def resumir_reputacion(calificaciones: list[dict]) -> dict:
    """Resumen de un barbero a partir de sus calificaciones, de la más nueva a la más antigua.

    Cada calificación es un dict con `stars`, `comment` y `date`.
    """
    notas = [calificacion["stars"] for calificacion in calificaciones]
    reputacion = calcular_reputacion(notas)
    hay_suficientes = reputacion.valor is not None
    return {
        "score": reputacion.valor,
        "level": reputacion.nivel,
        "average": promedio_de(notas) if hay_suficientes else None,
        "ratings_count": len(notas),
        "recent_ratings": calificaciones[:RECIENTES] if hay_suficientes else [],
    }
