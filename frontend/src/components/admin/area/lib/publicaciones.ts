/**
 * Boletín, documentos y resúmenes en el panel (feature 023; contracts/asociacion.openapi.yaml): tipos,
 * filtros de la dirección, formulario con los límites de la API y peticiones.
 */
import { CATEGORIAS, importeSinMoneda, TIPOS, type Categoria, type Documento, type FotoPublicada, type Partida, type Publicacion, type TipoPublicacion } from '@/area/lib/asociacion';
import { cuerpoArchivo, textoEntre } from '@/area/lib/quedadas';
import { campoDelMensaje, erroresDe } from '@/area/lib/validacion';
import { consulta, enviarPanel, pedirPanel, type Resultado } from './api';
import { API_ARCHIVOS, BUSQUEDA_MAX, desplazamientoDe } from './quedadas';

export const RUTA_PUBLICACIONES = '/admin/area-penasagra/publicaciones';
export const RUTA_PUBLICACION_NUEVA = `${RUTA_PUBLICACIONES}/nueva`;
export const rutaPublicacion = (id: number | string) => `${RUTA_PUBLICACIONES}/${id}`;
export const API_PUBLICACIONES = '/api/admin/area/publicaciones';

export type EstadoPublicacion = 'borrador' | 'publicada' | 'retirada';
export type Audiencia = 'socios' | 'cuentas';

export type PublicacionFila = { id: number; tipo: TipoPublicacion; categoria: Categoria | null; titulo: string; fecha: string; ejercicio: number | null; audiencia: Audiencia; estado: EstadoPublicacion };
export type PaginaPanel = { publicaciones: PublicacionFila[]; total: number; ejercicios: number[] };
export type PublicacionPanel = PublicacionFila &
  Pick<Publicacion, 'extracto' | 'cuerpo' | 'foto' | 'archivo' | 'partidas' | 'total_centimos'> & {
    /** Lo que impide publicarla, en palabras; vacío si no falta nada. */
    falta: string[];
    publicada_en: string | null;
    retirada_en: string | null;
    motivo_retirada: string | null;
    autor: string | null;
    version: number;
    creado_en: string;
    actualizado_en: string;
  };

export const ESTADOS: Record<EstadoPublicacion, string> = { borrador: 'Borrador', publicada: 'Publicada', retirada: 'Retirada' };
export const AUDIENCIAS: Record<Audiencia, string> = { socios: 'Socios', cuentas: 'Todas las cuentas' };
export const claseEstado = (e: EstadoPublicacion) => (e === 'publicada' ? 'published' : e === 'retirada' ? 'area-estado-baja' : 'draft');

/** «Documento · Acta»: en el listado conviven todos los tipos. */
export const textoTipo = (p: Pick<PublicacionFila, 'tipo' | 'categoria'>) => [TIPOS[p.tipo], p.categoria && CATEGORIAS[p.categoria]].filter(Boolean).join(' · ');

/** «01/03/2026», para las tablas. */
export const fechaDia = (dia: string) => dia.split('-').reverse().join('/');

/** Quién la verá, dicho antes de publicarla (FR-014). */
export const quienLaVera = (a: Audiencia) => (a === 'socios' ? 'La verán los socios con la cuota al día.' : 'La verán todas las cuentas con el correo confirmado, también quien no es socio.');

// ── Filtros, en la dirección ─────────────────────────────────────────────────────────────────

export type FiltrosPublicaciones = { q: string; tipo: string; estado: string; ejercicio: string; desplazamiento: number };

export function filtrosDeUrl(busqueda: string | URLSearchParams): FiltrosPublicaciones {
  const p = new URLSearchParams(busqueda);
  const de = (nombre: string, admitidos: object) => (Object.hasOwn(admitidos, p.get(nombre) ?? '') ? p.get(nombre)! : '');
  const ejercicio = p.get('ejercicio') ?? '';
  return { q: (p.get('q') ?? '').slice(0, BUSQUEDA_MAX), tipo: de('tipo', TIPOS), estado: de('estado', ESTADOS), ejercicio: leerEjercicio(ejercicio) ? ejercicio : '', desplazamiento: desplazamientoDe(p) };
}

export const parametros = (f: FiltrosPublicaciones) => ({ q: f.q.trim(), tipo: f.tipo, estado: f.estado, ejercicio: f.ejercicio, desplazamiento: f.desplazamiento || '' });
export const urlDePublicaciones = (f: FiltrosPublicaciones) => RUTA_PUBLICACIONES + consulta(parametros(f));
export const hayFiltros = (f: FiltrosPublicaciones) => urlDePublicaciones({ ...f, desplazamiento: 0 }) !== RUTA_PUBLICACIONES;

// ── Importes (FR-028) ────────────────────────────────────────────────────────────────────────

export const IMPORTE_MAXIMO = 1_000_000_000;
const CON_MILES = /^\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?$/;
const SIN_MILES = /^\d{1,8}(?:[.,]\d{1,2})?$/;

/**
 * Céntimos de lo que se escribe: «1.234,56», «1234,56», «1234.56» o «1.234 €». Con texto y enteros:
 * ningún importe pasa por la coma flotante. Un punto con tres cifras detrás separa los miles.
 */
export function leerImporte(texto: string): number | null {
  const limpio = texto.replace(/[\s€]/g, '');
  const normal = CON_MILES.test(limpio) ? limpio.replaceAll('.', '') : SIN_MILES.test(limpio) ? limpio.replace('.', ',') : null;
  if (normal === null) return null;
  const [enteros, decimales = ''] = normal.split(',');
  return Number(enteros) * 100 + Number(decimales.padEnd(2, '0'));
}

// ── Conceptos ────────────────────────────────────────────────────────────────────────────────

/** `clave` sigue a la fila cuando cambia de sitio. */
export type FilaPartida = { clave: number; concepto: string; importe: string };
export type ErrorPartida = { concepto?: string; importe?: string };

export const filaNueva = (filas: FilaPartida[]): FilaPartida => ({ clave: Math.max(0, ...filas.map((f) => f.clave)) + 1, concepto: '', importe: '' });
export const filasDe = (partidas: Partida[]): FilaPartida[] => partidas.map((p, i) => ({ clave: i + 1, concepto: p.concepto, importe: importeSinMoneda(p.importe_centimos) }));

/** Una fila sin nada escrito no cuenta: no hay que borrarla para guardar. */
const escritas = (filas: FilaPartida[]) => filas.filter((f) => f.concepto.trim() || f.importe.trim());
const unido = (texto: string) => texto.trim().replace(/\s+/g, ' ');

export function mover(filas: FilaPartida[], indice: number, a: number): FilaPartida[] {
  if (a < 0 || a >= filas.length) return filas;
  const otras = filas.filter((_, i) => i !== indice);
  return [...otras.slice(0, a), filas[indice], ...otras.slice(a)];
}

/** La suma de lo que ya se entiende, mientras se escribe. */
export const totalDe = (filas: FilaPartida[]) => filas.reduce((suma, f) => suma + (leerImporte(f.importe) ?? 0), 0);

export function erroresPartidas(filas: FilaPartida[]): Record<number, ErrorPartida> {
  const vistos = new Set<string>();
  const errores: Record<number, ErrorPartida> = {};
  for (const f of escritas(filas)) {
    const nombre = unido(f.concepto);
    const clave = nombre.toLocaleLowerCase('es');
    const importe = leerImporte(f.importe);
    const e: ErrorPartida = {};
    if (nombre.length < 2 || nombre.length > LIMITES.concepto) e.concepto = `Escribe el concepto, de 2 a ${LIMITES.concepto} caracteres.`;
    else if (vistos.has(clave)) e.concepto = 'Este concepto ya está en la lista.';
    vistos.add(clave);
    if (importe === null || importe > IMPORTE_MAXIMO) e.importe = 'Escribe un importe de 0 a 10.000.000 €, con dos decimales como máximo.';
    if (e.concepto || e.importe) errores[f.clave] = e;
  }
  return errores;
}

export const partidasDe = (filas: FilaPartida[]): Partida[] => escritas(filas).map((f) => ({ concepto: unido(f.concepto), importe_centimos: leerImporte(f.importe) ?? 0 }));

// ── Formulario ───────────────────────────────────────────────────────────────────────────────

export const LIMITES = { titulo: 200, extracto: 500, cuerpo: 50_000, foto_alt: 200, concepto: 120, partidas: 30 } as const;
export const ARCHIVO_MAXIMO = 10 * 1024 * 1024;

/** `vista`: de dónde sale mientras se edita; una recién subida aún no la entrega nadie. */
export type FotoFormulario = { id: number; ancho: number; alto: number; vista: string };

export type DatosPublicacion = {
  tipo: TipoPublicacion;
  titulo: string;
  categoria: Categoria | '';
  fecha: string;
  ejercicio: string;
  extracto: string;
  cuerpo: string;
  foto: FotoFormulario | null;
  foto_alt: string;
  partidas: FilaPartida[];
  archivo: Documento | null;
  audiencia: Audiencia;
  /** Que la verá también quien no es socio (FR-016). */
  confirma: boolean;
};
export type CampoPublicacion = keyof DatosPublicacion;

/** Los de cada tipo, en el orden en que se ven. Lo escrito en los demás se conserva y no se envía. */
export const CAMPOS_DE: Record<TipoPublicacion, readonly CampoPublicacion[]> = {
  boletin: ['titulo', 'fecha', 'ejercicio', 'extracto', 'cuerpo', 'foto', 'foto_alt', 'archivo', 'audiencia', 'confirma'],
  documento: ['titulo', 'categoria', 'fecha', 'ejercicio', 'extracto', 'cuerpo', 'archivo', 'audiencia', 'confirma'],
  resumen_economico: ['titulo', 'fecha', 'ejercicio', 'partidas', 'extracto', 'cuerpo', 'archivo', 'audiencia', 'confirma'],
};
export const CAMPOS_PUBLICACION: readonly CampoPublicacion[] = ['tipo', 'titulo', 'categoria', 'fecha', 'ejercicio', 'partidas', 'extracto', 'cuerpo', 'foto', 'foto_alt', 'archivo', 'audiencia', 'confirma'];

const DIA_EN_MADRID = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Madrid' });
export const hoy = (ahora = new Date()) => DIA_EN_MADRID.format(ahora);

export const publicacionVacia = (ahora?: Date): DatosPublicacion => ({ tipo: 'boletin', titulo: '', categoria: '', fecha: hoy(ahora), ejercicio: '', extracto: '', cuerpo: '', foto: null, foto_alt: '', partidas: [{ clave: 1, concepto: '', importe: '' }], archivo: null, audiencia: 'socios', confirma: false });

const deFoto = (f: FotoPublicada): FotoFormulario => ({ id: f.id, ancho: f.ancho, alto: f.alto, vista: `${API_ARCHIVOS}/${f.id}` });

export function datosDe(p: PublicacionPanel): DatosPublicacion {
  return {
    tipo: p.tipo,
    titulo: p.titulo,
    categoria: p.categoria ?? '',
    fecha: p.fecha,
    ejercicio: p.ejercicio === null ? '' : String(p.ejercicio),
    extracto: p.extracto,
    cuerpo: p.cuerpo,
    foto: p.foto && deFoto(p.foto),
    foto_alt: p.foto?.alt ?? '',
    partidas: p.partidas.length ? filasDe(p.partidas) : [{ clave: 1, concepto: '', importe: '' }],
    archivo: p.archivo,
    audiencia: p.audiencia,
    confirma: false,
  };
}

export function leerEjercicio(texto: string): number | null {
  const limpio = texto.trim();
  return /^(20\d{2}|2100)$/.test(limpio) ? Number(limpio) : null;
}

export const CONFIRMA_PUBLICA = 'Confirma que la podrá ver también quien no es socio.';
const FECHA_ADMITIDA = /^\d{4}-\d{2}-\d{2}$/;

/** `publicada`: no puede quedarse sin nada de lo que hizo falta para publicarla (FR-015). */
export function validar(d: DatosPublicacion, { publicada, amplia }: { publicada: boolean; amplia: boolean }): Partial<Record<CampoPublicacion, string>> {
  const partidas = erroresPartidas(d.partidas);
  const errores = erroresDe({
    titulo: textoEntre(d.titulo, 3, LIMITES.titulo, 'Escribe el título.', 'título'),
    categoria: publicada && !d.categoria ? 'Elige qué documento es.' : null,
    fecha: FECHA_ADMITIDA.test(d.fecha) ? null : 'Elige la fecha.',
    ejercicio: d.ejercicio.trim() ? (leerEjercicio(d.ejercicio) ? null : 'Escribe un año de 2000 a 2100.') : publicada && d.tipo !== 'documento' ? 'Escribe el ejercicio.' : null,
    partidas: Object.keys(partidas).length ? 'Revisa los conceptos marcados.' : publicada && !partidasDe(d.partidas).length ? 'Añade al menos un concepto.' : null,
    extracto: textoEntre(d.extracto, 0, LIMITES.extracto, '', 'extracto'),
    cuerpo: publicada && d.tipo === 'boletin' && !d.cuerpo.trim() ? 'Escribe el texto.' : publicada && d.tipo === 'documento' && !d.cuerpo.trim() && !d.archivo ? 'Escribe el texto o adjunta un PDF.' : textoEntre(d.cuerpo, 0, LIMITES.cuerpo, '', 'texto'),
    foto_alt: d.foto ? textoEntre(d.foto_alt, 1, LIMITES.foto_alt, 'Describe la foto para quien no puede verla.', 'descripción de la foto') : null,
    confirma: amplia && !d.confirma ? CONFIRMA_PUBLICA : null,
  }) as Partial<Record<CampoPublicacion, string>>;
  // Lo que no se ve en este tipo no impide guardar.
  return Object.fromEntries(Object.entries(errores).filter(([campo]) => CAMPOS_DE[d.tipo].includes(campo as CampoPublicacion)));
}

export type CuerpoPublicacion = {
  titulo: string;
  fecha: string;
  ejercicio: number | null;
  extracto: string;
  cuerpo: string;
  audiencia: Audiencia;
  adjunto_id: number | null;
  categoria?: Categoria | null;
  foto_id?: number | null;
  foto_alt?: string;
  partidas?: Partida[];
};
export type EnvioPublicacion = { tipo: TipoPublicacion; cuerpo: CuerpoPublicacion; confirma: boolean };

export function envioDe(d: DatosPublicacion): EnvioPublicacion {
  const cuerpo: CuerpoPublicacion = {
    titulo: unido(d.titulo),
    fecha: d.fecha,
    ejercicio: leerEjercicio(d.ejercicio),
    extracto: d.extracto.trim(),
    cuerpo: d.cuerpo.trim(),
    audiencia: d.audiencia,
    adjunto_id: d.archivo?.id ?? null,
    ...(d.tipo === 'documento' && { categoria: d.categoria || null }),
    ...(d.tipo === 'boletin' && { foto_id: d.foto?.id ?? null, foto_alt: d.foto ? unido(d.foto_alt) : '' }),
    ...(d.tipo === 'resumen_economico' && { partidas: partidasDe(d.partidas) }),
  };
  return { tipo: d.tipo, cuerpo, confirma: d.confirma };
}

/** Solo lo que cambia: en la auditoría quedan los campos que de verdad se han tocado (FR-020). */
export function cambiosDe(p: PublicacionPanel, cuerpo: CuerpoPublicacion): Partial<CuerpoPublicacion> {
  const antes = envioDe(datosDe(p)).cuerpo;
  return Object.fromEntries(Object.entries(cuerpo).filter(([campo, valor]) => JSON.stringify(valor) !== JSON.stringify(antes[campo as keyof CuerpoPublicacion])));
}

const campo = (nombre: string) => new RegExp(`«${nombre}»`);
export function campoDe(mensaje: string): CampoPublicacion | null {
  return campoDelMensaje(mensaje, {
    titulo: campo('título'),
    categoria: campo('categoría'),
    fecha: campo('fecha'),
    ejercicio: campo('ejercicio'),
    partidas: /«(conceptos|concepto|importe)»/,
    extracto: campo('extracto'),
    cuerpo: campo('texto'),
    foto_alt: campo('descripción de la foto'),
    foto: campo('foto'),
    archivo: campo('archivo PDF'),
    audiencia: campo('quién puede verla'),
    confirma: /^Confirma que la podrán ver/,
  } as Record<CampoPublicacion, RegExp>);
}

// ── Peticiones ───────────────────────────────────────────────────────────────────────────────

type ConVersion = { id: number; version: number };
export type FotoSubida = { id: number; tamano: number; ancho: number; alto: number };

export const crear = (e: EnvioPublicacion): Promise<Resultado<PublicacionPanel>> => enviarPanel(API_PUBLICACIONES, { tipo: e.tipo, ...e.cuerpo });
export const editar = (p: ConVersion, cambios: Partial<CuerpoPublicacion>, confirma: boolean): Promise<Resultado<PublicacionPanel>> => enviarPanel(`${API_PUBLICACIONES}/${p.id}`, { ...cambios, version: p.version, confirma_audiencia: confirma }, 'PATCH');
export const publicar = (p: ConVersion, confirma: boolean): Promise<Resultado<PublicacionPanel>> => enviarPanel(`${API_PUBLICACIONES}/${p.id}/publicar`, { version: p.version, confirma_audiencia: confirma });
export const retirar = (p: ConVersion, motivo: string): Promise<Resultado<PublicacionPanel>> => enviarPanel(`${API_PUBLICACIONES}/${p.id}/retirar`, { version: p.version, motivo: motivo.trim() });
export const borrar = (p: ConVersion): Promise<Resultado<void>> => pedirPanel(`${API_PUBLICACIONES}/${p.id}?version=${p.version}`, { method: 'DELETE' });

export const subirPdf = (archivo: File): Promise<Resultado<Documento>> => pedirPanel(`${API_ARCHIVOS}?para=publicacion`, cuerpoArchivo(archivo));

/** Como `data:`: la CSP de la web no admite `blob:` en las imágenes. */
function leerVista(archivo: File): Promise<string> {
  return new Promise((listo) => {
    const lector = new FileReader();
    lector.onload = () => listo(String(lector.result));
    lector.onerror = () => listo('');
    lector.readAsDataURL(archivo);
  });
}

export async function subirFoto(archivo: File): Promise<Resultado<FotoFormulario>> {
  const r = await pedirPanel<FotoSubida>(`${API_ARCHIVOS}?para=foto`, cuerpoArchivo(archivo));
  if (r.tipo !== 'ok') return r;
  return { tipo: 'ok', datos: { id: r.datos.id, ancho: r.datos.ancho, alto: r.datos.alto, vista: await leerVista(archivo) } };
}
