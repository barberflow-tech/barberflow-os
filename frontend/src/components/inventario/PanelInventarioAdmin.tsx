import { useCallback, useEffect, useState } from 'react'
import { listarServiciosApi, type ServicioApi } from '@/lib/catalogoApi'
import {
  actualizarCantidadProducto,
  asignarInsumoAServicio,
  crearProductoInventario,
  listarAsignacionesInsumos,
  listarProductosInventario,
  type AsignacionInsumoServicio,
  type ProductoInventario,
} from '@/lib/inventarioApi'

export function PanelInventarioAdmin() {
  const [productos, setProductos] = useState<ProductoInventario[]>([])
  const [servicios, setServicios] = useState<ServicioApi[]>([])
  const [asignaciones, setAsignaciones] = useState<AsignacionInsumoServicio[]>([])
  const [cantidadesEditadas, setCantidadesEditadas] = useState<Record<string, string>>(
    {},
  )
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [mensaje, setMensaje] = useState<string | null>(null)

  const [nuevoNombre, setNuevoNombre] = useState('')
  const [nuevaUnidad, setNuevaUnidad] = useState('und')
  const [nuevasExistencias, setNuevasExistencias] = useState('0')
  const [creandoProducto, setCreandoProducto] = useState(false)

  const [servicioSeleccionado, setServicioSeleccionado] = useState('')
  const [productoSeleccionado, setProductoSeleccionado] = useState('')
  const [cantidadInsumo, setCantidadInsumo] = useState('1')
  const [guardandoAsignacion, setGuardandoAsignacion] = useState(false)

  const cargarDatos = useCallback(async () => {
    setCargando(true)
    setError(null)
    try {
      const [listaProductos, listaServicios, listaAsignaciones] = await Promise.all([
        listarProductosInventario(),
        listarServiciosApi({ incluirInactivos: true }).catch(() => []),
        listarAsignacionesInsumos().catch(() => []),
      ])

      setProductos(listaProductos)
      setServicios(listaServicios)
      setAsignaciones(listaAsignaciones)

      const iniciales: Record<string, string> = {}
      for (const p of listaProductos) {
        iniciales[String(p.id)] = String(p.cantidad)
      }
      setCantidadesEditadas(iniciales)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo cargar el inventario.')
    } finally {
      setCargando(false)
    }
  }, [])

  useEffect(() => {
    let cancelado = false

    async function inicializar() {
      setCargando(true)
      setError(null)
      try {
        const [listaProductos, listaServicios, listaAsignaciones] = await Promise.all([
          listarProductosInventario(),
          listarServiciosApi({ incluirInactivos: true }).catch(() => []),
          listarAsignacionesInsumos().catch(() => []),
        ])

        if (cancelado) return

        setProductos(listaProductos)
        setServicios(listaServicios)
        setAsignaciones(listaAsignaciones)

        const iniciales: Record<string, string> = {}
        for (const p of listaProductos) {
          iniciales[String(p.id)] = String(p.cantidad)
        }
        setCantidadesEditadas(iniciales)
      } catch (e) {
        if (cancelado) return
        setError(e instanceof Error ? e.message : 'No se pudo cargar el inventario.')
      } finally {
        if (!cancelado) setCargando(false)
      }
    }

    void inicializar()
    return () => {
      cancelado = true
    }
  }, [])

  async function manejarCrearProducto(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setMensaje(null)

    const nombre = nuevoNombre.trim()
    if (!nombre) {
      setError('Escribe el nombre del producto.')
      return
    }
    if (!/^\d+$/.test(nuevasExistencias)) {
      setError('Las existencias deben ser un número entero de 0 en adelante.')
      return
    }

    setCreandoProducto(true)
    try {
      const creado = await crearProductoInventario({
        nombre,
        unidad: nuevaUnidad.trim() || 'und',
        cantidad: Number(nuevasExistencias),
      })
      setProductos((prev) =>
        [...prev, creado].sort((a, b) => a.nombre.localeCompare(b.nombre, 'es')),
      )
      setCantidadesEditadas((prev) => ({
        ...prev,
        [String(creado.id)]: String(creado.cantidad),
      }))
      setNuevoNombre('')
      setNuevaUnidad('und')
      setNuevasExistencias('0')
      setMensaje(`Producto ${creado.nombre} creado.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No se pudo crear el producto.')
    } finally {
      setCreandoProducto(false)
    }
  }

  async function manejarGuardarCantidad(producto: ProductoInventario) {
    setError(null)
    setMensaje(null)
    const clave = String(producto.id)
    const nuevaCantidad = Number(cantidadesEditadas[clave] ?? producto.cantidad)

    if (Number.isNaN(nuevaCantidad) || nuevaCantidad < 0) {
      setError('Ingresa una cantidad válida igual o mayor a 0.')
      return
    }

    try {
      const actualizado = await actualizarCantidadProducto(producto.id, nuevaCantidad)
      setProductos((prev) =>
        prev.map((item) =>
          String(item.id) === clave
            ? { ...item, cantidad: actualizado.cantidad }
            : item,
        ),
      )
      setCantidadesEditadas((prev) => ({
        ...prev,
        [clave]: String(actualizado.cantidad),
      }))
      setMensaje(`Cantidad actualizada para ${producto.nombre}.`)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo actualizar la cantidad.')
    }
  }

  async function manejarAsignarInsumo(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setMensaje(null)

    const cantidad = Number(cantidadInsumo)
    if (!servicioSeleccionado || !productoSeleccionado) {
      setError('Selecciona un servicio y un producto.')
      return
    }
    if (Number.isNaN(cantidad) || cantidad <= 0) {
      setError('La cantidad por servicio debe ser mayor a 0.')
      return
    }

    setGuardandoAsignacion(true)
    try {
      const creada = await asignarInsumoAServicio({
        servicioId: servicioSeleccionado,
        productoId: productoSeleccionado,
        cantidadPorServicio: cantidad,
      })

      const nombreServ =
        servicios.find((s) => String(s.id) === String(servicioSeleccionado))?.name ??
        creada.servicioNombre
      const nombreProd =
        productos.find((p) => String(p.id) === String(productoSeleccionado))?.nombre ??
        creada.productoNombre

      setAsignaciones((prev) => [
        ...prev,
        {
          ...creada,
          servicioNombre: nombreServ,
          productoNombre: nombreProd,
        },
      ])
      setCantidadInsumo('1')
      setMensaje('Insumo asignado al servicio.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No se pudo asignar el insumo.')
    } finally {
      setGuardandoAsignacion(false)
    }
  }

  return (
    <section className="space-y-8 p-6">
      <header>
        <h1 className="text-2xl font-bold">Inventario del administrador</h1>
        <p className="text-sm text-neutral-600">
          Consulta existencias, ajusta cantidades y asigna insumos a servicios.
        </p>
      </header>

      {error && (
        <div
          role="alert"
          className="rounded border border-red-300 bg-red-50 p-3 text-red-800"
        >
          {error}
        </div>
      )}

      {mensaje && (
        <div
          role="status"
          className="rounded border border-emerald-300 bg-emerald-50 p-3 text-emerald-800"
        >
          {mensaje}
        </div>
      )}

      {cargando ? (
        <p>Cargando inventario...</p>
      ) : (
        <>
          <div className="space-y-4 rounded border p-4">
            <h2 className="text-lg font-semibold">Nuevo producto</h2>
            <form
              noValidate
              onSubmit={(e) => void manejarCrearProducto(e)}
              className="flex flex-wrap gap-3"
            >
              <div>
                <label
                  htmlFor="input-nombre-producto"
                  className="block text-sm font-medium"
                >
                  Nombre del producto
                </label>
                <input
                  id="input-nombre-producto"
                  type="text"
                  maxLength={150}
                  value={nuevoNombre}
                  onChange={(e) => setNuevoNombre(e.target.value)}
                  placeholder="Ej. Cera fijadora"
                  className="rounded border px-3 py-2"
                />
              </div>

              <div>
                <label
                  htmlFor="input-unidad-producto"
                  className="block text-sm font-medium"
                >
                  Unidad
                </label>
                <input
                  id="input-unidad-producto"
                  type="text"
                  maxLength={20}
                  value={nuevaUnidad}
                  onChange={(e) => setNuevaUnidad(e.target.value)}
                  className="w-24 rounded border px-3 py-2"
                />
              </div>

              <div>
                <label
                  htmlFor="input-existencias-producto"
                  className="block text-sm font-medium"
                >
                  Existencias iniciales
                </label>
                <input
                  id="input-existencias-producto"
                  type="number"
                  min={0}
                  step={1}
                  value={nuevasExistencias}
                  onChange={(e) => setNuevasExistencias(e.target.value)}
                  className="w-32 rounded border px-3 py-2"
                />
              </div>

              <div className="flex items-end">
                <button
                  type="submit"
                  disabled={creandoProducto}
                  className="rounded bg-black px-4 py-2 text-sm text-white disabled:opacity-50"
                >
                  Crear producto
                </button>
              </div>
            </form>
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold">Lista de productos</h2>
              <button
                type="button"
                onClick={() => void cargarDatos()}
                className="rounded border px-3 py-1 text-sm"
              >
                Actualizar
              </button>
            </div>
            {productos.length === 0 ? (
              <p>No hay productos registrados en el inventario.</p>
            ) : (
              <ul className="divide-y rounded border">
                {productos.map((producto) => {
                  const clave = String(producto.id)
                  return (
                    <li
                      key={clave}
                      className="flex flex-wrap items-center justify-between gap-4 p-4"
                    >
                      <div>
                        <p className="font-medium">{producto.nombre}</p>
                        <p className="text-sm text-neutral-600">
                          Existencia actual:{' '}
                          <span data-testid={`cantidad-${clave}`}>
                            {producto.cantidad}
                          </span>{' '}
                          {producto.unidad}
                        </p>
                      </div>

                      <div className="flex items-center gap-2">
                        <label htmlFor={`input-cantidad-${clave}`} className="sr-only">
                          Cantidad de {producto.nombre}
                        </label>
                        <input
                          id={`input-cantidad-${clave}`}
                          aria-label={`Cantidad de ${producto.nombre}`}
                          type="number"
                          min={0}
                          value={cantidadesEditadas[clave] ?? ''}
                          onChange={(e) =>
                            setCantidadesEditadas((prev) => ({
                              ...prev,
                              [clave]: e.target.value,
                            }))
                          }
                          className="w-24 rounded border px-2 py-1"
                        />
                        <button
                          type="button"
                          onClick={() => void manejarGuardarCantidad(producto)}
                          className="rounded bg-black px-3 py-1.5 text-sm text-white"
                        >
                          Guardar
                        </button>
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>

          <div className="space-y-4 rounded border p-4">
            <h2 className="text-lg font-semibold">Asignar insumo a servicio</h2>
            <form
              onSubmit={(e) => void manejarAsignarInsumo(e)}
              className="flex flex-wrap gap-3"
            >
              <div>
                <label htmlFor="select-servicio" className="block text-sm font-medium">
                  Servicio
                </label>
                <select
                  id="select-servicio"
                  value={servicioSeleccionado}
                  onChange={(e) => setServicioSeleccionado(e.target.value)}
                  className="rounded border px-3 py-2"
                >
                  <option value="">Selecciona un servicio</option>
                  {servicios.map((s) => (
                    <option key={s.id} value={String(s.id)}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label htmlFor="select-producto" className="block text-sm font-medium">
                  Producto / Insumo
                </label>
                <select
                  id="select-producto"
                  value={productoSeleccionado}
                  onChange={(e) => setProductoSeleccionado(e.target.value)}
                  className="rounded border px-3 py-2"
                >
                  <option value="">Selecciona un producto</option>
                  {productos.map((p) => (
                    <option key={p.id} value={String(p.id)}>
                      {p.nombre}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="input-cantidad-insumo"
                  className="block text-sm font-medium"
                >
                  Unidades por servicio
                </label>
                <input
                  id="input-cantidad-insumo"
                  type="number"
                  min={1}
                  value={cantidadInsumo}
                  onChange={(e) => setCantidadInsumo(e.target.value)}
                  className="w-28 rounded border px-3 py-2"
                />
              </div>

              <div className="flex items-end">
                <button
                  type="submit"
                  disabled={guardandoAsignacion}
                  className="rounded bg-black px-4 py-2 text-sm text-white disabled:opacity-50"
                >
                  Asignar insumo
                </button>
              </div>
            </form>

            {asignaciones.length > 0 && (
              <ul className="divide-y border-t pt-2 text-sm">
                {asignaciones.map((a) => (
                  <li key={String(a.id)} className="py-2">
                    {a.servicioNombre}: {a.cantidadPorServicio} × {a.productoNombre}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </section>
  )
}
