import '@fontsource-variable/inter'
import '@fontsource/barlow-condensed/600.css'
import '@fontsource/barlow-condensed/700.css'
import { ChevronLeft, ChevronRight, Plus, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PestanasBarbero } from '@/components/barbero/PestanasBarbero'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/useAuthStore'
import { Dropzone } from './Dropzone'

export interface FotoPortafolio {
  id: string
  titulo: string
  descripcion: string
  url: string
  alt: string
  /** Precio y duración los define el administrador en el catálogo. */
  precio?: string
  duracion?: string
}

export interface ServicioOpcion {
  id: number
  nombre: string
  precio: string
}

interface GaleriaPortafolioProps {
  fotos: FotoPortafolio[]
  cargando?: boolean
  error?: string | null
  onReintentar?: () => void
  servicios?: ServicioOpcion[]
  onUpload: (
    archivo: File,
    onProgress: (pct: number) => void,
    datos: { servicioId: number; nota: string },
  ) => Promise<void>
}

export function GaleriaPortafolio({
  fotos,
  cargando = false,
  error = null,
  onReintentar,
  servicios = [],
  onUpload,
}: GaleriaPortafolioProps) {
  const [actual, setActual] = useState(0)
  const [abierto, setAbierto] = useState(false)
  const logout = useAuthStore((state) => state.logout)
  const foto = fotos[Math.min(actual, fotos.length - 1)]
  const mover = (d: number) => setActual((i) => (i + d + fotos.length) % fotos.length)

  return (
    <main className="min-h-screen overflow-hidden bg-[#FAFAF8] dark:bg-[#101820] font-[Inter_Variable] text-[#101820] dark:text-[#F7F1E8]">
      <div
        data-testid="poste-portafolio"
        aria-hidden="true"
        className="bf-poste h-[18px]"
      />
      <header className="border-b border-[#101820]/10 dark:border-white/10">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-5 sm:px-8 lg:px-12">
          <div className="flex items-center gap-3">
            <div className="grid size-10 place-items-center rounded-full border border-[#E5283C]/50 text-[#E5283C]">
              <span className="font-['Barlow_Condensed'] font-bold uppercase text-lg">
                BF
              </span>
            </div>
            <div>
              <p className="text-sm font-semibold tracking-[0.08em] text-[#101820] dark:text-white">
                BARBERFLOW
              </p>
              <p className="text-[0.65rem] tracking-[0.22em] text-[#101820]/55 dark:text-white/45 uppercase">
                OS · Popayán
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => void logout()}
              className="rounded-full border border-[#101820]/15 dark:border-white/15 px-3 py-2.5 text-sm font-medium whitespace-nowrap text-[#101820]/75 dark:text-white/75 sm:px-4 sm:py-3 transition hover:border-[#E5283C]/60 hover:text-[#101820] dark:hover:text-white"
            >
              Cerrar sesión
            </button>
            <button
              type="button"
              onClick={() => setAbierto(true)}
              className="inline-flex items-center gap-2 rounded-full bg-[#E5283C] px-5 py-3 text-sm font-semibold text-white transition hover:bg-[#C93A4F]"
            >
              <Plus className="size-4" aria-hidden="true" />
              <span className="hidden sm:inline">Subir fotografía</span>
              <span className="sm:hidden">Subir</span>
            </button>
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-7xl px-5 pt-6 sm:px-8 lg:px-12">
        <PestanasBarbero />
      </div>

      <div className="mx-auto max-w-7xl px-5 py-12 sm:px-8 sm:py-16 lg:px-12 lg:py-20">
        <div className="mb-10 flex flex-col justify-between gap-6 sm:flex-row sm:items-end">
          <div>
            <p className="mb-4 flex items-center gap-3 text-xs font-semibold tracking-[0.22em] text-[#E5283C] uppercase">
              <span className="h-px w-8 bg-[#E5283C]" />
              Portafolio
            </p>
            <h1 className="max-w-2xl font-['Barlow_Condensed'] font-bold uppercase text-5xl leading-[0.95] tracking-[-0.03em] text-[#101820] dark:text-[#F7F1E8] sm:text-7xl">
              El arte está en <span className="text-[#E5283C] italic">el detalle.</span>
            </h1>
          </div>
          <div className="max-w-xs border-l border-[#101820]/15 dark:border-white/15 pl-5">
            <p className="text-sm leading-6 text-[#101820]/55 dark:text-white/55">
              Una selección de cortes, texturas y acabados creados por nuestro equipo en
              Popayán.
            </p>
            <p className="mt-3 text-xs font-medium tracking-[0.14em] text-[#101820]/55 dark:text-white/40 uppercase">
              {fotos.length} {fotos.length === 1 ? 'fotografía' : 'fotografías'}
            </p>
          </div>
        </div>

        {cargando && (
          <p
            role="status"
            className="py-20 text-center text-[#101820]/60 dark:text-white/60"
          >
            Cargando tu portafolio...
          </p>
        )}

        {!cargando && error && (
          <div
            role="alert"
            className="flex flex-col items-center gap-4 rounded-[2rem] border border-red-500/30 bg-red-500/10 px-6 py-14 text-center"
          >
            <p className="text-sm text-red-700 dark:text-red-200">{error}</p>
            {onReintentar && (
              <button
                type="button"
                onClick={onReintentar}
                className="rounded-full border border-[#101820]/20 dark:border-white/20 px-5 py-2 text-sm font-semibold text-[#101820] dark:text-white transition hover:border-[#E5283C]"
              >
                Reintentar
              </button>
            )}
          </div>
        )}

        {!cargando && !error && !foto && (
          <div className="flex flex-col items-center gap-4 rounded-[2rem] border border-dashed border-[#101820]/20 dark:border-white/20 px-6 py-20 text-center">
            <p className="font-['Barlow_Condensed'] font-bold uppercase text-3xl text-[#101820] dark:text-white">
              Aún no tienes fotografías
            </p>
            <p className="max-w-sm text-sm text-[#101820]/55 dark:text-white/55">
              Sube tus mejores cortes para que tus clientes vean tu trabajo.
            </p>
            <button
              type="button"
              onClick={() => setAbierto(true)}
              className="rounded-full bg-[#E5283C] px-6 py-3 text-sm font-semibold text-white transition hover:bg-[#C93A4F]"
            >
              Subir mi primera fotografía
            </button>
          </div>
        )}

        {foto && (
          <section
            aria-label="Carrusel de fotografías"
            className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]"
          >
            <div className="group relative w-full self-start overflow-hidden rounded-[2rem] border border-[#101820]/10 dark:border-white/10 bg-white dark:bg-[#16202B]">
              <div className="relative aspect-[4/3] w-full overflow-hidden sm:aspect-[16/10] lg:aspect-[16/9]">
                <img
                  src={foto.url}
                  alt={foto.alt}
                  className="absolute inset-0 size-full object-cover"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-black/85 via-transparent to-black/10" />
                <div className="absolute inset-x-0 bottom-0 flex items-end justify-between gap-6 p-6 sm:p-9">
                  <div>
                    <p className="mb-2 text-xs font-semibold tracking-[0.2em] text-[#E5283C] uppercase">
                      Trabajo destacado
                    </p>
                    <h2 className="font-['Barlow_Condensed'] font-bold uppercase text-3xl text-white sm:text-5xl">
                      {foto.titulo}
                    </h2>
                    {foto.precio && (
                      <p className="mt-2 text-lg font-semibold text-[#E5283C]">
                        {foto.precio}
                        {foto.duracion && (
                          <span className="ml-2 text-sm font-normal text-white/60">
                            · {foto.duracion}
                          </span>
                        )}
                      </p>
                    )}
                    <p className="mt-2 max-w-xl text-sm text-white/70">
                      {foto.descripcion}
                    </p>
                  </div>
                  <p className="hidden shrink-0 text-sm text-white/70 tabular-nums sm:block">
                    {String(actual + 1).padStart(2, '0')} /{' '}
                    {String(fotos.length).padStart(2, '0')}
                  </p>
                </div>
              </div>
              {(['Fotografía anterior', 'Fotografía siguiente'] as const).map(
                (label, i) => {
                  const Icono = i === 0 ? ChevronLeft : ChevronRight
                  return (
                    <button
                      key={label}
                      type="button"
                      aria-label={label}
                      onClick={() => mover(i === 0 ? -1 : 1)}
                      className={cn(
                        'absolute top-1/2 grid size-12 -translate-y-1/2 place-items-center rounded-full border border-white/20 bg-black/40 text-white backdrop-blur-md transition hover:bg-[#E5283C] hover:text-white',
                        i === 0 ? 'left-4' : 'right-4',
                      )}
                    >
                      <Icono className="size-5" aria-hidden="true" />
                    </button>
                  )
                },
              )}
            </div>

            <div
              aria-label="Miniaturas"
              className="grid grid-cols-2 content-start gap-3 sm:grid-cols-3 xl:grid-cols-2"
            >
              {fotos.map((f, i) => (
                <button
                  key={f.id}
                  type="button"
                  aria-label={`Ver ${f.titulo}`}
                  aria-pressed={i === actual}
                  onClick={() => setActual(i)}
                  className={cn(
                    'min-w-0 overflow-hidden rounded-2xl border text-left transition',
                    i === actual
                      ? 'border-[#E5283C] ring-1 ring-[#E5283C]'
                      : 'border-[#101820]/10 dark:border-white/10 hover:border-[#101820]/40 dark:hover:border-white/40',
                  )}
                >
                  <div className="relative aspect-[16/9] w-full overflow-hidden">
                    <img src={f.url} alt="" className="size-full object-cover" />
                    <span className="absolute inset-0 bg-black/10" />
                  </div>
                  <span className="block bg-white dark:bg-[#16202B] p-3">
                    <span className="block text-xs font-semibold text-[#101820] dark:text-white">
                      {f.titulo}
                      {f.precio && (
                        <span className="ml-2 font-medium text-[#E5283C]">
                          {f.precio}
                        </span>
                      )}
                    </span>
                    <span className="mt-1 block text-[0.68rem] leading-4 text-[#101820]/55 dark:text-white/50">
                      {f.descripcion}
                    </span>
                  </span>
                </button>
              ))}
            </div>
          </section>
        )}
      </div>

      {abierto && (
        <DialogoSubida
          onCerrar={() => setAbierto(false)}
          servicios={servicios}
          onUpload={onUpload}
        />
      )}
    </main>
  )
}

function DialogoSubida({
  onCerrar,
  servicios,
  onUpload,
}: {
  onCerrar: () => void
  servicios: ServicioOpcion[]
  onUpload: GaleriaPortafolioProps['onUpload']
}) {
  const [servicioId, setServicioId] = useState<number | undefined>(undefined)
  const [nota, setNota] = useState('')
  useEffect(() => {
    const alTeclear = (e: KeyboardEvent) => e.key === 'Escape' && onCerrar()
    document.addEventListener('keydown', alTeclear)
    return () => document.removeEventListener('keydown', alTeclear)
  }, [onCerrar])

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="subida-titulo"
      className="fixed inset-0 z-50 flex items-end justify-center bg-[#0B1118]/80 backdrop-blur-sm sm:items-center sm:p-6"
    >
      <div className="max-h-[94vh] w-full overflow-y-auto rounded-t-[2rem] border border-[#101820]/10 dark:border-white/10 bg-white dark:bg-[#16202B] shadow-2xl sm:max-w-2xl sm:rounded-[2rem]">
        <div className="flex items-start justify-between border-b border-[#101820]/10 dark:border-white/10 px-6 py-6 sm:px-8">
          <div>
            <p className="mb-2 text-xs font-semibold tracking-[0.2em] text-[#E5283C] uppercase">
              Portafolio
            </p>
            <h2
              id="subida-titulo"
              className="font-['Barlow_Condensed'] font-bold uppercase text-3xl text-[#101820] dark:text-white"
            >
              Publica tu trabajo
            </h2>
            <p className="mt-2 text-sm text-[#101820]/55 dark:text-white/55">
              Selecciona una o varias fotografías para añadirlas a tu portafolio.
            </p>
          </div>
          <button
            type="button"
            aria-label="Cerrar"
            onClick={onCerrar}
            className="grid size-10 shrink-0 place-items-center rounded-full border border-[#101820]/15 dark:border-white/15 text-[#101820]/70 dark:text-white/70 transition hover:border-[#101820]/40 dark:hover:border-white/40 hover:text-[#101820] dark:hover:text-white"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        </div>
        <div className="space-y-5 px-6 py-6 sm:px-8">
          {servicios.length === 0 ? (
            <p
              role="status"
              className="rounded-2xl border border-[#101820]/10 dark:border-white/10 bg-[#FAFAF8] dark:bg-[#101820] p-5 text-sm text-[#101820]/70 dark:text-white/70"
            >
              El administrador aún no te asignó servicios. Cuando lo haga podrás
              publicar fotos de esos cortes.
            </p>
          ) : (
            <>
              <div>
                <label
                  htmlFor="servicio-foto"
                  className="mb-2 block text-xs font-semibold tracking-[0.14em] text-[#101820]/60 dark:text-white/60 uppercase"
                >
                  ¿Qué corte muestra la foto?
                </label>
                <select
                  id="servicio-foto"
                  value={servicioId ?? ''}
                  onChange={(e) =>
                    setServicioId(e.target.value ? Number(e.target.value) : undefined)
                  }
                  className="w-full rounded-xl border border-[#101820]/15 dark:border-white/15 bg-[#FAFAF8] dark:bg-[#101820] px-4 py-3 text-sm text-[#101820] dark:text-white outline-none focus:border-[#E5283C]"
                >
                  <option value="">Elige un corte…</option>
                  {servicios.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.nombre} · {s.precio}
                    </option>
                  ))}
                </select>
                <p className="mt-2 text-xs text-[#101820]/55 dark:text-white/40">
                  El precio y la descripción los define el administrador en el catálogo.
                </p>
              </div>
              {servicioId !== undefined && (
                <>
                  <div>
                    <label
                      htmlFor="nota-foto"
                      className="mb-2 block text-xs font-semibold tracking-[0.14em] text-[#101820]/60 dark:text-white/60 uppercase"
                    >
                      Nota (opcional)
                    </label>
                    <input
                      id="nota-foto"
                      type="text"
                      maxLength={200}
                      value={nota}
                      onChange={(e) => setNota(e.target.value)}
                      placeholder="Ej.: degradado bajo con textura arriba"
                      className="w-full rounded-xl border border-[#101820]/15 dark:border-white/15 bg-[#FAFAF8] dark:bg-[#101820] px-4 py-3 text-sm text-[#101820] dark:text-white outline-none placeholder:text-[#101820]/40 dark:placeholder:text-white/30 focus:border-[#E5283C]"
                    />
                  </div>
                  <Dropzone
                    onUpload={(archivo, onProgress) =>
                      onUpload(archivo, onProgress, { servicioId, nota: nota.trim() })
                    }
                    onTerminado={onCerrar}
                  />
                </>
              )}
            </>
          )}
          <p className="text-xs text-[#101820]/55 dark:text-white/40">
            Las fotos se optimizan y se guardan de forma segura en tu portafolio.
          </p>
        </div>
      </div>
    </div>
  )
}
