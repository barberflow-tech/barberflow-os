import { AdminShell } from '@/components/admin/AdminShell'
import { PanelNominaAdmin } from '@/components/nomina/PanelNominaAdmin'

export function NominaAdminPage() {
  return (
    <AdminShell>
      <PanelNominaAdmin />
    </AdminShell>
  )
}

export default NominaAdminPage
