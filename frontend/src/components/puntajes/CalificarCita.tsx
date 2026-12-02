import { useState, type FormEvent } from 'react'
import { botonPrimario, botonSecundario } from '@/components/booking/wizard/estilos'
import { Modal } from '@/components/perfil/Modal'
import { calificarCita, PuntajesError } from '@/lib/puntajesApi'

const MAXIMO_COMENTARIO = 300

/** Botón «Calificar» de una cita finalizada; desaparece al calificarla (SCRUM-89). */
export function CalificarCita({
  citaId,
  servicio,
}: {
  citaId: number
  servicio: string
}) {
  const [abierto, setAbierto] = useState(false)
  const [calificada, setCalificada] = useState(false)
  const [estrellas, setEstrellas] = useState(5)
  const [comentario, setComentario] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function enviar(e: FormEvent) {
    e.preventDefault()
    setEnviando(true)
    setError(null)
    try {
      await calificarCita(citaId, estrellas, comentario)
      setCalificada(true)
    } catch (err) {
      // 409: la cita ya tenía calificación, así que el botón sobra.
      if (err instanceof PuntajesError && err.status === 409) setCalificada(true)
      else setError(err instanceof Error ? err.message : 'No se pudo calificar.')
    } finally {
      setEnviando(false)
    }
  }

  if (calificada)
    return (
      <span role="status" className="text-sm font-semibold text-emerald-700">
        Cita calificada
      </span>
    )

  return (
    <>
      <button
        type="button"
        onClick={() => setAbierto(true)}
        aria-label={`Calificar ${servicio}`}
        className={`${botonSecundario} h-10`}
      >
        Calificar
      </button>
      {abierto && (
        <Modal
          titulo="Calificar"
          subtitulo={servicio}
          bloqueado={enviando}
          onCerrar={() => setAbierto(false)}
        >
          <form onSubmit={(e) => void enviar(e)} className="space-y-4">
            <fieldset>
              <legend className="mb-1.5 text-sm font-medium">Estrellas (1 a 5)</legend>
              <div className="flex flex-wrap gap-2">
                {[1, 2, 3, 4, 5].map((valor) => (
                  <button
                    key={valor}
                    type="button"
                    aria-pressed={estrellas === valor}
                    onClick={() => setEstrellas(valor)}
                    className={`${estrellas === valor ? botonPrimario : botonSecundario} h-10`}
                  >
                    {valor} ★
                  </button>
                ))}
              </div>
            </fieldset>
            <label className="block text-sm font-medium">
              Comentario (opcional)
              <textarea
                rows={3}
                maxLength={MAXIMO_COMENTARIO}
                value={comentario}
                onChange={(e) => setComentario(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-transparent px-3 py-2 text-sm font-normal dark:border-white/15"
              />
            </label>
            {error && (
              <p role="alert" className="text-sm text-[#E5283C] dark:text-red-300">
                {error}
              </p>
            )}
            <button type="submit" disabled={enviando} className={botonPrimario}>
              {enviando ? 'Enviando…' : 'Enviar calificación'}
            </button>
          </form>
        </Modal>
      )}
    </>
  )
}
