export type NivelRiesgo = 'Bajo' | 'Medio' | 'Alto'

export interface ClientePuntaje {
  id: string
  nombre: string
  correo: string
  puntaje: number
  nivel: NivelRiesgo
}

export interface BarberoPuntaje {
  id: string
  nombre: string
  reputacion: string
  promedioCalificacion: number
  totalCalificaciones: number
}

export interface MiPuntajeDetalle {
  puntaje: number
  nivel: NivelRiesgo
  explicacion: string
  exigeAbono50: boolean
  mensajeAbono: string
}

export interface CitaClienteItem {
  id: string
  servicio: string
  barbero: string
  fecha: string
  estado: 'programada' | 'completada' | 'cancelada'
  calificada: boolean
  calificacion?: number
  comentario?: string
}

export interface EnviarCalificacionPayload {
  citaId: string
  estrellas: number
  comentario?: string
}

const API_BASE =
  (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ||
  'http://localhost:5000/api/v1'

function getAuthHeaders(): HeadersInit {
  const raw = localStorage.getItem('auth-storage')
  let token: string | undefined
  if (raw) {
    try {
      const parsed = JSON.parse(raw) as { state?: { accessToken?: string } }
      token = parsed.state?.accessToken
    } catch {
      token = undefined
    }
  }
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }
}

export function calcularNivelPuntaje(puntaje: number): NivelRiesgo {
  if (puntaje <= 30) return 'Bajo'
  if (puntaje <= 60) return 'Medio'
  return 'Alto'
}

export async function obtenerPuntajesAdmin(): Promise<{
  clientes: ClientePuntaje[]
  barberos: BarberoPuntaje[]
}> {
  const response = await fetch(`${API_BASE}/smartguard/puntajes/`, {
    headers: getAuthHeaders(),
  })
  if (!response.ok) {
    throw new Error('No se pudieron cargar los puntajes')
  }
  return (await response.json()) as {
    clientes: ClientePuntaje[]
    barberos: BarberoPuntaje[]
  }
}

export async function obtenerMiPuntaje(): Promise<MiPuntajeDetalle> {
  const response = await fetch(`${API_BASE}/smartguard/mi-puntaje/`, {
    headers: getAuthHeaders(),
  })
  if (!response.ok) {
    throw new Error('No se pudo cargar tu puntaje')
  }
  return (await response.json()) as MiPuntajeDetalle
}

export async function enviarCalificacionCita(
  payload: EnviarCalificacionPayload,
): Promise<{ ok: boolean }> {
  const response = await fetch(
    `${API_BASE}/citas/${encodeURIComponent(payload.citaId)}/calificar/`,
    {
      method: 'POST',
      headers: getAuthHeaders(),
      body: JSON.stringify({
        estrellas: payload.estrellas,
        comentario: payload.comentario?.trim() || undefined,
      }),
    },
  )
  if (!response.ok) {
    throw new Error('No se pudo registrar la calificación')
  }
  return (await response.json()) as { ok: boolean }
}