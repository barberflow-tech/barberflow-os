import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import type { Recibo } from '@/lib/reciboApi'
import { ReciboDigital } from './ReciboDigital'

const RECIBO: Recibo = {
  id: 7,
  codigo: 'R-000123',
  // 02:30 UTC del 29 es todavía el 28 a las 9:30 p. m. en Colombia.
  fechaPago: '2026-11-29T02:30:00Z',
  barberia: 'Barbería El Poste',
  cliente: 'Sofía Gómez',
  servicio: 'Corte clásico',
  barbero: 'Thiago',
  monto: 30000,
  abono: 0,
  cobrado: 30000,
  metodo: 'Efectivo',
}

describe('ReciboDigital', () => {
  it('Dado un pago registrado, Cuando se muestra su recibo, Entonces trae barbería, número, cliente, servicio, barbero, método, monto y «Pagado»', () => {
    render(
      <MemoryRouter>
        <ReciboDigital recibo={RECIBO} />
      </MemoryRouter>,
    )

    for (const texto of [
      'Barbería El Poste',
      'R-000123',
      'Sofía Gómez',
      'Corte clásico',
      'Thiago',
      'Efectivo',
      'Pagado',
    ]) {
      expect(screen.getByText(texto)).toBeInTheDocument()
    }
    expect(screen.getByTestId('recibo-monto')).toHaveTextContent('30.000')
  })

  it('Dado un pago, Cuando se muestra la fecha, Entonces usa el día y la hora de Colombia', () => {
    render(
      <MemoryRouter>
        <ReciboDigital recibo={RECIBO} />
      </MemoryRouter>,
    )

    const fecha = screen.getByTestId('recibo-fecha')
    expect(fecha).toHaveTextContent('28 de noviembre de 2026')
    expect(fecha).toHaveTextContent('9:30')
  })
})
