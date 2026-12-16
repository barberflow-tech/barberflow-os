import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useAuthStore } from '@/stores/useAuthStore'
import { CajaPage } from './CajaPage'

const CITA = {
  id: 12,
  client_name: 'Sofía Gómez',
  contact_phone: '3001234567',
  service_name: 'Corte clásico',
  barber_name: 'Thiago',
  start_at: '2026-12-01T15:00:00-05:00',
  end_at: '2026-12-01T15:30:00-05:00',
  price: '30000.00',
  payment_status: 'UNPAID',
}

const OTRA_CITA = { ...CITA, id: 13, client_name: 'Luis Pérez', price: '45000.00' }

const PAGO = {
  id: 7,
  appointment: 12,
  receipt_code: 'R-000007',
  paid_at: '2026-12-01T16:00:00-05:00',
  client_name: 'Sofía Gómez',
  service_name: 'Corte clásico',
  method: 'CASH',
  method_label: 'Efectivo',
  amount: '30000.00',
  card_reference: '',
  collected_by: 1,
  collected_by_name: 'Andrea Caja',
}

/** Respuesta de /payments/daily-summary (SCRUM-101) para los cobros dados. */
function resumen(transactions: (typeof PAGO)[]) {
  const sumar = (lista: (typeof PAGO)[]) => ({
    count: lista.length,
    total: lista.reduce((total, p) => total + Number(p.amount), 0).toFixed(2),
  })
  const todos = sumar(transactions)
  return {
    date: '2026-12-01',
    currency: 'COP',
    summary: {
      total_transactions: todos.count,
      total_amount: todos.total,
      by_method: {
        CASH: sumar(transactions.filter((p) => p.method === 'CASH')),
        CARD: sumar(transactions.filter((p) => p.method === 'CARD')),
      },
    },
    transactions,
  }
}

const json = (status: number, cuerpo: unknown) =>
  new Response(JSON.stringify(cuerpo), { status })

type Respuestas = {
  pendientes?: Response | (() => Response)
  cobro?: Response | (() => Response)
  pagos?: Response | (() => Response)
}

function simularApi({
  pendientes = json(200, [CITA, OTRA_CITA]),
  cobro = json(201, PAGO),
  pagos = json(200, resumen([PAGO])),
}: Respuestas = {}) {
  const resolver = (r: Response | (() => Response)) =>
    Promise.resolve(typeof r === 'function' ? r() : r.clone())
  vi.mocked(fetch).mockImplementation((url, init) => {
    const direccion = String(url)
    if (direccion.includes('/payments/pending')) return resolver(pendientes)
    if (direccion.includes('/cash-closings')) return resolver(json(404, {}))
    if (init?.method === 'POST') return resolver(cobro)
    return resolver(pagos)
  })
}

function abrir() {
  useAuthStore.setState({
    accessToken: 'tok',
    user: { id: 1, email: 'admin@barberflow.test', role: 'admin' },
    isHydrating: false,
  })
  return render(
    <MemoryRouter initialEntries={['/admin/caja']}>
      <CajaPage />
    </MemoryRouter>,
  )
}

const cuerpoDelCobro = () => {
  const llamada = vi
    .mocked(fetch)
    .mock.calls.find(([, init]) => (init as RequestInit | undefined)?.method === 'POST')
  return JSON.parse(String((llamada?.[1] as RequestInit).body)) as Record<
    string,
    unknown
  >
}

describe('CajaPage (SCRUM-77)', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('Dado que hay citas completadas sin pagar, Cuando abre la caja, Entonces las lista con cliente, servicio, barbero, hora y precio', async () => {
    simularApi()
    abrir()

    const fila = await screen.findByRole('button', { name: /Sofía Gómez/ })
    expect(fila).toHaveTextContent('Corte clásico')
    expect(fila).toHaveTextContent('Thiago')
    expect(fila).toHaveTextContent('30.000')
    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/payments/pending'),
      expect.objectContaining({ headers: { Authorization: 'Bearer tok' } }),
    )
  })

  it('Dado que no hay citas por cobrar, Cuando abre la caja, Entonces lo dice', async () => {
    simularApi({ pendientes: json(200, []) })
    abrir()

    expect(await screen.findByText('No hay servicios por cobrar.')).toBeInTheDocument()
  })

  it('Dado un servicio finalizado seleccionado, Cuando elige un método y confirma, Entonces ve «Pagada» con «Ver recibo» y la cita sale de la lista', async () => {
    simularApi()
    abrir()

    await userEvent.click(await screen.findByRole('button', { name: /Sofía Gómez/ }))
    const panel = screen.getByRole('region', { name: 'Cobro' })
    expect(within(panel).getByTestId('caja-total')).toHaveTextContent('30.000')
    await userEvent.click(within(panel).getByRole('radio', { name: 'Efectivo' }))
    await userEvent.click(within(panel).getByRole('button', { name: 'Cobrar' }))

    const aviso = await screen.findByRole('status')
    expect(aviso).toHaveTextContent('Pagada')
    expect(aviso).toHaveTextContent('R-000007')
    expect(within(aviso).getByRole('link', { name: 'Ver recibo' })).toHaveAttribute(
      'href',
      '/recibo/7',
    )
    expect(
      screen.queryByRole('button', { name: /Sofía Gómez/ }),
    ).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Luis Pérez/ })).toBeInTheDocument()
    expect(cuerpoDelCobro()).toEqual({ appointment: 12, method: 'CASH' })
  })

  it('Dado el método efectivo, Cuando mira el panel, Entonces no hay campo de referencia; con tarjeta sí y se envía', async () => {
    simularApi()
    abrir()

    await userEvent.click(await screen.findByRole('button', { name: /Sofía Gómez/ }))
    expect(screen.queryByLabelText('Referencia')).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('radio', { name: 'Tarjeta' }))
    await userEvent.type(screen.getByLabelText('Referencia'), ' AUT-4821 ')
    await userEvent.click(screen.getByRole('button', { name: 'Cobrar' }))

    await screen.findByRole('status')
    expect(cuerpoDelCobro()).toEqual({
      appointment: 12,
      method: 'CARD',
      reference: 'AUT-4821',
    })
  })

  it('Dado un error de la API, Cuando intenta cobrar, Entonces muestra el mensaje y la cita sigue en la lista', async () => {
    simularApi({ cobro: json(500, { detail: 'Error interno' }) })
    abrir()

    await userEvent.click(await screen.findByRole('button', { name: /Sofía Gómez/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Cobrar' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No se pudo registrar el cobro.',
    )
    expect(screen.getByRole('button', { name: /Sofía Gómez/ })).toBeInTheDocument()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('Dado un fallo de conexión, Cuando intenta cobrar, Entonces lo dice y puede reintentar', async () => {
    simularApi()
    abrir()
    await userEvent.click(await screen.findByRole('button', { name: /Sofía Gómez/ }))
    vi.mocked(fetch).mockRejectedValueOnce(new TypeError('sin red'))
    await userEvent.click(screen.getByRole('button', { name: 'Cobrar' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/conexi/i)
    expect(screen.getByRole('button', { name: 'Cobrar' })).toBeEnabled()
  })

  it('Dado que otra persona ya cobró la cita, Cuando recibe 409, Entonces ve «ya fue pagada» y la lista se recarga', async () => {
    simularApi({
      cobro: json(409, {
        detail: 'ya pagada',
        code: 'payment_already_registered',
        payment_status: 'PAID',
      }),
    })
    abrir()

    await userEvent.click(await screen.findByRole('button', { name: /Sofía Gómez/ }))
    simularApi({
      cobro: json(409, { code: 'payment_already_registered' }),
      pendientes: json(200, [OTRA_CITA]),
    })
    await userEvent.click(screen.getByRole('button', { name: 'Cobrar' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Esta cita ya fue pagada.',
    )
    expect(
      await screen.findByRole('button', { name: /Luis Pérez/ }),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: /Sofía Gómez/ }),
    ).not.toBeInTheDocument()
  })

  it('Dado un fallo al cargar la lista, Cuando reintenta, Entonces la muestra', async () => {
    simularApi({ pendientes: json(500, {}) })
    abrir()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No se pudo cargar la lista de cobros pendientes.',
    )
    simularApi()
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(
      await screen.findByRole('button', { name: /Sofía Gómez/ }),
    ).toBeInTheDocument()
  })

  it('Dado citas de distintos días, Cuando filtra «Por cobrar» por fecha, Entonces ve solo las de ese día y puede volver a ver todas', async () => {
    simularApi({
      pendientes: json(200, [
        CITA,
        { ...OTRA_CITA, start_at: '2026-11-30T10:00:00-05:00' },
      ]),
    })
    abrir()
    await screen.findByRole('button', { name: /Sofía Gómez/ })

    fireEvent.change(screen.getByLabelText('Fecha de la cita'), {
      target: { value: '2026-11-30' },
    })

    expect(
      screen.queryByRole('button', { name: /Sofía Gómez/ }),
    ).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Luis Pérez/ })).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Fecha de la cita'), {
      target: { value: '2026-10-01' },
    })
    expect(
      screen.getByText('No hay servicios por cobrar en esta fecha.'),
    ).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Ver todas' }))
    expect(screen.getByRole('button', { name: /Sofía Gómez/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Luis Pérez/ })).toBeInTheDocument()
  })

  it('Dado el historial, Cuando abre la pestaña, Entonces ve los cobros del día con código, método, monto, total y enlace al recibo', async () => {
    simularApi({
      pagos: json(
        200,
        resumen([
          PAGO,
          {
            ...PAGO,
            id: 8,
            appointment: 13,
            receipt_code: 'R-000008',
            method: 'CARD',
            method_label: 'Tarjeta',
            amount: '45000.00',
            card_reference: 'AUT-1',
            collected_by_name: 'Marta Ruiz',
          },
        ]),
      ),
    })
    abrir()

    await userEvent.click(screen.getByRole('tab', { name: 'Historial' }))

    const lista = await screen.findByRole('list', { name: 'Cobros del día' })
    const items = within(lista).getAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(items[0]).toHaveTextContent('R-000007')
    expect(items[0]).toHaveTextContent('Efectivo')
    expect(items[1]).toHaveTextContent('Tarjeta')
    expect(items[1]).toHaveTextContent('AUT-1')
    expect(items[0]).toHaveTextContent('Corte clásico')
    expect(items[0]).toHaveTextContent('Cobró Andrea Caja')
    expect(items[1]).toHaveTextContent('Cobró Marta Ruiz')
    const totales = screen.getByRole('group', { name: 'Totales por método' })
    expect(totales).toHaveTextContent(/Efectivo.*1 cobro.*30\.000/)
    expect(totales).toHaveTextContent(/Tarjeta.*1 cobro.*45\.000/)
    expect(within(items[0]).getByRole('link', { name: 'Ver recibo' })).toHaveAttribute(
      'href',
      '/recibo/7',
    )
    expect(screen.getByTestId('historial-total')).toHaveTextContent('75.000')
    expect(fetch).toHaveBeenCalledWith(
      expect.stringMatching(
        /\/api\/v1\/payments\/daily-summary\?date=\d{4}-\d{2}-\d{2}$/,
      ),
      expect.anything(),
    )
  })

  it('Dado el historial, Cuando cambia la fecha, Entonces consulta ese día', async () => {
    simularApi()
    abrir()
    await userEvent.click(screen.getByRole('tab', { name: 'Historial' }))
    await screen.findByRole('list', { name: 'Cobros del día' })

    fireEvent.change(screen.getByLabelText('Fecha'), {
      target: { value: '2026-11-30' },
    })

    expect(fetch).toHaveBeenLastCalledWith(
      expect.stringContaining('/api/v1/payments/daily-summary?date=2026-11-30'),
      expect.anything(),
    )
  })

  it('Dado un día sin cobros, Cuando abre el historial, Entonces lo dice', async () => {
    simularApi({ pagos: json(200, resumen([])) })
    abrir()

    await userEvent.click(screen.getByRole('tab', { name: 'Historial' }))

    expect(await screen.findByText('No hay cobros en esta fecha.')).toBeInTheDocument()
    expect(
      screen.queryByRole('group', { name: 'Totales por método' }),
    ).not.toBeInTheDocument()
  })

  it('Dado un fallo al consultar el historial, Cuando reintenta, Entonces muestra los cobros', async () => {
    simularApi({ pagos: json(500, {}) })
    abrir()
    await userEvent.click(screen.getByRole('tab', { name: 'Historial' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No se pudo cargar el historial de cobros.',
    )

    simularApi()
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(
      await screen.findByRole('list', { name: 'Cobros del día' }),
    ).toBeInTheDocument()
  })
})

describe('CajaPage con abono previo (HU-20)', () => {
  const ABONADA = {
    ...CITA,
    price: '55000.00',
    deposit_amount: '27500.00',
    amount_due: '27500.00',
    payment_status: 'PARTIAL',
  }
  const PAGO_ABONADO = {
    ...PAGO,
    amount: '55000.00',
    deposit_amount: '27500.00',
    collected_amount: '27500.00',
  }

  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('Dado una cita con abono pagado, Cuando la selecciona, Entonces el total a cobrar es solo el saldo', async () => {
    simularApi({ pendientes: json(200, [ABONADA]) })
    abrir()

    const fila = await screen.findByRole('button', { name: /Sofía Gómez/ })
    expect(fila).toHaveTextContent(/Abonó \$\s?27\.500/)
    await userEvent.click(fila)

    const panel = screen.getByRole('region', { name: 'Cobro' })
    expect(within(panel).getByTestId('caja-total')).toHaveTextContent('27.500')
    expect(panel).toHaveTextContent(/Servicio\s*\$\s?55\.000/)
    expect(panel).toHaveTextContent(/Abono ya pagado\s*−\$\s?27\.500/)
  })

  it('Dado un cobro con abono, Cuando se registra, Entonces el aviso dice lo recibido en caja', async () => {
    simularApi({
      pendientes: json(200, [ABONADA]),
      cobro: json(201, PAGO_ABONADO),
    })
    abrir()

    await userEvent.click(await screen.findByRole('button', { name: /Sofía Gómez/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Cobrar' }))

    const aviso = await screen.findByRole('status')
    expect(aviso).toHaveTextContent(/\$\s?27\.500 \(Efectivo\)/)
    expect(aviso).toHaveTextContent(/abono previo \$\s?27\.500/)
  })

  it('Dado un abono que cubre todo el servicio, Cuando lo selecciona, Entonces avisa que no hay que recibir dinero', async () => {
    simularApi({
      pendientes: json(200, [
        { ...ABONADA, deposit_amount: '55000.00', amount_due: '0.00' },
      ]),
    })
    abrir()

    await userEvent.click(await screen.findByRole('button', { name: /Sofía Gómez/ }))

    expect(screen.getByRole('region', { name: 'Cobro' })).toHaveTextContent(
      'no recibas dinero',
    )
  })

  it('Dado cobros con abono, Cuando abre el historial, Entonces ve por separado los abonos previos', async () => {
    simularApi({
      pagos: json(200, {
        summary: {
          total_transactions: 1,
          total_amount: '55000.00',
          deposit_total: '27500.00',
          by_method: {
            CASH: { count: 1, total: '27500.00' },
            CARD: { count: 0, total: '0' },
          },
        },
        transactions: [PAGO_ABONADO],
      }),
    })
    abrir()
    await userEvent.click(screen.getByRole('tab', { name: 'Historial' }))

    const totales = await screen.findByRole('group', { name: 'Totales por método' })
    expect(totales).toHaveTextContent(/Efectivo · 1 cobro\s*\$\s?27\.500/)
    expect(totales).toHaveTextContent(/Abonos previos\s*\$\s?27\.500/)
    expect(screen.getByTestId('historial-total')).toHaveTextContent('55.000')
    expect(screen.getByRole('list', { name: 'Cobros del día' })).toHaveTextContent(
      /Abono previo \$\s?27\.500/,
    )
  })
})
