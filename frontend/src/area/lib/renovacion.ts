/**
 * Renovación automática de la cuota (feature 016; contracts/area-renovacion.openapi.yaml). Tipos,
 * llamadas, textos y las reglas de lo que se ofrece. Como en la 015, el navegador no decide nada:
 * el importe, las fechas y las acciones que proceden los da el servidor (FR-005, FR-020).
 */
import { enviar, type Resultado } from './api';
import type { CodigoPlan, PlanResumen } from './cuenta';
import { euros, fechaHoraPeninsular, fechaPeninsular } from './formato';
import type { MembresiaPagos, PlanMembresia } from './pagos';

export type ModoRenovacion = 'manual' | 'automatica';
export type EstadoRenovacion = 'ninguna' | 'activa' | 'desactivada' | 'cobro_fallido' | 'cobrando' | 'sin_terminar';
export type AccionRenovacion = 'metodo_pago' | 'desactivar' | 'reanudar' | 'continuar' | 'descartar';

/** Esquema Renovacion: el bloque de Mi membresía, con solo las acciones que proceden (FR-020). */
export type Renovacion = {
  modo: ModoRenovacion;
  estado: EstadoRenovacion;
  plan: PlanResumen | null;
  importe_centimos: number | null;
  proximo_cargo_en: string | null;
  periodo_fin: string | null;
  proximo_intento_en: string | null;
  motivo: string | null;
  motivo_texto: string | null;
  desactivada_en: string | null;
  checkout_url: string | null;
  version: number;
  acciones: AccionRenovacion[];
};

/** Esquema Automatica: lo que hay que saber antes de contratarla (FR-002, FR-008). */
export type Automatica = {
  disponible: boolean;
  motivo: string | null;
  /** Nulo: el primer cargo es hoy. */
  primer_cargo_en: string | null;
  siguiente_cargo_en: string | null;
};

export const RUTA_MEMBRESIA = '/area-penasagra/membresia';
/** Dirección de vuelta de Stripe: pide el estado real antes de mostrarlo (FR-026). */
export const RUTA_VUELTA = `${RUTA_MEMBRESIA}?actualizar=1`;

/** Desactivar la siguiente renovación, o volver a activarla con una aceptación nueva (FR-022, FR-024). */
export function cambiarRenovacion(modo: ModoRenovacion, version: number): Promise<Resultado<Renovacion>> {
  return enviar<Renovacion>('/api/area/yo/renovacion', 'POST', modo === 'automatica' ? { modo, version, acepta_renovacion: true } : { modo, version });
}

export function descartarActivacion(): Promise<Resultado<Renovacion>> {
  return enviar<Renovacion>('/api/area/yo/renovacion/descartar', 'POST');
}

export function abrirPortal(): Promise<Resultado<{ portal_url: string }>> {
  return enviar<{ portal_url: string }>('/api/area/yo/portal', 'POST');
}

export const TEXTOS_RENOVACION = {
  // Elegir la renovación y revisarla antes de pagar (US1, FR-001–FR-003).
  eligeRenovacion: '¿Cómo quieres renovar?',
  manual: 'Manual',
  manualTexto: 'Pagas un año. Cuando termine, lo renuevas tú si quieres.',
  automatica: 'Automática · cargo anual',
  automaticaTexto: 'Se te cobra cada año hasta que la desactives. Puedes hacerlo cuando quieras.',
  activarTitulo: 'Activar la renovación automática',
  hoy: 'Hoy',
  hoyNada: 'Hoy no se cobra nada.',
  cadaCargo: 'Cada cargo',
  primerCargo: 'Primer cargo',
  primerCargoHoy: 'Hoy, al completar el pago en Stripe.',
  siguienteCargo: 'Siguiente cargo',
  desactivarla: 'Desactivarla',
  desactivarlaTexto: 'Cuando quieras, desde Mi membresía. Conservas lo que ya hayas pagado.',
  siCambia: 'Si cambia la cuota',
  siCambiaTexto: 'No se te cobrará el importe nuevo sin que vuelvas a aceptarlo.',
  faltaAceptar: 'Marca la casilla para aceptar los cargos anuales.',
  continuarEnStripe: 'Continuar en Stripe',
  // El bloque Renovación (US3, FR-019).
  renovacion: 'Renovación',
  modo: 'Modo',
  proximoCargo: 'Próximo cargo',
  finDeTuAnualidad: 'Tu anualidad termina',
  modoManual: 'Manual: tu cuota no se renueva sola. Cuando termine, la renuevas tú.',
  desactivada: 'Renovación desactivada',
  sinMasCargos: 'No se te hará ningún cargo más.',
  cobroFallido: 'No hemos podido cobrar tu renovación',
  sinMasIntentos: 'No hay más intentos de cobro previstos.',
  cobroFallidoQueHacer: 'Cambia la tarjeta para que se pueda cobrar, o desactiva la renovación si no quieres seguir. Tu membresía no se amplía hasta que se complete el pago.',
  cobrando: 'Se está cobrando tu renovación',
  cobrandoTexto: 'Stripe suele tardar alrededor de una hora desde que termina la anualidad. Tu carnet volverá a ser válido en cuanto se confirme el cobro.',
  sinTerminar: 'Tienes una activación sin terminar',
  sinTerminarTexto: 'Continúala en Stripe o descártala. Hoy no se cobra nada.',
  // Acciones (FR-020).
  metodoDePago: 'Gestionar el método de pago',
  abriendoPortal: 'Abriendo Stripe…',
  desactivar: 'Desactivar la renovación',
  desactivando: 'Desactivando…',
  reanudar: 'Volver a activarla',
  reanudando: 'Activando…',
  continuar: 'Continuar',
  descartar: 'Descartarla',
  descartando: 'Descartando…',
  // Diálogos.
  desactivarTitulo: '¿Desactivar la renovación automática?',
  desactivarConFallo: 'Stripe dejará de intentar este cobro y no se te hará ninguno más. Podrás renovar cuando quieras.',
  desactivarSinFecha: 'No se te hará ningún cargo más.',
  reanudarTitulo: '¿Volver a activar la renovación automática?',
  descartarTitulo: '¿Descartar la activación?',
  descartarTexto: 'La cerraremos en Stripe. Tu membresía no cambia y podrás activarla de nuevo cuando quieras.',
  // Avisos tras cada acción.
  hechaDesactivar: 'Renovación desactivada. No se te hará ningún cargo más.',
  hechaReanudar: 'Renovación automática activada. Hoy no se ha cobrado nada.',
  hechaDescartar: 'Activación descartada.',
  // Inicio, Mis pagos y resultado.
  verRenovacion: 'Ver mi renovación',
  renovacionAutomatica: 'Renovación automática',
  devuelto: 'Devuelto',
  cobroFallidoResultado: 'Stripe no ha podido cobrar tu renovación. En Mi membresía puedes cambiar la tarjeta o desactivarla.',
  // Mi perfil, antes de la baja (FR-039).
  bajaConRenovacion: 'Si solo quieres que no se te cobre más, no hace falta que te des de baja: desactiva la renovación automática en Mi membresía y conservas tu cuenta, tu número y tu carnet hasta que termine lo que ya has pagado. Si te das de baja, cancelamos antes los cargos futuros.',
} as const;

const T = TEXTOS_RENOVACION;

/** Las renovaciones que se pueden contratar ahora: con un año ya pagado, la manual no (FR-030). */
export function renovacionesDe(datos: MembresiaPagos, plan: PlanMembresia): ModoRenovacion[] {
  return plan.renovaciones.filter((r) => r === 'automatica' || datos.bloqueo?.motivo !== 'anualidad_futura');
}

/** La manual aparece elegida; la automática es siempre una elección activa (US1.1, FR-002). */
export function renovacionInicial(datos: MembresiaPagos, plan: PlanMembresia | null): ModoRenovacion | null {
  return plan && renovacionesDe(datos, plan).includes('manual') ? 'manual' : null;
}

/** La modalidad con la que se puede activar la automática ahora, si la hay (FR-020). */
export function planParaActivar(datos: MembresiaPagos, elegido: CodigoPlan | null): CodigoPlan | null {
  const { bloqueo, automatica, pago_abierto, pagos_disponibles, renovacion } = datos;
  if (!pagos_disponibles || pago_abierto || !automatica.disponible || renovacion.estado !== 'ninguna') return null;
  if (bloqueo && bloqueo.motivo !== 'anualidad_futura') return null;
  const admiten = datos.planes.filter((p) => p.renovaciones.includes('automatica')).map((p) => p.codigo);
  if (elegido && admiten.includes(elegido)) return elegido;
  return admiten[0] ?? null;
}

/** «20,00 € una vez al año, hasta que la desactives.» */
export function textoCadaCargo(centimos: number): string {
  return `${euros(centimos)} una vez al año, hasta que la desactives.`;
}

/** El texto de la casilla: qué se acepta, con el importe exacto (FR-003, FR-004). */
export function textoAceptacion(centimos: number): string {
  return `Acepto que se me cobren ${euros(centimos)} cada año hasta que desactive la renovación automática.`;
}

/** El primer cargo: hoy, o el día en que termina lo ya pagado (FR-008). */
export function textoPrimerCargo(primerCargo: string | null): string {
  return primerCargo ? `El ${fechaHoraPeninsular(primerCargo)}, cuando termina lo que ya has pagado.` : T.primerCargoHoy;
}

/** Lo que se conserva al desactivar, con su fecha (FR-022). */
export function textoDesactivar(renovacion: Renovacion, vigenteHasta: string | null): string {
  if (renovacion.estado === 'cobro_fallido') return T.desactivarConFallo;
  if (!vigenteHasta) return T.desactivarSinFecha;
  return `No se te hará ningún cargo más. Conservas tu membresía, tu número y tu carnet hasta el ${fechaHoraPeninsular(vigenteHasta)}.`;
}

/** El siguiente intento de cobro, o que ya no hay más (FR-019). */
export function textoIntento(proximoIntento: string | null): string {
  return proximoIntento ? `Se volverá a intentar el ${fechaPeninsular(proximoIntento)}.` : T.sinMasIntentos;
}
