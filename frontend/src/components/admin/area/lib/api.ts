/**
 * Cliente del grupo «Área Peñasagra» del panel (feature 013, R20). Usa la sesión y la cookie CSRF
 * del panel (`apiFetch` por defecto) y los mismos resultados con tipo que el área. No pasa por
 * `SiteData` ni por `guardarCambios`: cada vista pide sus datos paginados.
 */
import { apiFetch } from '@/lib/api';
import { interpretar, MENSAJE_RED, type Resultado } from '@/area/lib/api';
import type { AccesoPasaporte } from '@/area/lib/pasaporte';
import type { EstadosModulos } from './modulos';

export type { Resultado };

export type Pagina<T> = { elementos: T[]; total: number; limite: number; desplazamiento: number };

export const POR_PAGINA = 25;

/** `?clave=valor&…` sin los valores vacíos; cadena vacía si no queda ninguno. */
export function consulta(parametros: Record<string, string | number | boolean | null | undefined>): string {
  const q = new URLSearchParams();
  for (const [clave, valor] of Object.entries(parametros)) if (valor !== undefined && valor !== null && valor !== '') q.set(clave, String(valor));
  const texto = q.toString();
  return texto ? `?${texto}` : '';
}

/** «Del 26 al 50 de 120»: rango visible de una página (sin elementos: «Sin resultados»). */
export function rangoPagina(p: Pick<Pagina<unknown>, 'total' | 'desplazamiento'> & { mostrados: number }): string {
  if (!p.total || !p.mostrados) return 'Sin resultados';
  return `Del ${p.desplazamiento + 1} al ${p.desplazamiento + p.mostrados} de ${p.total}`;
}

export async function pedirPanel<T>(url: string, init: RequestInit = {}): Promise<Resultado<T>> {
  try {
    return await interpretar<T>(await apiFetch(url, init));
  } catch {
    return { tipo: 'red', mensaje: MENSAJE_RED };
  }
}

export function enviarPanel<T>(url: string, cuerpo: unknown = {}, metodo: 'POST' | 'PATCH' = 'POST'): Promise<Resultado<T>> {
  return pedirPanel<T>(url, { method: metodo, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cuerpo) });
}

// ── Datos del panel (contracts/admin-area.openapi.yaml) ─────────────────────────────────────

export type EstadoCuenta = 'activa' | 'suspendida' | 'baja';

export type CuentaPanel = {
  id: number;
  nombre: string;
  apellidos: string;
  correo: string;
  estado: EstadoCuenta;
  verificada: boolean;
  creado_en: string;
  ultimo_acceso_en: string | null;
  /** Feature 014 (US10, P22): creada desde el panel y sin activar todavía. */
  invitacion_pendiente: boolean;
};

export type RegistroAuditoria = {
  id: number;
  creado_en: string;
  actor_tipo: 'administrador' | 'cuenta' | 'sistema';
  actor_id: number | null;
  actor: string;
  accion: string;
  entidad: string;
  entidad_id: string;
  motivo: string | null;
  datos: Record<string, unknown>;
};

export type CuentaPanelFicha = CuentaPanel & {
  telefono: string;
  talla_camiseta: string | null;
  talla_sudadera: string | null;
  acepta_comunicaciones: boolean;
  visible_en_listados: boolean;
  /** Nulas mientras la invitación está pendiente (feature 014, research R12). */
  condiciones_version: string | null;
  condiciones_aceptadas_en: string | null;
  correo_verificado_en: string | null;
  suspendida_en: string | null;
  motivo_suspension: string | null;
  baja_en: string | null;
  version: number;
  sesiones_activas: number;
  ultimas_acciones: RegistroAuditoria[];
  /** Feature 014 (US1): estado de la membresía e inicio de una anualidad registrada ahora. */
  membresia: MembresiaCuenta;
  /** Feature 014 (US10): cuándo y quién creó la cuenta desde el panel. */
  invitada_en: string | null;
  invitada_por: string | null;
};

export type ResumenArea = {
  cuentas: {
    total: number;
    verificadas: number;
    activas: number;
    suspendidas: number;
    bajas: number;
  };
  correos: { pendientes: number; fallidos: number };
  worker: {
    ultimo_intento_en: string | null;
    ultimo_exito_en: string | null;
    ultimo_envio_en: string | null;
    ultimo_error: string | null;
  };
  /** Feature 014 · US8: bloque de socios con su periodo (research R15). */
  socios: ResumenSocios;
  /** Feature 015 · US7 (FR-046, research R16): cuotas del mismo periodo y estado de los pagos. */
  cuotas: ResumenCuotas;
  /** Feature 017 · US8 (FR-037–FR-039). */
  avisos: ResumenAvisos;
  procesos: ProcesoPanel[];
  /** Feature 018 · US7 (FR-029). */
  ventajas: ResumenVentajas;
  /** Feature 019 (FR-047). */
  pasaporte: ResumenPasaporte;
  /** Feature 020 (FR-039). */
  quedadas: ResumenQuedadas;
  /** Feature 022 (FR-040): las ventas del mismo periodo, aparte de las cuotas. */
  articulos: ResumenArticulos;
};

// ── Socios, anualidades, planes e invitaciones (feature 014; contracts/admin-socios.openapi.yaml) ──

export type EstadoMembresia = 'sin_membresia' | 'pendiente' | 'activa' | 'caducada' | 'suspendida';
export type CodigoPlan = 'base' | 'colaborador';
/** `stripe` = «Pago en línea»; `manual` = «Registrada por administración»; `cortesia` = «Cortesía». */
export type OrigenAnualidad = 'stripe' | 'manual' | 'cortesia';
export type MedioPago = 'efectivo' | 'bizum' | 'transferencia';
export type Renovacion = 'manual' | 'automatica';
export type PlanResumen = { codigo: CodigoPlan; nombre: string };

export type SocioFila = {
  id: number;
  cuenta_id: number;
  numero: number;
  nombre: string;
  apellidos: string;
  correo: string;
  plan: PlanResumen;
  estado: EstadoMembresia;
  estado_cuenta: EstadoCuenta;
  alta: string;
  vencimiento: string | null;
  renovacion: Renovacion;
  origen_alta: OrigenAnualidad;
};

export type AnualidadPanel = {
  id: number;
  plan: PlanResumen;
  inicio: string;
  fin: string;
  origen: OrigenAnualidad;
  medio: MedioPago | null;
  importe_centimos: number;
  moneda: 'EUR';
  motivo: string | null;
  cobrado_el: string | null;
  registrada_por: string | null;
  registrada_en: string;
  vigente: boolean;
  revocada_en: string | null;
  motivo_revocacion: string | null;
  revocada_por: string | null;
  /** Feature 015 · US7.9: el pago en línea que la concedió («Ver pago»); nulo en las demás. */
  pago_id: number | null;
};

export type SocioFicha = SocioFila & {
  telefono: string | null;
  verificada: boolean;
  invitacion_pendiente: boolean;
  vigente_hasta: string | null;
  /** Inicio de una anualidad registrada ahora; nulo = «ahora» (research R16). */
  inicio_siguiente: string | null;
  suspendido_en: string | null;
  motivo_suspension: string | null;
  version: number;
  anualidades: AnualidadPanel[];
  carnet_emitido_en: string | null;
  ultimas_acciones: RegistroAuditoria[];
  /** Feature 016 · US8 (FR-046): la renovación automática más reciente; nula si nunca la tuvo. */
  suscripcion: SuscripcionPanel | null;
  /** Feature 017 · US6 (FR-028): sus últimos avisos y los que se le pueden reenviar ahora. */
  avisos: AvisosSocio;
};

/** Esquema SuscripcionPanel (feature 016; contracts/admin-renovacion.openapi.yaml). */
export type SuscripcionPanel = {
  estado: 'activa' | 'desactivada' | 'cobro_fallido' | 'cobrando' | 'sin_terminar' | 'terminada';
  estado_texto: string;
  plan: PlanResumen | null;
  importe_centimos: number;
  aceptada_en: string;
  condiciones_version: string | null;
  proximo_cargo_en: string | null;
  periodo_fin: string | null;
  motivo_texto: string | null;
  desactivada_en: string | null;
  /** Se pidió a Stripe y no respondió: la completa la conciliación o la resincronización (FR-038). */
  cancelacion_pendiente: boolean;
  stripe_subscription_id: string | null;
};

/** `POST /socios/{id}/resincronizar`: lo que ha cambiado, en palabras; vacío si todo estaba al día. */
export type Resincronizacion = { cambios: string[]; socio: SocioFicha };

export type AltaAnualidad = {
  plan: CodigoPlan;
  origen: 'manual' | 'cortesia';
  medio?: MedioPago | null;
  importe_centimos: number;
  motivo: string;
  cobrado_el?: string | null;
  inicio_previsto: string | null;
};

export type PlanPanel = {
  id: number;
  codigo: CodigoPlan;
  nombre: string;
  descripcion: string;
  importe_centimos: number | null;
  moneda: 'EUR';
  visible: boolean;
  renovacion_manual: boolean;
  renovacion_automatica: boolean;
  /** Editable desde la feature 015 (US9): el servidor lo comprueba en Stripe al guardar. */
  stripe_price_unico: string | null;
  /** Editable desde la feature 016 (US1, FR-048), con la misma comprobación en Stripe. */
  stripe_price_recurrente: string | null;
  contratable: boolean;
  motivo_no_contratable: string | null;
  contratable_automatica: boolean;
  motivo_no_contratable_automatica: string | null;
  /** Feature 016 · US10 (P29): renovaciones que se desactivan si cambia el importe. */
  renovaciones_activas: number;
  version: number;
  actualizado_en: string;
};

export type PlanCambio = {
  nombre?: string;
  descripcion?: string;
  importe_centimos?: number | null;
  visible?: boolean;
  renovacion_manual?: boolean;
  /** Feature 015 · US9 (R14): `price_…` o nulo para quitarlo. */
  stripe_price_unico?: string | null;
  /** Feature 016 · US1 (FR-048). */
  renovacion_automatica?: boolean;
  stripe_price_recurrente?: string | null;
  version: number;
};

export type Invitar = { nombre: string; apellidos: string; correo: string };

/** Resultado de crear e invitar: el 409 trae el `cuenta_id` de la cuenta que ya usa el correo. */
export type ResultadoInvitar = Resultado<CuentaPanelFicha> | { tipo: 'existe'; mensaje: string; cuenta_id: number | null };

/** `POST /api/admin/area/cuentas/invitar` (feature 014, US10, decisión P22, FR-042). */
export async function invitarCuenta(datos: Invitar): Promise<ResultadoInvitar> {
  try {
    const r = await apiFetch('/api/admin/area/cuentas/invitar', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(datos) });
    if (r.status !== 409) return await interpretar<CuentaPanelFicha>(r);
    const cuerpo = (await r.json().catch(() => ({}))) as { error?: unknown; cuenta_id?: unknown };
    return {
      tipo: 'existe',
      mensaje: typeof cuerpo.error === 'string' ? cuerpo.error : 'Ya existe una cuenta con ese correo.',
      cuenta_id: typeof cuerpo.cuenta_id === 'number' ? cuerpo.cuenta_id : null,
    };
  } catch {
    return { tipo: 'red', mensaje: MENSAJE_RED };
  }
}

/** Bloque `membresia` de la ficha de la cuenta (feature 014). */
export type MembresiaCuenta = {
  socio_id: number | null;
  numero: number | null;
  estado: EstadoMembresia;
  vigente_hasta: string | null;
  inicio_siguiente: string | null;
};

/** Total de un indicador y los filtros exactos de `GET /socios` que lo reproducen (R15). */
export type Indicador = { total: number; filtro: Record<string, string | number> };

export type ResumenSocios = {
  vigentes: Indicador;
  caducan_7: Indicador;
  caducan_30: Indicador;
  caducados: Indicador;
  suspendidos: Indicador;
  periodo: { desde: string; hasta: string };
  altas: Record<OrigenAnualidad, Indicador>;
};

// ── Cuotas, pagos e incidencias (feature 015; contracts/admin-pagos.openapi.yaml) ──────────

export type EstadoPago = 'pendiente' | 'procesando' | 'pagado' | 'fallido' | 'expirado' | 'cancelado' | 'reembolsado_parcial' | 'reembolsado' | 'disputado';
export type FinalidadPago = 'cuota_alta' | 'cuota_renovacion' | 'pedido_articulo';
export type EstadoPagos = 'desactivados' | 'sin_configurar' | 'activos_pruebas' | 'activos_reales';

/** Quién pagó: «Nombre Apellidos» o «Cuenta dada de baja» si está anonimizada. */
export type PersonaPago = { cuenta_id: number; nombre: string; numero_socio: number | null; estado_cuenta: EstadoCuenta };

export type PagoFila = {
  id: number;
  persona: PersonaPago;
  plan: PlanResumen | null;
  finalidad: FinalidadPago;
  concepto: string;
  renovacion: Renovacion | null;
  importe_centimos: number;
  cobrado_centimos: number | null;
  moneda: 'EUR';
  reembolsado_centimos: number;
  estado: EstadoPago;
  estado_texto: string;
  creado_en: string;
  pagado_en: string | null;
  incidencia_abierta: boolean;
  /** «Pagado · en revisión» de data-model: pagado, sin anualidad y sin revisar (US8). */
  en_revision: boolean;
  modo_real: boolean;
};

export type AvisoStripe = {
  id: number;
  stripe_event_id: string;
  tipo: string;
  estado: 'recibido' | 'procesado' | 'ignorado' | 'error';
  intentos: number;
  recibido_en: string;
  procesado_en: string | null;
  ultimo_error: string | null;
};

export type TipoIncidencia = 'importe' | 'moneda' | 'plan' | 'finalidad' | 'titular' | 'sesion' | 'pago_desconocido' | 'entorno' | 'cuenta_no_activa' | 'pago_cerrado' | 'concesion_fallida' | 'duplicado' | 'factura' | 'cobro_fallido' | 'reembolso' | 'disputa' | 'suscripcion';

export type IncidenciaPago = {
  id: number;
  pago_id: number | null;
  persona: PersonaPago | null;
  tipo: TipoIncidencia;
  tipo_texto: string;
  detalle: string;
  datos: Record<string, unknown>;
  estado: 'abierta' | 'resuelta';
  nota_resolucion: string | null;
  resuelta_por: string | null;
  resuelta_en: string | null;
  creado_en: string;
  version: number;
};

export type PagoFicha = PagoFila & {
  stripe: { checkout: string | null; payment_intent: string | null; precio: string | null; checkout_expira_en: string | null; factura: string | null; suscripcion: string | null };
  /** Feature 016 · US7: estado de la disputa en palabras; nulo si no la hubo. */
  disputa: string | null;
  anualidad: { id: number; socio_id: number; numero_socio: number; inicio: string; fin: string; revocada_en: string | null } | null;
  /** Feature 022: el pedido, si el pago es de un artículo. */
  pedido: { id: number; estado_texto: string } | null;
  avisos: AvisoStripe[];
  incidencias: IncidenciaPago[];
  url_recibo: string | null;
  motivo_fallo: string | null;
};

export type PaginaPagosPanel = { total: number; pagos: PagoFila[] };
export type PaginaIncidencias = { total: number; incidencias: IncidenciaPago[] };

/** Estado del filtro del listado: los de la base más los derivados (data-model «Estados derivados»). */
export type EstadoFiltroPago = EstadoPago | 'abierto' | 'en_revision' | 'cobrado';

/** Indicador de dinero o de avisos del resumen: su total, su importe y el listado que lo reproduce. */
export type IndicadorPagos = { total: number; importe_centimos?: number; filtro: Record<string, string | number | boolean>; listado?: 'pagos' | 'socios' | 'incidencias' | 'avisos' | 'ventajas' | 'vinculaciones' | 'quedadas' };

export type ResumenCuotas = {
  cobradas: IndicadorPagos;
  reembolsado_centimos: number;
  neto_centimos: number;
  por_administracion: IndicadorPagos;
  pendientes: IndicadorPagos;
  /** Cobros de una cuota que no salieron en el periodo (feature 017, FR-039). */
  fallidas: IndicadorPagos;
  incidencias_abiertas: IndicadorPagos;
  estado_pagos: EstadoPagos;
};

export type ResumenArticulos = { cobrados: IndicadorPagos; reembolsado_centimos: number; neto_centimos: number; pendientes: IndicadorPagos };

export type ConfiguracionPagos = {
  estado_pagos: EstadoPagos;
  planes: { codigo: CodigoPlan; nombre: string; importe_centimos: number | null; stripe_price_unico: string | null; stripe_price_recurrente: string | null; contratable: boolean; motivo_no_contratable: string | null; contratable_automatica: boolean; motivo_no_contratable_automatica: string | null }[];
};

// ── Avisos, ajustes y procesos (feature 017; contracts/admin-avisos.openapi.yaml) ───────────

export type TipoAviso = 'alta' | 'renovacion' | 'vencimiento' | 'proximo_cargo' | 'caducada' | 'cobro_fallido' | 'renovacion_activada' | 'renovacion_desactivada' | 'cuota_cambiada';
export type EstadoAviso = 'pendiente' | 'fallido' | 'enviado' | 'omitido';

/** Ni la dirección ni el contenido del correo (FR-026). */
export type AvisoPanel = {
  id: number;
  tipo: TipoAviso;
  tipo_texto: string;
  /** El día de aviso de un recordatorio («30 días antes»); nulo en los demás. */
  dias: number | null;
  persona: PersonaPago & { socio_id: number | null };
  estado: EstadoAviso;
  estado_texto: string;
  debido_en: string;
  creado_en: string;
  resuelto_en: string | null;
  intentos: number;
  proximo_intento_en: string | null;
  error: string | null;
  motivo_texto: string | null;
  reenvio: boolean;
};

export type PaginaAvisos = Pagina<AvisoPanel> & { totales: Record<EstadoAviso, number> };
export type AvisoReintentado = { aviso: AvisoPanel; mensaje: string };
export type Reenviable = { tipo: TipoAviso; texto: string };
export type AvisosSocio = { ultimos: AvisoPanel[]; total: number; reenviables: Reenviable[] };

/** Feature 025 (FR-018): además, el estado de cada módulo; el del Pasaporte viene de la 019. */
export type AjustesPanel = EstadosModulos & {
  dias_aviso: number[];
  aviso_caducidad: boolean;
  horas_alerta: number;
  /** Feature 024 (FR-010, P43): si se puede escribir a los socios que no han marcado la casilla. */
  informacion_a_socios: boolean;
  horario: { desde: string; hasta: string };
  version: number;
  actualizado_en: string;
};

export type PlantillaFila = { nombre: string; titulo: string; cuando: string; asunto: string };
export type ParteCorreo = { texto: string; url?: string };
/** Un texto, un enlace en su propia línea o, desde la feature 024, un párrafo con enlaces dentro. */
export type BloquePlantilla = ParteCorreo | { partes: ParteCorreo[] };
export type PlantillaPanel = PlantillaFila & { bloques: BloquePlantilla[]; pie: BloquePlantilla[] };

/** Un proceso periódico y su alerta, si lleva demasiado sin terminar bien (FR-037, FR-038). */
export type ProcesoPanel = { nombre: string; titulo: string; ultimo_exito_en: string | null; ultimo_error: string | null; retrasado: boolean; alerta: string | null };
export type ResumenAvisos = { en_cola: IndicadorPagos; fallidos: IndicadorPagos };

/** Lo que espera a la administración en el Pasaporte, y quién lo puede usar (feature 019). */
/** Quedadas publicadas que aún no han salido y, de ellas, las que solo gestiona el panel. */
export type ResumenQuedadas = { proximas: IndicadorPagos; sin_organizador: IndicadorPagos };

export type ResumenPasaporte = { acceso: AccesoPasaporte; en_pausa: boolean; pendientes: IndicadorPagos; en_revision: IndicadorPagos };

/** Empresas habilitadas y ventajas que se ven ahora; lo demás, en `lib/ventajas.ts` (feature 018). */
export type ResumenVentajas = { empresas_habilitadas: IndicadorPagos; visibles: IndicadorPagos };
