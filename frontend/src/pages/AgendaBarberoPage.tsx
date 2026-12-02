import '@fontsource-variable/inter'
import '@fontsource/barlow-condensed/700.css'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { completarCita, listarAgenda, type CitaAgenda } from '@/lib/agendaBarberoApi'
import { useAuthStore } from '@/stores/useAuthStore'

const fecha = new Intl.DateTimeFormat('es-CO', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'America/Bogota',
})
const precio = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP' })

export function AgendaBarberoPage() {
  const [citas, setCitas] = useState<CitaAgenda[]>([])
  const [intento, setIntento] = useState(0)
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [guardando, setGuardando] = useState<number | null>(null)
  const enviando = useRef(false)
  const logout = useAuthStore((state) => state.logout)

  useEffect(() => {
    const controlador = new AbortController()
    void listarAgenda(controlador.signal)
      .then((agenda) => {
        if (!controlador.signal.aborted) setCitas(agenda)
      })
      .catch((fallo: unknown) => {
        if (!controlador.signal.aborted) {
          setError(
            fallo instanceof Error ? fallo.message : 'No se pudo cargar la agenda.',
          )
        }
      })
      .finally(() => {
        if (!controlador.signal.aborted) setCargando(false)
      })
    return () => controlador.abort()
  }, [intento])

  function actualizar() {
    setError('')
    setCargando(true)
    setIntento((previo) => previo + 1)
  }

  async function completar(id: number) {
    if (enviando.current) return
    enviando.current = true
    setGuardando(id)
    setError('')
    try {
      await completarCita(id)
      setCitas((pendientes) => pendientes.filter((cita) => cita.id !== id))
    } catch (fallo) {
      setError(fallo instanceof Error ? fallo.message : 'No se pudo completar la cita.')
    } finally {
      enviando.current = false
      setGuardando(null)
    }
  }

  return (
    <main className="min-h-screen bg-[#FAFAF8] font-[Inter_Variable] text-[#101820] dark:bg-[#101820] dark:text-[#F7F1E8]">
      <div aria-hidden="true" className="bf-poste h-[18px]" />
      <section className="mx-auto max-w-5xl px-5 py-10 sm:px-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <Link to="/barbero/portafolio" className="text-sm font-semibold underline">
            Mi portafolio
          </Link>
          <button
            type="button"
            onClick={() => void logout()}
            className="rounded-full border border-current px-4 py-2 text-sm font-semibold"
          >
            Cerrar sesión
          </button>
        </div>
        <div className="my-6 flex flex-wrap items-center justify-between gap-4">
          <h1 className="font-['Barlow_Condensed'] text-5xl font-bold uppercase">
            Mi agenda
          </h1>
          <button
            type="button"
            onClick={actualizar}
            disabled={cargando || guardando !== null}
            className="rounded-full border border-current px-4 py-2 text-sm font-semibold disabled:opacity-50"
          >
            Actualizar agenda
          </button>
        </div>
        {error && (
          <p role="alert" className="mb-4 font-medium">
            {error}
          </p>
        )}
        {cargando && <p role="status">Cargando agenda…</p>}
        {!cargando && !error && citas.length === 0 && (
          <p role="status">No tienes citas pendientes.</p>
        )}
        {!cargando && citas.length > 0 && (
          <ul className="grid gap-4">
            {citas.map((cita) => (
              <li
                key={cita.id}
                className="rounded-2xl border border-black/10 bg-white p-5 dark:border-white/15 dark:bg-white/5"
              >
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <time dateTime={cita.start_at}>
                      {fecha.format(new Date(cita.start_at))}
                    </time>
                    <h2 className="text-lg font-semibold">{cita.client}</h2>
                    <p>
                      {cita.phone ? (
                        <a href={`tel:${cita.phone}`}>{cita.phone}</a>
                      ) : (
                        'Celular no registrado'
                      )}
                    </p>
                    <p>
                      <span>{cita.service}</span> · {precio.format(Number(cita.price))}
                    </p>
                  </div>
                  {cita.can_complete ? (
                    <button
                      type="button"
                      disabled={guardando !== null}
                      onClick={() => void completar(cita.id)}
                      className="rounded-full bg-[#C51F32] px-4 py-2 font-semibold text-white disabled:opacity-50"
                    >
                      {guardando === cita.id ? 'Completando…' : 'Completar cita'}
                    </button>
                  ) : (
                    <p>
                      {cita.status === 'PENDING'
                        ? 'Pendiente de confirmación'
                        : 'Confirmada'}
                    </p>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  )
}
