/**
 * Formatos de la membresía y del carnet (feature 014). Funciones puras: las usan el área, el
 * verificador y el panel, y las pruebas las comprueban sin red.
 */

/** Número de socio con cuatro cifras («0042»); desde 10000, con las que tenga (research R4). */
export function numeroSocio(n: number): string {
  return String(n).padStart(4, '0');
}

const EUROS = new Intl.NumberFormat('es-ES', { style: 'currency', currency: 'EUR' });

/** «20,00 €» a partir de céntimos (los importes viajan siempre en céntimos). */
export function euros(centimos: number): string {
  return EUROS.format(centimos / 100);
}

const IMPORTE = /^(\d{1,9})(?:[.,](\d{1,2}))?$/;

/**
 * Céntimos a partir de lo que se escribe en euros: «12», «12,5», «12,50» o «12.50». Devuelve
 * `null` con negativos, con más de dos decimales, con separadores de miles o con texto. Se
 * calcula sin coma flotante, para que «0,29» sean exactamente 29 céntimos.
 */
export function centimosDeEuros(texto: string): number | null {
  const partes = IMPORTE.exec(texto.trim());
  if (!partes) return null;
  const decimales = (partes[2] ?? '').padEnd(2, '0');
  return Number(partes[1]) * 100 + Number(decimales);
}

const FECHA_HORA = new Intl.DateTimeFormat('es-ES', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
  timeZone: 'Europe/Madrid',
});

const FECHA = new Intl.DateTimeFormat('es-ES', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  timeZone: 'Europe/Madrid',
});

function instante(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  const fecha = new Date(iso);
  return Number.isNaN(fecha.getTime()) ? null : fecha;
}

/** «21/12/2027, 11:32» en hora peninsular (Europe/Madrid); cadena vacía si no hay fecha. */
export function fechaHoraPeninsular(iso: string | null | undefined): string {
  const fecha = instante(iso);
  return fecha ? FECHA_HORA.format(fecha) : '';
}

/** «21/12/2027» en hora peninsular; cadena vacía si no hay fecha. */
export function fechaPeninsular(iso: string | null | undefined): string {
  const fecha = instante(iso);
  return fecha ? FECHA.format(fecha) : '';
}
