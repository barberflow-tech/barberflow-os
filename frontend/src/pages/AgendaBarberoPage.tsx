import '@fontsource-variable/inter'
import '@fontsource/barlow-condensed/700.css'
import { useEffect, useRef, useState } from 'react'
import { ModalFichaCliente } from '@/components/agenda/ModalFichaCliente'
import { PestanasBarbero } from '@/components/barbero/PestanasBarbero'
import {
  completarCita,
  listarAgenda,
  marcarNoAsistio,
  type CitaAgenda,
} from '@/lib/agendaBarberoApi'
import { useAuthStore } from '@/stores/useAuthStore'

const fecha = new Intl.DateTimeFormat('es-CO', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'America/Bogota',
})
const precio = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP' })

interface ClienteSeleccionado {
  id: string | number
  nombre: string
}

export function AgendaBarberoPage() {
  const [citas, setCitas] = useState<CitaAgenda[]>([])
  const [intento, setIntento] = useState(0)
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [guardando, setGuardando] = useState<number | null>(null)
  const [porConfirmar, setPorConfirmar] = useState<number | null>(null)
  const [clienteFicha, setClienteFicha] = useState<ClienteSeleccionado | null>(null)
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

  /** Completa la cita o marca la inasistencia: en ambos casos sale de la agenda. */
  async function cerrar(id: number, accion: (id: number) => Promise<void>) {
    if (enviando.current) return
    enviando.current = true
    setGuardando(id)
    setError('')
    try {
      await accion(id)
      setCitas((pendientes) => pendientes.filter((cita) => cita.id !== id))
    } catch (fallo) {
      setError(fallo instanceof Error ? fallo.message : 'No se pudo cerrar la cita.')
    } finally {
      enviando.current = false
      setGuardando(null)
      setPorConfirmar(null)
    }
  }

  return (
    <main className="min-h-screen bg-[#FAFAF8] font-[Inter_Variable] text-[#101820] dark:bg-[#101820] dark:text-[#F7F1E8]">
      <div aria-hidden="true" className="bf-poste h-[18px]" />
      <section className="mx-auto max-w-5xl px-5 py-10 sm:px-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <PestanasBarbero />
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
                  <div className="flex flex-wrap items-center gap-2">
                    {cita.client_id != null && (
                      <button
                        type="button"
                        onClick={() =>
                          setClienteFicha({
                            id: cita.client_id!,
                            nombre: cita.client,
                          })
                        }
                        className="rounded-full border border-current px-4 py-2 text-sm font-semibold"
                      >
                        Ver ficha
                      </button>
                    )}
                    {cita.can_complete && porConfirmar === cita.id ? (
                      <div
                        role="group"
                        aria-label="Confirmar inasistencia"
                        className="flex flex-wrap items-center gap-2"
                      >
                        <p className="text-sm">
                          ¿{cita.client} no se presentó? No se puede deshacer.
                        </p>
                        <button
                          type="button"
                          disabled={guardando !== null}
                          onClick={() => void cerrar(cita.id, marcarNoAsistio)}
                          className="rounded-full bg-[#C51F32] px-4 py-2 font-semibold text-white disabled:opacity-50"
                        >
                          {guardando === cita.id ? 'Guardando…' : 'Sí, no asistió'}
                        </button>
                        <button
                          type="button"
                          disabled={guardando !== null}
                          onClick={() => setPorConfirmar(null)}
                          className="rounded-full border border-current px-4 py-2 text-sm font-semibold disabled:opacity-50"
                        >
                          Volver
                        </button>
                      </div>
                    ) : cita.can_complete ? (
                      <>
                        <button
                          type="button"
                          disabled={guardando !== null}
                          onClick={() => setPorConfirmar(cita.id)}
                          className="rounded-full border border-current px-4 py-2 text-sm font-semibold disabled:opacity-50"
                        >
                          No asistió
                        </button>
                        <button
                          type="button"
                          disabled={guardando !== null}
                          onClick={() => void cerrar(cita.id, completarCita)}
                          className="rounded-full bg-[#C51F32] px-4 py-2 font-semibold text-white disabled:opacity-50"
                        >
                          {guardando === cita.id ? 'Completando…' : 'Completar cita'}
                        </button>
                      </>
                    ) : (
                      <p>
                        {cita.status === 'PENDING'
                          ? 'Pendiente de confirmación'
                          : 'Confirmada'}
                      </p>
                    )}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {clienteFicha && (
        <ModalFichaCliente
          clienteId={clienteFicha.id}
          nombreCliente={clienteFicha.nombre}
          onCerrar={() => setClienteFicha(null)}
        />
      )}
    </main>
  )
}
