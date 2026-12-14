import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useAuthStore } from '@/stores/useAuthStore'
import { CajaPage } from './CajaPage'
import { CierreCajaPage } from './CierreCajaPage'

const RESUMEN = {
  summary: {
    total_transactions: 1,
    total_amount: '55000.00',
    by_method: { CASH: { count: 1, total: '55000.00' } },
  },
  transactions: [
    {
      id: 7,
      appointment: 12,
      receipt_code: 'R-000007',
      paid_at: '2026-12-01T16:00:00-05:00',
      client_name: 'Sofía Gómez',
      service_name: 'Corte + barba',
      method_label: 'Efectivo',
      amount: '55000.00',
      card_reference: '',
      collected_by_name: 'Andrea Caja',
    },
  ],
}

const CIERRE = {
  id: 3,
  date: '2026-12-01',
  closed_at: '2026-12-01T20:00:00-05:00',
  closed_by_name: 'Andrea Caja',
  barbershop_name: 'Thiago Barber',
  total_income: '55000.00',
  total_transactions: 1,
  total_commissions: '22000',
  commissions_by_barber: [{ barber_id: 1, barber_name: 'Thiago', amount: '22000' }],
}

const json = (status: number, cuerpo: unknown) =>
  new Response(JSON.stringify(cuerpo), { status })

/** El día empieza abierto; el POST lo cierra (o responde `confirmacion`). */
function simularApi({
  cerrado = false,
  confirmacion,
}: { cerrado?: boolean; confirmacion?: Response } = {}) {
  let estaCerrado = cerrado
  vi.mocked(fetch).mockImplementation((url, init) => {
    const direccion = String(url)
    if (direccion.includes('/cash-closings')) {
      if (init?.method === 'POST') {
        if (confirmacion) return Promise.resolve(confirmacion.clone())
        estaCerrado = true
        return Promise.resolve(json(200, CIERRE))
      }
      return Promise.resolve(estaCerrado ? json(200, CIERRE) : json(404, {}))
    }
    if (direccion.includes('/daily-summary')) return Promise.resolve(json(200, RESUMEN))
    return Promise.resolve(json(200, []))
  })
}

function abrir(ruta = '/admin/caja') {
  useAuthStore.setState({
    accessToken: 'tok',
    user: { id: 1, email: 'admin@barberflow.test', role: 'admin' },
    isHydrating: false,
  })
  return render(
    <MemoryRouter initialEntries={[ruta]}>
      <Routes>
        <Route path="/admin/caja" element={<CajaPage />} />
        <Route path="/admin/caja/cierre/:fecha" element={<CierreCajaPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

const envios = () =>
  vi
    .mocked(fetch)
    .mock.calls.filter(
      ([, init]) => (init as RequestInit | undefined)?.method === 'POST',
    )

async function abrirHistorial() {
  abrir()
  await userEvent.click(screen.getByRole('tab', { name: 'Historial' }))
}

describe('Cierre de caja (SCRUM-110)', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('Dado un día abierto con cobros, Cuando pulsa «Cerrar caja», Entonces ve el resumen y aún no cierra', async () => {
    simularApi()
    await abrirHistorial()

    await userEvent.click(await screen.findByRole('button', { name: 'Cerrar caja' }))

    const confirmacion = screen.getByRole('group', { name: 'Confirmar cierre' })
    expect(confirmacion).toHaveTextContent('1 cobro')
    expect(confirmacion).toHaveTextContent('55.000')
    expect(confirmacion).toHaveTextContent('no se puede deshacer')
    expect(envios()).toHaveLength(0)

    await userEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(
      screen.queryByRole('group', { name: 'Confirmar cierre' }),
    ).not.toBeInTheDocument()
  })

  it('Dado el resumen, Cuando confirma, Entonces obtiene el reporte para guardarlo como PDF', async () => {
    simularApi()
    const imprimir = vi.fn()
    vi.stubGlobal('print', imprimir)
    await abrirHistorial()

    await userEvent.click(await screen.findByRole('button', { name: 'Cerrar caja' }))
    await userEvent.click(screen.getByRole('button', { name: 'Confirmar cierre' }))

    const reporte = await screen.findByRole('article', { name: 'Reporte de cierre' })
    expect(reporte).toHaveTextContent('Thiago Barber')
    expect(reporte).toHaveTextContent('55.000')
    expect(reporte).toHaveTextContent('Andrea Caja')
    expect(reporte).toHaveTextContent(/Thiago.*22\.000/)
    expect(JSON.parse(String((envios()[0][1] as RequestInit).body))).toEqual({
      date: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/),
    })

    await userEvent.click(
      screen.getByRole('button', { name: 'Imprimir o guardar como PDF' }),
    )
    expect(imprimir).toHaveBeenCalled()
  })

  it('Dado un día ya cerrado, Cuando abre el historial, Entonces ofrece ver el reporte y no cerrar otra vez', async () => {
    simularApi({ cerrado: true })
    await abrirHistorial()

    expect(await screen.findByRole('link', { name: 'Ver reporte' })).toHaveAttribute(
      'href',
      expect.stringMatching(/^\/admin\/caja\/cierre\/\d{4}-/),
    )
    expect(
      screen.queryByRole('button', { name: 'Cerrar caja' }),
    ).not.toBeInTheDocument()
  })

  it('Dado un error al confirmar, Cuando lo recibe, Entonces lo muestra y puede reintentar', async () => {
    simularApi({ confirmacion: json(500, {}) })
    await abrirHistorial()

    await userEvent.click(await screen.findByRole('button', { name: 'Cerrar caja' }))
    await userEvent.click(screen.getByRole('button', { name: 'Confirmar cierre' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No se pudo cerrar la caja.',
    )
    expect(screen.getByRole('button', { name: 'Confirmar cierre' })).toBeEnabled()
  })

  it('Dado un día sin cierre, Cuando entra al reporte por su dirección, Entonces lo dice', async () => {
    simularApi()
    abrir('/admin/caja/cierre/2026-12-01')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'La caja de ese día no se ha cerrado.',
    )
  })
})

describe('Reporte de cierre con abonos (HU-20)', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('Dado un cierre con abonos, Cuando abre el reporte, Entonces dice cuánto hay en efectivo, tarjeta y abonos', async () => {
    vi.mocked(fetch).mockResolvedValue(
      json(200, {
        ...CIERRE,
        total_income: '80000.00',
        cash_total: '27500.00',
        card_total: '25000.00',
        deposit_total: '27500.00',
      }),
    )
    abrir('/admin/caja/cierre/2026-12-01')

    const reporte = await screen.findByRole('article', { name: 'Reporte de cierre' })
    expect(reporte).toHaveTextContent(/Ingresos\s*\$\s?80\.000/)
    expect(reporte).toHaveTextContent(/Efectivo en caja\s*\$\s?27\.500/)
    expect(reporte).toHaveTextContent(/Tarjeta\s*\$\s?25\.000/)
    expect(reporte).toHaveTextContent(/Abonos previos\s*\$\s?27\.500/)
  })
})
