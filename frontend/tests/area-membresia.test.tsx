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
import { ALTA_INICIAL, campoDeError, cuerpoAlta, FormularioAnualidad, hoyPeninsular, textoInicio, validarAlta, type DatosAlta } from '@/components/admin/area/FormularioAnualidad';
import { MembresiaDeCuenta } from '@/components/admin/area/FichaCuenta';
import { situacionAnualidad, VistaFichaSocio } from '@/components/admin/area/FichaSocio';
import { ESTADOS_MEMBRESIA, origenTexto } from '@/components/admin/area/lib/formato';
import type { AnualidadPanel, CuentaPanelFicha, SocioFicha } from '@/components/admin/area/lib/api';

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

// ── US1 · Alta manual o de cortesía ─────────────────────────────────────────────────────────

describe('US1: formulario de alta', () => {
  const props = {
    abierto: true,
    nombre: 'Ana Vega',
    datos: ALTA_INICIAL,
    errores: {},
    inicio: null,
    hoy: '2026-12-21',
    enviando: false,
    errorGeneral: null,
    onCambio: nada,
    onEnviar: nada,
    onCerrar: nada,
  };

  it('manual: modalidad, origen, medio, importe, motivo y fecha de cobro con etiqueta', () => {
    const html = renderToStaticMarkup(<FormularioAnualidad {...props} />);
    for (const [id, etiqueta] of [
      ['alta-plan', 'Modalidad'],
      ['alta-medio', 'Medio de pago'],
      ['alta-importe', 'Importe (€)'],
      ['alta-motivo', 'Motivo'],
    ])
      expect(html).toContain(`<label for="${id}">${etiqueta}</label>`);
    expect(html).toContain('<label for="alta-cobrado">Fecha de cobro<span class="area-opcional"> (opcional)</span></label>');
    expect(html).toContain('max="2026-12-21"');
    expect(html).toContain('<legend>Origen</legend>');
    expect(html).toContain('Registrada por administración (efectivo, Bizum o transferencia)');
    expect(html).toContain('nunca figurará como un pago en línea');
    expect(html).toContain('Empezará ahora y durará doce meses.');
  });

  it('cortesía: sin medio ni fecha de cobro y con el importe fijo en 0', () => {
    const html = renderToStaticMarkup(<FormularioAnualidad {...props} datos={{ ...ALTA_INICIAL, origen: 'cortesia' }} />);
    expect(html).not.toContain('id="alta-medio"');
    expect(html).not.toContain('id="alta-cobrado"');
    expect(html).toContain('<input id="alta-importe" readOnly="" aria-describedby="alta-importe-ayuda" value="0"/>');
    expect(html).toContain('Una cortesía no tiene importe.');
  });

  it('con una anualidad registrada, «Empezará el …» en hora peninsular', () => {
    expect(textoInicio('2027-12-21T10:32:00.000Z')).toBe('Empezará el 21/12/2027, 11:32, cuando termine la que está registrada, y durará doce meses.');
    const html = renderToStaticMarkup(<FormularioAnualidad {...props} inicio="2027-12-21T10:32:00.000Z" />);
    expect(html).toContain('Empezará el 21/12/2027, 11:32');
  });

  it('errores por campo con aria-invalid y el aviso del conflicto', () => {
    const html = renderToStaticMarkup(<FormularioAnualidad {...props} errores={{ importe: 'El importe tiene que ser mayor que cero.' }} errorGeneral="La membresía ha cambiado mientras registrabas la anualidad: revisa la fecha de inicio." />);
    expect(html).toMatch(/id="alta-importe"[^>]*aria-invalid="true"[^>]*aria-describedby="alta-importe-ayuda alta-importe-error"/);
    expect(html).toContain('<span id="alta-importe-error" class="area-error-campo">El importe tiene que ser mayor que cero.</span>');
    expect(html).toContain('role="alert">La membresía ha cambiado');
  });

  it('validación antes de enviar, con las reglas de la API', () => {
    const manual = (c: Partial<DatosAlta>) => ({ ...ALTA_INICIAL, medio: 'efectivo' as const, importe: '20', motivo: 'Cuota de la asamblea', ...c });
    expect(validarAlta(manual({}), '2026-12-21')).toEqual({});
    expect(validarAlta(manual({ medio: '' }), '2026-12-21')).toEqual({ medio: 'Elige cómo se ha cobrado.' });
    expect(validarAlta(manual({ importe: '0' }), '2026-12-21').importe).toBe('El importe tiene que ser mayor que cero.');
    expect(validarAlta(manual({ importe: '-5' }), '2026-12-21').importe).toMatch(/^Escribe el importe/);
    expect(validarAlta(manual({ importe: '2000000' }), '2026-12-21').importe).toMatch(/^El importe no puede pasar de/);
    expect(validarAlta(manual({ motivo: 'ab' }), '2026-12-21').motivo).toBe('Escribe el motivo (al menos 3 caracteres).');
    expect(validarAlta(manual({ cobrado_el: '2026-12-22' }), '2026-12-21').cobrado_el).toBe('La fecha de cobro no puede ser posterior a hoy.');
    expect(validarAlta(manual({ cobrado_el: '2020-01-15' }), '2026-12-21')).toEqual({});
    expect(validarAlta({ ...ALTA_INICIAL, origen: 'cortesia', motivo: 'Voluntaria' }, '2026-12-21')).toEqual({});
  });

  it('cuerpo del alta: céntimos, sin medio en la cortesía y el inicio mostrado', () => {
    expect(cuerpoAlta({ ...ALTA_INICIAL, medio: 'bizum', importe: '12,50', motivo: ' Cuota ', cobrado_el: '2026-12-01' }, null)).toEqual({
      plan: 'base',
      origen: 'manual',
      medio: 'bizum',
      importe_centimos: 1250,
      motivo: 'Cuota',
      cobrado_el: '2026-12-01',
      inicio_previsto: null,
    });
    expect(cuerpoAlta({ ...ALTA_INICIAL, plan: 'colaborador', origen: 'cortesia', medio: 'efectivo', importe: '9', motivo: 'Voluntaria' }, '2027-12-21T10:32:00.000Z')).toEqual({
      plan: 'colaborador',
      origen: 'cortesia',
      importe_centimos: 0,
      motivo: 'Voluntaria',
      inicio_previsto: '2027-12-21T10:32:00.000Z',
    });
  });

  it('un error 400 de la API señala su campo', () => {
    expect(campoDeError('Revisa el campo «medio de pago».')).toBe('medio');
    expect(campoDeError('Revisa el campo «fecha de cobro».')).toBe('cobrado_el');
    expect(campoDeError('Revisa el campo «modalidad».')).toBe('plan');
    expect(campoDeError('Otro error.')).toBeNull();
    expect(hoyPeninsular(new Date('2026-12-31T23:30:00Z'))).toBe('2027-01-01');
  });

  it('el origen en palabras: nunca un pago en línea si es manual (P15)', () => {
    expect(origenTexto('manual', 'efectivo')).toBe('Registrada por administración · Efectivo');
    expect(origenTexto('manual', 'transferencia')).toBe('Registrada por administración · Transferencia');
    expect(origenTexto('cortesia')).toBe('Cortesía');
    expect(origenTexto('stripe')).toBe('Pago en línea');
    expect(Object.values(ESTADOS_MEMBRESIA)).toEqual(['Sin membresía', 'Pendiente de pago', 'Activa', 'Caducada', 'Suspendida']);
  });
});

const fichaCuenta = (cambios: Partial<CuentaPanelFicha> = {}): CuentaPanelFicha => ({
  id: 3,
  nombre: 'Ana',
  apellidos: 'Vega',
  correo: 'ana@example.test',
  estado: 'activa',
  verificada: true,
  creado_en: '2026-12-01T10:00:00.000Z',
  ultimo_acceso_en: null,
  telefono: '',
  talla_camiseta: null,
  talla_sudadera: null,
  acepta_comunicaciones: false,
  visible_en_listados: false,
  condiciones_version: '2026-12',
  condiciones_aceptadas_en: '2026-12-01T10:00:00.000Z',
  correo_verificado_en: '2026-12-01T10:05:00.000Z',
  suspendida_en: null,
  motivo_suspension: null,
  baja_en: null,
  version: 1,
  sesiones_activas: 0,
  ultimas_acciones: [],
  membresia: { socio_id: null, numero: null, estado: 'sin_membresia', vigente_hasta: null, inicio_siguiente: null },
  ...cambios,
});

describe('US1: bloque «Membresía» de la ficha de la cuenta', () => {
  it('sin socio: lo explica y ofrece registrar la primera anualidad', () => {
    const html = renderToStaticMarkup(<MembresiaDeCuenta c={fichaCuenta()} onRegistrar={nada} />);
    expect(html).toContain('Sin membresía');
    expect(html).toContain('aún no es socia');
    expect(html).toContain('Registrar anualidad</button>');
  });

  it('socio vigente: número con cuatro cifras, enlace a su ficha y vigencia', () => {
    const html = renderToStaticMarkup(<MembresiaDeCuenta c={fichaCuenta({ membresia: { socio_id: 9, numero: 42, estado: 'activa', vigente_hasta: '2027-12-21T10:32:00.000Z', inicio_siguiente: '2027-12-21T10:32:00.000Z' } })} onRegistrar={nada} />);
    expect(html).toContain('<a href="/admin/area-penasagra/socios/9">Ver socio n.º 0042</a>');
    expect(html).toContain('Vigente hasta el 21/12/2027, 11:32.');
    expect(html).toContain('class="status-pill published">Activa');
  });

  it('una cuenta suspendida no admite anualidades', () => {
    const html = renderToStaticMarkup(<MembresiaDeCuenta c={fichaCuenta({ estado: 'suspendida' })} onRegistrar={nada} />);
    expect(html).not.toContain('Registrar anualidad');
    expect(html).toContain('Solo se registran anualidades de cuentas activas.');
  });
});

const anualidad = (cambios: Partial<AnualidadPanel> = {}): AnualidadPanel => ({
  id: 1,
  plan: { codigo: 'base', nombre: 'Base' },
  inicio: '2026-12-21T10:32:00.000Z',
  fin: '2027-12-21T10:32:00.000Z',
  origen: 'manual',
  medio: 'efectivo',
  importe_centimos: 2000,
  moneda: 'EUR',
  motivo: 'Cuota de la asamblea',
  cobrado_el: '2026-12-20',
  registrada_por: 'admin',
  registrada_en: '2026-12-21T10:32:00.000Z',
  vigente: true,
  revocada_en: null,
  motivo_revocacion: null,
  revocada_por: null,
  ...cambios,
});

const socio = (cambios: Partial<SocioFicha> = {}): SocioFicha => ({
  id: 9,
  cuenta_id: 3,
  numero: 1,
  nombre: 'Ana',
  apellidos: 'Vega',
  correo: 'ana@example.test',
  plan: { codigo: 'base', nombre: 'Base' },
  estado: 'activa',
  estado_cuenta: 'activa',
  alta: '2026-12-21T10:32:00.000Z',
  vencimiento: '2027-12-21T10:32:00.000Z',
  renovacion: 'manual',
  origen_alta: 'manual',
  telefono: null,
  verificada: true,
  invitacion_pendiente: false,
  vigente_hasta: '2027-12-21T10:32:00.000Z',
  inicio_siguiente: '2027-12-21T10:32:00.000Z',
  suspendido_en: null,
  motivo_suspension: null,
  version: 1,
  anualidades: [anualidad()],
  carnet_emitido_en: '2026-12-21T10:32:00.000Z',
  ultimas_acciones: [],
  ...cambios,
});

describe('US1: ficha del socio', () => {
  it('número, estado, modalidad y anualidades con el origen en palabras', () => {
    const html = renderToStaticMarkup(<VistaFichaSocio s={socio()} ahora={Date.parse('2027-01-01T00:00:00Z')} />);
    expect(html).toContain('Socio n.º 0001 · Ana Vega');
    expect(html).toContain('class="status-pill published">Activa');
    expect(html).toContain('Registrada por administración · Efectivo');
    expect(html).toContain('Cobrada el 20/12/2026');
    expect(html).toContain('20,00\u00a0€');
    expect(html).not.toContain('Pago en línea');
    expect(html).toContain('<a class="text-link" href="/admin/area-penasagra/cuentas/3">Ver la cuenta</a>');
    expect(html).toContain('aria-label="Anualidades del socio" tabindex="0"');
  });

  it('situación de cada anualidad', () => {
    const ahora = Date.parse('2027-01-01T00:00:00Z');
    expect(situacionAnualidad(anualidad(), ahora)).toBe('Vigente');
    expect(situacionAnualidad(anualidad({ vigente: false, inicio: '2027-12-21T10:32:00.000Z' }), ahora)).toBe('Próxima');
    expect(situacionAnualidad(anualidad({ vigente: false, inicio: '2025-12-21T10:32:00.000Z' }), ahora)).toBe('Terminada');
    expect(situacionAnualidad(anualidad({ vigente: false, revocada_en: '2026-12-22T09:00:00.000Z' }), ahora)).toBe('Revocada el 22/12/2026, 10:00');
  });

  it('cuenta dada de baja: sin nombre, con el aviso', () => {
    const html = renderToStaticMarkup(<VistaFichaSocio s={socio({ nombre: '', apellidos: '', estado_cuenta: 'baja', estado: 'caducada' })} />);
    expect(html).toContain('Socio n.º 0001 · Cuenta dada de baja');
    expect(html).toContain('Caducó el 21/12/2027, 11:32.');
  });
});
