/** «Comunicaciones» del panel (feature 024): lista, formulario, recuento, confirmación y ficha, sin red. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup as pintar } from 'react-dom/server';
import { VistaAjustes, ANTES_DE_INFORMAR, formularioDeAjustes } from '@/components/admin/area/Ajustes';
import AreaAdmin from '@/components/admin/area/AreaAdmin';
import { SinEnvios, TablaEnvios } from '@/components/admin/area/Comunicaciones';
import ConfirmarEnvio, { DialogoPrueba } from '@/components/admin/area/ConfirmarEnvio';
import CorreoCompuesto from '@/components/admin/area/CorreoCompuesto';
import { accionesDe, CorreoDelEnvio, EstadoEnvioPanel, Progreso, TablaFallidos, textoEstado } from '@/components/admin/area/FichaEnvio';
import FormularioEnvio, { opcionesPublicacion } from '@/components/admin/area/FormularioEnvio';
import { VistaPlantilla } from '@/components/admin/area/Plantilla';
import Recuento from '@/components/admin/area/Recuento';
import type { AjustesPanel } from '@/components/admin/area/lib/api';
import {
  aBorrador,
  audienciasDe,
  borrar,
  cambiaElNumero,
  cambiosDe,
  campoDe,
  claseEstado,
  conCategoria,
  confirmar,
  crear,
  datosDe,
  detener,
  duplicar,
  editar,
  enlazable,
  envioDe,
  envioVacio,
  errorCuando,
  esperaDeFicha,
  ESTADOS,
  filtrosDeUrl,
  hayFiltros,
  probar,
  publicadas,
  PUBLICACION_SOLO_SOCIOS,
  reintentar,
  textoCuando,
  textoMotivo,
  textoRecuento,
  textoSalida,
  textoSinSalir,
  urlDeEnvios,
  urlDePrevision,
  validar,
  type EnvioPanel,
  type EstadoEnvio,
  type Motivo,
  type Prevision,
} from '@/components/admin/area/lib/envios';
import { nombreAccion } from '@/components/admin/area/lib/formato';
import type { PublicacionFila } from '@/components/admin/area/lib/publicaciones';
import { CON_FICHA, SECCIONES_AREA } from '@/components/admin/area/secciones';
import { TODO_ABIERTO_PANEL } from './ajustes';

const nada = () => {};
const nunca = () => new Promise<never>(nada);
const texto = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/&nbsp;| /g, ' ').replace(/\s+/g, ' ');

const SIN_CIFRAS = { destinatarios: 0, enviados: 0, pendientes: 0, fallidos: 0, omitidos: 0 };
/** Un jueves de junio, a las 12:00 peninsulares. */
const AHORA = new Date('2027-06-17T10:00:00.000Z');
const E: EnvioPanel = {
  id: 7,
  asunto: 'Asunto de prueba',
  categoria: 'novedades',
  audiencia: 'socios',
  modalidad: null,
  estado: 'borrador',
  programado_para: null,
  sale_en: null,
  iniciado_en: null,
  terminado_en: null,
  actualizado_en: '2027-06-17T09:00:00.000Z',
  cifras: SIN_CIFRAS,
  cuerpo: 'Texto de prueba',
  plan_id: null,
  publicacion: null,
  falta: [],
  aviso: null,
  omitidos: [],
  autor: 'admin',
  creado_en: '2027-06-17T09:00:00.000Z',
  version: 3,
};
const PUBLICACION: PublicacionFila = { id: 4, tipo: 'boletin', categoria: null, titulo: 'Boletín de prueba', fecha: '2027-05-01', ejercicio: 2027, audiencia: 'socios', estado: 'publicada' };
const prevision = (cambios: Partial<Prevision> = {}): Prevision => ({ destinatarios: 45, excluidos: [], sale_en: '2027-06-17T10:00:00.000Z', espera: false, sigue_en: null, ...cambios });

afterEach(() => vi.unstubAllGlobals());

describe('a quién (US2)', () => {
  it('la información a los socios solo admite socios, y al elegirla corrige lo que no vale', () => {
    expect(audienciasDe('novedades')).toEqual(['socios', 'modalidad', 'antiguos', 'cuentas']);
    expect(audienciasDe('informacion')).toEqual(['socios', 'modalidad']);
    expect(conCategoria({ ...envioVacio, audiencia: 'cuentas' }, 'informacion').audiencia).toBe('socios');
    expect(conCategoria({ ...envioVacio, audiencia: 'modalidad', plan_id: '2' }, 'informacion')).toMatchObject({ audiencia: 'modalidad', plan_id: '2' });
    expect(conCategoria({ ...envioVacio, audiencia: 'cuentas' }, 'novedades').audiencia).toBe('cuentas');
  });

  it('el recuento se pide con lo elegido, y sin modalidad todavía no', () => {
    expect(urlDePrevision(envioVacio)).toBe('/api/admin/area/envios/audiencia?categoria=novedades&audiencia=socios');
    expect(urlDePrevision({ ...envioVacio, audiencia: 'modalidad' })).toBeNull();
    expect(urlDePrevision({ ...envioVacio, audiencia: 'modalidad', plan_id: '2' }, '2027-07-01T10:00')).toBe('/api/admin/area/envios/audiencia?categoria=novedades&audiencia=modalidad&plan_id=2&cuando=2027-07-01T10%3A00');
    // Una modalidad elegida antes de cambiar de audiencia no se manda.
    expect(urlDePrevision({ ...envioVacio, audiencia: 'socios', plan_id: '2' })).not.toContain('plan_id');
  });

  it('dice cuántos y por qué otros no, en singular y en plural', () => {
    expect([0, 1, 45].map(textoRecuento)).toEqual(['Ahora no lo recibiría nadie.', 'Ahora lo recibiría 1 persona.', 'Ahora lo recibirían 45 personas.']);
    for (const motivo of ['cuenta_no_activa', 'sin_verificar', 'fuera_de_audiencia', 'sin_consentimiento', 'detenido'] satisfies Motivo[]) {
      expect(textoMotivo({ motivo, cuantos: 1 })).toMatch(/^1 persona /);
      expect(textoMotivo({ motivo, cuantos: 3 })).toMatch(/^3 personas /);
    }
    const html = texto(pintar(<Recuento r={{ tipo: 'ok', datos: prevision({ excluidos: [{ motivo: 'sin_consentimiento', cuantos: 12 }] }) }} />));
    expect(html).toContain('Ahora lo recibirían 45 personas. Quedan fuera: 12 personas no han aceptado recibir novedades.');
    expect(texto(pintar(<Recuento r={{ tipo: 'ok', datos: prevision() }} />))).not.toContain('Quedan fuera');
  });

  it('mientras cuenta no enseña ningún número, y un fallo se puede repetir', () => {
    expect(texto(pintar(<Recuento r={null} />))).toBe(' Contando a quién le llegaría… ');
    const html = pintar(<Recuento r={{ tipo: 'sin_sesion', mensaje: 'Tu sesión ha caducado.' }} />);
    expect(html).toContain('Tu sesión ha caducado.');
    expect(html).toContain('Volver a contar</button>');
    expect(pintar(<Recuento r={{ tipo: 'no_disponible' }} />)).toContain('No se ha podido contar a quién le llegaría.');
  });
});

describe('formulario (US1 y US8)', () => {
  const MODALIDADES = [{ id: 1, nombre: 'Modalidad A' }, { id: 2, nombre: 'Modalidad B' }];
  const formulario = (cambios = {}, publicaciones = opcionesPublicacion([PUBLICACION])) => pintar(<FormularioEnvio inicial={{ ...envioVacio, ...cambios }} nueva modalidades={MODALIDADES} publicaciones={publicaciones} onGuardar={nunca} />);

  it('basta el asunto, con los límites de la API', () => {
    expect(validar(envioVacio)).toEqual({ asunto: 'Escribe el asunto.' });
    expect(validar({ ...envioVacio, asunto: 'Hola' })).toEqual({});
    expect(validar({ ...envioVacio, asunto: 'x'.repeat(151), cuerpo: 'x'.repeat(10_001) })).toEqual({ asunto: 'Revisa el campo «asunto».', cuerpo: 'Revisa el campo «texto».' });
    expect(validar({ ...envioVacio, asunto: 'Hola', audiencia: 'modalidad' })).toEqual({ plan_id: 'Elige una modalidad.' });
  });

  it('manda lo elegido y nada que ya no pinte nada', () => {
    expect(envioDe({ ...envioVacio, asunto: '  Hola   a todos ', cuerpo: ' Uno\n\nDos ', plan_id: '2', publicacion_id: '4' })).toEqual({ asunto: 'Hola a todos', cuerpo: 'Uno\n\nDos', categoria: 'novedades', audiencia: 'socios', plan_id: null, publicacion_id: 4 });
    expect(envioDe({ ...envioVacio, asunto: 'Hola', audiencia: 'modalidad', plan_id: '2' }).plan_id).toBe(2);
  });

  it('al editar, solo lo que cambia', () => {
    const e = { ...E, audiencia: 'modalidad' as const, plan_id: 2, publicacion: { id: 4, titulo: 'Boletín', audiencia: 'socios' as const, estado: 'publicada' as const } };
    expect(cambiosDe(e, envioDe(datosDe(e)))).toEqual({});
    expect(cambiosDe(e, envioDe({ ...datosDe(e), asunto: 'Otro asunto' }))).toEqual({ asunto: 'Otro asunto' });
    expect(cambiosDe(e, envioDe({ ...datosDe(e), audiencia: 'socios', publicacion_id: '' }))).toEqual({ audiencia: 'socios', plan_id: null, publicacion_id: null });
  });

  it('explica para qué es cada tipo y pide la modalidad solo si hace falta', () => {
    const html = texto(formulario());
    expect(html).toContain('Solo llega a quien ha marcado en su perfil que quiere recibirlas.');
    expect(html).toContain('Llega a todos los socios vigentes, hayan marcado la casilla o no');
    expect(html).not.toContain('Elige una modalidad');
    expect(html).toContain('Guardar borrador');
    const una = formulario({ audiencia: 'modalidad' });
    expect(texto(una)).toContain('Elige una modalidad Modalidad A Modalidad B');
    expect(una).not.toContain('Contando a quién');
    expect(formulario({ categoria: 'informacion' })).not.toContain('Antiguos socios');
  });

  it('avisa si la publicación es solo para socios y va a más gente (FR-032)', () => {
    expect(enlazable({ audiencia: 'socios' }, 'modalidad')).toBe(true);
    expect(enlazable({ audiencia: 'socios' }, 'antiguos')).toBe(false);
    expect(enlazable({ audiencia: 'cuentas' }, 'cuentas')).toBe(true);
    expect(formulario({ publicacion_id: '4', audiencia: 'cuentas' })).toContain(PUBLICACION_SOLO_SOCIOS);
    expect(formulario({ publicacion_id: '4' })).not.toContain(PUBLICACION_SOLO_SOCIOS);
  });

  it('la enlazada que ya no está publicada sigue a la vista para poder quitarla', () => {
    const retirada = { id: 9, titulo: 'Acta de prueba', audiencia: 'socios' as const, estado: 'retirada' as const };
    expect(opcionesPublicacion([PUBLICACION], retirada).map((o) => o.texto)).toEqual(['Acta de prueba · ya no está publicada', 'Boletín de prueba · 01/05/2027 · solo socios']);
    expect(opcionesPublicacion([PUBLICACION], { ...retirada, id: 4 })).toHaveLength(1);
    expect(formulario({}, [])).toContain('Todavía no hay ninguna publicación publicada en Asociación.');
  });

  it('cada error del servidor va a su campo', () => {
    const casos = { asunto: 'asunto', texto: 'cuerpo', 'tipo de envío': 'categoria', destinatarios: 'audiencia', modalidad: 'plan_id', 'publicación enlazada': 'publicacion_id' };
    for (const [nombre, campo] of Object.entries(casos)) expect(campoDe(`Revisa el campo «${nombre}».`)).toBe(campo);
    expect(campoDe('Otra persona ha modificado estos datos.')).toBeNull();
  });
});

describe('cuándo (US3)', () => {
  it('la fecha se comprueba en hora peninsular, hasta un año', () => {
    expect(errorCuando('', AHORA)).toBe('Elige el día y la hora.');
    expect(errorCuando('0027-06-17T12:01', AHORA)).toBe('Tiene que ser posterior a este momento.');
    expect(errorCuando('2027-06-17T12:00', AHORA)).toBe('Tiene que ser posterior a este momento.');
    expect(errorCuando('2027-06-17T12:01', AHORA)).toBeNull();
    expect(errorCuando('2028-06-17T12:00', AHORA)).toBeNull();
    expect(errorCuando('2028-06-17T12:01', AHORA)).toBe('Como máximo, dentro de un año.');
  });

  it('antes de confirmar dice cuándo empezará a salir (FR-020)', () => {
    expect(textoSalida(prevision(), false)).toBe('Empezará a salir en unos momentos.');
    const noche = prevision({ sale_en: '2027-06-18T07:00:00.000Z', espera: true });
    expect(texto(textoSalida(noche, false))).toBe('Los envíos salen de 9:00 a 21:00, hora peninsular. Este empezará el viernes, 18 de junio de 2027, a las 9:00.');
    expect(texto(textoSalida(prevision({ sale_en: '2027-06-18T08:30:00.000Z' }), true))).toBe('Empezará a salir el viernes, 18 de junio de 2027, a las 10:30.');
  });

  it('avisa si no van a salir todos antes de las 21:00 (P44)', () => {
    const sigue_en = '2027-06-18T07:00:00.000Z';
    const falta = 'No dará tiempo a que salgan todos antes de las 21:00: los que falten seguirán el viernes, 18 de junio de 2027, a las 9:00.';
    expect(texto(textoSalida(prevision({ sigue_en }), false))).toBe(`Empezará a salir en unos momentos. ${falta}`);
    expect(texto(textoSalida(prevision({ sale_en: '2027-06-17T18:50:00.000Z', sigue_en }), true))).toBe(`Empezará a salir el jueves, 17 de junio de 2027, a las 20:50. ${falta}`);
  });

  it('la lista lo resume en cada estado', () => {
    const cuando = (e: Partial<EnvioPanel>) => texto(textoCuando({ ...E, ...e }, AHORA));
    expect(cuando({})).toBe('Sin enviar');
    expect(cuando({ estado: 'programado', sale_en: '2027-06-18T07:00:00.000Z' })).toBe('Sale el vie, 18 jun 2027 · 9:00');
    expect(cuando({ estado: 'programado', sale_en: '2027-06-17T10:00:00.000Z' })).toBe('Sale en unos momentos');
    expect(cuando({ estado: 'enviando', iniciado_en: '2027-06-17T10:00:00.000Z' })).toBe('Empezó el 17 jun 2027, 12:00');
    expect(cuando({ estado: 'enviando', sale_en: '2027-06-18T07:00:00.000Z' })).toBe('Sigue el vie, 18 jun 2027 · 9:00');
    for (const [estado, verbo] of [['enviado', 'Terminó'], ['detenido', 'Se detuvo'], ['cancelado', 'Se canceló']] as const) expect(cuando({ estado, terminado_en: '2027-06-17T10:00:00.000Z' })).toBe(`${verbo} el 17 jun 2027, 12:00`);
  });

  it('el diálogo no deja confirmar sin haber contado', () => {
    const dialogo = (programar: boolean) => pintar(<ConfirmarEnvio e={E} programar={programar} enviando={false} onConfirmar={nunca} onCerrar={nada} />);
    expect(dialogo(false)).toMatch(/<button type="submit" class="button" disabled="">Enviar<\/button>/);
    expect(texto(dialogo(false))).toContain('Asunto de prueba Novedades · Socios vigentes');
    expect(dialogo(false)).toContain('Un correo enviado no se puede recoger.');
    expect(dialogo(false)).not.toContain('datetime-local');
    expect(dialogo(true)).toContain('type="datetime-local"');
  });

  it('si el número ha cambiado, el diálogo sigue abierto; con otro conflicto, no', () => {
    expect(cambiaElNumero({ tipo: 'conflicto', mensaje: 'El número ha cambiado: ahora lo recibirían 44 personas. Revísalo y confírmalo otra vez.' })).toBe(true);
    expect(cambiaElNumero({ tipo: 'conflicto', mensaje: 'Ahora no lo recibiría nadie. Revisa a quién va.' })).toBe(true);
    expect(cambiaElNumero({ tipo: 'conflicto', mensaje: 'Este envío ha cambiado: ahora está «Enviando». Recarga la página.' })).toBe(false);
    expect(cambiaElNumero({ tipo: 'ok', datos: E })).toBe(false);
  });
});

describe('ficha (US3, US6 y US9)', () => {
  const panel = (e: Partial<EnvioPanel>) => texto(pintar(<EstadoEnvioPanel e={{ ...E, ...e }} />));

  it('cada estado ofrece solo lo que se puede hacer', () => {
    const acciones = (e: Partial<EnvioPanel>) => accionesDe({ ...E, ...e });
    expect(acciones({})).toEqual(['enviar', 'programar', 'prueba', 'duplicar', 'borrar']);
    expect(acciones({ falta: ['Escribe el texto.'] })).toEqual(['prueba', 'duplicar', 'borrar']);
    expect(acciones({ estado: 'programado' })).toEqual(['editar', 'cancelar', 'prueba', 'duplicar']);
    expect(acciones({ estado: 'enviando' })).toEqual(['detener', 'duplicar']);
    expect(acciones({ estado: 'enviado' })).toEqual(['duplicar']);
    expect(acciones({ estado: 'enviado', cifras: { ...SIN_CIFRAS, fallidos: 2 } })).toEqual(['reintentar', 'duplicar']);
    // Lo detenido no se reanuda ni se reintenta (FR-027).
    expect(acciones({ estado: 'detenido', cifras: { ...SIN_CIFRAS, fallidos: 2 } })).toEqual(['duplicar']);
    expect(acciones({ estado: 'cancelado' })).toEqual(['duplicar']);
  });

  it('dice lo que falta y qué pasa ahora', () => {
    expect(panel({ falta: ['Escribe el texto.'] })).toContain('Para enviarlo falta: Escribe el texto.');
    expect(panel({ autor: null })).toContain('Lo creó un usuario borrado.');
    expect(panel({ estado: 'programado', programado_para: '2999-06-17T10:00:00.000Z', sale_en: '2999-06-17T10:00:00.000Z' })).toContain('no saldrá hasta que lo confirmes otra vez');
    const estado = (e: Partial<EnvioPanel>) => texto(textoEstado({ ...E, ...e }, AHORA));
    expect(estado({})).toBe('No lo ha recibido nadie.');
    expect(estado({ estado: 'programado', programado_para: '2027-06-17T21:00:00.000Z', sale_en: '2027-06-18T07:00:00.000Z' })).toBe('Los envíos salen de 9:00 a 21:00, hora peninsular. Este empezará el viernes, 18 de junio de 2027, a las 9:00.');
    expect(estado({ estado: 'programado', programado_para: '2027-06-18T08:00:00.000Z', sale_en: '2027-06-18T08:00:00.000Z' })).toBe('Empezará a salir el viernes, 18 de junio de 2027, a las 10:00.');
    expect(estado({ estado: 'programado', programado_para: '2027-06-17T10:00:00.000Z', sale_en: '2027-06-17T10:00:00.000Z' })).toBe('Empezará a salir en unos momentos.');
    expect(estado({ estado: 'enviando' })).toBe('Está saliendo. Las cifras se actualizan solas.');
    expect(estado({ estado: 'enviando', sale_en: '2027-06-18T07:00:00.000Z' })).toContain('Lo que falta seguirá el viernes, 18 de junio de 2027, a las 9:00.');
    expect(estado({ estado: 'detenido', terminado_en: '2027-06-17T10:00:00.000Z' })).toBe('Se detuvo el 17 jun 2027, 12:00.');
  });

  it('se pide sola mientras puede cambiar, y con calma si espera', () => {
    const espera = (e: Partial<EnvioPanel>) => esperaDeFicha({ ...E, ...e }, AHORA);
    for (const estado of ['borrador', 'enviado', 'detenido', 'cancelado'] satisfies EstadoEnvio[]) expect(espera({ estado })).toBeNull();
    // Detenido con uno a medio entregar: sus cifras aún cambian.
    expect(espera({ estado: 'detenido', cifras: { ...SIN_CIFRAS, destinatarios: 3, pendientes: 1 } })).toBe(4000);
    expect(espera({ estado: 'enviando' })).toBe(4000);
    expect(espera({ estado: 'programado', sale_en: '2027-06-17T10:00:30.000Z' })).toBe(4000);
    expect(espera({ estado: 'programado', sale_en: '2027-06-18T07:00:00.000Z' })).toBe(60_000);
    expect(espera({ estado: 'enviando', sale_en: '2027-06-18T07:00:00.000Z' })).toBe(60_000);
  });

  it('las cifras, con los omitidos por motivo', () => {
    const e = { estado: 'enviando' as const, cifras: { destinatarios: 50, enviados: 40, pendientes: 5, fallidos: 2, omitidos: 3 }, omitidos: [{ motivo: 'sin_consentimiento' as const, cuantos: 2 }, { motivo: 'cuenta_no_activa' as const, cuantos: 1 }] };
    const html = pintar(<Progreso e={e} />);
    expect(html).toContain('<progress max="50" value="45" aria-label=');
    expect(texto(html)).toContain('Cómo va Destinatarios 50 Enviados 40 Pendientes 5 Fallidos 2 Omitidos 3 2 personas no han aceptado recibir novedades. 1 persona tiene la cuenta suspendida o dada de baja.');
    expect(html).not.toContain('No se han podido actualizar');
    expect(pintar(<Progreso e={{ ...e, estado: 'enviado' }} sinConexion />)).toContain('No se han podido actualizar las cifras.');
    expect(textoSinSalir(e.cifras)).toBe('5 pendientes · 2 fallidos · 3 omitidos');
    expect(textoSinSalir({ ...SIN_CIFRAS, fallidos: 1, omitidos: 1, pendientes: 1 })).toBe('1 pendiente · 1 fallido · 1 omitido');
  });

  it('de quien falla, el nombre y el motivo (FR-034)', () => {
    const html = pintar(<TablaFallidos fallidos={[{ cuenta_id: 3, nombre: 'Persona de Prueba', error: 'Rechazado (código 550)' }, { cuenta_id: 5, nombre: '', error: '' }, { cuenta_id: null, nombre: '', error: 'Rechazado' }]} />);
    expect(html).toContain('href="/admin/area-penasagra/cuentas/3"');
    expect(texto(html)).toContain('Persona de Prueba Rechazado (código 550) Cuenta n.º 5 Sin detalle Una cuenta borrada Rechazado');
    expect(html).not.toContain('@');
  });

  it('la prueba pide una dirección y conserva el diálogo si falla', () => {
    const html = pintar(<DialogoPrueba enviando={false} fallo="Has pedido demasiadas pruebas." onConfirmar={nada} onCerrar={nada} />);
    expect(html).toContain('type="email"');
    expect(html).toContain('«[Prueba]»');
    expect(html).toContain('<p class="error-message" role="alert">Has pedido demasiadas pruebas.</p>');
  });
});

describe('el correo tal como llegará (FR-003 y FR-004)', () => {
  const bloques = [{ texto: 'Hola, Ana:' }, { partes: [{ texto: 'Más en ' }, { texto: 'https://ejemplo.test/a?b=1&c=2', url: 'https://ejemplo.test/a?b=1&c=2' }, { texto: ' <b>hoy</b>' }] }, { texto: 'Boletín', url: 'https://ejemplo.test/area-penasagra/asociacion/4' }];
  const pie = [{ partes: [{ texto: 'Dejar de recibir las novedades', url: 'https://ejemplo.test/baja?token=prueba' }] }];

  it('en la vista previa, los enlaces se pueden comprobar y lo demás sale tal cual', () => {
    const html = pintar(<CorreoDelEnvio correo={{ asunto: 'Asunto & prueba', bloques, pie }} />);
    expect(html).toContain('Asunto: <strong>Asunto &amp; prueba</strong>');
    expect(html).toContain('<p>Más en <a href="https://ejemplo.test/a?b=1&amp;c=2" target="_blank" rel="noopener noreferrer">');
    expect(html).toContain('&lt;b&gt;hoy&lt;/b&gt;');
    expect(html.match(/<a /g)).toHaveLength(3);
  });

  it('en las plantillas no se puede pulsar ninguno', () => {
    const html = pintar(<VistaPlantilla p={{ nombre: 'envio', titulo: 'Comunicación', cuando: 'Cuando la asociación lo envía.', asunto: 'Asunto', bloques, pie }} />);
    expect(html.match(/<a /g)).toHaveLength(1);
    expect(html).toContain('<strong>https://ejemplo.test/a?b=1&amp;c=2</strong>');
    expect(html).toContain('<strong>Dejar de recibir las novedades (https://ejemplo.test/baja?token=prueba)</strong>');
    expect(html).toContain('<strong>Boletín</strong><span class="area-admin-enlace-ejemplo">');
    expect(pintar(<CorreoCompuesto etiqueta="Texto" bloques={bloques} pie={[]} />)).not.toContain('area-admin-pie-ejemplo');
  });
});

describe('lista y sección (FR-033)', () => {
  it('una fila por envío, con todo lo que pide', () => {
    const enviado: EnvioPanel = { ...E, id: 8, estado: 'enviado', categoria: 'informacion', audiencia: 'modalidad', modalidad: 'Modalidad A', terminado_en: '2027-06-17T10:00:00.000Z', cifras: { destinatarios: 50, enviados: 48, pendientes: 0, fallidos: 2, omitidos: 0 } };
    const html = pintar(<TablaEnvios filas={[E, enviado]} ahora={AHORA} />);
    expect(html).toContain('href="/admin/area-penasagra/comunicaciones/7"');
    expect(texto(html)).toContain('Asunto de prueba Novedades Socios vigentes Sin enviar — Borrador');
    expect(texto(html)).toContain('Asunto de prueba Información a los socios Socios de «Modalidad A» Terminó el 17 jun 2027, 12:00 48 de 50 2 fallidos Enviado');
    expect((Object.keys(ESTADOS) as EstadoEnvio[]).map(claseEstado)).toEqual(['draft', 'draft', 'published', 'published', 'area-estado-baja', 'area-estado-baja']);
  });

  it('los filtros viven en la dirección y los que no valen se ignoran', () => {
    const f = { q: 'asamblea', estado: 'enviado', categoria: 'informacion', desplazamiento: 25 };
    expect(filtrosDeUrl(new URL(urlDeEnvios(f), 'http://x').search)).toEqual(f);
    const nulos = filtrosDeUrl('?estado=constructor&categoria=otra&desplazamiento=-1');
    expect(nulos).toEqual({ q: '', estado: '', categoria: '', desplazamiento: 0 });
    expect(hayFiltros({ ...nulos, desplazamiento: 25 })).toBe(false);
    expect(hayFiltros(f)).toBe(true);
    expect(pintar(<SinEnvios f={nulos} />)).toContain('Todavía no hay ningún envío.');
    expect(pintar(<SinEnvios f={f} />)).toContain('No hay envíos que coincidan.');
  });

  it('junto a Avisos en el menú, con su lista, su alta y su ficha', () => {
    const ver = (ruta: string, previewOnly = false) => pintar(<AreaAdmin path={`/admin/area-penasagra/${ruta}`} previewOnly={previewOnly} areaActiva onSinSesion={nada} />);
    const menus = SECCIONES_AREA.map((s) => s.menu);
    expect(menus.indexOf('Avisos') - menus.indexOf('Comunicaciones')).toBe(1);
    expect(CON_FICHA).toContain('comunicaciones');
    expect(ver('comunicaciones')).toContain('Cargando envíos…');
    expect(ver('comunicaciones/nueva')).toContain('Envío nuevo');
    expect(ver('comunicaciones/7')).toContain('Cargando el envío…');
    expect(ver('comunicaciones/7/otra')).toContain('Esta sección no existe.');
    expect(ver('comunicaciones', true)).toContain('Vista de diseño');
    for (const accion of ['creado', 'editado', 'borrado', 'programado', 'devuelto', 'cancelado', 'iniciado', 'detenido', 'reintentado', 'duplicado', 'probado']) expect(nombreAccion(`envio.${accion}`)).not.toContain('envio.');
  });
});

describe('información a los socios (US10, P43)', () => {
  const ajustes: AjustesPanel = { ...TODO_ABIERTO_PANEL, dias_aviso: [7], aviso_caducidad: false, horas_alerta: 3, pasaporte_acceso: 'cerrado', informacion_a_socios: false, horario: { desde: '9:00', hasta: '21:00' }, version: 1, actualizado_en: '2026-12-22T10:00:00Z' };
  it('nace apagada y dice qué confirmar antes', () => {
    const html = pintar(<VistaAjustes a={ajustes} f={formularioDeAjustes(ajustes)} />);
    expect(html).toContain(ANTES_DE_INFORMAR);
    expect(html).toContain('role="switch" aria-describedby="ajustes-informacion-antes"/>');
    expect(pintar(<VistaAjustes a={ajustes} f={{ ...formularioDeAjustes(ajustes), informacion: true }} />)).toContain('role="switch" aria-describedby="ajustes-informacion-antes" checked=""/>');
  });
});

describe('peticiones (contracts/comunicaciones.openapi.yaml)', () => {
  const llamadas: [string, string, unknown][] = [];
  const responder = (cuerpo: unknown = E) =>
    vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
      llamadas.push([init.method ?? 'GET', url, init.body ? JSON.parse(String(init.body)) : undefined]);
      return new Response(JSON.stringify(typeof cuerpo === 'function' ? cuerpo(url) : cuerpo), { status: 200, headers: { 'Content-Type': 'application/json' } });
    });
  afterEach(() => void (llamadas.length = 0));

  it('cada acción manda la versión y, al confirmar, el número que se ha leído', async () => {
    responder();
    const cuerpo = envioDe({ ...envioVacio, asunto: 'Hola' });
    await crear(cuerpo);
    await editar(E, { asunto: 'Otro' });
    await borrar(E);
    await probar(E, 'prueba@ejemplo.test');
    await confirmar(E, 45, null);
    await confirmar(E, 45, '2027-07-01T10:00');
    await aBorrador(E);
    await detener(E);
    await reintentar(E);
    await duplicar(E);
    const base = '/api/admin/area/envios';
    expect(llamadas).toEqual([
      ['POST', base, cuerpo],
      ['PATCH', `${base}/7`, { asunto: 'Otro', version: 3 }],
      ['DELETE', `${base}/7?version=3`, undefined],
      ['POST', `${base}/7/prueba`, { correo: 'prueba@ejemplo.test' }],
      ['POST', `${base}/7/enviar`, { version: 3, destinatarios: 45 }],
      ['POST', `${base}/7/programar`, { version: 3, destinatarios: 45, cuando: '2027-07-01T10:00' }],
      ['POST', `${base}/7/borrador`, { version: 3 }],
      ['POST', `${base}/7/detener`, { version: 3 }],
      ['POST', `${base}/7/reintentar`, { version: 3 }],
      ['POST', `${base}/7/duplicar`, undefined],
    ]);
  });

  it('las publicaciones se piden todas, aunque sean más de una página', async () => {
    responder((url: string) => ({ publicaciones: Array.from({ length: url.includes('desplazamiento=100') ? 20 : 100 }, (_, id) => ({ ...PUBLICACION, id })), total: 120, ejercicios: [] }));
    const r = await publicadas();
    expect(r.tipo === 'ok' && r.datos).toHaveLength(120);
    expect(llamadas.map(([, url]) => url)).toEqual(['/api/admin/area/publicaciones?estado=publicada&limite=100', '/api/admin/area/publicaciones?estado=publicada&limite=100&desplazamiento=100']);
  });
});
