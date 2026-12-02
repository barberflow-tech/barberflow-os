import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useAuthStore } from '@/stores/useAuthStore'
import { PanelNominaAdmin } from './PanelNominaAdmin'

const json = (cuerpo: unknown, status = 200) =>
  new Response(JSON.stringify(cuerpo), { status })

const thiago = {
  barber_id: 1,
  name: 'Thiago',
  commission_percent: '40.00',
  pending_balance: '20000',
  period_total: '20000',
  services_count: 2,
}

const comision = (id: number, servicio: string, monto: number) => ({
  id,
  date: '2026-11-28',
  service_name: servicio,
  client_name: 'Carlos',
  base_amount: monto * 2.5,
  percent: '40.00',
  amount: monto,
})

function simular(nomina = () => json([thiago])) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation((url, init) => {
    const ruta = String(url).split('/api/v1')[1]
    if (init?.method === 'PATCH')
      return Promise.resolve(json({ commission_percent: '45.00' }))
    if (ruta.startsWith('/payroll/1/commissions'))
      return Promise.resolve(
        json([comision(1, 'Corte', 12000), comision(2, 'Barba', 8000)]),
      )
    return Promise.resolve(nomina())
  })
}

describe('SCRUM-83 Nómina del administrador', () => {
  beforeEach(() => useAuthStore.setState({ accessToken: 'tok' }))
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('Dado un porcentaje de 45, Cuando lo guarda, Entonces lo envía a la API con la sesión', async () => {
    const fetch = simular()
    render(<PanelNominaAdmin />)

    fireEvent.change(await screen.findByLabelText('Porcentaje de Thiago'), {
      target: { value: '45' },
    })
    fireEvent.click(screen.getByRole('button', { name: /guardar porcentaje/i }))

    expect(await screen.findByRole('status')).toHaveTextContent('45 %')
    expect(fetch).toHaveBeenCalledWith(
      expect.stringMatching(/\/api\/v1\/barbers\/1\/commission$/),
      expect.objectContaining({
        method: 'PATCH',
        body: JSON.stringify({ commission_percent: 45 }),
        headers: expect.objectContaining({ Authorization: 'Bearer tok' }),
      }),
    )
  })

  it.each(['', '101', '10.555'])(
    'Dado el porcentaje «%s», Cuando intenta guardarlo, Entonces no se envía',
    async (valor) => {
      const fetch = simular()
      render(<PanelNominaAdmin />)

      fireEvent.change(await screen.findByLabelText('Porcentaje de Thiago'), {
        target: { value: valor },
      })
      fireEvent.click(screen.getByRole('button', { name: /guardar porcentaje/i }))

      expect(screen.getByRole('alert')).toHaveTextContent('entre 0 y 100')
      expect(fetch).toHaveBeenCalledTimes(1)
    },
  )

  it('Dado un barbero con pagos, Cuando abre el detalle, Entonces la suma coincide con el saldo', async () => {
    simular()
    render(<PanelNominaAdmin />)

    fireEvent.click(await screen.findByRole('button', { name: /ver detalle/i }))

    expect(await screen.findByText('Corte')).toBeInTheDocument()
    expect(screen.getByText('Barba')).toBeInTheDocument()
    expect(screen.getByText(/total:/i)).toHaveTextContent(/20\.000/)
  })

  it('Dado un rango, Cuando se elige la fecha inicial, Entonces se envía como filtro', async () => {
    const fetch = simular()
    render(<PanelNominaAdmin />)

    fireEvent.change(screen.getByLabelText(/desde/i), {
      target: { value: '2026-11-01' },
    })

    expect(await screen.findByText('Thiago')).toBeInTheDocument()
    expect(fetch).toHaveBeenLastCalledWith(
      expect.stringMatching(/\/payroll\?from=2026-11-01$/),
      expect.anything(),
    )
  })

  it('Dado que falta el endpoint, Cuando abre Nómina, Entonces lo avisa', async () => {
    simular(() => json({}, 404))
    render(<PanelNominaAdmin />)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      /aún no está disponible/i,
    )
  })
})
