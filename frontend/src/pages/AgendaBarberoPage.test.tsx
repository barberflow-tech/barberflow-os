import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { App } from '@/App'
import { useAuthStore } from '@/stores/useAuthStore'

const cita = {
  id: 42,
  start_at: '2026-11-29T14:00:00Z',
  client: 'Ana Ruiz',
  phone: '3001234567',
  service: 'Corte clásico',
  price: '25000.00',
  can_complete: true,
}

function respuesta(cuerpo: unknown) {
  return Promise.resolve(new Response(JSON.stringify(cuerpo)))
}

function abrir(ruta: string) {
  return render(
    <MemoryRouter initialEntries={[ruta]}>
      <Routes>
        <Route path="/" element={<h1>Inicio</h1>} />
        <Route path="*" element={<App />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('Agenda del barbero (SCRUM-75)', () => {
  beforeEach(() => {
    useAuthStore.getState().setSession({
      accessToken: 'token',
      user: { id: 10, email: 'barbero@example.com', role: 'barbero' },
    })
  })
  afterEach(() => {
    useAuthStore.getState().clearSession()
    vi.unstubAllGlobals()
  })

  it('Dado un barbero en su agenda, cuando cierra sesión, entonces sale de su cuenta', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => respuesta([])),
    )
    abrir('/barbero/agenda')

    await userEvent.click(await screen.findByRole('button', { name: 'Cerrar sesión' }))

    expect(useAuthStore.getState().accessToken).toBeNull()
    // El aviso de «sesión cerrada» es global: no debe llegar a la prueba siguiente.
    useAuthStore.getState().descartarSesionCerrada()
  })

  it.each(['/bienvenida', '/barbero/portafolio'])(
    'Dado un barbero en %s, cuando abre su agenda, entonces puede llegar al estado vacío',
    async (ruta) => {
      vi.stubGlobal(
        'fetch',
        vi.fn(() => respuesta([])),
      )
      abrir(ruta)

      await userEvent.click(await screen.findByRole('link', { name: 'Mi agenda' }))

      expect(await screen.findByText('No tienes citas pendientes.')).toBeInTheDocument()
    },
  )

  it('Dado un fallo de carga, cuando actualiza, entonces recupera la agenda', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(new Response(null, { status: 500 }))
        .mockImplementationOnce(() => respuesta([])),
    )
    abrir('/barbero/agenda')

    expect(screen.getByRole('status')).toHaveTextContent('Cargando agenda')
    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo actualizar')
    await userEvent.click(screen.getByRole('button', { name: 'Actualizar agenda' }))
    expect(await screen.findByText('No tienes citas pendientes.')).toBeInTheDocument()
  })

  it('Dado un servicio listo, cuando lo completa, entonces se actualiza su agenda', async () => {
    const fetchMock = vi
      .fn()
      .mockImplementationOnce(() => respuesta([cita]))
      .mockImplementationOnce(() => respuesta({ id: cita.id, status: 'COMPLETED' }))
    vi.stubGlobal('fetch', fetchMock)
    abrir('/barbero/agenda')

    expect(await screen.findByText('Ana Ruiz')).toBeInTheDocument()
    expect(fetchMock.mock.calls[0][0]).toContain('/mine?include_overdue=1')
    expect(screen.getByText('3001234567')).toBeInTheDocument()
    expect(screen.getByText('Corte clásico')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Completar cita' }))

    expect(await screen.findByText('No tienes citas pendientes.')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/appointments/42/complete'),
      expect.objectContaining({ method: 'POST' }),
    )
  })
})
