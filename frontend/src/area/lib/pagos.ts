/**
 * Pagos del área (feature 015; contracts/area-pagos.openapi.yaml): la cuota y, desde la 022, los
 * artículos exclusivos. La web nunca decide un pago: solo pide al servidor el estado que Stripe le
 * ha confirmado (FR-013). El importe sale siempre del plan en el servidor; aquí solo se envían la
 * modalidad, la renovación y, con la automática, su aceptación (FR-003; 016, FR-005).
 */
import { enviar, pedir, type Resultado } from './api';
import type { Pedido } from './articulos';
import type { CodigoPlan, Membresia, PlanResumen } from './cuenta';
import type { Automatica, ModoRenovacion, Renovacion } from './renovacion';

export type EstadoPago =
  | 'pendiente'
  | 'procesando'
  | 'pagado'
  | 'fallido'
  | 'expirado'
  | 'cancelado'
  | 'reembolsado_parcial'
  | 'reembolsado'
  | 'disputado';

export type FinalidadCuota = 'cuota_alta' | 'cuota_renovacion';
export type FinalidadPago = FinalidadCuota | 'pedido_articulo';

/** Esquema PagoCorredor: sin referencias de Stripe salvo la página para continuar el pago. */
export type PagoCorredor = {
  id: number;
  finalidad: FinalidadPago;
  concepto: string;
  plan: PlanResumen | null;
  /** Feature 016 (FR-018): si lo cobró una renovación automática. */
  renovacion: ModoRenovacion | null;
  importe_centimos: number;
  reembolsado_centimos: number;
  moneda: 'EUR';
  estado: EstadoPago;
  estado_texto: string;
  abierto: boolean;
  en_revision: boolean;
  creado_en: string;
  pagado_en: string | null;
  url_recibo: string | null;
  checkout_url: string | null;
};

/** Esquema ResultadoPago: con número y vigencia solo si el pago concedió una anualidad. */
// `alta`: si la anualidad del pago fue la primera del socio, como el correo (FR-010; convergencia T109).
// `pedido`: solo en el pago de un artículo, que nunca toca la cuota (feature 022, FR-019 y FR-039).
export type PagoResultado = PagoCorredor & { membresia: { numero: number; vigente_hasta: string; alta: boolean } | null; pedido: Pedido | null };

/** Modalidad de Mi membresía: importe nulo = «Importe pendiente de aprobación». */
export type PlanMembresia = {
  codigo: CodigoPlan;
  nombre: string;
  descripcion: string;
  importe_centimos: number | null;
  moneda: 'EUR';
  contratable: boolean;
  motivo_no_contratable: string | null;
  /** Feature 016 (FR-001): con qué renovaciones se puede contratar en línea ahora. */
  renovaciones: ModoRenovacion[];
};

export type MotivoBloqueo = 'sin_verificar' | 'cuenta_no_activa' | 'suspendida' | 'anualidad_futura' | 'renovacion_automatica';

/** `GET /api/area/yo/membresia`: todo lo que necesita Mi membresía en una llamada (R15, P27). */
export type MembresiaPagos = {
  membresia: Membresia;
  pagos_disponibles: boolean;
  motivo_no_disponible: string | null;
  bloqueo: { motivo: MotivoBloqueo; texto: string; hasta: string | null } | null;
  planes: PlanMembresia[];
  pago_abierto: PagoCorredor | null;
  finalidad: FinalidadCuota;
  inicio_previsto: string | null;
  condiciones: { version: string | null; aceptadas_en: string | null };
  renovacion: Renovacion;
  automatica: Automatica;
};

export type PaginaPagos = { total: number; pagos: PagoCorredor[] };
/** `pago_id` es nulo si la renovación automática empieza más adelante: hoy no hay pago (016, FR-008). */
export type CheckoutCreado = { pago_id: number | null; checkout_url: string };

export const POR_PAGINA = 20;
export const RUTA_MIS_PAGOS = '/area-penasagra/pagos';

/** Solo admite la página de pago alojada (https); la dirección la da el servidor (FR-012, FR-033). */
export function esPaginaDePago(url: string): boolean {
  try {
    return new URL(url).protocol === 'https:';
  } catch {
    return false;
  }
}

/** Con `actualizar`, el servidor consulta antes a Stripe: al volver de él (016, FR-026). */
export function membresia(actualizar = false): Promise<Resultado<MembresiaPagos>> {
  return pedir<MembresiaPagos>(`/api/area/yo/membresia${actualizar ? '?actualizar=1' : ''}`);
}

/** La aceptación viaja solo con la automática, y solo si la persona marcó la casilla (016, FR-003). */
export function iniciarPago(plan: CodigoPlan, renovacion: ModoRenovacion = 'manual'): Promise<Resultado<CheckoutCreado>> {
  return enviar<CheckoutCreado>('/api/area/yo/checkout', 'POST', renovacion === 'automatica' ? { plan, renovacion, acepta_renovacion: true } : { plan, renovacion });
}

export function pagos(desplazamiento = 0, limite = POR_PAGINA): Promise<Resultado<PaginaPagos>> {
  return pedir<PaginaPagos>(`/api/area/yo/pagos?limite=${limite}&desplazamiento=${desplazamiento}`);
}

export function pago(id: number): Promise<Resultado<PagoResultado>> {
  return pedir<PagoResultado>(`/api/area/yo/pagos/${id}`);
}

export function anularPago(id: number): Promise<Resultado<PagoResultado>> {
  return enviar<PagoResultado>(`/api/area/yo/pagos/${id}/anular`, 'POST');
}

/** Ruta de la página de resultado, la misma que reciben `success_url` y `cancel_url`. */
export function rutaResultado(id: number, cancelado = false): string {
  return `/area-penasagra/pagos/resultado?pago=${id}${cancelado ? '&cancelado=1' : ''}`;
}
