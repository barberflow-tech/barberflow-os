import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useAuthStore } from '@/stores/useAuthStore'
import { crearCita } from './reservaApi'

vi.mock('./catalogoApi', () => ({
  listarServiciosApi: vi.fn().mockResolvedValue([
    {
      id: 2,
      name: 'Corte',
      price: 50000,
      duration_minutes: 40,
      description: '',
      is_active: true,
    },
  ]),
}))

const json = (cuerpo: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(cuerpo), { status }))

const BASE = {
  id: 77,
  start_at: '2099-11-04T14:00:00Z',
  price: '50000.00',
}

describe('crearCita y el abono (SCRUM-94)', () => {
  beforeEach(() => {
    useAuthStore.setState({
      accessToken: 'tok',
      user: { id: 5, email: 'c@b.test', role: 'cliente' },
      isHydrating: false,
    })
  })
  afterEach(() => vi.unstubAllGlobals())

  it('Dado un cliente con puntaje mayor a 30, Cuando se crea la cita, Entonces devuelve el abono exigido', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        json(
          {
            ...BASE,
            status: 'AWAITING_DEPOSIT',
            deposit_required: true,
            deposit: {
              reference: 'sim-abc123',
              amount: '25000.00',
              expires_at: '2099-11-04T13:45:00Z',
              status: 'PENDING',
              risk_score: 40,
              risk_level: 'Medio',
            },
          },
          201,
        ),
      ),
    )

    const cita = await crearCita({
      servicioId: 2,
      barberoId: 1,
      inicio: '2099-11-04T09:00:00-05:00',
    })

    expect(cita.estado).toBe('AWAITING_DEPOSIT')
    expect(cita.abono).toEqual({
      referencia: 'sim-abc123',
      monto: 25000,
      venceEn: '2099-11-04T13:45:00Z',
      estado: 'PENDING',
      puntaje: 40,
      nivel: 'Medio',
    })
  })

  it('Dado un cliente sin abono, Cuando se crea la cita, Entonces no trae abono', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => json({ ...BASE, status: 'PENDING', deposit_required: false }, 201)),
    )

    const cita = await crearCita({
      servicioId: 2,
      barberoId: 1,
      inicio: '2099-11-04T09:00:00-05:00',
    })

    expect(cita.abono).toBeUndefined()
  })

  it('Dado una respuesta de la API anterior, Cuando se crea la cita, Entonces no trae abono', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => json({ ...BASE, status: 'PENDING' }, 201)),
    )

    const cita = await crearCita({
      servicioId: 2,
      barberoId: 1,
      inicio: '2099-11-04T09:00:00-05:00',
    })

    expect(cita.abono).toBeUndefined()
  })
})

describe('crearCita con un abono ya pendiente (SCRUM-95)', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('Dado un abono pendiente, Cuando intenta reservar otra cita, Entonces se le explica que lo pague en «Mis citas»', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        json(
          {
            code: 'ACTIVE_DEPOSIT_HOLD',
            deposit: { amount: '25000.00', expires_at: '2099-11-04T13:45:00Z' },
          },
          409,
        ),
      ),
    )

    await expect(
      crearCita({ servicioId: 2, barberoId: 1, inicio: '2099-11-05T09:00:00-05:00' }),
    ).rejects.toThrow(/abono pendiente de \$\s?25\.000.*Mis citas.*08:45/)
  })

  it('Dado una franja ocupada, Cuando reserva, Entonces se mantiene el aviso de horario ocupado', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => json({ detail: 'ocupada' }, 409)),
    )

    await expect(
      crearCita({ servicioId: 2, barberoId: 1, inicio: '2099-11-05T09:00:00-05:00' }),
    ).rejects.toThrow(/acaba de ocupar/)
  })
})
