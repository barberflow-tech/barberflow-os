import { useAuthStore } from '@/stores/useAuthStore'
import { MENSAJE_SIN_CONEXION } from './mensajes'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'
const API = `${API_URL}/api/v1`

export interface DatoServicioVendido {
  servicio: string
  cantidad: number
  ingresos: number
}

export interface DatoIngresoMes {
  mes: string
  total: number
}

export interface DatoBarberoProductivo {
  barbero: string
  serviciosCompletados: number
  ingresosGenerados: number
}

export interface ResumenDashboard30Dias {
  disponible: boolean
  periodoDias: number
  serviciosMasVendidos: DatoServicioVendido[]
  ingresosPorMes: DatoIngresoMes[]
  barberoMasProductivo: DatoBarberoProductivo | null
  productividadBarberos: DatoBarberoProductivo[]
}

export function esDentroDeUltimos30Dias(
  fechaIso: string,
  referencia: Date = new Date(),
): boolean {
  const fecha = new Date(fechaIso)
  if (Number.isNaN(fecha.getTime())) return false
  const limite = new Date(referencia)
  limite.setDate(limite.getDate() - 30)
  return fecha >= limite && fecha <= referencia
}

export async function obtenerDashboard30Dias(): Promise<ResumenDashboard30Dias> {
  const token = useAuthStore.getState().accessToken
  let respuesta: Response

  try {
    respuesta = await fetch(`${API}/analytics/dashboard?days=30`, {
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    })
  } catch {
    throw new Error(MENSAJE_SIN_CONEXION)
  }

  if (respuesta.status === 401) {
    throw new Error('Tu sesión expiró. Inicia sesión de nuevo.')
  }
  if (respuesta.status === 403) {
    throw new Error('Solo el administrador puede ver el dashboard analítico.')
  }
  if (!respuesta.ok && respuesta.status !== 404) {
    throw new Error('No se pudieron cargar los datos del dashboard.')
  }

  if (respuesta.status === 404) {
    return {
      disponible: false,
      periodoDias: 30,
      serviciosMasVendidos: [],
      ingresosPorMes: [],
      barberoMasProductivo: null,
      productividadBarberos: [],
    }
  }

  const raw = (await respuesta.json()) as {
    period_days?: number
    top_services?: {
      service_name?: string
      name?: string
      count?: number
      total_amount?: number | string
    }[]
    monthly_income?: {
      month?: string
      label?: string
      total?: number | string
    }[]
    most_productive_barber?: {
      barber_name?: string
      name?: string
      services_count?: number
      revenue?: number | string
    } | null
    barbers_productivity?: {
      barber_name?: string
      name?: string
      services_count?: number
      revenue?: number | string
    }[]
  }

  const serviciosMasVendidos: DatoServicioVendido[] = (raw.top_services ?? []).map(
    (s) => ({
      servicio: s.service_name ?? s.name ?? 'Servicio',
      cantidad: Number(s.count ?? 0),
      ingresos: Number(s.total_amount ?? 0),
    }),
  )

  const ingresosPorMes: DatoIngresoMes[] = (raw.monthly_income ?? []).map((m) => ({
    mes: m.month ?? m.label ?? 'Mes',
    total: Number(m.total ?? 0),
  }))

  const productividadBarberos: DatoBarberoProductivo[] = (
    raw.barbers_productivity ?? []
  ).map((b) => ({
    barbero: b.barber_name ?? b.name ?? 'Barbero',
    serviciosCompletados: Number(b.services_count ?? 0),
    ingresosGenerados: Number(b.revenue ?? 0),
  }))

  const barberoMasProductivo: DatoBarberoProductivo | null = raw.most_productive_barber
    ? {
        barbero:
          raw.most_productive_barber.barber_name ??
          raw.most_productive_barber.name ??
          'Barbero',
        serviciosCompletados: Number(raw.most_productive_barber.services_count ?? 0),
        ingresosGenerados: Number(raw.most_productive_barber.revenue ?? 0),
      }
    : (productividadBarberos[0] ?? null)

  return {
    disponible: true,
    periodoDias: Number(raw.period_days ?? 30),
    serviciosMasVendidos,
    ingresosPorMes,
    barberoMasProductivo,
    productividadBarberos,
  }
}
