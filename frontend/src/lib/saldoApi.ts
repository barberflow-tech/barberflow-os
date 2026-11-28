// Saldo del barbero (HU-12, SCRUM-84). GET /api/v1/barbers/me/balance: solo el
// rol barbero. El endpoint es de SCRUM-82 y aún no existe: los nombres de los
// campos son los que proponen las pruebas de QA (rama test/SCRUM-85).
import { MENSAJE_SIN_CONEXION } from './mensajes'
import { useAuthStore } from '@/stores/useAuthStore'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'

export interface Comision {
  /** Fecha del pago en ISO 8601 (con o sin hora). */
  date: string
  service: string
  base: number
  percent: number
  amount: number
}

export interface Saldo {
  pendiente: number
  comisiones: Comision[]
}

interface SaldoApi {
  pending_balance: string | number
  commissions: Array<{
    date: string
    service: string
    base: string | number
    percent: string | number
    amount: string | number
  }>
}

/** Error con un mensaje apto para mostrar al usuario. */
export class SaldoError extends Error {}

function mensajePorEstado(status: number): string {
  if (status === 401) return 'Tu sesión expiró. Inicia sesión de nuevo.'
  if (status === 403) return 'Tu cuenta no está vinculada a un barbero.'
  return 'No se pudo cargar tu saldo. Inténtalo de nuevo.'
}

export async function obtenerMiSaldo(): Promise<Saldo> {
  const token = useAuthStore.getState().accessToken
  let response: Response
  try {
    response = await fetch(`${API_URL}/api/v1/barbers/me/balance`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
  } catch {
    throw new SaldoError(MENSAJE_SIN_CONEXION)
  }
  if (!response.ok) throw new SaldoError(mensajePorEstado(response.status))
  const datos = (await response.json()) as SaldoApi
  return {
    pendiente: Number(datos.pending_balance),
    comisiones: datos.commissions.map((c) => ({
      date: c.date,
      service: c.service,
      base: Number(c.base),
      percent: Number(c.percent),
      amount: Number(c.amount),
    })),
  }
}
