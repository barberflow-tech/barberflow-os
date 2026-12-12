# Backend de BarberFlow OS

## Resumen diario de cobros (HU-13, SCRUM-101)

`GET /api/v1/payments/daily-summary?date=2026-12-05` requiere un JWT de un
administrador con membresía en una barbería activa. Responde 401 sin autenticación,
403 sin acceso y 400 si `date` no es una fecha válida en formato `YYYY-MM-DD` o
no permite calcular el inicio del día siguiente. La barbería se obtiene de la
membresía del usuario. La ruta dedicada conserva el contrato de arreglo que usa
la Caja en `GET /api/v1/payments`.

Si se omite `date`, se usa el día actual en `America/Bogota`. El filtro incluye
la medianoche de inicio y excluye la del día siguiente. `paid_at` usa la misma
zona. El detalle incluye todos los cobros del día, del más reciente al más
antiguo, con el identificador descendente como desempate. Los datos del servicio
y del barbero provienen del pago original. El cobrador se identifica con el
nombre de su perfil o con su usuario cuando falta el nombre.

Los importes en COP se representan con dos decimales en cadenas. El resumen
abarca todos los cobros listados y devuelve el conteo y el importe por método.
Efectivo y tarjeta aparecen incluso cuando tienen cero cobros. Si existe algún
otro método en los datos del día, se incluye con su propio conteo e importe. Un
día sin cobros devuelve `transactions: []`, conteos de `0` e importes `"0.00"`.

```json
{
  "date": "2026-12-05",
  "currency": "COP",
  "summary": {
    "total_transactions": 1,
    "total_amount": "25000.00",
    "by_method": {
      "CASH": {"count": 1, "total": "25000.00"},
      "CARD": {"count": 0, "total": "0.00"}
    }
  },
  "transactions": [
    {
      "id": 1,
      "appointment": 8,
      "receipt_code": "R-000001",
      "paid_at": "2026-12-05T10:30:00-05:00",
      "amount": "25000.00",
      "method": "CASH",
      "method_label": "Efectivo",
      "client_name": "Camila",
      "service_name": "Corte clásico",
      "barber_name": "Juan",
      "card_reference": "",
      "payment_status": "PAID",
      "collected_by": 5,
      "collected_by_name": "Andrea Caja"
    }
  ]
}
```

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

## Pago del abono por el cliente (HU-20, SCRUM-95)

El cliente dueño de la cita, con sesión, usa la pasarela de pruebas desde la app:

- `GET /api/v1/deposits/{reference}` devuelve su abono y estado.
- `POST /api/v1/deposits/{reference}/pay` con `{"result": "APPROVED"}`, `REJECTED` o
  `CANCELLED`. Aprobar confirma la cita; los otros dos liberan la franja sin
  penalizar. No hay cobro real y responde 503 si `PASARELA_WEBHOOK_TOKEN` está vacío.

Un abono ajeno responde 404. `GET /api/v1/appointments` incluye la retención vigente
(`status: "AWAITING_DEPOSIT"` con `deposit`) para retomar el pago desde «Mis citas».

## Abono automático al reservar (HU-20, SCRUM-92)

`POST /api/v1/appointments` lee el `RiskScore` del cliente y decide:

| Quién reserva | Resultado |
| --- | --- |
| Visitante sin cuenta, cliente sin historial o con puntaje de 30 o menos | `CONFIRMED`, sin abono |
| Cliente con puntaje **mayor** a 30 | `AWAITING_DEPOSIT`: abono del 50 % del precio, redondeado al peso (mitad hacia arriba), y la franja queda retenida 15 minutos |

La respuesta trae `deposit_required` y `deposit` (`reference`, `amount`,
`expires_at`, `status`, `risk_score`, `risk_level`). Un servicio sin costo no exige
abono. Los tres valores salen de `SMARTGUARD_UMBRAL_RIESGO`,
`SMARTGUARD_PORCENTAJE_ABONO` y `SMARTGUARD_MINUTOS_RETENCION`. Si la pasarela no
está configurada (`PASARELA_WEBHOOK_TOKEN` vacío), la reserva de un cliente de riesgo
alto responde 503 y no crea la cita.

- **Una retención por barbería:** un cliente retiene una sola franja a la vez en cada
  barbería (en barberías distintas sí puede retener a la vez). Una segunda reserva
  responde 409 con `code: ACTIVE_DEPOSIT_HOLD` y los datos del abono pendiente. Al pagar,
  ser rechazado, cancelar o vencer, puede volver a reservar de inmediato, haya sido o no
  penalizado.
- **Expiración:** si el abono no llega, la cita pasa a `CANCELLED` sin marca de
  cancelación tardía y el puntaje no cambia. La reserva libera sola las retenciones
  vencidas, y el comando `expirar_abonos` limpia el resto. En local, `docker compose
  --profile abonos up -d abonos` lo ejecuta cada minuto; en Render, crea un Cron Job
  `* * * * *` con `python manage.py expirar_abonos`.
- **Cancelar la retención:** el cliente la cancela con
  `POST /api/v1/appointments/{id}/cancel`; no cuenta como tardía y el abono queda
  `CANCELLED`.
- **Registro manual:** el administrador registra un pago en efectivo o por transferencia
  con `POST /api/v1/deposits/{referencia}/register`. Confirma la cita, deja el abono con
  `source: MANUAL` y guarda quién lo registró. Responde 404 si la referencia es de otra
  barbería y 409 si ya venció, ya se cerró o el horario quedó bloqueado.
- **Finanzas:** `monto_abonado` suma el abono aprobado y el estado de pago de la cita
  pasa a `PARTIAL`.

El envío de la referencia al cliente, los endpoints de consulta y pago del modo de
pruebas (`GET /deposits/{referencia}` y `POST /deposits/{referencia}/pay`) y el
descuento del abono en el POS quedan pendientes de sus contratos (SCRUM-95).

## Calificación y reputación del barbero (HU-19, SCRUM-99)

La reputación del barbero es independiente del `RiskScore` del cliente: vive en
`apps/calificaciones` y solo comparte con SmartGuard la fórmula de
`apps.puntajes.scoring.calcular_reputacion` (SCRUM-87). No se guarda ningún puntaje:
se calcula al consultar, así que una calificación nueva ya cuenta en la lectura siguiente.

| Endpoint | Quién | Qué hace |
| --- | --- | --- |
| `POST /api/v1/appointments/{id}/rating` | Cliente | Califica su cita con `{"stars": 1 a 5, "comment": "opcional, hasta 300 caracteres"}` |
| `GET /api/v1/barbers/me/score` | Barbero | Su propia reputación |
| `GET /api/v1/scores/barbers` | Administrador | La reputación de cada barbero activo de su barbería |

- **Quién y cuándo califica:** solo el cliente de la cita, y solo si está `COMPLETED` o
  `PAID`, una sola vez (sin plazo máximo). La calificación no se edita ni se borra.
  Una cita ajena, inexistente o de visitante responde 404; una cita sin finalizar,
  409; recalificar, 409 con `code: ALREADY_RATED`. El cliente y el barbero salen de la
  cita, nunca del cuerpo de la petición.
- **Respuesta de lectura:** `barber_id`, `name`, `score`, `level`, `average`,
  `ratings_count` y `recent_ratings` (hasta 10, de la más nueva a la más antigua).
  `score` va de 0 a 100 y `level` es `En revisión` (0–49), `Bueno` (50–74) o
  `Excelente` (75–100). `average` es el promedio simple a dos decimales.
- **Pocas notas:** con menos de 5 calificaciones, `level` es
  `Sin suficientes calificaciones` y `score`, `average` y `recent_ratings` no se
  muestran (`null`, `null` y lista vacía); `ratings_count` sí. Así el barbero no puede
  deducir quién lo calificó con pocas notas.
- **Anonimato:** cada calificación reciente muestra solo `stars`, `comment` y `date`
  (el día). Ninguna lectura incluye al cliente, la cita, el servicio ni la hora.

## Enlace de evaluación y rating público (HU-18, SCRUM-120)

Dos piezas sobre la calificación de SCRUM-99, que no cambia.

**Enlace por correo tras el cobro.** Al confirmarse `POST /api/v1/payments`, el cliente
con cuenta recibe un correo para calificar su cita. En local no hace falta un proveedor:
sin `EMAIL_HOST` el correo sale en el log del backend (`docker compose logs backend`).

- **A dónde lleva:** `{FRONTEND_URL}/perfil`, donde está el botón «Calificar». El enlace
  no lleva identificadores ni token: calificar sigue exigiendo sesión y que la cita sea
  del cliente. El correo solo nombra el servicio y al barbero.
- **Cuándo se envía:** después de confirmar el cobro y fuera de su transacción
  (`avisar_cobro`). Un fallo del correo se registra en el log y no cambia el 201 ni
  deshace el pago. Los visitantes sin cuenta no tienen correo y no reciben nada.
- **Una sola vez:** `EnvioEnlaceEvaluacion` guarda un envío por cita, con estado
  `PENDING`, `SENDING`, `SENT` o `FAILED`, los intentos y el último `EmailDelivery`.
  La cita se bloquea al reclamar el envío y la base impide un segundo registro.
  `SENT` quiere decir que el proveedor aceptó el mensaje, no que el cliente lo recibió.
- **Reintentos:** solo de los `FAILED`, hasta 3 intentos y con 10 minutos entre ellos.
  Un envío que se quedó en `SENDING` (el proceso murió) no se reenvía porque no se sabe
  si el correo salió. Se ejecuta a mano o con un cron:
  `docker compose exec backend python manage.py reintentar_enlaces_evaluacion`.
  El comando también cuenta los envíos atascados (más de 15 minutos en `SENDING`)
  para revisarlos.

**Rating público.** `GET /api/v1/barbers` (sin sesión) suma `rating` a cada barbero:

| Situación | `average` | `count` | `is_sufficient` |
| --- | --- | --- | --- |
| 5 o más calificaciones | `"4.60"` (dos decimales) | cantidad | `true` |
| Menos de 5 | `null` | `null` | `false` |

`minimum_required` siempre vale 5. Con pocas notas no se publica ningún número, ni un
cero. El promedio es el mismo `average` de la reputación privada. Se calcula al
consultar, con una sola consulta agrupada para toda la lista. El alta de un barbero y
`PUT /barbers/{id}/services` devuelven también `rating`. Nunca se publican comentarios,
clientes ni citas.

## Descuento de insumos por servicio (HU-14, SCRUM-105)

`apps/inventario` guarda los productos de la barbería y cuántas unidades consume cada
servicio. Al cobrar una cita (`POST /api/v1/payments`, HU-11), `registrar_pago`
descuenta esos insumos dentro de su misma transacción: si el cobro falla, no queda
ningún descuento.

| Endpoint | Quién | Qué hace |
| --- | --- | --- |
| `GET /api/v1/inventory/products` | Administrador | Productos de su barbería: `id`, `name`, `unit`, `stock` |
| `POST /api/v1/inventory/products` | Administrador | Crea `{"name", "unit": "und", "stock": 0}`; 409 `product_already_exists` |
| `PATCH /api/v1/inventory/products/{id}` | Administrador | Fija el stock contado: `{"stock": n}` o `{"quantity": n}` |
| `GET /api/v1/inventory/service-supplies` | Administrador | Qué consume cada servicio |
| `POST /api/v1/inventory/service-supplies` | Administrador | `{"service_id", "product_id", "quantity" >= 1}`; 409 `supply_already_assigned` |

- **Sin existencias suficientes:** el cobro continúa. Se descuenta lo que haya hasta 0
  (el stock nunca queda negativo) y se crea una alerta con las unidades que faltaron.
  La respuesta 201 del cobro las trae en `inventory_alerts`
  (`product_id`, `product_name`, `missing`); el recibo del cliente no las muestra.
- **Una sola vez:** un pago descuenta cada producto una sola vez. Lo garantizan el
  bloqueo de la cita de HU-11 y, como respaldo, la restricción
  `consumo_unico_por_pago_y_producto` de PostgreSQL.
- **Trazabilidad:** cada cambio de stock deja un `MovimientoInventario`: `CONSUMPTION`
  al cobrar (con lo pedido, lo aplicado y el pago) o `ADJUSTMENT` al corregirlo a mano.
- **Concurrencia:** el cobro bloquea los productos (en orden de `pk`) después de la
  cita, la barbería y el contador de recibos; el ajuste manual bloquea solo su producto.

## Dashboard analítico (HU-16, SCRUM-113)

`GET /api/v1/analytics/dashboard?days=30` devuelve, solo al administrador y con los
cobros de su barbería, los ingresos, los servicios más vendidos y la productividad de
los barberos de los últimos 30 días. Lo consume `frontend/src/lib/dashboardApi.ts`.

- **Fuente:** solo `Pago.amount`, igual que el historial (HU-13) y el cierre (HU-15).
  Un abono cuenta dentro del pago del checkout; un abono sin cobro o una cita sin
  cobrar no cuentan. Si el monto del pago cambia de sentido (SCRUM-95), cambian aquí.
- **Periodo:** desde `ahora − 30 días` hasta `ahora`, con los dos límites incluidos, por
  `paid_at`. Los meses se cuentan en hora de Bogotá. `days` solo admite 30 (400 si no).
- **Orden:** servicios por ventas, luego ingresos y luego id; barberos por ingresos,
  luego servicios y luego id. El barbero más productivo es el de más ingresos.
- **Agrupación:** por id del servicio y del barbero, con su nombre actual: renombrar o
  desactivar uno no parte sus cifras.
- **Respuesta:** `period_days`, `period` (`start`, `end`, `timezone`), `currency`,
  `total_income`, `monthly_income[]` (`month`, `month_start`, `total`),
  `top_services[]` (`service_id`, `service_name`, `count`, `total_amount`),
  `most_productive_barber` y `barbers_productivity[]` (`barber_id`, `barber_name`,
  `services_count`, `revenue`). Sin cobros: 200 con listas vacías y `null`.
- **Seguridad:** 401 sin sesión, 403 para cliente, barbero o administrador sin
  barbería, 405 con otro método. La respuesta lleva `Cache-Control: no-store`.

## Ruta del cierre de caja (HU-15, SCRUM-110)

`/api/v1/cash-closings` (solo administrador) expone el servicio de cierre de SCRUM-109:

- `GET ?date=YYYY-MM-DD`: el cierre de ese día, o 404 si sigue abierto.
- `POST {"date": "YYYY-MM-DD"}`: cierra el día; repetirlo devuelve el mismo
  cierre. 400 con fecha inválida o futura y 409 `cash_day_without_payments`.

Responde `id`, `date`, `closed_at`, `closed_by_name`, `barbershop_name`,
`total_income`, `total_transactions`, `total_commissions` y
`commissions_by_barber`.

## Cierre de caja (HU-15, SCRUM-109)

La capa de confirmación puede llamar a
`apps.finanzas.cierre_caja.cerrar_caja(administrador=request.user, dia=fecha)`.
Debe aplicar `SoloAdministrador` y validar la fecha de la solicitud antes de
llamar al servicio. El servicio verifica el rol y obtiene la barbería activa
con `barberia_de`. Una solicitud con la misma barbería y fecha devuelve el
cierre existente con su administrador, hora y cifras originales.

Cada cierre abarca un día calendario de `America/Bogota`, desde el inicio
inclusive hasta la medianoche siguiente exclusiva. Consolida los registros
definitivos de `Pago` por su importe registrado y liquida las comisiones
`PENDING` de esos pagos por su importe histórico. Un abono de SmartGuard se
reconoce a través del pago definitivo del checkout. Los abonos sin checkout
quedan fuera. El servicio rechaza fechas futuras y días sin cobros con
`FechaCierreInvalidaError` y `CajaSinMovimientosError`, respectivamente. Un
pago definitivo por importe cero cuenta como movimiento. Se pueden cerrar
fechas anteriores con pagos elegibles que aún no tengan cierre.

El cierre y el registro de cobros del POS comparten un bloqueo por barbería.
Si el cobro se confirma primero, se consolida en el cierre de su día. Si
el cierre se confirma primero, un nuevo cobro del mismo día recibe
`409 cash_day_closed` y la cita conserva su estado. El día siguiente admite
cobros y se cierra de forma independiente. El servicio usa el reloj al
adquirir el bloqueo para asignar el día del cobro.

Para generar el PDF, consulta un `CierreCaja` confirmado, filtrado por la
barbería del administrador. Usa `total_ingresos`, `total_comisiones` y
`comisiones_por_barbero` para las cifras. El desglose conserva el nombre del
barbero registrado en su pago más reciente del día y representa el importe
en pesos enteros como cadena decimal. Las relaciones `cierre.pagos` y
`cierre.comisiones` identifican los movimientos consolidados. PostgreSQL
impide editar o eliminar un cierre confirmado y protege sus movimientos
contra cambios, borrados y nuevas asociaciones. La confirmación, las
referencias y la liquidación se guardan en una sola transacción.

La migración conserva los pagos y comisiones previos como movimientos sin
cierre. Una vez que existan cierres confirmados, volver al esquema anterior
requeriría una estrategia explícita de conservación del historial financiero.

## Ficha del cliente (HU-17, SCRUM-117)

Requieren JWT de **barbero** o **administrador** de la barberia. El cliente recibe
403: las notas internas no aparecen en ninguna respuesta de cara a el.

- `GET /api/v1/barbers/me/clients/{client_id}/history` responde `client_id`,
  `client_name`, `history` (`id`, `date`, `service_name`) y `notes` (`id`, `text`,
  `created_at`). El historial incluye solo citas completadas o pagadas de la
  barberia, de la mas reciente a la mas antigua.
- `POST /api/v1/barbers/me/clients/{client_id}/notes` con `{"text": "..."}`
  (1 a 500 caracteres) responde 201 con la nota.

El barbero solo accede a clientes con alguna cita asignada a el (no cancelada ni
en espera de abono); el administrador, a los de su barberia. En otro caso, 404.
Las notas son de la barberia donde se escribieron. Solo hay ficha para clientes
con cuenta: `GET /api/v1/appointments/mine` incluye `client_id` (nulo en visitantes).
