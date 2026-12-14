import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { botonPrimario, botonSecundario } from '@/components/booking/wizard/estilos'
import { formatearPrecio } from '@/components/booking/wizard/formato'
import { cerrarCaja, consultarCierre } from '@/lib/cierreCajaApi'

type Estado = 'consultando' | 'abierta' | 'confirmando' | 'cerrada' | 'sin-datos'

interface Props {
  fecha: string
  esHoy: boolean
  cobros: number
  total: number
  abonos: number
}

/** Botón «Cerrar caja» del historial, con resumen y confirmación (SCRUM-110). */
export function CierreDelDia({ fecha, esHoy, cobros, total, abonos }: Props) {
  const navegar = useNavigate()
  const [estado, setEstado] = useState<Estado>('consultando')
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  const reporte = `/admin/caja/cierre/${fecha}`

  useEffect(() => {
    let vigente = true
    consultarCierre(fecha)
      .then((cierre) => {
        if (vigente) setEstado(cierre ? 'cerrada' : 'abierta')
      })
      .catch((fallo: unknown) => {
        if (!vigente) return
        setEstado('sin-datos')
        setError(fallo instanceof Error ? fallo.message : '')
      })
    return () => {
      vigente = false
    }
  }, [fecha])

  async function confirmar() {
    setEnviando(true)
    setError('')
    try {
      await cerrarCaja(fecha)
      navegar(reporte)
    } catch (fallo) {
      setError(fallo instanceof Error ? fallo.message : 'No se pudo cerrar la caja.')
      setEnviando(false)
    }
  }

  if (estado === 'consultando') return null

  return (
    <div className="mb-5">
      {error && (
        <p role="alert" className="mb-3 text-sm font-semibold">
          {error}
        </p>
      )}
      {estado === 'cerrada' && (
        <p className="flex flex-wrap items-center gap-3 text-sm font-semibold">
          Caja cerrada
          <Link to={reporte} className={botonSecundario}>
            Ver reporte
          </Link>
        </p>
      )}
      {estado === 'abierta' && (
        <button
          type="button"
          onClick={() => setEstado('confirmando')}
          className={botonPrimario}
        >
          Cerrar caja
        </button>
      )}
      {estado === 'confirmando' && (
        <div
          role="group"
          aria-label="Confirmar cierre"
          className="rounded-2xl border border-brand/40 bg-brand/5 p-5"
        >
          <p className="font-semibold">
            Vas a cerrar {cobros} {cobros === 1 ? 'cobro' : 'cobros'} por{' '}
            {formatearPrecio(total)}.
          </p>
          {abonos > 0 && (
            <p className="mt-2 text-sm font-semibold">
              De ese total, {formatearPrecio(abonos)} ya estaban abonados: en caja
              entraron {formatearPrecio(total - abonos)}.
            </p>
          )}
          <p className="mt-2 text-sm text-app-fg/70">
            Las comisiones de esos cobros quedan liquidadas y el cierre no se puede
            deshacer.
            {esHoy && ' Después no podrás registrar más cobros hoy.'}
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <button
              type="button"
              disabled={enviando}
              onClick={() => void confirmar()}
              className={botonPrimario}
            >
              {enviando ? 'Cerrando…' : 'Confirmar cierre'}
            </button>
            <button
              type="button"
              disabled={enviando}
              onClick={() => {
                setError('')
                setEstado('abierta')
              }}
              className={botonSecundario}
            >
              Cancelar
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
