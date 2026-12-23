/**
 * Biblioteca de rutas (feature 021; contracts/rutas.openapi.yaml): datos, textos, filtros y
 * formulario, y qué se rellena en una quedada al elegir una ruta.
 *
 * Funciones puras, probadas sin red. Las usan el área y el panel: el formulario y el selector son
 * los mismos (R12). El servidor decide quién ve la biblioteca y quién gestiona cada ruta.
 */
import { enviar, pedir, type Resultado } from './api';
import { textoDesnivel, textoKm } from './pasaporte';
import {
  API_ARCHIVOS,
  conComa,
  cuerpoArchivo,
  DISTANCIA_NO_VALIDA,
  DESNIVEL_NO_VALIDO,
  entre,
  leerDistancia,
  leerEntero,
  LIMITES,
  RUTA_NUEVA,
  RUTA_QUEDADAS,
  textoEntre,
  type DatosQuedada,
  type Dificultad,
  type Track,
} from './quedadas';
import { campoDelMensaje, erroresDe } from './validacion';

export const RUTA_BIBLIOTECA = `${RUTA_QUEDADAS}/rutas`;
export const RUTA_CREAR_RUTA = `${RUTA_BIBLIOTECA}/nueva`;
export const rutaFicha = (id: number | string) => `${RUTA_BIBLIOTECA}/${id}`;
export const rutaEditarRuta = (id: number | string) => `${RUTA_BIBLIOTECA}/${id}/editar`;
export const rutaOrganizarCon = (id: number) => `${RUTA_NUEVA}?ruta=${id}`;
export const API_RUTAS = '/api/area/rutas';
export const POR_PAGINA_RUTAS = 24;
export const POR_PAGINA_SELECTOR = 10;

export type EstadoRuta = 'publicada' | 'retirada';
export type Tramo = 'hasta-10' | '10-20' | 'mas-20';
export type Perfil = { minima: number; maxima: number; puntos: [number, number][] };
/** Lo que se calcula del track al subirlo; nulo lo que no se puede (FR-023, FR-025). */
export type Analisis = { distancia_km: number | null; desnivel_m: number | null; perfil: Perfil | null };
export type TrackSubido = Track & { analisis: Analisis | null };

export type RutaFila = {
  id: number;
  titulo: string;
  punto_salida: string;
  distancia_km: number;
  desnivel_m: number;
  dificultad: Dificultad;
  estado: EstadoRuta;
  tiene_track: boolean;
};
export type QuedadaDeRuta = { id: number; titulo: string; inicio: string; punto_encuentro: string };
export type RutaDetalle = RutaFila & {
  descripcion: string;
  wikiloc_url: string | null;
  gpx: Track | null;
  perfil: Perfil | null;
  quedadas: QuedadaDeRuta[];
  total_quedadas: number;
};
export type Ruta = RutaDetalle & {
  /** «Ana V.» u «Organización»: nunca el nombre completo (FR-007). */
  autor: string;
  editable: boolean;
  organizador: boolean;
  version: number | null;
};
export type PaginaRutas<F extends RutaFila = RutaFila> = { elementos: F[]; total: number; limite: number; desplazamiento: number };
export type Biblioteca = PaginaRutas & { organizador: boolean };

// ── Textos ───────────────────────────────────────────────────────────────────────────────────

export const TEXTOS_RUTAS = {
  rutas: 'Rutas',
  descripcion: 'Recorridos del grupo para entrenar por tu cuenta o repetir en una quedada. Las distancias y los desniveles son aproximados.',
  ruta: 'Ruta',
  cargando: 'Cargando las rutas…',
  cargandoFicha: 'Cargando la ruta…',
  // Biblioteca (FR-002 a FR-005).
  quedadasYRutas: 'Quedadas y rutas',
  misRutas: 'Mis rutas',
  misRutasAyuda: 'También las retiradas.',
  crear: 'Crear ruta',
  filtrar: 'Filtrar las rutas',
  dificultad: 'Dificultad',
  distancia: 'Distancia',
  cualquierDificultad: 'Cualquiera',
  cualquierDistancia: 'Cualquiera',
  quitarFiltros: 'Quitar los filtros',
  paginas: 'Páginas de rutas',
  anteriores: 'Anteriores',
  siguientes: 'Siguientes',
  sinRutas: 'Todavía no hay rutas',
  sinRutasTexto: 'Cuando se guarde la primera, la verás aquí.',
  sinMias: 'Todavía no has creado ninguna ruta',
  sinMiasTexto: 'Guarda un recorrido que repitáis y podrás usarlo en tus quedadas.',
  sinCoincidencias: 'Ninguna ruta cumple esos filtros',
  sinCoincidenciasTexto: 'Prueba con otra dificultad u otra distancia.',
  soloSocios: 'La biblioteca de rutas es para los socios',
  soloSociosTexto: 'Con la cuota al día podrás consultar los recorridos del grupo y descargar sus tracks.',
  conTrack: 'Con track',
  retirada: 'Retirada',
  // Ficha (FR-006).
  noExiste: 'Esta ruta no existe',
  noExisteTexto: 'Puede que la dirección no sea correcta o que se haya retirado.',
  verTodas: 'Ver todas las rutas',
  laRuta: 'La ruta',
  puntoSalida: 'Punto de salida',
  creadaPor: 'La propuso',
  perfil: 'Perfil de altitud',
  trackTexto: 'Para seguirla con el reloj o con el móvil.',
  sinTrack: 'Esta ruta no tiene track para descargar.',
  verWikiloc: 'Ver la ruta en Wikiloc',
  otraPestana: '(se abre en otra pestaña)',
  proximas: 'Próximas quedadas con esta ruta',
  sinQuedadas: 'No hay ninguna quedada próxima con esta ruta.',
  organizarCon: 'Organizar una quedada',
  // Gestión (FR-021).
  tuRuta: 'Tu ruta',
  editar: 'Editar la ruta',
  retirar: 'Retirar la ruta',
  retirando: 'Retirando…',
  confirmarRetirar: '¿Retirar esta ruta?',
  confirmarRetirarTexto: 'Dejará de verse en la biblioteca y no se podrá elegir para una quedada. Las quedadas que ya la usan no cambian. Podrás volver a publicarla.',
  noRetirar: 'Volver sin retirar',
  volverAPublicar: 'Volver a publicar',
  publicando: 'Publicando…',
  retiradaDeLaBiblioteca: '(retirada de la biblioteca)',
  estaRetirada: 'Esta ruta está retirada.',
  estaRetiradaTexto: 'Solo la veis tú y la administración. Las quedadas que la usaban conservan sus datos y su track.',
  yaRetirada: 'La ruta está retirada. Ya no se ve en la biblioteca.',
  yaPublicada: 'La ruta vuelve a estar en la biblioteca.',
  // Editor.
  nuevaTexto: 'Se publicará en la biblioteca al guardarla. Podrás corregirla o retirarla cuando quieras.',
  noOrganizas: 'No puedes crear rutas',
  noOrganizasTexto: 'Las crean las personas que designa la asociación para organizar quedadas. Si te gustaría hacerlo, escríbenos.',
  noEsTuya: 'No puedes editar esta ruta',
  noEsTuyaTexto: 'Solo la cambian quien la creó y la administración. Si ves algo que corregir, escríbenos.',
  publicar: 'Publicar la ruta',
  publicada: 'La ruta está publicada',
  publicadaTexto: 'Ya está en la biblioteca y puedes usarla en una quedada.',
  guardada: 'Los cambios están guardados',
  guardadaTexto: 'Las quedadas que ya la usaban no cambian.',
  verFicha: 'Ver la ficha',
  crearOtra: 'Crear otra',
  // Campos.
  titulo: 'Título',
  puntoSalidaAyuda: 'El lugar exacto: una plaza, un aparcamiento…',
  descripcionCampo: 'Descripción del recorrido',
  descripcionAyuda: 'Por dónde va, los cruces dudosos, las fuentes… En las quedadas se copiará como recorrido.',
  trackAyuda: 'Lo descargarán los socios, quienes organizan y, si lo usas en una quedada abierta, quien pueda verla. Comprueba que no empieza ni termina en un domicilio. Se entrega tal cual, con la fecha y la hora si las lleva. Máximo 10 MB.',
  trackListo: 'Track listo. Se guardará con la ruta.',
  wikiloc: 'Enlace a Wikiloc',
  wikilocAyuda: 'La dirección completa de la ruta en wikiloc.com.',
  wikilocNoValido: 'Pega la dirección de la ruta en Wikiloc. Empieza por «https://» y es de wikiloc.com.',
  usarDelTrack: 'Usar los datos del track',
  // En el formulario de una quedada (US3).
  repites: '¿Repites un recorrido?',
  repitesTexto: 'Elige una ruta de la biblioteca y se rellenarán el recorrido, la distancia, el desnivel, la dificultad y el track.',
  elegir: 'Elegir una ruta',
  elegirEsta: 'Elegir',
  enlazada: 'La ficha de la quedada enlazará con esta ruta. Los datos se pueden ajustar sin cambiarla.',
  cambiar: 'Cambiar de ruta',
  quitarEnlace: 'Quitar el enlace',
  enlaceQuitado: 'La quedada ya no enlaza con la ruta. Los datos se conservan.',
  yaNoDisponible: 'Está retirada: la quedada conserva sus datos, pero los demás ya no ven este enlace.',
  sustituir: '¿Sustituir lo que ya tienes?',
  usarEsta: 'Usar esta ruta',
  volverALaLista: 'Volver a la lista',
  trackSinCopiar: 'No se ha podido copiar el track de la ruta.',
  copiandoTrack: 'Copiando el track de la ruta…',
  cerrar: 'Cerrar',
  sinRutasQueElegir: 'Todavía no hay rutas que elegir.',
} as const;
const T = TEXTOS_RUTAS;

export const TRAMOS: Record<Tramo, string> = { 'hasta-10': 'Hasta 10 km', '10-20': 'De 10 a 20 km', 'mas-20': 'Más de 20 km' };

/** «12,4 km · 630 m de desnivel»; en la lista, sin repetir que son aproximados. */
export function textoMedidas(r: { distancia_km: number; desnivel_m: number }): string {
  return `${textoKm(r.distancia_km)} · ${textoDesnivel(r.desnivel_m)} de desnivel`;
}

/** Lo que mide el perfil, con un decimal: como la distancia que propone el track. */
export const largoPerfil = (p: Perfil) => textoKm(Math.round(p.puntos[p.puntos.length - 1][0] * 10) / 10);

/** Lo mismo que se ve en el dibujo, para quien no lo ve (FR-026). */
export function textoPerfil(p: Perfil): string {
  const km = largoPerfil(p);
  if (p.minima === p.maxima) return `${km} a ${textoDesnivel(p.minima)} de altitud.`;
  return `${km}, entre ${textoDesnivel(p.minima)} y ${textoDesnivel(p.maxima)} de altitud.`;
}

export const textoCuantas = (n: number) => (n === 1 ? '1 ruta' : `${n} rutas`);

/** Cuántas de las próximas no se enseñan, si las hay (FR-029). */
export function textoMasQuedadas(r: { quedadas: unknown[]; total_quedadas: number }): string {
  const faltan = r.total_quedadas - r.quedadas.length;
  return faltan > 0 ? `Y ${faltan} más en la agenda de quedadas.` : '';
}

// ── Filtros (FR-004, R10) ────────────────────────────────────────────────────────────────────

export type FiltrosRutas = { dificultad: Dificultad | ''; distancia: Tramo | ''; mias: boolean };
export const SIN_FILTROS: FiltrosRutas = { dificultad: '', distancia: '', mias: false };

export const esDificultad = (v: string | null): v is Dificultad => v === 'baja' || v === 'media' || v === 'alta';
export const esTramo = (v: string | null): v is Tramo => v !== null && Object.hasOwn(TRAMOS, v);
export const hayFiltro = (f: FiltrosRutas) => Boolean(f.dificultad || f.distancia);

/** Lo que no se reconoce no filtra: una dirección mal copiada enseña la biblioteca entera. */
export function filtrosDeUrl(consulta: string): FiltrosRutas {
  const p = new URLSearchParams(consulta);
  const dificultad = p.get('dificultad');
  const distancia = p.get('distancia');
  return { dificultad: esDificultad(dificultad) ? dificultad : '', distancia: esTramo(distancia) ? distancia : '', mias: p.get('ver') === 'mias' };
}

export function urlBiblioteca(f: FiltrosRutas): string {
  const p = new URLSearchParams();
  if (f.mias) p.set('ver', 'mias');
  if (f.dificultad) p.set('dificultad', f.dificultad);
  if (f.distancia) p.set('distancia', f.distancia);
  const consulta = p.toString();
  return consulta ? `${RUTA_BIBLIOTECA}?${consulta}` : RUTA_BIBLIOTECA;
}

export function consultaRutas(f: FiltrosRutas, limite: number, desplazamiento: number): string {
  const p = new URLSearchParams({ limite: String(limite), desplazamiento: String(desplazamiento) });
  if (f.mias) p.set('mias', 'true');
  if (f.dificultad) p.set('dificultad', f.dificultad);
  if (f.distancia) p.set('distancia', f.distancia);
  return p.toString();
}

// ── Formulario (data-model «Validación de la entrada») ───────────────────────────────────────

export type DatosRuta = {
  titulo: string;
  punto_salida: string;
  descripcion: string;
  gpx: Track | null;
  distancia_km: string;
  desnivel_m: string;
  dificultad: Dificultad | '';
  wikiloc_url: string;
};
export type CampoRuta = keyof DatosRuta;
export type ErroresRuta = Partial<Record<CampoRuta, string>>;

/** En el orden en que se ven: el track va antes de los datos que propone. */
export const CAMPOS_RUTA: readonly CampoRuta[] = ['titulo', 'punto_salida', 'descripcion', 'gpx', 'distancia_km', 'desnivel_m', 'dificultad', 'wikiloc_url'];
export const LIMITES_RUTA = { titulo: 120, punto_salida: 200, descripcion: LIMITES.recorrido, wikiloc_url: 300 } as const;

export const RUTA_VACIA: DatosRuta = { titulo: '', punto_salida: '', descripcion: '', gpx: null, distancia_km: '', desnivel_m: '', dificultad: '', wikiloc_url: '' };

export function datosDeRuta(r: RutaDetalle): DatosRuta {
  return {
    titulo: r.titulo,
    punto_salida: r.punto_salida,
    descripcion: r.descripcion,
    gpx: r.gpx,
    distancia_km: conComa(r.distancia_km),
    desnivel_m: String(r.desnivel_m),
    dificultad: r.dificultad,
    wikiloc_url: r.wikiloc_url ?? '',
  };
}

/** La misma expresión que el servidor (R6): sin usuario, puerto ni barras invertidas. */
const WIKILOC = /^https:\/\/([a-z0-9-]+\.)*wikiloc\.com([/?#][^\s\\]*)?$/i;

export function validarRuta(d: DatosRuta): ErroresRuta {
  const enlace = d.wikiloc_url.trim();
  return erroresDe({
    titulo: textoEntre(d.titulo, 3, LIMITES_RUTA.titulo, 'Escribe el título.', 'título'),
    punto_salida: textoEntre(d.punto_salida, 3, LIMITES_RUTA.punto_salida, 'Escribe el punto de salida.', 'punto de salida'),
    descripcion: textoEntre(d.descripcion, 3, LIMITES_RUTA.descripcion, 'Describe el recorrido.', 'descripción del recorrido'),
    distancia_km: entre(leerDistancia(d.distancia_km), 0.01, 300, DISTANCIA_NO_VALIDA),
    desnivel_m: entre(leerEntero(d.desnivel_m), 0, 20_000, DESNIVEL_NO_VALIDO),
    dificultad: d.dificultad ? null : 'Elige la dificultad.',
    wikiloc_url: !enlace || (enlace.length <= LIMITES_RUTA.wikiloc_url && WIKILOC.test(enlace)) ? null : T.wikilocNoValido,
  }) as ErroresRuta;
}

/** Lo que se envía. Al editar se añade la versión; van siempre todos los campos (R11). */
export function cuerpoRuta(d: DatosRuta) {
  return {
    titulo: d.titulo.trim(),
    descripcion: d.descripcion.trim(),
    punto_salida: d.punto_salida.trim(),
    distancia_km: leerDistancia(d.distancia_km),
    desnivel_m: leerEntero(d.desnivel_m),
    dificultad: d.dificultad,
    wikiloc_url: d.wikiloc_url.trim() || null,
    gpx_id: d.gpx?.id ?? null,
  };
}
export type CuerpoRuta = ReturnType<typeof cuerpoRuta>;

const CLAVES: Record<CampoRuta, RegExp> = {
  titulo: /«título»/,
  punto_salida: /«punto de salida»/,
  descripcion: /«descripción del recorrido»/,
  gpx: /«track GPX»/,
  distancia_km: /«distancia»/,
  desnivel_m: /«desnivel»/,
  dificultad: /«dificultad»/,
  wikiloc_url: /«enlace a Wikiloc»/,
};
export const campoDeRuta = (mensaje: string): CampoRuta | null => campoDelMensaje(mensaje, CLAVES);

// ── Lo que propone el track (US6, FR-024 y FR-025) ───────────────────────────────────────────

type Medida = 'distancia_km' | 'desnivel_m';
const MEDIDAS: readonly Medida[] = ['distancia_km', 'desnivel_m'];
const NOMBRE_MEDIDA: Record<Medida, string> = { distancia_km: 'la distancia', desnivel_m: 'el desnivel' };
const leerMedida = (d: DatosRuta, m: Medida) => (m === 'distancia_km' ? leerDistancia(d.distancia_km) : leerEntero(d.desnivel_m));

/** Rellena con el cálculo las medidas vacías o, con `todas`, también las escritas. */
export function conElTrack(d: DatosRuta, a: Analisis | null, todas = false): DatosRuta {
  const nuevo = { ...d };
  for (const m of MEDIDAS) {
    const valor = a?.[m] ?? null;
    if (valor !== null && (todas || !d[m].trim())) nuevo[m] = conComa(valor);
  }
  return nuevo;
}

/** Las medidas que siguen siendo las del track y las que dicen otra cosa. */
export function comparar(d: DatosRuta, a: Analisis | null): { iguales: Medida[]; distintas: Medida[] } {
  const calculadas = MEDIDAS.filter((m) => (a?.[m] ?? null) !== null);
  return { iguales: calculadas.filter((m) => leerMedida(d, m) === a?.[m]), distintas: calculadas.filter((m) => leerMedida(d, m) !== a?.[m]) };
}

const enumerar = (cosas: string[]) => (cosas.length > 1 ? `${cosas.slice(0, -1).join(', ')} y ${cosas[cosas.length - 1]}` : (cosas[0] ?? ''));

/** Qué se le dice a quien acaba de subir un track; vacío si aún no ha subido ninguno. */
export function avisoDelTrack(d: DatosRuta, a: Analisis | null | undefined): string {
  if (a === undefined) return '';
  const { iguales, distintas } = comparar(d, a);
  if (distintas.length) {
    const medidas = [a?.distancia_km != null && textoKm(a.distancia_km), a?.desnivel_m != null && `${textoDesnivel(a.desnivel_m)} de desnivel`].filter((x): x is string => Boolean(x));
    return `Según el track: ${enumerar(medidas)}.`;
  }
  const faltan = MEDIDAS.filter((m) => (a?.[m] ?? null) === null).map((m) => NOMBRE_MEDIDA[m]);
  const salen = iguales.length ? `${enumerar(iguales.map((m) => NOMBRE_MEDIDA[m]))} ${iguales.length > 1 ? 'salen' : 'sale'} del track: corrige lo que haga falta.` : '';
  const falta = faltan.length ? `Con este track no se puede calcular ${enumerar(faltan)}: escríbe${faltan.length > 1 ? 'los' : faltan[0].startsWith('la') ? 'la' : 'lo'}.` : '';
  return [salen && salen[0].toUpperCase() + salen.slice(1), falta].filter(Boolean).join(' ');
}

// ── Una ruta en una quedada (US3, FR-016 y FR-017) ───────────────────────────────────────────

export type RutaElegible = Pick<RutaDetalle, 'id' | 'titulo' | 'descripcion' | 'punto_salida' | 'distancia_km' | 'desnivel_m' | 'dificultad' | 'gpx'>;

/** Lo que cambia en el formulario, sin el track, que se copia aparte. */
export const CAMPOS_DE_LA_RUTA = ['ruta', 'titulo', 'punto_encuentro', 'recorrido', 'distancia_km', 'desnivel_m', 'dificultad', 'gpx'] as const;

export function aplicarRuta(d: DatosQuedada, r: RutaElegible): DatosQuedada {
  return {
    ...d,
    ruta: { id: r.id, titulo: r.titulo, disponible: true },
    titulo: d.titulo.trim() ? d.titulo : r.titulo,
    punto_encuentro: d.punto_encuentro.trim() ? d.punto_encuentro : r.punto_salida,
    recorrido: r.descripcion,
    distancia_km: conComa(r.distancia_km),
    desnivel_m: String(r.desnivel_m),
    dificultad: r.dificultad,
    // El que hubiera era de otro recorrido. El de la ruta llega cuando termina de copiarse.
    gpx: null,
  };
}

/** Lo que ya está escrito y se perdería: se pregunta antes. */
export function sustituye(d: DatosQuedada, r: RutaElegible): string[] {
  const escrito = (valor: string, igual: boolean) => Boolean(valor.trim()) && !igual;
  return [
    escrito(d.recorrido, d.recorrido.trim() === r.descripcion) && 'el recorrido',
    escrito(d.distancia_km, leerDistancia(d.distancia_km) === r.distancia_km) && 'la distancia',
    escrito(d.desnivel_m, leerEntero(d.desnivel_m) === r.desnivel_m) && 'el desnivel',
    escrito(d.dificultad, d.dificultad === r.dificultad) && 'la dificultad',
    d.gpx && (r.gpx ? 'el track' : 'el track, que se quitará porque la ruta no tiene'),
  ].filter((x): x is string => Boolean(x));
}

export const textoSustituye = (titulo: string, cosas: string[]) => `Al usar «${titulo}» se sustituirán: ${enumerar(cosas)}.`;
export const textoRutaAplicada = (titulo: string) => `Hemos rellenado el formulario con «${titulo}». Ajusta lo que quieras: la ruta no cambia.`;

/** `?ruta=` del formulario de una quedada: solo la forma de un identificador. */
export function rutaDeLaUrl(consulta: string): number | null {
  const valor = new URLSearchParams(consulta).get('ruta') ?? '';
  return /^[1-9][0-9]{0,9}$/.test(valor) ? Number(valor) : null;
}

/** De dónde salen las rutas que se eligen: la biblioteca o el listado del panel. */
export type FuenteRutas = {
  listar: (f: FiltrosRutas, desplazamiento: number) => Promise<Resultado<PaginaRutas>>;
  ver: (id: number) => Promise<Resultado<RutaElegible>>;
  copiarTrack: (id: number) => Promise<Resultado<Track>>;
};

// ── Peticiones del corredor ──────────────────────────────────────────────────────────────────

export function pedirBiblioteca(f: FiltrosRutas, desplazamiento = 0, limite = POR_PAGINA_RUTAS): Promise<Resultado<Biblioteca>> {
  return pedir(`${API_RUTAS}?${consultaRutas(f, limite, desplazamiento)}`);
}

export function pedirRuta(id: string | number): Promise<Resultado<Ruta>> {
  return pedir(`${API_RUTAS}/${id}`);
}

export function crearRuta(cuerpo: CuerpoRuta): Promise<Resultado<Ruta>> {
  return enviar(API_RUTAS, 'POST', cuerpo);
}

export function editarRuta(id: number, version: number, cuerpo: CuerpoRuta): Promise<Resultado<Ruta>> {
  return enviar(`${API_RUTAS}/${id}`, 'PATCH', { ...cuerpo, version });
}

/** `retirar` o `publicar`, con la versión que se está viendo. */
export function cambiarEstadoRuta(id: number, version: number, accion: 'retirar' | 'publicar'): Promise<Resultado<Ruta>> {
  return enviar(`${API_RUTAS}/${id}/${accion}`, 'POST', { version });
}

export function subirTrackDeRuta(archivo: File): Promise<Resultado<TrackSubido>> {
  return pedir(`${API_ARCHIVOS}?para=ruta`, cuerpoArchivo(archivo));
}

export const BIBLIOTECA: FuenteRutas = {
  listar: (f, desplazamiento) => pedirBiblioteca(f, desplazamiento, POR_PAGINA_SELECTOR),
  ver: pedirRuta,
  copiarTrack: (id) => enviar(`${API_RUTAS}/${id}/copiar-track`, 'POST'),
};

