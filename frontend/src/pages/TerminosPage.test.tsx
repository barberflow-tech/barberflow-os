import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { App } from '@/App'

describe('Términos y condiciones (HU-02)', () => {
  it('Dado un visitante sin sesión, cuando abre /terminos, entonces lee las políticas', async () => {
    render(
      <MemoryRouter initialEntries={['/terminos']}>
        <App />
      </MemoryRouter>,
    )

    expect(
      await screen.findByRole('heading', { name: 'Términos y condiciones' }),
    ).toBeInTheDocument()
    expect(screen.getByText(/abono del 50 %/i)).toBeInTheDocument()
    expect(
      screen.getByText(/inasistencias suben tu nivel de riesgo/i),
    ).toBeInTheDocument()
  })
})
