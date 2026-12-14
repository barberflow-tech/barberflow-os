import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useReservaWizardStore } from '@/stores/useReservaWizardStore'
import { ReservaWizard } from './ReservaWizard'

const { servicio, barbero } = vi.hoisted(() => ({
  servicio: { id: 1, nombre: 'Corte clásico', precio: 50000, duracionMin: 45 },
  barbero: { id: 1, nombre: 'Thiago', rol: 'Master barber', calificacion: 4.9 },
}))
const INICIO = new Date(Date.now() + 3 * 86_400_000).toISOString()

vi.mock('@/lib/reservaApi', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/reservaApi')>()
  return {
    ReservaError: real.ReservaError,
    listarServicios: vi.fn().mockResolvedValue([servicio]),
    listarBarberos: vi.fn().mockResolvedValue([barbero]),
    listarFranjas: vi.fn().mockResolvedValue([{ hora: '11:30', disponible: true }]),
    crearCita: vi.fn(),
  }
})

vi.mock('@/lib/abonoApi', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/abonoApi')>()
  return {
    ...real,
    consultarAbono: vi.fn().mockResolvedValue('PENDING'),
    pagarAbono: vi.fn(),
  }
})

import { pagarAbono } from '@/lib/abonoApi'
import { crearCita } from '@/lib/reservaApi'

const CITA_SIN_ABONO = {
  id: 10,
  estado: 'CONFIRMED',
  servicio,
  barbero,
  inicio: '2026-12-05T11:30:00-05:00',
  total: 50000,
}

const CITA_CON_ABONO = {
  ...CITA_SIN_ABONO,
  estado: 'AWAITING_DEPOSIT',
  abono: {
    referencia: 'sim-abc123',
    monto: 25000,
    venceEn: INICIO,
    estado: 'PENDING' as const,
    puntaje: 40,
    nivel: 'Medio',
  },
}

async function confirmarReserva(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('button', { name: /corte clásico/i }))
  await user.click(screen.getByRole('button', { name: /continuar/i }))
  await user.click(await screen.findByRole('button', { name: /thiago/i }))
  await user.click(screen.getByRole('button', { name: /continuar/i }))
  await user.click(await screen.findByRole('button', { name: /hora 11:30/i }))
  await user.click(screen.getByRole('button', { name: /continuar/i }))
  await user.type(screen.getByLabelText(/nombre completo/i), 'Juan Esteban Gómez')
  await user.type(screen.getByLabelText(/celular/i), '3004567890')
  await user.click(screen.getByRole('checkbox', { name: /acepto las políticas/i }))
  await user.click(screen.getByRole('button', { name: /confirmar reserva/i }))
}

function renderWizard() {
  return render(
    <MemoryRouter>
      <ReservaWizard />
    </MemoryRouter>,
  )
}

describe('ReservaWizard con abono (SCRUM-94)', () => {
  beforeEach(() => {
    useReservaWizardStore.getState().reiniciar()
    vi.clearAllMocks()
  })

  it('Dado un cliente con puntaje mayor a 30, Cuando selecciona «Confirmar reserva», Entonces ve el monto del abono y debe pagarlo para asegurar su espacio', async () => {
    vi.mocked(crearCita).mockResolvedValue(CITA_CON_ABONO)
    renderWizard()

    await confirmarReserva(userEvent.setup())

    expect(await screen.findByRole('heading', { name: /paga tu abono/i })).toBeVisible()
    expect(screen.getByTestId('abono-monto')).toHaveTextContent('25.000')
    expect(screen.getByRole('button', { name: 'Pagar abono' })).toBeEnabled()
    expect(screen.getByText(/paso 5 de 5/i)).toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: /reserva confirmada/i }),
    ).not.toBeInTheDocument()
    expect(useReservaWizardStore.getState().cita).toBeNull()
  })

  it('Dado un cliente con 30 o menos, Cuando confirma la reserva, Entonces el flujo no cambia', async () => {
    vi.mocked(crearCita).mockResolvedValue(CITA_SIN_ABONO)
    renderWizard()

    await confirmarReserva(userEvent.setup())

    expect(
      await screen.findByRole('heading', { name: /reserva confirmada/i }),
    ).toBeInTheDocument()
    expect(screen.queryByText(/abono/i)).not.toBeInTheDocument()
  })

  it('Dado el paso del abono, Cuando el pago es aprobado, Entonces la reserva queda confirmada', async () => {
    vi.mocked(crearCita).mockResolvedValue(CITA_CON_ABONO)
    vi.mocked(pagarAbono).mockResolvedValue('APPROVED')
    const user = userEvent.setup()
    renderWizard()
    await confirmarReserva(user)

    await user.click(await screen.findByRole('button', { name: 'Pagar abono' }))
    await user.click(screen.getByRole('button', { name: 'Aprobar pago' }))

    expect(
      await screen.findByRole('heading', { name: /reserva confirmada/i }),
    ).toBeInTheDocument()
    expect(useReservaWizardStore.getState().cita).toMatchObject({
      id: 10,
      estado: 'CONFIRMED',
    })
  })

  it('Dado el paso del abono, Cuando el pago es rechazado y elige otro horario, Entonces vuelve a Fecha y hora con su servicio y barbero', async () => {
    vi.mocked(crearCita).mockResolvedValue(CITA_CON_ABONO)
    vi.mocked(pagarAbono).mockResolvedValue('REJECTED')
    const user = userEvent.setup()
    renderWizard()
    await confirmarReserva(user)

    await user.click(await screen.findByRole('button', { name: 'Pagar abono' }))
    await user.click(screen.getByRole('button', { name: 'Rechazar pago' }))
    await user.click(await screen.findByRole('button', { name: 'Elegir otro horario' }))

    expect(await screen.findByText(/paso 3 de 4/i)).toBeInTheDocument()
    await waitFor(() => {
      const s = useReservaWizardStore.getState()
      expect(s.paso).toBe(3)
      expect(s.servicio?.id).toBe(1)
      expect(s.barbero?.id).toBe(1)
      expect(s.hora).toBeNull()
      expect(s.cita).toBeNull()
    })
  })
})
