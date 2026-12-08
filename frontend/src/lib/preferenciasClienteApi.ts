import { MENSAJE_SIN_CONEXION } from './mensajes'
import { useAuthStore } from '@/stores/useAuthStore'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'
const API = `${API_URL}/api/v1`

export interface EntradaHistorialCliente {
  id: string | number
  fecha: string
  servicio: string
  nota?: string
}

export interface NotaCliente {
  id: string | number
  texto: string
  fecha: string
}

export interface FichaCliente {
  clienteId: string | number
  nombre: string
  historial: EntradaHistorialCliente[]
  notas: NotaCliente[]
}

function autorizacion(): Record<string, string> {
  const token = useAuthStore.getState().accessToken
  return token ? { Authorization: `Bearer ${token}` } : {}
}

export async function obtenerFichaCliente(
  clienteId: string | number,
  nombreFallback = 'Cliente',
): Promise<FichaCliente> {
  let respuesta: Response
  try {
    respuesta = await fetch(`${API}/barbers/me/clients/${clienteId}/history`, {
      headers: autorizacion(),
    })
  } catch {
    throw new Error(MENSAJE_SIN_CONEXION)
  }

  if (respuesta.status === 401) {
    throw new Error('Tu sesión expiró. Inicia sesión de nuevo.')
  }
  if (respuesta.status === 403) {
    throw new Error('Solo el barbero puede consultar la ficha del cliente.')
  }
  if (!respuesta.ok && respuesta.status !== 404) {
    throw new Error('No se pudo cargar el historial del cliente.')
  }

  if (respuesta.status === 404) {
    return {
      clienteId,
      nombre: nombreFallback,
      historial: [],
      notas: [],
    }
  }

  const raw = (await respuesta.json()) as {
    client_id?: string | number
    client_name?: string
    history?: {
      id?: string | number
      date?: string
      service_name?: string
      note?: string
    }[]
    notes?: {
      id?: string | number
      text?: string
      created_at?: string
    }[]
  }

  return {
    clienteId: raw.client_id ?? clienteId,
    nombre: raw.client_name ?? nombreFallback,
    historial: (raw.history ?? []).map((item, idx) => ({
      id: item.id ?? `${clienteId}-h-${idx}`,
      fecha: item.date ?? '',
      servicio: item.service_name ?? 'Servicio',
      nota: item.note,
    })),
    notas: (raw.notes ?? []).map((nota, idx) => ({
      id: nota.id ?? `${clienteId}-n-${idx}`,
      texto: nota.text ?? '',
      fecha: nota.created_at ?? '',
    })),
  }
}

export async function agregarNotaCliente(
  clienteId: string | number,
  texto: string,
): Promise<NotaCliente> {
  let respuesta: Response
  try {
    respuesta = await fetch(`${API}/barbers/me/clients/${clienteId}/notes`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...autorizacion(),
      },
      body: JSON.stringify({ text: texto }),
    })
  } catch {
    throw new Error(MENSAJE_SIN_CONEXION)
  }

  if (respuesta.status === 401) {
    throw new Error('Tu sesión expiró. Inicia sesión de nuevo.')
  }
  if (respuesta.status === 403) {
    throw new Error('No tienes permiso para agregar notas.')
  }
  if (!respuesta.ok) {
    throw new Error('No se pudo guardar la nota del cliente.')
  }

  const raw = (await respuesta.json()) as {
    id?: string | number
    text?: string
    created_at?: string
  }

  return {
    id: raw.id ?? Date.now(),
    texto: raw.text ?? texto,
    fecha: raw.created_at ?? new Date().toISOString().slice(0, 10),
  }
}
