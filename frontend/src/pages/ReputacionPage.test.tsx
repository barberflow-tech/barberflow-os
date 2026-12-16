import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useAuthStore } from '@/stores/useAuthStore'
import { ReputacionPage } from './ReputacionPage'

// `score` y `level` salen de las pruebas de QA (rama test/SCRUM-91). `average`,
// `ratings_count` y `recent_ratings` son una propuesta: falta SCRUM-99.
const conPuntaje = {
  score: 76,
  level: 'Excelente',
  average: 4.38,
  ratings_count: 8,
  recent_ratings: [
    { date: '2026-11-27T16:00:00-05:00', stars: 5, comment: 'Excelente corte' },
    { date: '2026-11-20T10:00:00-05:00', stars: 3, comment: '' },
  ],
}

const sinSuficientes = {
  score: null,
  level: 'Sin suficientes calificaciones',
  average: 4.5,
  ratings_count: 2,
  recent_ratings: [{ date: '2026-11-27', stars: 4, comment: 'Muy bien' }],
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
    <MemoryRouter initialEntries={['/barbero/reputacion']}>
      <ReputacionPage />
    </MemoryRouter>,
  )

describe('ReputacionPage', () => {
  beforeEach(() => {
    useAuthStore.setState({
      accessToken: 'token-barbero',
      user: { id: 2, email: 'barbero@barberflow.test', role: 'barbero' },
      isHydrating: false,
    })
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    useAuthStore.setState(useAuthStore.getInitialState(), true)
  })

  it('Dado un barbero con 8 calificaciones, Cuando abre Mi reputación, Entonces ve su puntaje, nivel, promedio y número', async () => {
    const fetchMock = simular(conPuntaje)
    abrir()

    expect(await screen.findByTestId('puntaje')).toHaveTextContent('76')
    expect(screen.getByTestId('nivel')).toHaveTextContent('Excelente')
    expect(screen.getByTestId('promedio')).toHaveTextContent('4,4')
    expect(screen.getByTestId('cantidad')).toHaveTextContent('8')
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/barbers/me/score'),
      { headers: { Authorization: 'Bearer token-barbero' } },
    )
  })

  it('Dado un barbero con calificaciones recientes, Cuando abre Mi reputación, Entonces ve estrellas, fecha y comentario', async () => {
    simular(conPuntaje)
    abrir()

    const lista = await screen.findByRole('list', { name: 'Calificaciones recientes' })
    const [primera, segunda] = within(lista).getAllByRole('listitem')
    expect(
      within(primera).getByRole('img', { name: '5 de 5 estrellas' }),
    ).toBeInTheDocument()
    expect(primera).toHaveTextContent('Excelente corte')
    expect(primera).toHaveTextContent('27 de nov')
    expect(
      within(segunda).getByRole('img', { name: '3 de 5 estrellas' }),
    ).toBeInTheDocument()
    expect(segunda).toHaveTextContent('Sin comentario')
  })

  it('Dado un barbero con 2 calificaciones, Cuando abre Mi reputación, Entonces ve «Sin suficientes calificaciones» y ningún puntaje', async () => {
    simular(sinSuficientes)
    abrir()

    expect(
      await screen.findByText('Sin suficientes calificaciones'),
    ).toBeInTheDocument()
    expect(screen.queryByTestId('puntaje')).not.toBeInTheDocument()
    expect(screen.getByTestId('cantidad')).toHaveTextContent('2')
    expect(screen.getByText(/al menos 5 calificaciones/)).toBeInTheDocument()
    expect(screen.getByText('Muy bien')).toBeInTheDocument()
  })

  it('Dado un barbero sin calificaciones, Cuando abre Mi reputación, Entonces no inventa un promedio', async () => {
    simular({
      ...sinSuficientes,
      average: null,
      ratings_count: 0,
      recent_ratings: [],
    })
    abrir()

    expect(await screen.findByTestId('promedio')).toHaveTextContent('—')
    expect(screen.getByText('Aún no tienes calificaciones.')).toBeInTheDocument()
  })

  it('Dado un error del servidor, Cuando reintenta, Entonces carga la reputación', async () => {
    simular({}, 500)
    const usuario = userEvent.setup()
    abrir()

    expect(await screen.findByRole('alert')).toBeInTheDocument()

    simular(conPuntaje)
    await usuario.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByTestId('puntaje')).toBeInTheDocument()
  })

  it('Dado el panel del barbero, Cuando abre Mi reputación, Entonces su pestaña queda activa', async () => {
    simular(conPuntaje)
    abrir()
    await screen.findByTestId('puntaje')

    const pestanas = screen.getByRole('navigation', { name: 'Panel del barbero' })
    expect(
      within(pestanas).getByRole('link', { name: 'Mi reputación' }),
    ).toHaveAttribute('aria-current', 'page')
  })
})

describe('Reputación con pocas calificaciones (HU-19)', () => {
  it('Dado que ya tiene alguna, cuando aún no llega al mínimo, entonces no dice que no tiene ninguna', async () => {
    // El backend no entrega las recientes hasta que hay suficientes.
    simular({ ...sinSuficientes, ratings_count: 1, recent_ratings: [] })
    abrir()

    expect(await screen.findByTestId('cantidad')).toHaveTextContent('1')
    expect(screen.queryByText('Aún no tienes calificaciones.')).not.toBeInTheDocument()
    expect(screen.getByText('Comentarios aún ocultos')).toBeInTheDocument()
    expect(screen.getByText(/para proteger a quien opina/i)).toBeInTheDocument()
  })
})
