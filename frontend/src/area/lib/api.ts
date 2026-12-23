/**
 * Cliente de la API del área (feature 013, research R18). Usa la cookie CSRF del corredor y
 * convierte cada respuesta en un resultado con tipo, que cada pantalla traduce a uno de sus
 * cinco estados (FR-030).
 */
import { apiFetch } from '@/lib/api';

export const COOKIE_CSRF_AREA = 'penasagra_socio_csrf';
export const MENSAJE_RED = 'No se ha podido conectar con el servidor. Comprueba tu conexión y vuelve a intentarlo.';
export const MENSAJE_LIMITE = 'Demasiados intentos. Espera unos minutos antes de volver a intentarlo.';

export type Resultado<T> =
  | { tipo: 'ok'; datos: T }
  | { tipo: 'error'; mensaje: string }
  | { tipo: 'sin_sesion'; mensaje: string }
  | { tipo: 'denegado'; mensaje: string }
  | { tipo: 'conflicto'; mensaje: string }
  | { tipo: 'limite'; mensaje: string; segundos: number }
  | { tipo: 'no_disponible' }
  | { tipo: 'red'; mensaje: string };

async function mensajeDe(r: Response, porDefecto: string): Promise<string> {
  try {
    const cuerpo: unknown = await r.json();
    if (cuerpo && typeof cuerpo === 'object' && typeof (cuerpo as { error?: unknown }).error === 'string') return (cuerpo as { error: string }).error;
  } catch {
    // Respuesta sin JSON (proxy caído, HTML de error): se usa el mensaje por defecto.
  }
  return porDefecto;
}

/** Respuesta HTTP → resultado. Exportada para probarla sin red. */
export async function interpretar<T>(r: Response): Promise<Resultado<T>> {
  if (r.ok) {
    // Un borrado no devuelve nada (feature 022).
    if (r.status === 204) return { tipo: 'ok', datos: undefined as T };
    try {
      return { tipo: 'ok', datos: (await r.json()) as T };
    } catch {
      return { tipo: 'red', mensaje: MENSAJE_RED };
    }
  }
  switch (r.status) {
    case 401:
      return { tipo: 'sin_sesion', mensaje: await mensajeDe(r, 'Tu sesión ha caducado.') };
    case 403:
      return { tipo: 'denegado', mensaje: await mensajeDe(r, 'No tienes acceso a esta sección.') };
    case 404:
      // Se lee el cuerpo para cerrar la petición (Chromium la deja abierta si no se consume).
      await r.text().catch(() => '');
      return { tipo: 'no_disponible' };
    case 409:
      return { tipo: 'conflicto', mensaje: await mensajeDe(r, 'Otra persona ha modificado estos datos. Recarga la página antes de guardar.') };
    case 429: {
      const segundos = Number.parseInt(r.headers.get('Retry-After') ?? '', 10);
      return { tipo: 'limite', mensaje: await mensajeDe(r, MENSAJE_LIMITE), segundos: Number.isFinite(segundos) && segundos > 0 ? segundos : 60 };
    }
    default:
      if (r.status >= 500) return { tipo: 'red', mensaje: await mensajeDe(r, MENSAJE_RED) };
      return { tipo: 'error', mensaje: await mensajeDe(r, 'Revisa los datos e inténtalo de nuevo.') };
  }
}

export async function pedir<T>(url: string, init: RequestInit = {}): Promise<Resultado<T>> {
  try {
    return await interpretar<T>(await apiFetch(url, init, COOKIE_CSRF_AREA));
  } catch {
    return { tipo: 'red', mensaje: MENSAJE_RED };
  }
}

export function enviar<T>(url: string, metodo: 'POST' | 'PATCH', cuerpo: unknown = {}): Promise<Resultado<T>> {
  return pedir<T>(url, { method: metodo, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cuerpo) });
}

/** «Espera N minutos»: texto del límite con el tiempo de espera (FR-014). */
export function textoEspera(segundos: number): string {
  if (segundos < 60) return `Inténtalo de nuevo dentro de ${segundos} segundos.`;
  const minutos = Math.ceil(segundos / 60);
  return `Inténtalo de nuevo dentro de ${minutos} ${minutos === 1 ? 'minuto' : 'minutos'}.`;
}
