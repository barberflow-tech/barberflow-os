import { useEffect, useState } from 'react'
import {
  actualizarPorcentajeBarbero,
  obtenerNominaBarberos,
  type BarberoNomina,
  type ComisionItem,
} from '@/lib/nominaApi'
import { DetalleComisionesBarbero } from './DetalleComisionesBarbero'

interface PanelNominaAdminProps {
  barberosIniciales?: BarberoNomina[]
  comisionesPorBarbero?: Record<string, ComisionItem[]>
}

export function PanelNominaAdmin({
  barberosIniciales,
  comisionesPorBarbero,
}: PanelNominaAdminProps) {
  const [barberos, setBarberos] = useState<BarberoNomina[]>(barberosIniciales ?? [])
  const [borradores, setBorradores] = useState<Record<string, string>>(() => {
    const map: Record<string, string> = {}
    for (const b of barberosIniciales ?? []) {
      map[b.id] = String(b.porcentajeComision)
    }
    return map
  })
  const [guardandoId, setGuardandoId] = useState<string | null>(null)
  const [mensajeEstado, setMensajeEstado] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [cargando, setCargando] = useState(!barberosIniciales)
  const [barberoSeleccionadoId, setBarberoSeleccionadoId] = useState<string | null>(
    null,
  )

  useEffect(() => {
    if (barberosIniciales) return
    let activo = true

    void obtenerNominaBarberos()
      .then((lista) => {
        if (!activo) return
        setBarberos(lista)
        const nextBorradores: Record<string, string> = {}
        for (const b of lista) {
          nextBorradores[b.id] = String(b.porcentajeComision)
        }
        setBorradores(nextBorradores)
        setError(null)
      })
      .catch((err: unknown) => {
        if (!activo) return
        setError(err instanceof Error ? err.message : 'Error al cargar nómina')
      })
      .finally(() => {
        if (activo) setCargando(false)
      })

    return () => {
      activo = false
    }
  }, [barberosIniciales])

  async function guardarPorcentaje(barbero: BarberoNomina) {
    const rawValor = borradores[barbero.id] ?? String(barbero.porcentajeComision)
    const parsed = Number(rawValor)
    if (Number.isNaN(parsed) || parsed < 0 || parsed > 100) {
      setError('El porcentaje de comisión debe estar entre 0 y 100.')
      return
    }

    setError(null)
    setGuardandoId(barbero.id)
    try {
      let actualizado: BarberoNomina
      if (barberosIniciales) {
        actualizado = { ...barbero, porcentajeComision: parsed }
      } else {
        actualizado = await actualizarPorcentajeBarbero(barbero.id, parsed)
      }

      setBarberos((prev) =>
        prev.map((item) =>
          item.id === barbero.id
            ? { ...item, ...actualizado, porcentajeComision: parsed }
            : item,
        ),
      )
      setBorradores((prev) => ({ ...prev, [barbero.id]: String(parsed) }))
      setMensajeEstado(
        `Porcentaje de ${barbero.nombre} actualizado a ${parsed} %. Este cambio solo afecta pagos futuros.`,
      )
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'No se pudo guardar el porcentaje')
    } finally {
      setGuardandoId(null)
    }
  }

  const barberoSeleccionado =
    barberos.find((b) => b.id === barberoSeleccionadoId) ?? null

  return (
    <section aria-label="Nómina" className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold tracking-tight text-app-fg">Nómina</h2>
        <p className="text-sm text-app-fg/65">
          Gestiona el porcentaje de comisión de cada barbero, consulta su saldo
          pendiente y revisa el detalle de comisiones.
        </p>
      </div>

      <p
        role="note"
        className="rounded-xl border border-amber-500/35 bg-amber-500/10 px-4 py-3 text-xs font-medium text-amber-900 dark:text-amber-200"
      >
        Aviso: editar el porcentaje de comisión solo afecta pagos futuros.
      </p>

      {mensajeEstado && (
        <p
          role="status"
          className="rounded-xl border border-emerald-500/35 bg-emerald-500/10 px-4 py-3 text-sm font-medium text-emerald-800 dark:text-emerald-200"
        >
          {mensajeEstado}
        </p>
      )}

      {cargando && (
        <p className="rounded-2xl border border-app-fg/10 p-6 text-sm text-app-fg/70">
          Cargando nómina...
        </p>
      )}

      {error && (
        <p
          role="alert"
          className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-700 dark:text-rose-300"
        >
          {error}
        </p>
      )}

      {!cargando && (
        <div className="overflow-x-auto rounded-2xl border border-app-fg/10">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-app-fg/10 bg-app-fg/5">
              <tr>
                <th className="px-4 py-3 font-semibold">Barbero</th>
                <th className="px-4 py-3 font-semibold">Porcentaje (%)</th>
                <th className="px-4 py-3 font-semibold">Saldo pendiente</th>
                <th className="px-4 py-3 font-semibold">Total del período</th>
                <th className="px-4 py-3 font-semibold">Servicios</th>
                <th className="px-4 py-3 font-semibold">Detalle</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-app-fg/10">
              {barberos.map((barbero) => {
                const inputId = `porcentaje-${barbero.id}`
                return (
                  <tr key={barbero.id}>
                    <td className="px-4 py-3 font-medium">{barbero.nombre}</td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <label htmlFor={inputId} className="sr-only">
                          Porcentaje de {barbero.nombre}
                        </label>
                        <input
                          id={inputId}
                          type="number"
                          min={0}
                          max={100}
                          value={borradores[barbero.id] ?? barbero.porcentajeComision}
                          onChange={(e) =>
                            setBorradores((prev) => ({
                              ...prev,
                              [barbero.id]: e.target.value,
                            }))
                          }
                          className="w-20 rounded-xl border border-app-fg/20 bg-app px-2.5 py-1 text-sm text-app-fg"
                        />
                        <button
                          type="button"
                          disabled={guardandoId === barbero.id}
                          onClick={() => void guardarPorcentaje(barbero)}
                          className="rounded-xl bg-brand px-3 py-1.5 text-xs font-bold text-brand-fg disabled:opacity-50"
                        >
                          {guardandoId === barbero.id ? 'Guardando...' : 'Guardar'}
                        </button>
                      </div>
                    </td>
                    <td className="px-4 py-3 font-semibold">
                      ${barbero.saldoPendiente.toLocaleString('es-CO')}
                    </td>
                    <td className="px-4 py-3">
                      ${barbero.totalPeriodo.toLocaleString('es-CO')}
                    </td>
                    <td className="px-4 py-3">{barbero.numeroServicios}</td>
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => setBarberoSeleccionadoId(barbero.id)}
                        className="rounded-xl border border-app-fg/20 px-3 py-1.5 text-xs font-semibold text-app-fg hover:bg-app-fg/5"
                      >
                        Ver detalle
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {barberoSeleccionado && (
        <DetalleComisionesBarbero
          barbero={barberoSeleccionado}
          comisionesIniciales={comisionesPorBarbero?.[barberoSeleccionado.id]}
          onClose={() => setBarberoSeleccionadoId(null)}
        />
      )}
    </section>
  )
}
