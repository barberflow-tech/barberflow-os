// Puntajes de SmartGuard (HU-19, SCRUM-89).
// Ya existen: GET /scores/me (cliente) y GET /scores/clients (administrador).
// Pendientes de SCRUM-99: GET /scores/barbers y POST /appointments/{id}/rating;
// los nombres de sus campos son un contrato propuesto que falta confirmar.
import { useAuthStore } from '@/stores/useAuthStore'
import { MENSAJE_SIN_CONEXION } from './mensajes'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'
const API = `${API_URL}/api/v1`

export type NivelRiesgo = 'Bajo' | 'Medio' | 'Alto'

export interface MiPuntaje {
  puntaje: number
  nivel: NivelRiesgo
}

export interface ClientePuntaje extends MiPuntaje {
  id: number
  correo: string
}

export interface BarberoPuntaje {
  id: number
  nombre: string
  /** null mientras no tenga suficientes calificaciones. */
  puntaje: number | null
  nivel: string
  promedio: number | null
  calificaciones: number
}

/** Error con un mensaje apto para mostrar. */
export class PuntajesError extends Error {
  readonly status?: number

  constructor(mensaje: string, status?: number) {
    super(mensaje)
    this.status = status
  }
}

async function solicitar(
  ruta: string,
  porDefecto: string,
  init: RequestInit = {},
): Promise<Response> {
  const token = useAuthStore.getState().accessToken
  let respuesta: Response
  try {
    respuesta = await fetch(`${API}${ruta}`, {
      ...init,
      headers: {
        ...(init.body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    })
  } catch {
    throw new PuntajesError(MENSAJE_SIN_CONEXION)
  }
  if (respuesta.status === 401)
    throw new PuntajesError('Tu sesión expiró. Inicia sesión de nuevo.', 401)
  if (!respuesta.ok) throw new PuntajesError(porDefecto, respuesta.status)
  return respuesta
}

export async function obtenerMiPuntaje(): Promise<MiPuntaje> {
  const respuesta = await solicitar('/scores/me', 'No se pudo cargar tu puntaje.')
  const datos = (await respuesta.json()) as { score: number; level: NivelRiesgo }
  return { puntaje: datos.score, nivel: datos.level }
}

export async function listarPuntajesClientes(): Promise<ClientePuntaje[]> {
  const respuesta = await solicitar(
    '/scores/clients',
    'No se pudieron cargar los puntajes de los clientes.',
  )
  const datos = (await respuesta.json()) as {
    client_id: number
    email: string
    score: number
    level: NivelRiesgo
  }[]
  return datos.map((c) => ({
    id: c.client_id,
    correo: c.email,
    puntaje: c.score,
    nivel: c.level,
  }))
}

export async function listarPuntajesBarberos(): Promise<BarberoPuntaje[]> {
  let respuesta: Response
  try {
    respuesta = await solicitar(
      '/scores/barbers',
      'No se pudo cargar la reputación de los barberos.',
    )
  } catch (e) {
    if (e instanceof PuntajesError && e.status === 404)
      throw new PuntajesError('La reputación de los barberos aún no está disponible.')
    throw e
  }
  const datos = (await respuesta.json()) as {
    barber_id: number
    name: string
    score: number | null
    level: string
    average: string | number | null
    ratings_count: number
  }[]
  return datos.map((b) => ({
    id: b.barber_id,
    nombre: b.name,
    puntaje: b.score,
    nivel: b.level,
    promedio: b.average === null ? null : Number(b.average),
    calificaciones: b.ratings_count,
  }))
}

export async function calificarCita(
  citaId: number,
  estrellas: number,
  comentario: string,
): Promise<void> {
  const texto = comentario.trim()
  try {
    await solicitar(
      `/appointments/${citaId}/rating`,
      'No se pudo registrar tu calificación.',
      {
        method: 'POST',
        body: JSON.stringify({ stars: estrellas, ...(texto && { comment: texto }) }),
      },
    )
  } catch (e) {
    if (e instanceof PuntajesError && e.status === 404)
      throw new PuntajesError('La calificación aún no está disponible.')
    throw e
  }
}
