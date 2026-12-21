/**
 * Feature 015 · Pagos de la cuota con Stripe: base del frontend (T025). Vitest corre sin jsdom:
 * se prueban las funciones puras y el marcado estático (BASE_COMUN §11).
 */
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { esFinal, esperasConsulta } from '@/area/lib/consulta';
import { destinoSeguro, INICIO_AREA, rutaAcceso } from '@/area/lib/destino';
import { rutaResultado } from '@/area/lib/pagos';
import { concepto, ESTADOS_PAGO } from '@/area/lib/textos';
import { clavePantalla } from '@/area/Area';
import AreaAdmin from '@/components/admin/area/AreaAdmin';
import Admin from '@/components/admin/Admin';
import { CON_FICHA, SECCIONES_AREA, seccionArea } from '@/components/admin/area/secciones';

const nada = () => {};

describe('consulta del resultado (research R10, FR-027)', () => {
  it('diez esperas crecientes, unos 62 s en total', () => {
    const esperas = esperasConsulta();
    expect(esperas).toEqual([1, 2, 3, 5, 5, 8, 8, 10, 10, 10]);
    expect(esperas.reduce((a, b) => a + b, 0)).toBe(62);
    expect([...esperas].sort((a, b) => a - b)).toEqual(esperas);
  });

  it('solo pendiente y procesando siguen abiertos', () => {
    expect(esFinal('pendiente')).toBe(false);
    expect(esFinal('procesando')).toBe(false);
    for (const estado of ['pagado', 'fallido', 'expirado', 'cancelado', 'reembolsado_parcial', 'reembolsado', 'disputado'] as const) expect(esFinal(estado)).toBe(true);
  });
});

describe('destinoSeguro con el resultado del pago (FR-031)', () => {
  it.each(['/area-penasagra/pagos/resultado?pago=123', '/area-penasagra/pagos/resultado?pago=123&cancelado=1', `/area-penasagra/pagos/resultado?pago=${'9'.repeat(18)}`])('acepta %s', (ruta) => {
    expect(destinoSeguro(ruta)).toBe(ruta);
  });

  it.each([
    '/area-penasagra/pagos/resultado?pago=abc',
    `/area-penasagra/pagos/resultado?pago=${'9'.repeat(19)}`,
    '/area-penasagra/pagos/resultado?pago=',
    '/area-penasagra/pagos/resultado?pago=1&cancelado=0',
    '/area-penasagra/pagos/resultado?pago=1&otro=1',
    '/area-penasagra/pagos/resultado?cancelado=1&pago=1',
    '/area-penasagra/pagos/resultado?pago=1#x',
    '/area-penasagra/pagos?x=1',
    '/area-penasagra/perfil?pago=1',
    '//otro.example/area-penasagra/pagos/resultado?pago=1',
    'javascript:alert(1)',
    'https://otro.example/area-penasagra/pagos/resultado?pago=1',
  ])('rechaza %s', (ruta) => {
    expect(destinoSeguro(ruta)).toBe(INICIO_AREA);
  });

  it('las rutas sin consulta de la 015 siguen valiendo', () => {
    for (const ruta of ['/area-penasagra/membresia', '/area-penasagra/pagos', '/area-penasagra/pagos/resultado']) expect(destinoSeguro(ruta)).toBe(ruta);
  });

  it('la página de acceso lleva de vuelta al resultado con su consulta', () => {
    expect(rutaAcceso(rutaResultado(42, true))).toBe(`/area-penasagra/acceso?destino=${encodeURIComponent('/area-penasagra/pagos/resultado?pago=42&cancelado=1')}`);
    expect(rutaResultado(7)).toBe('/area-penasagra/pagos/resultado?pago=7');
  });
});

describe('rutas del área de uno y dos segmentos (research R17)', () => {
  it('pantallas nuevas y las de siempre', () => {
    expect(clavePantalla('/area-penasagra')).toBe('');
    expect(clavePantalla('/area-penasagra/')).toBe('');
    expect(clavePantalla('/area-penasagra/membresia')).toBe('membresia');
    expect(clavePantalla('/area-penasagra/pagos')).toBe('pagos');
    expect(clavePantalla('/area-penasagra/pagos/resultado')).toBe('pagos/resultado');
    expect(clavePantalla('/area-penasagra/pagos/resultado/otra')).toBeUndefined();
  });
});

describe('textos de los pagos (data-model «Estado en palabras» y «Valores derivados»)', () => {
  it('estado en palabras', () => {
    expect(ESTADOS_PAGO).toEqual({
      no_iniciado: 'No iniciado',
      pendiente: 'Pendiente de pago',
      procesando: 'Procesando',
      pagado: 'Pagado',
      en_revision: 'Pagado · en revisión',
      revisado: 'Pagado · revisado por la asociación',
      fallido: 'No se pudo iniciar',
      expirado: 'Caducado',
      cancelado: 'Anulado',
      reembolsado_parcial: 'Reembolsado en parte',
      reembolsado: 'Reembolsado',
      disputado: 'En disputa',
    });
  });

  it('concepto', () => {
    expect(concepto('Base', 'cuota_alta')).toBe('Cuota anual de socio · Base · Alta');
    expect(concepto('Colaborador', 'cuota_renovacion')).toBe('Cuota anual de socio · Colaborador · Renovación');
    expect(concepto(null, 'cuota_alta')).toBe('Cuota anual de socio · Alta');
  });
});

describe('panel: secciones del Área Peñasagra (feature 015, research R18)', () => {
  it('orden Resumen, Socios, Cuentas, Cuotas y pagos, Incidencias, Planes y Auditoría', () => {
    expect(SECCIONES_AREA.map((s) => s.menu)).toEqual(['Resumen', 'Socios', 'Cuentas', 'Cuotas y pagos', 'Incidencias', 'Planes', 'Auditoría']);
    expect(CON_FICHA).toEqual(['socios', 'cuentas', 'pagos', 'planes']);
    expect(seccionArea('pagos')?.titulo).toBe('Cuotas y pagos');
    expect(seccionArea('incidencias')?.titulo).toBe('Incidencias');
  });

  it('la barra lateral enlaza las secciones nuevas entre Cuentas y Planes', () => {
    const html = renderToStaticMarkup(<Admin path="/admin" previewOnly />);
    const orden = ['', '/socios', '/cuentas', '/pagos', '/incidencias', '/planes', '/auditoria'].map((r) => html.indexOf(`href="/admin/area-penasagra${r}"`));
    expect(orden.every((i) => i > 0)).toBe(true);
    expect([...orden].sort((a, b) => a - b)).toEqual(orden);
  });

  it('en la vista de diseño, Cuotas y pagos e Incidencias muestran el aviso sin pedir datos (constitución III)', () => {
    for (const ruta of ['/pagos', '/pagos/7', '/incidencias']) {
      const html = renderToStaticMarkup(<AreaAdmin path={`/admin/area-penasagra${ruta}`} previewOnly areaActiva onSinSesion={nada} />);
      expect(html).toContain('Vista de diseño');
      expect(html).not.toContain('Cargando');
    }
  });

  it('con el área apagada, «no disponible»; rutas de más, «no existe»', () => {
    expect(renderToStaticMarkup(<AreaAdmin path="/admin/area-penasagra/pagos" previewOnly={false} areaActiva={false} onSinSesion={nada} />)).toContain('Esta sección no está disponible.');
    for (const ruta of ['/pagos/7/otra', '/incidencias/3'])
      expect(renderToStaticMarkup(<AreaAdmin path={`/admin/area-penasagra${ruta}`} previewOnly={false} areaActiva onSinSesion={nada} />)).toContain('Esta sección no existe.');
  });
});
