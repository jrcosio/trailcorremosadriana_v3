/**
 * `GET /api/area/yo` (contracts/area-cuenta.openapi.yaml, `CuentaYo`). Lo usan el inicio y el
 * perfil; las features siguientes amplían `membresia` y `puede`.
 */
import type { Renovacion } from './renovacion';

export type PerfilCuenta = {
  nombre: string;
  apellidos: string;
  telefono: string;
  talla_camiseta: string | null;
  talla_sudadera: string | null;
  acepta_comunicaciones: boolean;
  acepta_comunicaciones_en: string | null;
  visible_en_listados: boolean;
  visible_en_listados_en: string | null;
  version: number;
};

export type CuentaYo = {
  id: number;
  nombre: string;
  apellidos: string;
  correo: string;
  verificada: boolean;
  perfil: PerfilCuenta;
  membresia: Membresia;
  /** Feature 016 (FR-021): la renovación automática, o nulo si no hay nada que decir de ella. */
  renovacion: Renovacion | null;
  /** Feature 019 (R17): si está abierto y cuántas solicitudes esperan su respuesta. */
  pasaporte: { abierto: boolean; por_responder: number };
  /** Feature 020: tiene una designación vigente y puede organizar quedadas. */
  organizador: boolean;
  /** Feature 025 (FR-024): con los artículos cerrados, el inicio enlaza sus pedidos si los tiene. */
  tiene_pedidos: boolean;
  puede: { editar_perfil: boolean; cambiar_password: boolean };
};

// ── Membresía, planes, carnet y verificador (feature 014; contracts/area-membresia.openapi.yaml) ──

/** Calculado en cada petición; la 014 nunca produce «pendiente» (llega con el pago, 015). */
export type EstadoMembresia = 'sin_membresia' | 'pendiente' | 'activa' | 'caducada' | 'suspendida';

export type CodigoPlan = 'base' | 'colaborador';

export type PlanResumen = { codigo: CodigoPlan; nombre: string };

/** Campo `membresia` de `GET /api/area/yo`. */
export type Membresia = {
  estado: EstadoMembresia;
  numero: number | null;
  plan: PlanResumen | null;
  renovacion: 'manual' | 'automatica' | null;
  vigente_hasta: string | null;
  caducada_en: string | null;
  /** Feature 015 · US3 (FR-030): pago de cuota sin terminar, también al renovar. */
  pago_abierto_id: number | null;
};

/** Modalidad de `GET /api/area/planes`: importe nulo = «Importe pendiente de aprobación». */
export type PlanArea = {
  codigo: CodigoPlan;
  nombre: string;
  descripcion: string;
  importe_centimos: number | null;
  moneda: 'EUR';
  renovacion_manual: boolean;
  renovacion_automatica: boolean;
  contratable: boolean;
  motivo_no_contratable: string | null;
};

/** `GET /api/area/yo/carnet`. El QR es un trazado SVG (`d` de un único `<path>`). */
export type Carnet = {
  numero: number;
  nombre: string;
  apellidos: string;
  plan: PlanResumen;
  estado: 'activa';
  vigente_hasta: string;
  emitido_en: string;
  qr: { tamano: number; trazado: string };
};

/** `GET /api/area/verificar/{token}`: uno de dos cuerpos, sin más datos (P24). */
export type Verificacion =
  | { resultado: 'activo'; titular: string; valido_hasta: string }
  | { resultado: 'no_activo' };
