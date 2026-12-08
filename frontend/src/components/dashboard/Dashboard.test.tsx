import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { PanelDashboardAdmin } from './PanelDashboardAdmin'

describe('SUB-16-C Dashboard analítico', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('Dado que el administrador abre el dashboard, cuando se carga la vista, entonces visualiza gráficos de los últimos 30 días', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({
        period_days: 30,
        top_services: [
          { service_name: 'Corte Clásico', count: 14, total_amount: 350000 },
        ],
        monthly_income: [{ month: 'Diciembre', total: 1200000 }],
        most_productive_barber: {
          barber_name: 'Carlos',
          services_count: 14,
          revenue: 350000,
        },
        barbers_productivity: [
          { barber_name: 'Carlos', services_count: 14, revenue: 350000 },
        ],
      }),
    })

    vi.stubGlobal('fetch', fetchMock)

    render(<PanelDashboardAdmin />)

    await waitFor(() => {
      expect(
        screen.getByRole('img', {
          name: /gráfico de servicios más vendidos en los últimos 30 días/i,
        }),
      ).toBeInTheDocument()
      expect(
        screen.getByRole('img', {
          name: /gráfico de ingresos por mes en los últimos 30 días/i,
        }),
      ).toBeInTheDocument()
      expect(
        screen.getByRole('img', {
          name: /gráfico de barbero más productivo en los últimos 30 días/i,
        }),
      ).toBeInTheDocument()
    })

    expect(screen.getByText('Corte Clásico')).toBeInTheDocument()
    expect(screen.getByText(/Destacado: Carlos/i)).toBeInTheDocument()
  })

  it('Actualiza los indicadores al pulsar Actualizar datos tras un cobro', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          period_days: 30,
          top_services: [{ service_name: 'Barba', count: 2, total_amount: 40000 }],
          monthly_income: [{ month: 'Diciembre', total: 40000 }],
          most_productive_barber: {
            barber_name: 'Mateo',
            services_count: 2,
            revenue: 40000,
          },
          barbers_productivity: [
            { barber_name: 'Mateo', services_count: 2, revenue: 40000 },
          ],
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          period_days: 30,
          top_services: [{ service_name: 'Barba', count: 3, total_amount: 60000 }],
          monthly_income: [{ month: 'Diciembre', total: 60000 }],
          most_productive_barber: {
            barber_name: 'Mateo',
            services_count: 3,
            revenue: 60000,
          },
          barbers_productivity: [
            { barber_name: 'Mateo', services_count: 3, revenue: 60000 },
          ],
        }),
      })

    vi.stubGlobal('fetch', fetchMock)

    render(<PanelDashboardAdmin />)

    await screen.findByText(/Destacado: Mateo \(2 servicios\)/i)
    fireEvent.click(screen.getByRole('button', { name: /actualizar datos/i }))

    await waitFor(() => {
      expect(screen.getByText(/Destacado: Mateo \(3 servicios\)/i)).toBeInTheDocument()
    })
  })
})
