import { useEffect, useMemo, useState } from 'react'
import {
  obtenerDetalleComisionesBarbero,
  type BarberoNomina,
  type ComisionItem,
} from '@/lib/nominaApi'

interface DetalleComisionesBarberoProps {
  barbero: BarberoNomina
  comisionesIniciales?: ComisionItem[]
  onClose: () => void
}

export function DetalleComisionesBarbero({
  barbero,
  comisionesIniciales,
  onClose,
}: DetalleComisionesBarberoProps) {
  const [comisiones, setComisiones] = useState<ComisionItem[]>(
    comisionesIniciales ?? [],
  )
  const [fechaDesde, setFechaDesde] = useState<string>('')
  const [fechaHasta, setFechaHasta] = useState<string>('')
  const [cargando, setCargando] = useState(!comisionesIniciales)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (comisionesIniciales) return
    let activo = true

    void obtenerDetalleComisionesBarbero(
      barbero.id,
      fechaDesde || undefined,
      fechaHasta || undefined,
    )
      .then((items) => {
        if (!activo) return
        setComisiones(items)
        setError(null)
      })
      .catch((err: unknown) => {
        if (!activo) return
        setError(err instanceof Error ? err.message : 'Error al cargar comisiones')
      })
      .finally(() => {
        if (activo) setCargando(false)
      })

    return () => {
      activo = false
    }
  }, [barbero.id, fechaDesde, fechaHasta, comisionesIniciales])

  const comisionesFiltradas = useMemo(() => {
    return comisiones.filter((item) => {
      if (fechaDesde && item.fecha < fechaDesde) return false
      if (fechaHasta && item.fecha > fechaHasta) return false
      return true
    })
  }, [comisiones, fechaDesde, fechaHasta])

  const totalComisiones = useMemo(
    () => comisionesFiltradas.reduce((acc, item) => acc + item.monto, 0),
    [comisionesFiltradas],
  )

  return (
    <section
      aria-label={`Detalle de comisiones de ${barbero.nombre}`}
      className="space-y-4 rounded-2xl border border-app-fg/15 bg-app p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-lg font-bold text-app-fg">
            Detalle de comisiones — {barbero.nombre}
          </h3>
          <p className="text-xs text-app-fg/65">
            Saldo pendiente registrado: $
            {barbero.saldoPendiente.toLocaleString('es-CO')}
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-xl border border-app-fg/15 px-3 py-1.5 text-xs font-medium text-app-fg/80 hover:bg-app-fg/5"
        >
          Cerrar detalle
        </button>
      </div>

      <div className="flex flex-wrap items-end gap-4">
        <div>
          <label htmlFor="filtro-fecha-desde" className="block text-xs font-medium">
            Desde
          </label>
          <input
            id="filtro-fecha-desde"
            type="date"
            value={fechaDesde}
            onChange={(e) => setFechaDesde(e.target.value)}
            className="mt-1 rounded-xl border border-app-fg/20 bg-app px-3 py-1.5 text-sm text-app-fg"
          />
        </div>
        <div>
          <label htmlFor="filtro-fecha-hasta" className="block text-xs font-medium">
            Hasta
          </label>
          <input
            id="filtro-fecha-hasta"
            type="date"
            value={fechaHasta}
            onChange={(e) => setFechaHasta(e.target.value)}
            className="mt-1 rounded-xl border border-app-fg/20 bg-app px-3 py-1.5 text-sm text-app-fg"
          />
        </div>
        {(fechaDesde || fechaHasta) && (
          <button
            type="button"
            onClick={() => {
              setFechaDesde('')
              setFechaHasta('')
            }}
            className="rounded-xl border border-app-fg/15 px-3 py-1.5 text-xs font-medium text-app-fg/75 hover:bg-app-fg/5"
          >
            Limpiar fechas
          </button>
        )}
      </div>

      {cargando && <p className="text-sm text-app-fg/70">Cargando comisiones...</p>}

      {error && (
        <p role="alert" className="text-sm text-rose-700 dark:text-rose-300">
          {error}
        </p>
      )}

      {!cargando && !error && (
        <>
          <div className="overflow-x-auto rounded-2xl border border-app-fg/10">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-app-fg/10 bg-app-fg/5">
                <tr>
                  <th className="px-4 py-3 font-semibold">Fecha</th>
                  <th className="px-4 py-3 font-semibold">Servicio</th>
                  <th className="px-4 py-3 font-semibold">Cliente</th>
                  <th className="px-4 py-3 font-semibold">Base</th>
                  <th className="px-4 py-3 font-semibold">Porcentaje</th>
                  <th className="px-4 py-3 font-semibold">Monto</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-app-fg/10">
                {comisionesFiltradas.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-6 text-center text-app-fg/65">
                      No hay comisiones para el rango seleccionado.
                    </td>
                  </tr>
                ) : (
                  comisionesFiltradas.map((item) => (
                    <tr key={item.id}>
                      <td className="px-4 py-3">{item.fecha}</td>
                      <td className="px-4 py-3">{item.servicio}</td>
                      <td className="px-4 py-3">{item.cliente}</td>
                      <td className="px-4 py-3">
                        ${item.base.toLocaleString('es-CO')}
                      </td>
                      <td className="px-4 py-3">{item.porcentaje}%</td>
                      <td className="px-4 py-3 font-semibold">
                        ${item.monto.toLocaleString('es-CO')}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-end gap-2 rounded-xl bg-app-fg/5 px-4 py-3 text-sm font-bold">
            <span>Total comisiones:</span>
            <span>${totalComisiones.toLocaleString('es-CO')}</span>
          </div>
        </>
      )}
    </section>
  )
}
