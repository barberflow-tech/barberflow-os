import { useEffect, useMemo, useState } from 'react'
import {
  obtenerPuntajesAdmin,
  type BarberoPuntaje,
  type ClientePuntaje,
  type NivelRiesgo,
} from '@/lib/puntajesApi'
import { cn } from '@/lib/utils'

const ESTILOS_NIVEL: Record<NivelRiesgo, string> = {
  Bajo: 'bg-emerald-500/15 text-emerald-700 border-emerald-500/30 dark:text-emerald-300',
  Medio: 'bg-amber-500/15 text-amber-800 border-amber-500/30 dark:text-amber-300',
  Alto: 'bg-rose-500/15 text-rose-700 border-rose-500/30 dark:text-rose-300',
}

interface PanelPuntajesAdminProps {
  clientesIniciales?: ClientePuntaje[]
  barberosIniciales?: BarberoPuntaje[]
}

export function PanelPuntajesAdmin({
  clientesIniciales,
  barberosIniciales,
}: PanelPuntajesAdminProps) {
  const [pestana, setPestana] = useState<'clientes' | 'barberos'>('clientes')
  const [filtroNivel, setFiltroNivel] = useState<'Todos' | NivelRiesgo>('Todos')
  const [clientes, setClientes] = useState<ClientePuntaje[]>(clientesIniciales ?? [])
  const [barberos, setBarberos] = useState<BarberoPuntaje[]>(barberosIniciales ?? [])
  const [cargando, setCargando] = useState(!clientesIniciales && !barberosIniciales)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (clientesIniciales || barberosIniciales) return
    let activo = true
    setCargando(true)
    obtenerPuntajesAdmin()
      .then((data) => {
        if (!activo) return
        setClientes(data.clientes)
        setBarberos(data.barberos)
        setError(null)
      })
      .catch((err: unknown) => {
        if (!activo) return
        setError(err instanceof Error ? err.message : 'Error al cargar puntajes')
      })
      .finally(() => {
        if (activo) setCargando(false)
      })
    return () => {
      activo = false
    }
  }, [clientesIniciales, barberosIniciales])

  const clientesFiltrados = useMemo(() => {
    if (filtroNivel === 'Todos') return clientes
    return clientes.filter((c) => c.nivel === filtroNivel)
  }, [clientes, filtroNivel])

  return (
    <section aria-label="Puntajes" className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-app-fg">Puntajes</h2>
          <p className="text-sm text-app-fg/65">
            Seguimiento de puntaje y nivel de clientes, y reputación de barberos.
          </p>
        </div>

        <div role="tablist" aria-label="Secciones de puntajes" className="flex gap-2">
          <button
            type="button"
            role="tab"
            aria-selected={pestana === 'clientes'}
            onClick={() => setPestana('clientes')}
            className={cn(
              'rounded-full px-4 py-2 text-sm font-medium transition',
              pestana === 'clientes'
                ? 'bg-brand text-brand-fg'
                : 'border border-app-fg/15 text-app-fg/75 hover:bg-app-fg/5',
            )}
          >
            Clientes
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={pestana === 'barberos'}
            onClick={() => setPestana('barberos')}
            className={cn(
              'rounded-full px-4 py-2 text-sm font-medium transition',
              pestana === 'barberos'
                ? 'bg-brand text-brand-fg'
                : 'border border-app-fg/15 text-app-fg/75 hover:bg-app-fg/5',
            )}
          >
            Barberos
          </button>
        </div>
      </div>

      {cargando && (
        <p className="rounded-2xl border border-app-fg/10 p-6 text-sm text-app-fg/70">
          Cargando puntajes...
        </p>
      )}

      {error && (
        <p
          role="alert"
          className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-700 dark:text-rose-300"
        >
          {error}
        </p>
      )}

      {!cargando && !error && pestana === 'clientes' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="filtro-nivel-cliente" className="text-sm font-medium">
              Filtrar por nivel:
            </label>
            <select
              id="filtro-nivel-cliente"
              value={filtroNivel}
              onChange={(e) => setFiltroNivel(e.target.value as 'Todos' | NivelRiesgo)}
              className="rounded-xl border border-app-fg/20 bg-app px-3 py-1.5 text-sm text-app-fg"
            >
              <option value="Todos">Todos</option>
              <option value="Bajo">Bajo</option>
              <option value="Medio">Medio</option>
              <option value="Alto">Alto</option>
            </select>
          </div>

          {clientesFiltrados.length === 0 ? (
            <p className="rounded-2xl border border-app-fg/10 p-6 text-sm text-app-fg/65">
              No hay clientes para el nivel seleccionado.
            </p>
          ) : (
            <div className="overflow-x-auto rounded-2xl border border-app-fg/10">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-app-fg/10 bg-app-fg/5">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Cliente</th>
                    <th className="px-4 py-3 font-semibold">Puntaje</th>
                    <th className="px-4 py-3 font-semibold">Nivel</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-app-fg/10">
                  {clientesFiltrados.map((cliente) => (
                    <tr key={cliente.id}>
                      <td className="px-4 py-3">
                        <div className="font-medium">{cliente.nombre}</div>
                        <div className="text-xs text-app-fg/60">{cliente.correo}</div>
                      </td>
                      <td className="px-4 py-3 font-semibold">{cliente.puntaje}</td>
                      <td className="px-4 py-3">
                        <span
                          className={cn(
                            'inline-flex rounded-full border px-2.5 py-0.5 text-xs font-semibold',
                            ESTILOS_NIVEL[cliente.nivel],
                          )}
                        >
                          {cliente.nivel}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {!cargando && !error && pestana === 'barberos' && (
        <div className="space-y-4">
          {barberos.length === 0 ? (
            <p className="rounded-2xl border border-app-fg/10 p-6 text-sm text-app-fg/65">
              No hay barberos registrados.
            </p>
          ) : (
            <div className="overflow-x-auto rounded-2xl border border-app-fg/10">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-app-fg/10 bg-app-fg/5">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Barbero</th>
                    <th className="px-4 py-3 font-semibold">Reputación</th>
                    <th className="px-4 py-3 font-semibold">Promedio</th>
                    <th className="px-4 py-3 font-semibold">Calificaciones</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-app-fg/10">
                  {barberos.map((barbero) => (
                    <tr key={barbero.id}>
                      <td className="px-4 py-3 font-medium">{barbero.nombre}</td>
                      <td className="px-4 py-3">{barbero.reputacion}</td>
                      <td className="px-4 py-3 font-semibold">
                        {barbero.promedioCalificacion.toFixed(1)}
                      </td>
                      <td className="px-4 py-3">{barbero.totalCalificaciones}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  )
}