/**
 * Ventajas de los socios (feature 018): los datos de `GET /api/area/yo/ventajas` y sus textos. Los
 * comparten el directorio del socio y la vista previa del panel (research R13).
 */

export type TipoBeneficio = 'porcentaje' | 'importe' | 'regalo' | 'condicion';

export type VentajaSocio = {
  id: number;
  titulo: string;
  descripcion: string;
  tipo_beneficio: TipoBeneficio;
  tipo_texto: string;
  valor: string;
  condiciones: string;
  ambito: string | null;
  imagen: string | null;
  /** Días de calendario peninsulares («2026-12-31»), los dos incluidos. */
  desde: string;
  hasta: string | null;
  codigo: string | null;
};

export type EmpresaSocio = {
  id: number;
  nombre: string;
  logo: string;
  web: string;
  descripcion: string;
  direccion: string;
  correo: string | null;
  telefono: string | null;
  ventajas: VentajaSocio[];
};

export type Directorio = { empresas: EmpresaSocio[] };

/** «2026-12-31» → «31/12/2026». Es un día, no un instante: no pasa por ninguna zona horaria. */
export function diaCorto(dia: string): string {
  return dia.split('-').reverse().join('/');
}

/** Hasta cuándo vale, en la línea de cada ventaja (FR-019). */
export function textoHasta(hasta: string | null): string {
  return hasta ? `Hasta el ${diaCorto(hasta)}` : 'Sin fecha de fin';
}

/** La vigencia completa, en su detalle (FR-020). */
export function textoVigencia(desde: string, hasta: string | null): string {
  if (!hasta) return `Desde el ${diaCorto(desde)}, sin fecha de fin`;
  return desde === hasta ? `Solo el ${diaCorto(desde)}` : `Del ${diaCorto(desde)} al ${diaCorto(hasta)}`;
}

/** Enlace para llamar: solo las cifras, y el «+» si va delante de la primera («(+34) 942…»). */
export function enlaceTelefono(telefono: string): string {
  return `tel:${/^\D*\+/.test(telefono) ? '+' : ''}${telefono.replace(/\D/g, '')}`;
}
