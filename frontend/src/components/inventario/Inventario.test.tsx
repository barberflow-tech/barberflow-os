import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { PanelInventarioAdmin } from './PanelInventarioAdmin'

describe('SUB-14-C Inventario del administrador', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('Dado un producto, cuando se edita su cantidad, entonces la lista la refleja', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => [{ id: 1, name: 'Mascarilla Negra', unit: 'und', stock: 5 }],
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => [{ id: 10, name: 'Mascarilla' }],
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => [],
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          id: 1,
          name: 'Mascarilla Negra',
          unit: 'und',
          stock: 12,
        }),
      })

    vi.stubGlobal('fetch', fetchMock)

    render(<PanelInventarioAdmin />)

    const input = await screen.findByLabelText(/cantidad de mascarilla negra/i)
    fireEvent.change(input, { target: { value: '12' } })
    fireEvent.click(screen.getByRole('button', { name: /guardar/i }))

    await waitFor(() => {
      expect(screen.getByTestId('cantidad-1')).toHaveTextContent('12')
    })
  })

  it('Permite asignar un insumo a un servicio y muestra la asignación', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => [{ id: 1, name: 'Mascarilla Negra', unit: 'und', stock: 10 }],
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => [{ id: 10, name: 'Mascarilla' }],
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => [],
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 201,
        json: async () => ({
          id: 99,
          service_id: 10,
          service_name: 'Mascarilla',
          product_id: 1,
          product_name: 'Mascarilla Negra',
          quantity: 1,
        }),
      })

    vi.stubGlobal('fetch', fetchMock)

    render(<PanelInventarioAdmin />)

    const selectServicio = await screen.findByLabelText(/^servicio$/i)
    const selectProducto = screen.getByLabelText(/producto \/ insumo/i)
    const inputUnidades = screen.getByLabelText(/unidades por servicio/i)

    fireEvent.change(selectServicio, { target: { value: '10' } })
    fireEvent.change(selectProducto, { target: { value: '1' } })
    fireEvent.change(inputUnidades, { target: { value: '1' } })
    fireEvent.click(screen.getByRole('button', { name: /asignar insumo/i }))

    await waitFor(() => {
      expect(screen.getByText(/Mascarilla: 1 × Mascarilla Negra/i)).toBeInTheDocument()
    })
  })
})
