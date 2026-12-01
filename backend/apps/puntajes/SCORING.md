# Fórmulas de SmartGuard (SCRUM-87)

Las funciones puras de `scoring.py` reciben iterables y devuelven puntajes
independientemente de Django. Sus parámetros ajustables están al inicio del módulo.

## Riesgo del cliente

`calcular_riesgo(eventos, ahora)` recibe eventos normalizados como
`{"type": ..., "date": ...}` y una fecha de corte. El servicio del backend
produce un evento por cita, usa la fecha de cancelación cuando corresponde y
excluye las cancelaciones sin marca tardía o con bloqueo de agenda. La marca
tardía la pone el flujo de cancelación del propietario. Una cita finalizada o
pagada cuenta una sola vez como `completed`.

En los últimos 180 días, una cancelación tardía suma **15**, una inasistencia
suma **25** y una cita finalizada o pagada resta **5**. Un evento de más de
90 días pesa la mitad. El resultado se limita a 0–100 y se redondea al entero
más cercano, con los medios puntos hacia arriba.

| Caso | Resultado |
| --- | --- |
| Sin historial elegible | 0 · Bajo |
| Una inasistencia y una cancelación tardía recientes | 25 + 15 = 40 · Medio |
| Dos cancelaciones tardías recientes | 15 + 15 = 30 · Bajo |
| Una inasistencia de hace 91 días | 25 ÷ 2 = 12,5 → 13 · Bajo |

`nivel_cliente(valor)` clasifica el resultado como **Bajo** (0–30), **Medio**
(31–60) o **Alto** (61–100).

## Reputación del barbero

`calcular_reputacion(calificaciones)` recibe notas enteras de 1 a 5 y devuelve
`ReputacionBarbero(valor, nivel)`. Con menos de cinco notas, el valor es
`None` y el nivel es **Sin suficientes calificaciones**. Para cinco o más,
ajusta el promedio con cinco notas de referencia de 3,5 y convierte la escala
de 1–5 a 0–100.

- Promedio ajustado: `p = (suma de notas + 5 × 3,5) / (n + 5)`.
- Puntaje: `(p − 1) / 4 × 100`, redondeado como el riesgo.

| Caso | Resultado |
| --- | --- |
| Tres notas de 5, 4 y 5 | Sin suficientes calificaciones |
| Cinco notas de 1 | p = 2,25 → 31 · En revisión |
| Cinco notas de 3 | p = 3,25 → 56 · Bueno |
| Cinco notas de 5 | p = 4,25 → 81 · Excelente |

Los niveles son **En revisión** (0–49), **Bueno** (50–74) y **Excelente**
(75–100). Este puntaje es informativo y no genera abonos.

## Sustitución futura

El servicio consume las funciones a través de las firmas descritas arriba.
Un futuro estimador de scikit-learn puede reemplazar el cálculo conservando
los contratos de entrada y salida. En este sprint el cálculo usa pandas y reglas
deterministas sobre los datos recibidos.
