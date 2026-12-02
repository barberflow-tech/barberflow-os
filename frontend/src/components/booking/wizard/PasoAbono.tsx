import { CreditCard, ShieldCheck, TimerOff } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  consultarAbono,
  pagarAbono,
  type Abono,
  type EstadoAbono,
  type ResultadoPago,
} from '@/lib/abonoApi'
import type { CitaConfirmada } from '@/lib/reservaApi'
import { botonPrimario, botonSecundario } from './estilos'
import { fechaLarga, formatearPrecio } from './formato'

const SONDEO_MS = 5_000

type CitaConAbono = CitaConfirmada & { abono: Abono }

const MENSAJES_FINALES: Partial<
  Record<EstadoAbono, { titulo: string; detalle: string }>
> = {
  REJECTED: {
    titulo: 'Tu pago fue rechazado.',
    detalle:
      'No se cobró nada y la franja se liberó. Elige otro horario para intentarlo de nuevo.',
  },
  CANCELLED: {
    titulo: 'Cancelaste el pago.',
    detalle: 'La franja se liberó. Puedes elegir otro horario cuando quieras.',
  },
  EXPIRED: {
    titulo: 'El tiempo para pagar terminó.',
    detalle: 'La franja se liberó para otras personas. Elige otro horario.',
  },
}

function segundosRestantes(venceEn: string): number {
  return Math.max(0, Math.ceil((new Date(venceEn).getTime() - Date.now()) / 1000))
}

function comoReloj(segundos: number): string {
  const m = String(Math.floor(segundos / 60)).padStart(2, '0')
  const s = String(segundos % 60).padStart(2, '0')
  return `${m}:${s}`
}

/**
 * Paso extra de «Confirmar reserva» (HU-20, SCRUM-94): el cliente con RiskScore alto
 * paga un abono para asegurar su franja, que queda retenida hasta que vence.
 */
export function PasoAbono({
  cita,
  onAprobado,
  onOtroHorario,
}: {
  cita: CitaConAbono
  onAprobado: (cita: CitaConfirmada) => void
  onOtroHorario: () => void
}) {
  const { abono } = cita
  const [estadoServidor, setEstadoServidor] = useState<EstadoAbono>(abono.estado)
  const [restante, setRestante] = useState(() => segundosRestantes(abono.venceEn))
  const [pasarelaAbierta, setPasarelaAbierta] = useState(false)
  const [procesando, setProcesando] = useState(false)
  const [errorPago, setErrorPago] = useState('')
  const aprobado = useRef(false)

  // El tiempo agotado cuenta como expirado aunque el servidor aún no lo haya aplicado.
  const estado: EstadoAbono =
    estadoServidor === 'PENDING' && restante === 0 ? 'EXPIRED' : estadoServidor

  function aplicar(nuevo: EstadoAbono) {
    if (nuevo === 'APPROVED') {
      if (aprobado.current) return
      aprobado.current = true
      onAprobado({ ...cita, estado: 'CONFIRMED' })
      return
    }
    if (nuevo !== 'PENDING') setPasarelaAbierta(false)
    setEstadoServidor(nuevo)
  }

  useEffect(() => {
    if (estado !== 'PENDING') return
    const reloj = setInterval(() => setRestante(segundosRestantes(abono.venceEn)), 1000)
    return () => clearInterval(reloj)
  }, [estado, abono.venceEn])

  // El resultado también puede llegar por el webhook de la pasarela: se consulta.
  useEffect(() => {
    if (estado !== 'PENDING') return
    const controlador = new AbortController()
    const sondeo = setInterval(() => {
      consultarAbono(abono.referencia, controlador.signal)
        .then((nuevo) => {
          if (!controlador.signal.aborted && nuevo !== 'PENDING') aplicar(nuevo)
        })
        .catch(() => undefined) // el siguiente sondeo lo reintenta
    }, SONDEO_MS)
    return () => {
      controlador.abort()
      clearInterval(sondeo)
    }
    // `aplicar` solo usa refs y setters estables.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [estado, abono.referencia])

  async function pagar(resultado: ResultadoPago) {
    if (procesando) return
    setProcesando(true)
    setErrorPago('')
    try {
      aplicar(await pagarAbono(abono.referencia, resultado))
    } catch (fallo) {
      setErrorPago(
        fallo instanceof Error ? fallo.message : 'No se pudo procesar el pago.',
      )
    } finally {
      setProcesando(false)
    }
  }

  const porcentaje =
    cita.total > 0 ? Math.round((abono.monto / cita.total) * 100) : null
  const final = MENSAJES_FINALES[estado]

  if (final) {
    return (
      <div className="text-center">
        <div
          aria-hidden="true"
          className="mx-auto flex size-14 items-center justify-center rounded-full border-2 border-[#B3263B]/40 bg-[#B3263B]/10 text-[#B3263B] dark:text-[#E5283C]"
        >
          <TimerOff className="size-7" />
        </div>
        <div role="alert" className="mt-4">
          <p className="text-lg font-semibold">{final.titulo}</p>
          <p className="mx-auto mt-1 max-w-sm text-sm text-[#101820]/65 dark:text-[#F7F1E8]/65">
            {final.detalle}
          </p>
        </div>
        <div className="mt-6 flex flex-col justify-center gap-2 sm:flex-row">
          <Link to="/" className={botonSecundario}>
            Volver al inicio
          </Link>
          <button type="button" onClick={onOtroHorario} className={botonPrimario}>
            Elegir otro horario
          </button>
        </div>
      </div>
    )
  }

  return (
    <div>
      <div className="flex items-start gap-3 rounded-xl border border-[#C9A227]/40 bg-[#C9A227]/10 p-4 text-sm">
        <ShieldCheck className="mt-0.5 size-5 shrink-0 text-[#8a6d0a] dark:text-[#C9A227]" />
        <p>
          Tu puntaje de riesgo es {abono.puntaje} ({abono.nivel}): por eso pedimos un
          abono para asegurar tu espacio.
        </p>
      </div>

      <dl className="mt-5 space-y-2 rounded-2xl border border-dashed border-[#101820]/25 bg-[#101820] p-4 text-xs text-[#F7F1E8] dark:border-[#F7F1E8]/25 dark:bg-[#0B1117]">
        <div className="flex justify-between gap-4">
          <dt className="text-[#F7F1E8]/65">Servicio</dt>
          <dd className="font-semibold">{cita.servicio.nombre}</dd>
        </div>
        <div className="flex justify-between gap-4">
          <dt className="text-[#F7F1E8]/65">Profesional</dt>
          <dd className="font-semibold">{cita.barbero.nombre}</dd>
        </div>
        <div className="flex justify-between gap-4">
          <dt className="text-[#F7F1E8]/65">Fecha</dt>
          <dd className="font-semibold">
            {fechaLarga(cita.inicio.slice(0, 10))} · {cita.inicio.slice(11, 16)}
          </dd>
        </div>
        <div className="flex justify-between gap-4">
          <dt className="text-[#F7F1E8]/65">Total del servicio</dt>
          <dd className="font-semibold">{formatearPrecio(cita.total)}</dd>
        </div>
        <div className="flex items-baseline justify-between border-t border-dashed border-[#F7F1E8]/25 pt-2">
          <dt className="text-[#F7F1E8]/65">
            Abono a pagar
            {porcentaje !== null && (
              <span className="block text-[11px] text-[#F7F1E8]/45">
                {porcentaje} % del servicio
              </span>
            )}
          </dt>
          <dd
            data-testid="abono-monto"
            className="font-[Barlow_Condensed] text-2xl font-bold"
          >
            {formatearPrecio(abono.monto)}
          </dd>
        </div>
      </dl>

      <p className="mt-4 text-center text-sm text-[#101820]/65 dark:text-[#F7F1E8]/65">
        Tu franja queda retenida durante{' '}
        <span
          role="timer"
          aria-label="Tiempo restante"
          className="font-[Barlow_Condensed] text-lg font-bold tabular-nums text-[#B3263B] dark:text-[#E5283C]"
        >
          {comoReloj(restante)}
        </span>
        . Si no pagas a tiempo, se libera.
      </p>

      {!pasarelaAbierta ? (
        <div className="mt-5 flex justify-center">
          <button
            type="button"
            onClick={() => setPasarelaAbierta(true)}
            className={`${botonPrimario} w-full max-w-xs`}
          >
            Pagar abono
          </button>
        </div>
      ) : (
        <div
          role="dialog"
          aria-label="Pasarela de pagos (modo de pruebas)"
          className="mx-auto mt-5 max-w-sm rounded-2xl border border-[#101820]/15 bg-white p-5 text-[#101820] shadow-lg dark:border-[#F7F1E8]/15 dark:bg-[#0B1117] dark:text-[#F7F1E8]"
        >
          <div className="flex items-center gap-2">
            <CreditCard className="size-5" aria-hidden="true" />
            <p className="font-semibold">Pasarela de pagos</p>
            <span className="ml-auto rounded-full bg-[#C9A227]/20 px-2 py-0.5 text-[10px] font-bold tracking-wider text-[#8a6d0a] uppercase dark:text-[#C9A227]">
              Modo de pruebas
            </span>
          </div>
          <p className="mt-3 text-sm">
            Vas a pagar{' '}
            <strong className="tabular-nums">{formatearPrecio(abono.monto)}</strong>. No
            se realiza ningún cobro real: elige el resultado del pago.
          </p>
          <p className="mt-1 text-[11px] text-[#101820]/45 dark:text-[#F7F1E8]/45">
            Referencia {abono.referencia}
          </p>
          {errorPago && (
            <p
              role="alert"
              className="mt-3 text-sm font-semibold text-[#B3263B] dark:text-[#E5283C]"
            >
              {errorPago}
            </p>
          )}
          <div className="mt-4 grid gap-2">
            <button
              type="button"
              disabled={procesando}
              onClick={() => void pagar('APPROVED')}
              className={botonPrimario}
            >
              Aprobar pago
            </button>
            <button
              type="button"
              disabled={procesando}
              onClick={() => void pagar('REJECTED')}
              className={botonSecundario}
            >
              Rechazar pago
            </button>
            <button
              type="button"
              disabled={procesando}
              onClick={() => void pagar('CANCELLED')}
              className={botonSecundario}
            >
              Cancelar pago
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
