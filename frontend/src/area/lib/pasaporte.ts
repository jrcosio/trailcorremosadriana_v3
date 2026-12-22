/**
 * Pasaporte del corredor (feature 019; contracts/pasaporte.openapi.yaml): datos, textos y formatos.
 * Funciones puras, probadas sin red. El servidor decide quién consulta, quién solicita y qué cuenta.
 */
import { apiFetch } from '@/lib/api';
import { COOKIE_CSRF_AREA, enviar, interpretar, MENSAJE_RED, pedir, type Resultado } from './api';
import { RUTA_PASAPORTE } from './inicio';
import { erroresDe, revisa } from './validacion';

export { RUTA_PASAPORTE };
export const RUTA_VINCULAR = '/area-penasagra/pasaporte/vincular';

export type AccesoPasaporte = 'cerrado' | 'cuentas' | 'socios';

export type Participacion = {
  id: number;
  anio: number;
  prueba: string;
  km: number | null;
  desnivel: number | null;
  dorsal: string;
  tiempo: string;
  puesto: number | null;
  categoria: string;
  puesto_categoria: number | null;
  /** Segundos por kilómetro, sin redondear. */
  ritmo: number | null;
  /** El de la clasificación, tal cual («Finalizado», «Retirado», vacío…). */
  estado: string;
  terminada: boolean;
  diploma: boolean;
};

export type EnPausa = { id: number; anio: number; prueba: string; dorsal: string; causa: 'en_revision' | 'sin_publicar' };

export type ResumenPasaporte = { ediciones: number; pruebas: number; km: number | null; sin_km: number; desnivel: number | null; sin_desnivel: number };

export type Marca = {
  prueba: string;
  km: number;
  mejor: { anio: number; tiempo: string };
  /** De la más antigua a la más reciente; la diferencia, en segundos con la anterior. */
  evolucion: { anio: number; tiempo: string; diferencia: number | null }[];
};

export type Historial = { resumen: ResumenPasaporte; participaciones: Participacion[]; en_pausa: EnPausa[]; marcas: Marca[] };

/** Sin acceso no llega nada más que el porqué (R10). */
export type Pasaporte = { acceso: AccesoPasaporte; puede_solicitar: boolean } & (({ disponible: true } & Historial) | { disponible: false });

export type EstadoSolicitud = 'pendiente' | 'requiere_informacion' | 'aprobada' | 'rechazada';

export type Aclaracion = { pregunta: string; pedida_en: string; respuesta: string | null; respondida_en: string | null };

export type Solicitud = {
  id: number;
  anio: number;
  prueba: string;
  dorsal: string;
  comentario: string;
  estado: EstadoSolicitud;
  /** Aprobada, pero la clasificación ha cambiado y se está revisando de nuevo. */
  en_revision: boolean;
  motivo: string | null;
  aclaraciones: Aclaracion[];
  creado_en: string;
  resuelta_en: string | null;
  version: number;
};

export type OpcionPrueba = { clasificacion: string; prueba: string; km: number | null; ya_pedida: boolean };
export type OpcionEdicion = { anio: string; pruebas: OpcionPrueba[] };

export const TEXTOS_PASAPORTE = {
  pasaporte: 'Pasaporte',
  descripcion: 'Tu historial en el Trail Peñasagra y tus diplomas.',
  cargando: 'Cargando tu Pasaporte…',
  cerradoTexto: 'Aquí podrás reunir tus participaciones en el Trail Peñasagra y descargar tus diplomas.',
  soloSocios: 'El Pasaporte es para los socios',
  soloSociosTexto: 'Reúne tus participaciones en el Trail Peñasagra y tus diplomas. Para usarlo, hazte socio de la asociación.',
  vincular: 'Vincular una participación',
  sinParticipaciones: 'Aún no tienes participaciones',
  sinParticipacionesTexto: 'Dinos en qué edición corriste y con qué dorsal. La organización lo comprobará y tu resultado aparecerá aquí, con su diploma.',
  esperandoPrimera: 'Tu primera participación aparecerá aquí cuando la organización la confirme.',
  solicitarSocios: 'Para vincular otra participación necesitas una membresía activa.',
  esperaTuRespuesta: 'La organización te ha hecho una pregunta sobre una solicitud.',
  esperanTuRespuesta: 'La organización te ha hecho preguntas sobre varias solicitudes.',
  verSolicitudes: 'Ver mis solicitudes',
  // Resumen (FR-028).
  resumen: 'En resumen',
  ediciones: 'Ediciones terminadas',
  pruebas: 'Pruebas terminadas',
  kilometros: 'Kilómetros',
  desnivel: 'Desnivel positivo',
  // Participaciones (FR-024 a FR-027).
  participaciones: 'Tus participaciones',
  participacionesTexto: 'Son los datos oficiales de cada clasificación publicada.',
  edicion: 'Edición',
  prueba: 'Prueba',
  dorsal: 'Dorsal',
  tiempo: 'Tiempo',
  puesto: 'Puesto',
  categoria: 'Categoría',
  ritmo: 'Ritmo',
  estado: 'Estado',
  diploma: 'Diploma',
  terminada: 'Terminada',
  sinDato: 'Sin dato',
  descargarDiploma: 'Descargar diploma',
  preparandoDiploma: 'Preparando el diploma…',
  diplomaDescargado: 'Diploma descargado.',
  sinDiploma: 'Sin diploma: la prueba no consta como terminada',
  // Las que no cuentan (FR-031).
  enPausa: 'No cuentan por ahora',
  enPausaTexto: 'Siguen vinculadas a tu cuenta, pero ahora mismo no suman ni tienen diploma.',
  // Marcas (FR-029).
  marcas: 'Tus marcas',
  marcasTexto: 'Solo se comparan tiempos de la misma prueba con la misma distancia.',
  mejorMarca: 'Mejor marca',
  // Solicitudes (FR-010).
  solicitudes: 'Tus solicitudes',
  siguientePaso: 'Siguiente paso',
  enviadaEl: 'Enviada el',
  loQueContaste: 'Lo que contaste',
  preguntaDe: 'Pregunta de la organización',
  tuRespuesta: 'Tu respuesta',
  motivo: 'Motivo',
  enviarRespuesta: 'Enviar la respuesta',
  enviando: 'Enviando…',
  respuestaEnviada: 'Respuesta enviada. La organización volverá a revisarla.',
  volverAPedirla: 'Volver a presentarla',
  responderSocios: 'Para responder necesitas una membresía activa.',
  // Formulario (FR-005).
  vincularTexto: 'Elige la prueba y escribe tu dorsal. Una persona de la organización comprobará que fuiste tú.',
  cargandoPruebas: 'Cargando las pruebas…',
  sinPruebas: 'Todavía no hay clasificaciones publicadas',
  sinPruebasTexto: 'Cuando la organización publique una clasificación, podrás vincular tu resultado.',
  tuParticipacion: 'Tu participación',
  eligeEdicion: 'Elige una edición',
  eligePrueba: 'Elige una prueba',
  antesLaEdicion: 'Elige antes la edición',
  yaPedida: 'ya la tienes o la has pedido',
  dorsalAyuda: 'El que llevabas ese año, como sale en la clasificación.',
  comentario: 'Información para la revisión',
  comentarioAyuda:
    'Ayuda a comprobar que fuiste tú: el nombre con el que te inscribiste, el club, la categoría o cómo recogiste el dorsal. No incluyas documentos de identidad ni datos de otras personas. Solo lo verá la organización.',
  enviarSolicitud: 'Enviar la solicitud',
  solicitudEnviada: 'Solicitud enviada',
  solicitudEnviadaTexto: 'La organización la comprobará con sus datos. Verás el resultado en tu Pasaporte: no te enviaremos ningún correo.',
  verPasaporte: 'Ver mi Pasaporte',
  vincularOtra: 'Vincular otra',
  irAlPasaporte: 'Ir a mi Pasaporte',
} as const;

/** Los cuatro estados que ve el corredor, en palabras (FR-010). */
export const ESTADOS_SOLICITUD: Record<EstadoSolicitud, string> = {
  pendiente: 'Pendiente',
  requiere_informacion: 'Requiere información',
  aprobada: 'Aprobada',
  rechazada: 'Rechazada',
};

/** Qué pasa ahora y qué tiene que hacer (FR-010). */
export function siguientePaso(s: Pick<Solicitud, 'estado' | 'en_revision'>): string {
  switch (s.estado) {
    case 'pendiente':
      return 'La organización tiene que revisarla. No tienes que hacer nada.';
    case 'requiere_informacion':
      return 'Responde a la pregunta de la organización.';
    case 'rechazada':
      return 'Si tienes más información, puedes volver a presentarla.';
    default:
      return s.en_revision ? 'La clasificación ha cambiado y la organización tiene que confirmar tu resultado. No tienes que hacer nada.' : 'Ninguno: ya está vinculada a tu Pasaporte.';
  }
}

export const CAUSAS_EN_PAUSA: Record<EnPausa['causa'], string> = {
  en_revision: 'La clasificación ha cambiado y la organización tiene que confirmar tu resultado.',
  sin_publicar: 'La clasificación no está publicada en este momento.',
};

const NUMERO = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 2 });

/** «67,5 km». */
export function textoKm(km: number): string {
  return `${NUMERO.format(km)} km`;
}

/** «1700 m». */
export function textoDesnivel(metros: number): string {
  return `${NUMERO.format(metros)} m`;
}

/** «5:33 min/km»: se redondea aquí, al presentarlo (FR-025). */
export function textoRitmo(segundosPorKm: number): string {
  const total = Math.round(segundosPorKm);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')} min/km`;
}

function duracion(segundos: number): string {
  const partes = [
    [Math.floor(segundos / 3600), 'h'],
    [Math.floor(segundos / 60) % 60, 'min'],
    [segundos % 60, 's'],
  ] as const;
  return partes
    .filter(([n]) => n > 0)
    .map(([n, unidad]) => `${n} ${unidad}`)
    .join(' ');
}

/** «10 min menos que en 2022»: en palabras, sin depender de un signo ni de un color. */
export function textoDiferencia(segundos: number, anioAnterior: number): string {
  if (segundos === 0) return `El mismo tiempo que en ${anioAnterior}`;
  return `${duracion(Math.abs(segundos))} ${segundos < 0 ? 'menos' : 'más'} que en ${anioAnterior}`;
}

/** Lo que queda fuera de una suma: «Falta el dato de 1 prueba». Vacío si no falta nada. */
export function textoFaltan(cuantas: number): string {
  if (cuantas === 0) return '';
  return `Falta el dato de ${cuantas} ${cuantas === 1 ? 'prueba' : 'pruebas'}.`;
}

/** Solo el nombre que pone el servidor (`diploma-2026-trail-27k.pdf`); otro no se usa. */
export function nombreArchivo(cabecera: string | null): string {
  return /filename="(diploma-[a-z0-9-]+\.pdf)"/.exec(cabecera ?? '')?.[1] ?? 'diploma.pdf';
}

// ── Formulario (FR-005, FR-006) ──────────────────────────────────────────────────────────────

export type DatosSolicitud = { anio: string; clasificacion: string; dorsal: string; comentario: string };
export type CampoSolicitud = keyof DatosSolicitud;
export const SOLICITUD_VACIA: DatosSolicitud = { anio: '', clasificacion: '', dorsal: '', comentario: '' };
export const CAMPOS_SOLICITUD: readonly CampoSolicitud[] = ['anio', 'clasificacion', 'dorsal', 'comentario'];

export function validarSolicitud(d: DatosSolicitud): Partial<Record<CampoSolicitud, string>> {
  const dorsal = d.dorsal.trim();
  return erroresDe({
    anio: d.anio ? null : 'Elige la edición en la que corriste.',
    clasificacion: d.clasificacion ? null : 'Elige la prueba que corriste.',
    dorsal: dorsal ? (dorsal.length <= 30 ? null : revisa('dorsal')) : 'Escribe tu dorsal.',
    comentario: d.comentario.length <= 1000 ? null : revisa('información para la revisión'),
  });
}

/** A qué campo se refiere un error del servidor. */
export const CLAVES_SOLICITUD: Record<Exclude<CampoSolicitud, 'anio'>, RegExp> = {
  clasificacion: /«prueba»/,
  dorsal: /«dorsal»/,
  comentario: /«información para la revisión»/,
};

// ── Peticiones ───────────────────────────────────────────────────────────────────────────────

export type DatosPantalla = { pasaporte: Pasaporte; solicitudes: Solicitud[] };

/** El Pasaporte y, si lo puede consultar, sus solicitudes: la pantalla los enseña a la vez. */
export async function cargarPasaporte(): Promise<Resultado<DatosPantalla>> {
  const r = await pedir<Pasaporte>('/api/area/yo/pasaporte');
  if (r.tipo !== 'ok') return r;
  if (!r.datos.disponible) return { tipo: 'ok', datos: { pasaporte: r.datos, solicitudes: [] } };
  const s = await pedir<{ solicitudes: Solicitud[] }>('/api/area/yo/vinculos');
  return s.tipo === 'ok' ? { tipo: 'ok', datos: { pasaporte: r.datos, solicitudes: s.datos.solicitudes } } : s;
}

export function pedirOpciones(): Promise<Resultado<{ ediciones: OpcionEdicion[] }>> {
  return pedir('/api/area/pasaporte/opciones');
}

export function enviarSolicitud(d: DatosSolicitud): Promise<Resultado<Solicitud>> {
  return enviar('/api/area/yo/vinculos', 'POST', { clasificacion: d.clasificacion, dorsal: d.dorsal.trim(), comentario: d.comentario.trim() });
}

export function enviarRespuesta(s: Pick<Solicitud, 'id' | 'version'>, respuesta: string): Promise<Resultado<Solicitud>> {
  return enviar(`/api/area/yo/vinculos/${s.id}/respuesta`, 'POST', { respuesta: respuesta.trim(), version: s.version });
}

/** Se pide con `fetch` y no con un enlace: un error se lee en su sitio y no se descarga (R15). */
export async function pedirDiploma(id: number): Promise<Resultado<{ archivo: Blob; nombre: string }>> {
  try {
    const r = await apiFetch(`/api/area/yo/participaciones/${id}/diploma`, {}, COOKIE_CSRF_AREA);
    if (!r.ok) return await interpretar(r);
    return { tipo: 'ok', datos: { archivo: await r.blob(), nombre: nombreArchivo(r.headers.get('Content-Disposition')) } };
  } catch {
    return { tipo: 'red', mensaje: MENSAJE_RED };
  }
}

/** Ofrece el archivo al navegador con su nombre. */
export function guardarArchivo(archivo: Blob, nombre: string): void {
  const url = URL.createObjectURL(archivo);
  const enlace = document.createElement('a');
  enlace.href = url;
  enlace.download = nombre;
  document.body.append(enlace);
  enlace.click();
  enlace.remove();
  // Con margen: algún navegador lee el archivo después del clic.
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
