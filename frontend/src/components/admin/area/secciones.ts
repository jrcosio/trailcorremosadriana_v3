/**
 * Secciones del grupo «Área Peñasagra» del panel (feature 013, R20). Módulo mínimo y sin
 * dependencias para que `Admin.tsx` lo importe sin arrastrar el fragmento del área.
 */
export const RUTA_AREA_PANEL = 'area-penasagra';

export type SeccionArea = { titulo: string; menu: string; ruta: '' | 'cuentas' | 'auditoria'; descripcion: string };

export const SECCIONES_AREA: readonly SeccionArea[] = [
  { titulo: 'Resumen del área', menu: 'Resumen', ruta: '', descripcion: 'Cuentas, correo y servicio de envío del Área Peñasagra.' },
  { titulo: 'Cuentas', menu: 'Cuentas', ruta: 'cuentas', descripcion: 'Busca cuentas de corredor, consulta su ficha y suspéndelas o reactívalas.' },
  { titulo: 'Auditoría', menu: 'Auditoría', ruta: 'auditoria', descripcion: 'Registro de las acciones sensibles del área.' },
];

export function seccionArea(ruta: string | undefined): SeccionArea | undefined {
  return SECCIONES_AREA.find((s) => s.ruta === (ruta ?? ''));
}
