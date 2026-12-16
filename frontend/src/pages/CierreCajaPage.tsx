import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { botonPrimario } from '@/components/booking/wizard/estilos'
import { formatearPrecio } from '@/components/booking/wizard/formato'
import { consultarCierre, type CierreCaja } from '@/lib/cierreCajaApi'

const diaLargo = new Intl.DateTimeFormat('es-CO', {
  timeZone: 'UTC',
  dateStyle: 'long',
})
const momento = new Intl.DateTimeFormat('es-CO', {
  timeZone: 'America/Bogota',
  dateStyle: 'medium',
  timeStyle: 'short',
})

function Reporte({ cierre }: { cierre: CierreCaja }) {
  return (
    <>
      <article
        aria-label="Reporte de cierre"
        className="rounded-2xl border border-[#101820]/15 bg-white p-8 text-[#101820] print:border-0 print:p-0"
      >
        <p className="text-sm font-semibold uppercase">{cierre.barberia}</p>
        <h1 className="text-2xl font-bold">Cierre de caja</h1>
        <p>{diaLargo.format(new Date(`${cierre.fecha}T00:00:00Z`))}</p>
        <p className="mt-1 text-sm text-[#101820]/60">
          Cerró {cierre.cerradoPor} · {momento.format(new Date(cierre.cerradoEn))}
        </p>

        <dl className="mt-6 grid gap-2 border-y border-[#101820]/15 py-4">
          <div className="flex justify-between">
            <dt>Cobros</dt>
            <dd className="tabular-nums">{cierre.cobros}</dd>
          </div>
          <div className="flex justify-between font-semibold">
            <dt>Ingresos</dt>
            <dd className="tabular-nums">{formatearPrecio(cierre.ingresos)}</dd>
          </div>
          <div className="flex justify-between pl-4 text-sm">
            <dt>Efectivo en caja</dt>
            <dd className="tabular-nums">{formatearPrecio(cierre.efectivo)}</dd>
          </div>
          <div className="flex justify-between pl-4 text-sm">
            <dt>Tarjeta</dt>
            <dd className="tabular-nums">{formatearPrecio(cierre.tarjeta)}</dd>
          </div>
          <div className="flex justify-between pl-4 text-sm">
            <dt>Abonos previos</dt>
            <dd className="tabular-nums">{formatearPrecio(cierre.abonos)}</dd>
          </div>
          <div className="flex justify-between">
            <dt>Comisiones liquidadas</dt>
            <dd className="tabular-nums">{formatearPrecio(cierre.comisiones)}</dd>
          </div>
        </dl>

        <h2 className="mt-6 font-semibold">Pago a barberos</h2>
        {cierre.porBarbero.length === 0 ? (
          <p className="mt-2 text-sm">No hubo comisiones por liquidar.</p>
        ) : (
          <ul className="mt-2 grid gap-1">
            {cierre.porBarbero.map((fila) => (
              <li key={fila.id} className="flex justify-between">
                <span>{fila.barbero}</span>
                <span className="tabular-nums">{formatearPrecio(fila.monto)}</span>
              </li>
            ))}
          </ul>
        )}
      </article>
      <div className="mt-5 flex justify-center print:hidden">
        <button type="button" onClick={() => window.print()} className={botonPrimario}>
          Imprimir o guardar como PDF
        </button>
      </div>
    </>
  )
}

function Contenido({ fecha }: { fecha: string }) {
  const [cierre, setCierre] = useState<CierreCaja | null>(null)
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let vigente = true
    consultarCierre(fecha)
      .then((datos) => {
        if (!vigente) return
        setCierre(datos)
        if (!datos) setError('La caja de ese día no se ha cerrado.')
      })
      .catch((fallo: unknown) => {
        if (vigente)
          setError(fallo instanceof Error ? fallo.message : 'No se pudo cargar.')
      })
      .finally(() => {
        if (vigente) setCargando(false)
      })
    return () => {
      vigente = false
    }
  }, [fecha])

  if (cargando) return <p role="status">Cargando el reporte…</p>
  if (!cierre) return <p role="alert">{error}</p>
  return <Reporte cierre={cierre} />
}

/** Ruta /admin/caja/cierre/:fecha: reporte imprimible del cierre (SCRUM-110). */
export function CierreCajaPage() {
  const { fecha = '' } = useParams()

  return (
    <main className="min-h-screen bg-app p-4 text-app-fg sm:p-8 print:min-h-0 print:bg-white print:p-0">
      <div className="mx-auto max-w-xl">
        <Link
          to="/admin/caja"
          className="mb-4 inline-block text-sm font-medium print:hidden"
        >
          ← Volver a la caja
        </Link>
        <Contenido key={fecha} fecha={fecha} />
      </div>
    </main>
  )
}

export default CierreCajaPage
