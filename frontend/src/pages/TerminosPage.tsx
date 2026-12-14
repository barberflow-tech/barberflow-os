import '@fontsource-variable/inter'
import '@fontsource/barlow-condensed/700.css'
import { PoliticasReserva } from '@/components/booking/PoliticasReserva'
import { titulo } from '@/components/booking/wizard/estilos'
import { Footer } from '@/components/layout/Footer'
import { Navbar } from '@/components/layout/Navbar'

export function TerminosPage() {
  return (
    <div className="flex min-h-screen flex-col bg-[#FAFAF8] font-[Inter_Variable] text-[#101820] dark:bg-[#101820] dark:text-[#F7F1E8]">
      <Navbar />
      <main className="mx-auto w-full max-w-2xl flex-1 space-y-8 px-5 py-10">
        <h1 className={`${titulo} text-3xl`}>Términos y condiciones</h1>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Reservas, cancelaciones y abonos</h2>
          <PoliticasReserva className="list-disc space-y-2 pl-5 text-sm" />
          <p className="text-sm">
            Si reservaste con tu cuenta, gestionas tus citas desde «Mis citas». Si
            reservaste sin cuenta, comunícate con la barbería.
          </p>
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Uso de tus datos</h2>
          <p className="text-sm">
            Usamos tu nombre, tu número de contacto y tu correo para gestionar tus
            citas, enviarte confirmaciones y recordatorios, y registrar tus pagos.
          </p>
        </section>
      </main>
      <Footer />
    </div>
  )
}

export default TerminosPage
