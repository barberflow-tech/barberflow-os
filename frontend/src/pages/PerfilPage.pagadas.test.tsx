import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MENSAJE_SIN_CONEXION } from '@/lib/mensajes'
import { useAuthStore } from '@/stores/useAuthStore'
import { PerfilPage } from './PerfilPage'

// El bloque «Mi puntaje» tiene sus propias pruebas; aquí no debe pedir datos.
vi.mock('@/components/puntajes/BloqueMiPuntaje', () => ({
  BloqueMiPuntaje: () => null,
}))

vi.mock('@/lib/reservaApi', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/reservaApi')>()
  return { ...real, listarMisCitasApi: vi.fn().mockResolvedValue([]) }
})

/** Fila de GET /api/v1/payments/mine (PagoResumenSerializer). */
const pago = {
  id: 7,
  appointment: 14,
  receipt_code: 'R-000007',
  paid_at: '2026-12-01T02:13:44.127677Z',
  amount: '55000.00',
  method: 'CARD',
  method_label: 'Tarjeta',
  client_name: 'cliente@barberflow.test',
  service_name: 'Corte + barba premium',
  payment_status: 'PAID',
}

const responder = (cuerpo: unknown, status = 200) =>
  new Response(JSON.stringify(cuerpo), { status })

const fetchMock = vi.fn<typeof fetch>()

async function abrirPagadas() {
  const user = userEvent.setup()
  render(
    <MemoryRouter initialEntries={['/perfil']}>
      <Routes>
        <Route path="/perfil" element={<PerfilPage />} />
        <Route path="/recibo/:id" element={<p>Pantalla del recibo</p>} />
      </Routes>
    </MemoryRouter>,
  )
  await user.click(screen.getByRole('tab', { name: 'Pagadas' }))
  return user
}

describe('PerfilPage: recibo desde «Mis citas» (HU-11, SCRUM-78)', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    useAuthStore.setState({
      accessToken: 'tok',
      user: { id: 5, email: 'cliente@barberflow.test', role: 'cliente' },
      isHydrating: false,
    })
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('Dado un cliente con una cita pagada, Cuando abre «Pagadas», Entonces ve el pago consultado con su sesión', async () => {
    fetchMock.mockResolvedValue(responder([pago]))
    await abrirPagadas()

    const titulo = await screen.findByRole('heading', {
      name: 'Corte + barba premium',
    })
    const tarjeta = titulo.closest('li')
    expect(tarjeta).toHaveTextContent('R-000007')
    expect(tarjeta).toHaveTextContent(/\$\s?55\.000/)
    expect(tarjeta).toHaveTextContent('Tarjeta')
    // 02:13 UTC del 1 de diciembre todavía es 30 de noviembre en Colombia.
    expect(tarjeta).toHaveTextContent(/30 de noviembre de 2026/)
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringMatching(/\/api\/v1\/payments\/mine$/),
      { headers: { Authorization: 'Bearer tok' } },
    )
  })

  it('Dado un cliente con una cita pagada, Cuando pulsa «Ver recibo», Entonces se abre el recibo de ese pago', async () => {
    fetchMock.mockResolvedValue(responder([pago]))
    const user = await abrirPagadas()

    const enlace = await screen.findByRole('link', {
      name: 'Ver recibo R-000007',
    })
    expect(enlace).toHaveAttribute('href', '/recibo/7')
    await user.click(enlace)
    expect(screen.getByText('Pantalla del recibo')).toBeInTheDocument()
  })

  it('Dado un cliente sin pagos, Cuando abre «Pagadas», Entonces se le indica que aún no tiene', async () => {
    fetchMock.mockResolvedValue(responder([]))
    await abrirPagadas()

    expect(await screen.findByText('No tienes citas pagadas')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /ver recibo/i })).toBeNull()
  })

  it('Dado un fallo del servidor, Cuando reintenta, Entonces ve sus pagos', async () => {
    fetchMock
      .mockResolvedValueOnce(responder({}, 500))
      .mockResolvedValueOnce(responder([pago]))
    const user = await abrirPagadas()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No se pudieron cargar tus citas pagadas.',
    )
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByText('R-000007')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('Dado una sesión vencida, Cuando abre «Pagadas», Entonces se le pide iniciar sesión', async () => {
    fetchMock.mockResolvedValue(responder({}, 401))
    await abrirPagadas()

    expect(await screen.findByRole('alert')).toHaveTextContent(/sesión expiró/i)
  })

  it('Dado que no hay conexión, Cuando abre «Pagadas», Entonces se le avisa', async () => {
    fetchMock.mockRejectedValue(new TypeError('sin red'))
    await abrirPagadas()

    expect(await screen.findByRole('alert')).toHaveTextContent(MENSAJE_SIN_CONEXION)
  })
})
