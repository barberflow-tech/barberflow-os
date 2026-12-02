// Abono de garantía de SmartGuard (HU-20, SCRUM-94).
//
// CONTRATO PROPUESTO: la regla del abono (SCRUM-92) aún no existe en el backend.
// Esta capa fija lo que el frontend espera para que SCRUM-92 lo cumpla:
//  - POST /api/v1/appointments responde, para un cliente con RiskScore > 30, con
//    `status: "AWAITING_DEPOSIT"`, `deposit_required: true` y un `deposit`
//    ({ reference, amount, expires_at, status, risk_score, risk_level }).
//  - GET  /api/v1/deposits/{reference}      -> { status }
//  - POST /api/v1/deposits/{reference}/pay  { result } -> { status }, solo en el
//    modo de pruebas de la pasarela simulada (SCRUM-93).
import { MENSAJE_SIN_CONEXION } from './mensajes'
import { useAuthStore } from '@/stores/useAuthStore'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'
const ABONOS = `${API_URL}/api/v1/deposits`

export type EstadoAbono = 'PENDING' | 'APPROVED' | 'REJECTED' | 'CANCELLED' | 'EXPIRED'
export type ResultadoPago = 'APPROVED' | 'REJECTED' | 'CANCELLED'

const ESTADOS: EstadoAbono[] = [
  'PENDING',
  'APPROVED',
  'REJECTED',
  'CANCELLED',
  'EXPIRED',
]

export interface Abono {
  referencia: string
  /** Monto exigido, ya calculado por el backend. */
  monto: number
  /** Instante (ISO) en que vence la retención de la franja. */
  venceEn: string
  estado: EstadoAbono
  puntaje: number
  nivel: string
}

/** Forma del abono en la respuesta de la API. */
export interface AbonoRespuesta {
  reference: string
  amount: string | number
  expires_at: string
  status: string
  risk_score: number
  risk_level: string
}

export class AbonoError extends Error {}

function aEstado(valor: unknown): EstadoAbono {
  return ESTADOS.find((estado) => estado === valor) ?? 'PENDING'
}

export function aAbono(datos: AbonoRespuesta): Abono {
  return {
    referencia: datos.reference,
    monto: Number(datos.amount),
    venceEn: datos.expires_at,
    estado: aEstado(datos.status),
    puntaje: datos.risk_score,
    nivel: datos.risk_level,
  }
}

async function solicitar(url: string, init: RequestInit, porDefecto: string) {
  const token = useAuthStore.getState().accessToken
  let respuesta: Response
  try {
    respuesta = await fetch(url, {
      ...init,
      headers: {
        ...(init.body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    })
  } catch {
    throw new AbonoError(MENSAJE_SIN_CONEXION)
  }
  if (respuesta.status === 401)
    throw new AbonoError('Tu sesión expiró. Inicia sesión de nuevo.')
  if (respuesta.status === 404)
    throw new AbonoError('No encontramos este abono. Vuelve a elegir tu horario.')
  if (!respuesta.ok) throw new AbonoError(porDefecto)
  return (await respuesta.json()) as { status?: unknown }
}

export async function consultarAbono(
  referencia: string,
  signal?: AbortSignal,
): Promise<EstadoAbono> {
  const datos = await solicitar(
    `${ABONOS}/${encodeURIComponent(referencia)}`,
    { signal },
    'No se pudo consultar el estado del abono.',
  )
  return aEstado(datos.status)
}

export async function pagarAbono(
  referencia: string,
  resultado: ResultadoPago,
): Promise<EstadoAbono> {
  const datos = await solicitar(
    `${ABONOS}/${encodeURIComponent(referencia)}/pay`,
    { method: 'POST', body: JSON.stringify({ result: resultado }) },
    'No se pudo procesar el pago. Inténtalo de nuevo.',
  )
  return aEstado(datos.status)
}
