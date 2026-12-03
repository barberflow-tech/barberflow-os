import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { CitaConfirmada } from '@/lib/reservaApi'
import { useAuthStore } from '@/stores/useAuthStore'
import { useCitasStore } from '@/stores/useCitasStore'
import { PerfilPage } from './PerfilPage'

vi.mock('@/components/puntajes/BloqueMiPuntaje', () => ({
  BloqueMiPuntaje: () => null,
}))

vi.mock('@/lib/reservaApi', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/lib/reservaApi')>()
  return {
    ReservaError: real.ReservaError,
    listarMisCitasApi: vi.fn(),
    listarCitasCanceladasApi: vi.fn(),
    cancelarCitaApi: vi.fn(),
  }
})

vi.mock('@/lib/abonoApi', () => ({
  consultarAbono: vi.fn(),
  pagarAbono: vi.fn(),
}))

import { pagarAbono } from '@/lib/abonoApi'
import { listarMisCitasApi } from '@/lib/reservaApi'

const retenida = (): CitaConfirmada => ({
  id: 7,
  estado: 'AWAITING_DEPOSIT',
  servicio: { id: 2, nombre: 'Corte clásico', precio: 50000, duracionMin: 45 },
  barbero: { id: 9, nombre: 'Thiago', rol: 'Barbero', calificacion: 0 },
  inicio: '2099-11-04T09:00:00-05:00',
  total: 50000,
  // Dentro del plazo de antelación: aun así cancelar una retención no es tardía.
  reprogramarAntes: '2000-01-01T00:00:00Z',
  horasAntelacion: 2,
  abono: {
    referencia: 'sim-abc',
    monto: 25000,
    venceEn: new Date(Date.now() + 10 * 60_000).toISOString(),
    estado: 'PENDING',
    puntaje: 45,
    nivel: 'Medio',
  },
})

function mostrar() {
  return render(
    <MemoryRouter>
      <PerfilPage />
    </MemoryRouter>,
  )
}

describe('PerfilPage: retomar el pago del abono (SCRUM-95)', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useCitasStore.setState({ citas: [], isLoading: false, error: null })
    useAuthStore.setState({
      accessToken: 'tok',
      user: { id: 5, email: 'c@b.test', role: 'cliente' },
      isHydrating: false,
    })
    vi.mocked(listarMisCitasApi).mockResolvedValue([retenida()])
  })

  it('Dado una retención vigente, Cuando el cliente ve sus citas, Entonces puede pagar el abono y no reprogramar', async () => {
    mostrar()

    expect(await screen.findByText('Esperando abono')).toBeInTheDocument()
    expect(screen.getByText(/abono de \$\s?25\.000/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /pagar abono/i })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /reprogramar/i })).toBeNull()
  })

  it('Dado una retención, Cuando paga el abono de prueba, Entonces la cita queda confirmada en su perfil', async () => {
    vi.mocked(pagarAbono).mockResolvedValue('APPROVED')
    const user = userEvent.setup()
    mostrar()
    await user.click(await screen.findByRole('button', { name: /pagar abono/i }))
    vi.mocked(listarMisCitasApi).mockResolvedValue([
      { ...retenida(), estado: 'CONFIRMED', abono: undefined },
    ])

    await user.click(screen.getByRole('button', { name: /pagar abono/i }))
    await user.click(screen.getByRole('button', { name: /aprobar pago/i }))

    expect(pagarAbono).toHaveBeenCalledWith('sim-abc', 'APPROVED')
    expect(await screen.findByText('Confirmada')).toBeInTheDocument()
    expect(screen.getByText('Abono recibido')).toBeInTheDocument()
  })

  it('Dado el panel de pago, Cuando vuelve a sus citas, Entonces se recarga la lista sin pagar', async () => {
    const user = userEvent.setup()
    mostrar()
    await user.click(await screen.findByRole('button', { name: /pagar abono/i }))

    await user.click(screen.getByRole('button', { name: /volver a mis citas/i }))

    expect(await screen.findByText('Esperando abono')).toBeInTheDocument()
    await waitFor(() => expect(listarMisCitasApi).toHaveBeenCalledTimes(2))
    expect(pagarAbono).not.toHaveBeenCalled()
  })

  it('Dado una retención, Cuando va a cancelarla, Entonces no se le advierte cancelación tardía', async () => {
    const user = userEvent.setup()
    mostrar()

    await user.click(await screen.findByRole('button', { name: /^cancelar$/i }))

    expect(await screen.findByRole('dialog')).not.toHaveTextContent(/tardía/i)
  })
})
