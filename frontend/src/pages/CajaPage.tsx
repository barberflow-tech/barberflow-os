import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { AdminShell } from '@/components/admin/AdminShell'
import { CierreDelDia } from '@/components/caja/CierreDelDia'
import { formatearPrecio } from '@/components/booking/wizard/formato'
import {
  cobrarCita,
  CajaError,
  listarPorCobrar,
  resumirPagos,
  type CitaPorCobrar,
  type MetodoPago,
  type PagoRegistrado,
  type ResumenDelDia,
} from '@/lib/cajaApi'

const hora = new Intl.DateTimeFormat('es-CO', {
  timeZone: 'America/Bogota',
  hour: 'numeric',
  minute: '2-digit',
})
const diaYHora = new Intl.DateTimeFormat('es-CO', {
  timeZone: 'America/Bogota',
  day: 'numeric',
  month: 'short',
  hour: 'numeric',
  minute: '2-digit',
})

/** Hoy en Bogotá como YYYY-MM-DD (el día de caja de la barbería). */
function hoy(): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Bogota' }).format(
    new Date(),
  )
}

/** Día de Bogotá (YYYY-MM-DD) en que empieza una cita. */
function diaDe(iso: string): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Bogota' }).format(
    new Date(iso),
  )
}

const METODOS: { valor: MetodoPago; etiqueta: string }[] = [
  { valor: 'CASH', etiqueta: 'Efectivo' },
  { valor: 'CARD', etiqueta: 'Tarjeta' },
]

const boton =
  'inline-flex items-center justify-center rounded-full px-5 py-2.5 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-50'
const botonPrimario = `${boton} bg-brand text-brand-fg hover:bg-brand-hover`
const botonSecundario = `${boton} border border-app-fg/20 text-app-fg hover:border-brand/60`
const tarjeta = 'rounded-2xl border border-app-fg/10 bg-app-fg/[0.03] p-5'
const campo =
  'w-full rounded-xl border border-app-fg/20 bg-transparent px-4 py-2.5 text-sm outline-none focus:border-brand'

function FiltroFecha({
  etiqueta,
  valor,
  onChange,
  max,
}: {
  etiqueta: string
  valor: string
  onChange: (valor: string) => void
  max?: string
}) {
  return (
    <label className="ml-auto flex items-center gap-2 text-sm font-semibold">
      {etiqueta}
      <input
        type="date"
        value={valor}
        max={max}
        onChange={(evento) => onChange(evento.target.value)}
        className="h-10 rounded-xl border border-app-fg/20 bg-transparent px-3 text-sm font-normal outline-none focus:border-brand"
      />
    </label>
  )
}

type Pestana = 'por-cobrar' | 'historial'

function mensajeDe(fallo: unknown, porDefecto: string): string {
  return fallo instanceof Error ? fallo.message : porDefecto
}

function PorCobrar() {
  const [citas, setCitas] = useState<CitaPorCobrar[]>([])
  const [cargando, setCargando] = useState(true)
  const [errorLista, setErrorLista] = useState('')
  const [intento, setIntento] = useState(0)
  const [filtroDia, setFiltroDia] = useState('')
  const [seleccion, setSeleccion] = useState<number | null>(null)
  const [metodo, setMetodo] = useState<MetodoPago>('CASH')
  const [referencia, setReferencia] = useState('')
  const [cobrando, setCobrando] = useState(false)
  const [errorCobro, setErrorCobro] = useState('')
  const [pagada, setPagada] = useState<PagoRegistrado | null>(null)
  const enviando = useRef(false)

  useEffect(() => {
    const controlador = new AbortController()
    listarPorCobrar(controlador.signal)
      .then((lista) => {
        if (controlador.signal.aborted) return
        setCitas(lista)
        setSeleccion((actual) =>
          lista.some((cita) => cita.id === actual) ? actual : null,
        )
      })
      .catch((fallo: unknown) => {
        if (!controlador.signal.aborted)
          setErrorLista(mensajeDe(fallo, 'No se pudo cargar la lista de cobros.'))
      })
      .finally(() => {
        if (!controlador.signal.aborted) setCargando(false)
      })
    return () => controlador.abort()
  }, [intento])

  function recargar() {
    setCargando(true)
    setErrorLista('')
    setIntento((n) => n + 1)
  }

  const visibles = filtroDia
    ? citas.filter((cita) => diaDe(cita.inicio) === filtroDia)
    : citas
  const citaElegida = visibles.find((cita) => cita.id === seleccion) ?? null

  function elegir(id: number) {
    setSeleccion(id)
    setMetodo('CASH')
    setReferencia('')
    setErrorCobro('')
  }

  async function cobrar() {
    if (!citaElegida || enviando.current) return
    enviando.current = true
    setCobrando(true)
    setErrorCobro('')
    setPagada(null)
    try {
      const pago = await cobrarCita({
        citaId: citaElegida.id,
        metodo,
        referencia,
      })
      setCitas((lista) => lista.filter((cita) => cita.id !== citaElegida.id))
      setSeleccion(null)
      setReferencia('')
      setPagada(pago)
    } catch (fallo) {
      setErrorCobro(mensajeDe(fallo, 'No se pudo registrar el cobro.'))
      // Si la cita ya no se puede cobrar, la lista quedó desactualizada.
      if (fallo instanceof CajaError && fallo.cobroResuelto) recargar()
    } finally {
      enviando.current = false
      setCobrando(false)
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
      <div>
        {pagada && (
          <div
            role="status"
            className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-brand/50 bg-brand/10 p-4"
          >
            <p className="text-sm">
              <strong className="font-semibold">Pagada</strong> · recibo {pagada.codigo}{' '}
              · {formatearPrecio(pagada.cobrado)} ({pagada.metodo})
              {pagada.abono > 0 && ` · abono previo ${formatearPrecio(pagada.abono)}`}
            </p>
            <Link to={`/recibo/${pagada.id}`} className={botonPrimario}>
              Ver recibo
            </Link>
          </div>
        )}
        {errorCobro && (
          <p role="alert" className="mb-4 text-sm font-semibold text-brand">
            {errorCobro}
          </p>
        )}
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <p className="text-sm text-app-fg/60">
            {filtroDia
              ? `${visibles.length} de ${citas.length} por cobrar`
              : `${citas.length} por cobrar`}
          </p>
          <FiltroFecha
            etiqueta="Fecha de la cita"
            valor={filtroDia}
            onChange={setFiltroDia}
          />
          {filtroDia && (
            <button
              type="button"
              onClick={() => setFiltroDia('')}
              className="text-sm font-semibold text-brand underline"
            >
              Ver todas
            </button>
          )}
        </div>
        {cargando && <p role="status">Cargando servicios por cobrar…</p>}
        {errorLista && (
          <div className={tarjeta}>
            <p role="alert" className="text-sm font-semibold">
              {errorLista}
            </p>
            <button
              type="button"
              onClick={recargar}
              className={`${botonSecundario} mt-3`}
            >
              Reintentar
            </button>
          </div>
        )}
        {!cargando && !errorLista && visibles.length === 0 && (
          <p className="text-app-fg/60">
            {filtroDia
              ? 'No hay servicios por cobrar en esta fecha.'
              : 'No hay servicios por cobrar.'}
          </p>
        )}
        {visibles.length > 0 && (
          <ul className="grid gap-3" aria-label="Servicios por cobrar">
            {visibles.map((cita) => (
              <li key={cita.id}>
                <button
                  type="button"
                  aria-pressed={seleccion === cita.id}
                  onClick={() => elegir(cita.id)}
                  className={`flex w-full flex-wrap items-center justify-between gap-3 rounded-2xl border p-4 text-left transition ${
                    seleccion === cita.id
                      ? 'border-brand bg-brand/10'
                      : 'border-app-fg/10 bg-app-fg/[0.03] hover:border-brand/50'
                  }`}
                >
                  <span>
                    <span className="block font-semibold">{cita.cliente}</span>
                    <span className="block text-sm text-app-fg/60">
                      {cita.servicio} · {cita.barbero} ·{' '}
                      <time dateTime={cita.inicio}>
                        {hora.format(new Date(cita.inicio))}
                      </time>
                    </span>
                  </span>
                  <span className="text-right">
                    <span className="block font-semibold tabular-nums">
                      {formatearPrecio(cita.porCobrar)}
                    </span>
                    {cita.abono > 0 && (
                      <span className="block text-xs text-app-fg/60 tabular-nums">
                        Abonó {formatearPrecio(cita.abono)}
                      </span>
                    )}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <section aria-label="Cobro" className={`${tarjeta} self-start`}>
        {citaElegida ? (
          <form
            onSubmit={(evento) => {
              evento.preventDefault()
              void cobrar()
            }}
            className="grid gap-5"
          >
            <div>
              <p className="text-xs font-semibold tracking-[0.18em] text-app-fg/50 uppercase">
                Total a cobrar
              </p>
              <p
                data-testid="caja-total"
                className="font-['Playfair_Display',serif] text-4xl tabular-nums"
              >
                {formatearPrecio(citaElegida.porCobrar)}
              </p>
              <p className="mt-1 text-sm text-app-fg/60">
                {citaElegida.cliente} · {citaElegida.servicio}
              </p>
              {citaElegida.abono > 0 && (
                <dl className="mt-3 grid gap-1 border-t border-app-fg/10 pt-3 text-sm">
                  <div className="flex justify-between gap-3">
                    <dt>Servicio</dt>
                    <dd className="tabular-nums">
                      {formatearPrecio(citaElegida.precio)}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt>Abono ya pagado</dt>
                    <dd className="tabular-nums">
                      −{formatearPrecio(citaElegida.abono)}
                    </dd>
                  </div>
                </dl>
              )}
              {citaElegida.porCobrar === 0 && (
                <p className="mt-3 text-sm font-semibold">
                  El abono cubre todo el servicio: no recibas dinero.
                </p>
              )}
            </div>

            <fieldset className="grid gap-2">
              <legend className="mb-1 text-sm font-semibold">Método de pago</legend>
              <div className="flex gap-3">
                {METODOS.map(({ valor, etiqueta }) => (
                  <label
                    key={valor}
                    className={`flex flex-1 cursor-pointer items-center justify-center gap-2 rounded-xl border border-app-fg/20 px-4 py-2.5 text-sm font-medium has-[:checked]:border-brand has-[:checked]:bg-brand/10`}
                  >
                    <input
                      type="radio"
                      name="metodo"
                      value={valor}
                      checked={metodo === valor}
                      onChange={() => {
                        setMetodo(valor)
                        if (valor !== 'CARD') setReferencia('')
                      }}
                      className="accent-brand"
                    />
                    {etiqueta}
                  </label>
                ))}
              </div>
            </fieldset>

            {metodo === 'CARD' && (
              <label className="grid gap-1.5 text-sm font-semibold">
                Referencia
                <input
                  type="text"
                  value={referencia}
                  maxLength={60}
                  onChange={(evento) => setReferencia(evento.target.value)}
                  placeholder="Número de autorización (opcional)"
                  className={`${campo} font-normal`}
                />
              </label>
            )}

            <button type="submit" disabled={cobrando} className={botonPrimario}>
              {cobrando ? 'Cobrando…' : 'Cobrar'}
            </button>
          </form>
        ) : (
          <p className="text-sm text-app-fg/60">
            Selecciona un servicio de la lista para cobrarlo.
          </p>
        )}
      </section>
    </div>
  )
}

function contarCobros(cantidad: number): string {
  return `${cantidad} ${cantidad === 1 ? 'cobro' : 'cobros'}`
}

function Historial() {
  const [fecha, setFecha] = useState(hoy)
  const [resumen, setResumen] = useState<ResumenDelDia | null>(null)
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [intento, setIntento] = useState(0)

  useEffect(() => {
    const controlador = new AbortController()
    resumirPagos(fecha, controlador.signal)
      .then((datos) => {
        if (!controlador.signal.aborted) setResumen(datos)
      })
      .catch((fallo: unknown) => {
        if (!controlador.signal.aborted)
          setError(mensajeDe(fallo, 'No se pudo cargar el historial de cobros.'))
      })
      .finally(() => {
        if (!controlador.signal.aborted) setCargando(false)
      })
    return () => controlador.abort()
  }, [fecha, intento])

  function consultar(nuevaFecha: string) {
    // Un campo de fecha vacío (a medio escribir) no es una consulta válida.
    if (!nuevaFecha) return
    setCargando(true)
    setError('')
    setFecha(nuevaFecha)
  }

  const listo = !cargando && !error && resumen !== null
  const pagos = resumen?.cobros ?? []

  return (
    <div>
      <div className="mb-5 flex flex-wrap items-center gap-4">
        {listo && pagos.length > 0 && (
          <p className="text-sm text-app-fg/60">
            {contarCobros(resumen.cantidad)} · total del día
            <span
              data-testid="historial-total"
              className="block font-['Playfair_Display',serif] text-3xl text-app-fg tabular-nums"
            >
              {formatearPrecio(resumen.total)}
            </span>
          </p>
        )}
        <FiltroFecha etiqueta="Fecha" valor={fecha} max={hoy()} onChange={consultar} />
      </div>

      {listo && pagos.length > 0 && (
        <dl
          role="group"
          aria-label="Totales por método"
          className="mb-5 grid gap-3 sm:grid-cols-2"
        >
          {resumen.porMetodo.map(({ metodo, cantidad, total }) => (
            <div key={metodo} className={tarjeta}>
              <dt className="text-sm text-app-fg/60">
                {METODOS.find(({ valor }) => valor === metodo)?.etiqueta ?? metodo} ·{' '}
                {contarCobros(cantidad)}
              </dt>
              <dd className="text-xl font-semibold tabular-nums">
                {formatearPrecio(total)}
              </dd>
            </div>
          ))}
          {resumen.abonos > 0 && (
            <div className={tarjeta}>
              <dt className="text-sm text-app-fg/60">Abonos previos</dt>
              <dd className="text-xl font-semibold tabular-nums">
                {formatearPrecio(resumen.abonos)}
              </dd>
            </div>
          )}
        </dl>
      )}

      {listo && pagos.length > 0 && (
        <CierreDelDia
          key={fecha}
          fecha={fecha}
          esHoy={fecha === hoy()}
          cobros={resumen.cantidad}
          total={resumen.total}
          abonos={resumen.abonos}
        />
      )}

      {cargando && <p role="status">Cargando historial…</p>}
      {error && (
        <div className={tarjeta}>
          <p role="alert" className="text-sm font-semibold">
            {error}
          </p>
          <button
            type="button"
            onClick={() => {
              setCargando(true)
              setError('')
              setIntento((n) => n + 1)
            }}
            className={`${botonSecundario} mt-3`}
          >
            Reintentar
          </button>
        </div>
      )}
      {listo && pagos.length === 0 && (
        <p className="text-app-fg/60">No hay cobros en esta fecha.</p>
      )}
      {listo && pagos.length > 0 && (
        <ul className="grid gap-3" aria-label="Cobros del día">
          {pagos.map((pago) => (
            <li
              key={pago.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-app-fg/10 bg-app-fg/[0.03] p-4"
            >
              <div>
                <p className="font-semibold">
                  {pago.codigo} · {pago.cliente}
                </p>
                <p className="text-sm text-app-fg/60">
                  {pago.servicio} ·{' '}
                  <time dateTime={pago.fechaPago}>
                    {diaYHora.format(new Date(pago.fechaPago))}
                  </time>{' '}
                  · {pago.metodo}
                  {pago.referencia && ` · ref. ${pago.referencia}`}
                </p>
                {pago.abono > 0 && (
                  <p className="text-sm text-app-fg/60">
                    Abono previo {formatearPrecio(pago.abono)} · en caja{' '}
                    {formatearPrecio(pago.cobrado)}
                  </p>
                )}
                <p className="text-sm text-app-fg/60">Cobró {pago.cobradoPor}</p>
              </div>
              <div className="flex items-center gap-4">
                <span className="font-semibold tabular-nums">
                  {formatearPrecio(pago.monto)}
                </span>
                <Link to={`/recibo/${pago.id}`} className={botonSecundario}>
                  Ver recibo
                </Link>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/** Ruta /admin/caja: cobro de servicios finalizados e historial de cobros (SCRUM-77). */
export function CajaPage() {
  const [pestana, setPestana] = useState<Pestana>('por-cobrar')

  const pestanas: { id: Pestana; etiqueta: string }[] = [
    { id: 'por-cobrar', etiqueta: 'Por cobrar' },
    { id: 'historial', etiqueta: 'Historial' },
  ]

  return (
    <AdminShell>
      <p className="mb-4 flex items-center gap-3 text-xs font-semibold tracking-[0.22em] text-brand uppercase">
        <span className="h-px w-8 bg-brand" />
        Punto de venta
      </p>
      <h1 className="font-['Playfair_Display',serif] text-4xl leading-tight sm:text-5xl">
        Caja
      </h1>
      <p className="mt-3 max-w-xl text-app-fg/60">
        Cobra los servicios finalizados y consulta los cobros registrados.
      </p>

      <div
        role="tablist"
        aria-label="Secciones de la caja"
        className="mt-8 mb-6 flex gap-2"
      >
        {pestanas.map(({ id, etiqueta }) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`caja-tab-${id}`}
            aria-selected={pestana === id}
            aria-controls={`caja-panel-${id}`}
            onClick={() => setPestana(id)}
            className={`rounded-full px-5 py-2 text-sm font-medium transition ${
              pestana === id
                ? 'bg-brand text-brand-fg'
                : 'text-app-fg/65 hover:bg-app-fg/5 hover:text-app-fg'
            }`}
          >
            {etiqueta}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`caja-panel-${pestana}`}
        aria-labelledby={`caja-tab-${pestana}`}
      >
        {/* Se conserva montada para no perder el aviso «Pagada» al ver el historial. */}
        <div hidden={pestana !== 'por-cobrar'}>
          <PorCobrar />
        </div>
        {/* Al abrirlo se vuelve a consultar, así incluye los cobros recién hechos. */}
        {pestana === 'historial' && <Historial />}
      </div>
    </AdminShell>
  )
}

export default CajaPage
