/**
 * Envíos masivos de correo en el panel (feature 024; contracts/comunicaciones.openapi.yaml): tipos,
 * textos, filtros de la dirección, formulario con los límites de la API y peticiones.
 */
import { fechaCorta, fechaLarga, horaDeFormulario, textoEntre } from '@/area/lib/quedadas';
import { campoDelMensaje, erroresDe } from '@/area/lib/validacion';
import { consulta, enviarPanel, pedirPanel, type BloquePlantilla, type Resultado } from './api';
import { fechaHora } from './formato';
import { API_PUBLICACIONES, type Audiencia as AudienciaPublicacion, type EstadoPublicacion, type PaginaPanel as PaginaPublicaciones, type PublicacionFila } from './publicaciones';
import { BUSQUEDA_MAX, desplazamientoDe } from './quedadas';

export const RUTA_COMUNICACIONES = '/admin/area-penasagra/comunicaciones';
export const RUTA_ENVIO_NUEVO = `${RUTA_COMUNICACIONES}/nueva`;
export const rutaEnvio = (id: number | string) => `${RUTA_COMUNICACIONES}/${id}`;
export const API_ENVIOS = '/api/admin/area/envios';

export type EstadoEnvio = 'borrador' | 'programado' | 'enviando' | 'enviado' | 'detenido' | 'cancelado';
export type Categoria = 'novedades' | 'informacion';
export type Audiencia = 'socios' | 'modalidad' | 'antiguos' | 'cuentas';
export type Motivo = 'cuenta_no_activa' | 'sin_verificar' | 'fuera_de_audiencia' | 'sin_consentimiento' | 'detenido';
export type PorMotivo = { motivo: Motivo; cuantos: number };

/** Contadas de sus correos cada vez que se piden. */
export type Cifras = { destinatarios: number; enviados: number; pendientes: number; fallidos: number; omitidos: number };

export type EnvioFila = {
  id: number;
  asunto: string;
  categoria: Categoria;
  audiencia: Audiencia;
  modalidad: string | null;
  estado: EstadoEnvio;
  programado_para: string | null;
  /** Cuándo empezará a salir, o seguirá, si ahora espera. */
  sale_en: string | null;
  iniciado_en: string | null;
  terminado_en: string | null;
  actualizado_en: string;
  cifras: Cifras;
};
export type PaginaEnvios = { envios: EnvioFila[]; total: number };
export type PublicacionEnlazada = { id: number; titulo: string; audiencia: AudienciaPublicacion; estado: EstadoPublicacion };
export type EnvioPanel = EnvioFila & {
  cuerpo: string;
  plan_id: number | null;
  publicacion: PublicacionEnlazada | null;
  /** Lo que impide enviarlo, en palabras; vacío si no falta nada. */
  falta: string[];
  /** Por qué volvió a borrador sin salir. */
  aviso: string | null;
  omitidos: PorMotivo[];
  autor: string | null;
  creado_en: string;
  version: number;
};
export type Prevision = {
  destinatarios: number;
  excluidos: PorMotivo[];
  sale_en: string;
  espera: boolean;
  /** Cuándo seguirían los que no quepan antes de las 21:00; nulo si caben todos. */
  sigue_en: string | null;
};
export type CorreoVisto = { asunto: string; bloques: BloquePlantilla[]; pie: BloquePlantilla[] };
export type PaginaFallidos = { fallidos: { cuenta_id: number | null; nombre: string; error: string }[]; total: number };

// ── Textos ───────────────────────────────────────────────────────────────────────────────────

export const ESTADOS: Record<EstadoEnvio, string> = { borrador: 'Borrador', programado: 'Programado', enviando: 'Enviando', enviado: 'Enviado', detenido: 'Detenido', cancelado: 'Cancelado' };
export const CATEGORIAS: Record<Categoria, string> = { novedades: 'Novedades', informacion: 'Información a los socios' };
export const AUDIENCIAS: Record<Audiencia, string> = { socios: 'Socios vigentes', modalidad: 'Socios de una modalidad', antiguos: 'Antiguos socios', cuentas: 'Todas las cuentas' };

/** Para qué es cada tipo, y a quién llega (FR-008, FR-009). */
export const EXPLICA_CATEGORIA: Record<Categoria, string> = {
  novedades: 'Noticias, quedadas, artículos y lo que la asociación quiera contar. Solo llega a quien ha marcado en su perfil que quiere recibirlas.',
  informacion: 'Lo que un socio tiene que saber por serlo, como la convocatoria de una asamblea o un cambio en las condiciones. Llega a todos los socios vigentes, hayan marcado la casilla o no: no sirve para contar novedades.',
};

export const EXPLICA_AUDIENCIA: Record<Audiencia, string> = {
  socios: 'Quien tiene la cuota al día.',
  modalidad: 'Quien tiene la cuota al día en esa modalidad.',
  antiguos: 'Quien ha sido socio y tiene la cuota caducada.',
  cuentas: 'Cualquiera que tenga cuenta en el área, también quien no es socio.',
};

/** La información a los socios es solo para ellos (FR-009). */
export const DE_SOCIOS: readonly Audiencia[] = ['socios', 'modalidad'];
export const audienciasDe = (c: Categoria): Audiencia[] => (Object.keys(AUDIENCIAS) as Audiencia[]).filter((a) => c === 'novedades' || DE_SOCIOS.includes(a));

/** Verde mientras sale y al terminar; ocre lo que espera; gris lo que se paró. */
export const claseEstado = (e: EstadoEnvio) => (e === 'enviado' || e === 'enviando' ? 'published' : e === 'detenido' || e === 'cancelado' ? 'area-estado-baja' : 'draft');

export const textoAudiencia = (e: Pick<EnvioFila, 'audiencia' | 'modalidad'>) => (e.audiencia === 'modalidad' ? `Socios de «${e.modalidad ?? 'una modalidad borrada'}»` : AUDIENCIAS[e.audiencia]);

const personas = (n: number) => `${n} ${n === 1 ? 'persona' : 'personas'}`;

const MOTIVOS: Record<Motivo, [string, string]> = {
  cuenta_no_activa: ['tiene la cuenta suspendida o dada de baja', 'tienen la cuenta suspendida o dada de baja'],
  sin_verificar: ['no ha confirmado su correo', 'no han confirmado su correo'],
  fuera_de_audiencia: ['ya no estaba entre los destinatarios', 'ya no estaban entre los destinatarios'],
  sin_consentimiento: ['no ha aceptado recibir novedades', 'no han aceptado recibir novedades'],
  detenido: ['se quedó sin él al detenerse el envío', 'se quedaron sin él al detenerse el envío'],
};
/** «3 personas no han aceptado recibir novedades». */
export const textoMotivo = ({ motivo, cuantos }: PorMotivo) => `${personas(cuantos)} ${MOTIVOS[motivo][cuantos === 1 ? 0 : 1]}`;

export const NADIE = 'Ahora no lo recibiría nadie.';
export const textoRecuento = (n: number) => (n === 0 ? NADIE : n === 1 ? 'Ahora lo recibiría 1 persona.' : `Ahora lo recibirían ${n} personas.`);

export const HORARIO = 'Los envíos salen de 9:00 a 21:00, hora peninsular.';

/** Cuándo empezará a salir y si acabará ese día, antes de confirmarlo (FR-020, P44). */
export function textoSalida(p: Pick<Prevision, 'sale_en' | 'espera' | 'sigue_en'>, programado: boolean): string {
  const empieza = p.espera ? `${HORARIO} Este empezará el ${fechaLarga(p.sale_en)}.` : programado ? `Empezará a salir el ${fechaLarga(p.sale_en)}.` : 'Empezará a salir en unos momentos.';
  return p.sigue_en ? `${empieza} No dará tiempo a que salgan todos antes de las 21:00: los que falten seguirán el ${fechaLarga(p.sigue_en)}.` : empieza;
}

/** Lo que queda por salir ahora mismo no lleva fecha: el servicio lo recoge en segundos. */
const yaToca = (iso: string, ahora: Date) => new Date(iso).getTime() <= ahora.getTime();

/** Cuándo, en una frase corta para la lista y la ficha. */
export function textoCuando(e: Pick<EnvioFila, 'estado' | 'sale_en' | 'iniciado_en' | 'terminado_en'>, ahora = new Date()): string {
  switch (e.estado) {
    case 'borrador':
      return 'Sin enviar';
    case 'programado':
      return !e.sale_en || yaToca(e.sale_en, ahora) ? 'Sale en unos momentos' : `Sale el ${fechaCorta(e.sale_en)}`;
    case 'enviando':
      return e.sale_en ? `Sigue el ${fechaCorta(e.sale_en)}` : `Empezó el ${fechaHora(e.iniciado_en)}`;
    case 'enviado':
      return `Terminó el ${fechaHora(e.terminado_en)}`;
    case 'detenido':
      return `Se detuvo el ${fechaHora(e.terminado_en)}`;
    case 'cancelado':
      return `Se canceló el ${fechaHora(e.terminado_en)}`;
  }
}

/** Con correos generados: de los demás no hay nada que contar. */
export const conCifras = (e: Pick<EnvioFila, 'estado'>) => e.estado === 'enviando' || e.estado === 'enviado' || e.estado === 'detenido';

/** «45 de 50», y aparte lo que no salió bien. */
export const textoEnviados = (c: Cifras) => `${c.enviados} de ${c.destinatarios}`;
export const textoSinSalir = (c: Cifras) =>
  [c.pendientes && `${c.pendientes} ${c.pendientes === 1 ? 'pendiente' : 'pendientes'}`, c.fallidos && `${c.fallidos} ${c.fallidos === 1 ? 'fallido' : 'fallidos'}`, c.omitidos && `${c.omitidos} ${c.omitidos === 1 ? 'omitido' : 'omitidos'}`].filter(Boolean).join(' · ');

/**
 * Cada cuánto se pide otra vez la ficha, en milisegundos; nulo si no va a cambiar sola (FR-033).
 * Si espera al horario o a su fecha, basta con mirar de vez en cuando. En uno detenido, el correo que
 * se estaba entregando aún puede acabar.
 */
export function esperaDeFicha(e: Pick<EnvioFila, 'estado' | 'sale_en' | 'cifras'>, ahora = new Date()): number | null {
  if (e.estado !== 'programado' && e.estado !== 'enviando' && !e.cifras.pendientes) return null;
  return !e.sale_en || new Date(e.sale_en).getTime() - ahora.getTime() < 60_000 ? 4000 : 60_000;
}

// ── Filtros, en la dirección ─────────────────────────────────────────────────────────────────

export type FiltrosEnvios = { q: string; estado: string; categoria: string; desplazamiento: number };

export function filtrosDeUrl(busqueda: string | URLSearchParams): FiltrosEnvios {
  const p = new URLSearchParams(busqueda);
  const de = (nombre: string, admitidos: object) => (Object.hasOwn(admitidos, p.get(nombre) ?? '') ? p.get(nombre)! : '');
  return { q: (p.get('q') ?? '').slice(0, BUSQUEDA_MAX), estado: de('estado', ESTADOS), categoria: de('categoria', CATEGORIAS), desplazamiento: desplazamientoDe(p) };
}
export const parametros = (f: FiltrosEnvios) => ({ q: f.q.trim(), estado: f.estado, categoria: f.categoria, desplazamiento: f.desplazamiento || '' });
export const urlDeEnvios = (f: FiltrosEnvios) => RUTA_COMUNICACIONES + consulta(parametros(f));
export const hayFiltros = (f: FiltrosEnvios) => urlDeEnvios({ ...f, desplazamiento: 0 }) !== RUTA_COMUNICACIONES;

// ── Formulario ───────────────────────────────────────────────────────────────────────────────

export const LIMITES = { asunto: 150, cuerpo: 10_000 } as const;

export type DatosEnvio = { asunto: string; cuerpo: string; categoria: Categoria; audiencia: Audiencia; plan_id: string; publicacion_id: string };
export type CampoEnvio = keyof DatosEnvio;
export const CAMPOS_ENVIO: readonly CampoEnvio[] = ['asunto', 'cuerpo', 'categoria', 'audiencia', 'plan_id', 'publicacion_id'];

export const envioVacio: DatosEnvio = { asunto: '', cuerpo: '', categoria: 'novedades', audiencia: 'socios', plan_id: '', publicacion_id: '' };

const numero = (id: number | null | undefined) => (id == null ? '' : String(id));
export const datosDe = (e: EnvioPanel): DatosEnvio => ({ asunto: e.asunto, cuerpo: e.cuerpo, categoria: e.categoria, audiencia: e.audiencia, plan_id: numero(e.plan_id), publicacion_id: numero(e.publicacion?.id) });

/** Al cambiar de tipo, una audiencia que no admite pasa a la primera. */
export const conCategoria = (d: DatosEnvio, categoria: Categoria): DatosEnvio => ({ ...d, categoria, audiencia: audienciasDe(categoria).includes(d.audiencia) ? d.audiencia : 'socios' });

export const validar = (d: DatosEnvio): Partial<Record<CampoEnvio, string>> =>
  erroresDe({
    asunto: textoEntre(d.asunto, 3, LIMITES.asunto, 'Escribe el asunto.', 'asunto'),
    cuerpo: textoEntre(d.cuerpo, 0, LIMITES.cuerpo, '', 'texto'),
    plan_id: d.audiencia === 'modalidad' && !d.plan_id ? 'Elige una modalidad.' : null,
  });

export type CuerpoEnvio = { asunto: string; cuerpo: string; categoria: Categoria; audiencia: Audiencia; plan_id: number | null; publicacion_id: number | null };

export const envioDe = (d: DatosEnvio): CuerpoEnvio => ({
  asunto: d.asunto.trim().replace(/\s+/g, ' '),
  cuerpo: d.cuerpo.trim(),
  categoria: d.categoria,
  audiencia: d.audiencia,
  plan_id: d.audiencia === 'modalidad' ? Number(d.plan_id) : null,
  publicacion_id: d.publicacion_id ? Number(d.publicacion_id) : null,
});

/** Solo lo que cambia: en la auditoría quedan los campos que de verdad se han tocado. */
export function cambiosDe(e: EnvioPanel, cuerpo: CuerpoEnvio): Partial<CuerpoEnvio> {
  const antes = envioDe(datosDe(e));
  return Object.fromEntries(Object.entries(cuerpo).filter(([campo, valor]) => valor !== antes[campo as keyof CuerpoEnvio]));
}

export const campoDe = (mensaje: string): CampoEnvio | null =>
  campoDelMensaje(mensaje, { asunto: /«asunto»/, cuerpo: /«texto»/, categoria: /«tipo de envío»/, audiencia: /«destinatarios»/, plan_id: /«modalidad»/, publicacion_id: /«publicación enlazada»/ });

/** Lo que hace falta para saber a cuántos llega; nulo si aún falta elegir la modalidad. */
export function urlDePrevision(d: Pick<DatosEnvio, 'categoria' | 'audiencia' | 'plan_id'>, cuando = ''): string | null {
  if (d.audiencia === 'modalidad' && !d.plan_id) return null;
  return `${API_ENVIOS}/audiencia` + consulta({ categoria: d.categoria, audiencia: d.audiencia, plan_id: d.audiencia === 'modalidad' ? d.plan_id : '', cuando });
}

/** Una reservada a los socios no puede ir a quien no la abriría (FR-032). */
export const PUBLICACION_SOLO_SOCIOS = 'Es solo para socios y este envío llega a más gente. Mientras no elijas otra, la quites o cambies los destinatarios, no se podrá enviar.';
export const enlazable = (p: Pick<PublicacionEnlazada, 'audiencia'>, a: Audiencia) => p.audiencia === 'cuentas' || DE_SOCIOS.includes(a);

// ── Fecha y hora ─────────────────────────────────────────────────────────────────────────────

const LOCAL = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/;

/** Las horas peninsulares con la misma forma se comparan como texto (FR-016). */
export function errorCuando(cuando: string, ahora = new Date()): string | null {
  if (!LOCAL.test(cuando)) return 'Elige el día y la hora.';
  const actual = horaDeFormulario(ahora.toISOString());
  if (cuando <= actual) return 'Tiene que ser posterior a este momento.';
  return cuando > `${Number(actual.slice(0, 4)) + 1}${actual.slice(4)}` ? 'Como máximo, dentro de un año.' : null;
}

/** Al confirmar otro número, el diálogo sigue abierto con el nuevo (FR-013). */
export const cambiaElNumero = (r: Resultado<unknown>) => r.tipo === 'conflicto' && /^(El número ha cambiado|Ahora no lo recibiría nadie)/.test(r.mensaje);

// ── Peticiones ───────────────────────────────────────────────────────────────────────────────

type ConVersion = { id: number; version: number };
type Ficha = Promise<Resultado<EnvioPanel>>;
const accion = (nombre: string) => (e: ConVersion): Ficha => enviarPanel(`${API_ENVIOS}/${e.id}/${nombre}`, { version: e.version });

export const crear = (cuerpo: CuerpoEnvio): Ficha => enviarPanel(API_ENVIOS, cuerpo);
export const editar = (e: ConVersion, cambios: Partial<CuerpoEnvio>): Ficha => enviarPanel(`${API_ENVIOS}/${e.id}`, { ...cambios, version: e.version }, 'PATCH');
export const borrar = (e: ConVersion): Promise<Resultado<void>> => pedirPanel(`${API_ENVIOS}/${e.id}?version=${e.version}`, { method: 'DELETE' });
export const probar = (e: ConVersion, correo: string): Promise<Resultado<{ ok: true }>> => enviarPanel(`${API_ENVIOS}/${e.id}/prueba`, { correo });
/** Sin `cuando`, ahora mismo. */
export const confirmar = (e: ConVersion, destinatarios: number, cuando: string | null): Ficha => enviarPanel(`${API_ENVIOS}/${e.id}/${cuando ? 'programar' : 'enviar'}`, { version: e.version, destinatarios, ...(cuando && { cuando }) });
export const aBorrador = accion('borrador');
export const cancelar = accion('cancelar');
export const detener = accion('detener');
export const reintentar = accion('reintentar');
export const duplicar = (e: ConVersion): Ficha => pedirPanel(`${API_ENVIOS}/${e.id}/duplicar`, { method: 'POST' });

const PUBLICACIONES_POR_PETICION = 100;

/** Todas las que se pueden enlazar, de la más reciente a la más antigua. */
export async function publicadas(): Promise<Resultado<PublicacionFila[]>> {
  const todas: PublicacionFila[] = [];
  for (;;) {
    const r = await pedirPanel<PaginaPublicaciones>(API_PUBLICACIONES + consulta({ estado: 'publicada', limite: PUBLICACIONES_POR_PETICION, desplazamiento: todas.length || '' }));
    if (r.tipo !== 'ok') return r;
    todas.push(...r.datos.publicaciones);
    if (!r.datos.publicaciones.length || todas.length >= r.datos.total) return { tipo: 'ok', datos: todas };
  }
}
