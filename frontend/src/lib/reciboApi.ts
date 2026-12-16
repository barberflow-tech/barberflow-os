// Recibo de un pago (HU-11, SCRUM-98). GET /api/v1/payments/{id}/receipt: lo ven
// el administrador de la barbería y el cliente dueño de la cita.
import { MENSAJE_SIN_CONEXION } from './mensajes'
import { useAuthStore } from '@/stores/useAuthStore'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'

export interface Recibo {
  id: number
  /** Número impreso, p. ej. «R-000123». */
  codigo: string
  /** Fecha y hora del pago en ISO 8601. */
  fechaPago: string
  barberia: string
  cliente: string
  servicio: string
  barbero: string
  /** Precio del servicio. */
  monto: number
  /** Abono pagado al reservar (HU-20); 0 si no hubo. */
  abono: number
  /** Lo pagado en caja. */
  cobrado: number
  metodo: string
}

interface ReciboRespuesta {
  id: number
  receipt_code: string
  paid_at: string
  barberia_name: string
  client_name: string
  service_name: string
  barber_name: string
  amount: string | number
  deposit_amount?: string | number
  collected_amount?: string | number
  method_label: string
}

/** Error con un mensaje apto para mostrar al usuario. */
export class ReciboError extends Error {
  /** Falso cuando repetir la consulta daría la misma respuesta. */
  readonly reintentable: boolean

  constructor(mensaje: string, reintentable = false) {
    super(mensaje)
    this.reintentable = reintentable
  }
}

function errorPorEstado(status: number): ReciboError {
  if (status === 401)
    return new ReciboError('Tu sesión expiró. Inicia sesión de nuevo.')
  if (status === 403) return new ReciboError('No tienes acceso a este recibo.')
  if (status === 404) return new ReciboError('No encontramos este recibo.')
  return new ReciboError('No se pudo cargar el recibo. Inténtalo de nuevo.', true)
}

export async function obtenerRecibo(id: string): Promise<Recibo> {
  const token = useAuthStore.getState().accessToken
  let response: Response
  try {
    response = await fetch(
      `${API_URL}/api/v1/payments/${encodeURIComponent(id)}/receipt`,
      { headers: token ? { Authorization: `Bearer ${token}` } : {} },
    )
  } catch {
    throw new ReciboError(MENSAJE_SIN_CONEXION, true)
  }
  if (!response.ok) throw errorPorEstado(response.status)
  const datos = (await response.json()) as ReciboRespuesta
  return {
    id: datos.id,
    codigo: datos.receipt_code,
    fechaPago: datos.paid_at,
    barberia: datos.barberia_name,
    cliente: datos.client_name,
    servicio: datos.service_name,
    barbero: datos.barber_name,
    monto: Number(datos.amount),
    abono: Number(datos.deposit_amount ?? 0),
    cobrado: Number(datos.collected_amount ?? datos.amount),
    metodo: datos.method_label,
  }
}
