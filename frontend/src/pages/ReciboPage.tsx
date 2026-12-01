import '@fontsource-variable/inter'
import '@fontsource/barlow-condensed/600.css'
import '@fontsource/barlow-condensed/700.css'
import { ArrowLeft, Printer } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { botonPrimario, botonSecundario } from '@/components/booking/wizard/estilos'
import { Footer } from '@/components/layout/Footer'
import { Navbar } from '@/components/layout/Navbar'
import { ReciboDigital } from '@/components/recibo/ReciboDigital'
import { obtenerRecibo, ReciboError, type Recibo } from '@/lib/reciboApi'
import { useAuthStore } from '@/stores/useAuthStore'

const VOLVER = {
  admin: { to: '/admin', texto: 'Volver al panel' },
  cliente: { to: '/perfil', texto: 'Volver a mis citas' },
  barbero: { to: '/bienvenida', texto: 'Volver' },
}

type Estado =
  | { fase: 'cargando' }
  | { fase: 'error'; mensaje: string; reintentable: boolean }
  | { fase: 'listo'; recibo: Recibo }

function Contenido({ id }: { id: string }) {
  const [estado, setEstado] = useState<Estado>({ fase: 'cargando' })
  const [intento, setIntento] = useState(0)

  useEffect(() => {
    let vigente = true
    obtenerRecibo(id)
      .then((recibo) => {
        if (vigente) setEstado({ fase: 'listo', recibo })
      })
      .catch((e: unknown) => {
        if (!vigente) return
        setEstado({
          fase: 'error',
          mensaje: e instanceof Error ? e.message : 'No se pudo cargar el recibo.',
          reintentable: e instanceof ReciboError ? e.reintentable : true,
        })
      })
    return () => {
      vigente = false
    }
  }, [id, intento])

  if (estado.fase === 'cargando') {
    return (
      <p role="status" className="text-center text-sm opacity-60">
        Cargando el recibo…
      </p>
    )
  }

  if (estado.fase === 'error') {
    return (
      <div className="mx-auto max-w-md rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center dark:border-white/15 dark:bg-[#151915]">
        <p role="alert" className="text-sm font-semibold">
          {estado.mensaje}
        </p>
        {estado.reintentable && (
          <button
            type="button"
            onClick={() => {
              setEstado({ fase: 'cargando' })
              setIntento((n) => n + 1)
            }}
            className={`${botonSecundario} mt-4`}
          >
            Reintentar
          </button>
        )}
      </div>
    )
  }

  return (
    <>
      <ReciboDigital recibo={estado.recibo} />
      <div className="mt-5 flex justify-center print:hidden">
        <button
          type="button"
          onClick={() => window.print()}
          className={`${botonPrimario} w-full max-w-md`}
        >
          <Printer className="size-4" aria-hidden="true" />
          Imprimir o guardar como PDF
        </button>
      </div>
    </>
  )
}

/** Ruta /recibo/:id. El acceso al recibo lo decide el servidor (SCRUM-98). */
export function ReciboPage() {
  const { id = '' } = useParams()
  const rol = useAuthStore((s) => s.user?.role ?? 'cliente')
  const volver = VOLVER[rol]

  return (
    <div className="flex min-h-screen flex-col bg-[#FAFAF8] font-[Inter_Variable] text-[#101820] print:min-h-0 print:bg-white! dark:bg-[#101820] dark:text-[#F7F1E8]">
      <div className="print:hidden">
        <Navbar />
      </div>
      <main className="relative flex flex-1 justify-center overflow-hidden p-4 pb-24 sm:p-8 sm:pb-24 print:p-0">
        <div
          className="bf-patron-rayas pointer-events-none absolute inset-0 opacity-40 print:hidden"
          aria-hidden="true"
        />
        <div className="relative w-full max-w-3xl">
          <Link
            to={volver.to}
            className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-[#101820]/60 transition-colors hover:text-[#B3263B] print:hidden dark:text-[#F7F1E8]/60 dark:hover:text-[#E5283C]"
          >
            <ArrowLeft className="size-4" aria-hidden="true" />
            {volver.texto}
          </Link>
          <h1 className="sr-only">Recibo digital</h1>
          <Contenido key={id} id={id} />
        </div>
      </main>
      <div className="print:hidden">
        <Footer />
      </div>
    </div>
  )
}

export default ReciboPage
