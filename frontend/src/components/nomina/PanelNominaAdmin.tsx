import { useEffect, useState } from 'react'
import { formatearPrecio } from '@/components/booking/wizard/formato'
import {
  guardarPorcentaje,
  listarNomina,
  type BarberoNomina,
  type Rango,
} from '@/lib/nominaApi'
import { DetalleComisionesBarbero } from './DetalleComisionesBarbero'

const COLUMNAS = [
  'Barbero',
  'Porcentaje (%)',
  'Saldo pendiente',
  'Total del periodo',
  'Servicios',
  'Detalle',
]
const campo =
  'rounded-xl border border-app-fg/20 bg-app px-3 py-1.5 text-sm text-app-fg'

function FilaBarbero({
  barbero,
  onGuardado,
  onError,
  onDetalle,
}: {
  barbero: BarberoNomina
  onGuardado: (porcentaje: number) => void
  onError: (mensaje: string) => void
  onDetalle: () => void
}) {
  const [valor, setValor] = useState(String(barbero.porcentaje))
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    const porcentaje = Number(valor)
    // Number('') es 0: un campo vacío no debe guardarse como 0 %.
    if (!/^\d{1,3}(\.\d{1,2})?$/.test(valor.trim()) || porcentaje > 100) {
      onError('El porcentaje debe estar entre 0 y 100, con máximo dos decimales.')
      return
    }
    setGuardando(true)
    try {
      onGuardado(await guardarPorcentaje(barbero.id, porcentaje))
    } catch (e) {
      onError(e instanceof Error ? e.message : 'No se pudo guardar el porcentaje.')
    } finally {
      setGuardando(false)
    }
  }

  return (
    <tr>
      <td className="px-4 py-3 font-medium">{barbero.nombre}</td>
      <td className="px-4 py-3">
        <div className="flex items-center gap-2">
          <input
            type="number"
            min={0}
            max={100}
            step="0.01"
            aria-label={`Porcentaje de ${barbero.nombre}`}
            value={valor}
            onChange={(e) => setValor(e.target.value)}
            className={`${campo} w-24`}
          />
          <button
            type="button"
            aria-label={`Guardar porcentaje de ${barbero.nombre}`}
            disabled={guardando}
            onClick={() => void guardar()}
            className="rounded-xl bg-brand px-3 py-1.5 text-xs font-bold text-brand-fg disabled:opacity-50"
          >
            {guardando ? 'Guardando…' : 'Guardar'}
          </button>
        </div>
      </td>
      <td className="px-4 py-3 font-semibold">
        {formatearPrecio(barbero.saldoPendiente)}
      </td>
      <td className="px-4 py-3">{formatearPrecio(barbero.totalPeriodo)}</td>
      <td className="px-4 py-3">{barbero.servicios}</td>
      <td className="px-4 py-3">
        <button
          type="button"
          aria-label={`Ver detalle de ${barbero.nombre}`}
          onClick={onDetalle}
          className="rounded-xl border border-app-fg/20 px-3 py-1.5 text-xs font-semibold hover:bg-app-fg/5"
        >
          Ver detalle
        </button>
      </td>
    </tr>
  )
}

export function PanelNominaAdmin() {
  const [rango, setRango] = useState<Rango>({ desde: '', hasta: '' })
  const [barberos, setBarberos] = useState<BarberoNomina[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [mensaje, setMensaje] = useState<string | null>(null)
  const [detalleId, setDetalleId] = useState<number | null>(null)

  useEffect(() => {
    let vigente = true
    listarNomina(rango)
      .then((lista) => {
        if (!vigente) return
        setBarberos(lista)
        setError(null)
      })
      .catch((e: unknown) => {
        if (!vigente) return
        setBarberos(null)
        setError(e instanceof Error ? e.message : 'No se pudo cargar la nómina.')
      })
    return () => {
      vigente = false
    }
  }, [rango])

  const detalle = barberos?.find((b) => b.id === detalleId)

  return (
    <section aria-label="Nómina" className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold tracking-tight text-app-fg">Nómina</h2>
        <p className="text-sm text-app-fg/65">
          Cambiar el porcentaje de comisión solo afecta pagos futuros.
        </p>
      </div>

      <div className="flex flex-wrap items-end gap-4">
        {(['desde', 'hasta'] as const).map((extremo) => (
          <label key={extremo} className="text-xs font-medium capitalize">
            {extremo}
            <input
              type="date"
              value={rango[extremo]}
              onChange={(e) => setRango({ ...rango, [extremo]: e.target.value })}
              className={`${campo} mt-1 block`}
            />
          </label>
        ))}
      </div>

      {mensaje && (
        <p role="status" className="text-sm font-medium text-emerald-700">
          {mensaje}
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-rose-700 dark:text-rose-300">
          {error}
        </p>
      )}
      {!error && !barberos && <p className="text-sm text-app-fg/65">Cargando…</p>}
      {barberos?.length === 0 && (
        <p className="text-sm text-app-fg/65">No hay barberos registrados.</p>
      )}

      {!!barberos?.length && (
        <div className="overflow-x-auto rounded-2xl border border-app-fg/10">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-app-fg/10 bg-app-fg/5">
              <tr>
                {COLUMNAS.map((columna) => (
                  <th key={columna} className="px-4 py-3 font-semibold">
                    {columna}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-app-fg/10">
              {barberos.map((barbero) => (
                <FilaBarbero
                  key={barbero.id}
                  barbero={barbero}
                  onDetalle={() => setDetalleId(barbero.id)}
                  onError={(texto) => {
                    setMensaje(null)
                    setError(texto)
                  }}
                  onGuardado={(porcentaje) => {
                    setError(null)
                    setMensaje(
                      `Porcentaje de ${barbero.nombre} actualizado a ${porcentaje} %.`,
                    )
                  }}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}

      {detalle && (
        <DetalleComisionesBarbero
          key={`${detalle.id}-${rango.desde}-${rango.hasta}`}
          barberoId={detalle.id}
          nombre={detalle.nombre}
          rango={rango}
          onCerrar={() => setDetalleId(null)}
        />
      )}
    </section>
  )
}
