import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AbonoError, type Abono } from '@/lib/abonoApi'
import type { CitaConfirmada } from '@/lib/reservaApi'
import { PasoAbono } from './PasoAbono'

vi.mock('@/lib/abonoApi', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/abonoApi')>()
  return {
    ...real,
    consultarAbono: vi.fn().mockResolvedValue('PENDING'),
    pagarAbono: vi.fn(),
  }
})

import { consultarAbono, pagarAbono } from '@/lib/abonoApi'

const AHORA = new Date('2026-12-02T15:00:00-05:00')

function cita(
  venceEn = '2026-12-02T15:15:00-05:00',
): CitaConfirmada & { abono: Abono } {
  return {
    id: 10,
    estado: 'AWAITING_DEPOSIT',
    servicio: { id: 1, nombre: 'Corte clásico', precio: 50000, duracionMin: 45 },
    barbero: { id: 1, nombre: 'Thiago', rol: 'Master barber', calificacion: 4.9 },
    inicio: '2026-12-05T11:30:00-05:00',
    total: 50000,
    abono: {
      referencia: 'sim-abc123',
      monto: 25000,
      venceEn,
      estado: 'PENDING',
      puntaje: 40,
      nivel: 'Medio',
    },
  }
}

function abrir(datos = cita()) {
  const onAprobado = vi.fn()
  const onOtroHorario = vi.fn()
  render(
    <MemoryRouter>
      <PasoAbono cita={datos} onAprobado={onAprobado} onOtroHorario={onOtroHorario} />
    </MemoryRouter>,
  )
  return { onAprobado, onOtroHorario }
}

describe('PasoAbono (SCRUM-94)', () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    vi.setSystemTime(AHORA)
    vi.mocked(consultarAbono).mockResolvedValue('PENDING')
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.clearAllMocks()
  })

  it('Dado un cliente con puntaje alto, Cuando llega al paso, Entonces ve el puntaje explicado, el monto, el tiempo restante y «Pagar abono»', () => {
    abrir()

    expect(screen.getByText(/puntaje de riesgo es 40/i)).toBeInTheDocument()
    expect(screen.getByTestId('abono-monto')).toHaveTextContent('25.000')
    expect(screen.getByText(/50 % del servicio/i)).toBeInTheDocument()
    expect(screen.getByRole('timer')).toHaveTextContent('15:00')
    expect(screen.getByRole('button', { name: 'Pagar abono' })).toBeEnabled()
  })

  it('Dado el paso del abono, Cuando pasa el tiempo, Entonces el contador baja', () => {
    abrir()

    act(() => {
      vi.advanceTimersByTime(65_000)
    })

    expect(screen.getByRole('timer')).toHaveTextContent('13:55')
  })

  it('Dado «Pagar abono», Cuando lo pulsa, Entonces abre la pasarela con las opciones de pago y no paga todavía', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    abrir()

    await user.click(screen.getByRole('button', { name: 'Pagar abono' }))

    expect(
      screen.getByRole('dialog', { name: /pasarela de pagos/i }),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Aprobar pago' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Rechazar pago' })).toBeInTheDocument()
    expect(pagarAbono).not.toHaveBeenCalled()
  })

  it('Dado la pasarela, Cuando aprueba el pago, Entonces la cita queda confirmada', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    vi.mocked(pagarAbono).mockResolvedValue('APPROVED')
    const { onAprobado } = abrir()

    await user.click(screen.getByRole('button', { name: 'Pagar abono' }))
    await user.click(screen.getByRole('button', { name: 'Aprobar pago' }))

    expect(pagarAbono).toHaveBeenCalledWith('sim-abc123', 'APPROVED')
    expect(onAprobado).toHaveBeenCalledWith(
      expect.objectContaining({ id: 10, estado: 'CONFIRMED' }),
    )
  })

  it('Dado la pasarela, Cuando el pago es rechazado, Entonces ve el mensaje y puede elegir otro horario', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    vi.mocked(pagarAbono).mockResolvedValue('REJECTED')
    const { onAprobado, onOtroHorario } = abrir()

    await user.click(screen.getByRole('button', { name: 'Pagar abono' }))
    await user.click(screen.getByRole('button', { name: 'Rechazar pago' }))

    expect(screen.getByRole('alert')).toHaveTextContent('Tu pago fue rechazado')
    expect(
      screen.queryByRole('button', { name: 'Pagar abono' }),
    ).not.toBeInTheDocument()
    expect(onAprobado).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: 'Elegir otro horario' }))
    expect(onOtroHorario).toHaveBeenCalledOnce()
  })

  it('Dado la pasarela, Cuando cancela el pago, Entonces ve que el pago fue cancelado y la franja se libera', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    vi.mocked(pagarAbono).mockResolvedValue('CANCELLED')
    abrir()

    await user.click(screen.getByRole('button', { name: 'Pagar abono' }))
    await user.click(screen.getByRole('button', { name: 'Cancelar pago' }))

    expect(screen.getByRole('alert')).toHaveTextContent('Cancelaste el pago')
    expect(screen.getByRole('alert')).toHaveTextContent('se liberó')
    expect(
      screen.getByRole('button', { name: 'Elegir otro horario' }),
    ).toBeInTheDocument()
  })

  it('Dado que el tiempo de retención se agota, Cuando llega a cero, Entonces el abono expira y no se puede pagar', () => {
    abrir(cita('2026-12-02T15:00:03-05:00'))

    act(() => {
      vi.advanceTimersByTime(4_000)
    })

    expect(screen.getByRole('alert')).toHaveTextContent('El tiempo para pagar terminó')
    expect(
      screen.queryByRole('button', { name: 'Pagar abono' }),
    ).not.toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Elegir otro horario' }),
    ).toBeInTheDocument()
  })

  it('Dado un abono pendiente, Cuando el servidor informa que expiró, Entonces lo muestra como expirado', async () => {
    vi.mocked(consultarAbono).mockResolvedValue('EXPIRED')
    abrir()

    await act(async () => {
      await vi.advanceTimersByTimeAsync(5_000)
    })

    expect(consultarAbono).toHaveBeenCalledWith('sim-abc123', expect.anything())
    expect(screen.getByRole('alert')).toHaveTextContent('El tiempo para pagar terminó')
  })

  it('Dado un abono pendiente, Cuando el servidor lo aprueba por otra vía, Entonces la cita queda confirmada', async () => {
    vi.mocked(consultarAbono).mockResolvedValue('APPROVED')
    const { onAprobado } = abrir()

    await act(async () => {
      await vi.advanceTimersByTimeAsync(5_000)
    })

    expect(onAprobado).toHaveBeenCalledWith(
      expect.objectContaining({ estado: 'CONFIRMED' }),
    )
  })

  it('Dado un error de la pasarela, Cuando intenta pagar, Entonces muestra el mensaje y puede reintentar', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    vi.mocked(pagarAbono).mockRejectedValue(
      new AbonoError('No se pudo procesar el pago.'),
    )
    const { onAprobado } = abrir()

    await user.click(screen.getByRole('button', { name: 'Pagar abono' }))
    await user.click(screen.getByRole('button', { name: 'Aprobar pago' }))

    expect(screen.getByRole('alert')).toHaveTextContent('No se pudo procesar el pago.')
    expect(onAprobado).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Aprobar pago' })).toBeEnabled()
  })
})
