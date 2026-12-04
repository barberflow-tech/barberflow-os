import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useAuthStore } from '@/stores/useAuthStore'
import { BloqueMiPuntaje } from './BloqueMiPuntaje'
import { CalificarCita } from './CalificarCita'
import { PanelPuntajesAdmin } from './PanelPuntajesAdmin'

const json = (cuerpo: unknown, status = 200) =>
  new Response(JSON.stringify(cuerpo), { status })

function simular(respuestas: Record<string, () => Response>) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation((url) => {
    const ruta = String(url).split('/api/v1')[1]
    return Promise.resolve(respuestas[ruta]?.() ?? json({}, 404))
  })
}

const conToken = expect.objectContaining({
  headers: expect.objectContaining({ Authorization: 'Bearer tok' }),
})

describe('SCRUM-89 Puntajes y calificaciones', () => {
  beforeEach(() => useAuthStore.setState({ accessToken: 'tok' }))
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('Dado el admin, Cuando abre Puntajes, Entonces ve los clientes y puede filtrar', async () => {
    const fetch = simular({
      '/scores/clients': () =>
        json([
          { client_id: 1, email: 'ana@test.com', score: 20, level: 'Bajo' },
          { client_id: 2, email: 'luis@test.com', score: 40, level: 'Medio' },
        ]),
    })
    render(<PanelPuntajesAdmin />)

    expect(await screen.findByText('ana@test.com')).toBeInTheDocument()
    expect(fetch).toHaveBeenCalledWith(
      expect.stringMatching(/\/api\/v1\/scores\/clients$/),
      conToken,
    )
    fireEvent.change(screen.getByLabelText(/filtrar por nivel/i), {
      target: { value: 'Medio' },
    })
    expect(screen.queryByText('ana@test.com')).not.toBeInTheDocument()
    expect(screen.getByText('luis@test.com')).toBeInTheDocument()
  })

  it('Dado que falta el endpoint de barberos, Cuando abre la pestaña, Entonces lo avisa', async () => {
    simular({ '/scores/clients': () => json([]) })
    render(<PanelPuntajesAdmin />)

    fireEvent.click(screen.getByRole('tab', { name: 'Barberos' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      /aún no está disponible/i,
    )
  })

  it('Dado un cliente con puntaje 40, Cuando abre su perfil, Entonces ve Medio y el aviso del abono', async () => {
    const fetch = simular({
      '/scores/me': () => json({ score: 40, level: 'Medio', events: [] }),
    })
    render(<BloqueMiPuntaje />)

    expect(await screen.findByText('40')).toBeInTheDocument()
    expect(screen.getByText(/nivel\s*medio/i)).toBeInTheDocument()
    expect(screen.getByRole('note')).toHaveTextContent('50 %')
    expect(fetch).toHaveBeenCalledWith(
      expect.stringMatching(/\/api\/v1\/scores\/me$/),
      conToken,
    )
  })

  it('Dado que cambia la versión, Cuando se vuelve a mostrar, Entonces pide el puntaje otra vez', async () => {
    let puntaje = 15
    simular({ '/scores/me': () => json({ score: puntaje, level: 'Bajo' }) })
    const { rerender } = render(<BloqueMiPuntaje version={0} />)
    expect(await screen.findByText('15')).toBeInTheDocument()

    puntaje = 30
    rerender(<BloqueMiPuntaje version={1} />)

    expect(await screen.findByText('30')).toBeInTheDocument()
  })

  it('Dado una cita sin calificar, Cuando el cliente la califica, Entonces el botón desaparece', async () => {
    const fetch = simular({ '/appointments/7/rating': () => json({}, 201) })
    render(<CalificarCita citaId={7} servicio="Corte" />)

    fireEvent.click(screen.getByRole('button', { name: 'Calificar Corte' }))
    fireEvent.click(screen.getByRole('button', { name: '4 ★' }))
    fireEvent.change(screen.getByLabelText(/comentario/i), {
      target: { value: ' Muy bien ' },
    })
    fireEvent.click(screen.getByRole('button', { name: /enviar calificación/i }))

    expect(await screen.findByText('Cita calificada')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Calificar Corte' })).toBeNull()
    expect(fetch).toHaveBeenCalledWith(
      expect.stringMatching(/\/api\/v1\/appointments\/7\/rating$/),
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ stars: 4, comment: 'Muy bien' }),
      }),
    )
  })
})
