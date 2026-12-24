/**
 * Los módulos del área: abiertos, en pausa o cerrados (feature 025 · US6, P46). Lo dice
 * `GET /api/area/sesion` y lo hace cumplir el servidor. Lo que se explica de cada uno está en
 * `textosModulos.ts`: este archivo lo usa también la portada, y así no pesa de más (US9).
 */
export type ClaveModulo = 'registro' | 'cuota' | 'ventajas' | 'pasaporte' | 'entrenamientos' | 'articulos' | 'asociacion';
export type EstadoModulo = 'abierto' | 'pausa' | 'cerrado';
export type Modulos = Readonly<Record<ClaveModulo, EstadoModulo>>;

const CLAVES: readonly ClaveModulo[] = ['registro', 'cuota', 'ventajas', 'pasaporte', 'entrenamientos', 'articulos', 'asociacion'];

const todos = (estado: EstadoModulo) => Object.fromEntries(CLAVES.map((c) => [c, estado])) as Modulos;

export const TODO_ABIERTO = todos('abierto');
export const TODO_CERRADO = todos('cerrado');

/** Lo que no se entiende cuenta como cerrado: no se ofrece algo que el servidor va a rechazar. */
export function modulosDesde(valor: unknown): Modulos {
  const datos = (valor && typeof valor === 'object' ? valor : {}) as Record<string, unknown>;
  const estado = (v: unknown): EstadoModulo => (v === 'abierto' || v === 'pausa' ? v : 'cerrado');
  return Object.fromEntries(CLAVES.map((c) => [c, estado(datos[c])])) as Modulos;
}
