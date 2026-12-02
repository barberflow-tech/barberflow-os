import { useState, type FormEvent } from 'react'
import { enviarCalificacionCita, type CitaClienteItem } from '@/lib/puntajesApi'

interface CalificarCitaModalProps {
  cita: CitaClienteItem
  onClose: () => void
  onCalificada: (citaId: string, estrellas: number, comentario?: string) => void
}

export function CalificarCitaModal({
  cita,
  onClose,
  onCalificada,
}: CalificarCitaModalProps) {
  const [estrellas, setEstrellas] = useState<number>(5)
  const [comentario, setComentario] = useState<string>('')
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setEnviando(true)
    setError(null)
    try {
      await enviarCalificacionCita({
        citaId: cita.id,
        estrellas,
        comentario,
      })
      onCalificada(cita.id, estrellas, comentario)
      onClose()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Error al enviar calificación')
    } finally {
      setEnviando(false)
    }
  }

  return (
    <form
      onSubmit={(e) => void handleSubmit(e)}
      aria-label={`Calificar cita ${cita.servicio}`}
      className="mt-4 space-y-4 rounded-2xl border border-app-fg/15 bg-app p-4"
    >
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-bold text-app-fg">
          Calificar: {cita.servicio} ({cita.barbero})
        </h3>
        <button
          type="button"
          onClick={onClose}
          className="text-xs font-medium text-app-fg/65 hover:text-app-fg"
        >
          Cancelar
        </button>
      </div>

      <fieldset className="space-y-1.5">
        <legend className="text-xs font-medium text-app-fg/80">
          Calificación (1 a 5 estrellas)
        </legend>
        <div className="flex gap-2">
          {[1, 2, 3, 4, 5].map((valor) => (
            <button
              key={valor}
              type="button"
              aria-pressed={estrellas === valor}
              onClick={() => setEstrellas(valor)}
              className={`rounded-lg border px-3 py-1.5 text-xs font-bold transition ${
                estrellas === valor
                  ? 'border-brand bg-brand text-brand-fg'
                  : 'border-app-fg/20 text-app-fg hover:bg-app-fg/5'
              }`}
            >
              {valor} ★
            </button>
          ))}
        </div>
      </fieldset>

      <div className="space-y-1">
        <label htmlFor={`comentario-${cita.id}`} className="block text-xs font-medium">
          Comentario (opcional)
        </label>
        <textarea
          id={`comentario-${cita.id}`}
          rows={2}
          value={comentario}
          onChange={(e) => setComentario(e.target.value)}
          placeholder="Cuéntanos cómo fue tu experiencia..."
          className="w-full rounded-xl border border-app-fg/20 bg-app px-3 py-2 text-sm text-app-fg"
        />
      </div>

      {error && (
        <p role="alert" className="text-xs font-medium text-rose-600 dark:text-rose-400">
          {error}
        </p>
      )}

      <button
        type="submit"
        disabled={enviando}
        className="rounded-xl bg-brand px-4 py-2 text-xs font-bold text-brand-fg disabled:opacity-50"
      >
        {enviando ? 'Enviando...' : 'Enviar calificación'}
      </button>
    </form>
  )
}