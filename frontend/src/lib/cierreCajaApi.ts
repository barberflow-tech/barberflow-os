import { useAuthStore } from '@/stores/useAuthStore'
import { MENSAJE_SIN_CONEXION } from './mensajes'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'
const CIERRES = `${API_URL}/api/v1/cash-closings`

export interface CierreCaja {
  fecha: string
  cerradoEn: string
  cerradoPor: string
  barberia: string
  ingresos: number
  /** Dónde está el dinero de esos ingresos. */
  efectivo: number
  tarjeta: number
  abonos: number
  cobros: number
  comisiones: number
  porBarbero: { id: number; barbero: string; monto: number }[]
}

interface CierreRespuesta {
  date: string
  closed_at: string
  closed_by_name: string
  barbershop_name: string
  total_income: string
  cash_total?: string
  card_total?: string
  deposit_total?: string
  total_transactions: number
  total_commissions: string
  commissions_by_barber: { barber_id: number; barber_name: string; amount: string }[]
}

function aCierre(datos: CierreRespuesta): CierreCaja {
  return {
    fecha: datos.date,
    cerradoEn: datos.closed_at,
    cerradoPor: datos.closed_by_name,
    barberia: datos.barbershop_name,
    ingresos: Number(datos.total_income),
    efectivo: Number(datos.cash_total ?? 0),
    tarjeta: Number(datos.card_total ?? 0),
    abonos: Number(datos.deposit_total ?? 0),
    cobros: datos.total_transactions,
    comisiones: Number(datos.total_commissions),
    porBarbero: datos.commissions_by_barber.map((fila) => ({
      id: fila.barber_id,
      barbero: fila.barber_name,
      monto: Number(fila.amount),
    })),
  }
}

async function solicitar(url: string, init: RequestInit = {}): Promise<Response> {
  const token = useAuthStore.getState().accessToken
  let respuesta: Response
  try {
    respuesta = await fetch(url, {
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
    throw new Error('Solo el administrador de la barbería puede cerrar la caja.')
  return respuesta
}

/** Cierre de un día, o null si la caja de ese día sigue abierta. */
export async function consultarCierre(fecha: string): Promise<CierreCaja | null> {
  const respuesta = await solicitar(`${CIERRES}?date=${encodeURIComponent(fecha)}`)
  if (respuesta.status === 404) return null
  if (!respuesta.ok) throw new Error('No se pudo consultar el cierre de caja.')
  return aCierre((await respuesta.json()) as CierreRespuesta)
}

export async function cerrarCaja(fecha: string): Promise<CierreCaja> {
  const respuesta = await solicitar(CIERRES, {
    method: 'POST',
    body: JSON.stringify({ date: fecha }),
  })
  if (respuesta.status === 409) throw new Error('No hay cobros para cerrar ese día.')
  if (!respuesta.ok) throw new Error('No se pudo cerrar la caja.')
  return aCierre((await respuesta.json()) as CierreRespuesta)
}
