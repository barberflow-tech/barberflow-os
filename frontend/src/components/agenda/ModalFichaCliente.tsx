import { useEffect, useState } from 'react'
import {
  agregarNotaCliente,
  obtenerFichaCliente,
  type FichaCliente,
} from '@/lib/preferenciasClienteApi'

interface ModalFichaClienteProps {
  clienteId: string | number
  nombreCliente: string
  onCerrar: () => void
}

export function ModalFichaCliente({
  clienteId,
  nombreCliente,
  onCerrar,
}: ModalFichaClienteProps) {
  const [ficha, setFicha] = useState<FichaCliente | null>(null)
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [nuevaNota, setNuevaNota] = useState('')
  const [guardando, setGuardando] = useState(false)

  useEffect(() => {
    let activo = true

    async function cargar() {
      setCargando(true)
      setError(null)
      try {
        const datos = await obtenerFichaCliente(clienteId, nombreCliente)
        if (activo) setFicha(datos)
      } catch (e) {
        if (activo) {
          setError(
            e instanceof Error ? e.message : 'No se pudo cargar la ficha del cliente.',
          )
        }
      } finally {
        if (activo) setCargando(false)
      }
    }

    void cargar()
    return () => {
      activo = false
    }
  }, [clienteId, nombreCliente])

  async function manejarGuardarNota(e: React.FormEvent) {
    e.preventDefault()
    const limpia = nuevaNota.trim()
    if (!limpia) {
      setError('Escribe una nota antes de guardar.')
      return
    }

    setError(null)
    setGuardando(true)
    try {
      const creada = await agregarNotaCliente(clienteId, limpia)
      setFicha((prev) => {
        if (!prev) {
          return {
            clienteId,
            nombre: nombreCliente,
            historial: [],
            notas: [creada],
          }
        }
        return {
          ...prev,
          notas: [...prev.notas, creada],
        }
      })
      setNuevaNota('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No se pudo guardar la nota.')
    } finally {
      setGuardando(false)
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Ficha de ${nombreCliente}`}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div className="w-full max-w-lg space-y-5 rounded bg-white p-6 shadow-lg dark:bg-neutral-900">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-xl font-bold">
            Ficha del cliente: {ficha?.nombre ?? nombreCliente}
          </h2>
          <button
            type="button"
            onClick={onCerrar}
            className="rounded border px-3 py-1 text-sm"
          >
            Cerrar
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded border border-red-300 bg-red-50 p-3 text-sm text-red-800"
          >
            {error}
          </div>
        )}

        {cargando ? (
          <p className="text-sm">Cargando historial y notas...</p>
        ) : (
          <>
            <div className="space-y-2">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-neutral-500">
                Historial de servicios
              </h3>
              {ficha && ficha.historial.length > 0 ? (
                <ul className="divide-y rounded border text-sm">
                  {ficha.historial.map((item) => (
                    <li
                      key={String(item.id)}
                      className="flex items-center justify-between gap-2 p-2.5"
                    >
                      <span>{item.servicio}</span>
                      <span className="text-neutral-600">{item.fecha}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-neutral-500">
                  No hay visitas anteriores registradas.
                </p>
              )}
            </div>

            <div className="space-y-2">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-neutral-500">
                Notas internas
              </h3>
              {ficha && ficha.notas.length > 0 ? (
                <ul className="space-y-1.5 rounded border p-2.5 text-sm">
                  {ficha.notas.map((nota) => (
                    <li key={String(nota.id)}>{nota.texto}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-neutral-500">Sin notas internas aún.</p>
              )}
            </div>

            <form onSubmit={(e) => void manejarGuardarNota(e)} className="space-y-2">
              <label htmlFor="input-nota-cliente" className="block text-sm font-medium">
                Nueva nota
              </label>
              <div className="flex gap-2">
                <input
                  id="input-nota-cliente"
                  type="text"
                  value={nuevaNota}
                  onChange={(e) => setNuevaNota(e.target.value)}
                  placeholder="Ej. Alergia a la loción X"
                  className="flex-1 rounded border px-3 py-2 text-sm"
                />
                <button
                  type="submit"
                  disabled={guardando}
                  className="rounded bg-black px-4 py-2 text-sm text-white disabled:opacity-50"
                >
                  Guardar nota
                </button>
              </div>
            </form>
          </>
        )}
      </div>
    </div>
  )
}
