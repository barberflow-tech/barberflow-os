import { ReceiptText } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  botonPrimario,
  botonSecundario,
  titulo,
} from '@/components/booking/wizard/estilos'
import { CalificarCita } from '@/components/puntajes/CalificarCita'
import { formatearPrecio } from '@/components/booking/wizard/formato'
import { listarMisPagos, type MiPago } from '@/lib/misPagosApi'

const fechaDePago = new Intl.DateTimeFormat('es-CO', {
  timeZone: 'America/Bogota',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
})

type Estado =
  | { fase: 'cargando' }
  | { fase: 'error'; mensaje: string }
  | { fase: 'listo'; pagos: MiPago[] }

function TarjetaCitaPagada({ pago }: { pago: MiPago }) {
  return (
    <li className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5 dark:border-white/10 dark:bg-[#151915]">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className={`${titulo} text-xl leading-tight`}>{pago.servicio}</h3>
        <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-700 dark:bg-emerald-400/10 dark:text-emerald-300">
          Pagada
        </span>
      </div>

      <p className="mt-1 text-sm font-medium text-[#0B1B3A] dark:text-[#f4f1e9]">
        Pagada el{' '}
        <time dateTime={pago.fechaPago}>
          {fechaDePago.format(new Date(pago.fechaPago))}
        </time>
      </p>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm text-slate-500 dark:text-white/55">
          <span>{pago.codigo}</span>
          <span>{pago.metodo}</span>
          <span className="font-semibold text-[#0B1B3A] dark:text-[#f4f1e9]">
            {formatearPrecio(pago.monto)}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <CalificarCita citaId={pago.citaId} servicio={pago.servicio} />
          <Link
            to={`/recibo/${pago.id}`}
            aria-label={`Ver recibo ${pago.codigo}`}
            className={`${botonPrimario} h-10`}
          >
            <ReceiptText className="size-4" aria-hidden="true" />
            Ver recibo
          </Link>
        </div>
      </div>
    </li>
  )
}

/** Pestaña «Pagadas» de «Mis citas»: solo lectura, con enlace a cada recibo. */
export function CitasPagadas() {
  const [estado, setEstado] = useState<Estado>({ fase: 'cargando' })
  const [intento, setIntento] = useState(0)

  useEffect(() => {
    let vigente = true
    listarMisPagos()
      .then((pagos) => {
        if (vigente) setEstado({ fase: 'listo', pagos })
      })
      .catch((e: unknown) => {
        if (!vigente) return
        setEstado({
          fase: 'error',
          mensaje:
            e instanceof Error ? e.message : 'No se pudieron cargar tus citas pagadas.',
        })
      })
    return () => {
      vigente = false
    }
  }, [intento])

  if (estado.fase === 'cargando') {
    return (
      <p role="status" className="text-sm text-[#101820]/60 dark:text-[#F7F1E8]/60">
        Cargando citas…
      </p>
    )
  }

  if (estado.fase === 'error') {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <p role="alert" className="text-sm text-[#E5283C] dark:text-red-300">
          {estado.mensaje}
        </p>
        <button
          type="button"
          onClick={() => {
            setEstado({ fase: 'cargando' })
            setIntento((n) => n + 1)
          }}
          className={`${botonSecundario} h-10`}
        >
          Reintentar
        </button>
      </div>
    )
  }

  if (estado.pagos.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center dark:border-white/15 dark:bg-[#151915]">
        <p className={`${titulo} text-xl`}>No tienes citas pagadas</p>
        <p className="mt-1 text-sm text-slate-500 dark:text-white/55">
          Cuando pagues una cita en la barbería, aquí encontrarás su recibo.
        </p>
      </div>
    )
  }

  return (
    <ul className="space-y-4">
      {estado.pagos.map((pago) => (
        <TarjetaCitaPagada key={pago.id} pago={pago} />
      ))}
    </ul>
  )
}
