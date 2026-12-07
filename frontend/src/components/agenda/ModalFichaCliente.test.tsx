import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ModalFichaCliente } from './ModalFichaCliente'

describe('SUB-17-C Ficha del cliente desde Mi agenda', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('Dado que el barbero revisa un cliente, entonces ve fechas, servicios y notas', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({
        client_id: 42,
        client_name: 'Juan Pérez',
        history: [
          { id: 1, date: '2026-11-15', service_name: 'Corte Clásico' },
          { id: 2, date: '2026-11-28', service_name: 'Barba + Corte' },
        ],
        notes: [{ id: 10, text: 'Alergia a la loción X', created_at: '2026-11-28' }],
      }),
    })

    vi.stubGlobal('fetch', fetchMock)

    render(
      <ModalFichaCliente
        clienteId={42}
        nombreCliente="Juan Pérez"
        onCerrar={() => {}}
      />,
    )

    await waitFor(() => {
      expect(screen.getByText('Corte Clásico')).toBeInTheDocument()
      expect(screen.getByText('2026-11-15')).toBeInTheDocument()
      expect(screen.getByText('Alergia a la loción X')).toBeInTheDocument()
    })
  })

  it('Permite agregar una nota interna y la muestra en la ficha', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          client_id: 42,
          client_name: 'Juan Pérez',
          history: [],
          notes: [],
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 201,
        json: async () => ({
          id: 11,
          text: 'Prefiere máquina 1 en los lados',
          created_at: '2026-12-07',
        }),
      })

    vi.stubGlobal('fetch', fetchMock)

    render(
      <ModalFichaCliente
        clienteId={42}
        nombreCliente="Juan Pérez"
        onCerrar={() => {}}
      />,
    )

    const input = await screen.findByLabelText(/nueva nota/i)
    fireEvent.change(input, {
      target: { value: 'Prefiere máquina 1 en los lados' },
    })
    fireEvent.click(screen.getByRole('button', { name: /guardar nota/i }))

    await waitFor(() => {
      expect(screen.getByText('Prefiere máquina 1 en los lados')).toBeInTheDocument()
    })
  })
})
