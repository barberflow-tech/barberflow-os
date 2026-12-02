// Nómina del administrador (HU-12, SCRUM-83). Endpoints de SCRUM-82:
// GET /payroll, GET /payroll/{id}/commissions y PATCH /barbers/{id}/commission.
// Aún no están en develop: los nombres de los campos y de los filtros de los
// dos GET son un contrato propuesto que falta confirmar.
import { useAuthStore } from '@/stores/useAuthStore'
import { MENSAJE_SIN_CONEXION } from './mensajes'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'
const API = `${API_URL}/api/v1`
const NO_DISPONIBLE = 'La nómina aún no está disponible.'

export interface BarberoNomina {
  id: number
  nombre: string
  porcentaje: number
  saldoPendiente: number
  totalPeriodo: number
  servicios: number
}

export interface Comision {
  id: number
  fecha: string
  servicio: string
  cliente: string
  base: number
  porcentaje: number
  monto: number
}

export interface Rango {
  desde: string
  hasta: string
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
    throw new Error(MENSAJE_SIN_CONEXION)
  }
  if (respuesta.status === 401)
    throw new Error('Tu sesión expiró. Inicia sesión de nuevo.')
  if (respuesta.status === 403)
    throw new Error('Solo el administrador de la barbería puede ver la nómina.')
  if (respuesta.status === 404) throw new Error(NO_DISPONIBLE)
  if (!respuesta.ok) throw new Error(porDefecto)
  return respuesta
}

function consulta({ desde, hasta }: Rango): string {
  const parametros = new URLSearchParams()
  if (desde) parametros.set('from', desde)
  if (hasta) parametros.set('to', hasta)
  const texto = parametros.toString()
  return texto ? `?${texto}` : ''
}

export async function listarNomina(rango: Rango): Promise<BarberoNomina[]> {
  const respuesta = await solicitar(
    `/payroll${consulta(rango)}`,
    'No se pudo cargar la nómina.',
  )
  const datos = (await respuesta.json()) as {
    barber_id: number
    name: string
    commission_percent: string | number
    pending_balance: string | number
    period_total: string | number
    services_count: number
  }[]
  return datos.map((b) => ({
    id: b.barber_id,
    nombre: b.name,
    porcentaje: Number(b.commission_percent),
    saldoPendiente: Number(b.pending_balance),
    totalPeriodo: Number(b.period_total),
    servicios: b.services_count,
  }))
}

export async function listarComisiones(
  barberoId: number,
  rango: Rango,
): Promise<Comision[]> {
  const respuesta = await solicitar(
    `/payroll/${barberoId}/commissions${consulta(rango)}`,
    'No se pudo cargar el detalle de comisiones.',
  )
  const datos = (await respuesta.json()) as {
    id: number
    date: string
    service_name: string
    client_name: string
    base_amount: string | number
    percent: string | number
    amount: string | number
  }[]
  return datos.map((c) => ({
    id: c.id,
    fecha: c.date,
    servicio: c.service_name,
    cliente: c.client_name,
    base: Number(c.base_amount),
    porcentaje: Number(c.percent),
    monto: Number(c.amount),
  }))
}

export async function guardarPorcentaje(
  barberoId: number,
  porcentaje: number,
): Promise<number> {
  const respuesta = await solicitar(
    `/barbers/${barberoId}/commission`,
    'No se pudo guardar el porcentaje.',
    { method: 'PATCH', body: JSON.stringify({ commission_percent: porcentaje }) },
  )
  const datos = (await respuesta.json()) as { commission_percent: string | number }
  return Number(datos.commission_percent)
}
