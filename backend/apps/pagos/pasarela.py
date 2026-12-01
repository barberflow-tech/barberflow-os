from decimal import Decimal
from secrets import compare_digest
from typing import Protocol
from uuid import uuid4

from django.conf import settings


class PasarelaPagos(Protocol):
    def crear_cobro(self, *, cita_id: int, monto: Decimal) -> str: ...

    def autenticar_webhook(self, token: str) -> bool: ...


class PasarelaSimulada:
    """Genera referencias locales y recibe resultados sin contactar a un proveedor."""

    def crear_cobro(self, *, cita_id: int, monto: Decimal) -> str:
        if not settings.PASARELA_WEBHOOK_TOKEN:
            raise ValueError("Configura PASARELA_WEBHOOK_TOKEN para habilitar abonos.")
        return f"sim-{uuid4().hex}"

    def autenticar_webhook(self, token: str) -> bool:
        esperado = settings.PASARELA_WEBHOOK_TOKEN
        return bool(esperado) and compare_digest(token.encode(), esperado.encode())
