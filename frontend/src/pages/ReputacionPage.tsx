import { Star } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ErrorCarga } from '@/components/barbero/ErrorCarga'
import { PaginaBarbero } from '@/components/barbero/PaginaBarbero'
import { panel, rotulo } from '@/components/barbero/estilos'
import { titulo } from '@/components/booking/wizard/estilos'
import { diaCorto } from '@/lib/fechas'
import { obtenerMiReputacion, type Reputacion } from '@/lib/reputacionApi'

/** Calificaciones necesarias para tener puntaje (fórmula de SUB-19-A). */
const MINIMO_CALIFICACIONES = 5

// Un color por nivel; «En revisión» y los no previstos usan el rojo.
const COLOR_NIVEL: Record<string, string> = {
  Excelente: 'bg-emerald-600/12 text-emerald-800 dark:text-emerald-300',
  Bueno: 'bg-[#174A7E]/12 text-[#174A7E] dark:bg-[#174A7E]/40 dark:text-sky-200',
}
const COLOR_REVISION =
  'bg-[#B3263B]/12 text-[#B3263B] dark:bg-[#E5283C]/20 dark:text-red-300'

function Estrellas({ valor }: { valor: number }) {
  return (
    <span role="img" aria-label={`${valor} de 5 estrellas`} className="flex gap-0.5">
      {[1, 2, 3, 4, 5].map((n) => (
        <Star
          key={n}
          aria-hidden="true"
          className={
            n <= valor
              ? 'size-4 fill-[#C9A227] text-[#C9A227]'
              : 'size-4 text-[#101820]/20 dark:text-white/20'
          }
        />
      ))}
    </span>
  )
}

function Aviso({ titular, detalle }: { titular: string; detalle: string }) {
  return (
    <div className="mt-4 rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center dark:border-white/15 dark:bg-[#151915]">
      <p className={`${titulo} text-xl`}>{titular}</p>
      <p className="mt-1 text-sm text-slate-500 dark:text-white/55">{detalle}</p>
    </div>
  )
}

export function ReputacionPage() {
  const [reputacion, setReputacion] = useState<Reputacion | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [intento, setIntento] = useState(0)

  useEffect(() => {
    let vigente = true
    obtenerMiReputacion()
      .then((datos) => {
        if (vigente) setReputacion(datos)
      })
      .catch((e: unknown) => {
        if (vigente) {
          setError(e instanceof Error ? e.message : 'No se pudo cargar tu reputación.')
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

  return (
    <PaginaBarbero
      encabezado="Mi reputación"
      descripcion="Lo que opinan tus clientes de los servicios que les prestaste."
    >
      {!reputacion && !error && (
        <p role="status" className={rotulo}>
          Cargando tu reputación…
        </p>
      )}

      {error && <ErrorCarga mensaje={error} onReintentar={reintentar} />}

      {reputacion && (
        <>
          <section className={`${panel} border-l-4 border-l-[#B3263B]`}>
            {reputacion.puntaje === null ? (
              <>
                <h2 className={`${titulo} text-2xl`}>{reputacion.nivel}</h2>
                <p className={rotulo}>
                  Tu puntaje aparece cuando tengas al menos {MINIMO_CALIFICACIONES}{' '}
                  calificaciones.
                </p>
              </>
            ) : (
              <>
                <h2 className={rotulo}>Puntaje</h2>
                <div className="flex flex-wrap items-center gap-3">
                  <p className={`${titulo} text-5xl`}>
                    <span data-testid="puntaje">{reputacion.puntaje}</span>
                    <span className="text-2xl opacity-50"> / 100</span>
                  </p>
                  <span
                    data-testid="nivel"
                    className={`rounded-full px-3 py-1 text-sm font-semibold ${COLOR_NIVEL[reputacion.nivel] ?? COLOR_REVISION}`}
                  >
                    {reputacion.nivel}
                  </span>
                </div>
              </>
            )}
          </section>

          <div className="mt-4 grid grid-cols-2 gap-4">
            <section className={panel}>
              <h2 className={rotulo}>Promedio de estrellas</h2>
              <p data-testid="promedio" className={`${titulo} text-3xl`}>
                {reputacion.promedio === null
                  ? '—'
                  : reputacion.promedio.toLocaleString('es-CO', {
                      minimumFractionDigits: 1,
                      maximumFractionDigits: 1,
                    })}
              </p>
            </section>
            <section className={panel}>
              <h2 className={rotulo}>Calificaciones</h2>
              <p data-testid="cantidad" className={`${titulo} text-3xl`}>
                {reputacion.cantidad}
              </p>
            </section>
          </div>

          {reputacion.recientes.length === 0 && reputacion.cantidad > 0 ? (
            <Aviso
              titular="Comentarios aún ocultos"
              detalle={`Se muestran a partir de ${MINIMO_CALIFICACIONES} calificaciones, para proteger a quien opina.`}
            />
          ) : reputacion.recientes.length === 0 ? (
            <Aviso
              titular="Aún no tienes calificaciones."
              detalle="Aparecerán aquí cuando un cliente califique un servicio tuyo."
            />
          ) : (
            <section className={`${panel} mt-4`}>
              <h2 className={`${titulo} text-xl`}>Recientes</h2>
              <ul
                aria-label="Calificaciones recientes"
                className="mt-3 divide-y divide-[#101820]/10 dark:divide-white/10"
              >
                {reputacion.recientes.map((c, i) => (
                  <li key={`${c.date}-${i}`} className="py-3">
                    <div className="flex items-center justify-between gap-4">
                      <Estrellas valor={c.stars} />
                      <span className={rotulo}>{diaCorto(c.date)}</span>
                    </div>
                    <p
                      className={
                        c.comment ? 'mt-1 text-sm break-words' : `${rotulo} mt-1 italic`
                      }
                    >
                      {c.comment || 'Sin comentario'}
                    </p>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </PaginaBarbero>
  )
}

export default ReputacionPage
