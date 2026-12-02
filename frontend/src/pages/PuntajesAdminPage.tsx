import { AdminShell } from '@/components/admin/AdminShell'
import { PanelPuntajesAdmin } from '@/components/puntajes/PanelPuntajesAdmin'

export function PuntajesAdminPage() {
  return (
    <AdminShell>
      <PanelPuntajesAdmin />
    </AdminShell>
  )
}

export default PuntajesAdminPage
