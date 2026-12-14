// Caja del POS (HU-11, SCRUM-77). Endpoints del administrador:
// GET /payments/pending, POST /payments y GET /payments?date=YYYY-MM-DD.
import { useAuthStore } from '@/stores/useAuthStore'
import { MENSAJE_SIN_CONEXION } from './mensajes'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'
const PAGOS = `${API_URL}/api/v1/payments`

export type MetodoPago = 'CASH' | 'CARD'

export interface CitaPorCobrar {
  id: number
  cliente: string
  telefono: string
  servicio: string
  barbero: string
  inicio: string
  precio: number
  /** Abono ya pagado al reservar (HU-20); 0 si no hubo. */
  abono: number
  /** Lo que falta recibir en caja: precio menos abono. */
  porCobrar: number
}

export interface PagoRegistrado {
  id: number
  citaId: number
  codigo: string
  fechaPago: string
  cliente: string
  servicio: string
  metodo: string
  /** Precio del servicio. */
  monto: number
  abono: number
  /** Lo recibido en caja al cobrar. */
  cobrado: number
  referencia: string
}

interface CitaPorCobrarRespuesta {
  id: number
  client_name: string
  contact_phone: string
  service_name: string
  barber_name: string
  start_at: string
  price: string | number
  deposit_amount?: string | number
  amount_due?: string | number
}

interface PagoRespuesta {
  id: number
  appointment: number
  receipt_code: string
  paid_at: string
  client_name: string
  service_name: string
  method_label: string
  amount: string | number
  deposit_amount?: string | number
  collected_amount?: string | number
  card_reference?: string
}

/** Error con un mensaje apto para mostrar. `cobroResuelto` indica que la cita ya no se puede cobrar. */
export class CajaError extends Error {
  readonly cobroResuelto: boolean

  constructor(mensaje: string, cobroResuelto = false) {
    super(mensaje)
    this.cobroResuelto = cobroResuelto
  }
}

async function solicitar(url: string, init: RequestInit = {}, signal?: AbortSignal) {
  const token = useAuthStore.getState().accessToken
  let respuesta: Response
  try {
    respuesta = await fetch(url, {
      ...init,
      signal,
      headers: {
        ...(init.body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    })
  } catch {
    throw new CajaError(MENSAJE_SIN_CONEXION)
  }
  return respuesta
}

async function detalleDe(
  respuesta: Response,
): Promise<{ detail?: string; code?: string }> {
  const cuerpo = (await respuesta.json().catch(() => null)) as {
    detail?: unknown
    code?: unknown
  } | null
  return {
    detail: typeof cuerpo?.detail === 'string' ? cuerpo.detail : undefined,
    code: typeof cuerpo?.code === 'string' ? cuerpo.code : undefined,
  }
}

async function errorDe(respuesta: Response, porDefecto: string): Promise<CajaError> {
  if (respuesta.status === 401)
    return new CajaError('Tu sesión expiró. Inicia sesión de nuevo.')
  if (respuesta.status === 403)
    return new CajaError('Solo el administrador de la barbería puede usar la caja.')
  const { detail, code } = await detalleDe(respuesta)
  if (respuesta.status === 409 && code === 'payment_already_registered')
    return new CajaError('Esta cita ya fue pagada.', true)
  if (respuesta.status === 409 && code === 'appointment_not_payable')
    return new CajaError('Solo se puede cobrar una cita completada.', true)
  if (respuesta.status === 404)
    return new CajaError('No encontramos la cita. Actualiza la lista.', true)
  return new CajaError(respuesta.status === 400 && detail ? detail : porDefecto)
}

export async function listarPorCobrar(signal?: AbortSignal): Promise<CitaPorCobrar[]> {
  const respuesta = await solicitar(`${PAGOS}/pending`, {}, signal)
  if (!respuesta.ok)
    throw await errorDe(respuesta, 'No se pudo cargar la lista de cobros pendientes.')
  const datos = (await respuesta.json()) as CitaPorCobrarRespuesta[]
  return datos.map((cita) => ({
    id: cita.id,
    cliente: cita.client_name,
    telefono: cita.contact_phone,
    servicio: cita.service_name,
    barbero: cita.barber_name,
    inicio: cita.start_at,
    precio: Number(cita.price),
    abono: Number(cita.deposit_amount ?? 0),
    porCobrar: Number(cita.amount_due ?? cita.price),
  }))
}

function aPago(pago: PagoRespuesta): PagoRegistrado {
  return {
    id: pago.id,
    citaId: pago.appointment,
    codigo: pago.receipt_code,
    fechaPago: pago.paid_at,
    cliente: pago.client_name,
    servicio: pago.service_name,
    metodo: pago.method_label,
    monto: Number(pago.amount),
    abono: Number(pago.deposit_amount ?? 0),
    cobrado: Number(pago.collected_amount ?? pago.amount),
    referencia: pago.card_reference ?? '',
  }
}

export interface CobroDelDia extends PagoRegistrado {
  cobradoPor: string
}

export interface TotalPorMetodo {
  metodo: string
  cantidad: number
  total: number
}

export interface ResumenDelDia {
  cantidad: number
  total: number
  /** Parte del total que ya estaba abonada: no entró por caja. */
  abonos: number
  porMetodo: TotalPorMetodo[]
  cobros: CobroDelDia[]
}

interface ResumenRespuesta {
  summary: {
    total_transactions: number
    total_amount: string
    deposit_total?: string
    by_method: Record<string, { count: number; total: string }>
  }
  transactions: (PagoRespuesta & { collected_by_name: string })[]
}

/** Cobros de un día con sus totales, calculados por el backend (SCRUM-101). */
export async function resumirPagos(
  fecha: string,
  signal?: AbortSignal,
): Promise<ResumenDelDia> {
  const respuesta = await solicitar(
    `${PAGOS}/daily-summary?date=${encodeURIComponent(fecha)}`,
    {},
    signal,
  )
  if (!respuesta.ok)
    throw await errorDe(respuesta, 'No se pudo cargar el historial de cobros.')
  const { summary, transactions } = (await respuesta.json()) as ResumenRespuesta
  return {
    cantidad: summary.total_transactions,
    total: Number(summary.total_amount),
    abonos: Number(summary.deposit_total ?? 0),
    porMetodo: Object.entries(summary.by_method).map(([metodo, datos]) => ({
      metodo,
      cantidad: datos.count,
      total: Number(datos.total),
    })),
    cobros: transactions.map((pago) => ({
      ...aPago(pago),
      cobradoPor: pago.collected_by_name,
    })),
  }
}

export async function cobrarCita(datos: {
  citaId: number
  metodo: MetodoPago
  referencia?: string
}): Promise<PagoRegistrado> {
  const referencia = datos.metodo === 'CARD' ? datos.referencia?.trim() : ''
  const respuesta = await solicitar(PAGOS, {
    method: 'POST',
    body: JSON.stringify({
      appointment: datos.citaId,
      method: datos.metodo,
      ...(referencia ? { reference: referencia } : {}),
    }),
  })
  if (!respuesta.ok) throw await errorDe(respuesta, 'No se pudo registrar el cobro.')
  return aPago((await respuesta.json()) as PagoRespuesta)
}
