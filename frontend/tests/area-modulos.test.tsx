/**
 * Feature 025 · US6 (T011): cada pantalla del área con su módulo abierto, en pausa o cerrado. Sin
 * jsdom: funciones puras y marcado estático; el uso real, en `scripts/verificar-area-modulos.mjs`.
 */
import type { ReactElement, ReactNode } from 'react';
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup as pintar } from 'react-dom/server';
import { conArticulo, conPublicacion, conQuedada, conRuta, Despacho, PANTALLAS, pantallaDe } from '@/area/Area';
import { ConModulos } from '@/area/componentes/Modulo';
import { CuerpoArea } from '@/area/componentes/Pagina';
import PestanasArticulos from '@/area/componentes/PestanasArticulos';
import SolicitudesVinculo from '@/area/componentes/SolicitudesVinculo';
import type { Articulo } from '@/area/lib/articulos';
import type { CuentaYo } from '@/area/lib/cuenta';
import { modulosDesde, TODO_ABIERTO, TODO_CERRADO, type ClaveModulo, type EstadoModulo, type Modulos } from '@/area/lib/modulos';
import type { Historial, Solicitud } from '@/area/lib/pasaporte';
import { TEXTOS_QUEDADAS as T, type Quedada } from '@/area/lib/quedadas';
import { SIN_FILTROS, type Ruta } from '@/area/lib/rutas';
import type { EstadoSesion } from '@/area/lib/sesion';
import { DESTINOS, destinosCon, TEXTOS } from '@/area/lib/textos';
import { esDeModulo, MODULOS_AREA, TEXTOS_MODULOS, textoPausa, type ModuloConPantallas } from '@/area/lib/textosModulos';
import Acceso from '@/area/pantallas/Acceso';
import { ArticulosSoloSocios } from '@/area/pantallas/Articulos';
import { CuerpoArticulo } from '@/area/pantallas/FichaArticulo';
import { CuerpoFicha } from '@/area/pantallas/FichaQuedada';
import { CuerpoRuta } from '@/area/pantallas/FichaRuta';
import { InicioConSesion, InicioSinSesion } from '@/area/pantallas/Inicio';
import { PasaporteAbierto } from '@/area/pantallas/Pasaporte';
import { CuerpoAgenda } from '@/area/pantallas/Quedadas';
import Registro from '@/area/pantallas/Registro';
import { CuerpoBiblioteca, SoloSocios } from '@/area/pantallas/Rutas';

const con = (cambios: Partial<Record<ClaveModulo, EstadoModulo>>, base: Modulos = TODO_ABIERTO): Modulos => ({ ...base, ...cambios });
const ver = (modulos: Modulos, contenido: ReactNode) => pintar(<ConModulos modulos={modulos}>{contenido}</ConModulos>);
/** Lo mismo con el módulo abierto y en pausa. */
const abiertoYPausa = (clave: ClaveModulo, contenido: ReactElement) => [ver(TODO_ABIERTO, contenido), ver(con({ [clave]: 'pausa' }), contenido)] as const;

// Una dirección de cada pantalla, con el módulo al que pertenece y si solo sirve para crear algo.
type Caso = [ruta: string, modulo: ModuloConPantallas | null, alta?: boolean];
const CASOS: Caso[] = [
  ['', null],
  ['acceso', null],
  ['registro', null],
  ['verificacion', null],
  ['recuperar', null],
  ['invitacion', null],
  ['comunicaciones/baja', null],
  ['perfil', null],
  ['membresia', null],
  ['pagos', null],
  ['pagos/resultado', null],
  ['pedidos', null],
  ['pasaporte', 'pasaporte'],
  ['pasaporte/vincular', 'pasaporte', true],
  ['entrenamientos', 'entrenamientos'],
  ['entrenamientos/nueva', 'entrenamientos', true],
  ['entrenamientos/7', 'entrenamientos'],
  ['entrenamientos/7/editar', 'entrenamientos', true],
  ['entrenamientos/rutas', 'entrenamientos'],
  ['entrenamientos/rutas/nueva', 'entrenamientos', true],
  ['entrenamientos/rutas/5', 'entrenamientos'],
  ['entrenamientos/rutas/5/editar', 'entrenamientos', true],
  ['articulos-exclusivos', 'articulos'],
  ['articulos-exclusivos/3', 'articulos'],
  ['asociacion', 'asociacion'],
  ['asociacion/9', 'asociacion'],
];
const direccion = (ruta: string) => `/area-penasagra${ruta && `/${ruta}`}`;
const DE_MODULO = CASOS.filter((c): c is [string, ModuloConPantallas, boolean?] => c[1] !== null);
const CON_PAUSA = DE_MODULO.filter(([, modulo]) => textoPausa(modulo));

const sesion = (modulos: Modulos, cuenta: EstadoSesion['cuenta'] = { nombre: 'Ana', verificada: true }): EstadoSesion => ({ activa: true, autenticada: Boolean(cuenta), cuenta, condicionesPendientes: false, modulos });
const ANONIMA: EstadoSesion = { activa: true, autenticada: false, condicionesPendientes: false, modulos: TODO_CERRADO };
const abrir = (ruta: string, estado: EstadoSesion, teniaSesion = false) => pintar(<Despacho path={direccion(ruta)} pantalla={pantallaDe(direccion(ruta))!} estado={estado} teniaSesion={teniaSesion} />);

describe('cada pantalla, con su módulo (FR-019, FR-020)', () => {
  it('la lista de aquí tiene todas las del área', () => {
    const conId = CASOS.map(([ruta]) => direccion(ruta)).filter((r) => conQuedada(r) || conRuta(r) || conArticulo(r) || conPublicacion(r));
    expect(conId).toHaveLength(7);
    expect(CASOS.map(([ruta]) => ruta).filter((r) => !conId.includes(direccion(r))).sort()).toEqual(Object.keys(PANTALLAS).sort());
  });

  it.each(CASOS)('«%s» es de su módulo', (ruta, modulo, alta = false) => {
    const pantalla = pantallaDe(direccion(ruta));
    expect([pantalla?.modulo ?? null, pantalla?.alta ?? false]).toEqual([modulo, alta]);
  });

  it.each(DE_MODULO)('«%s» cerrada: se explica, con sesión o sin ella, y no pide entrar', (ruta, modulo) => {
    for (const estado of [ANONIMA, sesion(con({ [modulo]: 'cerrado' })), sesion(con({ [modulo]: 'cerrado' }), { nombre: 'Ana', verificada: false })]) {
      const html = abrir(ruta, estado, !estado.autenticada);
      expect(html).toContain(TEXTOS.disponibleProximamente);
      expect(html).toContain(MODULOS_AREA[modulo].cerrado);
      expect(html).toContain('href="/area-penasagra"');
      expect(html).not.toContain('/area-penasagra/acceso');
      expect(html.includes('href="/area-penasagra/pedidos"')).toBe(modulo === 'articulos');
    }
  });

  it.each(CASOS.filter(([ruta, modulo]) => modulo === null && ruta !== 'comunicaciones/baja'))('«%s» se abre con todo cerrado', (ruta) => {
    expect(abrir(ruta, sesion(TODO_CERRADO))).not.toContain(MODULOS_AREA.articulos.cerrado);
  });
});

describe('en pausa (FR-021)', () => {
  it.each(CON_PAUSA)('«%s» lo dice', (ruta, modulo, alta = false) => {
    const html = abrir(ruta, sesion(con({ [modulo]: 'pausa' })));
    expect(html).toContain(textoPausa(modulo));
    expect(html.split(textoPausa(modulo))).toHaveLength(2); // una vez
    expect(html.includes(`>${TEXTOS_MODULOS.enPausa}<`)).toBe(alta);
    expect(abrir(ruta, sesion(TODO_ABIERTO))).not.toContain(textoPausa(modulo));
  });

  it('otra pantalla no habla de un módulo que no es el suyo', () => {
    expect(abrir('pedidos', sesion(con({ articulos: 'pausa' })))).not.toContain(textoPausa('articulos'));
    expect(ver(con({ entrenamientos: 'pausa' }), <CuerpoArea>contenido</CuerpoArea>)).not.toContain('en pausa');
  });

  it('pide entrar antes de enseñar lo que ya hay', () => {
    expect(abrir('entrenamientos', { ...ANONIMA, modulos: con({ entrenamientos: 'pausa' }) })).toContain('/area-penasagra/acceso?destino=');
  });
});

describe('el inicio, el acceso y el alta de cuentas', () => {
  it('un destino cerrado no es un enlace; en pausa, sí', () => {
    const enlaces = (m: Modulos) => destinosCon(m).filter((d) => d.href).length;
    expect(enlaces(TODO_ABIERTO)).toBe(DESTINOS.length);
    expect(enlaces(con({ entrenamientos: 'pausa', pasaporte: 'pausa', articulos: 'pausa' }))).toBe(DESTINOS.length);
    const cerrados = destinosCon(TODO_CERRADO);
    expect(cerrados.map((d) => d.titulo)).toEqual(DESTINOS.map((d) => d.titulo));
    expect(cerrados.filter((d) => d.href).map((d) => d.modulo)).toEqual(cerrados.filter((d) => d.href).map(() => undefined));
    expect(ver(TODO_CERRADO, <InicioSinSesion />).split(TEXTOS.disponibleProximamente)).toHaveLength(1 + DESTINOS.filter((d) => d.modulo).length);
  });

  it('sin altas de cuentas, nadie las ofrece y la página lo explica', () => {
    const cerrado = con({ registro: 'cerrado' });
    const pantallas = [<InicioSinSesion key="i" />, <Acceso key="a" destino="/area-penasagra" sesion={{ autenticada: false }} />];
    for (const p of pantallas) {
      expect(ver(TODO_ABIERTO, p)).toContain('href="/area-penasagra/registro"');
      expect(ver(cerrado, p)).not.toContain('href="/area-penasagra/registro"');
    }
    const html = ver(cerrado, <Registro condicionesPendientes={false} />);
    expect(html).toContain(TEXTOS_MODULOS.registroCerrado);
    expect(html).toContain('href="/area-penasagra/acceso"');
    expect(html).not.toContain('<form');
    expect(ver(TODO_ABIERTO, <Registro condicionesPendientes={false} />)).toContain('<form');
  });

  const YO: CuentaYo = {
    id: 1,
    nombre: 'Ana',
    apellidos: 'Prueba',
    correo: 'ana@example.test',
    verificada: true,
    perfil: { nombre: 'Ana', apellidos: 'Prueba', telefono: '', talla_camiseta: null, talla_sudadera: null, acepta_comunicaciones: false, acepta_comunicaciones_en: null, visible_en_listados: false, visible_en_listados_en: null, version: 1 },
    membresia: { estado: 'sin_membresia', numero: null, plan: null, renovacion: null, vigente_hasta: null, caducada_en: null, pago_abierto_id: null },
    renovacion: null,
    pasaporte: { abierto: true, por_responder: 1 },
    organizador: false,
    tiene_pedidos: true,
    puede: { editar_perfil: true, cambiar_password: true },
  };

  it('con el catálogo cerrado, quien pidió algo encuentra «Mis pedidos» (FR-024)', () => {
    const enlace = 'href="/area-penasagra/pedidos"';
    const cerrado = con({ articulos: 'cerrado' });
    expect(ver(cerrado, <InicioConSesion yo={YO} />)).toContain(enlace);
    expect(ver(cerrado, <InicioConSesion yo={{ ...YO, tiene_pedidos: false }} />)).not.toContain(enlace);
    expect(ver(TODO_ABIERTO, <InicioConSesion yo={YO} />)).not.toContain(enlace);
  });

  it('no pide una respuesta del Pasaporte que ahora no se puede enviar', () => {
    const ancla = 'href="/area-penasagra/pasaporte#solicitudes"';
    expect(ver(TODO_ABIERTO, <InicioConSesion yo={YO} />)).toContain(ancla);
    for (const estado of ['pausa', 'cerrado'] as const) expect(ver(con({ pasaporte: estado }), <InicioConSesion yo={YO} />)).not.toContain(ancla);
  });
});

const QUEDADA: Quedada = {
  id: 7,
  titulo: 'Subida de prueba',
  inicio: '2027-07-10T07:00:00.000Z',
  punto_encuentro: 'Plaza de prueba',
  distancia_km: 12.5,
  desnivel_m: 850,
  dificultad: 'media',
  inscritos: 7,
  aforo: 12,
  situacion: 'abierta',
  apuntado: false,
  organizo: true,
  descripcion: 'Salida de prueba',
  limite_inscripcion: '2027-07-09T18:00:00.000Z',
  responsable: 'Persona de Prueba',
  recorrido: 'Por la senda de prueba',
  ritmo: 'Tranquilo',
  recomendaciones: 'Lleva agua',
  audiencia: 'socios',
  motivo_cancelacion: null,
  motivo_no: null,
  puede_apuntarse: true,
  puede_cancelar: false,
  ve_inscritos: true,
  gpx: null,
  ruta: null,
  editable: true,
  version: 3,
};
const RUTA: Ruta = {
  id: 5,
  titulo: 'Ruta de prueba',
  punto_salida: 'Plaza de prueba',
  distancia_km: 12.4,
  desnivel_m: 640,
  dificultad: 'media',
  estado: 'publicada',
  tiene_track: false,
  descripcion: 'Por la senda de prueba',
  wikiloc_url: '',
  gpx: null,
  perfil: null,
  quedadas: [],
  total_quedadas: 0,
  autor: 'Ana V.',
  editable: true,
  organizador: true,
  version: 2,
};
const verQuedada = (q: Partial<Quedada> = {}) => <CuerpoFicha id="7" resultado={{ tipo: 'ok', datos: { ...QUEDADA, ...q } }} />;
const verRuta = (r: Partial<Ruta> = {}) => <CuerpoRuta id="5" resultado={{ tipo: 'ok', datos: { ...RUTA, ...r } }} />;
const boton = (html: string, texto: string) => new RegExp(`<(button|a)[^>]*>(?:<svg.*?</svg>)?\\s*${texto}`).test(html);

describe('Entrenamientos en pausa: se consulta y se sale, nada nuevo', () => {
  it('la agenda y la biblioteca, sin «crear»', () => {
    const agenda = <CuerpoAgenda pasadas={false} resultado={{ tipo: 'ok', datos: { elementos: [QUEDADA], total: 1, limite: 25, desplazamiento: 0, socio: true, organizador: true } }} />;
    const biblioteca = <CuerpoBiblioteca filtros={SIN_FILTROS} resultado={{ tipo: 'ok', datos: { elementos: [RUTA], total: 1, limite: 24, desplazamiento: 0, organizador: true } }} />;
    for (const [pantalla, crear, dato] of [[agenda, 'entrenamientos/nueva"', 'Subida de prueba'], [biblioteca, 'rutas/nueva"', 'Ruta de prueba']] as const) {
      const [abierto, pausa] = abiertoYPausa('entrenamientos', pantalla);
      expect(abierto).toContain(crear);
      expect(pausa).not.toContain(crear);
      expect(pausa).toContain(dato);
    }
  });

  it('la quedada: sin apuntarse ni editar; cancelar la plaza o la quedada, siempre', () => {
    const [abierto, pausa] = abiertoYPausa('entrenamientos', verQuedada());
    expect([boton(abierto, T.meApunto), boton(pausa, T.meApunto)]).toEqual([true, false]);
    expect([abierto.includes('/7/editar"'), pausa.includes('/7/editar"')]).toEqual([true, false]);
    expect([boton(abierto, 'Cancelar la quedada'), boton(pausa, 'Cancelar la quedada')]).toEqual([true, true]);
    const apuntado = verQuedada({ apuntado: true, puede_apuntarse: false, puede_cancelar: true, editable: false });
    for (const html of abiertoYPausa('entrenamientos', apuntado)) expect(boton(html, 'Cancelar mi plaza')).toBe(true);
  });

  it('la ruta: sin editar, usarla ni volver a publicarla; retirarla, sí', () => {
    const [abierto, pausa] = abiertoYPausa('entrenamientos', verRuta());
    expect([abierto.includes('/5/editar"'), pausa.includes('/5/editar"')]).toEqual([true, false]);
    expect([abierto.includes('nueva?ruta=5'), pausa.includes('nueva?ruta=5')]).toEqual([true, false]);
    expect([boton(abierto, 'Retirar'), boton(pausa, 'Retirar')]).toEqual([true, true]);
    const [retirada, retiradaEnPausa] = abiertoYPausa('entrenamientos', verRuta({ estado: 'retirada' }));
    expect([boton(retirada, 'Volver a publicar'), boton(retiradaEnPausa, 'Volver a publicar')]).toEqual([true, false]);
  });
});

describe('Pasaporte y artículos en pausa', () => {
  const VACIO: Historial = { resumen: { ediciones: 0, pruebas: 0, km: null, sin_km: 0, desnivel: null, sin_desnivel: 0 }, participaciones: [], en_pausa: [], marcas: [] };
  const SOLICITUD: Solicitud = { id: 7, anio: 2026, prueba: 'Trail de prueba', dorsal: '101', comentario: '', estado: 'requiere_informacion', en_revision: false, motivo: '¿Con qué club?', aclaraciones: [], creado_en: '2026-12-20T10:00:00Z', resuelta_en: null, version: 1 };

  it('sin pedir participaciones ni responder', () => {
    const [abierto, pausa] = abiertoYPausa('pasaporte', <PasaporteAbierto historial={VACIO} solicitudes={[SOLICITUD]} puedeSolicitar />);
    expect([abierto.includes('pasaporte/vincular"'), pausa.includes('pasaporte/vincular"')]).toEqual([true, false]);
    expect([abierto.includes('<textarea'), pausa.includes('<textarea')]).toEqual([true, false]);
    expect(pausa).toContain('¿Con qué club?');
    const rechazada = <SolicitudesVinculo solicitudes={[{ ...SOLICITUD, estado: 'rechazada', resuelta_en: '2026-12-21T10:00:00Z' }]} puedeSolicitar />;
    const [antes, ahora] = abiertoYPausa('pasaporte', rechazada);
    expect([antes.includes('pasaporte/vincular'), ahora.includes('pasaporte/vincular')]).toEqual([true, false]);
  });

  it('la ficha del artículo, sin «pedir»; con el catálogo cerrado no hay pestañas', () => {
    const CAMPANA = { titulo: 'Campaña de prueba', fin: '2027-03-31T21:59:00.000Z', recogida: 'Local de prueba', recogida_fechas: 'Fechas de prueba', condiciones: 'Condiciones de prueba', condiciones_version: 2 };
    const ARTICULO: Articulo = { id: 3, nombre: 'Artículo de prueba', foto: '/media/a.jpg', modalidad: 'gratis', precio_centimos: 0, pedido: null, descripcion: 'Descripción de prueba', variantes: [], version: 5, pagos_disponibles: true, campana: CAMPANA };
    const [abierto, pausa] = abiertoYPausa('articulos', <CuerpoArticulo id="3" resultado={{ tipo: 'ok', datos: ARTICULO }} />);
    expect([abierto.includes('<form'), pausa.includes('<form')]).toEqual([true, false]);
    expect(pausa).toContain('Descripción de prueba');
    expect(ver(con({ articulos: 'pausa' }), <PestanasArticulos actual="pedidos" />)).toContain('aria-current="page"');
    expect(ver(con({ articulos: 'cerrado' }), <PestanasArticulos actual="pedidos" />)).toBe('');
  });
});

describe('lo que cambia con la página abierta', () => {
  it('reconoce el rechazo del servidor por el módulo y no lo confunde con «solo socios»', () => {
    expect(['Los artículos exclusivos están en pausa: por ahora no se pueden hacer pedidos.', 'El Pasaporte estará disponible próximamente.', 'Los entrenamientos estarán disponibles próximamente.'].every(esDeModulo)).toBe(true);
    expect([undefined, '', 'La biblioteca es para los socios.', 'Confirma tu correo para continuar.'].some(esDeModulo)).toBe(false);
    const cerrado = 'Los entrenamientos estarán disponibles próximamente.';
    for (const html of [pintar(<SoloSocios motivo={cerrado} />), pintar(<ArticulosSoloSocios motivo={cerrado} />)]) {
      expect(html).toContain(cerrado);
      expect(html).not.toContain('/membresia');
    }
  });

  it('un estado que no se entiende cuenta como cerrado', () => {
    expect(modulosDesde({ registro: 'abierto', articulos: 'pausa', cuota: 'otro', extra: 'abierto' })).toEqual({ ...TODO_CERRADO, registro: 'abierto', articulos: 'pausa' });
    for (const nada of [null, undefined, 'abierto', 3, []]) expect(modulosDesde(nada)).toEqual(TODO_CERRADO);
  });
});
