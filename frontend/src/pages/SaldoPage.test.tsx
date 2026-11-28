import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useAuthStore } from '@/stores/useAuthStore'
import { SaldoPage } from './SaldoPage'

// Contrato propuesto por QA (rama test/SCRUM-85). El endpoint aún no existe.
const saldo = {
  pending_balance: '30250.00',
  commissions: [
    {
      date: '2026-11-19T15:00:00-05:00',
      service: 'Barba',
      base: '25000.00',
      percent: '40.00',
      amount: '10000.00',
    },
    {
      date: '2026-11-28T10:30:00-05:00',
      service: 'Corte clásico',
      base: '45000.00',
      percent: '45.00',
      amount: '20250.00',
    },
  ],
}

function simular(cuerpo: unknown, status = 200) {
  const fetchMock = vi.fn(() =>
    Promise.resolve(new Response(JSON.stringify(cuerpo), { status })),
  )
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

const abrir = () =>
  render(
    <MemoryRouter initialEntries={['/barbero/saldo']}>
      <SaldoPage />
    </MemoryRouter>,
  )

/** Texto sin el espacio irrompible que pone Intl entre «$» y la cifra. */
const texto = (el: HTMLElement) => el.textContent?.replace(/\s/g, ' ') ?? ''

describe('SaldoPage', () => {
  beforeEach(() => {
    // Mediodía del 28 de noviembre en Colombia; solo se simula la fecha.
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-11-28T17:00:00Z'))
    useAuthStore.setState({
      accessToken: 'token-barbero',
      user: { id: 2, email: 'barbero@barberflow.test', role: 'barbero' },
      isHydrating: false,
    })
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
    useAuthStore.setState(useAuthStore.getInitialState(), true)
  })

  it('Dado un barbero con pagos, Cuando abre Mi saldo, Entonces ve el saldo pendiente y cada comisión de la más reciente a la más antigua', async () => {
    const fetchMock = simular(saldo)
    abrir()

    expect(texto(await screen.findByTestId('saldo-pendiente'))).toContain('$ 30.250')
    const filas = within(screen.getByRole('list', { name: 'Comisiones' })).getAllByRole(
      'listitem',
    )
    expect(filas).toHaveLength(2)
    expect(texto(filas[0])).toContain('Corte clásico')
    expect(texto(filas[0])).toContain('28 de nov')
    expect(texto(filas[0])).toContain('Base $ 45.000')
    expect(texto(filas[0])).toContain('45 %')
    expect(texto(filas[0])).toContain('$ 20.250')
    expect(texto(filas[1])).toContain('Barba')
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/barbers/me/balance'),
      { headers: { Authorization: 'Bearer token-barbero' } },
    )
  })

  it('Dado un barbero con pagos de hoy y de otros días, Cuando abre Mi saldo, Entonces ve el total del día y el del periodo', async () => {
    simular(saldo)
    abrir()

    expect(texto(await screen.findByTestId('total-hoy'))).toContain('$ 20.250')
    expect(texto(screen.getByTestId('total-periodo'))).toContain('$ 30.250')
  })

  it('Dado un periodo elegido, Cuando filtra por fechas, Entonces el total y el detalle solo incluyen ese rango', async () => {
    simular(saldo)
    const usuario = userEvent.setup()
    abrir()
    await screen.findByTestId('saldo-pendiente')

    await usuario.type(screen.getByLabelText('Desde'), '2026-11-19')
    await usuario.type(screen.getByLabelText('Hasta'), '2026-11-19')

    expect(texto(screen.getByTestId('total-periodo'))).toContain('$ 10.000')
    expect(screen.queryByText('Corte clásico')).not.toBeInTheDocument()
    // El saldo pendiente no depende del filtro.
    expect(texto(screen.getByTestId('saldo-pendiente'))).toContain('$ 30.250')
  })

  it('Dado un periodo sin comisiones, Cuando filtra, Entonces lo dice sin ocultar el saldo', async () => {
    simular(saldo)
    const usuario = userEvent.setup()
    abrir()
    await screen.findByTestId('saldo-pendiente')

    await usuario.type(screen.getByLabelText('Desde'), '2026-12-01')

    expect(screen.getByText('No hay comisiones en este periodo.')).toBeInTheDocument()
    expect(screen.getByTestId('saldo-pendiente')).toBeInTheDocument()
  })

  it('Dado un barbero sin pagos, Cuando abre Mi saldo, Entonces ve $0 y que aún no hay comisiones', async () => {
    simular({ pending_balance: '0.00', commissions: [] })
    abrir()

    expect(texto(await screen.findByTestId('saldo-pendiente'))).toContain('$ 0')
    expect(screen.getByText('Aún no hay comisiones.')).toBeInTheDocument()
  })

  it('Dado un error del servidor, Cuando reintenta, Entonces carga el saldo sin haber mostrado un $0 falso', async () => {
    simular({}, 500)
    const usuario = userEvent.setup()
    abrir()

    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.queryByTestId('saldo-pendiente')).not.toBeInTheDocument()

    simular(saldo)
    await usuario.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByTestId('saldo-pendiente')).toBeInTheDocument()
  })

  it('Dado el panel del barbero, Cuando abre Mi saldo, Entonces ve las pestañas con Mi saldo activa y Mi agenda deshabilitada', async () => {
    simular(saldo)
    abrir()
    await screen.findByTestId('saldo-pendiente')

    const pestanas = screen.getByRole('navigation', { name: 'Panel del barbero' })
    expect(within(pestanas).getByRole('link', { name: 'Portafolio' })).toHaveAttribute(
      'href',
      '/barbero/portafolio',
    )
    expect(within(pestanas).getByRole('link', { name: 'Mi saldo' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(within(pestanas).queryByRole('link', { name: /Mi agenda/ })).toBeNull()
    expect(within(pestanas).getByText(/Mi agenda/)).toHaveAttribute(
      'aria-disabled',
      'true',
    )
  })
})
