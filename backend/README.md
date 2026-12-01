# Backend de BarberFlow OS

## Simulador de abonos de SmartGuard

Configura `PASARELA_WEBHOOK_TOKEN` en el entorno local del backend con un valor
aleatorio y privado. Docker Compose lo lee del `.env` local al recrear el
contenedor. El ejemplo de abajo usa el valor ficticio
`token-ficticio-scrum93`. La variable vacía deshabilita la autenticación
del webhook y la creación de cobros simulados. El adaptador solo genera
referencias locales.

Aplica las migraciones con `docker compose exec backend python manage.py migrate`.
Para solicitar un abono de prueba, abre `docker compose exec backend python manage.py shell`
y usa el ID de una cita futura en estado `PENDING` de un cliente con cuenta.
Cambia los IDs y el monto de ejemplo por los de tus datos locales.

```python
from datetime import timedelta
from decimal import Decimal
from django.utils import timezone
from apps.pagos.services_abono import crear_abono

abono = crear_abono(
    cita_id=42,
    barberia_id=7,
    monto=Decimal("12500.00"),
    expira_en=timezone.now() + timedelta(minutes=15),
)
print(abono.reference)
```

Envía un resultado por referencia. Sustituye la referencia ficticia y usa el
token del entorno local. Repite el ejercicio con una cita distinta para cada
resultado terminal.

```bash
curl -X POST http://localhost:5000/api/v1/deposits/webhook \
  -H 'Content-Type: application/json' \
  -H 'X-Webhook-Token: token-ficticio-scrum93' \
  -d '{"reference":"sim-referencia-ficticia","status":"APPROVED"}'
```

- `APPROVED` confirma la cita si la retención sigue vigente.
- `REJECTED` cancela la cita y devuelve la franja a disponibilidad.
- `EXPIRED` cancela y libera la franja. Para simular el vencimiento sin un
  webhook, ejecuta `docker compose exec backend python manage.py expirar_abonos`
  después del plazo. En un entorno automatizado, este comando requiere un
  ejecutor periódico.
- Los reintentos devuelven el estado terminal persistido. Una aprobación
  posterior al vencimiento deja la cita cancelada aunque aún no haya corrido
  el comando de expiración.

El flujo de reservas debe llamar a `crear_abono` con el monto y vencimiento
determinados por la regla de HU-20. La integración automática con RiskScore,
el envío de la referencia al cliente y el descuento del abono en el POS
quedan pendientes de sus contratos.
