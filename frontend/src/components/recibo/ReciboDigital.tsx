import { Scissors } from 'lucide-react'
import { formatearPrecio } from '@/components/booking/wizard/formato'
import type { Recibo } from '@/lib/reciboApi'

const fechaYHora = new Intl.DateTimeFormat('es-CO', {
  timeZone: 'America/Bogota',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
})

const etiqueta = 'text-xs font-semibold tracking-wider text-[#101820]/55 uppercase'

/**
 * Recibo de un pago, reutilizable (SCRUM-98). Es un «papel»: se ve igual en modo
 * claro y oscuro para que en pantalla y al imprimir sea el mismo documento.
 */
export function ReciboDigital({ recibo }: { recibo: Recibo }) {
  const filas = [
    ['Cliente', recibo.cliente],
    ['Servicio', recibo.servicio],
    ['Barbero', recibo.barbero],
    ['Método de pago', recibo.metodo],
    ...(recibo.abono > 0
      ? [
          ['Abono previo', formatearPrecio(recibo.abono)],
          ['Pagado en caja', formatearPrecio(recibo.cobrado)],
        ]
      : []),
  ]

  return (
    <article
      aria-label={`Recibo ${recibo.codigo}`}
      className="mx-auto w-full max-w-md overflow-hidden rounded-2xl border border-[#101820]/15 bg-white text-left text-[#101820] shadow-xl shadow-[#101820]/10 print:max-w-sm print:shadow-none"
    >
      <div className="bf-poste h-[18px] print:hidden" aria-hidden="true" />

      <header className="flex flex-col items-center px-5 pt-5 pb-4 text-center">
        <span className="grid size-12 place-items-center rounded-lg border-2 border-[#101820]">
          <Scissors className="size-6" aria-hidden="true" />
        </span>
        <h2 className="mt-3 font-[Barlow_Condensed] text-2xl font-bold tracking-wide break-words uppercase">
          {recibo.barberia}
        </h2>
        <p className={`${etiqueta} mt-1`}>Recibo de pago</p>
        <p className="mt-2 font-[Barlow_Condensed] text-3xl font-bold tracking-wider text-[#B3263B]">
          {recibo.codigo}
        </p>
        <p data-testid="recibo-fecha" className="mt-1 text-sm text-[#101820]/70">
          <time dateTime={recibo.fechaPago}>
            {fechaYHora.format(new Date(recibo.fechaPago))}
          </time>
        </p>
      </header>

      <dl className="mx-5 divide-y divide-[#101820]/10 border-y border-dashed border-[#101820]/30 sm:mx-7">
        {filas.map(([nombre, valor]) => (
          <div key={nombre} className="flex items-baseline justify-between gap-4 py-3">
            <dt className={`${etiqueta} shrink-0`}>{nombre}</dt>
            <dd className="min-w-0 text-right text-sm font-semibold break-words">
              {valor}
            </dd>
          </div>
        ))}
      </dl>

      <footer className="flex flex-wrap items-center justify-between gap-4 px-5 py-5 sm:px-7">
        <div>
          <p className={etiqueta}>Total</p>
          <p
            data-testid="recibo-monto"
            className="font-[Barlow_Condensed] text-4xl font-bold tabular-nums"
          >
            {formatearPrecio(recibo.monto)}
          </p>
        </div>
        <p className="-rotate-6 rounded-lg border-[3px] border-double border-[#B3263B] px-4 py-1 font-[Barlow_Condensed] text-2xl font-bold tracking-[0.2em] text-[#B3263B] uppercase">
          Pagado
        </p>
      </footer>
    </article>
  )
}
