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

describe('Inasistencia del cliente (HU-07)', () => {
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

  function simular(alMarcar: Response, citaDeLaAgenda: object = cita) {
    const fetchMock = vi.fn((_url: string, init?: RequestInit) =>
      init?.method === 'POST'
        ? Promise.resolve(alMarcar.clone())
        : respuesta([citaDeLaAgenda]),
    )
    vi.stubGlobal('fetch', fetchMock)
    return fetchMock
  }

  const envios = (fetchMock: ReturnType<typeof simular>) =>
    fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST')

  it('Dado que el cliente no llegó, cuando lo confirma, entonces sale de la agenda', async () => {
    const fetchMock = simular(
      new Response(JSON.stringify({ id: 42, status: 'NO_SHOW' })),
    )
    abrir('/barbero/agenda')

    await userEvent.click(await screen.findByRole('button', { name: 'No asistió' }))
    // Marcarlo pesa en el riesgo del cliente: primero se confirma.
    expect(envios(fetchMock)).toHaveLength(0)
    await userEvent.click(screen.getByRole('button', { name: 'Sí, no asistió' }))

    expect(await screen.findByText('No tienes citas pendientes.')).toBeInTheDocument()
    expect(envios(fetchMock)[0][0]).toContain('/api/v1/appointments/42/no-show')
  })

  it('Dado que se arrepiente, cuando vuelve, entonces no se envía nada', async () => {
    const fetchMock = simular(new Response('{}'))
    abrir('/barbero/agenda')

    await userEvent.click(await screen.findByRole('button', { name: 'No asistió' }))
    await userEvent.click(screen.getByRole('button', { name: 'Volver' }))

    expect(screen.getByRole('button', { name: 'Completar cita' })).toBeInTheDocument()
    expect(envios(fetchMock)).toHaveLength(0)
  })

  it('Dado un rechazo del servidor, cuando lo confirma, entonces explica el motivo', async () => {
    simular(
      new Response(JSON.stringify({ detail: 'La cita ya fue cerrada.' }), {
        status: 409,
      }),
    )
    abrir('/barbero/agenda')

    await userEvent.click(await screen.findByRole('button', { name: 'No asistió' }))
    await userEvent.click(screen.getByRole('button', { name: 'Sí, no asistió' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'La cita ya fue cerrada.',
    )
    expect(screen.getByText('Ana Ruiz')).toBeInTheDocument()
  })

  it('Dada una cita que no ha empezado, entonces no ofrece marcar la inasistencia', async () => {
    simular(new Response('{}'), { ...cita, can_complete: false, status: 'CONFIRMED' })
    abrir('/barbero/agenda')

    expect(await screen.findByText('Confirmada')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'No asistió' })).not.toBeInTheDocument()
  })
})
