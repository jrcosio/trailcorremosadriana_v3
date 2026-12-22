/**
 * Secciones del grupo «Área Peñasagra» del panel (feature 013, R20). Módulo mínimo y sin
 * dependencias para que `Admin.tsx` lo importe sin arrastrar el fragmento del área.
 */
export const RUTA_AREA_PANEL = 'area-penasagra';

export type SeccionArea = { titulo: string; menu: string; ruta: '' | 'socios' | 'cuentas' | 'pagos' | 'incidencias' | 'planes' | 'auditoria'; descripcion: string };

/**
 * Orden de la barra lateral: Resumen, Socios, Cuentas, Cuotas y pagos, Incidencias, Planes y
 * Auditoría (features 014 y 015, research R18).
 */
export const SECCIONES_AREA: readonly SeccionArea[] = [
  { titulo: 'Resumen del área', menu: 'Resumen', ruta: '', descripcion: 'Socios, cuentas, correo y servicio de envío del Área Peñasagra.' },
  { titulo: 'Socios', menu: 'Socios', ruta: 'socios', descripcion: 'Busca y filtra socios, consulta su ficha y gestiona sus anualidades y su carnet.' },
  { titulo: 'Cuentas', menu: 'Cuentas', ruta: 'cuentas', descripcion: 'Busca cuentas de corredor, consulta su ficha y suspéndelas o reactívalas.' },
  { titulo: 'Cuotas y pagos', menu: 'Cuotas y pagos', ruta: 'pagos', descripcion: 'Pagos de la cuota con Stripe: estado, importes, recibos y avisos, con filtros y exportación.' },
  { titulo: 'Incidencias', menu: 'Incidencias', ruta: 'incidencias', descripcion: 'Cobros que no coinciden con lo esperado y que la asociación debe revisar.' },
  { titulo: 'Planes', menu: 'Planes', ruta: 'planes', descripcion: 'Modalidades de socio: nombre, descripción, importe y visibilidad.' },
  { titulo: 'Auditoría', menu: 'Auditoría', ruta: 'auditoria', descripcion: 'Registro de las acciones sensibles del área.' },
];

/** Secciones que admiten un identificador (`<sección>/<id>`): la ficha o el editor. */
export const CON_FICHA: readonly SeccionArea['ruta'][] = ['socios', 'cuentas', 'pagos', 'planes'];

export function seccionArea(ruta: string | undefined): SeccionArea | undefined {
  return SECCIONES_AREA.find((s) => s.ruta === (ruta ?? ''));
}
