/**
 * Quedadas y organizadores en el panel (feature 020 · US1 y US10; contracts/quedadas.openapi.yaml):
 * tipos, filtros de la dirección y textos. El formulario y los formatos son los del área.
 */
import { cuerpoArchivo, descargarArchivo, type CuerpoQuedada, type QuedadaBase, type QuedadaDetalle, type Track } from '@/area/lib/quedadas';
import { consulta, enviarPanel, pedirPanel, type EstadoCuenta, type Resultado } from './api';

export const RUTA_QUEDADAS = '/admin/area-penasagra/quedadas';
export const RUTA_NUEVA = `${RUTA_QUEDADAS}/nueva`;
export const RUTA_ORGANIZADORES = '/admin/area-penasagra/organizadores';
export const rutaQuedada = (id: number) => `${RUTA_QUEDADAS}/${id}`;
export const API_QUEDADAS = '/api/admin/area/quedadas';
export const API_ORGANIZADORES = '/api/admin/area/organizadores';
export const API_ARCHIVOS = '/api/admin/area/archivos';
export const BUSQUEDA_MAX = 100;

/** `vigente`: conserva la designación y puede gestionarla; si no, solo queda el panel (FR-004). */
export type Organizador = { cuenta_id: number; nombre: string; vigente: boolean };
export type QuedadaFila = QuedadaBase & { responsable: string; organizador: Organizador | null };
export type QuedadaPanel = QuedadaFila & QuedadaDetalle & { cancelada_en: string | null; editable: boolean; version: number; creado_en: string; actualizado_en: string };

export type Designacion = {
  id: number;
  cuenta: { id: number; nombre: string; correo: string; estado: EstadoCuenta };
  concedida_en: string;
  concedida_por: string | null;
  revocada_en: string | null;
  revocada_por: string | null;
  motivo: string | null;
  /** Quedadas publicadas que aún no han salido. */
  proximas: number;
};

// ── Filtros ──────────────────────────────────────────────────────────────────────────────────

export const FILTRO_SITUACION: readonly [string, string][] = [
  ['', 'Próximas'],
  ['pasadas', 'Pasadas'],
  ['canceladas', 'Canceladas'],
  ['sin_organizador', 'Próximas sin organizador'],
  ['todas', 'Todas'],
];

export type FiltrosQuedadas = { q: string; situacion: string; desplazamiento: number };

export function desplazamientoDe(p: URLSearchParams): number {
  const n = Number(p.get('desplazamiento') ?? '0');
  return Number.isInteger(n) && n > 0 ? n : 0;
}

/** «Próximas» es el valor de partida: `?situacion=proximas`, como enlaza el resumen, es lo mismo. */
export function filtrosQuedadasDeUrl(busqueda: string | URLSearchParams): FiltrosQuedadas {
  const p = new URLSearchParams(busqueda);
  const situacion = p.get('situacion') ?? '';
  return { q: (p.get('q') ?? '').slice(0, BUSQUEDA_MAX), situacion: FILTRO_SITUACION.some(([v]) => v === situacion) ? situacion : '', desplazamiento: desplazamientoDe(p) };
}

export function parametrosQuedadas(f: FiltrosQuedadas): Record<string, string | number> {
  return { q: f.q.trim(), situacion: f.situacion, desplazamiento: f.desplazamiento || '' };
}

export function urlDeQuedadas(f: FiltrosQuedadas): string {
  return RUTA_QUEDADAS + consulta(parametrosQuedadas(f));
}

export type FiltrosOrganizadores = { estado: 'vigentes' | 'revocadas'; desplazamiento: number };

export function filtrosOrganizadoresDeUrl(busqueda: string | URLSearchParams): FiltrosOrganizadores {
  const p = new URLSearchParams(busqueda);
  return { estado: p.get('estado') === 'revocadas' ? 'revocadas' : 'vigentes', desplazamiento: desplazamientoDe(p) };
}

export function urlDeOrganizadores(f: FiltrosOrganizadores): string {
  return RUTA_ORGANIZADORES + consulta({ estado: f.estado === 'revocadas' ? f.estado : '', desplazamiento: f.desplazamiento || '' });
}

// ── Textos ───────────────────────────────────────────────────────────────────────────────────

/** Quién la gestiona, además de la administración (FR-004, FR-036). */
export function textoOrganizador(o: Organizador | null): string {
  if (!o) return 'La administración';
  return o.vigente ? o.nombre : `${o.nombre}, que ya no puede organizar`;
}

export function textoProximas(n: number): string {
  if (!n) return 'Ninguna próxima';
  return n === 1 ? '1 próxima' : `${n} próximas`;
}

/** Por qué no se puede designar a esta cuenta; nulo si se puede (FR-001). */
export function noDesignable(c: { estado: EstadoCuenta; verificada: boolean }): string | null {
  if (c.estado === 'suspendida') return 'Está suspendida';
  if (c.estado === 'baja') return 'Se dio de baja';
  return c.verificada ? null : 'No ha confirmado su correo';
}

// ── Peticiones ───────────────────────────────────────────────────────────────────────────────

export function crearQuedada(cuerpo: CuerpoQuedada): Promise<Resultado<QuedadaPanel>> {
  return enviarPanel(API_QUEDADAS, cuerpo);
}

export function editarQuedada(q: Pick<QuedadaPanel, 'id' | 'version'>, cuerpo: CuerpoQuedada): Promise<Resultado<QuedadaPanel>> {
  return enviarPanel(`${API_QUEDADAS}/${q.id}`, { ...cuerpo, version: q.version }, 'PATCH');
}

export function cancelarQuedada(q: Pick<QuedadaPanel, 'id' | 'version'>, motivo: string): Promise<Resultado<QuedadaPanel>> {
  return enviarPanel(`${API_QUEDADAS}/${q.id}/cancelar`, { motivo: motivo.trim(), version: q.version });
}

export function liberarPlaza(quedada: number, inscripcion: number, motivo: string): Promise<Resultado<QuedadaPanel>> {
  return enviarPanel(`${API_QUEDADAS}/${quedada}/participantes/${inscripcion}/liberar`, { motivo: motivo.trim() });
}

export function designar(cuenta: number): Promise<Resultado<Designacion>> {
  return enviarPanel(API_ORGANIZADORES, { cuenta_id: cuenta });
}

export function revocar(designacion: number, motivo: string): Promise<Resultado<Designacion>> {
  return enviarPanel(`${API_ORGANIZADORES}/${designacion}/revocar`, { motivo: motivo.trim() });
}

export function subirTrack(archivo: File): Promise<Resultado<Track>> {
  return pedirPanel(API_ARCHIVOS, cuerpoArchivo(archivo));
}

export function pedirTrack(id: number): Promise<Resultado<Blob>> {
  return descargarArchivo(`${API_ARCHIVOS}/${id}`);
}
