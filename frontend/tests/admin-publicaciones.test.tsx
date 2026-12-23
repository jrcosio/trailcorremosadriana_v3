/** «Publicaciones» del panel (feature 023): lista, formulario, conceptos y ficha, sin red. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup as pintar } from 'react-dom/server';
import type { Publicacion } from '@/area/lib/asociacion';
import AreaAdmin from '@/components/admin/area/AreaAdmin';
import { ConfirmarBorrar, ConfirmarPublicar, EstadoPublicacionPanel, TarjetaVista } from '@/components/admin/area/FichaPublicacion';
import FormularioPublicacion from '@/components/admin/area/FormularioPublicacion';
import Partidas from '@/components/admin/area/Partidas';
import { opcionesEjercicio, SinPublicaciones, TablaPublicaciones } from '@/components/admin/area/Publicaciones';
import { nombreAccion } from '@/components/admin/area/lib/formato';
import {
  borrar,
  cambiosDe,
  campoDe,
  CONFIRMA_PUBLICA,
  crear,
  datosDe,
  editar,
  envioDe,
  erroresPartidas,
  filaNueva,
  filasDe,
  filtrosDeUrl,
  hayFiltros,
  hoy,
  leerImporte,
  mover,
  partidasDe,
  publicacionVacia,
  publicar,
  retirar,
  subirPdf,
  textoTipo,
  totalDe,
  urlDePublicaciones,
  validar,
  type DatosPublicacion,
  type FilaPartida,
  type PublicacionPanel,
} from '@/components/admin/area/lib/publicaciones';
import { CON_FICHA, SECCIONES_AREA } from '@/components/admin/area/secciones';

const nada = () => {};
const nunca = () => new Promise<never>(nada);
const texto = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/&nbsp;| /g, ' ').replace(/\s+/g, ' ');
const filas = (...pares: [string, string][]): FilaPartida[] => pares.map(([concepto, importe], i) => ({ clave: i + 1, concepto, importe }));

const P: PublicacionPanel = {
  id: 7,
  tipo: 'documento',
  categoria: 'acta',
  titulo: 'Acta de prueba',
  fecha: '2026-03-01',
  ejercicio: 2026,
  audiencia: 'socios',
  estado: 'borrador',
  extracto: '',
  cuerpo: '',
  foto: null,
  archivo: { id: 31, nombre: 'acta.pdf', tamano: 120_400 },
  partidas: [],
  total_centimos: 0,
  falta: [],
  publicada_en: null,
  retirada_en: null,
  motivo_retirada: null,
  autor: 'admin',
  version: 3,
  creado_en: '2026-03-01T10:00:00.000Z',
  actualizado_en: '2026-03-01T10:00:00.000Z',
};
const BOLETIN: PublicacionPanel = { ...P, id: 8, tipo: 'boletin', categoria: null, titulo: 'Entrada de prueba', cuerpo: 'Texto', archivo: null, foto: { id: 40, alt: 'Foto de prueba', ancho: 1600, alto: 1200 } };
const RESUMEN: PublicacionPanel = { ...P, id: 9, tipo: 'resumen_economico', categoria: null, titulo: 'Resumen de prueba', archivo: null, partidas: [{ concepto: 'Concepto A', importe_centimos: 123_456 }, { concepto: 'Concepto B', importe_centimos: 0 }], total_centimos: 123_456 };
const PUBLICADA = { publicada: true, amplia: false };
const BORRADOR = { publicada: false, amplia: false };
const con = (cambios: Partial<DatosPublicacion>): DatosPublicacion => ({ ...publicacionVacia(new Date('2026-05-01T12:00:00Z')), titulo: 'Título de prueba', ...cambios });

afterEach(() => vi.unstubAllGlobals());

describe('importes (FR-028)', () => {
  it('se leen como se escriben en español, al céntimo', () => {
    const casos: [string, number | null][] = [
      ['1.234,56', 123_456],
      ['1234,56', 123_456],
      ['1234.56', 123_456],
      ['1.234', 123_400],
      ['1.234 €', 123_400],
      [' 10.000.000,00 € ', 1_000_000_000],
      ['0', 0],
      ['0,29', 29],
      ['12,5', 1250],
      ['12.5', 1250],
      ['-5', null],
      ['1,234', null],
      ['1.23,45', null],
      ['12.3456', null],
      ['1.234.56', null],
      ['doce', null],
      ['', null],
      ['1e3', null],
    ];
    for (const [escrito, esperado] of casos) expect(leerImporte(escrito), escrito).toBe(esperado);
  });

  it('lo guardado vuelve a leerse exactamente igual', () => {
    for (const importe_centimos of [0, 1, 29, 100, 123_456, 99_999_999, 100_000_001, 1_000_000_000]) {
      const [fila] = filasDe([{ concepto: 'A', importe_centimos }]);
      expect(leerImporte(fila.importe)).toBe(importe_centimos);
    }
  });
});

describe('conceptos (US6)', () => {
  const TRES = filas(['Uno', '1'], ['Dos', '2'], ['Tres', '3']);

  it('se mueven sin salirse de la lista y conservan su clave', () => {
    expect(mover(TRES, 2, 0).map((f) => f.clave)).toEqual([3, 1, 2]);
    expect(mover(TRES, 0, 1).map((f) => f.clave)).toEqual([2, 1, 3]);
    expect(mover(TRES, 0, -1)).toBe(TRES);
    expect(mover(TRES, 2, 3)).toBe(TRES);
    expect(filaNueva(TRES).clave).toBe(4);
    expect(filaNueva([]).clave).toBe(1);
  });

  it('el total suma lo que ya se entiende y las filas vacías no cuentan', () => {
    expect(totalDe(filas(['A', '1.000,10'], ['B', 'xx'], ['', '']))).toBe(100_010);
    expect(partidasDe(filas(['  Con   espacios ', '5'], ['', ' ']))).toEqual([{ concepto: 'Con espacios', importe_centimos: 500 }]);
    expect(erroresPartidas(filas(['', '']))).toEqual({});
  });

  it('dice qué está mal en cada fila', () => {
    const e = erroresPartidas(filas(['A', '5'], ['Repetido', '1'], ['REPETIDO', '1'], ['Sin importe', ''], ['', '3'], ['Mucho', '10.000.000,01']));
    expect(e[1]).toEqual({ concepto: 'Escribe el concepto, de 2 a 120 caracteres.' });
    expect(e[2]).toBeUndefined();
    expect(e[3]).toEqual({ concepto: 'Este concepto ya está en la lista.' });
    for (const clave of [4, 6]) expect(e[clave]).toEqual({ importe: 'Escribe un importe de 0 a 10.000.000 €, con dos decimales como máximo.' });
    expect(e[5]).toHaveProperty('concepto');
  });

  it('cada botón dice sobre qué actúa; los extremos no se mueven más allá', () => {
    const html = pintar(<Partidas filas={TRES} onCambio={nada} />);
    expect(html).toMatch(/id="partida-1-subir"[^>]*disabled=""[^>]*aria-label="Subir «Uno»"/);
    expect(html).toMatch(/id="partida-3-bajar"[^>]*disabled=""[^>]*aria-label="Bajar «Tres»"/);
    expect(html).toContain('aria-label="Quitar «Dos»"');
    expect(texto(html)).toContain('Total: 6,00 €');
    expect(pintar(<Partidas filas={filas(['', ''])} onCambio={nada} />)).toContain('aria-label="Quitar el concepto 1"');
  });

  it('treinta como máximo, y los errores de fila solo tras intentar guardar', () => {
    const treinta = filas(...Array.from({ length: 30 }, (_, i): [string, string] => [`Concepto ${i}`, '1']));
    expect(pintar(<Partidas filas={treinta} onCambio={nada} />)).toMatch(/id="publicacion-partidas-anadir"[^>]*disabled=""/);
    const mal = filas(['A', 'x']);
    expect(pintar(<Partidas filas={mal} onCambio={nada} />)).not.toContain('aria-invalid');
    expect(pintar(<Partidas filas={mal} error="Revisa los conceptos marcados." onCambio={nada} />).match(/aria-invalid="true"/g)).toHaveLength(2);
  });
});

describe('formulario (US1, FR-005 a FR-016)', () => {
  it('en borrador basta el título', () => {
    for (const tipo of ['boletin', 'documento', 'resumen_economico'] as const) expect(validar(con({ tipo }), BORRADOR)).toEqual({});
    expect(validar(con({ titulo: ' ab ' }), BORRADOR)).toHaveProperty('titulo');
    expect(hoy(new Date('2026-12-31T23:30:00Z'))).toBe('2027-01-01');
  });

  it('publicada, no puede quedarse sin lo que hizo falta', () => {
    expect(Object.keys(validar(con({ tipo: 'boletin' }), PUBLICADA))).toEqual(['ejercicio', 'cuerpo']);
    expect(Object.keys(validar(con({ tipo: 'documento' }), PUBLICADA))).toEqual(['categoria', 'cuerpo']);
    expect(Object.keys(validar(con({ tipo: 'resumen_economico' }), PUBLICADA))).toEqual(['ejercicio', 'partidas']);
    expect(validar(con({ tipo: 'documento', categoria: 'acta', archivo: P.archivo }), PUBLICADA)).toEqual({});
  });

  it('ampliar la audiencia de una publicada se confirma', () => {
    const d = con({ tipo: 'documento', audiencia: 'cuentas' });
    expect(validar(d, { publicada: false, amplia: true })).toEqual({ confirma: CONFIRMA_PUBLICA });
    expect(validar({ ...d, confirma: true }, { publicada: false, amplia: true })).toEqual({});
    const publicada = datosDe({ ...P, audiencia: 'cuentas' });
    const formulario = (actual: 'socios' | 'cuentas', esPublicada: boolean) => pintar(<FormularioPublicacion inicial={publicada} nueva={false} publicada={esPublicada} audienciaActual={actual} onGuardar={nunca} />);
    expect(formulario('socios', true)).toContain('id="publicacion-confirma"');
    expect(formulario('cuentas', true)).not.toContain('id="publicacion-confirma"');
    expect(formulario('socios', false)).not.toContain('id="publicacion-confirma"');
    expect(formulario('socios', true)).toContain('los cambios se verán en cuanto los guardes');
    expect(formulario('socios', false)).not.toContain('los cambios se verán');
  });

  it('valida el ejercicio, la fecha, la descripción de la foto y solo lo que se ve en ese tipo', () => {
    for (const ejercicio of ['1999', '2101', '26', 'abc']) expect(validar(con({ ejercicio }), BORRADOR)).toHaveProperty('ejercicio');
    for (const ejercicio of ['2000', '2100', ' 2026 ']) expect(validar(con({ ejercicio }), BORRADOR)).toEqual({});
    expect(validar(con({ fecha: '' }), BORRADOR)).toEqual({ fecha: 'Elige la fecha.' });
    const foto = { id: 1, ancho: 10, alto: 10, vista: '' };
    expect(validar(con({ foto }), BORRADOR)).toHaveProperty('foto_alt');
    expect(validar(con({ tipo: 'documento', foto, partidas: filas(['x', 'x']) }), BORRADOR)).toEqual({});
  });

  it('envía solo lo del tipo elegido', () => {
    const lleno = con({ foto: { id: 40, ancho: 10, alto: 10, vista: '' }, foto_alt: ' Foto ', categoria: 'acta', partidas: filas(['Concepto', '5']), ejercicio: '2026' });
    expect(envioDe(lleno)).toEqual({ tipo: 'boletin', confirma: false, cuerpo: { titulo: 'Título de prueba', fecha: '2026-05-01', ejercicio: 2026, extracto: '', cuerpo: '', audiencia: 'socios', adjunto_id: null, foto_id: 40, foto_alt: 'Foto' } });
    expect(Object.keys(envioDe({ ...lleno, tipo: 'documento' }).cuerpo)).toEqual(['titulo', 'fecha', 'ejercicio', 'extracto', 'cuerpo', 'audiencia', 'adjunto_id', 'categoria']);
    expect(envioDe({ ...lleno, tipo: 'resumen_economico' }).cuerpo.partidas).toEqual([{ concepto: 'Concepto', importe_centimos: 500 }]);
  });

  it('al editar, solo lo que cambia', () => {
    for (const p of [P, BOLETIN, RESUMEN]) expect(cambiosDe(p, envioDe(datosDe(p)).cuerpo)).toEqual({});
    expect(cambiosDe(P, envioDe({ ...datosDe(P), titulo: 'Otro título', archivo: null }).cuerpo)).toEqual({ titulo: 'Otro título', adjunto_id: null });
    expect(cambiosDe(BOLETIN, envioDe({ ...datosDe(BOLETIN), foto: null }).cuerpo)).toEqual({ foto_id: null, foto_alt: '' });
    expect(cambiosDe(RESUMEN, envioDe({ ...datosDe(RESUMEN), partidas: mover(datosDe(RESUMEN).partidas, 1, 0) }).cuerpo)).toEqual({ partidas: [RESUMEN.partidas[1], RESUMEN.partidas[0]] });
  });

  it('muestra los campos de cada tipo, y el tipo solo al crearla', () => {
    const nueva = (tipo: DatosPublicacion['tipo']) => pintar(<FormularioPublicacion inicial={con({ tipo })} nueva onGuardar={nunca} />);
    const tiene = (html: string) => ['publicacion-categoria', 'publicacion-partidas', 'publicacion-foto', 'publicacion-archivo'].filter((id) => html.includes(`id="${id}"`));
    expect(tiene(nueva('boletin'))).toEqual(['publicacion-foto', 'publicacion-archivo']);
    expect(tiene(nueva('documento'))).toEqual(['publicacion-categoria', 'publicacion-archivo']);
    expect(tiene(nueva('resumen_economico'))).toEqual(['publicacion-partidas', 'publicacion-archivo']);
    expect(nueva('boletin')).toContain('id="publicacion-tipo"');
    expect(nueva('boletin')).toContain('Guardar borrador');
    expect(pintar(<FormularioPublicacion inicial={datosDe(P)} nueva={false} onGuardar={nunca} />)).not.toContain('id="publicacion-tipo"');
  });

  it('dice quién podrá descargar el archivo y pide revisar los datos personales (FR-008)', () => {
    const html = (audiencia: 'socios' | 'cuentas') => pintar(<FormularioPublicacion inicial={con({ audiencia, foto: { id: 40, ancho: 1600, alto: 1200, vista: 'data:image/png;base64,AA==' } })} nueva onGuardar={nunca} />);
    expect(html('socios')).toContain('Lo podrán descargar los socios con la cuota al día. Revisa antes los datos personales que contenga');
    expect(html('cuentas')).toContain('Lo podrán descargar todas las cuentas, también quien no es socio. Revisa');
    expect(html('socios')).toContain('sin la ubicación ni los demás datos de la original');
    expect(html('socios')).toContain('src="data:image/png;base64,AA=="');
    expect(html('socios')).toContain('id="publicacion-foto_alt"');
  });

  it('lleva cada error del servidor a su campo', () => {
    const casos: [string, string | null][] = [
      ['Revisa el campo «título».', 'titulo'],
      ['Revisa el campo «categoría».', 'categoria'],
      ['Revisa el campo «ejercicio».', 'ejercicio'],
      ['Revisa el campo «conceptos».', 'partidas'],
      ['Revisa el campo «importe».', 'partidas'],
      ['Revisa el campo «texto».', 'cuerpo'],
      ['Revisa el campo «archivo PDF».', 'archivo'],
      ['Revisa el campo «descripción de la foto»: la necesita quien no puede verla.', 'foto_alt'],
      ['Revisa el campo «foto».', 'foto'],
      ['Revisa el campo «quién puede verla».', 'audiencia'],
      ['Confirma que la podrán ver todas las cuentas, también quien no es socio.', 'confirma'],
      ['Está publicada y no puede quedarse sin el texto. Retírala antes.', null],
    ];
    for (const [mensaje, esperado] of casos) expect(campoDe(mensaje), mensaje).toBe(esperado);
  });
});

describe('ficha (US2, FR-013 a FR-019 y FR-033)', () => {
  const estado = (p: Partial<PublicacionPanel>) => pintar(<EstadoPublicacionPanel p={{ ...P, ...p }} />);

  it('borrador: publicar si no falta nada; si falta, se dice todo', () => {
    expect(texto(estado({}))).toMatch(/Borrador Nadie la ve todavía\. La verán los socios \. La creó admin\. Vista previa Publicar Borrar/);
    const falta = estado({ falta: ['la categoría', 'el archivo o el texto'] });
    expect(texto(falta)).toContain('Para publicarla falta: la categoría el archivo o el texto');
    expect(texto(falta)).not.toMatch(/ Publicar /);
  });

  it('publicada: desde cuándo, y retirarla; no se puede borrar', () => {
    const html = texto(estado({ estado: 'publicada', publicada_en: '2026-03-02T10:00:00.000Z', audiencia: 'cuentas', autor: null }));
    expect(html).toContain('Desde el 2 mar 2026, 11:00.');
    expect(html).toContain('La ven todas las cuentas . La creó un usuario borrado.');
    expect(html).toContain('Retirar');
    expect(html).not.toMatch(/Borrar|Publicar/);
  });

  it('retirada: cuándo y por qué, volver a publicarla o borrarla', () => {
    const html = texto(estado({ estado: 'retirada', retirada_en: '2026-03-03T10:00:00.000Z', motivo_retirada: 'Motivo de prueba' }));
    expect(html).toContain('Desde el 3 mar 2026, 11:00.');
    expect(html).toContain('Motivo: Motivo de prueba');
    expect(html).toMatch(/Volver a publicar Borrar/);
  });

  it('publicar dice quién la verá y qué revisar; para todas las cuentas, se confirma', () => {
    const dialogo = (p: Partial<PublicacionPanel>, error?: string) => pintar(<ConfirmarPublicar p={{ ...P, ...p }} enviando={false} error={error} />);
    expect(texto(dialogo({}))).toContain('La verán los socios con la cuota al día. Se ve desde este momento. Podrán descargar «acta.pdf». Comprueba antes los datos personales que contenga.');
    expect(dialogo({})).not.toContain('type="checkbox"');
    expect(dialogo({ archivo: null })).not.toContain('datos personales');
    expect(dialogo({ audiencia: 'cuentas' })).toContain('type="checkbox"');
    expect(dialogo({ audiencia: 'cuentas' })).toContain('también quien no es socio');
    expect(dialogo({ audiencia: 'cuentas' }, CONFIRMA_PUBLICA)).toContain('aria-invalid="true"');
    expect(dialogo({ estado: 'retirada' })).toContain('¿Volver a publicarla?');
  });

  it('borrar avisa de los archivos', () => {
    const dialogo = (p: PublicacionPanel) => texto(pintar(<ConfirmarBorrar p={p} enviando={false} />));
    expect(dialogo(P)).toContain('Se borrará «Acta de prueba» con sus archivos. No se puede deshacer.');
    expect(dialogo(RESUMEN)).toContain('Se borrará «Resumen de prueba». No se puede deshacer.');
  });

  it('la vista previa es la del socio, con su aviso', () => {
    const vista = { ...BOLETIN, tiene_texto: true } as unknown as Publicacion;
    const html = pintar(<TarjetaVista p={{ estado: 'borrador' }} vista={vista} tocado />);
    expect(html).toContain('No está publicada: solo la ve la administración. Lo que no has guardado no sale.');
    expect(html).toContain('src="/api/admin/area/archivos/40" alt="Foto de prueba"');
    expect(pintar(<TarjetaVista p={{ estado: 'publicada' }} vista={vista} tocado={false} />)).not.toContain('No está publicada');
  });
});

describe('lista y sección (FR-032)', () => {
  it('una fila por publicación, con todo lo que pide', () => {
    const html = pintar(<TablaPublicaciones filas={[P, { ...BOLETIN, ejercicio: null, audiencia: 'cuentas', estado: 'retirada' }]} />);
    expect(html).toContain('href="/admin/area-penasagra/publicaciones/7"');
    expect(texto(html)).toContain('Acta de prueba Documento · Acta 01/03/2026 2026 Socios Borrador');
    expect(texto(html)).toContain('Entrada de prueba Boletín interno 01/03/2026 — Todas las cuentas Retirada');
    expect(textoTipo(RESUMEN)).toBe('Resumen económico');
  });

  it('los filtros viven en la dirección y los que no valen se ignoran', () => {
    const f = { q: 'acta', tipo: 'documento', estado: 'publicada', ejercicio: '2026', desplazamiento: 25 };
    expect(filtrosDeUrl(new URL(urlDePublicaciones(f), 'http://x').search)).toEqual(f);
    const nulos = filtrosDeUrl('?tipo=raro&estado=constructor&ejercicio=1&desplazamiento=-1');
    expect(nulos).toEqual({ q: '', tipo: '', estado: '', ejercicio: '', desplazamiento: 0 });
    expect(hayFiltros({ ...nulos, desplazamiento: 25 })).toBe(false);
    expect(hayFiltros(f)).toBe(true);
    expect(pintar(<SinPublicaciones f={nulos} />)).toContain('Todavía no hay ninguna publicación.');
    expect(pintar(<SinPublicaciones f={f} />)).toContain('No hay publicaciones que coincidan.');
    expect(opcionesEjercicio([2026, 2024], '2025').map(([v]) => v)).toEqual(['', '2026', '2025', '2024']);
  });

  it('está en el menú, con lista, alta y ficha, y en la vista de diseño no llama a la API', () => {
    const ver = (ruta: string, previewOnly = false) => pintar(<AreaAdmin path={`/admin/area-penasagra/${ruta}`} previewOnly={previewOnly} areaActiva onSinSesion={nada} />);
    expect(SECCIONES_AREA.find((s) => s.ruta === 'publicaciones')?.menu).toBe('Publicaciones');
    expect(CON_FICHA).toContain('publicaciones');
    expect(ver('publicaciones')).toContain('Cargando publicaciones…');
    expect(ver('publicaciones/nueva')).toContain('Publicación nueva');
    expect(ver('publicaciones/7')).toContain('Cargando la publicación…');
    expect(ver('publicaciones/7/otra')).toContain('Esta sección no existe.');
    expect(ver('publicaciones', true)).toContain('Vista de diseño');
    for (const accion of ['creada', 'editada', 'publicada', 'retirada', 'borrada']) expect(nombreAccion(`publicacion.${accion}`)).not.toContain('publicacion.');
  });
});

describe('peticiones', () => {
  it('piden lo que dice el contrato', async () => {
    const pedidas: [string, string, unknown][] = [];
    vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
      pedidas.push([init.method ?? 'GET', url, typeof init.body === 'string' ? JSON.parse(init.body) : init.body instanceof FormData ? 'archivo' : undefined]);
      return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } });
    });
    vi.stubGlobal('document', { cookie: '' });
    await crear(envioDe(con({ tipo: 'documento' })));
    await editar(P, { titulo: 'Otro' }, true);
    await publicar(P, false);
    await retirar(P, ' Motivo ');
    await borrar(P);
    await subirPdf(new File(['x'], 'a.pdf'));
    const API = '/api/admin/area/publicaciones';
    expect(pedidas).toEqual([
      ['POST', API, { tipo: 'documento', titulo: 'Título de prueba', fecha: '2026-05-01', ejercicio: null, extracto: '', cuerpo: '', audiencia: 'socios', adjunto_id: null, categoria: null }],
      ['PATCH', `${API}/7`, { titulo: 'Otro', version: 3, confirma_audiencia: true }],
      ['POST', `${API}/7/publicar`, { version: 3, confirma_audiencia: false }],
      ['POST', `${API}/7/retirar`, { version: 3, motivo: 'Motivo' }],
      ['DELETE', `${API}/7?version=3`, undefined],
      ['POST', '/api/admin/area/archivos?para=publicacion', 'archivo'],
    ]);
  });
});
