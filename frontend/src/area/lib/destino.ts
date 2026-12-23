/**
 * Destino de retorno tras entrar (feature 013, FR-015, research R18).
 * Solo se acepta una ruta interna del área: `^/area-penasagra(/[a-z0-9-]+)*$`. Así se descartan
 * `//otra-web.com`, `/\otra`, esquemas (`https:`, `javascript:`), `..`, consultas y fragmentos.
 * Las pantallas públicas del área (acceso, registro…) no son destino: llevarían a un bucle.
 *
 * Feature 015 (FR-031): la única consulta admitida es la del resultado de un pago, con un patrón
 * cerrado (`?pago=<1 a 18 cifras>` y, en la cancelación, `&cancelado=1`), para volver a él tras
 * entrar si la sesión caducó mientras se pagaba en Stripe.
 *
 * Feature 016 (FR-026): también la vuelta de Stripe a Mi membresía, tal cual.
 *
 * Feature 021 (R10): y la biblioteca de rutas con sus dos filtros, solo con sus valores.
 *
 * Feature 023 (FR-022): y Asociación con su ejercicio, un año.
 */
import { INICIO_AREA } from './inicio';

export { INICIO_AREA };
const PATRON_DESTINO = /^\/area-penasagra(\/[a-z0-9-]+)*$/;
const PATRON_RESULTADO = /^\/area-penasagra\/pagos\/resultado\?pago=[0-9]{1,18}(&cancelado=1)?$/;
const PATRON_BIBLIOTECA = /^\/area-penasagra\/entrenamientos\/rutas\?(dificultad=(baja|media|alta)(&distancia=(hasta-10|10-20|mas-20))?|distancia=(hasta-10|10-20|mas-20))$/;
const PATRON_ASOCIACION = /^\/area-penasagra\/asociacion\?ejercicio=(20[0-9]{2}|2100)$/;
const VUELTA_MEMBRESIA = '/area-penasagra/membresia?actualizar=1';
const NO_DESTINO = new Set(['acceso', 'registro', 'recuperar', 'verificacion']);

export function destinoSeguro(valor: string | null | undefined): string {
  if (valor && (PATRON_RESULTADO.test(valor) || PATRON_BIBLIOTECA.test(valor) || PATRON_ASOCIACION.test(valor) || valor === VUELTA_MEMBRESIA)) return valor;
  if (!valor || valor.length > 200 || !PATRON_DESTINO.test(valor)) return INICIO_AREA;
  const segundo = valor.split('/')[2];
  return segundo && NO_DESTINO.has(segundo) ? INICIO_AREA : valor;
}

/** `/area-penasagra/acceso`, con `?destino=` si el destino no es el inicio del área. */
export function rutaAcceso(destino?: string): string {
  const seguro = destinoSeguro(destino);
  return seguro === INICIO_AREA ? INICIO_AREA + '/acceso' : `${INICIO_AREA}/acceso?destino=${encodeURIComponent(seguro)}`;
}
