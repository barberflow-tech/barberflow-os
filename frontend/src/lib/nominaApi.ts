export interface BarberoNomina {
  id: string
  nombre: string
  porcentajeComision: number
  saldoPendiente: number
  totalPeriodo: number
  numeroServicios: number
}

export interface ComisionItem {
  id: string
  fecha: string
  servicio: string
  cliente: string
  base: number
  porcentaje: number
  monto: number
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

export async function obtenerNominaBarberos(): Promise<BarberoNomina[]> {
  const response = await fetch(`${API_BASE}/nomina/barberos/`, {
    headers: getAuthHeaders(),
  })
  if (!response.ok) {
    throw new Error('No se pudo cargar la nómina de barberos')
  }
  const data = (await response.json()) as
    BarberoNomina[] | { barberos: BarberoNomina[] }
  return Array.isArray(data) ? data : data.barberos
}

export async function actualizarPorcentajeBarbero(
  barberoId: string,
  porcentaje: number,
): Promise<BarberoNomina> {
  const response = await fetch(
    `${API_BASE}/nomina/barberos/${encodeURIComponent(barberoId)}/porcentaje/`,
    {
      method: 'PATCH',
      headers: getAuthHeaders(),
      body: JSON.stringify({ porcentaje_comision: porcentaje, porcentaje }),
    },
  )
  if (!response.ok) {
    throw new Error('No se pudo guardar el porcentaje de comisión')
  }
  return (await response.json()) as BarberoNomina
}

export async function obtenerDetalleComisionesBarbero(
  barberoId: string,
  desde?: string,
  hasta?: string,
): Promise<ComisionItem[]> {
  const params = new URLSearchParams()
  if (desde) params.set('desde', desde)
  if (hasta) params.set('hasta', hasta)
  const query = params.toString() ? `?${params.toString()}` : ''

  const response = await fetch(
    `${API_BASE}/nomina/barberos/${encodeURIComponent(barberoId)}/comisiones/${query}`,
    {
      headers: getAuthHeaders(),
    },
  )
  if (!response.ok) {
    throw new Error('No se pudo cargar el detalle de comisiones')
  }
  const data = (await response.json()) as
    ComisionItem[] | { comisiones: ComisionItem[] }
  return Array.isArray(data) ? data : data.comisiones
}
