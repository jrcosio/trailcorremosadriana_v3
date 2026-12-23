/**
 * Campañas, artículos y pedidos en el panel (feature 022; contracts/articulos.openapi.yaml): tipos,
 * filtros de la dirección, formularios con los límites de la API y peticiones.
 */
import { centimosDeEuros, euros } from '@/area/lib/formato';
import { descargarArchivo, entre, horaDeFormulario, leerEntero, textoEntre } from '@/area/lib/quedadas';
import type { EstadoConfirmado, EstadoPedido, Modalidad } from '@/area/lib/articulos';
import { campoDelMensaje, erroresDe } from '@/area/lib/validacion';
import { consulta, enviarPanel, pedirPanel, type PersonaPago, type RegistroAuditoria, type Resultado } from './api';
import { BUSQUEDA_MAX, desplazamientoDe } from './quedadas';

export const RUTA_CAMPANAS = '/admin/area-penasagra/campanas';
export const RUTA_CAMPANA_NUEVA = `${RUTA_CAMPANAS}/nueva`;
export const rutaCampana = (id: number | string) => `${RUTA_CAMPANAS}/${id}`;
export const RUTA_PEDIDOS = '/admin/area-penasagra/pedidos';
export const rutaPedido = (id: number | string) => `${RUTA_PEDIDOS}/${id}`;
export const API_CAMPANAS = '/api/admin/area/campanas';
export const API_ARTICULOS = '/api/admin/area/articulos';
export const API_PEDIDOS = '/api/admin/area/pedidos';

export type SituacionCampana = 'borrador' | 'programada' | 'abierta' | 'terminada' | 'cerrada';

type CampanaBase = { id: number; titulo: string; situacion: SituacionCampana; situacion_texto: string; inicio: string | null; fin: string | null; unidades: number };
export type CampanaFila = CampanaBase & { articulos: number };
export type PaginaCampanas = { total: number; campanas: CampanaFila[] };

export type ArticuloPanel = {
  id: number;
  nombre: string;
  foto: string;
  descripcion: string;
  modalidad: Modalidad;
  precio_centimos: number;
  variantes: string[];
  orden: number;
  se_ofrece: boolean;
  /** Cuántos ha tenido, también anulados: con alguno ya no se borra (FR-006). */
  pedidos: number;
  version: number;
};

/** `corte` y `ajustes`, solo con la campaña cerrada: lo encargado y lo que cambió después. */
export type UnidadFila = { articulo_id: number; articulo: string; variante: string | null; unidades: number; corte: number | null; ajustes: number | null; por_estado: Record<EstadoConfirmado, number> };

export type CampanaPanel = CampanaBase & {
  articulos: ArticuloPanel[];
  descripcion: string;
  recogida: string;
  recogida_fechas: string;
  condiciones: string;
  fabricacion: boolean;
  version: number;
  tabla_unidades: UnidadFila[];
  pendientes_pago: number;
  cobros_en_revision: number;
  /** Todo lo que impide abrirla. */
  falta: string[];
  pagos_disponibles: boolean;
  cerrada_en: string | null;
  cerrada_por: string | null;
};

export type PasoSiguiente = { estado: EstadoConfirmado; texto: string; exige_motivo: boolean };

export type PedidoFila = {
  id: number;
  persona: PersonaPago | null;
  campana: string;
  articulo: string;
  variante: string | null;
  modalidad: Modalidad;
  precio_centimos: number;
  estado: EstadoPedido;
  estado_texto: string;
  creado_en: string;
  entregado_en: string | null;
  /** Los pasos válidos ahora: la pantalla no ofrece otros. */
  siguientes: PasoSiguiente[];
  version: number;
};
export type PaginaPedidosPanel = { total: number; pedidos: PedidoFila[] };

export type PedidoPanel = PedidoFila & {
  campana_id: number;
  condiciones: string;
  /** «Admitido tras el corte» o «Anulado tras el corte». */
  ajuste: string | null;
  confirmado_en: string | null;
  disponible_en: string | null;
  cancelado_en: string | null;
  anulable: boolean;
  admisible: boolean;
  pago: { id: number; estado_texto: string; importe_centimos: number; reembolsado_centimos: number } | null;
  historial: RegistroAuditoria[];
};

// ── Textos ───────────────────────────────────────────────────────────────────────────────────

export function claseCampana(s: SituacionCampana): string {
  return s === 'abierta' ? 'published' : s === 'cerrada' ? 'area-estado-baja' : 'draft';
}

export function clasePedido(e: EstadoPedido): string {
  if (e === 'expirado' || e === 'cancelado') return 'area-estado-baja';
  return e === 'pendiente_pago' || e === 'en_revision' ? 'draft' : 'published';
}

export const precioPanel = (a: { modalidad: Modalidad; precio_centimos: number }) => (a.modalidad === 'gratis' ? 'Gratis' : euros(a.precio_centimos));

/** «1 pedido», «3 pedidos». */
export const cuantos = (n: number, uno: string, varios: string) => `${n} ${n === 1 ? uno : varios}`;

/** «Sudadera · M». */
export const articuloConVariante = (p: { articulo: string; variante: string | null }) => [p.articulo, p.variante].filter(Boolean).join(' · ');

// ── Filtros de los dos listados, en la dirección ─────────────────────────────────────────────

export const FILTRO_CAMPANAS: readonly [string, string][] = [
  ['', 'Todas'],
  ['borrador', 'Borradores'],
  ['abierta', 'Abiertas'],
  ['cerrada', 'Cerradas'],
];
export type FiltrosCampanas = { estado: string; desplazamiento: number };

export function filtrosCampanasDeUrl(busqueda: string | URLSearchParams): FiltrosCampanas {
  const p = new URLSearchParams(busqueda);
  const estado = p.get('estado') ?? '';
  return { estado: FILTRO_CAMPANAS.some(([v]) => v === estado) ? estado : '', desplazamiento: desplazamientoDe(p) };
}

export const parametrosCampanas = (f: FiltrosCampanas) => ({ estado: f.estado, desplazamiento: f.desplazamiento || '' });
export const urlDeCampanas = (f: FiltrosCampanas) => RUTA_CAMPANAS + consulta(parametrosCampanas(f));

export const FILTRO_PEDIDOS: readonly [string, string][] = [
  ['', 'Todos'],
  ['por_entregar', 'Por entregar'],
  ['pendiente_pago', 'Pendientes de pago'],
  ['en_revision', 'En revisión'],
  ['reservado', 'Reservados'],
  ['en_produccion', 'En producción'],
  ['disponible', 'Disponibles para recogida'],
  ['entregado', 'Entregados'],
  ['expirado', 'Caducados'],
  ['cancelado', 'Anulados'],
];
export type FiltrosPedidos = { q: string; campana: string; articulo: string; estado: string; cuenta: string; desplazamiento: number };
export const SIN_FILTROS_PEDIDOS: FiltrosPedidos = { q: '', campana: '', articulo: '', estado: '', cuenta: '', desplazamiento: 0 };

const identificador = (valor: string | null) => (valor && /^[1-9][0-9]{0,8}$/.test(valor) ? valor : '');

/** El artículo va con su campaña: sin ella no se puede elegir otro. */
export function filtrosPedidosDeUrl(busqueda: string | URLSearchParams): FiltrosPedidos {
  const p = new URLSearchParams(busqueda);
  const estado = p.get('estado') ?? '';
  const campana = identificador(p.get('campana'));
  return {
    q: (p.get('q') ?? '').slice(0, BUSQUEDA_MAX),
    campana,
    articulo: campana && identificador(p.get('articulo')),
    estado: FILTRO_PEDIDOS.some(([v]) => v === estado) ? estado : '',
    cuenta: identificador(p.get('cuenta')),
    desplazamiento: desplazamientoDe(p),
  };
}

export const parametrosPedidos = (f: FiltrosPedidos) => ({ q: f.q.trim(), campana: f.campana, articulo: f.articulo, estado: f.estado, cuenta: f.cuenta, desplazamiento: f.desplazamiento || '' });
export const urlDePedidos = (f: Partial<FiltrosPedidos>) => RUTA_PEDIDOS + consulta(parametrosPedidos({ ...SIN_FILTROS_PEDIDOS, ...f }));
export const hayFiltrosPedidos = (f: FiltrosPedidos) => urlDePedidos({ ...f, desplazamiento: 0 }) !== RUTA_PEDIDOS;

// ── Formulario de la campaña (los límites de la API; data-model «Validación») ────────────────

export const LIMITES = { titulo: 120, descripcion: 2000, recogida: 300, recogida_fechas: 300, condiciones: 5000, nombre: 120, descripcionArticulo: 1000, variantes: 30, variante: 40 } as const;

export type DatosCampana = { titulo: string; descripcion: string; inicio: string; fin: string; recogida: string; recogida_fechas: string; condiciones: string; fabricacion: boolean };
export const CAMPANA_VACIA: DatosCampana = { titulo: '', descripcion: '', inicio: '', fin: '', recogida: '', recogida_fechas: '', condiciones: '', fabricacion: false };
export const CAMPOS_CAMPANA = ['titulo', 'descripcion', 'inicio', 'fin', 'recogida', 'recogida_fechas', 'condiciones', 'fabricacion'] as const;
/** Lo único que se corrige en una campaña cerrada (FR-005). */
export const CAMPOS_CERRADA = ['recogida', 'recogida_fechas'] as const;

export function datosDeCampana(c: CampanaPanel): DatosCampana {
  return { titulo: c.titulo, descripcion: c.descripcion, inicio: horaDeFormulario(c.inicio), fin: horaDeFormulario(c.fin), recogida: c.recogida, recogida_fechas: c.recogida_fechas, condiciones: c.condiciones, fabricacion: c.fabricacion };
}

/** `completa`: ya abierta, no puede quedarse sin nada de lo que se exigió para abrirla (FR-005). */
export function validarCampana(d: DatosCampana, completa: boolean): Partial<Record<keyof DatosCampana, string>> {
  const minimo = completa ? 1 : 0;
  const fin = completa && !d.fin ? 'Elige el fin del plazo.' : d.inicio && d.fin && d.fin <= d.inicio ? 'El fin del plazo tiene que ser posterior al inicio.' : null;
  return erroresDe({
    titulo: textoEntre(d.titulo, 3, LIMITES.titulo, 'Escribe el título.', 'título'),
    descripcion: textoEntre(d.descripcion, minimo, LIMITES.descripcion, 'Escribe la descripción.', 'descripción'),
    inicio: completa && !d.inicio ? 'Elige el inicio del plazo.' : null,
    fin,
    recogida: textoEntre(d.recogida, minimo, LIMITES.recogida, 'Escribe dónde y cómo se recoge.', 'lugar y modo de recogida'),
    recogida_fechas: textoEntre(d.recogida_fechas, minimo, LIMITES.recogida_fechas, 'Escribe cuándo se recoge.', 'fechas de recogida'),
    condiciones: textoEntre(d.condiciones, minimo, LIMITES.condiciones, 'Escribe las condiciones.', 'condiciones'),
  });
}

export type CuerpoCampana = Omit<DatosCampana, 'inicio' | 'fin'> & { inicio: string | null; fin: string | null };

export function cuerpoCampana(d: DatosCampana): CuerpoCampana {
  return { titulo: d.titulo.trim(), descripcion: d.descripcion.trim(), inicio: d.inicio || null, fin: d.fin || null, recogida: d.recogida.trim(), recogida_fechas: d.recogida_fechas.trim(), condiciones: d.condiciones.trim(), fabricacion: d.fabricacion };
}

/** Solo lo que cambia: guardar la recogida no toca las condiciones, que tienen su versión (R16). */
export function cambiosDeCampana(c: CampanaPanel, cuerpo: CuerpoCampana): Partial<CuerpoCampana> {
  const antes = cuerpoCampana(datosDeCampana(c));
  return Object.fromEntries(Object.entries(cuerpo).filter(([campo, valor]) => valor !== antes[campo as keyof CuerpoCampana]));
}

const campo = (nombre: string) => new RegExp(`«${nombre}»`);
export function campoDeCampana(mensaje: string): keyof DatosCampana | null {
  return campoDelMensaje(mensaje, {
    titulo: campo('título'),
    descripcion: campo('descripción'),
    inicio: campo('inicio del plazo'),
    fin: campo('fin del plazo'),
    recogida: campo('lugar y modo de recogida'),
    recogida_fechas: campo('fechas de recogida'),
    condiciones: campo('condiciones'),
    fabricacion: campo('encarga fabricación'),
  });
}

// ── Formulario del artículo ──────────────────────────────────────────────────────────────────

/** Las variantes, una por línea. */
export type DatosArticulo = { nombre: string; foto: string; descripcion: string; modalidad: Modalidad | ''; precio: string; variantes: string; orden: string; se_ofrece: boolean };
export const ARTICULO_VACIO: DatosArticulo = { nombre: '', foto: '', descripcion: '', modalidad: '', precio: '', variantes: '', orden: '', se_ofrece: true };
export const CAMPOS_ARTICULO = ['nombre', 'foto', 'descripcion', 'modalidad', 'precio', 'variantes', 'orden', 'se_ofrece'] as const;

export function datosDeArticulo(a: ArticuloPanel): DatosArticulo {
  return {
    nombre: a.nombre,
    foto: a.foto,
    descripcion: a.descripcion,
    modalidad: a.modalidad,
    precio: a.modalidad === 'de_pago' ? (a.precio_centimos / 100).toFixed(2).replace('.', ',') : '',
    variantes: a.variantes.join('\n'),
    orden: String(a.orden),
    se_ofrece: a.se_ofrece,
  };
}

export function leerVariantes(texto: string): string[] {
  return texto
    .split('\n')
    .map((v) => v.trim().replace(/\s+/g, ' '))
    .filter(Boolean);
}

function errorVariantes(texto: string): string | null {
  const variantes = leerVariantes(texto);
  if (variantes.length > LIMITES.variantes) return `Escribe ${LIMITES.variantes} variantes como máximo.`;
  if (variantes.some((v) => v.length > LIMITES.variante)) return `Cada variante puede tener ${LIMITES.variante} caracteres como máximo.`;
  return new Set(variantes.map((v) => v.toLocaleLowerCase('es'))).size < variantes.length ? 'Hay una variante repetida.' : null;
}

export function validarArticulo(d: DatosArticulo, nuevo: boolean): Partial<Record<keyof DatosArticulo, string>> {
  return erroresDe({
    nombre: textoEntre(d.nombre, 3, LIMITES.nombre, 'Escribe el nombre del artículo.', 'nombre del artículo'),
    foto: d.foto ? null : 'Sube la foto del artículo.',
    descripcion: textoEntre(d.descripcion, 0, LIMITES.descripcionArticulo, '', 'descripción'),
    modalidad: d.modalidad ? null : 'Elige si es gratis o de pago.',
    precio: d.modalidad === 'de_pago' ? entre(centimosDeEuros(d.precio), 50, 999_999, 'Escribe un precio de 0,50 € a 9.999,99 €, sin separador de miles.') : null,
    variantes: errorVariantes(d.variantes),
    orden: nuevo && !d.orden.trim() ? null : entre(leerEntero(d.orden), 0, 9999, 'Escribe un número entero de 0 a 9999.'),
  });
}

export function cuerpoArticulo(d: DatosArticulo) {
  return {
    nombre: d.nombre.trim(),
    foto: d.foto,
    descripcion: d.descripcion.trim(),
    modalidad: d.modalidad,
    precio_centimos: d.modalidad === 'de_pago' ? centimosDeEuros(d.precio) : 0,
    variantes: leerVariantes(d.variantes),
    /** Vacío en uno nuevo: va el último. */
    orden: leerEntero(d.orden),
    se_ofrece: d.se_ofrece,
  };
}
export type CuerpoArticulo = ReturnType<typeof cuerpoArticulo>;

export function campoDeArticulo(mensaje: string): keyof DatosArticulo | null {
  return campoDelMensaje(mensaje, {
    nombre: campo('nombre del artículo'),
    foto: campo('foto'),
    descripcion: campo('descripción'),
    modalidad: campo('modalidad'),
    precio: campo('precio'),
    variantes: campo('variantes'),
    orden: campo('orden'),
    se_ofrece: campo('se ofrece'),
  });
}

// ── Peticiones ───────────────────────────────────────────────────────────────────────────────

type ConVersion = { id: number; version: number };

export const crearCampana = (cuerpo: CuerpoCampana): Promise<Resultado<CampanaPanel>> => enviarPanel(API_CAMPANAS, cuerpo);
export const editarCampana = (c: ConVersion, cambios: Partial<CuerpoCampana>): Promise<Resultado<CampanaPanel>> => enviarPanel(`${API_CAMPANAS}/${c.id}`, { ...cambios, version: c.version }, 'PATCH');
export const borrarCampana = (c: ConVersion): Promise<Resultado<void>> => pedirPanel(`${API_CAMPANAS}/${c.id}?version=${c.version}`, { method: 'DELETE' });
export const cambiarCampana = (c: ConVersion, accion: 'abrir' | 'cerrar'): Promise<Resultado<CampanaPanel>> => enviarPanel(`${API_CAMPANAS}/${c.id}/${accion}`, { version: c.version });
export const avanzarPedidos = (campana: number, estado: 'en_produccion' | 'disponible', articulo: number | null): Promise<Resultado<{ cambiados: number }>> => enviarPanel(`${API_CAMPANAS}/${campana}/avanzar`, { estado, articulo_id: articulo });
/** El fichero del encargo: queda en la auditoría. */
export const pedirEncargo = (campana: number): Promise<Resultado<Blob>> => descargarArchivo(`${API_CAMPANAS}/${campana}/exportar`);

export function guardarArticulo(campana: number, articulo: ConVersion | null, cuerpo: CuerpoArticulo): Promise<Resultado<ArticuloPanel>> {
  if (!articulo) return enviarPanel(`${API_CAMPANAS}/${campana}/articulos`, cuerpo);
  return enviarPanel(`${API_ARTICULOS}/${articulo.id}`, { ...cuerpo, version: articulo.version }, 'PATCH');
}
export const borrarArticulo = (a: ConVersion): Promise<Resultado<void>> => pedirPanel(`${API_ARTICULOS}/${a.id}?version=${a.version}`, { method: 'DELETE' });

export const darPaso = (p: ConVersion, estado: EstadoConfirmado, motivo?: string): Promise<Resultado<PedidoPanel>> => enviarPanel(`${API_PEDIDOS}/${p.id}`, { estado, ...(motivo ? { motivo: motivo.trim() } : {}), version: p.version }, 'PATCH');
export const resolverPedido = (p: ConVersion, accion: 'anular' | 'admitir', motivo: string): Promise<Resultado<PedidoPanel>> => enviarPanel(`${API_PEDIDOS}/${p.id}/${accion}`, { motivo: motivo.trim(), version: p.version });
