import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { BloqueMiPuntaje } from './BloqueMiPuntaje'
import { ListaMisCitas } from './ListaMisCitas'
import { PanelPuntajesAdmin } from './PanelPuntajesAdmin'

describe('SUB-19-C Puntajes, Perfil y Calificaciones', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('muestra clientes con puntaje, nivel y filtro, y permite cambiar a pestaña Barberos', () => {
    render(
      <PanelPuntajesAdmin
        clientesIniciales={[
          { id: '1', nombre: 'Ana', correo: 'ana@test.com', puntaje: 20, nivel: 'Bajo' },
          { id: '2', nombre: 'Luis', correo: 'luis@test.com', puntaje: 40, nivel: 'Medio' },
        ]}
        barberosIniciales={[
          {
            id: 'b1',
            nombre: 'Thiago',
            reputacion: 'Destacado',
            promedioCalificacion: 4.9,
            totalCalificaciones: 24,
          },
        ]}
      />,
    )

    expect(screen.getByText('Ana')).toBeInTheDocument()
    expect(screen.getByText('Luis')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText(/filtrar por nivel/i), {
      target: { value: 'Medio' },
    })
    expect(screen.queryByText('Ana')).not.toBeInTheDocument()
    expect(screen.getByText('Luis')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('tab', { name: 'Barberos' }))
    expect(screen.getByText('Thiago')).toBeInTheDocument()
    expect(screen.getByText('4.9')).toBeInTheDocument()
    expect(screen.getByText('24')).toBeInTheDocument()
  })

  it('muestra nivel Medio y aviso de abono del 50 % cuando el cliente tiene puntaje 40', () => {
    render(<BloqueMiPuntaje puntaje={40} />)

    expect(screen.getByText('40')).toBeInTheDocument()
    expect(screen.getByText(/nivel:\s*medio/i)).toBeInTheDocument()
    expect(screen.getByText(/50\s*%/i)).toBeInTheDocument()
  })

  it('oculta el botón Calificar tras calificar una cita finalizada sin calificar', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ ok: true }), { status: 200 }),
    )

    render(
      <ListaMisCitas
        citasIniciales={[
          {
            id: 'c1',
            servicio: 'Corte Clásico',
            barbero: 'Thiago',
            fecha: '2026-11-20',
            estado: 'completada',
            calificada: false,
          },
        ]}
      />,
    )

    const botonCalificar = screen.getByRole('button', { name: 'Calificar' })
    fireEvent.click(botonCalificar)

    fireEvent.click(screen.getByRole('button', { name: '4 ★' }))
    fireEvent.change(screen.getByLabelText(/comentario/i), {
      target: { value: 'Muy buen servicio' },
    })
    fireEvent.click(screen.getByRole('button', { name: /enviar calificación/i }))

    await waitFor(() => {
      expect(screen.queryByRole('button', { name: 'Calificar' })).not.toBeInTheDocument()
    })
    expect(screen.getByText(/calificada:\s*4\s*★/i)).toBeInTheDocument()
  })
})