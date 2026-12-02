import { useEffect, useState } from 'react'
import { formatearPrecio } from '@/components/booking/wizard/formato'
import { listarComisiones, type Comision, type Rango } from '@/lib/nominaApi'

const dia = new Intl.DateTimeFormat('es-CO', {
  timeZone: 'America/Bogota',
  day: 'numeric',
  month: 'short',
  year: 'numeric',
})

/** Acepta «AAAA-MM-DD» o fecha y hora ISO, sin correr el día por la zona. */
const formatearFecha = (valor: string) =>
  dia.format(new Date(valor.length === 10 ? `${valor}T12:00:00-05:00` : valor))

const COLUMNAS = ['Fecha', 'Servicio', 'Cliente', 'Base', 'Porcentaje', 'Comisión']

/** Comisiones de un barbero en el rango elegido. Se monta de nuevo al cambiarlo. */
export function DetalleComisionesBarbero({
  barberoId,
  nombre,
  rango,
  onCerrar,
}: {
  barberoId: number
  nombre: string
  rango: Rango
  onCerrar: () => void
}) {
  const [comisiones, setComisiones] = useState<Comision[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let vigente = true
    listarComisiones(barberoId, rango)
      .then((lista) => {
        if (vigente) setComisiones(lista)
      })
      .catch((e: unknown) => {
        if (vigente) setError(e instanceof Error ? e.message : 'Error al cargar.')
      })
    return () => {
      vigente = false
    }
  }, [barberoId, rango])

  const total = comisiones?.reduce((suma, c) => suma + c.monto, 0) ?? 0

  return (
    <section
      aria-label={`Comisiones de ${nombre}`}
      className="space-y-4 rounded-2xl border border-app-fg/15 p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-lg font-bold">Comisiones de {nombre}</h3>
        <button
          type="button"
          onClick={onCerrar}
          className="rounded-xl border border-app-fg/15 px-3 py-1.5 text-xs font-medium hover:bg-app-fg/5"
        >
          Cerrar detalle
        </button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-rose-700 dark:text-rose-300">
          {error}
        </p>
      )}
      {!error && !comisiones && <p className="text-sm text-app-fg/65">Cargando…</p>}
      {comisiones?.length === 0 && (
        <p className="text-sm text-app-fg/65">No hay comisiones en este rango.</p>
      )}
      {!!comisiones?.length && (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-app-fg/10">
                <tr>
                  {COLUMNAS.map((columna) => (
                    <th key={columna} className="px-3 py-2 font-semibold">
                      {columna}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-app-fg/10">
                {comisiones.map((c) => (
                  <tr key={c.id}>
                    <td className="px-3 py-2">{formatearFecha(c.fecha)}</td>
                    <td className="px-3 py-2">{c.servicio}</td>
                    <td className="px-3 py-2">{c.cliente}</td>
                    <td className="px-3 py-2">{formatearPrecio(c.base)}</td>
                    <td className="px-3 py-2">{c.porcentaje} %</td>
                    <td className="px-3 py-2 font-semibold">
                      {formatearPrecio(c.monto)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-right text-sm font-bold">
            Total: <span>{formatearPrecio(total)}</span>
          </p>
        </>
      )}
    </section>
  )
}
