import { useState } from 'react'
import type { CitaClienteItem } from '@/lib/puntajesApi'
import { CalificarCitaModal } from './CalificarCitaModal'

interface ListaMisCitasProps {
  citasIniciales: CitaClienteItem[]
}

export function ListaMisCitas({ citasIniciales }: ListaMisCitasProps) {
  const [citas, setCitas] = useState<CitaClienteItem[]>(citasIniciales)
  const [citaActivaId, setCitaActivaId] = useState<string | null>(null)

  function marcarCalificada(citaId: string, estrellas: number, comentario?: string) {
    setCitas((prev) =>
      prev.map((c) =>
        c.id === citaId ? { ...c, calificada: true, calificacion: estrellas, comentario } : c,
      ),
    )
  }

  return (
    <div className="space-y-3" aria-label="Mis citas">
      {citas.map((cita) => {
        const puedeCalificar = cita.estado === 'completada' && !cita.calificada
        return (
          <div
            key={cita.id}
            className="rounded-2xl border border-app-fg/15 bg-app p-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-semibold text-app-fg">{cita.servicio}</p>
                <p className="text-xs text-app-fg/65">
                  {cita.barbero} · {cita.fecha} · Estado: {cita.estado}
                </p>
              </div>

              {puedeCalificar && (
                <button
                  type="button"
                  onClick={() => setCitaActivaId(cita.id)}
                  className="rounded-xl bg-brand px-3.5 py-1.5 text-xs font-bold text-brand-fg"
                >
                  Calificar
                </button>
              )}

              {cita.calificada && cita.calificacion && (
                <span className="text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                  Calificada: {cita.calificacion} ★
                </span>
              )}
            </div>

            {citaActivaId === cita.id && puedeCalificar && (
              <CalificarCitaModal
                cita={cita}
                onClose={() => setCitaActivaId(null)}
                onCalificada={marcarCalificada}
              />
            )}
          </div>
        )
      })}
    </div>
  )
}