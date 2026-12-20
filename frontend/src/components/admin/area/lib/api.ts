/**
 * Cliente del grupo «Área Peñasagra» del panel (feature 013, R20). Usa la sesión y la cookie CSRF
 * del panel (`apiFetch` por defecto) y los mismos resultados con tipo que el área. No pasa por
 * `SiteData` ni por `guardarCambios`: cada vista pide sus datos paginados.
 */
import { apiFetch } from '@/lib/api';
import { interpretar, MENSAJE_RED, type Resultado } from '@/area/lib/api';

export type { Resultado };

export type Pagina<T> = { elementos: T[]; total: number; limite: number; desplazamiento: number };

export const POR_PAGINA = 25;

/** `?clave=valor&…` sin los valores vacíos; cadena vacía si no queda ninguno. */
export function consulta(parametros: Record<string, string | number | boolean | null | undefined>): string {
  const q = new URLSearchParams();
  for (const [clave, valor] of Object.entries(parametros)) if (valor !== undefined && valor !== null && valor !== '') q.set(clave, String(valor));
  const texto = q.toString();
  return texto ? `?${texto}` : '';
}

/** «Del 26 al 50 de 120»: rango visible de una página (sin elementos: «Sin resultados»). */
export function rangoPagina(p: Pick<Pagina<unknown>, 'total' | 'desplazamiento'> & { mostrados: number }): string {
  if (!p.total || !p.mostrados) return 'Sin resultados';
  return `Del ${p.desplazamiento + 1} al ${p.desplazamiento + p.mostrados} de ${p.total}`;
}

export async function pedirPanel<T>(url: string, init: RequestInit = {}): Promise<Resultado<T>> {
  try {
    return await interpretar<T>(await apiFetch(url, init));
  } catch {
    return { tipo: 'red', mensaje: MENSAJE_RED };
  }
}

export function enviarPanel<T>(url: string, cuerpo: unknown = {}): Promise<Resultado<T>> {
  return pedirPanel<T>(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cuerpo) });
}
