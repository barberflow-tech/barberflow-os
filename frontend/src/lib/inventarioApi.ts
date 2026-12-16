import { useAuthStore } from '@/stores/useAuthStore'
import { MENSAJE_SIN_CONEXION } from './mensajes'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'
const API = `${API_URL}/api/v1`
const NO_DISPONIBLE = 'El inventario aún no está disponible.'

export interface ProductoInventario {
  id: number | string
  nombre: string
  unidad: string
  cantidad: number
}

export interface AsignacionInsumoServicio {
  id: number | string
  servicioId: number | string
  servicioNombre: string
  productoId: number | string
  productoNombre: string
  cantidadPorServicio: number
}

async function solicitar(
  ruta: string,
  mensajeErrorPorDefecto: string,
  init: RequestInit = {},
  mensajeConflicto?: string,
): Promise<Response> {
  const token = useAuthStore.getState().accessToken
  let respuesta: Response

  try {
    respuesta = await fetch(`${API}${ruta}`, {
      ...init,
      headers: {
        ...(init.body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    })
  } catch {
    throw new Error(MENSAJE_SIN_CONEXION)
  }

  if (respuesta.status === 401) {
    throw new Error('Tu sesión expiró. Inicia sesión de nuevo.')
  }
  if (respuesta.status === 403) {
    throw new Error('Solo el administrador puede gestionar el inventario.')
  }
  if (respuesta.status === 404) {
    throw new Error(NO_DISPONIBLE)
  }
  if (respuesta.status === 409 && mensajeConflicto) {
    throw new Error(mensajeConflicto)
  }
  if (!respuesta.ok) {
    throw new Error(mensajeErrorPorDefecto)
  }

  return respuesta
}

export async function listarProductosInventario(): Promise<ProductoInventario[]> {
  const respuesta = await solicitar(
    '/inventory/products',
    'No se pudieron cargar los productos del inventario.',
  )
  const datos = (await respuesta.json()) as {
    id: number | string
    name: string
    unit?: string
    stock?: number | string
    quantity?: number | string
  }[]

  return datos.map((item) => ({
    id: item.id,
    nombre: item.name,
    unidad: item.unit ?? 'und',
    cantidad: Number(item.stock ?? item.quantity ?? 0),
  }))
}

export async function crearProductoInventario(entrada: {
  nombre: string
  unidad: string
  cantidad: number
}): Promise<ProductoInventario> {
  const respuesta = await solicitar(
    '/inventory/products',
    'No se pudo crear el producto.',
    {
      method: 'POST',
      body: JSON.stringify({
        name: entrada.nombre,
        unit: entrada.unidad,
        stock: entrada.cantidad,
      }),
    },
    'Ya existe un producto con ese nombre.',
  )
  const item = (await respuesta.json()) as {
    id: number | string
    name: string
    unit: string
    stock: number | string
  }

  return {
    id: item.id,
    nombre: item.name,
    unidad: item.unit,
    cantidad: Number(item.stock),
  }
}

export async function actualizarCantidadProducto(
  productoId: number | string,
  cantidad: number,
): Promise<ProductoInventario> {
  const respuesta = await solicitar(
    `/inventory/products/${productoId}`,
    'No se pudo actualizar la cantidad del producto.',
    {
      method: 'PATCH',
      body: JSON.stringify({ stock: cantidad, quantity: cantidad }),
    },
  )
  const item = (await respuesta.json()) as {
    id: number | string
    name: string
    unit?: string
    stock?: number | string
    quantity?: number | string
  }

  return {
    id: item.id,
    nombre: item.name,
    unidad: item.unit ?? 'und',
    cantidad: Number(item.stock ?? item.quantity ?? cantidad),
  }
}

export async function listarAsignacionesInsumos(): Promise<AsignacionInsumoServicio[]> {
  const respuesta = await solicitar(
    '/inventory/service-supplies',
    'No se pudieron cargar las asignaciones de insumos.',
  )
  const datos = (await respuesta.json()) as {
    id: number | string
    service_id: number | string
    service_name?: string
    product_id: number | string
    product_name?: string
    quantity: number | string
  }[]

  return datos.map((a) => ({
    id: a.id,
    servicioId: a.service_id,
    servicioNombre: a.service_name ?? `Servicio #${a.service_id}`,
    productoId: a.product_id,
    productoNombre: a.product_name ?? `Producto #${a.product_id}`,
    cantidadPorServicio: Number(a.quantity),
  }))
}

export async function asignarInsumoAServicio(entrada: {
  servicioId: number | string
  productoId: number | string
  cantidadPorServicio: number
}): Promise<AsignacionInsumoServicio> {
  const respuesta = await solicitar(
    '/inventory/service-supplies',
    'No se pudo asignar el insumo al servicio.',
    {
      method: 'POST',
      body: JSON.stringify({
        service_id: entrada.servicioId,
        product_id: entrada.productoId,
        quantity: entrada.cantidadPorServicio,
      }),
    },
  )
  const a = (await respuesta.json()) as {
    id: number | string
    service_id: number | string
    service_name?: string
    product_id: number | string
    product_name?: string
    quantity: number | string
  }

  return {
    id: a.id,
    servicioId: a.service_id,
    servicioNombre: a.service_name ?? `Servicio #${a.service_id}`,
    productoId: a.product_id,
    productoNombre: a.product_name ?? `Producto #${a.product_id}`,
    cantidadPorServicio: Number(a.quantity),
  }
}
