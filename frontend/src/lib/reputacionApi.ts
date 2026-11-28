// Reputación del barbero (HU-19, SCRUM-90). GET /api/v1/barbers/me/score: solo el
// rol barbero. El endpoint es de SCRUM-99 y aún no existe. `score` y `level`
// vienen de las pruebas de QA (rama test/SCRUM-91); `average`, `ratings_count` y
// `recent_ratings` son una propuesta pendiente de acordar con el backend.
import { MENSAJE_SIN_CONEXION } from './mensajes'
import { useAuthStore } from '@/stores/useAuthStore'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'

export interface Calificacion {
  /** Fecha de la calificación en ISO 8601 (con o sin hora). */
  date: string
  stars: number
  comment: string
}

export interface Reputacion {
  /** Nulo mientras no haya calificaciones suficientes. */
  puntaje: number | null
  nivel: string
  promedio: number | null
  cantidad: number
  recientes: Calificacion[]
}

interface ReputacionApi {
  score: number | null
  level: string
  average: string | number | null
  ratings_count: number
  recent_ratings: Calificacion[]
}

/** Error con un mensaje apto para mostrar al usuario. */
export class ReputacionError extends Error {}

function mensajePorEstado(status: number): string {
  if (status === 401) return 'Tu sesión expiró. Inicia sesión de nuevo.'
  if (status === 403) return 'Tu cuenta no está vinculada a un barbero.'
  return 'No se pudo cargar tu reputación. Inténtalo de nuevo.'
}

export async function obtenerMiReputacion(): Promise<Reputacion> {
  const token = useAuthStore.getState().accessToken
  let response: Response
  try {
    response = await fetch(`${API_URL}/api/v1/barbers/me/score`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
  } catch {
    throw new ReputacionError(MENSAJE_SIN_CONEXION)
  }
  if (!response.ok) throw new ReputacionError(mensajePorEstado(response.status))
  const datos = (await response.json()) as ReputacionApi
  return {
    puntaje: datos.score,
    nivel: datos.level,
    promedio: datos.average === null ? null : Number(datos.average),
    cantidad: datos.ratings_count,
    recientes: datos.recent_ratings,
  }
}
