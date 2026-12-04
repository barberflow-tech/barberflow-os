import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { altaBarberoApi, listarCandidatosApi } from '@/lib/barberosApi'
import { BarberosManager } from './BarberosManager'

vi.mock('./AdminShell', () => ({
  AdminShell: ({ children }: { children: React.ReactNode }) => <main>{children}</main>,
}))
vi.mock('@/lib/catalogoApi', () => ({
  listarServiciosApi: vi.fn(async () => [
    { id: 1, name: 'Corte', duration_minutes: 30, is_active: true },
  ]),
}))
vi.mock('@/lib/barberosApi', () => ({
  BarberosError: class extends Error {},
  listarBarberosApi: vi.fn(async () => []),
  asignarServiciosApi: vi.fn(),
  listarCandidatosApi: vi.fn(),
  altaBarberoApi: vi.fn(),
}))

const candidata = { user_id: 7, name: 'Ana Nueva', email: 'ana@barberflow.test' }

describe('Alta de barberos', () => {
  beforeEach(() => {
    vi.mocked(listarCandidatosApi).mockResolvedValue([candidata])
  })

  it('Dado un usuario con rol barbero, cuando lo da de alta, entonces aparece su tarjeta', async () => {
    vi.mocked(altaBarberoApi).mockResolvedValue({
      id: 9,
      name: 'Anita',
      servicios: [],
    })
    const usuario = userEvent.setup()
    render(<BarberosManager />)

    const nombre = await screen.findByLabelText('Nombre público de ana@barberflow.test')
    await usuario.clear(nombre)
    await usuario.type(nombre, 'Anita')
    await usuario.click(screen.getByRole('button', { name: 'Dar de alta' }))

    expect(altaBarberoApi).toHaveBeenCalledWith(7, 'Anita')
    expect(
      await screen.findByRole('region', { name: 'Servicios de Anita' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('Horarios')
    expect(screen.queryByRole('button', { name: 'Dar de alta' })).toBeNull()
  })

  it('Dado un fallo al dar de alta, entonces muestra el mensaje y conserva al candidato', async () => {
    vi.mocked(altaBarberoApi).mockRejectedValue(new Error('No se pudo dar de alta.'))
    const usuario = userEvent.setup()
    render(<BarberosManager />)

    await usuario.click(await screen.findByRole('button', { name: 'Dar de alta' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo')
    expect(screen.getByRole('button', { name: 'Dar de alta' })).toBeEnabled()
  })
})
