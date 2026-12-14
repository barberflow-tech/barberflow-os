import { useAuthStore } from '@/stores/useAuthStore'
import { MENSAJE_SIN_CONEXION } from './mensajes'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'
const CITAS = `${API_URL}/api/v1/appointments`

export interface CitaAgenda {
  id: number
  start_at: string
  client_id?: number | string | null
  client: string
  phone: string
  service: string
  price: string
  status: 'PENDING' | 'CONFIRMED'
  can_complete: boolean
}

async function solicitar(url: string, method = 'GET', signal?: AbortSignal) {
  const token = useAuthStore.getState().accessToken
  let respuesta: Response
  try {
    respuesta = await fetch(url, {
      method,
      signal,
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
  } catch {
    throw new Error(MENSAJE_SIN_CONEXION)
  }

  if (respuesta.status === 401)
    throw new Error('Tu sesión expiró. Inicia sesión de nuevo.')
  if (!respuesta.ok) {
    const cuerpo = (await respuesta.json().catch(() => null)) as {
      detail?: unknown
    } | null
    const detalle = cuerpo?.detail
    throw new Error(
      typeof detalle === 'string' ? detalle : 'No se pudo actualizar la agenda.',
    )
  }
  return respuesta
}

/** Incluye las confirmadas de días anteriores que siguen sin completar. */
export async function listarAgenda(signal: AbortSignal): Promise<CitaAgenda[]> {
  return (await (
    await solicitar(`${CITAS}/mine?include_overdue=1`, 'GET', signal)
  ).json()) as CitaAgenda[]
}

export async function completarCita(id: number): Promise<void> {
  await solicitar(`${CITAS}/${id}/complete`, 'POST')
}

export async function marcarNoAsistio(id: number): Promise<void> {
  await solicitar(`${CITAS}/${id}/no-show`, 'POST')
}
