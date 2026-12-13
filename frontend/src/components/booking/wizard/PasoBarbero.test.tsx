import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useReservaWizardStore } from '@/stores/useReservaWizardStore'
import { PasoBarbero } from './PasoBarbero'

const servicio = { id: 7, nombre: 'Corte', precio: 45000, duracionMin: 30 }

function responderBarberos(barberos: object[]) {
  const fetch = vi
    .fn()
    .mockImplementation(async (url: string) =>
      Response.json(url.includes('/barbers?') ? barberos : []),
    )
  vi.stubGlobal('fetch', fetch)
  return fetch
}

describe('SCRUM-121 · rating público en la reserva', () => {
  beforeEach(() => {
    const wizard = useReservaWizardStore.getState()
    wizard.reiniciar()
    wizard.seleccionarServicio(servicio)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('Dado un barbero con rating público, cuando se elige barbero, muestra el promedio y la cantidad y mantiene la selección', async () => {
    const user = userEvent.setup()
    const fetch = responderBarberos([
      {
        id: 11,
        name: 'Thiago',
        servicios: [7],
        working_days: [1, 3],
        rating: { average: '4.60', count: 5, minimum_required: 5, is_sufficient: true },
      },
    ])

    render(<PasoBarbero />)

    const tarjeta = await screen.findByRole('button', { name: /Thiago/ })
    expect(fetch).toHaveBeenCalledWith(
      expect.stringMatching(/\/api\/v1\/barbers\?service=7$/),
      undefined,
    )
    expect(within(tarjeta).getByText('4,60 de 5 · 5 calificaciones')).toBeVisible()
    expect(tarjeta).not.toHaveTextContent('4.9')

    await user.click(tarjeta)

    expect(tarjeta).toHaveAttribute('aria-pressed', 'true')
    expect(useReservaWizardStore.getState().barbero).toMatchObject({
      id: 11,
      diasLaborales: [1, 3],
    })
  })

  it('Dado un rating sin muestra suficiente o ausente, muestra el estado correspondiente sin inventar un promedio', async () => {
    responderBarberos([
      {
        id: 11,
        name: 'Thiago',
        servicios: [7],
        rating: {
          average: null,
          count: null,
          minimum_required: 5,
          is_sufficient: false,
        },
      },
      { id: 12, name: 'Andrés', servicios: [7] },
    ])

    render(<PasoBarbero />)

    const thiago = await screen.findByRole('button', { name: /Thiago/ })
    const andres = screen.getByRole('button', { name: /Andrés/ })
    expect(within(thiago).getByText('Aún sin suficientes evaluaciones')).toBeVisible()
    expect(thiago).not.toHaveTextContent(/★|4\.9/)
    expect(within(andres).getByText('Rating no disponible')).toBeVisible()
    expect(andres).not.toHaveTextContent(/★|4\.8/)
  })
})
