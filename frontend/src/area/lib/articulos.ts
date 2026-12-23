/**
 * Artículos exclusivos (feature 022; contracts/articulos.openapi.yaml): el catálogo, la ficha y mis
 * pedidos. Funciones puras, probadas sin red.
 *
 * El precio, la modalidad y a nombre de quién va los decide el servidor: aquí solo se envían el
 * artículo, la variante y qué versión se ha leído (FR-011).
 */
import { enviar, pedir, type Resultado } from './api';
import { euros } from './formato';
import { fechaLarga } from './quedadas';
import type { EstadoPago, PagoResultado } from './pagos';

export const RUTA_ARTICULOS = '/area-penasagra/articulos-exclusivos';
export const RUTA_PEDIDOS = '/area-penasagra/pedidos';
export const rutaArticulo = (id: number | string) => `${RUTA_ARTICULOS}/${id}`;
export const API_PEDIDOS = '/api/area/yo/pedidos';
export const POR_PAGINA_PEDIDOS = 20;

export type Modalidad = 'gratis' | 'de_pago';
/** Mi pedido vivo de un artículo; `por_abrir`: Stripe no llegó a abrir su página de pago. */
export type PedidoDeArticulo = { id: number; estado_texto: string; variante: string | null; por_abrir: boolean };
export type ArticuloFila = { id: number; nombre: string; foto: string; modalidad: Modalidad; precio_centimos: number; pedido: PedidoDeArticulo | null };
export type CampanaCatalogo = { id: number; titulo: string; descripcion: string; fin: string; articulos: ArticuloFila[] };
export type Catalogo = { campanas: CampanaCatalogo[] };

export type Articulo = ArticuloFila & {
  descripcion: string;
  variantes: string[];
  version: number;
  pagos_disponibles: boolean;
  campana: { titulo: string; fin: string; recogida: string; recogida_fechas: string; condiciones: string; condiciones_version: number };
};

export type EstadoConfirmado = 'reservado' | 'en_produccion' | 'disponible' | 'entregado';
export type EstadoPedido = 'pendiente_pago' | 'en_revision' | EstadoConfirmado | 'expirado' | 'cancelado';
export type PasoPedido = { texto: string; hecho: boolean; actual: boolean; en: string | null };

export type Pedido = {
  id: number;
  articulo: string;
  /** Solo si ahora se puede pedir: para volver a su ficha. */
  articulo_id: number | null;
  foto: string;
  variante: string | null;
  modalidad: Modalidad;
  precio_centimos: number;
  estado: EstadoPedido;
  estado_texto: string;
  /** Vacío mientras no está confirmado. */
  pasos: PasoPedido[];
  campana: string;
  recogida: string;
  recogida_fechas: string;
  condiciones: string;
  creado_en: string;
  /** Un regalo sin entregar, con el plazo abierto (P39). */
  anulable: boolean;
  pago: { id: number; estado: EstadoPago; abierto: boolean; checkout_url: string | null; url_recibo: string | null } | null;
};
export type PaginaPedidos = { total: number; pedidos: Pedido[] };
/** `checkout_url` nulo: un regalo, ya reservado. */
export type PedidoHecho = { pedido: Pedido; checkout_url: string | null };

// ── Textos ───────────────────────────────────────────────────────────────────────────────────

export const TEXTOS_ARTICULOS = {
  articulos: 'Artículos exclusivos',
  descripcion: 'Artículos de la asociación para sus socios.',
  articulo: 'Artículo',
  catalogo: 'Catálogo',
  misPedidos: 'Mis pedidos',
  misPedidosTexto: 'Lo que has pedido, en qué punto está y dónde se recoge.',
  pestanas: 'Catálogo y pedidos',
  gratis: 'Gratis',
  // Catálogo (FR-007, FR-008).
  cargando: 'Cargando los artículos…',
  sinArticulos: 'Ahora no hay artículos que pedir',
  sinArticulosTexto: 'Cuando la asociación abra una campaña, verás aquí sus artículos.',
  soloSocios: 'Los artículos exclusivos son para socios',
  soloSociosTexto: 'Para verlos y pedirlos necesitas la cuota de socio al día. Lo que ya hayas pedido sigue en «Mis pedidos».',
  verMisPedidos: 'Ver mis pedidos',
  verCatalogo: 'Ver el catálogo',
  // Ficha (FR-009).
  cargandoFicha: 'Cargando el artículo…',
  noExiste: 'Este artículo no se puede pedir',
  noExisteTexto: 'Puede que la dirección no sea correcta o que su plazo haya terminado.',
  campana: 'Campaña',
  plazo: 'Se puede pedir hasta',
  recogida: 'Recogida',
  fechasRecogida: 'Fechas de recogida',
  condiciones: 'Condiciones',
  // Pedir (FR-010 a FR-016).
  pedirlo: 'Pídelo',
  unaUnidad: 'Una unidad por socio.',
  variante: 'Variante',
  eligeVariante: 'Elige una',
  faltaVariante: 'Elige una variante.',
  acepto: 'He leído y acepto las condiciones de este artículo.',
  faltaAceptar: 'Acepta las condiciones para continuar.',
  solicitarGratis: 'Solicitar gratis',
  reservarYPagar: 'Reservar y pagar',
  solicitando: 'Enviando tu pedido…',
  abriendoPago: 'Abriendo la página de pago…',
  comoSePaga: 'Pagarás en la página segura de Stripe. El pedido queda reservado cuando se confirma el cobro.',
  sinPagos: 'Ahora no se puede comprar en línea',
  sinPagosTexto: 'Vuelve a intentarlo más tarde o escribe a la organización.',
  sinAbrir: 'Empezaste este pedido, pero la página de pago no llegó a abrirse. Puedes volver a intentarlo.',
  paginaNoValida: 'No se ha podido abrir la página de pago. Vuelve a intentarlo.',
  // Tu pedido.
  tuPedido: 'Tu pedido',
  yaPedido: 'Ya has pedido este artículo.',
  reservado: 'Tu pedido está reservado',
  reservadoTexto: 'Te enviaremos un correo con los datos de la recogida.',
  // Mis pedidos (FR-038).
  cargandoPedidos: 'Cargando tus pedidos…',
  sinPedidos: 'Aún no has pedido nada',
  sinPedidosTexto: 'Aquí verás tus pedidos y en qué punto están.',
  paginas: 'Páginas de Mis pedidos',
  progreso: 'En qué punto está',
  pasoHecho: 'Hecho',
  pasoPendiente: 'Pendiente',
  verCondiciones: 'Condiciones que aceptaste',
  pendienteTexto: 'El pedido queda reservado cuando Stripe confirma el cobro.',
  procesandoTexto: 'Stripe está procesando tu pago. No hace falta que vuelvas a pagar.',
  porAbrirTexto: 'La página de pago no llegó a abrirse y no se te ha cobrado nada.',
  volverAPagar: 'Volver a intentarlo',
  enRevisionTexto: 'Hemos recibido tu pago y la organización lo está revisando. No hace falta que vuelvas a pagar.',
  expiradoTexto: 'El pago caducó sin completarse y el pedido no llegó a hacerse.',
  anularPedido: 'Anular el pedido',
  confirmarAnular: '¿Anular este pedido?',
  confirmarAnularTexto: 'Dejará de estar reservado. Podrás volver a pedirlo mientras siga abierto el plazo.',
  conservar: 'Conservar el pedido',
  anulando: 'Anulando…',
  anulado: 'pedido anulado.',
  anuladoSinCobro: 'pedido anulado. No se te ha cobrado nada.',
  caducadoSinCobro: 'el pago ya había caducado sin cobrarse. El pedido no está activo.',
  yaCobrado: 'el pago ya se había completado, así que el pedido no se ha anulado.',
  paraAnular: 'Si necesitas anularlo, escribe a la organización.',
  escribir: 'Escribir a la organización',
  // Resultado del pago (FR-039).
  pedidoReservado: 'Tu pedido está reservado. Tu cuota de socio no cambia.',
  pagoEnRevision: 'Hemos recibido tu pago y la organización lo está revisando. Mientras tanto, el pedido no está confirmado.',
  pagoRevisado: 'La organización ya ha revisado este pago. El estado del pedido está en «Mis pedidos».',
  pagoNoTerminado: 'No has terminado el pago en Stripe y el pedido no está reservado. Puedes continuarlo en la misma página de Stripe o anularlo.',
  pagoCerrado: 'Este pago no se completó y el pedido no se ha hecho. Puedes volver a pedirlo mientras siga abierto el plazo.',
  volverAlArticulo: 'Volver al artículo',
  siguePendiente: 'Stripe aún no nos ha confirmado el pago. Te enviaremos un correo cuando el pedido quede reservado, y puedes consultarlo cuando quieras en «Mis pedidos».',
} as const;

// ── Formatos ─────────────────────────────────────────────────────────────────────────────────

/** «Gratis» o «25,00 €»: el precio final (FR-008). */
export function textoPrecio(a: { modalidad: Modalidad; precio_centimos: number }): string {
  return a.modalidad === 'gratis' ? TEXTOS_ARTICULOS.gratis : euros(a.precio_centimos);
}

export function textoPlazo(fin: string): string {
  return `Se pueden pedir hasta el ${fechaLarga(fin)}.`;
}

/** «Mi pedido: Reservado · Talla M», en el catálogo. */
export function textoMiPedido(p: PedidoDeArticulo): string {
  return ['Tu pedido: ' + p.estado_texto.toLowerCase(), p.variante].filter(Boolean).join(' · ');
}

/** «Pedidos del 21 al 40 de 45». */
export function rangoPedidos(total: number, desplazamiento: number, mostrados: number): string {
  if (total === 1) return '1 pedido';
  if (mostrados === total) return `${total} pedidos`;
  return `Pedidos del ${desplazamiento + 1} al ${desplazamiento + mostrados} de ${total}`;
}

/** Confirmado y sin entregar: sigue pendiente de recoger. */
export function porRecoger(p: Pick<Pedido, 'estado'>): boolean {
  return p.estado === 'reservado' || p.estado === 'en_produccion' || p.estado === 'disponible';
}

export function confirmado(p: Pick<Pedido, 'estado'>): boolean {
  return porRecoger(p) || p.estado === 'entregado';
}

/** Un pedido sin confirmar explica por qué; los demás ya lo dicen con su progreso. */
export function explicaPedido(p: Pedido): string {
  if (p.estado === 'en_revision') return TEXTOS_ARTICULOS.enRevisionTexto;
  if (p.estado === 'expirado') return TEXTOS_ARTICULOS.expiradoTexto;
  if (p.estado !== 'pendiente_pago') return '';
  if (p.pago?.estado === 'procesando') return TEXTOS_ARTICULOS.procesandoTexto;
  return p.pago?.checkout_url ? TEXTOS_ARTICULOS.pendienteTexto : TEXTOS_ARTICULOS.porAbrirTexto;
}

/** Qué ha pasado al anular el pago de un pedido, tras el nombre del artículo: ya cobrado, no se anula. */
export function avisoPagoAnulado(pago: Pick<PagoResultado, 'estado'>): string {
  if (pago.estado === 'cancelado') return TEXTOS_ARTICULOS.anuladoSinCobro;
  if (pago.estado === 'expirado') return TEXTOS_ARTICULOS.caducadoSinCobro;
  return TEXTOS_ARTICULOS.yaCobrado;
}

/** Página de la dirección; lo que no sea un número entero positivo, la primera. */
export function desplazamientoDeUrl(consulta: string): number {
  const valor = new URLSearchParams(consulta).get('desplazamiento') ?? '';
  return /^[1-9][0-9]{0,8}$/.test(valor) ? Number(valor) : 0;
}

export function urlMisPedidos(desplazamiento: number): string {
  return desplazamiento > 0 ? `${RUTA_PEDIDOS}?desplazamiento=${desplazamiento}` : RUTA_PEDIDOS;
}

// ── Formulario ───────────────────────────────────────────────────────────────────────────────

export type ErroresPedido = { variante?: string; acepta?: string };

/** Lo mismo que comprueba el servidor, para avisar antes de enviar. */
export function validarPedido(a: Pick<Articulo, 'variantes'>, variante: string, acepta: boolean): ErroresPedido {
  const errores: ErroresPedido = {};
  if (a.variantes.length && !a.variantes.includes(variante)) errores.variante = TEXTOS_ARTICULOS.faltaVariante;
  if (!acepta) errores.acepta = TEXTOS_ARTICULOS.faltaAceptar;
  return errores;
}

// ── Peticiones ───────────────────────────────────────────────────────────────────────────────

export function pedirCatalogo(): Promise<Resultado<Catalogo>> {
  return pedir<Catalogo>('/api/area/campanas');
}

export function pedirArticulo(id: string): Promise<Resultado<Articulo>> {
  return pedir<Articulo>(`/api/area/articulos/${id}`);
}

/** Repetirlo devuelve el mismo pedido: nunca hay dos del mismo artículo (FR-012, FR-013). */
export function solicitar(a: Articulo, variante: string): Promise<Resultado<PedidoHecho>> {
  return enviar<PedidoHecho>(API_PEDIDOS, 'POST', { articulo_id: a.id, variante: variante || null, version: a.version, condiciones_version: a.campana.condiciones_version, acepta_condiciones: true });
}

export function pedirMisPedidos(desplazamiento: number): Promise<Resultado<PaginaPedidos>> {
  return pedir<PaginaPedidos>(`${API_PEDIDOS}?limite=${POR_PAGINA_PEDIDOS}&desplazamiento=${desplazamiento}`);
}

export function anularPedido(id: number): Promise<Resultado<Pedido>> {
  return enviar<Pedido>(`${API_PEDIDOS}/${id}/anular`, 'POST');
}
