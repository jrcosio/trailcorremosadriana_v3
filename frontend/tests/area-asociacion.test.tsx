/** Asociación en el Área Peñasagra (feature 023): sección, detalle y reparto, sin red. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup as pintar } from 'react-dom/server';
import { clavePantalla, conPublicacion } from '@/area/Area';
import Reparto, { arco } from '@/area/componentes/Reparto';
import VistaPublicacion from '@/area/componentes/VistaPublicacion';
import {
  clase,
  conMas,
  ejercicioDeUrl,
  fechaDelDia,
  importe,
  lecturaDe,
  pedirMas,
  pedirPublicacion,
  pedirSeccion,
  quedanMas,
  repartir,
  TEXTOS_ASOCIACION as T,
  urlDeSeccion,
  type FilaPublicacion,
  type Partida,
  type Publicacion,
  type Seccion,
} from '@/area/lib/asociacion';
import { destinoSeguro, INICIO_AREA, rutaAcceso } from '@/area/lib/destino';
import { DESTINOS } from '@/area/lib/textos';
import { CuerpoAsociacion, Listado } from '@/area/pantallas/Asociacion';
import { CuerpoPublicacion } from '@/area/pantallas/FichaPublicacion';

const texto = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/&nbsp;| /g, ' ').replace(/\s+/g, ' ');
const partida = (concepto: string, importe_centimos: number): Partida => ({ concepto, importe_centimos });

const ACTA: FilaPublicacion = { id: 7, tipo: 'documento', categoria: 'acta', titulo: 'Acta de prueba', fecha: '2026-03-01', ejercicio: 2026, extracto: '', tiene_texto: false, archivo: { id: 31, nombre: 'acta.pdf', tamano: 120_400 } };
const ESTATUTOS: FilaPublicacion = { ...ACTA, id: 8, categoria: 'estatutos', titulo: 'Estatutos de prueba', ejercicio: null, archivo: null, tiene_texto: true };
const ENTRADA: FilaPublicacion = { ...ACTA, id: 9, tipo: 'boletin', categoria: null, titulo: 'Entrada de prueba', extracto: 'Un extracto de prueba', tiene_texto: true, archivo: null };
const RESUMEN: Publicacion = { ...ACTA, id: 10, tipo: 'resumen_economico', categoria: null, titulo: 'Resumen de prueba', archivo: null, cuerpo: '', foto: null, partidas: [partida('Concepto A', 75_000), partida('Concepto B', 25_000)], total_centimos: 100_000 };
const DETALLE: Publicacion = { ...ENTRADA, cuerpo: 'Primer párrafo.\n\nSegundo <b>con marcas</b>.', foto: { id: 40, alt: 'Foto de prueba', ancho: 1600, alto: 1200 }, partidas: [], total_centimos: 0, archivo: { id: 41, nombre: 'boletin.pdf', tamano: 2_400_000 } };
const pagina = (...elementos: FilaPublicacion[]) => ({ elementos, total: elementos.length });
const SECCION: Seccion = { es_socio: true, ejercicios: [2026, 2025], ejercicio: 2026, resumen: RESUMEN, boletin: pagina(ENTRADA), documentos: pagina(ACTA, ESTATUTOS) };
const VACIA: Seccion = { es_socio: true, ejercicios: [2026], ejercicio: 2026, resumen: null, boletin: pagina(), documentos: pagina() };
const seccion = (s: Seccion) => pintar(<CuerpoAsociacion resultado={{ tipo: 'ok', datos: s }} ejercicio={null} />);

afterEach(() => vi.unstubAllGlobals());

describe('reparto de un resumen (FR-026, R14)', () => {
  it('importes con miles agrupados siempre y al céntimo', () => {
    expect([0, 5, 100, 123_456, 100_000_000, 1_000_000_000].map(importe)).toEqual(['0,00 €', '0,05 €', '1,00 €', '1.234,56 €', '1.000.000,00 €', '10.000.000,00 €']);
  });

  it('dos conceptos: tramos desde las doce, seguidos y con su número', () => {
    const r = repartir(RESUMEN.partidas);
    expect(r.tramos).toEqual([
      { grupo: 1, desde: 0, hasta: 0.75, conNumero: true },
      { grupo: 2, desde: 0.75, hasta: 1, conNumero: true },
    ]);
    expect(r.filas.map((f) => [f.grupo, f.porcentaje])).toEqual([[1, '75,0 %'], [2, '25,0 %']]);
    expect(r).toMatchObject({ total: 100_000, aproximado: false, agrupado: false });
  });

  it('uno solo, todos a cero o ninguno: sin gráfico', () => {
    for (const partidas of [[partida('A', 500)], [partida('A', 500), partida('B', 0)], [partida('A', 0), partida('B', 0)], []]) expect(repartir(partidas).tramos).toEqual([]);
    expect(repartir([partida('A', 0), partida('B', 0)])).toMatchObject({ total: 0, aproximado: false, filas: [{ porcentaje: '0,0 %', grupo: null }, { porcentaje: '0,0 %', grupo: null }] });
  });

  it('a cero, en la tabla y sin tramo ni número', () => {
    const r = repartir([partida('A', 300), partida('Nada', 0), partida('B', 100)]);
    expect(r.filas.map((f) => f.grupo)).toEqual([1, null, 2]);
    expect(r.tramos).toHaveLength(2);
  });

  it('treinta: los cinco mayores con color, numerados en el orden de la tabla, y el resto con el seis', () => {
    const partidas = Array.from({ length: 30 }, (_, i) => partida(`Concepto ${i + 1}`, (i % 6 === 5 ? 10_000 : 100) + i));
    const r = repartir(partidas);
    expect(r.filas.filter((f) => f.grupo !== 6).map((f) => [f.concepto, f.grupo])).toEqual([5, 11, 17, 23, 29].map((i, n) => [`Concepto ${i + 1}`, n + 1]));
    expect(r.tramos.map((t) => t.grupo)).toEqual([1, 2, 3, 4, 5, 6]);
    expect(r.tramos.at(-1)!.hasta).toBe(1);
    for (let i = 1; i < 6; i++) expect(r.tramos[i].desde).toBe(r.tramos[i - 1].hasta);
    expect(r.agrupado).toBe(true);
    // El tramo pequeño va sin número: no cabe.
    expect(r.tramos.find((t) => t.grupo === 6)!.conNumero).toBe(false);
  });

  it('con seis, el sexto va solo: no se dice que se junte nada', () => {
    const r = repartir(Array.from({ length: 6 }, (_, i) => partida(`C${i}`, 100)));
    expect(r.filas.map((f) => f.grupo)).toEqual([1, 2, 3, 4, 5, 6]);
    expect(r.agrupado).toBe(false);
  });

  it('porcentajes con un decimal, los ínfimos con «<» y el aviso solo si hay redondeo', () => {
    const tercios = repartir([partida('A', 1), partida('B', 1), partida('C', 1)]);
    expect(tercios.filas.map((f) => f.porcentaje)).toEqual(['33,3 %', '33,3 %', '33,3 %']);
    expect(tercios.aproximado).toBe(true);
    expect(repartir([partida('A', 1_000_000_000), partida('B', 1)]).filas.map((f) => f.porcentaje)).toEqual(['100,0 %', '< 0,1 %']);
    expect(repartir([partida('A', 125), partida('B', 875)]).aproximado).toBe(false);
  });

  it('un tramo mayor que media vuelta usa el arco largo', () => {
    expect(arco({ desde: 0, hasta: 0.75 })).toContain('A98 98 0 1 1');
    expect(arco({ desde: 0, hasta: 0.25 })).toBe('M100.00 2.00A98 98 0 0 1 198.00 100.00L156.00 100.00A56 56 0 0 0 100.00 44.00Z');
  });

  it('la tabla lo dice todo; el anillo no se anuncia', () => {
    const html = pintar(<Reparto partidas={RESUMEN.partidas} titulo="Resumen de prueba" />);
    expect(html).toContain('<caption class="area-oculto">Resumen de prueba</caption>');
    expect(html).toMatch(/<svg[^>]*aria-hidden="true"/);
    expect(texto(html)).toContain('Concepto A 750,00 € 75,0 % 2 Concepto B 250,00 € 25,0 % Total 1.000,00 € 100 %');
    expect(html).not.toContain(T.aproximados);
    expect(html).not.toContain(T.agrupados);
    const solo = pintar(<Reparto partidas={[partida('Único', 500)]} titulo="" />);
    expect(solo).not.toContain('<svg');
    expect(solo).not.toContain('area-reparto-marca');
    expect(texto(solo)).toContain('Único 5,00 € 100,0 % Total 5,00 € 100 %');
  });
});

describe('direcciones', () => {
  it('la sección y cada publicación, con las formas que admite Caddy', () => {
    expect(clavePantalla('/area-penasagra/asociacion')).toBe('asociacion');
    expect(conPublicacion('/area-penasagra/asociacion/7')).toBe('7');
    expect(conPublicacion('/area-penasagra/asociacion/7/')).toBe('7');
    for (const mala of ['0', '07', 'x', '7/otra', '12345678901']) expect(conPublicacion(`/area-penasagra/asociacion/${mala}`)).toBeNull();
    expect(DESTINOS.find((d) => d.titulo === 'Asociación')?.href).toBe('/area-penasagra/asociacion');
  });

  it('el ejercicio va en la dirección y se conserva al entrar', () => {
    expect(urlDeSeccion(2025)).toBe('/area-penasagra/asociacion?ejercicio=2025');
    expect(urlDeSeccion(null)).toBe('/area-penasagra/asociacion');
    expect(['?ejercicio=2025', '?ejercicio=2100', '?ejercicio=1999', '?ejercicio=2101', '?ejercicio=abc', ''].map(ejercicioDeUrl)).toEqual([2025, 2100, null, null, null, null]);
    for (const bueno of [urlDeSeccion(2025), '/area-penasagra/asociacion/7']) {
      expect(destinoSeguro(bueno)).toBe(bueno);
      expect(rutaAcceso(bueno)).toBe(`/area-penasagra/acceso?destino=${encodeURIComponent(bueno)}`);
    }
    for (const malo of ['/area-penasagra/asociacion?ejercicio=1999', '/area-penasagra/asociacion?ejercicio=2025&x=1', '//malo.example/area-penasagra/asociacion?ejercicio=2025']) expect(destinoSeguro(malo)).toBe(INICIO_AREA);
  });
});

describe('sección (FR-021 a FR-025)', () => {
  it('con todo: el reparto, el boletín y los documentos, y la descarga de cada uno', () => {
    const html = seccion(SECCION);
    const t = texto(html);
    expect(t).toContain('Destino de las aportaciones 1 2');
    expect(t.indexOf('Concepto A')).toBeLessThan(t.indexOf('Entrada de prueba'));
    expect(t.indexOf('Entrada de prueba')).toBeLessThan(t.indexOf('Acta de prueba'));
    expect(html).toContain('href="/area-penasagra/asociacion/10"');
    expect(t).toContain('1 de marzo de 2026 Entrada de prueba Un extracto de prueba');
    expect(t).toContain('Acta 1 de marzo de 2026 Ejercicio 2026 Acta de prueba Descargar «Acta de prueba» acta.pdf · 120 kB');
    // Sin archivo no hay descarga, y sin ejercicio no se inventa uno.
    expect(t).toContain('Estatutos 1 de marzo de 2026 Estatutos de prueba');
    expect(html.match(/area-descarga/g)).toHaveLength(1);
    expect(t).not.toContain(T.hayMas);
    expect(html).not.toContain(T.verMas);
  });

  it('el selector lleva los ejercicios que manda el servidor y sigue mientras carga otro', () => {
    expect(seccion(SECCION)).toMatch(/<option value="2026" selected="">2026<\/option><option value="2025">2025<\/option>/);
    const cargando = pintar(<CuerpoAsociacion resultado={null} ejercicio={2025} ejercicios={[2026, 2025]} />);
    expect(cargando).toMatch(/<option value="2025" selected="">/);
    expect(cargando).toContain(T.cargando);
    expect(pintar(<CuerpoAsociacion resultado={null} ejercicio={null} />)).not.toContain('<select');
  });

  it('vacía: cada bloque lo dice, y a un socio se le dice que el resumen está pendiente', () => {
    const t = texto(seccion(VACIA));
    for (const frase of [T.pendiente, T.pendienteTexto, T.sinBoletin, T.sinDocumentos]) expect(t).toContain(frase);
    expect(t).not.toContain('€');
  });

  it('a quien no es socio, el aviso con el enlace, y nunca «Pendiente de publicación»', () => {
    const html = seccion({ ...VACIA, es_socio: false });
    expect(html).toContain(T.hayMas);
    expect(html).toContain('href="/area-penasagra/membresia"');
    expect(html).toContain(T.sinResumen);
    expect(html).not.toContain(T.pendiente);
    // El aviso no depende de lo que haya: con contenido es el mismo.
    expect(seccion({ ...SECCION, es_socio: false })).toContain(T.hayMas);
  });

  it('carga, error con Reintentar, sesión caducada con vuelta al mismo año y acceso denegado', () => {
    const con = (resultado: Parameters<typeof CuerpoAsociacion>[0]['resultado']) => pintar(<CuerpoAsociacion resultado={resultado} ejercicio={2025} onReintentar={() => {}} />);
    expect(con(null)).toContain('aria-busy="true"');
    expect(con({ tipo: 'red', mensaje: 'Sin conexión de prueba' })).toMatch(/Sin conexión de prueba.*Reintentar/s);
    expect(con({ tipo: 'sin_sesion', mensaje: '' })).toContain(encodeURIComponent('/area-penasagra/asociacion?ejercicio=2025'));
    expect(con({ tipo: 'denegado', mensaje: 'Confirma tu correo.' })).toContain('Confirma tu correo.');
  });

  it('«Ver más» solo si quedan, con cuántas hay, y su error junto al botón', () => {
    const lista = (total: number, error?: string) => pintar(<Listado tipo="boletin" titulo={T.boletin} vacio={T.sinBoletin} ejercicio={2026} inicial={{ elementos: [ENTRADA], total }} error={error} />);
    expect(texto(lista(12))).toContain('Ver más de «Boletín interno» 1 de 12');
    expect(lista(1)).not.toContain(T.verMas);
    expect(lista(12, 'Sin conexión de prueba')).toContain('<p class="area-error-campo" role="alert">Sin conexión de prueba</p>');
  });

  it('añade las siguientes sin repetir las que ya estaban', () => {
    const juntas = conMas(lecturaDe({ elementos: [ENTRADA, ACTA], total: 3 }), { elementos: [ACTA, ESTATUTOS], total: 4 });
    expect(juntas.elementos.map((p) => p.id)).toEqual([9, 7, 8]);
    expect(juntas.total).toBe(4);
  });

  it('«Ver más» no se queda sin efecto si entre tanto se publica o se retira algo', () => {
    // Había dos de tres; se publica otra y todas bajan un puesto: la siguiente ya estaba vista.
    const publicada = conMas(lecturaDe({ elementos: [ENTRADA, ACTA], total: 3 }), { elementos: [ACTA], total: 4 });
    expect(publicada).toMatchObject({ total: 4, leidas: 3 });
    expect(quedanMas(publicada)).toBe(true);
    const ultima = conMas(publicada, { elementos: [ESTATUTOS], total: 4 });
    expect(ultima.elementos.map((p) => p.id)).toEqual([9, 7, 8]);
    expect(quedanMas(ultima)).toBe(false);
    // Se retira la que faltaba: no llega ninguna.
    expect(quedanMas(conMas(lecturaDe({ elementos: [ENTRADA, ACTA], total: 3 }), { elementos: [], total: 2 }))).toBe(false);
  });
});

describe('detalle (FR-006 y FR-027)', () => {
  const detalle = (p: Publicacion) => pintar(<CuerpoPublicacion resultado={{ tipo: 'ok', datos: p }} id={String(p.id)} />);

  it('una entrada: fecha, foto con su descripción, texto tal cual y PDF', () => {
    const html = detalle(DETALLE);
    expect(html).toContain('<img class="area-publicacion-foto" src="/api/area/archivos/40" alt="Foto de prueba" width="1600" height="1200"/>');
    expect(html).toContain('Primer párrafo.\n\nSegundo &lt;b&gt;con marcas&lt;/b&gt;.');
    expect(texto(html)).toContain('Boletín interno 1 de marzo de 2026 Ejercicio 2026');
    expect(texto(html)).toContain('boletin.pdf · 2,4 MB');
    expect(html).toContain('href="/area-penasagra/asociacion?ejercicio=2026"');
  });

  it('un documento dice su categoría; sin ejercicio, vuelve a la sección', () => {
    const html = detalle({ ...ESTATUTOS, cuerpo: 'Texto', foto: null, partidas: [], total_centimos: 0 });
    expect(texto(html)).toContain('Estatutos 1 de marzo de 2026 Texto');
    expect(html).not.toMatch(/Ejercicio|<img|area-descarga|<table/);
    expect(html).toContain('href="/area-penasagra/asociacion"');
  });

  it('un resumen lleva su tabla', () => {
    expect(texto(detalle(RESUMEN))).toContain('Resumen económico 1 de marzo de 2026 Ejercicio 2026 1 2');
    expect(detalle(RESUMEN)).toContain('<table');
  });

  it('la que no puede ver y la que no existe son lo mismo', () => {
    const html = pintar(<CuerpoPublicacion resultado={{ tipo: 'no_disponible' }} id="7" />);
    expect(html).toContain(T.noExiste);
    expect(html).toContain('href="/area-penasagra/asociacion"');
    expect(pintar(<CuerpoPublicacion resultado={null} id="7" />)).toContain(T.cargandoFicha);
    expect(pintar(<CuerpoPublicacion resultado={{ tipo: 'sin_sesion', mensaje: '' }} id="7" />)).toContain(encodeURIComponent('/area-penasagra/asociacion/7'));
    expect(pintar(<CuerpoPublicacion resultado={{ tipo: 'red', mensaje: '' }} id="7" onReintentar={() => {}} />)).toContain('Reintentar');
  });

  it('en la vista previa del panel, los archivos salen de su API', () => {
    const html = pintar(<VistaPublicacion publicacion={DETALLE} base="/api/admin/area/archivos" />);
    expect(html).toContain('src="/api/admin/area/archivos/40"');
    expect(html).not.toContain('/api/area/archivos');
  });

  it('las fechas son días: no cambian con la zona', () => {
    expect(fechaDelDia('2026-01-01')).toBe('1 de enero de 2026');
    expect(fechaDelDia('')).toBe('');
    expect([clase(ACTA), clase(ENTRADA), clase(RESUMEN)]).toEqual(['Acta', 'Boletín interno', 'Resumen económico']);
  });
});

describe('peticiones', () => {
  it('piden lo que dice el contrato', async () => {
    const pedidas: string[] = [];
    vi.stubGlobal('fetch', async (url: string) => {
      pedidas.push(url);
      return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } });
    });
    vi.stubGlobal('document', { cookie: '' });
    await pedirSeccion(null);
    await pedirSeccion(2025);
    await pedirMas('documento', 2026, 10);
    await pedirPublicacion(7);
    expect(pedidas).toEqual(['/api/area/asociacion', '/api/area/asociacion?ejercicio=2025', '/api/area/asociacion/publicaciones?tipo=documento&ejercicio=2026&desplazamiento=10', '/api/area/asociacion/7']);
  });
});
