/** Biblioteca de rutas del Área Peñasagra (feature 021): área y panel, sin red. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup as pintar } from 'react-dom/server';
import { clavePantalla, conQuedada, conRuta } from '@/area/Area';
import FiltrosRutas from '@/area/componentes/FiltrosRutas';
import FormularioQuedada from '@/area/componentes/FormularioQuedada';
import FormularioRuta from '@/area/componentes/FormularioRuta';
import PerfilAltitud, { trazos } from '@/area/componentes/PerfilAltitud';
import { ConfirmarSustituir, ListaElegible } from '@/area/componentes/SelectorRuta';
import { destinoSeguro, rutaAcceso } from '@/area/lib/destino';
import { campoDeQuedada, cuerpoQuedada, datosDe, quedadaVacia, type Agenda, type DatosQuedada, type Quedada } from '@/area/lib/quedadas';
import {
  aplicarRuta,
  avisoDelTrack,
  campoDeRuta,
  comparar,
  conElTrack,
  consultaRutas,
  cuerpoRuta,
  datosDeRuta,
  filtrosDeUrl,
  RUTA_VACIA,
  rutaDeLaUrl,
  SIN_FILTROS,
  sustituye,
  textoCuantas,
  textoMasQuedadas,
  textoPerfil,
  TEXTOS_RUTAS as T,
  urlBiblioteca,
  validarRuta,
  type Analisis,
  type Biblioteca,
  type DatosRuta,
  type FiltrosRutas as Filtros,
  type Perfil,
  type Ruta,
  type RutaFila,
} from '@/area/lib/rutas';
import { cargarEditor } from '@/area/pantallas/EditorQuedada';
import { CuerpoEditorRuta, RutaGuardada, type DatosEditorRuta } from '@/area/pantallas/EditorRuta';
import { CuerpoFicha } from '@/area/pantallas/FichaQuedada';
import { CuerpoRuta, TuRuta } from '@/area/pantallas/FichaRuta';
import { CuerpoAgenda } from '@/area/pantallas/Quedadas';
import { CuerpoBiblioteca } from '@/area/pantallas/Rutas';
import AreaAdmin from '@/components/admin/area/AreaAdmin';
import { DatosQuedadaPanel } from '@/components/admin/area/FichaQuedada';
import { EstadoRutaPanel, QuedadasDeLaRuta } from '@/components/admin/area/FichaRuta';
import type { QuedadaPanel } from '@/components/admin/area/lib/quedadas';
import { filtrosRutasDeUrl, urlDeRutas, type RutaPanel } from '@/components/admin/area/lib/rutas';
import { SinRutas, TablaRutas } from '@/components/admin/area/Rutas';

const nada = () => {};
const nunca = () => new Promise<never>(nada);
const texto = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/&nbsp;| /g, ' ').replace(/\s+/g, ' ');

const PERFIL: Perfil = { minima: 200, maxima: 850, puntos: [[0, 200], [6.2, 850], [12.4, 200]] };
const FILA: RutaFila = { id: 5, titulo: 'Ruta de prueba', punto_salida: 'Plaza de prueba', distancia_km: 12.4, desnivel_m: 640, dificultad: 'media', estado: 'publicada', tiene_track: true };
const RUTA: Ruta = {
  ...FILA,
  descripcion: 'Por la senda de prueba\ny vuelta por la pista',
  wikiloc_url: 'https://es.wikiloc.com/rutas-senderismo/prueba-1',
  gpx: { id: 31, nombre: 'ruta.gpx', tamano: 120_400 },
  perfil: PERFIL,
  quedadas: [{ id: 7, titulo: 'Subida de prueba', inicio: '2027-07-10T07:00:00.000Z', punto_encuentro: 'Plaza de prueba' }],
  total_quedadas: 1,
  autor: 'Ana V.',
  editable: false,
  organizador: false,
  version: null,
};
const SUYA: Partial<Ruta> = { editable: true, organizador: true, version: 2 };
const ANALISIS: Analisis = { distancia_km: 12.4, desnivel_m: 640, perfil: PERFIL };
const ESCRITA: DatosRuta = datosDeRuta(RUTA);

const pagina = (elementos: RutaFila[], resto: Partial<Biblioteca> = {}): Biblioteca => ({ elementos, total: elementos.length, limite: 24, desplazamiento: 0, organizador: false, ...resto });
const verBiblioteca = (datos: Biblioteca, filtros: Partial<Filtros> = {}) => pintar(<CuerpoBiblioteca resultado={{ tipo: 'ok', datos }} filtros={{ ...SIN_FILTROS, ...filtros }} />);
const verRuta = (cambios: Partial<Ruta> = {}, aviso = '') => pintar(<CuerpoRuta id="5" aviso={aviso} resultado={{ tipo: 'ok', datos: { ...RUTA, ...cambios } }} />);
const verFormulario = (props: Partial<Parameters<typeof FormularioRuta>[0]> = {}) => pintar(<FormularioRuta inicial={ESCRITA} nueva volver="/volver" onGuardar={nunca} onSubir={nunca} {...props} />);

describe('direcciones (R10, R13)', () => {
  it.each([
    ['/area-penasagra/entrenamientos/rutas/nueva', { id: null, editar: true }],
    ['/area-penasagra/entrenamientos/rutas/5', { id: '5', editar: false }],
    ['/area-penasagra/entrenamientos/rutas/5/', { id: '5', editar: false }],
    ['/area-penasagra/entrenamientos/rutas/1234567890/editar', { id: '1234567890', editar: true }],
  ])('%s abre su pantalla', (ruta, esperado) => {
    expect(conRuta(ruta)).toEqual(esperado);
    expect(conQuedada(ruta)).toBeNull();
  });

  it.each(['/area-penasagra/entrenamientos/rutas', '/area-penasagra/entrenamientos/rutas/0', '/area-penasagra/entrenamientos/rutas/05', '/area-penasagra/entrenamientos/rutas/nueva/editar', '/area-penasagra/entrenamientos/rutas/5/otra', '/area-penasagra/entrenamientos/rutas/12345678901', '/area-penasagra/rutas/5'])('%s no es una ruta', (ruta) => expect(conRuta(ruta)).toBeNull());

  it('la biblioteca es una pantalla fija', () => expect(clavePantalla('/area-penasagra/entrenamientos/rutas')).toBe('entrenamientos/rutas'));

  it('tras entrar se vuelve a la ruta y a la biblioteca filtrada', () => {
    const base = '/area-penasagra/entrenamientos/rutas';
    for (const ruta of [base, `${base}/5`, `${base}/nueva`, `${base}?dificultad=alta`, `${base}?distancia=mas-20`, `${base}?dificultad=baja&distancia=hasta-10`]) expect(destinoSeguro(ruta)).toBe(ruta);
    expect(rutaAcceso(`${base}?dificultad=alta`)).toBe(`/area-penasagra/acceso?destino=${encodeURIComponent(`${base}?dificultad=alta`)}`);
  });

  it('con cualquier otro valor en la consulta, no', () => {
    const base = '/area-penasagra/entrenamientos/rutas';
    for (const consulta of ['?', '?dificultad=', '?dificultad=extrema', '?distancia=5', '?dificultad=alta&otra=1', '?otra=1&dificultad=alta', '?dificultad=alta#x', '?distancia=mas-20&dificultad=alta', '?dificultad=alta&dificultad=baja', '?dificultad=alta//web.com']) expect(destinoSeguro(base + consulta)).toBe('/area-penasagra');
  });

  it('todas las direcciones que escribe el filtro, sin «Mis rutas», sirven para volver', () => {
    for (const dificultad of ['', 'baja', 'media', 'alta'] as const) for (const distancia of ['', 'hasta-10', '10-20', 'mas-20'] as const) {
      const url = urlBiblioteca({ dificultad, distancia, mias: false });
      expect(destinoSeguro(url)).toBe(url);
    }
  });
});

describe('US2 · filtros en la dirección (FR-004)', () => {
  it('van y vuelven', () => {
    const f: Filtros = { dificultad: 'media', distancia: '10-20', mias: true };
    expect(urlBiblioteca(f)).toBe('/area-penasagra/entrenamientos/rutas?ver=mias&dificultad=media&distancia=10-20');
    expect(filtrosDeUrl('?ver=mias&dificultad=media&distancia=10-20')).toEqual(f);
    expect(urlBiblioteca(SIN_FILTROS)).toBe('/area-penasagra/entrenamientos/rutas');
  });

  it('lo que no se reconoce no filtra', () => expect(filtrosDeUrl('?ver=todas&dificultad=toString&distancia=constructor')).toEqual(SIN_FILTROS));

  it('la consulta a la API lleva solo lo elegido', () => {
    expect(consultaRutas(SIN_FILTROS, 24, 0)).toBe('limite=24&desplazamiento=0');
    expect(consultaRutas({ dificultad: 'alta', distancia: 'mas-20', mias: true }, 10, 20)).toBe('limite=10&desplazamiento=20&mias=true&dificultad=alta&distancia=mas-20');
  });

  it('se pueden quitar solo si hay alguno', () => {
    expect(pintar(<FiltrosRutas id="x" filtros={SIN_FILTROS} />)).not.toContain(T.quitarFiltros);
    const html = pintar(<FiltrosRutas id="x" filtros={{ ...SIN_FILTROS, distancia: '10-20' }} />);
    expect(html).toContain(T.quitarFiltros);
    expect(html).toContain('<option value="10-20" selected="">De 10 a 20 km</option>');
    expect(html).toContain('for="x-dificultad"');
  });
});

describe('US2 · biblioteca (FR-002, FR-003, FR-005)', () => {
  it('cada ruta con lo que hace falta para elegirla', () => {
    const html = verBiblioteca(pagina([FILA, { ...FILA, id: 6, titulo: 'Otra', tiene_track: false }]));
    const t = texto(html);
    for (const dato of ['Ruta de prueba', 'Plaza de prueba', '12,4 km · 640 m de desnivel', 'Dificultad media', T.conTrack, '2 rutas']) expect(t).toContain(dato);
    expect(html).toContain('href="/area-penasagra/entrenamientos/rutas/5"');
    expect(html.split(T.conTrack)).toHaveLength(2);
    expect(T.descripcion).toContain('aproximados');
  });

  it('un socio no ve ni «Mis rutas» ni «Crear ruta»', () => {
    const html = verBiblioteca(pagina([FILA]));
    expect(html).not.toContain(T.misRutas);
    expect(html).not.toContain(T.crear);
  });

  it('quien organiza ve las suyas, con las retiradas marcadas', () => {
    const html = verBiblioteca(pagina([{ ...FILA, estado: 'retirada' }], { organizador: true }), { mias: true });
    expect(html).toContain('href="/area-penasagra/entrenamientos/rutas/nueva"');
    expect(html).toMatch(/id="rutas-mias"[^>]*checked=""/);
    expect(html).toContain(`<li class="area-etiqueta-estado">${T.retirada}</li>`);
  });

  it('vacía, y vacía con filtro: no es lo mismo', () => {
    const vacia = verBiblioteca(pagina([]));
    expect(vacia).toContain(T.sinRutas);
    expect(vacia).not.toContain('rutas-dificultad');
    const filtrada = verBiblioteca(pagina([]), { dificultad: 'alta' });
    expect(filtrada).toContain(T.sinCoincidencias);
    expect(filtrada).toContain(T.quitarFiltros);
    expect(verBiblioteca(pagina([], { organizador: true }), { mias: true })).toContain(T.sinMias);
    // Quien organiza puede tener retiradas aunque no haya ninguna publicada.
    expect(verBiblioteca(pagina([], { organizador: true }))).toContain('rutas-mias');
  });

  it('sin cuota ni designación explica por qué y cómo, sin decir qué hay', () => {
    const html = pintar(<CuerpoBiblioteca resultado={{ tipo: 'denegado', mensaje: 'x' }} filtros={SIN_FILTROS} organizador={false} />);
    expect(html).toContain(T.soloSocios);
    expect(html).toContain('href="/area-penasagra/membresia"');
    expect(html).not.toContain('rutas-dificultad');
  });

  it('mientras llega otra respuesta los filtros no se mueven de su sitio', () => {
    expect(pintar(<CuerpoBiblioteca resultado={null} filtros={SIN_FILTROS} />)).not.toContain('rutas-dificultad');
    const html = pintar(<CuerpoBiblioteca resultado={null} filtros={SIN_FILTROS} organizador={false} />);
    expect(html).toContain('rutas-dificultad');
    expect(html).toContain(T.cargando);
  });

  it('el fallo de red se puede reintentar y la sesión caducada vuelve aquí con sus filtros', () => {
    expect(pintar(<CuerpoBiblioteca resultado={{ tipo: 'red', mensaje: '' }} filtros={SIN_FILTROS} onReintentar={nada} />)).toContain('Reintentar');
    const html = pintar(<CuerpoBiblioteca resultado={{ tipo: 'sin_sesion', mensaje: '' }} filtros={{ ...SIN_FILTROS, dificultad: 'alta' }} />);
    expect(html).toContain(encodeURIComponent('/area-penasagra/entrenamientos/rutas?dificultad=alta'));
  });

  it('por páginas', () => {
    expect(verBiblioteca(pagina([FILA]))).not.toContain(T.siguientes);
    const html = verBiblioteca(pagina([FILA], { total: 30 }));
    expect(html).toContain(T.siguientes);
    expect(html).toMatch(/disabled=""[^>]*>.*?Anteriores/s);
    expect(textoCuantas(1)).toBe('1 ruta');
  });

  it('la agenda lleva a la biblioteca a quien puede consultarla (FR-001)', () => {
    const agenda: Agenda = { elementos: [], total: 0, limite: 25, desplazamiento: 0, socio: true, organizador: false };
    const ver = (cambios: Partial<Agenda>) => pintar(<CuerpoAgenda resultado={{ tipo: 'ok', datos: { ...agenda, ...cambios } }} pasadas={false} />);
    expect(ver({})).toContain('href="/area-penasagra/entrenamientos/rutas"');
    expect(ver({ socio: false, organizador: true })).toContain('href="/area-penasagra/entrenamientos/rutas"');
    expect(ver({ socio: false })).not.toContain('entrenamientos/rutas');
  });
});

describe('US2 y US4 · ficha (FR-006, FR-007, FR-012, FR-029)', () => {
  it('todos los datos, con la distancia y el desnivel como aproximados', () => {
    const t = texto(verRuta());
    for (const dato of ['Por la senda de prueba', 'Plaza de prueba', 'Distancia aproximada 12,4 km', 'Desnivel positivo aproximado 640 m', 'Media', 'La propuso Ana V.', 'ruta.gpx', 'Descargar GPX', T.perfil]) expect(t).toContain(dato);
  });

  it('Wikiloc se abre aparte y no sabe de dónde viene la visita', () => {
    const html = verRuta();
    expect(html).toContain('href="https://es.wikiloc.com/rutas-senderismo/prueba-1" target="_blank" rel="noopener noreferrer"');
    expect(html).toContain(T.otraPestana);
    expect(html).not.toContain('<iframe');
    expect(verRuta({ wikiloc_url: null })).not.toContain('wikiloc');
  });

  it('sin track ni perfil lo dice y no deja huecos', () => {
    const html = verRuta({ gpx: null, perfil: null });
    expect(html).toContain(T.sinTrack);
    expect(html).not.toContain('Descargar GPX');
    expect(html).not.toContain(T.perfil);
  });

  it('las próximas quedadas, y cuántas no salen', () => {
    expect(verRuta()).toContain('href="/area-penasagra/entrenamientos/7"');
    expect(verRuta()).toContain('sábado, 10 de julio de 2027, a las 9:00');
    expect(verRuta({ total_quedadas: 4 })).toContain('Y 3 más en la agenda de quedadas.');
    expect(verRuta({ quedadas: [], total_quedadas: 0 })).toContain(T.sinQuedadas);
    expect(textoMasQuedadas({ quedadas: [1], total_quedadas: 1 })).toBe('');
  });

  it('solo quien organiza puede partir de ella, y solo si está publicada', () => {
    const enlace = 'href="/area-penasagra/entrenamientos/nueva?ruta=5"';
    expect(verRuta()).not.toContain(enlace);
    expect(verRuta({ organizador: true })).toContain(enlace);
    expect(verRuta({ ...SUYA, estado: 'retirada' })).not.toContain(enlace);
  });

  it('la que no existe y la retirada de otra persona responden igual', () => {
    const html = pintar(<CuerpoRuta id="5" resultado={{ tipo: 'no_disponible' }} />);
    expect(html).toContain(T.noExiste);
    expect(pintar(<CuerpoRuta id="5" resultado={{ tipo: 'denegado', mensaje: 'x' }} />)).toContain(T.soloSocios);
    expect(pintar(<CuerpoRuta id="5" resultado={null} />)).toContain(T.cargandoFicha);
    expect(pintar(<CuerpoRuta id="5" resultado={{ tipo: 'red', mensaje: '' }} onReintentar={nada} />)).toContain('Reintentar');
    expect(pintar(<CuerpoRuta id="5" resultado={{ tipo: 'sin_sesion', mensaje: '' }} />)).toContain(encodeURIComponent('/area-penasagra/entrenamientos/rutas/5'));
  });
});

describe('US5 · la gestiona su autor (FR-021, FR-022)', () => {
  it('nadie más ve cómo hacerlo', () => {
    expect(verRuta({ organizador: true })).not.toContain(T.editar);
    const html = verRuta(SUYA);
    expect(html).toContain('href="/area-penasagra/entrenamientos/rutas/5/editar"');
    expect(html).toContain(T.retirar);
  });

  it('retirarla se confirma y dice que las quedadas no cambian', () => {
    const html = pintar(<TuRuta ruta={{ ...RUTA, ...SUYA }} confirmando />);
    expect(html).toContain('role="dialog"');
    expect(html).toContain('Las quedadas que ya la usan no cambian.');
  });

  it('retirada se explica y se vuelve a publicar', () => {
    const html = verRuta({ ...SUYA, estado: 'retirada' }, T.yaRetirada);
    expect(html).toContain(T.estaRetirada);
    expect(html).toContain(T.volverAPublicar);
    expect(html).toContain(T.yaRetirada);
    expect(html).not.toContain(`> ${T.retirar}<`);
  });

  it('con datos antiguos ofrece recargar', () => {
    const html = pintar(<TuRuta ruta={{ ...RUTA, ...SUYA }} fallo={{ mensaje: 'Esta ruta ya está retirada.', recargar: true }} />);
    expect(html).toContain('role="alert"');
    expect(html).toContain('Recargar');
  });
});

describe('US1 · formulario (FR-008 a FR-012)', () => {
  it('pide lo obligatorio y nada más', () => {
    expect(Object.keys(validarRuta(RUTA_VACIA)).sort()).toEqual(['descripcion', 'desnivel_m', 'dificultad', 'distancia_km', 'punto_salida', 'titulo']);
    expect(validarRuta(ESCRITA)).toEqual({});
    expect(validarRuta({ ...ESCRITA, gpx: null, wikiloc_url: '' })).toEqual({});
  });

  it.each([
    ['titulo', 'ab', 'abc'],
    ['titulo', 'x'.repeat(121), 'x'.repeat(120)],
    ['punto_salida', 'x'.repeat(201), 'x'.repeat(200)],
    ['descripcion', 'x'.repeat(1001), 'x'.repeat(1000)],
    ['distancia_km', '0', '0,01'],
    ['distancia_km', '300,01', '300'],
    ['distancia_km', '12,345', '12,34'],
    ['desnivel_m', '20001', '20000'],
    ['desnivel_m', '-1', '0'],
  ] as const)('el límite de %s', (campo, mal, bien) => {
    expect(validarRuta({ ...ESCRITA, [campo]: mal })[campo]).toBeTruthy();
    expect(validarRuta({ ...ESCRITA, [campo]: bien })).toEqual({});
  });

  it('el enlace solo puede ser de Wikiloc, por https', () => {
    for (const url of ['https://wikiloc.com/x', 'https://www.wikiloc.com/a?b=1', 'https://es.wikiloc.com', ' https://es.wikiloc.com/x ']) expect(validarRuta({ ...ESCRITA, wikiloc_url: url })).toEqual({});
    for (const url of ['http://wikiloc.com/x', 'wikiloc.com/x', 'https://wikiloc.com.otra.com/x', 'https://otrawikiloc.com/x', 'https://a@wikiloc.com/x', 'https://wikiloc.com:444/x', 'https://otra.com/wikiloc.com', 'https://wikiloc.com\\@otra.com', 'javascript:alert(1)//wikiloc.com', `https://wikiloc.com/${'x'.repeat(300)}`]) expect(validarRuta({ ...ESCRITA, wikiloc_url: url }).wikiloc_url, url).toBe(T.wikilocNoValido);
  });

  it('se envía limpio y completo', () => {
    expect(cuerpoRuta({ ...ESCRITA, titulo: '  Ruta ', desnivel_m: '1.700', wikiloc_url: ' ' })).toEqual({ titulo: 'Ruta', descripcion: RUTA.descripcion, punto_salida: 'Plaza de prueba', distancia_km: 12.4, desnivel_m: 1700, dificultad: 'media', wikiloc_url: null, gpx_id: 31 });
  });

  it('cada error del servidor va a su campo', () => {
    for (const [mensaje, campo] of [['Revisa el campo «título».', 'titulo'], ['Revisa el campo «punto de salida».', 'punto_salida'], ['Revisa el campo «descripción del recorrido».', 'descripcion'], ['Revisa el campo «track GPX»: ya no está disponible.', 'gpx'], ['Revisa el campo «enlace a Wikiloc».', 'wikiloc_url'], ['Otra cosa', null]] as const) expect(campoDeRuta(mensaje)).toBe(campo);
  });

  it('avisa de quién descargará el track, del domicilio y de la fecha (FR-011)', () => {
    for (const trozo of ['Lo descargarán los socios', 'quienes organizan', 'en una quedada abierta', 'domicilio', 'con la fecha y la hora', '10 MB']) expect(T.trackAyuda).toContain(trozo);
    expect(verFormulario()).toContain(T.trackAyuda);
  });

  it('el error sale junto a su campo y no se pierde lo escrito', () => {
    const html = verFormulario({ errores: { wikiloc_url: T.wikilocNoValido }, fallo: { mensaje: 'No se ha podido guardar.' } });
    expect(html).toContain('id="ruta-wikiloc_url-error"');
    expect(html).toMatch(/id="ruta-wikiloc_url" aria-invalid="true"/);
    expect(html).toContain('value="Ruta de prueba"');
    expect(html).toContain('role="alert"');
  });

  it('el track va antes que los datos que propone', () => {
    const html = verFormulario();
    expect(html.indexOf('id="ruta-gpx"')).toBeLessThan(html.indexOf('id="ruta-distancia_km"'));
  });
});

describe('US1 y US5 · editor', () => {
  const editor = (id: string | null, datos: DatosEditorRuta) => pintar(<CuerpoEditorRuta id={id} resultado={{ tipo: 'ok', datos }} />);

  it('sin designación explica quién las crea', () => {
    const html = editor(null, { ruta: null, organizador: false });
    expect(html).toContain(T.noOrganizas);
    expect(html).toContain('href="/contacto"');
    expect(html).not.toContain('<form');
  });

  it('crea o edita, y la de otra persona no', () => {
    expect(editor(null, { ruta: null, organizador: true })).toContain(T.publicar);
    const html = editor('5', { ruta: { ...RUTA, ...SUYA }, organizador: true });
    expect(html).toContain('Guardar los cambios');
    expect(html).toContain('value="12,4"');
    expect(editor('5', { ruta: { ...RUTA, organizador: true }, organizador: true })).toContain(T.noEsTuya);
    expect(pintar(<CuerpoEditorRuta id="5" resultado={{ tipo: 'no_disponible' }} />)).toContain(T.noExiste);
    expect(pintar(<CuerpoEditorRuta id="5" resultado={{ tipo: 'denegado', mensaje: 'x' }} />)).toContain(T.soloSocios);
  });

  it('guardada, dice por dónde seguir', () => {
    expect(pintar(<RutaGuardada ruta={RUTA} nueva />)).toContain('href="/area-penasagra/entrenamientos/rutas/nueva"');
    expect(pintar(<RutaGuardada ruta={RUTA} nueva={false} />)).toContain(T.guardadaTexto);
  });
});

describe('US6 · lo que propone el track (FR-024, FR-025)', () => {
  const vacias = { ...ESCRITA, distancia_km: '', desnivel_m: '' };

  it('rellena lo vacío y lo dice', () => {
    const d = conElTrack(vacias, ANALISIS);
    expect([d.distancia_km, d.desnivel_m]).toEqual(['12,4', '640']);
    expect(avisoDelTrack(d, ANALISIS)).toBe('La distancia y el desnivel salen del track: corrige lo que haga falta.');
  });

  it('conserva lo escrito y ofrece lo del track', () => {
    const d = conElTrack({ ...vacias, distancia_km: '13' }, ANALISIS);
    expect([d.distancia_km, d.desnivel_m]).toEqual(['13', '640']);
    expect(comparar(d, ANALISIS)).toEqual({ iguales: ['desnivel_m'], distintas: ['distancia_km'] });
    expect(avisoDelTrack(d, ANALISIS)).toBe('Según el track: 12,4 km y 640 m de desnivel.');
    expect(conElTrack(d, ANALISIS, true).distancia_km).toBe('12,4');
    const html = verFormulario({ inicial: d, analisis: ANALISIS });
    expect(html).toContain(T.usarDelTrack);
    expect(verFormulario({ analisis: ANALISIS })).not.toContain(T.usarDelTrack);
  });

  it('lo mismo escrito de otra forma no es distinto', () => expect(comparar({ ...ESCRITA, distancia_km: '12.40' }, ANALISIS).distintas).toEqual([]));

  it('sin altitud solo propone la distancia; sin nada, lo dice', () => {
    const solo: Analisis = { distancia_km: 12.4, desnivel_m: null, perfil: null };
    const d = conElTrack(vacias, solo);
    expect([d.distancia_km, d.desnivel_m]).toEqual(['12,4', '']);
    expect(avisoDelTrack(d, solo)).toBe('La distancia sale del track: corrige lo que haga falta. Con este track no se puede calcular el desnivel: escríbelo.');
    expect(conElTrack(vacias, null)).toEqual(vacias);
    expect(avisoDelTrack(vacias, null)).toBe('Con este track no se puede calcular la distancia y el desnivel: escríbelos.');
    expect(avisoDelTrack(vacias, undefined)).toBe('');
  });
});

describe('US6 · perfil (FR-026, FR-027)', () => {
  it('es una imagen con su resumen, que también se lee', () => {
    const html = pintar(<PerfilAltitud perfil={PERFIL} />);
    const resumen = textoPerfil(PERFIL);
    expect(resumen.replace(/ /g, ' ')).toBe('12,4 km, entre 200 m y 850 m de altitud.');
    expect(html).toContain(`role="img" aria-label="${T.perfil}: ${resumen}"`);
    expect(html).toContain(`<figcaption>${resumen}</figcaption>`);
    expect(html).not.toContain('style=');
  });

  it('mide lo mismo que propone el track', () => {
    const largo: Perfil = { ...PERFIL, puntos: [[0, 200], [11.12, 850]] };
    expect(textoPerfil(largo)).toMatch(/^11,1\s?km,/);
  });

  it('la cima queda arriba y el valle abajo, dentro del dibujo', () => {
    const { linea, relleno } = trazos(PERFIL);
    expect(linea).toBe('M0.0 152.0L300.0 8.0L600.0 152.0');
    expect(relleno).toBe(`${linea}V160H0.0Z`);
  });

  it('si los primeros puntos no tienen altitud, el relleno empieza donde la línea', () => {
    const { relleno } = trazos({ minima: 200, maxima: 850, puntos: [[1, 200], [5, 850], [10, 200]] });
    expect(relleno).toBe('M60.0 152.0L300.0 8.0L600.0 152.0V160H60.0Z');
  });

  it('llano y con dos puntos', () => {
    const llano: Perfil = { minima: 300, maxima: 300, puntos: [[0, 300], [4, 300]] };
    expect(trazos(llano).linea).toBe('M0.0 80.0L600.0 80.0');
    expect(textoPerfil(llano).replace(/ /g, ' ')).toBe('4 km a 300 m de altitud.');
    expect(pintar(<PerfilAltitud perfil={llano} />)).not.toContain('NaN');
  });
});

describe('US3 · una ruta en una quedada (FR-015 a FR-019)', () => {
  const VACIA = quedadaVacia('Persona de Prueba');
  const rutas = { listar: nunca, ver: nunca, copiarTrack: nunca };
  const verQuedada = (inicial: DatosQuedada, errores = {}) => pintar(<FormularioQuedada inicial={inicial} nueva volver="/volver" onGuardar={nunca} onSubir={nunca} rutas={rutas} errores={errores} />);

  it('rellena lo suyo y no toca lo demás', () => {
    expect(aplicarRuta(VACIA, RUTA)).toEqual({ ...VACIA, ruta: { id: 5, titulo: 'Ruta de prueba', disponible: true }, titulo: 'Ruta de prueba', punto_encuentro: 'Plaza de prueba', recorrido: RUTA.descripcion, distancia_km: '12,4', desnivel_m: '640', dificultad: 'media' });
  });

  it('el título y el punto de encuentro ya escritos se quedan (FR-016)', () => {
    const d = aplicarRuta({ ...VACIA, titulo: 'Mi salida', punto_encuentro: 'La gasolinera', ritmo: 'Suave' }, RUTA);
    expect([d.titulo, d.punto_encuentro, d.ritmo]).toEqual(['Mi salida', 'La gasolinera', 'Suave']);
  });

  it('pregunta solo si se va a perder algo distinto (FR-017)', () => {
    expect(sustituye(VACIA, RUTA)).toEqual([]);
    expect(sustituye({ ...VACIA, titulo: 'Mi salida', punto_encuentro: 'Otro' }, RUTA)).toEqual([]);
    expect(sustituye({ ...VACIA, recorrido: 'Otro', distancia_km: '9', desnivel_m: '1', dificultad: 'alta' }, RUTA)).toEqual(['el recorrido', 'la distancia', 'el desnivel', 'la dificultad']);
    expect(sustituye({ ...VACIA, recorrido: ` ${RUTA.descripcion} `, distancia_km: '12.4', desnivel_m: '640', dificultad: 'media' }, RUTA)).toEqual([]);
    const conTrack = { ...VACIA, gpx: { id: 1, nombre: 'a.gpx', tamano: 1 } };
    expect(sustituye(conTrack, RUTA)).toEqual(['el track']);
    expect(sustituye(conTrack, { ...RUTA, gpx: null })[0]).toContain('se quitará');
  });

  it('la pregunta dice qué se sustituye', () => {
    const html = pintar(<ConfirmarSustituir ruta={RUTA} cosas={['el recorrido', 'la distancia', 'el track']} />);
    expect(html).toContain('Al usar «Ruta de prueba» se sustituirán: el recorrido, la distancia y el track.');
    expect(html).toContain(T.volverALaLista);
  });

  it('se envía con la quedada, y quitar el enlace conserva los datos (FR-019)', () => {
    const d = aplicarRuta(VACIA, RUTA);
    expect(cuerpoQuedada(d).ruta_id).toBe(5);
    expect(cuerpoQuedada({ ...d, ruta: null })).toMatchObject({ ruta_id: null, recorrido: RUTA.descripcion, distancia_km: 12.4 });
    expect(campoDeQuedada('Revisa el campo «ruta de la biblioteca»: ya no está disponible. Elige otra o quítala.')).toBe('ruta');
  });

  it('el bloque va el primero y dice qué ruta hay', () => {
    const vacio = verQuedada(VACIA);
    expect(vacio).toContain(T.repites);
    expect(vacio.indexOf('id="quedada-ruta"')).toBeLessThan(vacio.indexOf('id="quedada-titulo"'));
    expect(vacio).not.toContain(T.quitarEnlace);
    const elegida = verQuedada(aplicarRuta(VACIA, RUTA));
    for (const trozo of ['Ruta: Ruta de prueba', T.cambiar, T.quitarEnlace]) expect(elegida).toContain(trozo);
    expect(verQuedada({ ...VACIA, ruta: { id: 5, titulo: 'Vieja', disponible: false } })).toContain(T.yaNoDisponible);
    expect(verQuedada(aplicarRuta(VACIA, RUTA), { ruta: 'Ya no está.' })).toContain('aria-describedby="quedada-ruta-error"');
  });

  it('la lista para elegir, con y sin rutas', () => {
    const html = pintar(<ListaElegible pagina={pagina([FILA], { total: 12, limite: 10 })} filtrada={false} />);
    expect(html).toContain('aria-label="Elegir «Ruta de prueba»"');
    expect(html).toContain(T.siguientes);
    expect(pintar(<ListaElegible pagina={pagina([])} filtrada={false} />)).toContain(T.sinRutasQueElegir);
    expect(pintar(<ListaElegible pagina={pagina([])} filtrada />)).toContain(T.sinCoincidencias);
  });

  it('desde la ficha de una ruta solo vale un identificador', () => {
    expect(rutaDeLaUrl('?ruta=5')).toBe(5);
    for (const consulta of ['', '?ruta=', '?ruta=0', '?ruta=05', '?ruta=-1', '?ruta=5e3', '?ruta=12345678901', '?ruta=abc']) expect(rutaDeLaUrl(consulta)).toBeNull();
  });
});

describe('US3 · organizar una quedada desde la ficha de una ruta', () => {
  const YO = { nombre: 'Persona', apellidos: 'de Prueba', organizador: true };
  const responder = (ruta: Response) => vi.stubGlobal('fetch', async (url: string) => (url.endsWith('/yo') ? Response.json(YO) : ruta));
  afterEach(() => vi.unstubAllGlobals());

  it('la ruta llega con el formulario: después pisaría lo escrito', async () => {
    responder(Response.json(RUTA));
    const r = await cargarEditor(null, 5);
    expect(r.tipo === 'ok' && r.datos.ruta).toEqual(RUTA);
    expect(r.tipo === 'ok' && r.datos.inicial.responsable).toBe('Persona de Prueba');
  });

  it('si ya no está, lo dice y el formulario se puede rellenar igual', async () => {
    responder(Response.json({ error: 'La ruta no existe.' }, { status: 404 }));
    const r = await cargarEditor(null, 5);
    expect(r.tipo === 'ok' && r.datos).toMatchObject({ organizador: true, falloRuta: 'Esta ruta no existe.' });
  });

  it('sin ruta en la dirección no pide ninguna', async () => {
    responder(Response.error());
    const r = await cargarEditor(null);
    expect(r.tipo === 'ok' && 'ruta' in r.datos).toBe(false);
  });
});

describe('US4 · la ficha de la quedada enlaza con su ruta (FR-028)', () => {
  const QUEDADA: Quedada = {
    id: 7, titulo: 'Subida de prueba', inicio: '2027-07-10T07:00:00.000Z', punto_encuentro: 'Plaza de prueba', distancia_km: 12.4, desnivel_m: 640, dificultad: 'media', inscritos: 0, aforo: null, situacion: 'abierta', apuntado: false, organizo: false,
    descripcion: '', limite_inscripcion: null, responsable: 'Persona de Prueba', recorrido: 'Senda', ritmo: 'Suave', recomendaciones: '', audiencia: 'socios', motivo_cancelacion: null, motivo_no: null, puede_apuntarse: true, puede_cancelar: false, ve_inscritos: false, gpx: null, ruta: null, editable: false, version: null,
  };
  const ver = (ruta: Quedada['ruta']) => pintar(<CuerpoFicha id="7" resultado={{ tipo: 'ok', datos: { ...QUEDADA, ruta } }} />);

  it('con enlace si está publicada, sin él si no y nada si no la hay', () => {
    expect(ver({ id: 5, titulo: 'Ruta de prueba', disponible: true })).toContain('href="/area-penasagra/entrenamientos/rutas/5"');
    const retirada = ver({ id: 5, titulo: 'Ruta de prueba', disponible: false });
    expect(retirada).toContain(T.retiradaDeLaBiblioteca);
    expect(retirada).not.toContain('entrenamientos/rutas/5');
    expect(ver(null)).not.toContain(`<dt>${T.ruta}</dt>`);
  });

  it('al editarla se conserva', () => expect(datosDe({ ...QUEDADA, ruta: { id: 5, titulo: 'Vieja', disponible: false } }).ruta).toEqual({ id: 5, titulo: 'Vieja', disponible: false }));

  it('en el panel, también la que ya no se edita', () => {
    const panel: QuedadaPanel = { ...QUEDADA, ruta: { id: 5, titulo: 'Ruta de prueba', disponible: false }, organizador: null, cancelada_en: null, version: 1, creado_en: QUEDADA.inicio, actualizado_en: QUEDADA.inicio };
    expect(pintar(<DatosQuedadaPanel q={panel} />)).toContain('href="/admin/area-penasagra/rutas/5"');
  });
});

describe('US5 · panel (FR-030)', () => {
  const ANA = { cuenta_id: 3, nombre: 'Ana Vega Prueba', vigente: true };
  const PANEL: RutaPanel = { ...FILA, descripcion: 'Senda', wikiloc_url: null, gpx: null, perfil: null, quedadas: RUTA.quedadas, total_quedadas: 2, autor: ANA, version: 1, creado_en: '2027-06-01T10:00:00.000Z', actualizado_en: '2027-06-01T10:00:00.000Z' };

  it('todas, con su autor completo y si sigue designado', () => {
    const t = texto(pintar(<TablaRutas filas={[{ ...FILA, autor: ANA }, { ...FILA, id: 6, estado: 'retirada', autor: { ...ANA, vigente: false } }, { ...FILA, id: 8, autor: null }]} />));
    for (const dato of ['Ana Vega Prueba', 'que ya no puede organizar', 'La administración', 'Publicada', 'Retirada', '12,4 km · 640 m de desnivel']) expect(t).toContain(dato);
  });

  it('los filtros viven en la dirección', () => {
    const f = filtrosRutasDeUrl('q=senda&estado=retiradas&dificultad=alta&distancia=mas-20&desplazamiento=25');
    expect(f).toEqual({ q: 'senda', estado: 'retiradas', dificultad: 'alta', distancia: 'mas-20', desplazamiento: 25 });
    expect(urlDeRutas(f)).toBe('/admin/area-penasagra/rutas?q=senda&estado=retiradas&dificultad=alta&distancia=mas-20&desplazamiento=25');
    expect(filtrosRutasDeUrl('estado=publicadas&dificultad=x&distancia=x&desplazamiento=-1')).toEqual({ q: '', estado: '', dificultad: '', distancia: '', desplazamiento: 0 });
  });

  it('sin rutas dice qué hacer', () => {
    const f = filtrosRutasDeUrl('');
    expect(pintar(<SinRutas f={f} />)).toContain('No hay ninguna ruta publicada.');
    expect(pintar(<SinRutas f={{ ...f, estado: 'todas' }} />)).toContain('No hay rutas que coincidan.');
  });

  it('se retira o se vuelve a publicar cualquiera', () => {
    expect(pintar(<EstadoRutaPanel r={PANEL} />)).toContain(T.retirar);
    expect(pintar(<EstadoRutaPanel r={PANEL} />)).toContain('href="/admin/area-penasagra/cuentas/3"');
    expect(pintar(<EstadoRutaPanel r={{ ...PANEL, estado: 'retirada', autor: null }} />)).toContain(T.volverAPublicar);
    expect(pintar(<QuedadasDeLaRuta r={PANEL} />)).toContain('href="/admin/area-penasagra/quedadas/7"');
  });

  it('en la vista de diseño no se consulta nada (constitución III)', () => {
    for (const ruta of ['rutas', 'rutas/nueva', 'rutas/5']) {
      const html = pintar(<AreaAdmin path={`/admin/area-penasagra/${ruta}`} previewOnly areaActiva onSinSesion={nada} />);
      expect(html).toContain('Vista de diseño');
      expect(html).not.toContain('Cargando');
    }
  });

  it('cada dirección, su pantalla', () => {
    const ver = (ruta: string) => pintar(<AreaAdmin path={`/admin/area-penasagra/${ruta}`} previewOnly={false} areaActiva onSinSesion={nada} />);
    expect(ver('rutas')).toContain('Cargando rutas…');
    expect(ver('rutas/nueva')).toContain(T.publicar);
    expect(ver('rutas/5')).toContain(T.cargandoFicha);
    expect(ver('rutas/5/otra')).toContain('Esta sección no existe.');
    expect(ver('quedadas/nueva')).toContain(T.repites);
  });
});
