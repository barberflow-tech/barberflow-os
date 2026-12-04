import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useAuthStore, type Role } from '@/stores/useAuthStore'
import { App } from './App'

function abrirComo(role: Role) {
  useAuthStore.setState({
    accessToken: 'token',
    user: { id: 1, email: 'x@barberflow.test', role },
    isHydrating: false,
  })
  render(
    <MemoryRouter initialEntries={['/barbero/saldo']}>
      <App />
    </MemoryRouter>,
  )
}

describe('Ruta /barbero/saldo', () => {
  const fetchMock = vi.fn(() =>
    Promise.resolve(
      new Response(JSON.stringify({ pending_balance: '0', commissions: [] })),
    ),
  )

  beforeEach(() => vi.stubGlobal('fetch', fetchMock))

  afterEach(() => {
    vi.unstubAllGlobals()
    fetchMock.mockClear()
    useAuthStore.setState(useAuthStore.getInitialState(), true)
  })

  it.each(['cliente', 'admin'] as const)(
    'Dado un %s, Cuando intenta abrir Mi saldo, Entonces no tiene acceso',
    (role) => {
      abrirComo(role)

      expect(screen.queryByRole('heading', { name: 'Mi saldo' })).toBeNull()
      expect(screen.getByRole('heading', { name: 'No autorizado' })).toBeInTheDocument()
      expect(fetchMock).not.toHaveBeenCalled()
    },
  )

  it('Dado un barbero, Cuando abre la ruta, Entonces ve Mi saldo', async () => {
    abrirComo('barbero')

    expect(await screen.findByRole('heading', { name: 'Mi saldo' })).toBeInTheDocument()
  })
})
