/**
 * Estado de la sesión del área (feature 013, research R18 y R19).
 * `GET /api/area/sesion` decide siempre; `localStorage['penasagra_area']` guarda solo una pista
 * visual (`activa` y `autenticada`, sin datos personales) para que la cabecera no parpadee en
 * cada recarga. Un 404 significa que el área está apagada.
 */
import { modulosDesde, TODO_CERRADO, type Modulos } from './modulos';

export const CLAVE_PISTA = 'penasagra_area';

export type Pista = { activa: boolean; autenticada: boolean };
export type CuentaResumen = { nombre: string; verificada: boolean };
/** `modulos`: el estado de cada uno (feature 025, R5); lo usan los destinos, las pantallas y las clasificaciones. */
export type EstadoSesion = { activa: boolean; autenticada: boolean; cuenta?: CuentaResumen; condicionesPendientes: boolean; modulos: Modulos };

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

/**
 * Pista tal como estaba al cargar la página, antes de que ninguna consulta la actualice. El área
 * se carga aparte y, cuando monta, la cabecera puede haberla sobrescrito ya; para saber si había
 * una sesión (y decir «Tu sesión ha caducado» en lugar de llevar al acceso) vale esta (US3, US7).
 */
const pistaAlCargar = leerPista(almacenLocal());

export function pistaInicial(): Pista | null {
  return pistaAlCargar;
}

const oyentes = new Set<() => void>();

/**
 * Avisa cuando cambia la pista en esta pestaña (entrar, salir, confirmar el correo), para que la
 * cabecera cambie su rótulo sin recargar (US7). Devuelve la función que deja de escuchar.
 */
export function escucharPista(oyente: () => void): () => void {
  oyentes.add(oyente);
  return () => {
    oyentes.delete(oyente);
  };
}

export function guardarPista(almacen: Almacen | undefined, pista: Pista): void {
  try {
    almacen?.setItem(CLAVE_PISTA, JSON.stringify({ activa: pista.activa, autenticada: pista.autenticada }));
  } catch {
    // Almacenamiento lleno o bloqueado: la pista es opcional.
  }
  for (const oyente of oyentes) oyente();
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
    return r.status === 404 ? { activa: false, autenticada: false, condicionesPendientes: false, modulos: TODO_CERRADO } : null;
  }
  const j = (await r.json()) as { autenticada?: boolean; cuenta?: CuentaResumen; condiciones_pendientes?: boolean; modulos?: unknown };
  return { activa: true, autenticada: Boolean(j.autenticada), cuenta: j.cuenta, condicionesPendientes: Boolean(j.condiciones_pendientes), modulos: modulosDesde(j.modulos) };
}

let enCurso: Promise<EstadoSesion | null> | null = null;

/**
 * Pregunta al servidor y guarda la pista. La cabecera y la página del área preguntan a la vez al
 * cargar: mientras una consulta está en curso, las demás reciben la misma respuesta.
 */
export function consultarSesion(): Promise<EstadoSesion | null> {
  enCurso ??= (async () => {
    try {
      const estado = await estadoDesde(await fetch('/api/area/sesion', { credentials: 'same-origin' }));
      if (estado) guardarPista(almacenLocal(), estado);
      return estado;
    } catch {
      return null;
    } finally {
      enCurso = null;
    }
  })();
  return enCurso;
}
