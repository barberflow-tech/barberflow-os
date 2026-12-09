import { AdminShell } from '@/components/admin/AdminShell'
import { PanelDashboardAdmin } from '@/components/dashboard/PanelDashboardAdmin'

export function DashboardAdminPage() {
  return (
    <AdminShell>
      <PanelDashboardAdmin />
    </AdminShell>
  )
}

export default DashboardAdminPage
