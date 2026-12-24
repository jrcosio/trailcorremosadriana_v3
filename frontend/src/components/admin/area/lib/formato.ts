/**
 * Textos y formatos de las vistas del área en el panel (feature 013, US8). Funciones puras, para
 * que las pruebas pinten el marcado sin red.
 */
import { euros } from '@/area/lib/formato';
import type { CuentaPanel, EstadoCuenta, EstadoFiltroPago, EstadoMembresia, EstadoPago, EstadoPagos, IncidenciaPago, MedioPago, OrigenAnualidad, TipoIncidencia } from './api';

const FECHA_HORA = new Intl.DateTimeFormat('es-ES', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  timeZone: 'Europe/Madrid',
});

/** Fecha y hora peninsulares («20 dic 2026, 10:30»); una raya si no hay fecha. */
export function fechaHora(iso: string | null | undefined): string {
  if (!iso) return '—';
  const fecha = new Date(iso);
  return Number.isNaN(fecha.getTime()) ? '—' : FECHA_HORA.format(fecha);
}

export const ESTADOS_CUENTA: Record<EstadoCuenta, string> = {
  activa: 'Activa',
  suspendida: 'Suspendida',
  baja: 'Dada de baja',
};

/** Clase de `status-pill`: verde si está activa, ocre si está suspendida y gris si es baja. */
export function claseEstado(estado: EstadoCuenta): string {
  return estado === 'activa' ? 'published' : estado === 'suspendida' ? 'draft' : 'area-estado-baja';
}

const ACCIONES: Record<string, string> = {
  'cuenta.creada': 'Alta de la cuenta',
  'cuenta.verificacion_reenviada': 'Verificación reenviada',
  'cuenta.acceso_suspendida': 'Acceso de una cuenta suspendida',
  'cuenta.consentimiento': 'Cambio de consentimiento',
  'cuenta.correo_cambiado': 'Correo cambiado',
  'cuenta.password_cambiada': 'Contraseña cambiada',
  'cuenta.password_restablecida': 'Contraseña restablecida',
  'cuenta.suspendida': 'Cuenta suspendida',
  'cuenta.reactivada': 'Cuenta reactivada',
  'cuenta.baja': 'Baja de la cuenta',
  // Feature 014 (research R13).
  'socio.creado': 'Alta como socio',
  'anualidad.registrada': 'Anualidad registrada',
  'anualidad.revocada': 'Anualidad revocada',
  'socio.suspendido': 'Membresía suspendida',
  'socio.reactivado': 'Membresía reactivada',
  'carnet.regenerado': 'Carnet regenerado',
  'carnet.revocado': 'Carnet revocado',
  'plan.actualizado': 'Plan modificado',
  'socios.exportados': 'Socios exportados',
  'cuenta.invitada': 'Cuenta creada e invitada',
  'cuenta.invitacion_reenviada': 'Invitación reenviada',
  'cuenta.invitacion_aceptada': 'Invitación aceptada',
  // Feature 015 (research R20).
  'pago.iniciado': 'Pago iniciado',
  'pago.confirmado': 'Pago confirmado',
  'pago.anulado': 'Pago anulado',
  'pago.caducado': 'Pago caducado',
  'pago.fallido': 'Pago no iniciado',
  'incidencia.abierta': 'Incidencia abierta',
  'incidencia.resuelta': 'Incidencia resuelta',
  'pagos.exportados': 'Pagos exportados',
  // Feature 016 (FR-052).
  'renovacion.aceptada': 'Renovación automática aceptada',
  'renovacion.activada': 'Renovación automática activada',
  'renovacion.desactivada': 'Renovación automática desactivada',
  'renovacion.reanudada': 'Renovación automática activada de nuevo',
  'renovacion.descartada': 'Activación de la renovación descartada',
  'renovacion.cancelada_en_stripe': 'Suscripción cancelada en Stripe',
  'pago.cobro_fallido': 'Cobro de la renovación fallido',
  'pago.reembolsado': 'Reembolso anotado',
  'pago.disputa': 'Disputa anotada',
  'socio.resincronizado': 'Socio resincronizado con Stripe',
  // Feature 017 (FR-041).
  'aviso.reintentado': 'Aviso reintentado',
  'aviso.reenviado': 'Aviso reenviado',
  'ajustes.modificados': 'Ajustes del área modificados',
  // Feature 018 (FR-030).
  'empresa.creada': 'Empresa añadida al área',
  'empresa.actualizada': 'Empresa modificada',
  'empresa.habilitada': 'Empresa habilitada en el área',
  'empresa.deshabilitada': 'Empresa deshabilitada en el área',
  'empresa.archivada': 'Empresa archivada',
  'empresa.recuperada': 'Empresa recuperada',
  'ventaja.creada': 'Ventaja creada',
  'ventaja.actualizada': 'Ventaja modificada',
  'ventaja.publicada': 'Ventaja publicada',
  'ventaja.despublicada': 'Ventaja despublicada',
  // Feature 019 (FR-023).
  'vinculo.solicitado': 'Vinculación solicitada',
  'vinculo.respondido': 'Aclaración respondida',
  'vinculo.aprobado': 'Vinculación aprobada',
  'vinculo.aclaracion_pedida': 'Aclaración pedida',
  'vinculo.rechazado': 'Vinculación rechazada',
  'vinculo.confirmado': 'Vinculación confirmada de nuevo',
  'vinculo.retirado': 'Vinculación retirada',
  'vinculos.en_revision': 'Vinculaciones en revisión',
  // Feature 020 (FR-005, FR-038).
  'organizador.designado': 'Organizador designado',
  'organizador.revocado': 'Designación de organizador revocada',
  'quedada.creada': 'Quedada creada',
  'quedada.editada': 'Quedada modificada',
  'quedada.cancelada': 'Quedada cancelada',
  'quedada.plaza_liberada': 'Plaza liberada por la administración',
  // Feature 021 (FR-022).
  'ruta.creada': 'Ruta creada',
  'ruta.editada': 'Ruta modificada',
  'ruta.retirada': 'Ruta retirada de la biblioteca',
  'ruta.publicada': 'Ruta publicada de nuevo',
  // Feature 022 (FR-041).
  'campana.creada': 'Campaña creada',
  'campana.editada': 'Campaña modificada',
  'campana.abierta': 'Campaña abierta',
  'campana.cerrada': 'Campaña cerrada',
  'campana.exportada': 'Encargo de la campaña descargado',
  'campana.borrada': 'Borrador de campaña borrado',
  'articulo.creado': 'Artículo creado',
  'articulo.editado': 'Artículo modificado',
  'articulo.borrado': 'Artículo borrado',
  'pedido.solicitado': 'Artículo pedido',
  'pedido.confirmado': 'Pedido confirmado',
  'pedido.anulado': 'Pedido anulado',
  'pedido.expirado': 'Pedido caducado sin pagar',
  'pedido.estado': 'Cambio de estado del pedido',
  'pedido.admitido': 'Pedido admitido',
  // Feature 023 (FR-020).
  'publicacion.creada': 'Publicación creada',
  'publicacion.editada': 'Publicación modificada',
  'publicacion.publicada': 'Publicada en Asociación',
  'publicacion.retirada': 'Publicación retirada',
  'publicacion.borrada': 'Publicación borrada',
  // Feature 024 (FR-035).
  'envio.creado': 'Envío creado',
  'envio.editado': 'Envío modificado',
  'envio.borrado': 'Borrador de envío borrado',
  'envio.programado': 'Envío confirmado',
  'envio.devuelto': 'Envío devuelto a borrador',
  'envio.cancelado': 'Envío cancelado',
  'envio.iniciado': 'Envío empezado',
  'envio.detenido': 'Envío detenido',
  'envio.reintentado': 'Envío reintentado',
  'envio.duplicado': 'Envío duplicado',
  'envio.probado': 'Prueba de un envío',
  // Feature 025 (FR-029, FR-035).
  'cuenta.datos_descargados': 'Datos personales descargados',
  'cuenta.eliminada': 'Cuenta sin confirmar borrada',
  'copia.restaurada': 'Copia de seguridad restaurada',
};

/** Nombre legible de una acción auditada; si no se conoce, su código. */
export function nombreAccion(accion: string): string {
  return ACCIONES[accion] ?? accion;
}

export const ACTORES = {
  administrador: 'Administración',
  cuenta: 'Cuenta',
  sistema: 'Sistema',
} as const;

export const MOTIVO_MIN = 3;
export const MOTIVO_MAX = 500;

/** Error del motivo antes de enviarlo, con los mismos límites que la API. */
export function errorMotivo(motivo: string): string | null {
  const n = motivo.trim().length;
  if (n < MOTIVO_MIN) return `Escribe el motivo (al menos ${MOTIVO_MIN} caracteres).`;
  if (n > MOTIVO_MAX) return `El motivo no puede pasar de ${MOTIVO_MAX} caracteres.`;
  return null;
}

/**
 * Nombre visible de una cuenta. Una baja no conserva nombre ni apellidos (US9, R12): se nombra
 * por su número, para que su enlace y su título nunca queden vacíos.
 */
export function nombreCuenta(c: Pick<CuentaPanel, 'id' | 'nombre' | 'apellidos'>): string {
  const nombre = `${c.nombre} ${c.apellidos}`.trim();
  return nombre || `Cuenta n.º ${c.id}`;
}

// ── Membresía (feature 014) ───────────────────────────────────────────────────────────────

export const ESTADOS_MEMBRESIA: Record<EstadoMembresia, string> = {
  sin_membresia: 'Sin membresía',
  pendiente: 'Pendiente de pago',
  activa: 'Activa',
  caducada: 'Caducada',
  suspendida: 'Suspendida',
};

/** Clase de `status-pill`: verde si está activa, ocre si está suspendida y gris en los demás. */
export function claseMembresia(estado: EstadoMembresia): string {
  return estado === 'activa' ? 'published' : estado === 'suspendida' ? 'draft' : 'area-estado-baja';
}

export const MEDIOS_PAGO: Record<MedioPago, string> = {
  efectivo: 'Efectivo',
  bizum: 'Bizum',
  transferencia: 'Transferencia',
};

export const ORIGENES: Record<OrigenAnualidad, string> = {
  stripe: 'Pago en línea',
  manual: 'Registrada por administración',
  cortesia: 'Cortesía',
};

/**
 * Origen de una anualidad en palabras (research R16, FR-016): una anualidad manual nunca se
 * presenta como un pago en línea, y lleva el medio con que se cobró.
 */
export function origenTexto(origen: OrigenAnualidad, medio?: MedioPago | null): string {
  return origen === 'manual' && medio ? `${ORIGENES.manual} · ${MEDIOS_PAGO[medio]}` : ORIGENES[origen];
}

// ── Cuotas, pagos e incidencias (feature 015 · US7, research R18) ──────────────────────────

/**
 * Opciones del filtro «Estado» del listado de pagos: primero los derivados, que son los que se
 * usan a diario, y después cada estado de la base con el mismo texto que ve la persona.
 */
export const ESTADOS_FILTRO_PAGO: Record<EstadoFiltroPago, string> = {
  cobrado: 'Cobrados (pagados, reembolsados o en disputa)',
  abierto: 'Sin terminar (pendientes o procesando)',
  en_revision: 'Pagado · en revisión',
  pendiente: 'Pendiente de pago',
  procesando: 'Procesando',
  pagado: 'Pagado',
  // Feature 016: también es el de una renovación automática que Stripe no pudo cobrar.
  fallido: 'No se pudo iniciar o cobrar',
  expirado: 'Caducado',
  cancelado: 'Anulado',
  reembolsado_parcial: 'Reembolsado en parte',
  reembolsado: 'Reembolsado',
  disputado: 'En disputa o perdida',
};

/** Clase de `status-pill` de un pago: verde si se cobró, ocre si espera y gris si se cerró sin cobro. */
export function clasePago(estado: EstadoPago, enRevision = false): string {
  if (enRevision || estado === 'disputado') return 'draft';
  if (estado === 'pagado' || estado === 'reembolsado_parcial' || estado === 'reembolsado') return 'published';
  if (estado === 'pendiente' || estado === 'procesando') return 'draft';
  return 'area-estado-baja';
}

export const TIPOS_INCIDENCIA: Record<TipoIncidencia, string> = {
  importe: 'Importe distinto',
  moneda: 'Moneda distinta',
  plan: 'Modalidad distinta',
  finalidad: 'Concepto distinto',
  titular: 'Titular distinto',
  sesion: 'Operación distinta',
  pago_desconocido: 'Pago desconocido',
  entorno: 'Entorno distinto',
  cuenta_no_activa: 'Cuenta no activa',
  pago_cerrado: 'Cobro de un pago cerrado',
  concesion_fallida: 'Anualidad no concedida',
  duplicado: 'Cobro duplicado',
  factura: 'Factura no válida',
  cobro_fallido: 'Cobro fallido',
  reembolso: 'Reembolso',
  disputa: 'Disputa',
  suscripcion: 'Suscripción por revisar',
};

const MODOS_STRIPE: Record<string, string> = { pruebas: 'modo de pruebas', real: 'modo real' };
const CONCEPTOS: Record<string, string> = { cuota_alta: 'Alta', cuota_renovacion: 'Renovación', pedido_articulo: 'Pedido' };
const ESTADOS_PREVIOS: Record<string, string> = { cancelado: 'anulado', expirado: 'caducado', fallido: 'no iniciado' };

function enPalabras(valor: unknown, textos: Record<string, string> = {}): string {
  if (valor === null || valor === undefined || valor === '') return '—';
  const texto = String(valor);
  return textos[texto] ?? texto;
}

function importe(valor: unknown): string {
  return typeof valor === 'number' ? euros(valor) : '—';
}

/** «base» → «Base»: el código de la modalidad tal como lo envió Stripe en los metadatos. */
function modalidad(valor: unknown): string {
  const texto = enPalabras(valor);
  return texto === '—' ? texto : texto.charAt(0).toUpperCase() + texto.slice(1);
}

/**
 * Lo esperado y lo recibido de una incidencia en una línea (feature 015 · US8, FR-017).
 *
 * Sale de `datos`, que solo lleva importes, códigos e identificadores de Stripe. Del titular dice
 * qué cuenta llegó, pero nunca el cliente de Stripe (FR-042, como la exportación de FR-043).
 */
export function esperadoRecibido(i: Pick<IncidenciaPago, 'tipo' | 'datos'>): string | null {
  const { esperado, recibido, motivo, suscripcion } = i.datos;
  switch (i.tipo) {
    case 'importe':
      return `Esperado: ${importe(esperado)} · Recibido: ${importe(recibido)}`;
    case 'pago_desconocido':
      return `Cobrado: ${importe(recibido)}`;
    case 'moneda':
      return `Esperada: ${enPalabras(esperado).toUpperCase()} · Recibida: ${enPalabras(recibido).toUpperCase()}`;
    case 'plan':
      return `Esperada: ${modalidad(esperado)} · Recibida: ${modalidad(recibido)}`;
    case 'finalidad':
      return `Esperado: ${enPalabras(esperado, CONCEPTOS)} · Recibido: ${enPalabras(recibido, CONCEPTOS)}`;
    case 'titular': {
      const cuentaEsperada = (esperado as { cuenta_id?: unknown } | undefined)?.cuenta_id;
      const cuentaRecibida = (recibido as { cuenta_id?: unknown } | undefined)?.cuenta_id;
      if (String(cuentaEsperada) !== String(cuentaRecibida)) return `Cuenta esperada: n.º ${enPalabras(cuentaEsperada)} · Recibida: ${cuentaRecibida ? `n.º ${String(cuentaRecibida)}` : 'ninguna'}`;
      return 'La cuenta coincide, pero el cliente de Stripe del cobro no es el suyo.';
    }
    case 'sesion':
    case 'duplicado':
      return `Operación registrada: ${enPalabras(esperado)} · Recibida: ${enPalabras(recibido)}`;
    case 'entorno':
      return `Esperado: ${enPalabras(esperado, MODOS_STRIPE)} · Recibido: ${enPalabras(recibido, MODOS_STRIPE)}`;
    case 'cuenta_no_activa':
      return `Estado de la cuenta al cobrar: ${enPalabras(recibido, { activa: 'activa', suspendida: 'suspendida', baja: 'dada de baja' })}`;
    case 'pago_cerrado':
      return `El pago constaba como ${enPalabras(esperado, ESTADOS_PREVIOS)}.`;
    case 'concesion_fallida':
      return motivo ? `Motivo: ${String(motivo)}` : null;
    // Feature 016. El detalle del reembolso y el de la factura ya dicen los importes.
    case 'cobro_fallido':
      return `Importe de la renovación: ${importe(esperado)}`;
    case 'disputa':
      return `Importe disputado: ${importe(recibido)}`;
    case 'suscripcion':
      return suscripcion ? `Suscripción en Stripe: ${String(suscripcion)}` : null;
    default:
      return null;
  }
}

/** Estado de los pagos en línea del servidor, sin ningún secreto (FR-050, US9). */
export const ESTADOS_PAGOS: Record<EstadoPagos, string> = {
  desactivados: 'Desactivados',
  sin_configurar: 'Sin configurar',
  activos_pruebas: 'Activos · modo de pruebas',
  activos_reales: 'Activos · modo real',
};

/** Resultado de un aviso de Stripe en palabras (ficha del pago, US7.3). */
export const ESTADOS_AVISO: Record<'recibido' | 'procesado' | 'ignorado' | 'error', string> = {
  recibido: 'Recibido, sin procesar',
  procesado: 'Procesado',
  ignorado: 'Sin efecto',
  error: 'Error al procesarlo',
};
