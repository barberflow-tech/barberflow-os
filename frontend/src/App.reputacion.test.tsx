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
    <MemoryRouter initialEntries={['/barbero/reputacion']}>
      <App />
    </MemoryRouter>,
  )
}

describe('Ruta /barbero/reputacion', () => {
  const fetchMock = vi.fn(() =>
    Promise.resolve(
      new Response(
        JSON.stringify({
          score: null,
          level: 'Sin suficientes calificaciones',
          average: null,
          ratings_count: 0,
          recent_ratings: [],
        }),
      ),
    ),
  )

  beforeEach(() => vi.stubGlobal('fetch', fetchMock))

  afterEach(() => {
    vi.unstubAllGlobals()
    fetchMock.mockClear()
    useAuthStore.setState(useAuthStore.getInitialState(), true)
  })

  it.each(['cliente', 'admin'] as const)(
    'Dado un %s, Cuando intenta abrir Mi reputación, Entonces no tiene acceso',
    (role) => {
      abrirComo(role)

      expect(screen.getByRole('heading', { name: 'No autorizado' })).toBeInTheDocument()
      expect(fetchMock).not.toHaveBeenCalled()
    },
  )

  it('Dado un barbero, Cuando abre la ruta, Entonces ve Mi reputación', async () => {
    abrirComo('barbero')

    expect(
      await screen.findByRole('heading', { name: 'Mi reputación' }),
    ).toBeInTheDocument()
  })
})
