"""Parametros configurables del abono SmartGuard (HU-20, SCRUM-92).

Se leen de `settings` en cada uso, no al importar: asi se pueden cambiar por
entorno (`SMARTGUARD_*`) y las pruebas los ajustan con el fixture `settings`.
Un valor fuera de rango falla de forma explicita en vez de cobrar mal.
"""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

PUNTAJE_MAXIMO = 100


def umbral_riesgo() -> int:
    """Puntaje hasta el cual la reserva se confirma sin abono (se exige con mas)."""
    umbral = settings.SMARTGUARD_UMBRAL_RIESGO
    if not 0 <= umbral < PUNTAJE_MAXIMO:
        raise ImproperlyConfigured("SMARTGUARD_UMBRAL_RIESGO debe estar entre 0 y 99.")
    return umbral


def porcentaje_abono() -> Decimal:
    """Porcentaje del precio que se exige como abono."""
    porcentaje = Decimal(settings.SMARTGUARD_PORCENTAJE_ABONO)
    if not 0 < porcentaje <= 100:
        raise ImproperlyConfigured(
            "SMARTGUARD_PORCENTAJE_ABONO debe ser mayor que 0 y de 100 como maximo."
        )
    return porcentaje


def minutos_retencion() -> int:
    """Minutos que se retiene la franja esperando el abono."""
    minutos = settings.SMARTGUARD_MINUTOS_RETENCION
    if minutos < 1:
        raise ImproperlyConfigured("SMARTGUARD_MINUTOS_RETENCION debe ser al menos 1.")
    return minutos
