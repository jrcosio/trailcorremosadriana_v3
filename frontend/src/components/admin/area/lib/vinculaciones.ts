/**
 * Vinculaciones del Pasaporte en el panel (feature 019 · US2, US3 y US7; contracts/admin-pasaporte):
 * tipos, filtros y textos. Funciones puras, probadas sin red.
 */
import type { Aclaracion, EstadoSolicitud } from '@/area/lib/pasaporte';
import { consulta, type EstadoCuenta } from './api';

export const RUTA_VINCULACIONES = '/admin/area-penasagra/vinculaciones';
export const API_VINCULOS = '/api/admin/area/vinculos';
export const API_VINCULOS_RESULTADO = '/api/admin/area/vinculos-resultado';

/** El estado de la solicitud o, si se aprobó y su clasificación ha cambiado, «en revisión» (R20). */
export type Situacion = EstadoSolicitud | 'en_revision';

export type VinculoFila = {
  id: number;
  situacion: Situacion;
  anio: number;
  prueba: string;
  dorsal: string;
  cuenta: { id: number; nombre: string; correo: string; estado: EstadoCuenta };
  creado_en: string;
  /** Pendiente porque el solicitante ha contestado a una aclaración. */
  respondida: boolean;
};

export type FilaOficial = {
  id: number;
  puesto: number | null;
  dorsal: string;
  nombre: string;
  tiempo: string;
  categoria: string;
  club: string;
  sexo: string;
  estado: string;
  /** De quién es ya este resultado; nulo si está libre. */
  vinculada: { solicitud_id: number; cuenta: string | null } | null;
};

/** Lo que el revisor tuvo delante al aprobar. */
export type Copia = Pick<FilaOficial, 'dorsal' | 'nombre' | 'tiempo' | 'puesto' | 'categoria' | 'estado'>;

export type VinculoFicha = {
  id: number;
  situacion: Situacion;
  estado: EstadoSolicitud;
  version: number;
  anio: number;
  prueba: string;
  dorsal: string;
  comentario: string;
  nota_interna: string | null;
  motivo: string | null;
  creado_en: string;
  resuelta_en: string | null;
  resuelta_por: string | null;
  cuenta: { id: number; nombre: string; apellidos: string; correo: string; telefono: string; estado: EstadoCuenta };
  aclaraciones: (Aclaracion & { pedida_por: string | null })[];
  clasificacion: { id: string; titulo: string; publicada: boolean; importada_en: string } | null;
  /** La fila oficial con el dorsal pedido. Nunca viene elegida (FR-016). */
  candidata: FilaOficial | null;
  otras: { id: number; cuenta: string; situacion: Situacion }[];
  vinculo: {
    id: number;
    estado: 'vigente' | 'en_revision';
    version: number;
    copia: Copia;
    importada_en_origen: string;
    aprobado_por: string | null;
    aprobado_en: string;
    en_revision_desde: string | null;
  } | null;
};

export const SITUACIONES: Record<Situacion, string> = {
  pendiente: 'Pendiente',
  requiere_informacion: 'Requiere información',
  aprobada: 'Aprobada',
  en_revision: 'En revisión',
  rechazada: 'Rechazada',
};

export function claseSituacion(s: Situacion): string {
  return s === 'aprobada' ? 'published' : s === 'rechazada' ? 'area-estado-baja' : 'draft';
}

// ── Listado (FR-014) ─────────────────────────────────────────────────────────────────────────

export type FiltrosVinculos = { q: string; situacion: string; desplazamiento: number };
export const BUSQUEDA_MAX = 100;

/** Sin filtro, lo que espera a la administración: pendientes y en revisión. */
export const FILTRO_SITUACION: readonly [string, string][] = [
  ['', 'Por atender'],
  ['pendiente', 'Pendientes'],
  ['requiere_informacion', 'Requieren información'],
  ['en_revision', 'En revisión'],
  ['aprobada', 'Aprobadas'],
  ['rechazada', 'Rechazadas'],
  ['todas', 'Todas'],
];

export function filtrosVinculosDeUrl(busqueda: string | URLSearchParams): FiltrosVinculos {
  const p = typeof busqueda === 'string' ? new URLSearchParams(busqueda) : busqueda;
  const situacion = p.get('situacion') ?? '';
  const desde = Number(p.get('desplazamiento') ?? '0');
  return {
    q: (p.get('q') ?? '').slice(0, BUSQUEDA_MAX),
    situacion: FILTRO_SITUACION.some(([v]) => v === situacion) ? situacion : '',
    desplazamiento: Number.isInteger(desde) && desde > 0 ? desde : 0,
  };
}

export function parametrosVinculos(f: FiltrosVinculos): Record<string, string | number> {
  return { q: f.q.trim(), situacion: f.situacion, desplazamiento: f.desplazamiento || '' };
}

export function urlDeVinculos(f: FiltrosVinculos): string {
  return RUTA_VINCULACIONES + consulta(parametrosVinculos(f));
}

export function rutaVinculo(id: number | string): string {
  return `${RUTA_VINCULACIONES}/${id}`;
}

// ── Ficha ────────────────────────────────────────────────────────────────────────────────────

/** Lo que se sabe de una fila, en una línea. Lo que falta no se escribe. */
export function resumenFila(f: Omit<FilaOficial, 'id' | 'vinculada' | 'nombre'>): string {
  return [f.dorsal ? `Dorsal ${f.dorsal}` : 'Sin dorsal', f.puesto === null ? 'Sin puesto' : `Puesto ${f.puesto}`, f.tiempo || 'Sin tiempo', f.categoria, f.sexo, f.club, f.estado].filter(Boolean).join(' · ');
}

const DATOS_COPIA: readonly [keyof Copia, string][] = [
  ['dorsal', 'Dorsal'],
  ['nombre', 'Nombre'],
  ['tiempo', 'Tiempo'],
  ['puesto', 'Puesto'],
  ['categoria', 'Categoría'],
  ['estado', 'Estado'],
];

export type Contraste = { dato: string; antes: string; ahora: string; cambia: boolean };

/** Dato a dato, lo que se contrastó y lo que dice ahora la clasificación (FR-038). */
export function contrastar(copia: Copia, fila: Copia): Contraste[] {
  const texto = (v: string | number | null) => (v === null || v === '' ? '—' : String(v));
  return DATOS_COPIA.map(([clave, dato]) => {
    const [antes, ahora] = [texto(copia[clave]), texto(fila[clave])];
    return { dato, antes, ahora, cambia: antes !== ahora };
  });
}

export function resumenContraste(filas: Contraste[]): string {
  const cambian = filas.filter((f) => f.cambia).map((f) => f.dato.toLowerCase());
  if (!cambian.length) return 'Todos los datos coinciden con los que se aprobaron.';
  return `Ha cambiado: ${cambian.join(', ')}.`;
}

/** Por qué no se puede vincular ahora; nulo si hay una clasificación publicada (FR-016). */
export function motivoSinClasificacion(c: VinculoFicha['clasificacion']): string | null {
  if (!c) return 'Esta prueba no tiene ahora ninguna clasificación, así que no se puede vincular ningún resultado.';
  return c.publicada ? null : 'La clasificación de esta prueba no está publicada. Publícala para poder vincular un resultado.';
}

export const TEXTO_MIN = 3;
export const TEXTO_MAX = 500;
export const NOTA_MAX = 500;
export const FALTA_FILA = 'Elige la fila que corresponde a esta persona.';
export const FALTA_EVIDENCIA = 'Marca la casilla cuando lo hayas contrastado.';
export const FALTA_TEXTO = `Escribe de ${TEXTO_MIN} a ${TEXTO_MAX} caracteres: lo leerá el solicitante.`;
/** FR-016: se lee siempre junto a la elección de la fila. */
export const NO_BASTA = 'Que coincidan el nombre, el dorsal o el club no basta: compruébalo con los datos de la organización, como la inscripción.';

export function errorTexto(texto: string): string | null {
  const n = texto.trim().length;
  return n >= TEXTO_MIN && n <= TEXTO_MAX ? null : FALTA_TEXTO;
}

/** Las decisiones que llevan un texto para el solicitante (FR-018, FR-022). */
export type ConTexto = 'pedir_aclaracion' | 'rechazar' | 'retirar';

export const DECISIONES: Record<ConTexto, { boton: string; titulo: string; explicacion: string; campo: string; hecho: string }> = {
  pedir_aclaracion: {
    boton: 'Pedir una aclaración',
    titulo: '¿Qué necesitas saber?',
    explicacion: 'La solicitud esperará su respuesta. No pidas documentos de identidad.',
    campo: 'Pregunta para el solicitante',
    hecho: 'Aclaración pedida. La solicitud volverá a «Por atender» cuando responda.',
  },
  rechazar: {
    boton: 'Rechazar',
    titulo: '¿Rechazar esta solicitud?',
    explicacion: 'No se vinculará ningún resultado. Podrá volver a presentarla con más información.',
    campo: 'Motivo para el solicitante',
    hecho: 'Solicitud rechazada.',
  },
  retirar: {
    boton: 'Retirar la vinculación',
    titulo: '¿Retirar esta vinculación?',
    explicacion: 'El resultado dejará de estar en su Pasaporte, sin diploma, y quedará libre para otra cuenta. La solicitud constará como rechazada y podrá volver a presentarla.',
    campo: 'Motivo para el solicitante',
    hecho: 'Vinculación retirada. El resultado queda libre.',
  },
};
/** A quién llega cada texto (FR-018). */
export const LO_LEERA = 'Lo leerá tal cual en su Pasaporte. No incluyas datos de otras personas. No se envía ningún correo.';
export const SOLO_ADMINISTRACION = 'Solo la ve la administración. Se guarda con tu decisión.';
