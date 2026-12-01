from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable

from .models import Nivel

VENTANA = timedelta(days=180)
VENTANA_PESO_COMPLETO = timedelta(days=90)
PESOS = {"late_cancellation": 15, "no_show": 25, "completed": -5}


def calcular_riesgo(eventos: Iterable[dict], ahora) -> int:
    """Reglas de riesgo de SUB-19-A. Los eventos ya vienen filtrados por ventana."""
    total = sum(
        Decimal(PESOS[evento["type"]])
        / (2 if ahora - evento["date"] > VENTANA_PESO_COMPLETO else 1)
        for evento in eventos
    )
    return int(Decimal(max(0, min(100, total))).quantize(Decimal("1"), ROUND_HALF_UP))


def nivel_cliente(valor: int) -> str:
    if valor <= 30:
        return Nivel.BAJO
    if valor <= 60:
        return Nivel.MEDIO
    return Nivel.ALTO
