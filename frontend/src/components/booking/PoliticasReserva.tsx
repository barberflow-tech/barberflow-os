/**
 * Reglas de reserva que el sistema aplica (HU-02, HU-03, HU-20). Las cifras son
 * los valores por defecto del backend (CITAS_ANTICIPACION_MINIMA_HORAS y
 * SMARTGUARD_*): si se cambian allí, hay que cambiarlas aquí.
 */
const POLITICAS = [
  'Reprogramar exige más de 2 horas de anticipación.',
  'Puedes cancelar antes de la hora de la cita; con 2 horas o menos cuenta como cancelación tardía.',
  'Las cancelaciones tardías y las inasistencias suben tu nivel de riesgo.',
  'Con riesgo alto se pide un abono del 50 % para apartar la franja: tienes 15 minutos para pagarlo y se descuenta del total.',
]

export function PoliticasReserva({ className }: { className?: string }) {
  return (
    <ul className={className}>
      {POLITICAS.map((politica) => (
        <li key={politica}>{politica}</li>
      ))}
    </ul>
  )
}
