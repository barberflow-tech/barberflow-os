import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useAuthStore, type Role } from '@/stores/useAuthStore'
import { ReciboPage } from './ReciboPage'

const RESPUESTA = {
  id: 7,
  appointment: 12,
  receipt_number: 123,
  receipt_code: 'R-000123',
  paid_at: '2026-11-28T15:00:00-05:00',
  barberia_name: 'Barbería El Poste',
  client_name: 'Sofía Gómez',
  service_name: 'Corte clásico',
  barber_name: 'Thiago',
  amount: '30000.00',
  method: 'CASH',
  method_label: 'Efectivo',
  payment_status: 'PAID',
}

const responder = (status: number, cuerpo: unknown = RESPUESTA) =>
  new Response(JSON.stringify(cuerpo), { status })

function abrir(rol: Role = 'cliente') {
  useAuthStore.setState({
    accessToken: 'tok',
    user: { id: 1, email: 'a@barberflow.test', role: rol },
    isHydrating: false,
  })
  return render(
    <MemoryRouter initialEntries={['/recibo/7']}>
      <Routes>
        <Route path="/recibo/:id" element={<ReciboPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('ReciboPage (SCRUM-98)', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('Dado un pago registrado, Cuando abre su recibo, Entonces lo consulta con su sesión y lo muestra', async () => {
    vi.mocked(fetch).mockResolvedValue(responder(200))
    abrir()

    expect(await screen.findByText('R-000123')).toBeInTheDocument()
    expect(screen.getByTestId('recibo-monto')).toHaveTextContent('30.000')
    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/payments/7/receipt'),
      { headers: { Authorization: 'Bearer tok' } },
    )
  })

  it('Dado otro cliente, Cuando intenta abrir un recibo ajeno, Entonces ve el error de acceso y ningún dato', async () => {
    vi.mocked(fetch).mockResolvedValue(responder(403, { detail: 'Sin acceso' }))
    abrir()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No tienes acceso a este recibo.',
    )
    expect(screen.queryByText('R-000123')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /imprimir/i })).not.toBeInTheDocument()
  })

  it('Dado un recibo que no existe, Cuando lo abre, Entonces lo dice', async () => {
    vi.mocked(fetch).mockResolvedValue(responder(404, {}))
    abrir()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No encontramos este recibo.',
    )
  })

  it('Dado un fallo de conexión, Cuando reintenta, Entonces carga el recibo', async () => {
    vi.mocked(fetch)
      .mockRejectedValueOnce(new TypeError('sin red'))
      .mockResolvedValue(responder(200))
    abrir()

    await userEvent.click(await screen.findByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByText('R-000123')).toBeInTheDocument()
  })

  it('Dado un recibo cargado, Cuando pulsa «Imprimir o guardar como PDF», Entonces abre la impresión del navegador', async () => {
    vi.mocked(fetch).mockResolvedValue(responder(200))
    const imprimir = vi.fn()
    vi.stubGlobal('print', imprimir)
    abrir()

    await userEvent.click(
      await screen.findByRole('button', { name: 'Imprimir o guardar como PDF' }),
    )

    expect(imprimir).toHaveBeenCalledOnce()
  })

  it.each([
    ['cliente', 'Volver a mis citas', '/perfil'],
    ['admin', 'Volver al panel', '/admin'],
  ] as const)(
    'Dado un %s, Cuando ve el recibo, Entonces puede volver a su área',
    async (rol, texto, destino) => {
      vi.mocked(fetch).mockResolvedValue(responder(200))
      abrir(rol)

      expect(screen.getByRole('link', { name: texto })).toHaveAttribute('href', destino)
      expect(await screen.findByText('R-000123')).toBeInTheDocument()
    },
  )
})

describe('Recibo con abono previo (HU-20)', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('Dado un pago con abono, Cuando abre el recibo, Entonces separa el abono de lo pagado en caja', async () => {
    vi.mocked(fetch).mockResolvedValue(
      responder(200, {
        ...RESPUESTA,
        amount: '55000.00',
        deposit_amount: '27500.00',
        collected_amount: '27500.00',
      }),
    )
    abrir()

    const recibo = await screen.findByRole('article', { name: 'Recibo R-000123' })
    expect(recibo).toHaveTextContent(/Abono previo\s*\$\s?27\.500/)
    expect(recibo).toHaveTextContent(/Pagado en caja\s*\$\s?27\.500/)
    expect(screen.getByTestId('recibo-monto')).toHaveTextContent('55.000')
  })

  it('Dado un pago sin abono, Cuando abre el recibo, Entonces no menciona abonos', async () => {
    vi.mocked(fetch).mockResolvedValue(responder(200))
    abrir()

    const recibo = await screen.findByRole('article', { name: 'Recibo R-000123' })
    expect(recibo).not.toHaveTextContent('Abono')
  })
})
