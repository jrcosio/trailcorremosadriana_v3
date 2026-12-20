/**
 * Estado de la sesión del área (feature 013, research R18 y R19).
 * `GET /api/area/sesion` decide siempre; `localStorage['penasagra_area']` guarda solo una pista
 * visual (`activa` y `autenticada`, sin datos personales) para que la cabecera no parpadee en
 * cada recarga. Un 404 significa que el área está apagada.
 */
export const CLAVE_PISTA = 'penasagra_area';

export type Pista = { activa: boolean; autenticada: boolean };
export type CuentaResumen = { nombre: string; verificada: boolean };
export type EstadoSesion = { activa: boolean; autenticada: boolean; cuenta?: CuentaResumen; condicionesPendientes: boolean };

type Almacen = Pick<Storage, 'getItem' | 'setItem'>;

export function leerPista(almacen: Pick<Storage, 'getItem'> | undefined): Pista | null {
  try {
    const valor: unknown = JSON.parse(almacen?.getItem(CLAVE_PISTA) ?? 'null');
    if (valor && typeof valor === 'object') {
      const { activa, autenticada } = valor as Record<string, unknown>;
      if (typeof activa === 'boolean' && typeof autenticada === 'boolean') return { activa, autenticada };
    }
  } catch {
    // Pista manipulada o de otra versión: se ignora y se pregunta al servidor.
  }
  return null;
}

export function guardarPista(almacen: Almacen | undefined, pista: Pista): void {
  try {
    almacen?.setItem(CLAVE_PISTA, JSON.stringify({ activa: pista.activa, autenticada: pista.autenticada }));
  } catch {
    // Almacenamiento lleno o bloqueado: la pista es opcional.
  }
}

export function almacenLocal(): Almacen | undefined {
  try {
    return typeof localStorage === 'undefined' ? undefined : localStorage;
  } catch {
    return undefined;
  }
}

/** Interpreta la respuesta de `GET /api/area/sesion`; `null` si no se pudo saber (red). */
export async function estadoDesde(r: Response): Promise<EstadoSesion | null> {
  if (!r.ok) {
    // Se lee el cuerpo para cerrar la petición (Chromium la deja abierta si no se consume).
    await r.text().catch(() => '');
    return r.status === 404 ? { activa: false, autenticada: false, condicionesPendientes: false } : null;
  }
  const j = (await r.json()) as { autenticada?: boolean; cuenta?: CuentaResumen; condiciones_pendientes?: boolean };
  return { activa: true, autenticada: Boolean(j.autenticada), cuenta: j.cuenta, condicionesPendientes: Boolean(j.condiciones_pendientes) };
}

export async function consultarSesion(): Promise<EstadoSesion | null> {
  try {
    const estado = await estadoDesde(await fetch('/api/area/sesion', { credentials: 'same-origin' }));
    if (estado) guardarPista(almacenLocal(), estado);
    return estado;
  } catch {
    return null;
  }
}
