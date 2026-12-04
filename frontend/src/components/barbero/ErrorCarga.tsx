import { botonPrimario } from '@/components/booking/wizard/estilos'

/** Aviso de fallo al cargar, con opción de reintentar. */
export function ErrorCarga({
  mensaje,
  onReintentar,
}: {
  mensaje: string
  onReintentar: () => void
}) {
  return (
    <div
      role="alert"
      className="flex flex-col items-center gap-4 rounded-2xl border border-red-500/30 bg-red-500/10 px-6 py-10 text-center"
    >
      <p className="text-sm text-red-700 dark:text-red-200">{mensaje}</p>
      <button type="button" onClick={onReintentar} className={botonPrimario}>
        Reintentar
      </button>
    </div>
  )
}
