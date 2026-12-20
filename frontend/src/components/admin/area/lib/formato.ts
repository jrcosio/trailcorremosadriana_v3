/**
 * Textos y formatos de las vistas del área en el panel (feature 013, US8). Funciones puras, para
 * que las pruebas pinten el marcado sin red.
 */
import type { CuentaPanel, EstadoCuenta } from './api';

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
