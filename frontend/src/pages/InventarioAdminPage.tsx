import { AdminShell } from '@/components/admin/AdminShell'
import { PanelInventarioAdmin } from '@/components/inventario/PanelInventarioAdmin'

export function InventarioAdminPage() {
  return (
    <AdminShell>
      <PanelInventarioAdmin />
    </AdminShell>
  )
}

export default InventarioAdminPage
