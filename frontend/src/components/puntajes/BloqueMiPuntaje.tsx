import { calcularNivelPuntaje, type NivelRiesgo } from '@/lib/puntajesApi'
import { cn } from '@/lib/utils'

interface BloqueMiPuntajeProps {
  puntaje: number
  nivel?: NivelRiesgo
  explicacion?: string
}

export function BloqueMiPuntaje({
  puntaje,
  nivel,
  explicacion = 'Asistir a tus citas sube tu puntaje y mejora tu historial; cancelar tarde o no asistir sin avisar lo hace subir hacia niveles de mayor riesgo.',
}: BloqueMiPuntajeProps) {
  const nivelCalculado = nivel ?? calcularNivelPuntaje(puntaje)
  const exigeAbono50 = puntaje > 30

  return (
    <section
      aria-label="Mi puntaje"
      className="space-y-4 rounded-2xl border border-app-fg/15 bg-app p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-bold text-app-fg">Mi puntaje</h2>
        <span
          className={cn(
            'rounded-full border px-3 py-1 text-xs font-semibold',
            nivelCalculado === 'Bajo' &&
              'border-emerald-500/30 bg-emerald-500/15 text-emerald-700 dark:text-emerald-300',
            nivelCalculado === 'Medio' &&
              'border-amber-500/30 bg-amber-500/15 text-amber-800 dark:text-amber-300',
            nivelCalculado === 'Alto' &&
              'border-rose-500/30 bg-rose-500/15 text-rose-700 dark:text-rose-300',
          )}
        >
          Nivel: {nivelCalculado}
        </span>
      </div>

      <div className="flex items-baseline gap-2">
        <span className="text-3xl font-black text-app-fg">{puntaje}</span>
        <span className="text-sm text-app-fg/65">puntos</span>
      </div>

      <p className="text-sm leading-relaxed text-app-fg/80">{explicacion}</p>

      {exigeAbono50 && (
        <div
          role="note"
          className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-sm font-medium text-amber-900 dark:text-amber-200"
        >
          Aviso: un puntaje superior a 30 exige un abono del 50 % al reservar.
        </div>
      )}
    </section>
  )
}