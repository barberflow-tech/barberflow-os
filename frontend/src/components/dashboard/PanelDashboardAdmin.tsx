import { useCallback, useEffect, useState } from 'react'
import { obtenerDashboard30Dias, type ResumenDashboard30Dias } from '@/lib/dashboardApi'

const ESTADO_INICIAL: ResumenDashboard30Dias = {
  disponible: true,
  periodoDias: 30,
  serviciosMasVendidos: [],
  ingresosPorMes: [],
  barberoMasProductivo: null,
  productividadBarberos: [],
}

export function PanelDashboardAdmin() {
  const [datos, setDatos] = useState<ResumenDashboard30Dias>(ESTADO_INICIAL)
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const cargarDashboard = useCallback(async () => {
    setCargando(true)
    setError(null)
    try {
      const resumen = await obtenerDashboard30Dias()
      setDatos(resumen)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo cargar el dashboard.')
    } finally {
      setCargando(false)
    }
  }, [])

  useEffect(() => {
    let activo = true

    async function iniciar() {
      setCargando(true)
      setError(null)
      try {
        const resumen = await obtenerDashboard30Dias()
        if (activo) setDatos(resumen)
      } catch (e) {
        if (activo) {
          setError(e instanceof Error ? e.message : 'No se pudo cargar el dashboard.')
        }
      } finally {
        if (activo) setCargando(false)
      }
    }

    void iniciar()
    return () => {
      activo = false
    }
  }, [])

  const maxVentas = Math.max(1, ...datos.serviciosMasVendidos.map((s) => s.cantidad))
  const maxIngresoMes = Math.max(1, ...datos.ingresosPorMes.map((m) => m.total))
  const maxBarbero = Math.max(
    1,
    ...datos.productividadBarberos.map((b) => b.serviciosCompletados),
  )

  return (
    <section className="space-y-6 p-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Dashboard analítico</h1>
          <p className="text-sm text-neutral-600">
            Indicadores de los últimos {datos.periodoDias} días para toma de decisiones.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void cargarDashboard()}
          className="rounded bg-black px-4 py-2 text-sm text-white"
        >
          Actualizar datos
        </button>
      </header>

      {error && (
        <div
          role="alert"
          className="rounded border border-red-300 bg-red-50 p-3 text-red-800"
        >
          {error}
        </div>
      )}

      {!cargando && !error && !datos.disponible && (
        <div
          role="status"
          className="rounded border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900"
        >
          El dashboard analítico aún no está disponible. Se activará en cuanto el
          servicio de reportes esté listo.
        </div>
      )}

      {cargando ? (
        <p>Cargando gráficos de los últimos 30 días...</p>
      ) : !datos.disponible ? null : (
        <div className="grid gap-6 md:grid-cols-3">
          {/* 1. Servicios más vendidos */}
          <article className="space-y-3 rounded border p-4">
            <h2 className="text-base font-semibold">Servicios más vendidos</h2>
            <div
              role="img"
              aria-label="Gráfico de servicios más vendidos en los últimos 30 días"
              className="space-y-3"
            >
              {datos.serviciosMasVendidos.length === 0 ? (
                <p className="text-sm text-neutral-500">
                  Sin datos registrados en los últimos 30 días.
                </p>
              ) : (
                datos.serviciosMasVendidos.map((item) => {
                  const ancho = Math.round((item.cantidad / maxVentas) * 100)
                  return (
                    <div key={item.servicio} className="space-y-1 text-sm">
                      <div className="flex justify-between">
                        <span>{item.servicio}</span>
                        <span className="font-medium">{item.cantidad}</span>
                      </div>
                      <div className="h-2.5 w-full rounded bg-neutral-200">
                        <div
                          className="h-2.5 rounded bg-neutral-900"
                          style={{ width: `${ancho}%` }}
                        />
                      </div>
                    </div>
                  )
                })
              )}
            </div>
          </article>

          {/* 2. Ingresos por mes */}
          <article className="space-y-3 rounded border p-4">
            <h2 className="text-base font-semibold">Ingresos por mes</h2>
            <div
              role="img"
              aria-label="Gráfico de ingresos por mes en los últimos 30 días"
              className="space-y-3"
            >
              {datos.ingresosPorMes.length === 0 ? (
                <p className="text-sm text-neutral-500">
                  Sin ingresos registrados en el periodo.
                </p>
              ) : (
                datos.ingresosPorMes.map((mesItem) => {
                  const ancho = Math.round((mesItem.total / maxIngresoMes) * 100)
                  return (
                    <div key={mesItem.mes} className="space-y-1 text-sm">
                      <div className="flex justify-between">
                        <span>{mesItem.mes}</span>
                        <span className="font-medium">
                          ${mesItem.total.toLocaleString('es-CO')}
                        </span>
                      </div>
                      <div className="h-2.5 w-full rounded bg-neutral-200">
                        <div
                          className="h-2.5 rounded bg-neutral-900"
                          style={{ width: `${ancho}%` }}
                        />
                      </div>
                    </div>
                  )
                })
              )}
            </div>
          </article>

          {/* 3. Barbero más productivo */}
          <article className="space-y-3 rounded border p-4">
            <h2 className="text-base font-semibold">Barbero más productivo</h2>
            {datos.barberoMasProductivo ? (
              <p className="rounded bg-neutral-100 p-2 text-sm font-medium">
                Destacado: {datos.barberoMasProductivo.barbero} (
                {datos.barberoMasProductivo.serviciosCompletados} servicios)
              </p>
            ) : (
              <p className="text-sm text-neutral-500">
                Sin productividad registrada en los últimos 30 días.
              </p>
            )}

            <div
              role="img"
              aria-label="Gráfico de barbero más productivo en los últimos 30 días"
              className="space-y-3"
            >
              {datos.productividadBarberos.map((barberoItem) => {
                const ancho = Math.round(
                  (barberoItem.serviciosCompletados / maxBarbero) * 100,
                )
                return (
                  <div key={barberoItem.barbero} className="space-y-1 text-sm">
                    <div className="flex justify-between">
                      <span>{barberoItem.barbero}</span>
                      <span className="font-medium">
                        {barberoItem.serviciosCompletados}
                      </span>
                    </div>
                    <div className="h-2.5 w-full rounded bg-neutral-200">
                      <div
                        className="h-2.5 rounded bg-neutral-900"
                        style={{ width: `${ancho}%` }}
                      />
                    </div>
                  </div>
                )
              })}
            </div>
          </article>
        </div>
      )}
    </section>
  )
}
