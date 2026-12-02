// Pagos de las citas del cliente (HU-11, SCRUM-78). GET /api/v1/payments/mine:
// exige sesión y devuelve solo las citas que reservó quien consulta.
import { MENSAJE_SIN_CONEXION } from './mensajes'
import { useAuthStore } from '@/stores/useAuthStore'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'
const ERROR_GENERICO = 'No se pudieron cargar tus citas pagadas.'

export interface MiPago {
  /** Id del pago: es el que usa la ruta /recibo/:id. */
  id: number
  /** Id de la cita pagada: con él se califica al barbero. */
  citaId: number
  /** Número impreso, p. ej. «R-000123». */
  codigo: string
  /** Fecha y hora del pago en ISO 8601. */
  fechaPago: string
  servicio: string
  monto: number
  metodo: string
}

interface MiPagoRespuesta {
  id: number
  appointment: number
  receipt_code: string
  paid_at: string
  service_name: string
  amount: string | number
  method_label: string
}

export async function listarMisPagos(): Promise<MiPago[]> {
  const token = useAuthStore.getState().accessToken
  let response: Response
  try {
    response = await fetch(`${API_URL}/api/v1/payments/mine`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
  } catch {
    throw new Error(MENSAJE_SIN_CONEXION)
  }
  if (response.status === 401)
    throw new Error('Tu sesión expiró. Inicia sesión de nuevo.')
  if (!response.ok) throw new Error(ERROR_GENERICO)
  const datos = (await response.json()) as MiPagoRespuesta[]
  return datos.map((p) => ({
    id: p.id,
    citaId: p.appointment,
    codigo: p.receipt_code,
    fechaPago: p.paid_at,
    servicio: p.service_name,
    monto: Number(p.amount),
    metodo: p.method_label,
  }))
}
