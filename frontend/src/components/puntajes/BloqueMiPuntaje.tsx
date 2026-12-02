import { useEffect, useState } from 'react'
import { titulo } from '@/components/booking/wizard/estilos'
import { obtenerMiPuntaje, type MiPuntaje } from '@/lib/puntajesApi'

/**
 * Bloque «Mi puntaje» del perfil del cliente (SCRUM-89). Cambiar `version` lo
 * vuelve a pedir sin ocultar el valor anterior (p. ej. tras cancelar una cita).
 */
export function BloqueMiPuntaje({ version = 0 }: { version?: number }) {
  const [datos, setDatos] = useState<MiPuntaje | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let vigente = true
    obtenerMiPuntaje()
      .then((puntaje) => {
        if (!vigente) return
        setDatos(puntaje)
        setError(null)
      })
      .catch((e: unknown) => {
        if (vigente)
          setError(e instanceof Error ? e.message : 'No se pudo cargar tu puntaje.')
      })
    return () => {
      vigente = false
    }
  }, [version])

  return (
    <section
      aria-label="Mi puntaje"
      className="mb-5 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5 dark:border-white/10 dark:bg-[#151915]"
    >
      <h2 className={`${titulo} text-xl`}>Mi puntaje</h2>
      {error && (
        <p role="alert" className="mt-1 text-sm text-[#E5283C] dark:text-red-300">
          {error}
        </p>
      )}
      {!error && !datos && (
        <p className="mt-1 text-sm text-slate-500 dark:text-white/55">
          Cargando puntaje…
        </p>
      )}
      {datos && (
        <>
          <p className="mt-1 text-sm font-semibold">
            <span className="text-3xl font-black">{datos.puntaje}</span> de 100 · Nivel{' '}
            {datos.nivel}
          </p>
          <p className="mt-2 text-sm text-slate-500 dark:text-white/55">
            Mide el riesgo de ausencia: entre menor, mejor. Sube si cancelas tarde o no
            asistes, y baja cuando asistes a tus citas. Con más de 30 puntos se exige un
            abono del 50 % al reservar.
          </p>
          {datos.puntaje > 30 && (
            <p
              role="note"
              className="mt-3 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-sm font-medium text-amber-900 dark:text-amber-200"
            >
              Tu puntaje supera 30: al reservar se te pedirá un abono del 50 %.
            </p>
          )}
        </>
      )}
    </section>
  )
}
