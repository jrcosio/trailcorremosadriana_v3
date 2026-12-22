/**
 * Consulta del estado en la página de resultado (feature 015, research R10, FR-027). Funciones
 * puras, probadas sin red: la pantalla espera entre consultas y se detiene en un estado final.
 */
import type { EstadoPago } from './pagos';

/** Esperas crecientes entre consultas, en segundos: diez, unos 62 s en total. */
export function esperasConsulta(): number[] {
  return [1, 2, 3, 5, 5, 8, 8, 10, 10, 10];
}

/** Un pago deja de consultarse cuando ya no está abierto (pendiente o procesando). */
export function esFinal(estado: EstadoPago): boolean {
  return estado !== 'pendiente' && estado !== 'procesando';
}
