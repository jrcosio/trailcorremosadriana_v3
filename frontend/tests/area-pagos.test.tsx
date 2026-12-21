/**
 * Feature 015 · Pagos de la cuota con Stripe: base del frontend (T025). Vitest corre sin jsdom:
 * se prueban las funciones puras y el marcado estático (BASE_COMUN §11).
 */
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { esFinal, esperasConsulta } from '@/area/lib/consulta';
import { destinoSeguro, INICIO_AREA, rutaAcceso } from '@/area/lib/destino';
import { rutaResultado, type MembresiaPagos, type PagoResultado, type PlanMembresia } from '@/area/lib/pagos';
import type { Membresia as DatosMembresia } from '@/area/lib/cuenta';
import Membresia, { CuerpoMembresia, estadoEnUnaLinea, modalidadInicial, textoInicio, VistaMembresia } from '@/area/pantallas/Membresia';
import { CuerpoResultado, leerRetorno, siguienteVista, sigueEsperando, type VistaResultado } from '@/area/pantallas/ResultadoPago';
import { CuerpoMisPagos, fechaDelPago, ListaPagos, rangoPagos } from '@/area/pantallas/MisPagos';
import { BloqueMembresia, HazteSocio, Renovar, VistaPagoPendiente } from '@/area/pantallas/Inicio';
import { AvisoAnulacion, avisoAnulacion, DialogoAnular } from '@/area/componentes/PagoAbierto';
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

// ── US1 · Mi membresía (T030, research R17, FR-001, FR-002, P27) ───────────────────────────

const texto = (html: string) => html.replace(/<[^>]+>/g, '').replace(/&quot;/g, '"');
const SIN_MEMBRESIA: DatosMembresia = { estado: 'sin_membresia', numero: null, plan: null, renovacion: null, vigente_hasta: null, caducada_en: null, pago_abierto_id: null };
const BASE: PlanMembresia = { codigo: 'base', nombre: 'Base', descripcion: 'Cuota básica.', importe_centimos: 2000, moneda: 'EUR', contratable: true, motivo_no_contratable: null };
const COLABORADOR: PlanMembresia = { ...BASE, codigo: 'colaborador', nombre: 'Colaborador', descripcion: '', importe_centimos: 3500 };
const DATOS: MembresiaPagos = {
  membresia: SIN_MEMBRESIA,
  pagos_disponibles: true,
  motivo_no_disponible: null,
  bloqueo: null,
  planes: [BASE, COLABORADOR],
  pago_abierto: null,
  finalidad: 'cuota_alta',
  inicio_previsto: null,
  condiciones: { version: '2027-01', aceptadas_en: '2027-01-10T09:00:00.000Z' },
};
const form = (extra: Partial<Parameters<typeof VistaMembresia>[0]['form']> = {}) => ({ elegido: null, enviando: false, error: '', onElegir: nada, onContinuar: nada, ...extra });
const vista = (datos: Partial<MembresiaPagos> = {}, f = form()) => renderToStaticMarkup(<VistaMembresia datos={{ ...DATOS, ...datos }} form={f} />);
const SIN_REEMBOLSOS = /reembols|desist|devoluci/i;

describe('Mi membresía: los cinco estados (FR-058)', () => {
  it('carga, error con Reintentar, sesión caducada que vuelve aquí, denegado y no disponible', () => {
    expect(renderToStaticMarkup(<Membresia />)).toContain('Cargando tu membresía…');
    expect(renderToStaticMarkup(<Membresia />)).toContain('<h1>Mi membresía</h1>');
    const error = renderToStaticMarkup(<CuerpoMembresia resultado={{ tipo: 'red', mensaje: 'Sin conexión.' }} form={form()} onReintentar={nada} />);
    expect(error).toContain('role="alert"');
    expect(error).toContain('>Reintentar</button>');
    const caducada = renderToStaticMarkup(<CuerpoMembresia resultado={{ tipo: 'sin_sesion', mensaje: '' }} form={form()} />);
    expect(caducada).toContain(`href="/area-penasagra/acceso?destino=${encodeURIComponent('/area-penasagra/membresia')}"`);
    expect(renderToStaticMarkup(<CuerpoMembresia resultado={{ tipo: 'denegado', mensaje: 'No.' }} form={form()} />)).toContain('No.');
    expect(renderToStaticMarkup(<CuerpoMembresia resultado={{ tipo: 'no_disponible' }} form={form()} />)).toContain('Esta sección no está disponible.');
  });
});

describe('Mi membresía: avisos y bloqueos (FR-004–FR-006, FR-047)', () => {
  it('indisponible: el motivo, sin modalidades ni botón de pago (SC-008)', () => {
    const html = vista({ pagos_disponibles: false, motivo_no_disponible: 'El alta en línea está temporalmente indisponible. La asociación puede registrar tu cuota a mano.', planes: [{ ...BASE, contratable: false }] });
    expect(texto(html)).toContain('El alta está temporalmente indisponible');
    expect(texto(html)).toContain('La asociación puede registrar tu cuota a mano.');
    expect(html).not.toContain('type="radio"');
    expect(html).not.toContain('type="submit"');
    expect(html).toContain('href="/contacto"');
  });

  it('sin verificar: el aviso con el reenvío del enlace y sin botón de pago', () => {
    const html = vista({ bloqueo: { motivo: 'sin_verificar', texto: 'Confirma tu correo para poder pagar la cuota.', hasta: null } });
    expect(texto(html)).toContain('Confirma tu correo para poder pagar la cuota.');
    expect(texto(html)).toContain('Confirma tu correo');
    expect(html).toContain('Reenviar');
    expect(html).not.toContain('type="radio"');
    expect(html).not.toContain('Continuar al pago');
  });

  it('suspendida y anualidad futura con su fecha', () => {
    const suspendida = vista({ membresia: { ...SIN_MEMBRESIA, estado: 'suspendida', numero: 3 }, bloqueo: { motivo: 'suspendida', texto: 'Tu membresía está suspendida. Contacta con la asociación.', hasta: null } });
    expect(texto(suspendida)).toContain('Tu membresía está suspendida. Contacta con la asociación.');
    expect(suspendida).toContain('href="/contacto"');
    expect(suspendida).not.toContain('type="radio"');
    const futura = vista({ bloqueo: { motivo: 'anualidad_futura', texto: 'Ya tienes pagada la cuota hasta el 21/12/2028.', hasta: '2028-12-21T10:00:00.000Z' } });
    expect(texto(futura)).toContain('Ya tienes pagada la cuota hasta el 21/12/2028.');
    expect(futura).not.toContain('type="submit"');
  });

  it('un pago sin terminar: su concepto, importe y estado, y «Consultar el estado», sin modalidades', () => {
    const pago = { id: 9, finalidad: 'cuota_alta' as const, concepto: 'Cuota anual de socio · Base · Alta', plan: { codigo: 'base' as const, nombre: 'Base' }, importe_centimos: 2000, moneda: 'EUR' as const, estado: 'pendiente' as const, estado_texto: 'Pendiente de pago', abierto: true, en_revision: false, creado_en: '2027-01-10T09:00:00.000Z', pagado_en: null, url_recibo: null, checkout_url: 'https://checkout.stripe.com/c/pay/cs_test_1' };
    const html = vista({ pago_abierto: pago, membresia: { ...SIN_MEMBRESIA, estado: 'pendiente' } });
    expect(texto(html)).toContain('Tienes un pago sin terminar');
    expect(texto(html)).toContain('Cuota anual de socio · Base · Alta · 20,00\u00a0€ · Pendiente de pago.');
    expect(html).toContain('href="/area-penasagra/pagos/resultado?pago=9"');
    expect(html).not.toContain('type="radio"');
  });
});

describe('Mi membresía: modalidades y resumen antes de pagar (FR-001, FR-002, P27)', () => {
  it('las modalidades son un grupo de radio con su importe; las no contratables, deshabilitadas con su motivo', () => {
    const html = vista({ planes: [BASE, { ...COLABORADOR, contratable: false, motivo_no_contratable: 'Esta modalidad no está disponible.' }] });
    expect(html).toContain('<fieldset class="area-opciones"><legend>Elige tu modalidad</legend>');
    expect(html.match(/type="radio"/g)).toHaveLength(2);
    expect(html).toMatch(/<input type="radio" id="modalidad-base"[^>]*aria-describedby="modalidad-base-detalle"[^>]*name="modalidad" value="base"\/>/);
    expect(html).toContain('<label for="modalidad-base">');
    expect(texto(html)).toContain('20,00\u00a0€');
    expect(html).toMatch(/id="modalidad-colaborador" disabled=""/);
    expect(html).not.toMatch(/id="modalidad-base" disabled=""/);
    expect(texto(html)).toContain('Esta modalidad no está disponible.');
    // Sin importe: «Importe pendiente de aprobación» una sola vez, sin euros inventados.
    const sinImporte = texto(vista({ planes: [{ ...COLABORADOR, importe_centimos: null, contratable: false, motivo_no_contratable: 'Importe pendiente de aprobación.' }] }));
    expect(sinImporte.match(/Importe pendiente de aprobación/g)).toHaveLength(1);
    expect(sinImporte).not.toContain('€');
    // Sin modalidad elegida no hay resumen y el botón está deshabilitado.
    expect(html).not.toContain('Resumen antes de pagar');
    expect(html).toMatch(/<button type="submit" class="button" disabled="">/);
  });

  it('con una modalidad elegida, el resumen con sus seis datos y sin textos de reembolso', () => {
    const html = vista({}, form({ elegido: 'base' }));
    const t = texto(html);
    expect(html).toContain('<h3 id="resumen-pago">Resumen antes de pagar</h3>');
    expect(html.match(/<dt>/g)).toHaveLength(6);
    expect(t).toContain('ConceptoCuota anual de socio · Base · Alta');
    expect(t).toContain('Total20,00\u00a0€');
    expect(t).toContain('PeriodicidadPago único que cubre doce meses. Sin renovación automática.');
    expect(t).toContain('EmpiezaEl día en que se confirme el pago.');
    expect(t).toContain('CobroStripe procesa el cobro; esta web no ve los datos de tu tarjeta.');
    expect(t).toContain('CondicionesAceptaste las condiciones del Área Peñasagra (versión 2027-01) el 10/01/2027.');
    expect(t).not.toMatch(SIN_REEMBOLSOS);
    expect(html).toContain('<button type="submit" class="button">');
    expect(t).toContain('Continuar al pago');
  });

  it('una renovación empieza al terminar la vigente', () => {
    const t = texto(vista({ finalidad: 'cuota_renovacion', inicio_previsto: '2027-12-21T10:32:00.000Z', membresia: { ...SIN_MEMBRESIA, estado: 'activa', numero: 42, plan: { codigo: 'base', nombre: 'Base' }, vigente_hasta: '2027-12-21T10:32:00.000Z' } }, form({ elegido: 'base' })));
    expect(t).toContain('Cuota anual de socio · Base · Renovación');
    expect(t).toContain('EmpiezaEl 21/12/2027, 11:32, cuando termina tu anualidad vigente.');
    expect(t).toContain('N.º de socio 0042 · Base · Activa hasta el 21/12/2027, 11:32.');
  });

  // US4 (T053, US4.2 y US4.3): sin vigente, la anualidad empieza el día en que se confirme.
  it('una renovación tras caducar y un alta empiezan al confirmarse el pago', () => {
    const caducada = texto(vista({ finalidad: 'cuota_renovacion', inicio_previsto: null, membresia: { ...SIN_MEMBRESIA, estado: 'caducada', numero: 42, plan: { codigo: 'base', nombre: 'Base' }, caducada_en: '2026-12-01T09:00:00.000Z' } }, form({ elegido: 'base' })));
    expect(caducada).toContain('Cuota anual de socio · Base · Renovación');
    expect(caducada).toContain('EmpiezaEl día en que se confirme el pago.');
    expect(caducada).not.toContain('cuando termina tu anualidad vigente');
    const alta = texto(vista({}, form({ elegido: 'colaborador' })));
    expect(alta).toContain('Cuota anual de socio · Colaborador · Alta');
    expect(alta).toContain('EmpiezaEl día en que se confirme el pago.');
    expect(textoInicio(null)).toBe('El día en que se confirme el pago.');
    expect(textoInicio('2027-06-30T22:00:00.000Z')).toBe('El 01/07/2027, 00:00, cuando termina tu anualidad vigente.');
  });

  it('mientras se envía: todo deshabilitado; tras un error: el aviso y «Reintentar»', () => {
    const enviando = vista({}, form({ elegido: 'base', enviando: true }));
    expect(enviando).toMatch(/<button type="submit" class="button" disabled="">/);
    expect(texto(enviando)).toContain('Abriendo la página de pago…');
    expect(enviando).toMatch(/id="modalidad-base" disabled=""/);
    const error = vista({}, form({ elegido: 'base', error: 'No se ha podido iniciar el pago. Inténtalo de nuevo.' }));
    expect(error).toContain('role="alert">No se ha podido iniciar el pago. Inténtalo de nuevo.</p>');
    expect(texto(error)).toContain('Reintentar');
  });

  it('la modalidad propuesta: la actual si se puede contratar, o la única contratable', () => {
    expect(modalidadInicial(DATOS)).toBeNull();
    expect(modalidadInicial({ ...DATOS, membresia: { ...SIN_MEMBRESIA, plan: { codigo: 'colaborador', nombre: 'Colaborador' } } })).toBe('colaborador');
    expect(modalidadInicial({ ...DATOS, planes: [BASE, { ...COLABORADOR, contratable: false }] })).toBe('base');
  });

  it('el estado en una línea', () => {
    expect(estadoEnUnaLinea(SIN_MEMBRESIA)).toBe('Aún no tienes ninguna membresía.');
    expect(estadoEnUnaLinea({ ...SIN_MEMBRESIA, estado: 'pendiente' })).toBe('Pendiente de pago.');
    expect(estadoEnUnaLinea({ ...SIN_MEMBRESIA, estado: 'caducada', caducada_en: '2027-12-21T10:32:00.000Z' })).toBe('Caducó el 21/12/2027, 11:32.');
  });
});

describe('inicio: «Hazte socio» y «Renovar» llevan a Mi membresía (SC-001)', () => {
  it('enlaces y el pago sin terminar', () => {
    const hazte = renderToStaticMarkup(<HazteSocio planes={{ tipo: 'ok', datos: { planes: [] } }} />);
    expect(hazte).toContain('<a class="button area-ir-membresia" href="/area-penasagra/membresia">Elegir modalidad</a>');
    const renovar = renderToStaticMarkup(<Renovar membresia={{ ...SIN_MEMBRESIA, estado: 'caducada', numero: 4 }} />);
    expect(renovar).toContain('href="/area-penasagra/membresia">Renovar mi cuota</a>');
    const pendiente = renderToStaticMarkup(<BloqueMembresia membresia={{ ...SIN_MEMBRESIA, estado: 'pendiente' }} />);
    expect(texto(pendiente)).toContain('Tienes un pago sin terminar');
    expect(pendiente).toContain('href="/area-penasagra/membresia">Consultar el estado</a>');
  });

  // US3 (FR-030): con el identificador del pago abierto, «Consultar el estado» abre su resultado.
  it('«Consultar el estado» abre el resultado del pago abierto, también al renovar', () => {
    const pendiente = renderToStaticMarkup(<BloqueMembresia membresia={{ ...SIN_MEMBRESIA, estado: 'pendiente', pago_abierto_id: 12 }} />);
    expect(pendiente).toContain('href="/area-penasagra/pagos/resultado?pago=12">Consultar el estado</a>');
    expect(pendiente).toContain('href="/area-penasagra/membresia">Ir a Mi membresía</a>');
    const caducada = renderToStaticMarkup(<BloqueMembresia membresia={{ ...SIN_MEMBRESIA, estado: 'caducada', numero: 4, pago_abierto_id: 13 }} />);
    expect(caducada).toContain('href="/area-penasagra/pagos/resultado?pago=13">Consultar el estado</a>');
    expect(texto(caducada)).toContain('Renovar mi cuota');
    expect(caducada.indexOf('Tienes un pago sin terminar')).toBeLessThan(caducada.indexOf('Renovar mi cuota'));
    const activa = renderToStaticMarkup(<BloqueMembresia membresia={{ ...SIN_MEMBRESIA, estado: 'activa', numero: 4, pago_abierto_id: 14 }} />);
    expect(activa).toContain('href="/area-penasagra/pagos/resultado?pago=14">Consultar el estado</a>');
    expect(activa).toContain('Cargando tu carnet');
    // Sin pago abierto, nada cambia; suspendida no lo muestra (no puede pagar).
    expect(renderToStaticMarkup(<BloqueMembresia membresia={{ ...SIN_MEMBRESIA, estado: 'activa', numero: 4 }} />)).not.toContain('pago sin terminar');
    expect(renderToStaticMarkup(<BloqueMembresia membresia={{ ...SIN_MEMBRESIA, estado: 'suspendida', pago_abierto_id: 15 }} />)).not.toContain('pago sin terminar');
  });
});

// ── US3 · Resultado del pago (T046, research R10 y R17, FR-027–FR-032, FR-040) ─────────────

const PAGO: PagoResultado = {
  id: 42,
  finalidad: 'cuota_alta',
  concepto: 'Cuota anual de socio · Base · Alta',
  plan: { codigo: 'base', nombre: 'Base' },
  importe_centimos: 2000,
  moneda: 'EUR',
  estado: 'pendiente',
  estado_texto: 'Pendiente de pago',
  abierto: true,
  en_revision: false,
  creado_en: '2027-01-10T09:00:00.000Z',
  pagado_en: null,
  url_recibo: null,
  checkout_url: 'https://checkout.stripe.com/c/pay/cs_test_1',
  membresia: null,
};
const PAGADO: PagoResultado = {
  ...PAGO,
  estado: 'pagado',
  estado_texto: 'Pagado',
  abierto: false,
  pagado_en: '2027-01-10T09:01:00.000Z',
  checkout_url: null,
  url_recibo: 'https://pay.stripe.com/receipts/prueba',
  membresia: { numero: 7, vigente_hasta: '2028-01-10T09:01:00.000Z' },
};

function resultado(vista: VistaResultado, cancelado = false, id: number | null = 42) {
  return renderToStaticMarkup(<CuerpoResultado vista={vista} id={id} cancelado={cancelado} onReintentar={nada} />);
}
const conPago = (pago: PagoResultado, agotado = false): VistaResultado => ({ tipo: 'pago', pago, agotado });

describe('resultado del pago: la dirección de vuelta (FR-031)', () => {
  it('lee el pago y la cancelación; cualquier otro valor no es un pago', () => {
    expect(leerRetorno('?pago=42')).toEqual({ id: 42, cancelado: false });
    expect(leerRetorno('?pago=42&cancelado=1')).toEqual({ id: 42, cancelado: true });
    expect(leerRetorno('?pago=42&cancelado=0')).toEqual({ id: 42, cancelado: false });
    for (const consulta of ['', '?pago=', '?pago=abc', '?pago=0', '?pago=-1', '?pago=1.5', '?pago=1e3', `?pago=${'9'.repeat(18)}`, `?pago=${'9'.repeat(19)}`]) expect(leerRetorno(consulta).id).toBeNull();
  });
});

describe('resultado del pago: qué se ve tras cada respuesta (R10)', () => {
  it('un fallo pasajero no oculta el pago; sin pago aún, error con Reintentar', () => {
    const pendiente = conPago(PAGO);
    expect(siguienteVista({ tipo: 'carga' }, { tipo: 'ok', datos: PAGO })).toEqual(pendiente);
    expect(siguienteVista(pendiente, { tipo: 'red', mensaje: 'Sin conexión.' })).toBe(pendiente);
    expect(siguienteVista({ tipo: 'carga' }, { tipo: 'red', mensaje: 'Sin conexión.' })).toEqual({ tipo: 'error', mensaje: 'Sin conexión.' });
    expect(siguienteVista(pendiente, { tipo: 'no_disponible' })).toEqual({ tipo: 'no_encontrado' });
    expect(siguienteVista(pendiente, { tipo: 'sin_sesion', mensaje: 'Entra.' })).toEqual({ tipo: 'sin_sesion' });
  });

  it('se espera solo con el pago abierto, sin cancelar y sin agotar la espera', () => {
    expect(sigueEsperando(conPago(PAGO), false)).toBe(true);
    expect(sigueEsperando(conPago({ ...PAGO, estado: 'procesando' }), false)).toBe(true);
    expect(sigueEsperando(conPago(PAGO), true)).toBe(false);
    expect(sigueEsperando(conPago(PAGO, true), false)).toBe(false);
    expect(sigueEsperando(conPago(PAGADO), false)).toBe(false);
    expect(sigueEsperando({ tipo: 'carga' }, false)).toBe(false);
    expect(sigueEsperando({ tipo: 'error', mensaje: 'x' }, false)).toBe(false);
  });
});

describe('resultado del pago: sus estados (FR-027, FR-028, FR-032, FR-040)', () => {
  it('carga, error con Reintentar y acceso denegado', () => {
    expect(texto(resultado({ tipo: 'carga' }))).toContain('Consultando tu pago…');
    const error = resultado({ tipo: 'error', mensaje: 'No se ha podido conectar.' });
    expect(error).toContain('role="alert"');
    expect(texto(error)).toContain('Reintentar');
    expect(texto(resultado({ tipo: 'denegado', mensaje: 'No puedes ver esto.' }))).toContain('No puedes ver esto.');
  });

  it('sesión caducada: al entrar vuelve a este mismo resultado, con su cancelación', () => {
    expect(resultado({ tipo: 'sin_sesion' })).toContain(`href="/area-penasagra/acceso?destino=${encodeURIComponent('/area-penasagra/pagos/resultado?pago=42').replace(/&/g, '&amp;')}"`);
    expect(resultado({ tipo: 'sin_sesion' }, true)).toContain(`href="/area-penasagra/acceso?destino=${encodeURIComponent('/area-penasagra/pagos/resultado?pago=42&cancelado=1')}"`);
  });

  it('«Verificando el pago» en una región aria-live="polite", sin enlaces que activen nada', () => {
    const html = resultado(conPago(PAGO));
    expect(html).toMatch(/<div class="area-resultado" aria-live="polite"><section class="area-formulario area-resultado-pago" aria-labelledby="resultado-pago">/);
    expect(html).toContain('<h2 id="resultado-pago" tabindex="-1">Verificando el pago</h2>');
    expect(texto(html)).toContain('Cuota anual de socio · Base · Alta · 20,00\u00a0€');
    expect(html).not.toContain('<a ');
    expect(html).not.toContain('checkout.stripe.com');
    expect(texto(resultado(conPago({ ...PAGO, estado: 'procesando', estado_texto: 'Procesando' })))).toContain('Verificando el pago');
  });

  it('«Pago confirmado»: número, modalidad, vigencia, importe y enlaces al carnet, a Mis pagos y al recibo', () => {
    const html = resultado(conPago(PAGADO));
    expect(html).toContain('<h2 id="resultado-pago" tabindex="-1">Pago confirmado</h2>');
    expect(texto(html)).toContain('Ya eres socio de la Asociación Peñasagra.');
    expect(html).toContain('<dt>N.º de socio</dt><dd>0007</dd>');
    expect(html).toContain('<dt>Modalidad</dt><dd>Base</dd>');
    expect(html).toContain('<dt>Vigente hasta</dt><dd>10/01/2028, 10:01</dd>');
    expect(html).toContain('<dt>Importe pagado</dt><dd>20,00\u00a0€</dd>');
    expect(html).toContain('<a class="button" href="/area-penasagra">Ver mi carnet</a>');
    expect(html).toContain('href="/area-penasagra/pagos">Ver mis pagos</a>');
    expect(html).toMatch(/href="https:\/\/pay\.stripe\.com\/receipts\/prueba" target="_blank" rel="noopener noreferrer" aria-label="Ver recibo \(se abre en otra pestaña\)">.*Ver recibo<\/a>/);
    expect(texto(html)).not.toMatch(/factura/i);
    const renovacion = resultado(conPago({ ...PAGADO, finalidad: 'cuota_renovacion', url_recibo: null }));
    expect(texto(renovacion)).toContain('Hemos renovado tu cuota.');
    expect(renovacion).not.toContain('Ver recibo');
  });

  it('cobrado y en revisión: nunca como alta (FR-040)', () => {
    const html = resultado(conPago({ ...PAGADO, en_revision: true, membresia: null, estado_texto: 'Pagado · en revisión' }));
    expect(html).toContain('<h2 id="resultado-pago" tabindex="-1">Pago recibido y en revisión</h2>');
    expect(texto(html)).toContain('no cuenta como alta ni como renovación');
    expect(texto(html)).not.toContain('Pago confirmado');
    expect(texto(html)).not.toContain('Ya eres socio');
    expect(html).toContain('href="/area-penasagra/pagos">Ver mis pagos</a>');
  });

  it('«Pago no completado» con cancelado=1 mientras sigue abierto, sin esperar ni activar nada (FR-032)', () => {
    const html = resultado(conPago(PAGO), true);
    expect(html).toContain('<h2 id="resultado-pago" tabindex="-1">Pago no completado</h2>');
    expect(texto(html)).toContain('No has terminado el pago en Stripe y no se ha activado nada.');
    // US6 (P26): con las acciones del pago abierto, sin otro botón principal.
    expect(texto(html)).toContain('Continuar el pago');
    expect(texto(html)).toContain('Anularlo');
    expect(html).not.toContain('<a class="button" href="/area-penasagra/membresia">');
    // Un pago ya cobrado se muestra como tal aunque la dirección diga cancelado.
    expect(texto(resultado(conPago(PAGADO), true))).toContain('Pago confirmado');
  });

  it('caducado, anulado o fallido: «Pago no completado» y empezar otro', () => {
    for (const estado of ['expirado', 'cancelado', 'fallido'] as const) {
      const html = resultado(conPago({ ...PAGO, estado, abierto: false, checkout_url: null }));
      expect(html).toContain('<h2 id="resultado-pago" tabindex="-1">Pago no completado</h2>');
      expect(texto(html)).toContain('Puedes empezar otro desde Mi membresía.');
    }
  });

  it('«Sigue pendiente de confirmar» con el correo prometido, Mis pagos y el inicio (FR-027)', () => {
    const html = resultado(conPago(PAGO, true));
    expect(html).toContain('<h2 id="resultado-pago" tabindex="-1">Sigue pendiente de confirmar</h2>');
    expect(texto(html)).toContain('Te enviaremos un correo cuando se confirme');
    expect(html).toContain('<a class="button" href="/area-penasagra/pagos">Ver mis pagos</a>');
    expect(html).toContain('href="/area-penasagra">Volver al inicio del área</a>');
  });

  it('reembolsos y disputas: el estado en palabras', () => {
    const html = resultado(conPago({ ...PAGADO, estado: 'reembolsado', estado_texto: 'Reembolsado', membresia: null }));
    expect(html).toContain('<h2 id="resultado-pago" tabindex="-1">Estado del pago</h2>');
    expect(texto(html)).toContain('Reembolsado.');
  });

  it('«No encontramos ese pago» para uno ajeno, inexistente o una dirección sin pago', () => {
    const html = resultado({ tipo: 'no_encontrado' }, false, null);
    expect(texto(html)).toContain('No encontramos ese pago');
    expect(html).toContain('href="/area-penasagra/pagos">Ver mis pagos</a>');
    expect(resultado({ tipo: 'sin_sesion' }, false, null)).toContain(`destino=${encodeURIComponent('/area-penasagra/pagos')}`);
  });
});

// ── US5 · Mis pagos (T059, research R17, FR-038, FR-039) ───────────────────────────────────

describe('Mis pagos: la lista (FR-038)', () => {
  const COBRADO = { ...PAGADO, id: 3 } as const;
  const ABIERTO = { ...PAGO, id: 4, concepto: 'Cuota anual de socio · Base · Renovación', finalidad: 'cuota_renovacion' as const };
  const CADUCADO = { ...PAGO, id: 2, estado: 'expirado' as const, estado_texto: 'Caducado', abierto: false, checkout_url: null, creado_en: '2026-12-01T09:00:00.000Z' };
  const pagina = (pagos = [ABIERTO, COBRADO, CADUCADO], total = pagos.length) => ({ total, pagos });

  it('fecha, concepto, importe y estado en palabras de cada pago', () => {
    const html = renderToStaticMarkup(<ListaPagos pagina={pagina()} desplazamiento={0} />);
    expect(html.match(/<li class="area-pago-fila">/g)).toHaveLength(3);
    expect(html).toContain('<h3>Cuota anual de socio · Base · Renovación</h3>');
    expect(html).toContain('<dt>Fecha</dt><dd>10/01/2027, 10:01</dd>');
    expect(html).toContain('<dt>Importe</dt><dd>20,00\u00a0€</dd>');
    expect(html).toContain('<dt>Estado</dt><dd>Pagado</dd>');
    expect(html).toContain('<dt>Estado</dt><dd>Caducado</dd>');
    expect(texto(html)).toContain('Pagos 1–3 de 3');
    expect(fechaDelPago(CADUCADO)).toBe('01/12/2026, 10:00');
    expect(fechaDelPago(COBRADO)).toBe('10/01/2027, 10:01');
  });

  it('«Ver recibo» solo con recibo, en otra pestaña y sin enviar la dirección de origen; nunca «factura» (FR-039)', () => {
    const html = renderToStaticMarkup(<ListaPagos pagina={pagina()} desplazamiento={0} />);
    expect(html.match(/Ver recibo<\/a>/g)).toHaveLength(1);
    expect(html).toMatch(/<a class="text-link" href="https:\/\/pay\.stripe\.com\/receipts\/prueba" target="_blank" rel="noopener noreferrer" aria-label="Ver recibo: Cuota anual de socio · Base · Alta, 10\/01\/2027, 10:01 \(se abre en otra pestaña\)">/);
    expect(texto(html)).not.toMatch(/factura/i);
    // El abierto enlaza a su resultado; los cerrados, a nada más.
    expect(html).toContain('<a class="text-link" href="/area-penasagra/pagos/resultado?pago=4">Consultar el estado</a>');
    expect(html.match(/Consultar el estado/g)).toHaveLength(1);
    expect(html).not.toContain('checkout.stripe.com');
  });

  it('paginación: rango, «Más recientes» y «Más antiguos» solo cuando hay más', () => {
    const una = renderToStaticMarkup(<ListaPagos pagina={pagina()} desplazamiento={0} />);
    expect(una).not.toContain('area-paginacion');
    const primera = renderToStaticMarkup(<ListaPagos pagina={pagina(Array.from({ length: 20 }, (_, i) => ({ ...CADUCADO, id: 100 + i })), 45)} desplazamiento={0} />);
    expect(texto(primera)).toContain('Pagos 1–20 de 45');
    expect(primera).toContain('<nav class="area-paginacion" aria-label="Páginas de Mis pagos">');
    expect(primera).toMatch(/<button type="button" class="button secondary" disabled="">.*Más recientes<\/button>/);
    expect(primera).toMatch(/<button type="button" class="button secondary">Más antiguos/);
    const ultima = renderToStaticMarkup(<ListaPagos pagina={pagina(Array.from({ length: 5 }, (_, i) => ({ ...CADUCADO, id: 200 + i })), 45)} desplazamiento={40} />);
    expect(texto(ultima)).toContain('Pagos 41–45 de 45');
    expect(ultima).toMatch(/<button type="button" class="button secondary" disabled="">Más antiguos/);
    expect(rangoPagos(3, 2, 1)).toBe('Pago 3 de 3');
  });
});

describe('Mis pagos: vacía y los cinco estados (FR-058)', () => {
  const cuerpo = (resultado: Parameters<typeof CuerpoMisPagos>[0]['resultado']) => renderToStaticMarkup(<CuerpoMisPagos resultado={resultado} desplazamiento={0} onReintentar={nada} />);

  it('sin pagos: «Aún no has hecho ningún pago» y el enlace a Mi membresía', () => {
    const html = cuerpo({ tipo: 'ok', datos: { total: 0, pagos: [] } });
    expect(texto(html)).toContain('Aún no has hecho ningún pago');
    expect(html).toContain('<a class="button" href="/area-penasagra/membresia">Ir a Mi membresía</a>');
  });

  it('carga, error con Reintentar, sesión caducada que vuelve aquí, denegado y no disponible', () => {
    expect(texto(cuerpo(null))).toContain('Cargando tus pagos…');
    const error = cuerpo({ tipo: 'red', mensaje: 'Sin conexión.' });
    expect(error).toContain('role="alert"');
    expect(texto(error)).toContain('Reintentar');
    expect(cuerpo({ tipo: 'sin_sesion', mensaje: 'Entra.' })).toContain(`href="/area-penasagra/acceso?destino=${encodeURIComponent('/area-penasagra/pagos')}"`);
    expect(texto(cuerpo({ tipo: 'denegado', mensaje: 'No puedes ver esto.' }))).toContain('No puedes ver esto.');
    expect(texto(cuerpo({ tipo: 'no_disponible' }))).toContain('Esta sección no está disponible.');
  });

  it('se llega desde Mi membresía y desde el resumen del perfil del inicio (R17)', () => {
    expect(vista()).toContain('<a class="text-link" href="/area-penasagra/pagos">Ver mis pagos</a>');
  });
});

// ── US6 · Retomar o anular un pago sin terminar (T066, P26, research R11 y R17) ───────────────

describe('pago sin terminar: continuar o anular (US6.1, FR-033, SC-009)', () => {
  const ABIERTO = { ...PAGO, id: 9 };
  const botones = (html: string) => [...html.matchAll(/<button[^>]*>(.*?)<\/button>/g)].map((m) => texto(m[1]));

  it('Mi membresía: modalidad e importe, «Continuar el pago», «Anularlo» con diálogo y «Consultar el estado»', () => {
    const html = vista({ pago_abierto: ABIERTO, membresia: { ...SIN_MEMBRESIA, estado: 'pendiente' } });
    expect(texto(html)).toContain('Cuota anual de socio · Base · Alta · 20,00\u00a0€ · Pendiente de pago.');
    expect(botones(html)).toEqual(['Continuar el pago', 'Anularlo']);
    expect(html).toMatch(/<button type="button" class="button secondary" aria-haspopup="dialog">.*Anularlo<\/button>/);
    expect(html).toContain('<a class="text-link" href="/area-penasagra/pagos/resultado?pago=9">Consultar el estado</a>');
    // El diálogo no se pinta hasta pulsar «Anularlo»; tampoco las modalidades.
    expect(html).not.toContain('role="dialog"');
    expect(html).not.toContain('type="radio"');
  });

  it('solo un pago pendiente se anula y solo una página https se continúa', () => {
    const procesando = vista({ pago_abierto: { ...ABIERTO, estado: 'procesando', estado_texto: 'Procesando' } });
    expect(botones(procesando)).toEqual(['Continuar el pago']);
    const sinPagina = vista({ pago_abierto: { ...ABIERTO, checkout_url: 'http://checkout.example/pagar' } });
    expect(botones(sinPagina)).toEqual(['Anularlo']);
  });

  it('el diálogo: título, qué pasa al anular, «Volver» y «Anular el pago»', () => {
    const html = renderToStaticMarkup(<DialogoAnular abierto enviando={false} error="" onConfirmar={nada} onCerrar={nada} />);
    expect(html).toContain('role="dialog" aria-modal="true"');
    expect(texto(html)).toContain('¿Anular este pago?');
    expect(texto(html)).toContain('Cerraremos la operación en Stripe y podrás empezar otro pago. Si ya lo habías completado, se confirmará en lugar de anularse.');
    expect(botones(html)).toEqual(['Volver', 'Anular el pago']);
    expect(html).not.toMatch(SIN_REEMBOLSOS);
    expect(renderToStaticMarkup(<DialogoAnular abierto={false} enviando={false} error="" onConfirmar={nada} onCerrar={nada} />)).toBe('');
  });

  it('mientras se anula, el botón ocupado; si Stripe no responde, el error anunciado y «Reintentar» (US6.4)', () => {
    const enviando = renderToStaticMarkup(<DialogoAnular abierto enviando error="" onConfirmar={nada} onCerrar={nada} />);
    expect(enviando).toMatch(/<button type="button" class="button" disabled="" aria-busy="true">Anulando…<\/button>/);
    const error = renderToStaticMarkup(<DialogoAnular abierto enviando={false} error="No se ha podido anular el pago. Inténtalo de nuevo." onConfirmar={nada} onCerrar={nada} />);
    expect(error).toContain('<p class="error-message" role="alert">No se ha podido anular el pago. Inténtalo de nuevo.</p>');
    expect(botones(error)).toEqual(['Volver', 'Reintentar']);
  });

  it('el resultado de anular, en palabras del servidor (US6.2, US6.3)', () => {
    expect(avisoAnulacion({ ...PAGO, estado: 'cancelado', estado_texto: 'Anulado', abierto: false })).toBe('Pago anulado. Ya puedes empezar otro.');
    expect(avisoAnulacion({ ...PAGO, estado: 'expirado', estado_texto: 'Caducado', abierto: false })).toBe('Stripe ya había cerrado este pago sin cobrarlo. Ya puedes empezar otro.');
    expect(avisoAnulacion(PAGADO)).toBe('Este pago ya se había completado, así que no se ha anulado. Su estado: Pagado.');
  });

  it('el aviso se anuncia en una región de estado y puede recibir el foco', () => {
    expect(renderToStaticMarkup(<AvisoAnulacion aviso="" />)).toBe('<div class="area-aviso-anulacion" role="status"></div>');
    const html = vista({}, form());
    expect(html).toContain('<div class="area-aviso-anulacion" role="status"></div>');
    const conAviso = renderToStaticMarkup(<VistaMembresia datos={DATOS} form={form()} aviso="Pago anulado. Ya puedes empezar otro." />);
    expect(conAviso).toContain('<div class="area-aviso-anulacion" role="status"><p tabindex="-1" class="success-message">Pago anulado. Ya puedes empezar otro.</p></div>');
    // Tras anular vuelven las modalidades.
    expect(conAviso).toContain('type="radio"');
  });

  it('el resultado con cancelado=1: las mismas acciones; uno ya cerrado, sin ellas', () => {
    const abierto = resultado(conPago(PAGO), true);
    expect(botones(abierto)).toEqual(['Continuar el pago', 'Anularlo']);
    expect(abierto).toContain('href="/area-penasagra/pagos">Ver mis pagos</a>');
    expect(abierto).toContain('Volver al inicio del área</a>');
    const anulado = resultado(conPago({ ...PAGO, estado: 'cancelado', estado_texto: 'Anulado', abierto: false, checkout_url: null }), true);
    expect(botones(anulado)).toEqual([]);
    expect(anulado).toContain('<a class="button" href="/area-penasagra/membresia">Ir a Mi membresía</a>');
  });

  it('el inicio: sin cargar, «Consultar el estado»; cargado, modalidad, importe y las dos acciones (US6.1)', () => {
    const sinCargar = renderToStaticMarkup(<VistaPagoPendiente pagoId={9} />);
    expect(sinCargar).toContain('<a class="button" href="/area-penasagra/pagos/resultado?pago=9">Consultar el estado</a>');
    expect(botones(sinCargar)).toEqual([]);
    const cargado = renderToStaticMarkup(<VistaPagoPendiente pagoId={9} pago={ABIERTO} />);
    expect(texto(cargado)).toContain('Cuota anual de socio · Base · Alta · 20,00\u00a0€ · Pendiente de pago.');
    expect(botones(cargado)).toEqual(['Continuar el pago', 'Anularlo']);
    expect(cargado).toContain('<a class="text-link" href="/area-penasagra/pagos/resultado?pago=9">Consultar el estado</a>');
    // Si al cargarlo ya no está abierto, como sin cargar.
    expect(botones(renderToStaticMarkup(<VistaPagoPendiente pagoId={9} pago={{ ...ABIERTO, abierto: false }} />))).toEqual([]);
  });

  it('el inicio tras anular: el aviso, «Ir a Mi membresía» y «Ver el resultado»', () => {
    const html = renderToStaticMarkup(<VistaPagoPendiente pagoId={9} pago={ABIERTO} aviso="Pago anulado. Ya puedes empezar otro." />);
    expect(texto(html)).toContain('Pago de la cuota');
    expect(texto(html)).not.toContain('Tienes un pago sin terminar');
    expect(html).toContain('role="status"><p tabindex="-1" class="success-message">Pago anulado. Ya puedes empezar otro.</p>');
    expect(html).toContain('<a class="button" href="/area-penasagra/membresia">Ir a Mi membresía</a>');
    expect(html).toContain('<a class="text-link" href="/area-penasagra/pagos/resultado?pago=9">Ver el resultado</a>');
    expect(botones(html)).toEqual([]);
  });
});
