import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import type { CitaConfirmada } from '@/lib/reservaApi'
import { ReservaExitosa } from './ReservaExitosa'

function mostrar(estado: string) {
  const cita = {
    id: 1,
    estado,
    servicio: { id: 2, nombre: 'Corte', precio: 25000, duracionMin: 30 },
    barbero: { id: 3, nombre: 'Thiago' },
    inicio: '2026-12-10T15:00:00-05:00',
    total: 25000,
  } as CitaConfirmada
  render(
    <MemoryRouter>
      <ReservaExitosa cita={cita} onOtra={() => {}} />
    </MemoryRouter>,
  )
}

describe('Pantalla final de la reserva', () => {
  it('Dado una cita confirmada, Cuando termina, Entonces lo dice', () => {
    mostrar('CONFIRMED')
    expect(screen.getByRole('heading')).toHaveTextContent('¡Reserva confirmada!')
  })

  it('Dado una cita pendiente, Cuando termina, Entonces no la da por confirmada', () => {
    mostrar('PENDING')
    expect(screen.getByRole('heading')).toHaveTextContent('Reserva registrada')
    expect(screen.getByText(/pendiente de confirmación/)).toBeInTheDocument()
  })
})
