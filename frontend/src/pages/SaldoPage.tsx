import '@fontsource-variable/inter'
import '@fontsource/barlow-condensed/600.css'
import '@fontsource/barlow-condensed/700.css'
import { useEffect, useState } from 'react'
import { PestanasBarbero } from '@/components/barbero/PestanasBarbero'
import {
  botonPrimario,
  botonSecundario,
  campo,
  titulo,
} from '@/components/booking/wizard/estilos'
import { formatearPrecio } from '@/components/booking/wizard/formato'
import { Footer } from '@/components/layout/Footer'
import { Navbar } from '@/components/layout/Navbar'
import { obtenerMiSaldo, type Saldo } from '@/lib/saldoApi'

// Los días se cuentan en hora de Colombia, no en la del dispositivo.
const diaIso = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'America/Bogota',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})
const diaCorto = new Intl.DateTimeFormat('es-CO', {
  timeZone: 'UTC',
  day: 'numeric',
  month: 'short',
})

/** «2026-11-28» a partir de una fecha ISO con o sin hora. */
const diaDe = (fecha: string) =>
  fecha.length === 10 ? fecha : diaIso.format(new Date(fecha))

const sumar = (montos: { amount: number }[]) =>
  montos.reduce((total, c) => total + c.amount, 0)

const panel =
  'rounded-[14px] border border-[#101820]/10 bg-white p-5 dark:border-white/10 dark:bg-[#16202B]'
const rotulo = 'text-sm text-[#101820]/60 dark:text-[#F7F1E8]/60'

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
    <div className="flex min-h-screen flex-col bg-[#FAFAF8] font-[Inter_Variable] text-[#101820] dark:bg-[#101820] dark:text-[#F7F1E8]">
      <div aria-hidden="true" className="bf-poste h-[18px]" />
      <Navbar />
      <main className="relative flex flex-1 justify-center overflow-hidden p-4 sm:p-8">
        <div
          className="bf-patron-rayas pointer-events-none absolute inset-0 opacity-40"
          aria-hidden="true"
        />
        <div className="relative w-full max-w-3xl">
          <PestanasBarbero />
          <header className="mt-6 mb-6">
            <h1 className={`${titulo} text-3xl`}>Mi saldo</h1>
            <p className={rotulo}>Las comisiones de los servicios que te han pagado.</p>
          </header>

          {!saldo && !error && (
            <p role="status" className={rotulo}>
              Cargando tu saldo…
            </p>
          )}

          {error && (
            <div
              role="alert"
              className="flex flex-col items-center gap-4 rounded-2xl border border-red-500/30 bg-red-500/10 px-6 py-10 text-center"
            >
              <p className="text-sm text-red-700 dark:text-red-200">{error}</p>
              <button type="button" onClick={reintentar} className={botonPrimario}>
                Reintentar
              </button>
            </div>
          )}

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
                    <p className={`${rotulo} mt-5`}>
                      No hay comisiones en este periodo.
                    </p>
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
                              {diaCorto.format(new Date(diaDe(c.date)))} · Base{' '}
                              {formatearPrecio(c.base)} ·{' '}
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
        </div>
      </main>
      <Footer />
    </div>
  )
}

export default SaldoPage
