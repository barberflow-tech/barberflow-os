import { Check } from 'lucide-react'
import { useEffect, useState } from 'react'
import {
  altaBarberoApi,
  asignarServiciosApi,
  BarberosError,
  listarBarberosApi,
  listarCandidatosApi,
  type BarberoApi,
  type CandidatoBarbero,
} from '@/lib/barberosApi'
import { listarServiciosApi, type ServicioApi } from '@/lib/catalogoApi'
import { AdminShell } from './AdminShell'

const botonDorado =
  'inline-flex items-center justify-center gap-2 rounded-full bg-brand px-5 py-2.5 text-sm font-semibold text-brand-fg transition hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50'

type Estado = 'cargando' | 'listo' | 'error'

/** El admin define qué servicios realiza cada barbero. */
export function BarberosManager() {
  const [barberos, setBarberos] = useState<BarberoApi[]>([])
  const [servicios, setServicios] = useState<ServicioApi[]>([])
  const [estado, setEstado] = useState<Estado>('cargando')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let vigente = true
    // El admin ve también los servicios inactivos; aquí solo se asignan los activos.
    Promise.all([listarBarberosApi(), listarServiciosApi()])
      .then(([b, s]) => {
        if (!vigente) return
        setBarberos(b)
        setServicios(s.filter((x) => x.is_active))
        setEstado('listo')
      })
      .catch((e: unknown) => {
        if (!vigente) return
        setError(e instanceof Error ? e.message : 'No se pudo cargar la información.')
        setEstado('error')
      })
    return () => {
      vigente = false
    }
  }, [])

  return (
    <AdminShell>
      <p className="mb-4 flex items-center gap-3 text-xs font-semibold tracking-[0.22em] text-brand uppercase">
        <span className="h-px w-8 bg-brand" />
        Equipo
      </p>
      <h1 className="font-['Playfair_Display',serif] text-4xl leading-tight sm:text-5xl">
        Servicios por barbero
      </h1>
      <p className="mt-3 max-w-xl text-app-fg/60">
        Elige qué servicios realiza cada barbero. Solo podrá publicar fotos de esos
        servicios y los clientes solo lo verán al reservarlos.
      </p>

      {estado === 'listo' && (
        <AltaBarberos
          onAlta={(nuevo) =>
            setBarberos((lista) =>
              [...lista, nuevo].sort((a, b) => a.name.localeCompare(b.name)),
            )
          }
        />
      )}

      {estado === 'cargando' && (
        <p role="status" className="mt-12 text-app-fg/60">
          Cargando barberos…
        </p>
      )}
      {estado === 'error' && (
        <p role="alert" className="mt-12 text-sm text-red-400">
          {error}
        </p>
      )}
      {estado === 'listo' && barberos.length === 0 && (
        <p className="mt-12 text-app-fg/60">Aún no hay barberos registrados.</p>
      )}
      {estado === 'listo' && servicios.length === 0 && barberos.length > 0 && (
        <p className="mt-12 text-app-fg/60">
          Primero crea servicios en el catálogo para poder asignarlos.
        </p>
      )}

      {estado === 'listo' && servicios.length > 0 && (
        <ul className="mt-10 grid gap-5 lg:grid-cols-2">
          {barberos.map((b) => (
            <li key={b.id}>
              <TarjetaBarbero barbero={b} servicios={servicios} />
            </li>
          ))}
        </ul>
      )}
    </AdminShell>
  )
}

/** Usuarios con rol «Barbero» que aún no aparecen como barberos. */
function AltaBarberos({ onAlta }: { onAlta: (barbero: BarberoApi) => void }) {
  const [candidatos, setCandidatos] = useState<CandidatoBarbero[]>([])
  const [nombres, setNombres] = useState<Record<number, string>>({})
  const [guardando, setGuardando] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)

  useEffect(() => {
    let vigente = true
    listarCandidatosApi()
      .then((lista) => vigente && setCandidatos(lista))
      .catch((e: unknown) => {
        if (vigente) setError(e instanceof Error ? e.message : 'No se pudo cargar.')
      })
    return () => {
      vigente = false
    }
  }, [])

  async function darDeAlta(candidato: CandidatoBarbero) {
    setError(null)
    setAviso(null)
    setGuardando(candidato.user_id)
    try {
      const nombre = nombres[candidato.user_id] ?? candidato.name
      const nuevo = await altaBarberoApi(candidato.user_id, nombre.trim())
      setCandidatos((lista) => lista.filter((c) => c.user_id !== candidato.user_id))
      onAlta(nuevo)
      setAviso(
        `${nuevo.name} ya es barbero. Asígnale sus servicios y revisa su horario en Horarios.`,
      )
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo dar de alta al barbero.')
    } finally {
      setGuardando(null)
    }
  }

  return (
    <div className="mt-8">
      {error && (
        <p role="alert" className="mb-4 text-sm text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
      {aviso && (
        <p role="status" className="mb-4 text-sm text-brand">
          {aviso}
        </p>
      )}
      {candidatos.length === 0 ? (
        <p className="text-xs text-app-fg/45">
          Para sumar un barbero, asígnale primero el rol «Barbero» en Usuarios.
        </p>
      ) : (
        <section
          aria-label="Barberos por dar de alta"
          className="rounded-2xl border border-brand/40 p-6"
        >
          <h2 className="font-['Playfair_Display',serif] text-2xl">Por dar de alta</h2>
          <ul className="mt-4 space-y-3">
            {candidatos.map((c) => (
              <li key={c.user_id} className="flex flex-wrap items-center gap-3">
                <input
                  aria-label={`Nombre público de ${c.email}`}
                  value={nombres[c.user_id] ?? c.name}
                  maxLength={150}
                  onChange={(e) =>
                    setNombres((previos) => ({
                      ...previos,
                      [c.user_id]: e.target.value,
                    }))
                  }
                  className="rounded-xl border border-app-fg/15 bg-app-fg/5 px-4 py-2 text-sm focus:border-brand focus:outline-none"
                />
                <span className="flex-1 text-sm text-app-fg/50">{c.email}</span>
                <button
                  type="button"
                  disabled={guardando !== null}
                  onClick={() => void darDeAlta(c)}
                  className={botonDorado}
                >
                  {guardando === c.user_id ? 'Guardando…' : 'Dar de alta'}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

function TarjetaBarbero({
  barbero,
  servicios,
}: {
  barbero: BarberoApi
  servicios: ServicioApi[]
}) {
  const [elegidos, setElegidos] = useState<Set<number>>(new Set(barbero.servicios))
  const [guardado, setGuardado] = useState(new Set(barbero.servicios))
  const [guardando, setGuardando] = useState(false)
  const [mensaje, setMensaje] = useState<{ texto: string; ok: boolean } | null>(null)

  const cambios =
    elegidos.size !== guardado.size || [...elegidos].some((id) => !guardado.has(id))

  function alternar(id: number) {
    setMensaje(null)
    setElegidos((previos) => {
      const siguiente = new Set(previos)
      if (!siguiente.delete(id)) siguiente.add(id)
      return siguiente
    })
  }

  async function guardar() {
    setGuardando(true)
    setMensaje(null)
    try {
      const actualizado = await asignarServiciosApi(barbero.id, [...elegidos])
      setGuardado(new Set(actualizado.servicios))
      setMensaje({ texto: 'Guardado', ok: true })
    } catch (e) {
      setMensaje({
        texto: e instanceof BarberosError ? e.message : 'No se pudo guardar.',
        ok: false,
      })
    } finally {
      setGuardando(false)
    }
  }

  return (
    <section
      aria-label={`Servicios de ${barbero.name}`}
      className="rounded-2xl border border-app-fg/10 bg-app-fg/[0.03] p-6"
    >
      <h2 className="font-['Playfair_Display',serif] text-2xl">{barbero.name}</h2>
      <p className="mt-1 text-xs text-app-fg/50">
        {elegidos.size} {elegidos.size === 1 ? 'servicio' : 'servicios'} asignados
      </p>

      <ul className="mt-4 space-y-2">
        {servicios.map((s) => (
          <li key={s.id}>
            <label className="flex cursor-pointer items-center gap-3 rounded-xl border border-app-fg/10 px-4 py-3 text-sm transition hover:border-brand/50">
              <input
                type="checkbox"
                checked={elegidos.has(s.id)}
                onChange={() => alternar(s.id)}
                className="size-4 accent-[var(--color-brand,#d7b36a)]"
              />
              <span className="flex-1">{s.name}</span>
              <span className="text-app-fg/50">{s.duration_minutes} min</span>
            </label>
          </li>
        ))}
      </ul>

      <div className="mt-5 flex items-center gap-4">
        <button
          type="button"
          disabled={!cambios || guardando}
          onClick={() => void guardar()}
          className={botonDorado}
        >
          {guardando ? 'Guardando…' : 'Guardar cambios'}
        </button>
        {mensaje && (
          <p
            role={mensaje.ok ? 'status' : 'alert'}
            className={
              mensaje.ok
                ? 'flex items-center gap-1 text-sm text-emerald-400'
                : 'text-sm text-red-400'
            }
          >
            {mensaje.ok && <Check className="size-4" aria-hidden="true" />}
            {mensaje.texto}
          </p>
        )}
      </div>
    </section>
  )
}

export default BarberosManager
