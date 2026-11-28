import { NavLink } from 'react-router-dom'

const base = 'rounded-lg px-4 py-1.5 text-sm whitespace-nowrap'

const claseEnlace = ({ isActive }: { isActive: boolean }) =>
  isActive
    ? `${base} bg-[#101820] font-semibold text-[#F7F1E8] dark:bg-[#E5283C] dark:text-white`
    : `${base} font-medium text-[#101820]/60 hover:text-[#101820] dark:text-[#F7F1E8]/60 dark:hover:text-[#F7F1E8]`

/** Pestañas del panel del barbero. Cada una es una ruta propia. */
export function PestanasBarbero() {
  return (
    <nav
      aria-label="Panel del barbero"
      className="inline-flex max-w-full overflow-x-auto rounded-xl border border-[#101820]/12 bg-white p-1 dark:border-white/10 dark:bg-[#151915]"
    >
      <NavLink to="/barbero/portafolio" className={claseEnlace}>
        Portafolio
      </NavLink>
      {/* La agenda llega con SCRUM-75: al existir su ruta, pasa a ser un NavLink. */}
      <span
        aria-disabled="true"
        title="Disponible pronto"
        className={`${base} cursor-not-allowed font-medium text-[#101820]/35 dark:text-[#F7F1E8]/35`}
      >
        Mi agenda · pronto
      </span>
      <NavLink to="/barbero/saldo" className={claseEnlace}>
        Mi saldo
      </NavLink>
      <NavLink to="/barbero/reputacion" className={claseEnlace}>
        Mi reputación
      </NavLink>
    </nav>
  )
}
