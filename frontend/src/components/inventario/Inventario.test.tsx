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

describe('Alta de productos del inventario (HU-14)', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  const json = (status: number, cuerpo: unknown) =>
    new Response(JSON.stringify(cuerpo), { status })

  /** Inventario vacio; `alta` responde al POST de productos. */
  function simularApi(alta: Response) {
    const fetchMock = vi.fn((_url: string, init?: RequestInit) => {
      if (init?.method === 'POST') return Promise.resolve(alta.clone())
      return Promise.resolve(json(200, []))
    })
    vi.stubGlobal('fetch', fetchMock)
    return fetchMock
  }

  const envios = (fetchMock: ReturnType<typeof simularApi>) =>
    fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST')

  async function escribir(nombre: string, existencias: string) {
    fireEvent.change(await screen.findByLabelText('Nombre del producto'), {
      target: { value: nombre },
    })
    fireEvent.change(screen.getByLabelText('Existencias iniciales'), {
      target: { value: existencias },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Crear producto' }))
  }

  it('Dado un producto nuevo, cuando se crea, entonces aparece en la lista y se puede asignar', async () => {
    const fetchMock = simularApi(
      json(201, { id: 3, name: 'Cera fijadora', unit: 'und', stock: 10 }),
    )
    render(<PanelInventarioAdmin />)

    await escribir('  Cera fijadora ', '10')

    expect(await screen.findByTestId('cantidad-3')).toHaveTextContent('10')
    expect(screen.getByRole('option', { name: 'Cera fijadora' })).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('Cera fijadora')
    expect(screen.getByLabelText('Nombre del producto')).toHaveValue('')
    const [url, init] = envios(fetchMock)[0]
    expect(url).toContain('/api/v1/inventory/products')
    expect(JSON.parse(String(init?.body))).toEqual({
      name: 'Cera fijadora',
      unit: 'und',
      stock: 10,
    })
  })

  it('Dado un nombre repetido, cuando se crea, entonces lo dice y conserva lo escrito', async () => {
    simularApi(json(409, { code: 'product_already_exists' }))
    render(<PanelInventarioAdmin />)

    await escribir('Cera fijadora', '10')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Ya existe un producto con ese nombre.',
    )
    expect(screen.getByLabelText('Nombre del producto')).toHaveValue('Cera fijadora')
  })

  it.each([
    ['', '5', 'Escribe el nombre del producto.'],
    ['Cera', '-1', 'Las existencias deben ser un numero entero de 0 en adelante.'],
    ['Cera', '2.5', 'Las existencias deben ser un numero entero de 0 en adelante.'],
  ])(
    'Dado un dato invalido (%s, %s), cuando se crea, entonces no se envia nada',
    async (nombre, existencias, mensaje) => {
      const fetchMock = simularApi(json(201, {}))
      render(<PanelInventarioAdmin />)

      await escribir(nombre, existencias)

      expect(await screen.findByRole('alert')).toHaveTextContent(
        mensaje.replace('numero', 'número'),
      )
      expect(envios(fetchMock)).toHaveLength(0)
    },
  )
})
