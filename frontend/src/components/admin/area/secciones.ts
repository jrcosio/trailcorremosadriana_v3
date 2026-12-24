/**
 * Secciones del grupo «Área Peñasagra» del panel (feature 013, R20). Módulo mínimo y sin
 * dependencias para que `Admin.tsx` lo importe sin arrastrar el fragmento del área.
 */
export const RUTA_AREA_PANEL = 'area-penasagra';

export type SeccionArea = { titulo: string; menu: string; ruta: '' | 'socios' | 'cuentas' | 'pagos' | 'incidencias' | 'planes' | 'ventajas' | 'campanas' | 'pedidos' | 'publicaciones' | 'vinculaciones' | 'quedadas' | 'rutas' | 'organizadores' | 'auditoria' | 'comunicaciones' | 'avisos' | 'ajustes'; descripcion: string };

/**
 * Orden de la barra lateral: Resumen, Socios, Cuentas, Cuotas y pagos, Incidencias, Planes y
 * Auditoría (features 014 y 015, research R18); Avisos y Ajustes, al final (feature 017);
 * Empresas y ventajas, tras Planes (feature 018); Vinculaciones, a continuación (feature 019);
 * Quedadas y Organizadores, tras ella (feature 020), con Rutas entre las dos (feature 021);
 * Campañas y Pedidos, tras Empresas y ventajas (feature 022); Publicaciones, a continuación (023); y
 * Comunicaciones, junto a Avisos: los correos que escribe la asociación y los que salen solos (024).
 */
export const SECCIONES_AREA: readonly SeccionArea[] = [
  { titulo: 'Resumen del área', menu: 'Resumen', ruta: '', descripcion: 'Socios, cuentas, correo y servicio de envío del Área Peñasagra.' },
  { titulo: 'Socios', menu: 'Socios', ruta: 'socios', descripcion: 'Busca y filtra socios, consulta su ficha y gestiona sus anualidades y su carnet.' },
  { titulo: 'Cuentas', menu: 'Cuentas', ruta: 'cuentas', descripcion: 'Busca cuentas de corredor, consulta su ficha y suspéndelas o reactívalas.' },
  { titulo: 'Cuotas y pagos', menu: 'Cuotas y pagos', ruta: 'pagos', descripcion: 'Pagos con Stripe de la cuota y de los artículos exclusivos: estado, importes, recibos y avisos, con filtros y exportación.' },
  { titulo: 'Incidencias', menu: 'Incidencias', ruta: 'incidencias', descripcion: 'Cobros que no coinciden con lo esperado y que la asociación debe revisar.' },
  { titulo: 'Planes', menu: 'Planes', ruta: 'planes', descripcion: 'Modalidades de socio: nombre, descripción, importe y visibilidad.' },
  { titulo: 'Empresas y ventajas', menu: 'Empresas y ventajas', ruta: 'ventajas', descripcion: 'Empresas colaboradoras y lo que ofrecen a los socios.' },
  { titulo: 'Campañas', menu: 'Campañas', ruta: 'campanas', descripcion: 'Artículos exclusivos para los socios: prepara una campaña, ábrela, ciérrala y encarga lo pedido.' },
  { titulo: 'Pedidos', menu: 'Pedidos', ruta: 'pedidos', descripcion: 'Lo que han pedido los socios: en qué punto está, su recogida y su entrega.' },
  { titulo: 'Publicaciones', menu: 'Publicaciones', ruta: 'publicaciones', descripcion: 'El boletín interno, los documentos y el destino de las aportaciones: prepáralos, publícalos y retíralos.' },
  { titulo: 'Vinculaciones', menu: 'Vinculaciones', ruta: 'vinculaciones', descripcion: 'Solicitudes de los corredores para reunir sus resultados en el Pasaporte.' },
  { titulo: 'Quedadas', menu: 'Quedadas', ruta: 'quedadas', descripcion: 'Entrenamientos y actividades: convócalos, corrígelos, cancélalos y consulta quién va.' },
  { titulo: 'Rutas', menu: 'Rutas', ruta: 'rutas', descripcion: 'La biblioteca de recorridos del grupo: créalos, corrígelos y retíralos.' },
  { titulo: 'Organizadores', menu: 'Organizadores', ruta: 'organizadores', descripcion: 'Quién puede convocar quedadas y crear rutas desde su Área Peñasagra.' },
  { titulo: 'Auditoría', menu: 'Auditoría', ruta: 'auditoria', descripcion: 'Registro de las acciones sensibles del área.' },
  { titulo: 'Comunicaciones', menu: 'Comunicaciones', ruta: 'comunicaciones', descripcion: 'Correos a los socios y a las cuentas del área: escríbelos, elige a quién, envíalos o prográmalos, y sigue cómo salen.' },
  { titulo: 'Avisos', menu: 'Avisos', ruta: 'avisos', descripcion: 'Correos sobre la cuota: en cola, fallidos, enviados y omitidos, con reintento.' },
  { titulo: 'Ajustes del área', menu: 'Ajustes del área', ruta: 'ajustes', descripcion: 'Qué partes del área están abiertas, días de aviso, aviso de caducidad, alerta de los procesos, información a los socios y plantillas de los correos.' },
];

/** Secciones que admiten un identificador (`<sección>/<id>`): la ficha, el editor o una plantilla. */
export const CON_FICHA: readonly SeccionArea['ruta'][] = ['socios', 'cuentas', 'pagos', 'planes', 'ventajas', 'campanas', 'pedidos', 'publicaciones', 'vinculaciones', 'quedadas', 'rutas', 'comunicaciones', 'ajustes'];

export function seccionArea(ruta: string | undefined): SeccionArea | undefined {
  return SECCIONES_AREA.find((s) => s.ruta === (ruta ?? ''));
}
