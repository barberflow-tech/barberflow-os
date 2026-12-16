import { Navigate, Route, Routes } from 'react-router-dom'
import { BarberosManager } from '@/components/admin/BarberosManager'
import { HorariosManager } from '@/components/admin/HorariosManager'
import { RolesManager } from '@/components/admin/RolesManager'
import { ServicesManager } from '@/components/admin/ServicesManager'
import { RoleGuard } from '@/components/auth/RoleGuard'
import { AvisoSesionCerrada } from '@/components/layout/AvisoSesionCerrada'
import { ThemeToggle } from '@/components/ui/ThemeToggle'
import AdminPage from '@/pages/AdminPage'
import { AgendaBarberoPage } from '@/pages/AgendaBarberoPage'
import BienvenidaPage from '@/pages/BienvenidaPage'
import CajaPage from '@/pages/CajaPage'
import CierreCajaPage from '@/pages/CierreCajaPage'
import DashboardAdminPage from '@/pages/DashboardAdminPage'
import DevCalendarioPage from '@/pages/DevCalendarioPage'
import InicioPage from '@/pages/InicioPage'
import InventarioAdminPage from '@/pages/InventarioAdminPage'
import LoginPage from '@/pages/LoginPage'
import NoAutorizadoPage from '@/pages/NoAutorizadoPage'
import NominaAdminPage from '@/pages/NominaAdminPage'
import { PerfilPage } from '@/pages/PerfilPage'
import PerfilAdminPage from '@/pages/PerfilAdminPage'
import PortafolioPage from '@/pages/PortafolioPage'
import PuntajesAdminPage from '@/pages/PuntajesAdminPage'
import ReputacionPage from '@/pages/ReputacionPage'
import ReciboPage from '@/pages/ReciboPage'
import ReservarPage from '@/pages/ReservarPage'
import SaldoPage from '@/pages/SaldoPage'
import TerminosPage from '@/pages/TerminosPage'

export function App() {
  return (
    <>
      <Routes>
        <Route path="/" element={<InicioPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/registro" element={<LoginPage />} />
        <Route path="/restablecer" element={<LoginPage />} />
        <Route path="/reservar" element={<ReservarPage />} />
        <Route path="/terminos" element={<TerminosPage />} />
        <Route path="/no-autorizado" element={<NoAutorizadoPage />} />

        <Route element={<RoleGuard allowedRoles={['admin', 'barbero', 'cliente']} />}>
          <Route path="/bienvenida" element={<BienvenidaPage />} />
          <Route path="/recibo/:id" element={<ReciboPage />} />
        </Route>

        <Route element={<RoleGuard allowedRoles={['cliente']} />}>
          <Route path="/perfil" element={<PerfilPage />} />
        </Route>

        <Route element={<RoleGuard allowedRoles={['barbero']} />}>
          <Route path="/barbero/agenda" element={<AgendaBarberoPage />} />
          <Route path="/barbero/portafolio" element={<PortafolioPage />} />
          <Route path="/barbero/saldo" element={<SaldoPage />} />
          <Route path="/barbero/reputacion" element={<ReputacionPage />} />
        </Route>

        {/* Rutas exclusivas de Administrador */}
        <Route element={<RoleGuard allowedRoles={['admin']} />}>
          <Route path="/admin" element={<AdminPage />} />
          <Route path="/admin/caja" element={<CajaPage />} />
          <Route path="/admin/caja/cierre/:fecha" element={<CierreCajaPage />} />
          <Route path="/admin/dashboard" element={<DashboardAdminPage />} />
          <Route path="/admin/nomina" element={<NominaAdminPage />} />
          <Route path="/admin/inventario" element={<InventarioAdminPage />} />
          <Route path="/admin/puntajes" element={<PuntajesAdminPage />} />
          <Route path="/admin/servicios" element={<ServicesManager />} />
          <Route path="/admin/barberos" element={<BarberosManager />} />
          <Route path="/admin/horarios" element={<HorariosManager />} />
          <Route path="/admin/usuarios" element={<RolesManager />} />
          <Route path="/admin/perfil" element={<PerfilAdminPage />} />
        </Route>

        {import.meta.env.DEV && (
          <Route path="/dev/calendario" element={<DevCalendarioPage />} />
        )}

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <AvisoSesionCerrada />
      <ThemeToggle />
    </>
  )
}

export default App
