/**
 * Boletín, documentos y destino de las aportaciones (feature 023; contracts/asociacion.openapi.yaml):
 * datos, textos y formatos, y el reparto de un resumen económico.
 *
 * Funciones puras, probadas sin red. Las usan el área y la vista previa del panel, que pinta lo mismo
 * que recibe un socio (R13). El servidor decide qué ve cada persona: aquí nunca se dice que hay más.
 */
import { pedir, type Resultado } from './api';

export const RUTA_ASOCIACION = '/area-penasagra/asociacion';
export const rutaPublicacion = (id: number | string) => `${RUTA_ASOCIACION}/${id}`;
export const API_ASOCIACION = '/api/area/asociacion';

export type TipoPublicacion = 'boletin' | 'documento' | 'resumen_economico';
export type Categoria = 'estatutos' | 'acta' | 'convocatoria' | 'memoria' | 'otro';
export type Documento = { id: number; nombre: string; tamano: number };
export type FotoPublicada = { id: number; alt: string; ancho: number; alto: number };
export type Partida = { concepto: string; importe_centimos: number };

export type FilaPublicacion = {
  id: number;
  tipo: TipoPublicacion;
  categoria: Categoria | null;
  titulo: string;
  /** Un día, sin hora: `AAAA-MM-DD`. */
  fecha: string;
  ejercicio: number | null;
  extracto: string;
  tiene_texto: boolean;
  archivo: Documento | null;
};
export type Publicacion = FilaPublicacion & { cuerpo: string; foto: FotoPublicada | null; partidas: Partida[]; total_centimos: number };
export type PaginaPublicaciones = { elementos: FilaPublicacion[]; total: number };
export type Seccion = { es_socio: boolean; ejercicios: number[]; ejercicio: number; resumen: Publicacion | null; boletin: PaginaPublicaciones; documentos: PaginaPublicaciones };

// ── Textos ───────────────────────────────────────────────────────────────────────────────────

export const TEXTOS_ASOCIACION = {
  asociacion: 'Asociación',
  descripcion: 'El destino de las aportaciones, el boletín interno y la documentación.',
  cargando: 'Cargando la sección…',
  ejercicio: 'Ejercicio',
  // A quien no es socio: lo mismo haya o no algo reservado (FR-025).
  hayMas: 'La asociación publica además contenido para sus socios. Con la cuota al día lo verás aquí.',
  destino: 'Destino de las aportaciones',
  pendiente: 'Pendiente de publicación',
  pendienteTexto: 'Lo verás aquí cuando la asociación lo publique.',
  sinResumen: 'Aquí no hay ningún resumen de este ejercicio abierto a todas las cuentas.',
  verResumen: 'Ver el resumen completo',
  boletin: 'Boletín interno',
  sinBoletin: 'No hay ninguna entrada de este ejercicio.',
  documentacion: 'Documentación',
  sinDocumentos: 'No hay ningún documento de este ejercicio.',
  verMas: 'Ver más',
  cargandoMas: 'Cargando…',
  // Detalle.
  cargandoFicha: 'Cargando la publicación…',
  noExiste: 'Esta publicación no existe',
  noExisteTexto: 'Puede que la dirección no sea correcta o que ya no esté disponible.',
  volver: 'Volver a Asociación',
  descargar: 'Descargar',
  preparando: 'Preparando la descarga…',
  descargado: 'Documento descargado.',
  noDisponible: 'Este documento ya no está disponible.',
  // Reparto (FR-026).
  concepto: 'Concepto',
  importe: 'Importe',
  porcentaje: 'Porcentaje',
  total: 'Total',
  aproximados: 'Los porcentajes son aproximados: están redondeados. Los importes son exactos.',
  agrupados: 'En el gráfico, los conceptos de menor importe van juntos con el número 6.',
} as const;
const T = TEXTOS_ASOCIACION;

export const TIPOS: Record<TipoPublicacion, string> = { boletin: 'Boletín interno', documento: 'Documento', resumen_economico: 'Resumen económico' };
export const CATEGORIAS: Record<Categoria, string> = { estatutos: 'Estatutos', acta: 'Acta', convocatoria: 'Convocatoria', memoria: 'Memoria', otro: 'Otro documento' };

/** «Acta», «Boletín interno»…: en un documento, dice más su categoría. */
export const clase = (p: Pick<FilaPublicacion, 'tipo' | 'categoria'>) => (p.categoria ? CATEGORIAS[p.categoria] : TIPOS[p.tipo]);

const DIA = new Intl.DateTimeFormat('es-ES', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });

/** «1 de marzo de 2026». Es un día del calendario: se lee en UTC para que no cambie con la zona. */
export function fechaDelDia(dia: string): string {
  const fecha = new Date(`${dia}T00:00:00Z`);
  return Number.isNaN(fecha.getTime()) ? '' : DIA.format(fecha);
}

const CENTIMOS = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** «1.234,56»: con el punto de los miles también en los de cuatro cifras, para que la tabla case. */
export function importeSinMoneda(centimos: number): string {
  const [enteros, decimales] = CENTIMOS.format(centimos / 100).replaceAll('.', '').split(',');
  return `${enteros.replace(/\B(?=(\d{3})+$)/g, '.')},${decimales}`;
}
export const importe = (centimos: number) => `${importeSinMoneda(centimos)} €`;

// ── Reparto de un resumen (R14) ──────────────────────────────────────────────────────────────

/** Con color propio; los demás comparten el número siguiente, en gris. */
export const CONCEPTOS_CON_COLOR = 5;
/** Un tramo más pequeño no deja sitio para su número. */
const MINIMO_CON_NUMERO = 0.06;

export type FilaReparto = Partida & { porcentaje: string; /** El número y el color de su tramo; nulo si no sale en el gráfico. */ grupo: number | null };
/** De 0 a 1, desde las doce y en el sentido de las agujas. */
export type TramoReparto = { grupo: number; desde: number; hasta: number; conNumero: boolean };
export type Reparto = { filas: FilaReparto[]; tramos: TramoReparto[]; total: number; aproximado: boolean; agrupado: boolean };

const conDecimal = (decimas: number) => `${Math.floor(decimas / 10)},${decimas % 10} %`;

/** En décimas de punto y con enteros: el redondeo no depende de la coma flotante. */
function decimas(parte: number, total: number): number {
  return Math.floor((parte * 2000 + total) / (total * 2));
}

export function repartir(partidas: Partida[]): Reparto {
  const total = partidas.reduce((suma, p) => suma + p.importe_centimos, 0);
  const conImporte = partidas.map((p, i) => ({ i, importe: p.importe_centimos })).filter((p) => p.importe > 0);
  // Con uno solo de más no se junta nada: ese lleva el número siguiente él solo.
  const agrupado = conImporte.length > CONCEPTOS_CON_COLOR + 1;
  // Los mayores llevan color propio, pero numerados en el orden de la tabla. `sort` es estable.
  const mayores = new Set([...conImporte].sort((a, b) => b.importe - a.importe).slice(0, CONCEPTOS_CON_COLOR).map((p) => p.i));
  const grupos = new Map<number, number>();
  for (const { i } of conImporte) if (mayores.has(i)) grupos.set(i, grupos.size + 1);
  for (const { i } of conImporte) if (!mayores.has(i)) grupos.set(i, CONCEPTOS_CON_COLOR + 1);

  const porGrupo = new Map<number, number>();
  for (const { i, importe: valor } of conImporte) porGrupo.set(grupos.get(i)!, (porGrupo.get(grupos.get(i)!) ?? 0) + valor);
  let acumulado = 0;
  const tramos = [...porGrupo].sort(([a], [b]) => a - b).map(([grupo, valor]) => {
    const desde = acumulado / total;
    acumulado += valor;
    return { grupo, desde, hasta: acumulado / total, conNumero: valor / total >= MINIMO_CON_NUMERO };
  });

  const redondeados = partidas.map((p) => (total ? decimas(p.importe_centimos, total) : 0));
  const filas = partidas.map((p, i) => ({
    ...p,
    porcentaje: p.importe_centimos > 0 && redondeados[i] === 0 ? '< 0,1 %' : conDecimal(redondeados[i]),
    grupo: grupos.get(i) ?? null,
  }));
  const aproximado = total > 0 && partidas.some((p, i) => p.importe_centimos * 1000 !== redondeados[i] * total);
  // Con uno solo no hay nada que comparar (FR-026).
  return { filas, tramos: tramos.length > 1 ? tramos : [], total, aproximado, agrupado };
}

// ── Ejercicio de la dirección (FR-022) ───────────────────────────────────────────────────────

/** Lo que no es un año posible es como no pedir ninguno. */
export function ejercicioDeUrl(consulta: string): number | null {
  const valor = new URLSearchParams(consulta).get('ejercicio') ?? '';
  return /^(20\d{2}|2100)$/.test(valor) ? Number(valor) : null;
}

export const urlDeSeccion = (ejercicio: number | null) => (ejercicio === null ? RUTA_ASOCIACION : `${RUTA_ASOCIACION}?ejercicio=${ejercicio}`);

export const textoQuedan = (mostrados: number, total: number) => `${mostrados} de ${total}`;

/** Lo que hay en pantalla y cuántas ha dado ya el servidor: por ahí se sigue. */
export type Lectura = PaginaPublicaciones & { leidas: number };
export const lecturaDe = (pagina: PaginaPublicaciones): Lectura => ({ ...pagina, leidas: pagina.elementos.length });
export const quedanMas = (l: Lectura) => l.leidas < l.total;

/**
 * Añade los siguientes sin repetir: entre una petición y otra puede haberse publicado o retirado
 * algo. Se cuentan también los repetidos: si no, «Ver más» los pediría otra vez sin añadir nada.
 */
export function conMas(l: Lectura, siguiente: PaginaPublicaciones): Lectura {
  const vistos = new Set(l.elementos.map((p) => p.id));
  const leidas = siguiente.elementos.length ? l.leidas + siguiente.elementos.length : siguiente.total;
  return { elementos: [...l.elementos, ...siguiente.elementos.filter((p) => !vistos.has(p.id))], total: siguiente.total, leidas };
}

export const sinResumen = (esSocio: boolean) => (esSocio ? T.pendiente : T.sinResumen);

// ── Peticiones ───────────────────────────────────────────────────────────────────────────────

export function pedirSeccion(ejercicio: number | null): Promise<Resultado<Seccion>> {
  return pedir(ejercicio === null ? API_ASOCIACION : `${API_ASOCIACION}?ejercicio=${ejercicio}`);
}

export function pedirMas(tipo: 'boletin' | 'documento', ejercicio: number, desplazamiento: number): Promise<Resultado<PaginaPublicaciones>> {
  return pedir(`${API_ASOCIACION}/publicaciones?${new URLSearchParams({ tipo, ejercicio: String(ejercicio), desplazamiento: String(desplazamiento) })}`);
}

export function pedirPublicacion(id: string | number): Promise<Resultado<Publicacion>> {
  return pedir(`${API_ASOCIACION}/${id}`);
}
