import { useEffect, useState } from 'react'
import { ErrorCarga } from '@/components/barbero/ErrorCarga'
import { PaginaBarbero } from '@/components/barbero/PaginaBarbero'
import { panel, rotulo } from '@/components/barbero/estilos'
import { botonSecundario, campo, titulo } from '@/components/booking/wizard/estilos'
import { formatearPrecio } from '@/components/booking/wizard/formato'
import { diaCorto, diaDe, diaIso } from '@/lib/fechas'
import { obtenerMiSaldo, type Saldo } from '@/lib/saldoApi'

const sumar = (montos: { amount: number }[]) =>
  montos.reduce((total, c) => total + c.amount, 0)

export function SaldoPage() {
  const [saldo, setSaldo] = useState<Saldo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [intento, setIntento] = useState(0)
  const [desde, setDesde] = useState('')
  const [hasta, setHasta] = useState('')

  useEffect(() => {
    let vigente = true
    obtenerMiSaldo()
      .then((datos) => {
        if (vigente) setSaldo(datos)
      })
      .catch((e: unknown) => {
        if (vigente) {
          setError(e instanceof Error ? e.message : 'No se pudo cargar tu saldo.')
        }
      })
    return () => {
      vigente = false
    }
  }, [intento])

  function reintentar() {
    setError(null)
    setIntento((n) => n + 1)
  }

  const todas = [...(saldo?.comisiones ?? [])].sort(
    (a, b) => Date.parse(b.date) - Date.parse(a.date),
  )
  const hoy = diaIso.format(new Date())
  const delPeriodo = todas.filter((c) => {
    const dia = diaDe(c.date)
    return (!desde || dia >= desde) && (!hasta || dia <= hasta)
  })

  return (
    <PaginaBarbero
      encabezado="Mi saldo"
      descripcion="Las comisiones de los servicios que te han pagado."
    >
      {!saldo && !error && (
        <p role="status" className={rotulo}>
          Cargando tu saldo…
        </p>
      )}

      {error && <ErrorCarga mensaje={error} onReintentar={reintentar} />}

      {saldo && (
        <>
          <section className={`${panel} border-l-4 border-l-[#B3263B]`}>
            <h2 className={rotulo}>Saldo pendiente</h2>
            <p data-testid="saldo-pendiente" className={`${titulo} text-5xl`}>
              {formatearPrecio(saldo.pendiente)}
            </p>
          </section>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <section className={panel}>
              <h2 className={rotulo}>Comisiones de hoy</h2>
              <p data-testid="total-hoy" className={`${titulo} text-3xl`}>
                {formatearPrecio(sumar(todas.filter((c) => diaDe(c.date) === hoy)))}
              </p>
            </section>
            <section className={panel}>
              <h2 className={rotulo}>
                {desde || hasta
                  ? 'Comisiones del periodo'
                  : 'Comisiones del periodo (todas)'}
              </h2>
              <p data-testid="total-periodo" className={`${titulo} text-3xl`}>
                {formatearPrecio(sumar(delPeriodo))}
              </p>
            </section>
          </div>

          {todas.length === 0 ? (
            <div className="mt-4 rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center dark:border-white/15 dark:bg-[#151915]">
              <p className={`${titulo} text-xl`}>Aún no hay comisiones.</p>
              <p className="mt-1 text-sm text-slate-500 dark:text-white/55">
                Aparecerán aquí cuando se cobre un servicio tuyo.
              </p>
            </div>
          ) : (
            <section className={`${panel} mt-4`}>
              <div className="flex flex-wrap items-end gap-3">
                <h2 className={`${titulo} mr-auto text-xl`}>Detalle</h2>
                <label className={rotulo}>
                  Desde
                  <input
                    type="date"
                    value={desde}
                    max={hasta || undefined}
                    onChange={(e) => setDesde(e.target.value)}
                    className={`${campo} mt-1 block`}
                  />
                </label>
                <label className={rotulo}>
                  Hasta
                  <input
                    type="date"
                    value={hasta}
                    min={desde || undefined}
                    onChange={(e) => setHasta(e.target.value)}
                    className={`${campo} mt-1 block`}
                  />
                </label>
                {(desde || hasta) && (
                  <button
                    type="button"
                    onClick={() => {
                      setDesde('')
                      setHasta('')
                    }}
                    className={botonSecundario}
                  >
                    Ver todas
                  </button>
                )}
              </div>

              {delPeriodo.length === 0 ? (
                <p className={`${rotulo} mt-5`}>No hay comisiones en este periodo.</p>
              ) : (
                <ul
                  aria-label="Comisiones"
                  className="mt-3 divide-y divide-[#101820]/10 dark:divide-white/10"
                >
                  {delPeriodo.map((c, i) => (
                    <li
                      key={`${c.date}-${i}`}
                      className="flex items-center justify-between gap-4 py-3"
                    >
                      <div>
                        <p className="text-sm font-semibold">{c.service}</p>
                        <p className={rotulo}>
                          {diaCorto(c.date)} · Base {formatearPrecio(c.base)} ·{' '}
                          {c.percent.toLocaleString('es-CO')} %
                        </p>
                      </div>
                      <p className="font-semibold whitespace-nowrap text-[#B3263B] tabular-nums dark:text-[#E5283C]">
                        {formatearPrecio(c.amount)}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
        </>
      )}
    </PaginaBarbero>
  )
}

export default SaldoPage
