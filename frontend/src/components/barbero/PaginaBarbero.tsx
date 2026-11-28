import '@fontsource-variable/inter'
import '@fontsource/barlow-condensed/600.css'
import '@fontsource/barlow-condensed/700.css'
import type { ReactNode } from 'react'
import { titulo } from '@/components/booking/wizard/estilos'
import { Footer } from '@/components/layout/Footer'
import { Navbar } from '@/components/layout/Navbar'
import { PestanasBarbero } from './PestanasBarbero'
import { rotulo } from './estilos'

interface PaginaBarberoProps {
  encabezado: string
  descripcion: string
  children: ReactNode
}

/** Marco común de las pantallas del panel del barbero. */
export function PaginaBarbero({
  encabezado,
  descripcion,
  children,
}: PaginaBarberoProps) {
  return (
    <div className="flex min-h-screen flex-col bg-[#FAFAF8] font-[Inter_Variable] text-[#101820] dark:bg-[#101820] dark:text-[#F7F1E8]">
      <div aria-hidden="true" className="bf-poste h-[18px]" />
      <Navbar />
      <main className="relative flex flex-1 justify-center overflow-hidden p-4 sm:p-8">
        <div
          className="bf-patron-rayas pointer-events-none absolute inset-0 opacity-40"
          aria-hidden="true"
        />
        <div className="relative w-full max-w-3xl">
          <PestanasBarbero />
          <header className="mt-6 mb-6">
            <h1 className={`${titulo} text-3xl`}>{encabezado}</h1>
            <p className={rotulo}>{descripcion}</p>
          </header>
          {children}
        </div>
      </main>
      <Footer />
    </div>
  )
}
