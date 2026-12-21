/**
 * Feature 014 · Membresía, carnet y verificador: base del frontend (T025). Vitest corre sin jsdom:
 * se prueban las funciones puras y el marcado estático (BASE_COMUN §11).
 */
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { centimosDeEuros, euros, fechaHoraPeninsular, fechaPeninsular, numeroSocio } from '@/area/lib/formato';
import AreaAdmin from '@/components/admin/area/AreaAdmin';
import Admin from '@/components/admin/Admin';
import { CON_FICHA, SECCIONES_AREA, seccionArea } from '@/components/admin/area/secciones';

const nada = () => {};

describe('numeroSocio (research R4)', () => {
  it('cuatro cifras con ceros a la izquierda; desde 10000, las que tenga', () => {
    expect(numeroSocio(1)).toBe('0001');
    expect(numeroSocio(42)).toBe('0042');
    expect(numeroSocio(9999)).toBe('9999');
    expect(numeroSocio(12345)).toBe('12345');
  });
});

describe('euros y céntimos', () => {
  it('«20,00 €» a partir de céntimos', () => {
    expect(euros(2000)).toBe('20,00\u00a0€');
    expect(euros(1250)).toBe('12,50\u00a0€');
    expect(euros(5)).toBe('0,05\u00a0€');
  });

  it.each([
    ['12', 1200],
    ['12,5', 1250],
    ['12,50', 1250],
    ['12.50', 1250],
    [' 7 ', 700],
    ['0,29', 29],
    ['0', 0],
  ])('«%s» → %i céntimos', (texto, centimos) => {
    expect(centimosDeEuros(texto)).toBe(centimos);
  });

  it.each(['', '-5', '-0,50', '12,505', '1.000,00', 'doce', '12 €', '12,', ',50', '1e3'])('rechaza «%s»', (texto) => {
    expect(centimosDeEuros(texto)).toBeNull();
  });
});

describe('fechas peninsulares (Europe/Madrid)', () => {
  it('invierno (UTC+1) y verano (UTC+2)', () => {
    expect(fechaHoraPeninsular('2027-12-21T10:32:00Z')).toBe('21/12/2027, 11:32');
    expect(fechaHoraPeninsular('2027-07-01T10:32:00Z')).toBe('01/07/2027, 12:32');
    // A las 23:30 UTC del 31 de diciembre ya es 1 de enero en la península.
    expect(fechaPeninsular('2026-12-31T23:30:00Z')).toBe('01/01/2027');
  });

  it('sin fecha o con una fecha no válida: cadena vacía', () => {
    expect(fechaHoraPeninsular(null)).toBe('');
    expect(fechaPeninsular(undefined)).toBe('');
    expect(fechaPeninsular('no-es-fecha')).toBe('');
  });
});

describe('panel: secciones del Área Peñasagra (feature 014)', () => {
  it('orden Resumen, Socios, Cuentas, Planes y Auditoría', () => {
    expect(SECCIONES_AREA.map((s) => s.menu)).toEqual(['Resumen', 'Socios', 'Cuentas', 'Planes', 'Auditoría']);
    expect(CON_FICHA).toEqual(['socios', 'cuentas', 'planes']);
    expect(seccionArea('socios')?.titulo).toBe('Socios');
    expect(seccionArea('planes')?.titulo).toBe('Planes');
  });

  it('la barra lateral enlaza Socios y Planes en su sitio', () => {
    const html = renderToStaticMarkup(<Admin path="/admin" previewOnly />);
    const orden = ['/admin/area-penasagra"', '/admin/area-penasagra/socios"', '/admin/area-penasagra/cuentas"', '/admin/area-penasagra/planes"', '/admin/area-penasagra/auditoria"'].map((h) => html.indexOf(`href="${h}`));
    expect(orden.every((i) => i > 0)).toBe(true);
    expect([...orden].sort((a, b) => a - b)).toEqual(orden);
  });

  it('en la vista de diseño, Socios y Planes muestran el aviso sin pedir datos (constitución III)', () => {
    for (const ruta of ['/socios', '/socios/7', '/planes', '/planes/1']) {
      const html = renderToStaticMarkup(<AreaAdmin path={`/admin/area-penasagra${ruta}`} previewOnly areaActiva onSinSesion={nada} />);
      expect(html).toContain('Vista de diseño');
      expect(html).not.toContain('Cargando');
    }
  });

  it('con el área apagada, «Esta sección no está disponible.»; rutas de más, «no existe»', () => {
    expect(renderToStaticMarkup(<AreaAdmin path="/admin/area-penasagra/socios" previewOnly={false} areaActiva={false} onSinSesion={nada} />)).toContain('Esta sección no está disponible.');
    for (const ruta of ['/socios/7/otra', '/planes/1/2', '/auditoria/7'])
      expect(renderToStaticMarkup(<AreaAdmin path={`/admin/area-penasagra${ruta}`} previewOnly={false} areaActiva onSinSesion={nada} />)).toContain('Esta sección no existe.');
  });
});
