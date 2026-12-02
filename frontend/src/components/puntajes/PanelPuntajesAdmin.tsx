import { useEffect, useState, type ReactNode } from 'react'
import {
  listarPuntajesBarberos,
  listarPuntajesClientes,
  type NivelRiesgo,
} from '@/lib/puntajesApi'
import { cn } from '@/lib/utils'

const ESTILOS_NIVEL: Record<NivelRiesgo, string> = {
  Bajo: 'bg-emerald-500/15 text-emerald-700 border-emerald-500/30 dark:text-emerald-300',
  Medio: 'bg-amber-500/15 text-amber-800 border-amber-500/30 dark:text-amber-300',
  Alto: 'bg-rose-500/15 text-rose-700 border-rose-500/30 dark:text-rose-300',
}

type Carga<T> = { datos: T[] | null; error: string | null }

function useCarga<T>(cargar: () => Promise<T[]>): Carga<T> {
  const [estado, setEstado] = useState<Carga<T>>({ datos: null, error: null })

  useEffect(() => {
    let vigente = true
    cargar()
      .then((datos) => {
        if (vigente) setEstado({ datos, error: null })
      })
      .catch((e: unknown) => {
        if (vigente)
          setEstado({
            datos: null,
            error: e instanceof Error ? e.message : 'No se pudieron cargar los datos.',
          })
      })
    return () => {
      vigente = false
    }
  }, [cargar])

  return estado
}

function Tabla({ columnas, children }: { columnas: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-2xl border border-app-fg/10">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-app-fg/10 bg-app-fg/5">
          <tr>
            {columnas.map((columna) => (
              <th key={columna} className="px-4 py-3 font-semibold">
                {columna}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-app-fg/10">{children}</tbody>
      </table>
    </div>
  )
}

function Aviso({ carga, vacio }: { carga: Carga<unknown>; vacio: string }) {
  if (carga.error)
    return (
      <p role="alert" className="text-sm text-rose-700 dark:text-rose-300">
        {carga.error}
      </p>
    )
  return <p className="text-sm text-app-fg/65">{carga.datos ? vacio : 'Cargando…'}</p>
}

function Clientes() {
  const carga = useCarga(listarPuntajesClientes)
  const [filtro, setFiltro] = useState<'Todos' | NivelRiesgo>('Todos')
  const visibles = (carga.datos ?? []).filter(
    (c) => filtro === 'Todos' || c.nivel === filtro,
  )

  return (
    <div className="space-y-4">
      <label className="flex items-center gap-2 text-sm font-medium">
        Filtrar por nivel
        <select
          value={filtro}
          onChange={(e) => setFiltro(e.target.value as 'Todos' | NivelRiesgo)}
          className="rounded-xl border border-app-fg/20 bg-app px-3 py-1.5 text-sm text-app-fg"
        >
          {['Todos', 'Bajo', 'Medio', 'Alto'].map((opcion) => (
            <option key={opcion}>{opcion}</option>
          ))}
        </select>
      </label>
      {visibles.length === 0 ? (
        <Aviso carga={carga} vacio="No hay clientes para el nivel seleccionado." />
      ) : (
        <Tabla columnas={['Cliente', 'Puntaje', 'Nivel']}>
          {visibles.map((c) => (
            <tr key={c.id}>
              <td className="px-4 py-3 font-medium">{c.correo}</td>
              <td className="px-4 py-3 font-semibold">{c.puntaje}</td>
              <td className="px-4 py-3">
                <span
                  className={cn(
                    'inline-flex rounded-full border px-2.5 py-0.5 text-xs font-semibold',
                    ESTILOS_NIVEL[c.nivel],
                  )}
                >
                  {c.nivel}
                </span>
              </td>
            </tr>
          ))}
        </Tabla>
      )}
    </div>
  )
}

function Barberos() {
  const carga = useCarga(listarPuntajesBarberos)
  if (!carga.datos?.length)
    return <Aviso carga={carga} vacio="No hay barberos registrados." />

  return (
    <Tabla columnas={['Barbero', 'Puntaje', 'Nivel', 'Promedio', 'Calificaciones']}>
      {carga.datos.map((b) => (
        <tr key={b.id}>
          <td className="px-4 py-3 font-medium">{b.nombre}</td>
          <td className="px-4 py-3 font-semibold">{b.puntaje ?? '—'}</td>
          <td className="px-4 py-3">{b.nivel}</td>
          <td className="px-4 py-3">{b.promedio?.toFixed(1) ?? '—'}</td>
          <td className="px-4 py-3">{b.calificaciones}</td>
        </tr>
      ))}
    </Tabla>
  )
}

export function PanelPuntajesAdmin() {
  const [pestana, setPestana] = useState<'Clientes' | 'Barberos'>('Clientes')

  return (
    <section aria-label="Puntajes" className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-app-fg">Puntajes</h2>
          <p className="text-sm text-app-fg/65">
            Riesgo de ausencia de los clientes y reputación de los barberos.
          </p>
        </div>
        <div role="tablist" aria-label="Secciones de puntajes" className="flex gap-2">
          {(['Clientes', 'Barberos'] as const).map((nombre) => (
            <button
              key={nombre}
              type="button"
              role="tab"
              aria-selected={pestana === nombre}
              onClick={() => setPestana(nombre)}
              className={cn(
                'rounded-full px-4 py-2 text-sm font-medium transition',
                pestana === nombre
                  ? 'bg-brand text-brand-fg'
                  : 'border border-app-fg/15 text-app-fg/75 hover:bg-app-fg/5',
              )}
            >
              {nombre}
            </button>
          ))}
        </div>
      </div>
      {pestana === 'Clientes' ? <Clientes /> : <Barberos />}
    </section>
  )
}
