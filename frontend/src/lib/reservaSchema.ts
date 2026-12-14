import { z } from 'zod'

export const clienteSchema = z.object({
  nombre: z
    .string()
    .trim()
    .min(3, 'Ingresa tu nombre completo')
    .max(80, 'El nombre es demasiado largo'),
  celular: z
    .string()
    .transform((v) => v.replace(/[\s-]/g, ''))
    .pipe(z.string().regex(/^3\d{9}$/, 'Ingresa un celular colombiano de 10 dígitos')),
})

/** El formulario de confirmación exige además aceptar las políticas (HU-02). */
export const confirmacionSchema = clienteSchema.extend({
  aceptaPoliticas: z
    .boolean()
    .refine((acepta) => acepta, 'Acepta las políticas para confirmar tu reserva.'),
})

export type ClienteFormValues = z.input<typeof confirmacionSchema>
export type ClienteData = z.output<typeof clienteSchema>
