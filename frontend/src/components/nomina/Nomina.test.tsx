import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { PanelNominaAdmin } from './PanelNominaAdmin'

describe('SUB-12-C Nómina del administrador', () => {
  it('guarda el porcentaje de un barbero en 45 e informa que solo afecta pagos futuros', () => {
    render(
      <PanelNominaAdmin
        barberosIniciales={[
          {
            id: 'b1',
            nombre: 'Thiago',
            porcentajeComision: 40,
            saldoPendiente: 20000,
            totalPeriodo: 50000,
            numeroServicios: 1,
          },
        ]}
      />,
    )

    const inputPorcentaje = screen.getByLabelText(/porcentaje de thiago/i)
    fireEvent.change(inputPorcentaje, { target: { value: '45' } })
    fireEvent.click(screen.getByRole('button', { name: /guardar/i }))

    expect(inputPorcentaje).toHaveValue(45)
    expect(screen.getByText(/45\s*%.*pagos futuros/i)).toBeInTheDocument()
  })

  it('muestra cada comisión al abrir el detalle y coincide con el saldo pendiente', () => {
    const comisionesThiago = [
      {
        id: 'com-1',
        fecha: '2026-11-28',
        servicio: 'Corte Clásico',
        cliente: 'Carlos',
        base: 30000,
        porcentaje: 40,
        monto: 12000,
      },
      {
        id: 'com-2',
        fecha: '2026-11-29',
        servicio: 'Barba',
        cliente: 'Mateo',
        base: 20000,
        porcentaje: 40,
        monto: 8000,
      },
    ]
    const sumaComisiones = comisionesThiago.reduce((acc, c) => acc + c.monto, 0)

    render(
      <PanelNominaAdmin
        barberosIniciales={[
          {
            id: 'b1',
            nombre: 'Thiago',
            porcentajeComision: 40,
            saldoPendiente: sumaComisiones,
            totalPeriodo: 50000,
            numeroServicios: 2,
          },
        ]}
        comisionesPorBarbero={{ b1: comisionesThiago }}
      />,
    )

    fireEvent.click(screen.getByRole('button', { name: /ver detalle/i }))

    expect(screen.getByText('Corte Clásico')).toBeInTheDocument()
    expect(screen.getByText('Barba')).toBeInTheDocument()
    expect(screen.getAllByText('$20.000').length).toBeGreaterThanOrEqual(2)
  })
})
