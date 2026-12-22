/**
 * Empresas colaboradoras y ventajas en el panel (feature 018; `contracts/ventajas.openapi.yaml`):
 * tipos, direcciones, filtros, validación y lo que se envía. Sin componentes, para probarlo solo.
 */
import type { Directorio, TipoBeneficio } from '@/area/lib/ventajas';
import { consulta, type CodigoPlan, type PlanResumen } from './api';

export type EstadoEmpresa = 'habilitada' | 'deshabilitada' | 'archivada';
export type EstadoVentaja = 'borrador' | 'programada' | 'visible' | 'oculta' | 'caducada';

export type EmpresaFila = {
  id: number;
  nombre: string;
  logo: string;
  estado: EstadoEmpresa;
  estado_texto: string;
  publicada_web: boolean;
  orden: number;
  ventajas_total: number;
  ventajas_visibles: number;
};

export type EmpresaPanel = EmpresaFila & {
  entidad_id: number;
  web: string;
  descripcion: string;
  direccion: string;
  correo: string | null;
  telefono: string | null;
  archivada_en: string | null;
  version: number;
  /** La del colaborador de la web, que también se edita en «Colaboradores» (research R2). */
  version_web: number;
};

export type VentajaFila = {
  id: number;
  titulo: string;
  tipo_beneficio: TipoBeneficio;
  tipo_texto: string;
  valor: string;
  desde: string;
  hasta: string | null;
  empresa: { id: number; nombre: string };
  modalidad: PlanResumen | null;
  estado: EstadoVentaja;
  estado_texto: string;
  /** Por qué no se ve ahora; nulo si se ve (FR-015). */
  motivo: string | null;
  /** Los listados dicen si hay código, nunca cuál (FR-028). */
  con_codigo: boolean;
  orden: number;
};

export type VentajaPanel = VentajaFila & {
  descripcion: string;
  condiciones: string;
  ambito: string | null;
  imagen: string | null;
  codigo: string | null;
  publicada: boolean;
  version: number;
};

export type VistaPrevia = { directorio: Directorio; estado: EstadoVentaja; estado_texto: string; motivo: string | null; modalidad: PlanResumen | null };
export type Disponible = { entidad_id: number; nombre: string; logo: string; publicada_web: boolean };
export type Disponibles = { elementos: Disponible[]; total: number };

// ── Direcciones ─────────────────────────────────────────────────────────────────────────────

export const RUTA_VENTAJAS = '/admin/area-penasagra/ventajas';
export const API_EMPRESAS = '/api/admin/area/empresas';
export const API_VENTAJAS = '/api/admin/area/ventajas';

const IDENTIFICADOR = /^[1-9][0-9]{0,8}$/;

export type PantallaVentajas = { tipo: 'listado' } | { tipo: 'alta' } | { tipo: 'empresa'; empresa: string } | { tipo: 'nueva'; empresa: string } | { tipo: 'ventaja'; empresa: string; ventaja: string };

/** Los dos segmentos tras `ventajas/` → la pantalla; nulo si esa dirección no existe. */
export function pantallaVentajas(empresa?: string, ventaja?: string): PantallaVentajas | null {
  if (!empresa) return ventaja ? null : { tipo: 'listado' };
  if (empresa === 'nueva') return ventaja ? null : { tipo: 'alta' };
  if (!IDENTIFICADOR.test(empresa)) return null;
  if (!ventaja) return { tipo: 'empresa', empresa };
  if (ventaja === 'nueva') return { tipo: 'nueva', empresa };
  return IDENTIFICADOR.test(ventaja) ? { tipo: 'ventaja', empresa, ventaja } : null;
}

export function rutaEmpresa(id: number | string): string {
  return `${RUTA_VENTAJAS}/${id}`;
}

export function rutaVentaja(v: Pick<VentajaFila, 'id' | 'empresa'>): string {
  return `${rutaEmpresa(v.empresa.id)}/${v.id}`;
}

// ── Filtros de los dos listados, en la dirección (FR-026) ───────────────────────────────────

export type Vista = 'empresas' | 'ventajas';
export type FiltrosVentajas = { vista: Vista; q: string; estado: string; desplazamiento: number };
export const BUSQUEDA_MAX = 100;

/** Sin estado, el listado de empresas deja fuera las archivadas (FR-027). */
export const FILTRO_ESTADO: Record<Vista, { sinFiltro: string; opciones: readonly [string, string][] }> = {
  empresas: {
    sinFiltro: 'Sin archivar',
    opciones: [
      ['habilitada', 'Habilitadas'],
      ['deshabilitada', 'Sin habilitar'],
      ['archivada', 'Archivadas'],
      ['todas', 'Todas'],
    ],
  },
  ventajas: {
    sinFiltro: 'Todas',
    opciones: [
      ['borrador', 'Borrador'],
      ['programada', 'Programada'],
      ['visible', 'Visible'],
      ['oculta', 'No se ve'],
      ['caducada', 'Caducada'],
    ],
  },
};

/** Filtros de la dirección; un valor que no existe se descarta. */
export function filtrosVentajasDeUrl(busqueda: string | URLSearchParams): FiltrosVentajas {
  const p = typeof busqueda === 'string' ? new URLSearchParams(busqueda) : busqueda;
  const vista: Vista = p.get('vista') === 'ventajas' ? 'ventajas' : 'empresas';
  const estado = p.get('estado') ?? '';
  const desde = Number(p.get('desplazamiento') ?? '0');
  return {
    vista,
    q: (p.get('q') ?? '').slice(0, BUSQUEDA_MAX),
    estado: FILTRO_ESTADO[vista].opciones.some(([v]) => v === estado) ? estado : '',
    desplazamiento: Number.isInteger(desde) && desde > 0 ? desde : 0,
  };
}

/** Lo que se pide a la API (la vista elige la ruta, no es un parámetro). */
export function parametrosVentajas(f: FiltrosVentajas): Record<string, string | number> {
  return { q: f.q.trim(), estado: f.estado, desplazamiento: f.desplazamiento || '' };
}

export function urlDeVentajas(f: FiltrosVentajas): string {
  return RUTA_VENTAJAS + consulta({ vista: f.vista === 'ventajas' ? f.vista : '', ...parametrosVentajas(f) });
}

export function hayFiltrosVentajas(f: FiltrosVentajas): boolean {
  return Boolean(f.q.trim() || f.estado);
}

// ── Cómo se nombra cada cosa ────────────────────────────────────────────────────────────────

export function claseEmpresa(estado: EstadoEmpresa): string {
  return estado === 'habilitada' ? 'published' : estado === 'archivada' ? 'area-estado-baja' : 'draft';
}

export function claseVentaja(estado: EstadoVentaja): string {
  return estado === 'visible' ? 'published' : estado === 'caducada' ? 'area-estado-baja' : 'draft';
}

/** «Todos los socios» o la modalidad de socio que la puede usar. */
export function paraQuien(modalidad: PlanResumen | null): string {
  return modalidad ? `Socios ${modalidad.nombre}` : 'Todos los socios';
}

export function cuantasVentajas(e: Pick<EmpresaFila, 'ventajas_total' | 'ventajas_visibles'>): string {
  if (!e.ventajas_total) return 'Ninguna';
  return `${e.ventajas_total} (${e.ventajas_visibles === 1 ? 'se ve 1' : `se ven ${e.ventajas_visibles}`})`;
}

// ── Formularios (los mismos límites que la API; data-model «Validación») ────────────────────

export type Errores<F> = Partial<Record<keyof F, string>>;

export const LIMITES = { nombre: 150, web: 2000, descripcion: 1000, direccion: 200, correo: 254, telefono: 20, titulo: 120, valor: 80, condiciones: 2000, ambito: 120, codigo: 60 } as const;
const ORDEN = /^\d{1,4}$/;

function errorOrden(orden: string): string | undefined {
  return ORDEN.test(orden.trim()) ? undefined : 'Escribe un número entero de 0 a 9999.';
}

function errorWeb(web: string): string | undefined {
  return !web.trim() || web.trim().startsWith('https://') ? undefined : 'El enlace tiene que empezar por «https://».';
}

function soloConError<F>(errores: Errores<F>): Errores<F> {
  return Object.fromEntries(Object.entries(errores).filter(([, mensaje]) => mensaje)) as Errores<F>;
}

export type EmpresaNueva = { nombre: string; logo: string; web: string };

export function validarEmpresaNueva(f: EmpresaNueva): Errores<EmpresaNueva> {
  return soloConError<EmpresaNueva>({
    nombre: f.nombre.trim() ? undefined : 'Escribe el nombre de la empresa.',
    logo: f.logo ? undefined : 'Sube el logotipo de la empresa.',
    web: errorWeb(f.web),
  });
}

export type FormularioEmpresa = EmpresaNueva & { descripcion: string; direccion: string; correo: string; telefono: string; orden: string; publicada_web: boolean; habilitada: boolean };

export function formularioDeEmpresa(e: EmpresaPanel): FormularioEmpresa {
  return {
    nombre: e.nombre,
    logo: e.logo,
    web: e.web,
    descripcion: e.descripcion,
    direccion: e.direccion,
    correo: e.correo ?? '',
    telefono: e.telefono ?? '',
    orden: String(e.orden),
    publicada_web: e.publicada_web,
    habilitada: e.estado === 'habilitada',
  };
}

export function validarEmpresa(f: FormularioEmpresa): Errores<FormularioEmpresa> {
  return soloConError<FormularioEmpresa>({ ...validarEmpresaNueva(f), orden: errorOrden(f.orden) });
}

export type FormularioVentaja = {
  titulo: string;
  tipo_beneficio: TipoBeneficio | '';
  valor: string;
  descripcion: string;
  condiciones: string;
  desde: string;
  hasta: string;
  modalidad: CodigoPlan | '';
  ambito: string;
  codigo: string;
  imagen: string;
  /** En una ventaja nueva, vacío: va la última. */
  orden: string;
};

export const VENTAJA_VACIA: FormularioVentaja = { titulo: '', tipo_beneficio: '', valor: '', descripcion: '', condiciones: '', desde: '', hasta: '', modalidad: '', ambito: '', codigo: '', imagen: '', orden: '' };

export function formularioDeVentaja(v: VentajaPanel): FormularioVentaja {
  return {
    titulo: v.titulo,
    tipo_beneficio: v.tipo_beneficio,
    valor: v.valor,
    descripcion: v.descripcion,
    condiciones: v.condiciones,
    desde: v.desde,
    hasta: v.hasta ?? '',
    modalidad: v.modalidad?.codigo ?? '',
    ambito: v.ambito ?? '',
    codigo: v.codigo ?? '',
    imagen: v.imagen ?? '',
    orden: String(v.orden),
  };
}

export function validarVentaja(f: FormularioVentaja, nueva: boolean): Errores<FormularioVentaja> {
  return soloConError<FormularioVentaja>({
    titulo: f.titulo.trim() ? undefined : 'Escribe el título de la ventaja.',
    tipo_beneficio: f.tipo_beneficio ? undefined : 'Elige el tipo de beneficio.',
    valor: f.valor.trim() ? undefined : 'Escribe en qué consiste el beneficio.',
    condiciones: f.condiciones.trim() ? undefined : 'Escribe las condiciones de uso.',
    desde: f.desde ? undefined : 'Indica el primer día en que vale.',
    hasta: f.desde && f.hasta && f.hasta < f.desde ? 'El último día no puede ser anterior al primero.' : undefined,
    orden: nueva && !f.orden.trim() ? undefined : errorOrden(f.orden),
  });
}

// Los campos que la API guarda como nulo cuando están vacíos.
const ANULABLES = new Set(['correo', 'telefono', 'hasta', 'modalidad', 'ambito', 'codigo', 'imagen']);

function valorApi(campo: string, valor: string | boolean): string | number | boolean | null {
  if (typeof valor === 'boolean') return valor;
  const texto = valor.trim();
  if (campo === 'orden') return Number(texto);
  return texto || !ANULABLES.has(campo) ? texto : null;
}

/** Solo lo que cambia respecto a `antes`: guardar un campo no toca los demás (FR-007, FR-018). */
export function cambiosDe<F extends Record<string, string | boolean>>(f: F, antes: F): Record<string, unknown> {
  const cambios: Record<string, unknown> = {};
  for (const campo of Object.keys(f)) {
    const nuevo = valorApi(campo, f[campo]);
    if (nuevo !== valorApi(campo, antes[campo])) cambios[campo] = nuevo;
  }
  return cambios;
}

/** Lo que se ha escrito mientras se guardaba: al terminar se descarta solo lo que se envió. */
export function sinEnviar<F extends object>(cambios: Partial<F>, enviados: Partial<F>): Partial<F> {
  return Object.fromEntries(Object.entries(cambios).filter(([campo, valor]) => valor !== enviados[campo as keyof F])) as Partial<F>;
}

/** Una ventaja nueva: lo que se ha escrito; lo vacío lo decide la API (el orden, el último). */
export function cuerpoVentajaNueva(f: FormularioVentaja, empresaId: number): Record<string, unknown> {
  return { empresa_id: empresaId, ...cambiosDe(f, VENTAJA_VACIA) };
}
