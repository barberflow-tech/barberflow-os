// Los días se cuentan en hora de Colombia, no en la del dispositivo.
export const diaIso = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'America/Bogota',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

const formatoCorto = new Intl.DateTimeFormat('es-CO', {
  timeZone: 'UTC',
  day: 'numeric',
  month: 'short',
})

/** «2026-11-28» a partir de una fecha ISO con o sin hora. */
export const diaDe = (fecha: string) =>
  fecha.length === 10 ? fecha : diaIso.format(new Date(fecha))

/** «28 de nov». */
export const diaCorto = (fecha: string) => formatoCorto.format(new Date(diaDe(fecha)))
