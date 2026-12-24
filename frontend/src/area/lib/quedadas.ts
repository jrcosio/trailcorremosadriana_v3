/**
 * Quedadas (feature 020; contracts/quedadas.openapi.yaml): datos, textos, formatos y formulario.
 *
 * Funciones puras, probadas sin red. Las usan el área y el panel: el formulario es el mismo (R18).
 * El servidor decide quién ve cada quedada, quién se apunta y por qué no.
 */
import { apiFetch } from '@/lib/api';
import { COOKIE_CSRF_AREA, enviar, interpretar, MENSAJE_RED, pedir, type Resultado } from './api';
import { campoDelMensaje, erroresDe, revisa } from './validacion';

export const RUTA_QUEDADAS = '/area-penasagra/entrenamientos';
export const RUTA_NUEVA = `${RUTA_QUEDADAS}/nueva`;
export const RUTA_PASADAS = `${RUTA_QUEDADAS}?ver=pasadas`;
export const rutaQuedada = (id: number | string) => `${RUTA_QUEDADAS}/${id}`;
export const rutaEditar = (id: number | string) => `${RUTA_QUEDADAS}/${id}/editar`;
export const API_QUEDADAS = '/api/area/quedadas';
export const API_ARCHIVOS = '/api/area/archivos';
export const POR_PAGINA_QUEDADAS = 25;

export type Situacion = 'abierta' | 'completa' | 'cerrada' | 'realizada' | 'cancelada';
/** Por qué no puede apuntarse: la situación o que no es socio (FR-011). */
export type MotivoNo = Exclude<Situacion, 'abierta'> | 'solo_socios';
export type Dificultad = 'baja' | 'media' | 'alta';
export type Audiencia = 'socios' | 'cuentas';
export type Track = { id: number; nombre: string; tamano: number };
/** De qué ruta de la biblioteca partió (feature 021): `disponible`, si sigue publicada. */
export type RutaDeQuedada = { id: number; titulo: string; disponible: boolean };

export type QuedadaBase = {
  id: number;
  titulo: string;
  inicio: string;
  punto_encuentro: string;
  distancia_km: number;
  desnivel_m: number;
  dificultad: Dificultad;
  inscritos: number;
  aforo: number | null;
  situacion: Situacion;
};

export type QuedadaDetalle = {
  descripcion: string;
  limite_inscripcion: string | null;
  responsable: string;
  recorrido: string;
  ritmo: string;
  recomendaciones: string;
  audiencia: Audiencia;
  motivo_cancelacion: string | null;
  gpx: Track | null;
  ruta: RutaDeQuedada | null;
};

export type MiPlaza = { apuntado: boolean; inscritos: number; aforo: number | null; situacion: Situacion; motivo_no: MotivoNo | null; puede_apuntarse: boolean; puede_cancelar: boolean };

export type QuedadaAgenda = QuedadaBase & { apuntado: boolean; organizo: boolean };
export type Agenda = { elementos: QuedadaAgenda[]; total: number; limite: number; desplazamiento: number; socio: boolean; organizador: boolean };

export type Quedada = QuedadaBase &
  QuedadaDetalle &
  MiPlaza & {
    /** Falso para quien solo la ve por su plaza: sin nombres ni track (FR-008). */
    ve_inscritos: boolean;
    organizo: boolean;
    editable: boolean;
    /** Solo para quien la organiza. */
    version: number | null;
  };

export type Inscritos = { inscritos: number; nombres: string[]; sin_nombre: number; total: number };
export type ParticipanteQuedada = { id: number; nombre: string; estado: 'confirmada' | 'cancelada'; inscrita_en: string; cancelada_en: string | null };
export type Participantes = { elementos: ParticipanteQuedada[]; confirmadas: number; total: number; limite: number; desplazamiento: number };

// ── Textos ───────────────────────────────────────────────────────────────────────────────────

export const TEXTOS_QUEDADAS = {
  quedadas: 'Quedadas',
  descripcion: 'Entrenamientos y actividades de la asociación.',
  quedada: 'Quedada',
  cargando: 'Cargando las quedadas…',
  cargandoFicha: 'Cargando la quedada…',
  // Agenda (FR-006, FR-010).
  proximas: 'Próximas',
  pasadas: 'Pasadas',
  verQuedadas: 'Qué quedadas ver',
  organizar: 'Organizar quedada',
  sinProximas: 'No hay ninguna quedada próxima',
  sinProximasTexto: 'Cuando se convoque la siguiente salida, la verás aquí.',
  sinPasadas: 'Todavía no hay quedadas pasadas',
  sinPasadasTexto: 'Aquí quedarán las que ya hayan salido.',
  soloAbiertas: 'Aquí ves las quedadas abiertas a cualquier cuenta. Con la cuota de socio verás todas y podrás apuntarte.',
  paginas: 'Páginas de quedadas',
  anteriores: 'Anteriores',
  siguientes: 'Siguientes',
  teHasApuntado: 'Tienes plaza',
  teApuntaste: 'Tenías plaza',
  laOrganizas: 'La organizas',
  // Ficha (FR-009).
  noExiste: 'Esta quedada no existe',
  noExisteTexto: 'Puede que la dirección no sea correcta o que sea solo para socios.',
  verTodas: 'Ver todas las quedadas',
  salida: 'Salida',
  limite: 'Límite para apuntarse',
  puntoEncuentro: 'Punto de encuentro',
  responsable: 'Responsable',
  distancia: 'Distancia aproximada',
  desnivel: 'Desnivel positivo aproximado',
  dificultad: 'Dificultad',
  ritmo: 'Ritmo',
  recorrido: 'Recorrido',
  recomendaciones: 'Recomendaciones',
  losDatos: 'La salida',
  motivoCancelacion: 'Motivo',
  // Plaza (FR-011 a FR-017).
  tuPlaza: 'Tu plaza',
  meApunto: 'Me apunto',
  apuntando: 'Confirmando tu plaza…',
  plazaConfirmada: 'Tienes plaza en esta quedada.',
  plazaTuya: 'Plaza confirmada. ¡Nos vemos allí!',
  puedesCancelar: 'Si no puedes venir, cancela tu plaza para que la use otra persona. Puedes hacerlo hasta la hora de salida.',
  cancelarPlaza: 'Cancelar mi plaza',
  cancelandoPlaza: 'Cancelando tu plaza…',
  plazaCancelada: 'Tu plaza está cancelada y vuelve a estar libre.',
  confirmarCancelarPlaza: '¿Cancelar tu plaza?',
  confirmarCancelarPlazaTexto: 'Quedará libre para otra persona. Para recuperarla tendrás que apuntarte de nuevo, con plazas libres y una membresía activa.',
  conservarPlaza: 'Conservar mi plaza',
  estuviste: 'Tenías plaza en esta quedada.',
  // Track (FR-042, FR-045).
  track: 'Track',
  descargarGpx: 'Descargar GPX',
  preparandoGpx: 'Preparando el track…',
  gpxDescargado: 'Track descargado.',
  trackNoDisponible: 'Este track ya no está disponible. Recarga la página.',
  // Quién va (FR-029).
  quienVa: 'Quién va',
  nadieTodavia: 'Todavía no se ha apuntado nadie.',
  consentimiento: 'Solo salen los nombres de quienes han aceptado figurar en listados. Puedes cambiarlo en tu perfil.',
  cargandoNombres: 'Cargando quién va…',
  verMas: 'Ver más',
  // Organizar (FR-030, FR-032).
  tuQuedada: 'Tu quedada',
  editar: 'Editar',
  listado: 'Listado de participantes',
  listadoTexto: 'Solo lo ves tú, como organizador, y la administración. Úsalo solo para esta salida.',
  sinParticipantes: 'Todavía no se ha apuntado nadie.',
  cargandoListado: 'Cargando el listado…',
  nombre: 'Nombre',
  estado: 'Estado',
  apuntadaEl: 'Se apuntó',
  confirmada: 'Confirmada',
  cancelada: 'Cancelada',
  cancelarQuedada: 'Cancelar la quedada',
  confirmarCancelar: '¿Cancelar esta quedada?',
  confirmarCancelarTexto: 'Nadie más podrá apuntarse y no se puede volver a abrir. El listado se conserva.',
  motivo: 'Motivo',
  motivoAyuda: 'Lo leerán las personas con plaza, en un correo, y quien abra la ficha.',
  faltaMotivo: 'Escribe el motivo, de 3 a 500 caracteres.',
  noCancelar: 'Volver sin cancelar',
  cancelando: 'Cancelando…',
  quedadaCancelada: 'La quedada está cancelada.',
  // Editor (US2 y US9).
  nuevaTexto: 'Se publicará al guardarla. Podrás corregirla hasta la hora de salida.',
  editarQuedada: 'Editar la quedada',
  noOrganizas: 'No puedes organizar quedadas',
  noOrganizasTexto: 'Las organizan las personas que designa la asociación. Si te gustaría hacerlo, escríbenos.',
  contactar: 'Contactar con la asociación',
  publicada: 'La quedada está publicada',
  publicadaTexto: 'Ya la ven quienes pueden apuntarse. Aquí tendrás el listado de participantes.',
  guardada: 'Los cambios están guardados',
  guardadaTexto: 'La ficha ya muestra los datos nuevos.',
  organizarOtra: 'Organizar otra',
  noEditable: 'Esta quedada ya no se puede editar',
  noEditableTexto: 'Ya ha salido o está cancelada. Puedes seguir consultando su ficha y su listado.',
  verFicha: 'Ver la ficha',
  publicar: 'Publicar la quedada',
  sesionCaducadaRellenando: 'Tu sesión ha caducado. Vuelve a entrar en otra pestaña y guarda desde aquí: lo que has escrito no se pierde.',
  guardarCambios: 'Guardar los cambios',
  guardando: 'Guardando…',
  // Campos.
  titulo: 'Título',
  inicio: 'Fecha y hora de salida',
  inicioAyuda: 'Hora peninsular.',
  limiteInscripcion: 'Límite de inscripción',
  limiteAyuda: 'Si lo dejas vacío, se podrán apuntar hasta la hora de salida.',
  puntoAyuda: 'El lugar exacto: una plaza, un aparcamiento…',
  responsableAyuda: 'Lo verá todo el que pueda ver la quedada.',
  elRecorrido: 'El recorrido',
  distanciaKm: 'Distancia (km)',
  desnivelM: 'Desnivel positivo (m)',
  eligeDificultad: 'Elige la dificultad',
  ritmoAyuda: 'Por ejemplo, «Tranquilo, con paradas».',
  trackGpx: 'Track GPX',
  trackAyuda: 'Podrá descargarlo todo el que vea la quedada. Comprueba que no empieza ni termina en un domicilio. Máximo 10 MB.',
  elegirTrack: 'Elegir un archivo GPX',
  cambiarTrack: 'Cambiar el track',
  quitarTrack: 'Quitar el track',
  subiendoTrack: 'Subiendo el track…',
  trackListo: 'Track listo. Se guardará con la quedada.',
  trackQuitado: 'El track se quitará al guardar.',
  trackGrande: 'El track no puede superar 10 MB.',
  paraQuienVenga: 'Para quien venga',
  descripcionCampo: 'Descripción',
  recomendacionesAyuda: 'Material, ropa, agua, comida…',
  plazas: 'Plazas',
  plazasAyuda: 'Déjalo vacío si no hay límite.',
  quienPuedeVerla: 'Quién puede verla',
} as const;

export const DIFICULTADES: Record<Dificultad, string> = { baja: 'Baja', media: 'Media', alta: 'Alta' };

export const SITUACIONES_QUEDADA: Record<Situacion, string> = {
  abierta: 'Abierta',
  completa: 'Completa',
  cerrada: 'Plazo terminado',
  realizada: 'Realizada',
  cancelada: 'Cancelada',
};

/** Qué cambia al ampliarla: se ve, pero no se abre el alta (FR-023). */
export const AUDIENCIAS: Record<Audiencia, { titulo: string; explica: string }> = {
  socios: { titulo: 'Solo socios', explica: 'La ven y se apuntan los socios con la cuota al día.' },
  cuentas: { titulo: 'Cualquier cuenta del área', explica: 'También la ven, con el recorrido, el track y los nombres de quienes aceptan figurar, las personas con cuenta que no son socias. Apuntarse sigue siendo solo de socios.' },
};

// ── Formatos ─────────────────────────────────────────────────────────────────────────────────

const MADRID = { timeZone: 'Europe/Madrid' } as const;
const DIA_LARGO = new Intl.DateTimeFormat('es-ES', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', ...MADRID });
const DIA_CORTO = new Intl.DateTimeFormat('es-ES', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', ...MADRID });
const HORA = new Intl.DateTimeFormat('es-ES', { hour: 'numeric', minute: '2-digit', hour12: false, ...MADRID });
const PARTES = new Intl.DateTimeFormat('en-CA', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23', ...MADRID });
const NUMERO = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 2 });

/** «sábado, 10 de julio de 2027, a las 9:00» en hora peninsular. */
export function fechaLarga(iso: string): string {
  const fecha = new Date(iso);
  return `${DIA_LARGO.format(fecha)}, a las ${HORA.format(fecha)}`;
}

/** «sáb, 10 jul 2027 · 9:00» para la agenda. */
export function fechaCorta(iso: string): string {
  const fecha = new Date(iso);
  return `${DIA_CORTO.format(fecha)} · ${HORA.format(fecha)}`;
}

/** ISO → `AAAA-MM-DDTHH:MM` peninsular, lo que espera `datetime-local` y lo que se envía. */
export function horaDeFormulario(iso: string | null): string {
  if (!iso) return '';
  const p = Object.fromEntries(PARTES.formatToParts(new Date(iso)).map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}

/** «7 de 12 plazas ocupadas», o cuántos van y que no hay límite (US3.4). */
export function textoPlazas(q: { inscritos: number; aforo: number | null }): string {
  if (q.aforo !== null) return `${q.inscritos} de ${q.aforo} ${q.aforo === 1 ? 'plaza ocupada' : 'plazas ocupadas'}`;
  return `${q.inscritos} ${q.inscritos === 1 ? 'persona apuntada' : 'personas apuntadas'}, sin límite de plazas`;
}

/** Editar no avisa a nadie; cancelar, sí (FR-024). */
export function avisoConInscritos(inscritos: number): string {
  if (!inscritos) return '';
  const quienes = inscritos === 1 ? 'Hay 1 persona con plaza. La conserva' : `Hay ${inscritos} personas con plaza. La conservan`;
  return `${quienes} y no se avisa de los cambios. Si la salida no puede hacerse, cancela la quedada: eso sí se avisa por correo.`;
}

/** «y 1 persona más», sin decir quién no ha aceptado figurar (US7). */
export function textoSinNombre(cuantas: number, hayNombres: boolean): string {
  if (!cuantas) return '';
  const personas = `${cuantas} ${cuantas === 1 ? 'persona' : 'personas'}`;
  return hayNombres ? `y ${personas} más` : personas;
}

/** Por qué no puede apuntarse, con lo que sepa la ficha: cuándo terminó el plazo (US8). */
export function explicaMotivo(motivo: MotivoNo, q: { limite_inscripcion: string | null; inicio: string }): string {
  switch (motivo) {
    case 'cancelada':
      return 'La quedada se ha cancelado.';
    case 'realizada':
      return 'Esta quedada ya se ha realizado.';
    case 'cerrada':
      return `El plazo para apuntarse terminó el ${fechaLarga(q.limite_inscripcion ?? q.inicio)}.`;
    case 'completa':
      return 'Está completa: no quedan plazas. Si alguien cancela la suya, volverá a abrirse.';
    default:
      return 'Para apuntarte necesitas una membresía activa.';
  }
}

export function claseSituacionQuedada(s: Situacion): string {
  return s === 'abierta' ? 'published' : s === 'completa' || s === 'cerrada' ? 'draft' : 'area-estado-baja';
}

/** El máximo de la web (FR-041). Se mira antes de subirlo: con datos móviles se agradece. */
export const TRACK_MAXIMO = 10 * 1024 * 1024;

/** «120 kB», «1,4 MB». */
export function textoTamano(bytes: number): string {
  if (bytes < 1_000_000) return `${NUMERO.format(Math.max(1, Math.round(bytes / 1000)))} kB`;
  return `${NUMERO.format(Math.round(bytes / 100_000) / 10)} MB`;
}

// ── Formulario (R18; data-model «Validación de la entrada») ──────────────────────────────────

/** Lo que se escribe, como texto: así no se pierde nada de lo que no valga. */
export type DatosQuedada = {
  ruta: RutaDeQuedada | null;
  titulo: string;
  inicio: string;
  limite_inscripcion: string;
  punto_encuentro: string;
  responsable: string;
  recorrido: string;
  distancia_km: string;
  desnivel_m: string;
  dificultad: Dificultad | '';
  ritmo: string;
  gpx: Track | null;
  descripcion: string;
  recomendaciones: string;
  aforo: string;
  audiencia: Audiencia;
};
export type CampoQuedada = keyof DatosQuedada;
export type ErroresQuedada = Partial<Record<CampoQuedada, string>>;

/** En el orden en que se ven. */
export const CAMPOS_QUEDADA: readonly CampoQuedada[] = ['ruta', 'titulo', 'inicio', 'limite_inscripcion', 'punto_encuentro', 'responsable', 'recorrido', 'distancia_km', 'desnivel_m', 'dificultad', 'ritmo', 'gpx', 'descripcion', 'recomendaciones', 'aforo', 'audiencia'];

export const LIMITES = { titulo: 120, punto_encuentro: 200, responsable: 120, recorrido: 1000, ritmo: 120, descripcion: 2000, recomendaciones: 1000, motivo: 500 } as const;

export function quedadaVacia(responsable = ''): DatosQuedada {
  return { ruta: null, titulo: '', inicio: '', limite_inscripcion: '', punto_encuentro: '', responsable: responsable.slice(0, LIMITES.responsable), recorrido: '', distancia_km: '', desnivel_m: '', dificultad: '', ritmo: '', gpx: null, descripcion: '', recomendaciones: '', aforo: '', audiencia: 'socios' };
}

export const conComa = (n: number) => String(n).replace('.', ',');

export function datosDe(q: QuedadaBase & QuedadaDetalle): DatosQuedada {
  return {
    ruta: q.ruta,
    titulo: q.titulo,
    inicio: horaDeFormulario(q.inicio),
    limite_inscripcion: horaDeFormulario(q.limite_inscripcion),
    punto_encuentro: q.punto_encuentro,
    responsable: q.responsable,
    recorrido: q.recorrido,
    distancia_km: conComa(q.distancia_km),
    desnivel_m: String(q.desnivel_m),
    dificultad: q.dificultad,
    ritmo: q.ritmo,
    gpx: q.gpx,
    descripcion: q.descripcion,
    recomendaciones: q.recomendaciones,
    aforo: q.aforo === null ? '' : String(q.aforo),
    audiencia: q.audiencia,
  };
}

/** «12», «12,5» o «12.50»; `null` si no es un número con dos decimales como mucho. */
export function leerDistancia(texto: string): number | null {
  const limpio = texto.trim().replace(',', '.');
  return /^\d{1,3}(\.\d{1,2})?$/.test(limpio) ? Number(limpio) : null;
}

/** «1700» o «1.700»; `null` si no es un entero sin signo. */
export function leerEntero(texto: string): number | null {
  const limpio = texto.trim();
  if (/^\d{1,3}(\.\d{3})+$/.test(limpio)) return Number(limpio.replaceAll('.', ''));
  return /^\d{1,6}$/.test(limpio) ? Number(limpio) : null;
}

export const DISTANCIA_NO_VALIDA = 'Escribe la distancia en kilómetros, hasta 300 y con dos decimales como mucho.';
export const DESNIVEL_NO_VALIDO = 'Escribe el desnivel en metros, de 0 a 20.000 y sin decimales.';

const LOCAL = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/;
/** Entre 2000 y 2100, como el servidor: a medio escribir, el año «0027» también es una fecha. */
const fechaValida = (valor: string) => LOCAL.test(valor) && valor >= '2000' && valor < '2101';

export function textoEntre(valor: string, minimo: number, maximo: number, falta: string, etiqueta: string): string | null {
  const n = valor.trim().length;
  if (!n && minimo) return falta;
  return n >= minimo && n <= maximo ? null : revisa(etiqueta);
}

export function entre(valor: number | null, minimo: number, maximo: number, mensaje: string): string | null {
  return valor !== null && valor >= minimo && valor <= maximo ? null : mensaje;
}

/**
 * Las mismas reglas que el servidor, para avisar antes de enviar. Un límite ya vencido solo se
 * admite al editar: así se corrige una quedada con el plazo cerrado (FR-022).
 */
export function validarQuedada(d: DatosQuedada, nueva: boolean, ahora: Date = new Date()): ErroresQuedada {
  const actual = horaDeFormulario(ahora.toISOString());
  const inicioValido = fechaValida(d.inicio);
  const limite = d.limite_inscripcion;
  return erroresDe({
    titulo: textoEntre(d.titulo, 3, LIMITES.titulo, 'Escribe el título.', 'título'),
    // Las horas peninsulares con la misma forma se comparan como texto.
    inicio: !d.inicio ? 'Elige la fecha y la hora de salida.' : !inicioValido ? revisa('fecha y hora de salida') : d.inicio > actual ? null : 'La salida tiene que ser posterior a este momento.',
    limite_inscripcion: !limite ? null : !fechaValida(limite) ? revisa('límite de inscripción') : inicioValido && limite > d.inicio ? 'El límite no puede ser posterior a la salida.' : nueva && limite <= actual ? 'El límite tiene que ser posterior a este momento.' : null,
    punto_encuentro: textoEntre(d.punto_encuentro, 3, LIMITES.punto_encuentro, 'Escribe el punto de encuentro.', 'punto de encuentro'),
    responsable: textoEntre(d.responsable, 2, LIMITES.responsable, 'Escribe quién es el responsable.', 'responsable'),
    recorrido: textoEntre(d.recorrido, 3, LIMITES.recorrido, 'Describe el recorrido.', 'recorrido'),
    distancia_km: entre(leerDistancia(d.distancia_km), 0.01, 300, DISTANCIA_NO_VALIDA),
    desnivel_m: entre(leerEntero(d.desnivel_m), 0, 20_000, DESNIVEL_NO_VALIDO),
    dificultad: d.dificultad ? null : 'Elige la dificultad.',
    ritmo: textoEntre(d.ritmo, 2, LIMITES.ritmo, 'Escribe el ritmo previsto.', 'ritmo'),
    descripcion: textoEntre(d.descripcion, 0, LIMITES.descripcion, '', 'descripción'),
    recomendaciones: textoEntre(d.recomendaciones, 0, LIMITES.recomendaciones, '', 'recomendaciones'),
    aforo: !d.aforo.trim() ? null : entre(leerEntero(d.aforo), 1, 500, 'Escribe un número de plazas de 1 a 500, o déjalo vacío.'),
  }) as ErroresQuedada;
}

/** Lo que se envía. Al editar se añade la versión; van siempre todos los campos (R9). */
export function cuerpoQuedada(d: DatosQuedada) {
  return {
    titulo: d.titulo.trim(),
    descripcion: d.descripcion.trim(),
    inicio: d.inicio,
    limite_inscripcion: d.limite_inscripcion || null,
    punto_encuentro: d.punto_encuentro.trim(),
    responsable: d.responsable.trim(),
    recorrido: d.recorrido.trim(),
    distancia_km: leerDistancia(d.distancia_km),
    desnivel_m: leerEntero(d.desnivel_m),
    dificultad: d.dificultad,
    ritmo: d.ritmo.trim(),
    recomendaciones: d.recomendaciones.trim(),
    aforo: d.aforo.trim() ? leerEntero(d.aforo) : null,
    audiencia: d.audiencia,
    gpx_id: d.gpx?.id ?? null,
    ruta_id: d.ruta?.id ?? null,
  };
}
export type CuerpoQuedada = ReturnType<typeof cuerpoQuedada>;

/** A qué campo se refiere un error del servidor («Hay 5 personas apuntadas…» es de las plazas). */
const CLAVES: Record<CampoQuedada, RegExp> = {
  ruta: /«ruta de la biblioteca»/,
  titulo: /«título»/,
  inicio: /«fecha y hora de salida»/,
  limite_inscripcion: /«límite de inscripción»/,
  punto_encuentro: /«punto de encuentro»/,
  responsable: /«responsable»/,
  recorrido: /«recorrido»/,
  distancia_km: /«distancia»/,
  desnivel_m: /«desnivel»/,
  dificultad: /«dificultad»/,
  ritmo: /«ritmo»/,
  gpx: /«track GPX»/,
  descripcion: /«descripción»/,
  recomendaciones: /«recomendaciones»/,
  aforo: /«plazas»|^Hay \d+ personas? apuntadas?/,
  audiencia: /«quién puede verla»/,
};

export function campoDeQuedada(mensaje: string): CampoQuedada | null {
  return campoDelMensaje(mensaje, CLAVES);
}

export function errorMotivo(motivo: string): string | null {
  const n = motivo.trim().length;
  return n >= 3 && n <= LIMITES.motivo ? null : TEXTOS_QUEDADAS.faltaMotivo;
}

// ── Peticiones del corredor ──────────────────────────────────────────────────────────────────

export function pedirAgenda(pasadas: boolean, desplazamiento = 0): Promise<Resultado<Agenda>> {
  return pedir(`${API_QUEDADAS}?limite=${POR_PAGINA_QUEDADAS}&desplazamiento=${desplazamiento}${pasadas ? '&pasadas=true' : ''}`);
}

export function pedirQuedada(id: string): Promise<Resultado<Quedada>> {
  return pedir(`${API_QUEDADAS}/${id}`);
}

export function apuntarme(id: number): Promise<Resultado<MiPlaza>> {
  return pedir(`${API_QUEDADAS}/${id}/yo`, { method: 'PUT' });
}

export function cancelarPlaza(id: number): Promise<Resultado<MiPlaza>> {
  return pedir(`${API_QUEDADAS}/${id}/yo`, { method: 'DELETE' });
}

export function pedirInscritos(id: number, desplazamiento = 0): Promise<Resultado<Inscritos>> {
  return pedir(`${API_QUEDADAS}/${id}/inscritos?limite=100&desplazamiento=${desplazamiento}`);
}

export function pedirParticipantes(id: number, desplazamiento = 0): Promise<Resultado<Participantes>> {
  return pedir(`${API_QUEDADAS}/${id}/participantes?limite=100&desplazamiento=${desplazamiento}`);
}

/**
 * El listado con su página siguiente, o nulo si entre tanto alguien se ha apuntado o ha anulado: las
 * filas han cambiado de sitio y faltaría alguna, así que hay que pedirlo otra vez desde el principio.
 */
export function conSiguientes(previos: Participantes, siguiente: Participantes): Participantes | null {
  const vistos = new Set(previos.elementos.map((p) => p.id));
  const iguales = siguiente.total === previos.total && siguiente.confirmadas === previos.confirmadas && !siguiente.elementos.some((p) => vistos.has(p.id));
  return iguales ? { ...siguiente, elementos: [...previos.elementos, ...siguiente.elementos] } : null;
}

export function crearQuedada(cuerpo: CuerpoQuedada): Promise<Resultado<Quedada>> {
  return enviar(API_QUEDADAS, 'POST', cuerpo);
}

export function editarQuedada(id: number, version: number, cuerpo: CuerpoQuedada): Promise<Resultado<Quedada>> {
  return enviar(`${API_QUEDADAS}/${id}`, 'PATCH', { ...cuerpo, version });
}

export function cancelarQuedada(id: number, version: number, motivo: string): Promise<Resultado<Quedada>> {
  return enviar(`${API_QUEDADAS}/${id}/cancelar`, 'POST', { motivo: motivo.trim(), version });
}

export function cuerpoArchivo(archivo: File): RequestInit {
  const datos = new FormData();
  datos.append('file', archivo);
  return { method: 'POST', body: datos };
}

export function subirTrack(archivo: File): Promise<Resultado<Track>> {
  return pedir(API_ARCHIVOS, cuerpoArchivo(archivo));
}

/** Con `fetch` y no con un enlace: si ya no puede descargarlo, se lee aquí y no se guarda nada. */
export async function descargarArchivo(url: string, cookieCsrf?: string): Promise<Resultado<Blob>> {
  try {
    const r = await apiFetch(url, {}, cookieCsrf);
    return r.ok ? { tipo: 'ok', datos: await r.blob() } : await interpretar(r);
  } catch {
    return { tipo: 'red', mensaje: MENSAJE_RED };
  }
}

/** Lo que se guarda de quien lo pide (025, FR-028). */
export const pedirDatos = (): Promise<Resultado<Blob>> => descargarArchivo('/api/area/yo/datos', COOKIE_CSRF_AREA);

export function pedirTrack(id: number): Promise<Resultado<Blob>> {
  return descargarArchivo(`${API_ARCHIVOS}/${id}`, COOKIE_CSRF_AREA);
}
