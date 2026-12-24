/**
 * Feature 015 · Pagos de la cuota con Stripe: base del frontend (T025). Vitest corre sin jsdom:
 * se prueban las funciones puras y el marcado estático (BASE_COMUN §11).
 */
import { afterEach, describe, expect, it, vi } from 'vitest';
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
import { euros } from '@/area/lib/formato';
import { pedirPanel, type AnualidadPanel, type CuentaPanelFicha, type EstadoPagos, type IncidenciaPago, type PagoFicha, type PagoFila, type PlanPanel, type ResumenArea, type ResumenCuotas } from '@/components/admin/area/lib/api';
import { avisoConflicto, AYUDA_PRECIO_UNICO, CONFLICTO_PLAN, CONFLICTO_VERSION_API, cuerpoPlan, ERROR_PRECIO, formularioDePlan, NOTA_PAGO_EN_LINEA, validarPlan, VistaEditorPlan } from '@/components/admin/area/EditorPlan';
import { clasePago, esperadoRecibido, ESTADOS_PAGOS, nombreAccion } from '@/components/admin/area/lib/formato';
import { cobradoDistinto, DialogoExportarPagos, errorFiltrosPagos, FiltroCuenta, FiltrosListaPagos, filtrosPagosDeUrl, hayFiltrosPagos, nombreArchivoPagos, parametrosDePagos, SIN_FILTROS_PAGOS, TablaPagos, textoExportarPagos, urlDePagos, type FiltrosPagos } from '@/components/admin/area/Pagos';
import { VistaFichaPago } from '@/components/admin/area/FichaPago';
import { DialogoResolver, errorNota, filtrosIncidenciasDeUrl, parametrosDeIncidencias, TablaIncidencias, textoConflicto } from '@/components/admin/area/Incidencias';
import { CuotasDelPeriodo, enlaceCuotas, VistaResumen } from '@/components/admin/area/Resumen';
import { errorFiltros, FiltroAdministracion, filtrosDeUrl, parametrosDeFiltros } from '@/components/admin/area/Socios';
import { TablaAnualidades } from '@/components/admin/area/FichaSocio';
import { MembresiaDeCuenta } from '@/components/admin/area/FichaCuenta';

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
      cobro_fallido: 'Cobro fallido',
      disputa_perdida: 'Disputa perdida',
    });
  });

  it('concepto', () => {
    expect(concepto('Base', 'cuota_alta')).toBe('Cuota anual de socio · Base · Alta');
    expect(concepto('Colaborador', 'cuota_renovacion')).toBe('Cuota anual de socio · Colaborador · Renovación');
    expect(concepto(null, 'cuota_alta')).toBe('Cuota anual de socio · Alta');
  });
});

describe('panel: secciones del Área Peñasagra (feature 015, research R18)', () => {
  it('orden Resumen, Socios, Cuentas, Cuotas y pagos, Incidencias, Planes y Auditoría (la 017 añade dos al final; la 018, Empresas y ventajas; la 019, Vinculaciones; la 020, Quedadas y Organizadores; la 021, Rutas; la 022, Campañas y Pedidos; la 023, Publicaciones; la 024, Comunicaciones)', () => {
    expect(SECCIONES_AREA.map((s) => s.menu).filter((m) => !['Empresas y ventajas', 'Campañas', 'Pedidos', 'Publicaciones', 'Vinculaciones', 'Quedadas', 'Rutas', 'Organizadores'].includes(m)).slice(0, 7)).toEqual(['Resumen', 'Socios', 'Cuentas', 'Cuotas y pagos', 'Incidencias', 'Planes', 'Auditoría']);
    expect(CON_FICHA).toEqual(['socios', 'cuentas', 'pagos', 'planes', 'ventajas', 'campanas', 'pedidos', 'publicaciones', 'vinculaciones', 'quedadas', 'rutas', 'comunicaciones', 'ajustes']);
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
const BASE: PlanMembresia = { codigo: 'base', nombre: 'Base', descripcion: 'Cuota básica.', importe_centimos: 2000, moneda: 'EUR', contratable: true, motivo_no_contratable: null, renovaciones: ['manual'] };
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
  // Feature 016: sin renovación automática todo sigue como en la 015 (`area-renovacion.test.tsx`).
  renovacion: { modo: 'manual', estado: 'ninguna', plan: null, importe_centimos: null, proximo_cargo_en: null, periodo_fin: null, proximo_intento_en: null, motivo: null, motivo_texto: null, desactivada_en: null, checkout_url: null, version: 0, acciones: [] },
  automatica: { disponible: true, motivo: null, primer_cargo_en: null, siguiente_cargo_en: null },
};
const form = (extra: Partial<Parameters<typeof VistaMembresia>[0]['form']> = {}) => ({ elegido: null, renovacion: 'manual' as const, acepta: false, faltaAceptar: false, enviando: false, error: '', onElegir: nada, onRenovacion: nada, onAceptar: nada, onContinuar: nada, ...extra });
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
    const pago = { id: 9, finalidad: 'cuota_alta' as const, concepto: 'Cuota anual de socio · Base · Alta', plan: { codigo: 'base' as const, nombre: 'Base' }, renovacion: 'manual' as const, reembolsado_centimos: 0, importe_centimos: 2000, moneda: 'EUR' as const, estado: 'pendiente' as const, estado_texto: 'Pendiente de pago', abierto: true, en_revision: false, creado_en: '2027-01-10T09:00:00.000Z', pagado_en: null, url_recibo: null, checkout_url: 'https://checkout.stripe.com/c/pay/cs_test_1' };
    const html = vista({ pago_abierto: pago, membresia: { ...SIN_MEMBRESIA, estado: 'pendiente' } });
    expect(texto(html)).toContain('Tienes un pago sin terminar');
    expect(texto(html)).toContain('Cuota anual de socio · Base · Alta · 20,00\u00a0€ · Pendiente de pago.');
    expect(html).toContain('href="/area-penasagra/pagos/resultado?pago=9"');
    expect(html).not.toContain('type="radio"');
    // Convergencia T107 (FR-030, US9.7): con los pagos nuevos desactivados o la membresía
    // suspendida, el pago abierto se sigue pudiendo continuar o anular.
    const desactivados = vista({ pago_abierto: pago, pagos_disponibles: false, motivo_no_disponible: 'El alta en línea está temporalmente indisponible.', membresia: { ...SIN_MEMBRESIA, estado: 'pendiente' } });
    const suspendida = vista({ pago_abierto: pago, membresia: { ...SIN_MEMBRESIA, estado: 'suspendida', numero: 3 }, bloqueo: { motivo: 'suspendida', texto: 'Tu membresía está suspendida. Contacta con la asociación.', hasta: null } });
    for (const h of [desactivados, suspendida]) {
      expect(texto(h)).toContain('Tienes un pago sin terminar');
      expect(h).toContain('Continuar el pago');
      expect(h).toContain('Anularlo');
      expect(h).not.toContain('type="radio"');
    }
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
    // Sin pago abierto, nada cambia.
    expect(renderToStaticMarkup(<BloqueMembresia membresia={{ ...SIN_MEMBRESIA, estado: 'activa', numero: 4 }} />)).not.toContain('pago sin terminar');
    // Suspendida: no puede empezar otro, pero el que tenía abierto se consulta (convergencia T107).
    const suspendida = renderToStaticMarkup(<BloqueMembresia membresia={{ ...SIN_MEMBRESIA, estado: 'suspendida', numero: 4, pago_abierto_id: 15 }} />);
    expect(suspendida).toContain('href="/area-penasagra/pagos/resultado?pago=15">Consultar el estado</a>');
    expect(suspendida.indexOf('Tienes un pago sin terminar')).toBeLessThan(suspendida.indexOf('suspendida'));
    expect(renderToStaticMarkup(<BloqueMembresia membresia={{ ...SIN_MEMBRESIA, estado: 'suspendida', numero: 4 }} />)).not.toContain('pago sin terminar');
  });
});

// ── US3 · Resultado del pago (T046, research R10 y R17, FR-027–FR-032, FR-040) ─────────────

const PAGO: PagoResultado = {
  id: 42,
  finalidad: 'cuota_alta',
  concepto: 'Cuota anual de socio · Base · Alta',
  plan: { codigo: 'base', nombre: 'Base' },
  renovacion: 'manual',
  reembolsado_centimos: 0,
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
  pedido: null,
};
const PAGADO: PagoResultado = {
  ...PAGO,
  estado: 'pagado',
  estado_texto: 'Pagado',
  abierto: false,
  pagado_en: '2027-01-10T09:01:00.000Z',
  checkout_url: null,
  url_recibo: 'https://pay.stripe.com/receipts/prueba',
  membresia: { numero: 7, vigente_hasta: '2028-01-10T09:01:00.000Z', alta: true },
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
    const renovacion = resultado(conPago({ ...PAGADO, finalidad: 'cuota_renovacion', url_recibo: null, membresia: { numero: 7, vigente_hasta: '2028-01-10T09:01:00.000Z', alta: false } }));
    expect(texto(renovacion)).toContain('Hemos renovado tu cuota.');
    expect(renovacion).not.toContain('Ver recibo');
    // Convergencia T109 (FR-010): iniciado como alta, pero un alta manual llegó antes del cobro:
    // la página dice lo mismo que el correo, renovación.
    const trasManual = texto(resultado(conPago({ ...PAGADO, finalidad: 'cuota_alta', membresia: { numero: 7, vigente_hasta: '2028-01-10T09:01:00.000Z', alta: false } })));
    expect(trasManual).toContain('Hemos renovado tu cuota.');
    expect(trasManual).not.toContain('Ya eres socio');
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

// ── US7 · Panel: cuotas y pagos, ficha del pago e incidencias (T074, FR-041–FR-046, FR-058) ──

afterEach(() => {
  vi.unstubAllGlobals();
});

const BASE_URL = 'https://example.test';
const ordenados = (consulta: string) => [...new URLSearchParams(consulta)].sort(([a], [b]) => a.localeCompare(b));

const FILA: PagoFila = {
  id: 12,
  persona: { cuenta_id: 7, nombre: 'Ana Vega', numero_socio: 42, estado_cuenta: 'activa' },
  plan: { codigo: 'base', nombre: 'Base' },
  finalidad: 'cuota_renovacion',
  concepto: 'Cuota anual de socio · Base · Renovación',
  renovacion: 'manual',
  importe_centimos: 2000,
  cobrado_centimos: 2000,
  moneda: 'EUR',
  reembolsado_centimos: 0,
  estado: 'pagado',
  estado_texto: 'Pagado',
  creado_en: '2026-12-21T10:00:00Z',
  pagado_en: '2026-12-21T10:05:00Z',
  incidencia_abierta: false,
  en_revision: false,
  modo_real: false,
};

const TODOS_PAGOS: FiltrosPagos = {
  q: 'Ana Vega',
  estado: 'en_revision',
  finalidad: 'cuota_alta',
  plan: 'colaborador',
  renovacion: 'automatica',
  con_incidencia: 'true',
  desde: '2026-01-01',
  hasta: '2026-01-31',
  pagado_desde: '2026-01-02',
  pagado_hasta: '2028-02-29',
  cuenta: '7',
  desplazamiento: 50,
};

describe('US7: filtros del listado de pagos en la dirección (R16)', () => {
  it('ida y vuelta: urlDePagos → filtrosPagosDeUrl devuelve lo mismo', () => {
    const url = new URL(urlDePagos(TODOS_PAGOS), BASE_URL);
    expect(url.pathname).toBe('/admin/area-penasagra/pagos');
    expect(filtrosPagosDeUrl(url.search)).toEqual(TODOS_PAGOS);
    expect(urlDePagos(SIN_FILTROS_PAGOS)).toBe('/admin/area-penasagra/pagos');
    expect(urlDePagos({ ...SIN_FILTROS_PAGOS, q: '  ana  ' })).toBe('/admin/area-penasagra/pagos?q=ana');
    expect(hayFiltrosPagos(SIN_FILTROS_PAGOS)).toBe(false);
    expect(hayFiltrosPagos({ ...SIN_FILTROS_PAGOS, desplazamiento: 25 })).toBe(false);
    expect(hayFiltrosPagos({ ...SIN_FILTROS_PAGOS, cuenta: '7' })).toBe(true);
  });

  it('acepta los estados derivados y descarta lo desconocido o mal formado', () => {
    for (const estado of ['abierto', 'cobrado', 'en_revision', 'pendiente', 'reembolsado_parcial', 'disputado'] as const) expect(filtrosPagosDeUrl(`?estado=${estado}`).estado).toBe(estado);
    const raro = filtrosPagosDeUrl('?estado=borrado&finalidad=donativo&plan=oro&renovacion=anual&con_incidencia=si&desde=2026-02-30&hasta=ayer&pagado_desde=15/01/2026&cuenta=0&desplazamiento=-5&importe=1');
    expect(raro).toEqual(SIN_FILTROS_PAGOS);
    expect(filtrosPagosDeUrl(`?cuenta=${'9'.repeat(19)}`).cuenta).toBe('');
    expect(filtrosPagosDeUrl('?cuenta=abc').cuenta).toBe('');
    expect(filtrosPagosDeUrl(`?q=${'x'.repeat(150)}`).q).toHaveLength(100);
  });

  it('las fechas al revés se avisan junto a su intervalo y no se piden', () => {
    expect(errorFiltrosPagos(SIN_FILTROS_PAGOS)).toBeNull();
    expect(errorFiltrosPagos({ ...SIN_FILTROS_PAGOS, desde: '2026-02-01', hasta: '2026-01-01' })?.grupo).toBe('creado');
    expect(errorFiltrosPagos({ ...SIN_FILTROS_PAGOS, pagado_desde: '2026-02-01', pagado_hasta: '2026-01-01' })).toEqual({ grupo: 'cobrado', mensaje: 'La fecha final del cobro no puede ser anterior a la inicial.' });
    const html = renderToStaticMarkup(<FiltrosListaPagos filtros={{ ...SIN_FILTROS_PAGOS, pagado_desde: '2026-02-01', pagado_hasta: '2026-01-01' }} error={{ grupo: 'cobrado', mensaje: 'Mal.' }} onCambiar={nada} />);
    expect(html.match(/aria-invalid="true"/g)).toHaveLength(2);
    expect(html).toContain('<p id="pagos-fechas-error" class="area-error-campo" role="alert">Mal.</p>');
    for (const etiqueta of ['Estado', 'Concepto', 'Modalidad', 'Incidencias', 'Creado desde', 'Creado hasta', 'Cobrado desde', 'Cobrado hasta']) expect(html).toContain(`${etiqueta}<`);
    expect(html).toContain('<option value="cobrado">Cobrados (pagados, reembolsados o en disputa)</option>');
    expect(html).toContain('<option value="true">Con incidencia abierta</option>');
  });

  it('el filtro por cuenta se avisa con un enlace a la cuenta y se puede quitar', () => {
    const html = renderToStaticMarkup(<FiltroCuenta cuenta="7" onQuitar={nada} />);
    expect(texto(html)).toContain('Solo los pagos de la cuenta n.º 7.');
    expect(html).toContain('href="/admin/area-penasagra/cuentas/7"');
    expect(html).toContain('Ver todos los pagos</button>');
  });
});

describe('US7.1: tabla de pagos (columnas, importe cobrado si difiere, alerta)', () => {
  it('pinta cada columna con sus datos en palabras', () => {
    const html = renderToStaticMarkup(<TablaPagos datos={{ total: 1, pagos: [FILA] }} desplazamiento={0} filtrando={false} onPagina={nada} />);
    for (const cabecera of ['Pago', 'Persona', 'Modalidad', 'Concepto', 'Renovación', 'Importe', 'Cobrado el', 'Estado', 'Reembolsado']) expect(html).toContain(`<th scope="col">${cabecera}</th>`);
    expect(html).toContain('<a class="area-admin-nombre" href="/admin/area-penasagra/pagos/12"><strong>Pago n.º 12</strong></a><small>Creado el 21/12/2026, 11:00</small>');
    expect(html).toContain('<a class="area-admin-nombre" href="/admin/area-penasagra/cuentas/7"><strong>Ana Vega</strong></a><small>Socio n.º 0042</small>');
    expect(html).toContain('<td>Base</td><td>Renovación</td><td>Manual</td>');
    expect(html).toContain(`<strong>${euros(2000)}</strong></td>`);
    expect(html).toContain('<td>21/12/2026, 11:05</td>');
    expect(html).toContain('<span class="status-pill published">Pagado</span>');
    // Mismo importe cobrado que el esperado: no se repite; ni alerta ni reembolso.
    expect(html).not.toContain('Cobrado:');
    expect(html).not.toContain('Incidencia abierta');
    expect(html).toContain('Del 1 al 1 de 1');
  });

  it('el importe cobrado solo aparece si difiere; la alerta y lo reembolsado, si los hay', () => {
    const distinto: PagoFila = { ...FILA, id: 13, cobrado_centimos: 2500, estado_texto: 'Pagado · en revisión', incidencia_abierta: true, reembolsado_centimos: 500, estado: 'reembolsado_parcial' };
    expect(cobradoDistinto(FILA)).toBe(false);
    expect(cobradoDistinto({ importe_centimos: 2000, cobrado_centimos: null })).toBe(false);
    expect(cobradoDistinto(distinto)).toBe(true);
    const html = renderToStaticMarkup(<TablaPagos datos={{ total: 1, pagos: [distinto] }} desplazamiento={0} filtrando={false} onPagina={nada} />);
    expect(html).toContain(`<small>Cobrado: ${euros(2500)}</small>`);
    expect(html).toMatch(/<small class="area-admin-alerta"><svg[^>]*aria-hidden="true"[^>]*>.*?<\/svg> Incidencia abierta<\/small>/);
    expect(html).toContain(`<td>${euros(500)}</td>`);
  });

  it('una baja sale anonimizada y sin enlace; sin pago confirmado, rayas', () => {
    const baja: PagoFila = { ...FILA, persona: { cuenta_id: 9, nombre: 'Cuenta dada de baja', numero_socio: null, estado_cuenta: 'baja' }, pagado_en: null, cobrado_centimos: null, estado: 'expirado', estado_texto: 'Caducado' };
    const html = renderToStaticMarkup(<TablaPagos datos={{ total: 1, pagos: [baja] }} desplazamiento={0} filtrando={false} onPagina={nada} />);
    expect(html).toContain('<td><strong>Cuenta dada de baja</strong></td>');
    expect(html).not.toContain('/cuentas/9');
    expect(html).toContain('<span class="status-pill area-estado-baja">Caducado</span>');
    expect(html).toContain('<td>—</td>');
  });

  it('sin acciones que creen, cobren o cambien un pago (US7.7)', () => {
    const html = renderToStaticMarkup(<TablaPagos datos={{ total: 30, pagos: [FILA] }} desplazamiento={25} filtrando onPagina={nada} />);
    const tabla = html.slice(0, html.indexOf('</table>'));
    expect(tabla).not.toContain('<button');
    expect(tabla).not.toMatch(/<input|<select|<textarea/);
    expect(html).toContain('Del 26 al 26 de 30');
    expect(html).toContain('Anterior</button>');
  });

  it('vacío: sin pagos o sin coincidencias, sin tabla', () => {
    const vacia = renderToStaticMarkup(<TablaPagos datos={{ total: 0, pagos: [] }} desplazamiento={0} filtrando={false} onPagina={nada} />);
    expect(vacia).toContain('Todavía no hay pagos.');
    expect(vacia).not.toContain('<table');
    expect(renderToStaticMarkup(<TablaPagos datos={{ total: 0, pagos: [] }} desplazamiento={0} filtrando onPagina={nada} />)).toContain('No hay pagos que coincidan.');
  });

  it('carga: la sección pide los datos y mientras tanto lo dice; el CSV espera', () => {
    const html = renderToStaticMarkup(<AreaAdmin path="/admin/area-penasagra/pagos" previewOnly={false} areaActiva onSinSesion={nada} />);
    expect(html).toContain('<h3>Cuotas y pagos</h3>');
    expect(html).toContain('Cargando pagos…');
    expect(html).toMatch(/<button type="button" class="button secondary" disabled="">.*?Exportar CSV<\/button>/);
    expect(html).toContain('no se pueden crear, cobrar ni cambiar sus importes');
    expect(html).not.toMatch(/Nuevo pago|Marcar como cobrado|Registrar pago/);
  });

  it('exportar: confirmación con el número de filas, auditoría y nombre del archivo', () => {
    expect(textoExportarPagos(1, false)).toBe('El archivo llevará 1 pago: fechas, persona, número de socio, modalidad, concepto, importes, estado, incidencia y referencia de la operación. La exportación queda registrada en la auditoría.');
    expect(textoExportarPagos(30, true)).toContain('30 pagos con los filtros actuales');
    const html = renderToStaticMarkup(<DialogoExportarPagos abierto total={3} filtrando={false} enviando={false} error="Revisa el campo «hasta»." onConfirmar={nada} onCerrar={nada} />);
    expect(html).toContain('Exportar los pagos a CSV');
    expect(html).toContain('<p class="error-message" role="alert">Revisa el campo «hasta».</p>');
    expect(renderToStaticMarkup(<DialogoExportarPagos abierto={false} total={3} filtrando={false} enviando={false} error={null} onConfirmar={nada} onCerrar={nada} />)).toBe('');
    expect(nombreArchivoPagos('attachment; filename="pagos-2026-12-21.csv"')).toBe('pagos-2026-12-21.csv');
    expect(nombreArchivoPagos(null)).toBe('pagos.csv');
  });

  it('sesión caducada: un 401 del listado sale del panel (sin_sesion)', async () => {
    vi.stubGlobal('fetch', async () => new Response(JSON.stringify({ error: 'Inicia sesión.' }), { status: 401, headers: { 'Content-Type': 'application/json' } }));
    for (const url of ['/api/admin/area/pagos', '/api/admin/area/pagos/12', '/api/admin/area/incidencias']) expect((await pedirPanel(url)).tipo).toBe('sin_sesion');
  });
});

const INCIDENCIA: IncidenciaPago = {
  id: 5,
  pago_id: 13,
  persona: { cuenta_id: 7, nombre: 'Ana Vega', numero_socio: 42, estado_cuenta: 'activa' },
  tipo: 'importe',
  tipo_texto: 'Importe distinto',
  detalle: 'Stripe cobró 25,00 € y se esperaban 20,00 €.',
  datos: { esperado: 2000, recibido: 2500 },
  estado: 'abierta',
  nota_resolucion: null,
  resuelta_por: null,
  resuelta_en: null,
  creado_en: '2026-12-21T10:06:00Z',
  version: 1,
};

const FICHA: PagoFicha = {
  ...FILA,
  stripe: { checkout: 'cs_test_a1', payment_intent: 'pi_test_b2', precio: 'price_test_c3', checkout_expira_en: null, factura: null, suscripcion: null },
  disputa: null,
  anualidad: { id: 3, socio_id: 9, numero_socio: 42, inicio: '2026-12-21T10:05:00Z', fin: '2027-12-21T10:05:00Z', revocada_en: null },
  avisos: [{ id: 1, stripe_event_id: 'evt_test_1', tipo: 'checkout.session.completed', estado: 'procesado', intentos: 1, recibido_en: '2026-12-21T10:05:00Z', procesado_en: '2026-12-21T10:05:01Z', ultimo_error: null }],
  pedido: null,
  incidencias: [],
  url_recibo: 'https://pay.stripe.com/receipts/test',
  motivo_fallo: null,
  en_revision: false,
};

describe('US7.3: ficha del pago (solo lectura)', () => {
  it('datos, referencias de Stripe con «Copiar», anualidad enlazada y avisos', () => {
    const html = renderToStaticMarkup(<VistaFichaPago p={FICHA} />);
    expect(html).toContain('href="/admin/area-penasagra/pagos" class="back-link"');
    expect(html).toContain('<h2 class="area-admin-titulo-ficha">Pago n.º 12</h2>');
    expect(html).toContain('<dt>Concepto</dt><dd>Cuota anual de socio · Base · Renovación</dd>');
    expect(html).toContain(`<dt>Importe esperado</dt><dd>${euros(2000)}</dd>`);
    expect(html).toContain('<dt>Entorno de Stripe</dt><dd>Modo de pruebas</dd>');
    expect(html).toContain('<code>pi_test_b2</code>');
    expect(html).toContain('<code>cs_test_a1</code>');
    expect(html).toContain('aria-label="Copiar la referencia de la operación de pago"');
    expect(html).toContain('aria-label="Copiar la referencia de la sesión de pago"');
    expect(html).toContain('<a href="/admin/area-penasagra/socios/9">Ver socio n.º 0042</a>');
    expect(html).toContain('<code>checkout.session.completed</code>');
    expect(html).toMatch(/<td>Procesado<small>El 21\/12\/2026, 11:05<\/small><\/td>/);
    expect(html).toContain('target="_blank" rel="noopener noreferrer" aria-label="Ver el recibo en Stripe (se abre en otra pestaña)"');
    expect(html).toContain('Este pago no tiene incidencias.');
  });

  it('sin ninguna acción de escritura: los únicos botones copian referencias', () => {
    const html = renderToStaticMarkup(<VistaFichaPago p={FICHA} />);
    const botones = html.match(/<button[^>]*>/g) ?? [];
    expect(botones).toHaveLength(3);
    for (const b of botones) expect(b).toContain('class="area-admin-copiar"');
    expect(html).not.toMatch(/<input|<select|<textarea|<form/);
  });

  it('en revisión: lo avisa, no presenta anualidad y lista la incidencia abierta', () => {
    const html = renderToStaticMarkup(<VistaFichaPago p={{ ...FICHA, estado_texto: 'Pagado · en revisión', en_revision: true, anualidad: null, cobrado_centimos: 2500, incidencias: [INCIDENCIA] }} />);
    expect(html).toContain('<span class="status-pill draft">Pagado · en revisión</span>');
    expect(html).toContain('Stripe confirmó el cobro, pero no se ha concedido ninguna anualidad.');
    expect(html).toContain('Ninguna: el cobro está en revisión.');
    expect(html).not.toContain('Ver socio');
    expect(html).toContain(`<dt>Importe cobrado</dt><dd>${euros(2500)}</dd>`);
    expect(html).toContain('<strong>Importe distinto</strong>');
    expect(html).toContain('href="/admin/area-penasagra/incidencias?estado=abierta"');
  });

  it('sin referencias ni avisos (no llegó a Stripe): lo dice; nunca muestra secretos', () => {
    const html = renderToStaticMarkup(<VistaFichaPago p={{ ...FICHA, stripe: { checkout: null, payment_intent: null, precio: null, checkout_expira_en: null, factura: null, suscripcion: null }, avisos: [], anualidad: null, url_recibo: null, motivo_fallo: 'Stripe no respondió.' }} />);
    expect(html).toContain('Este pago no llegó a tener referencias en Stripe.');
    expect(html).toContain('Todavía no ha llegado ningún aviso de Stripe sobre este pago.');
    expect(html).toContain('<dt>Motivo</dt><dd>Stripe no respondió.</dd>');
    expect(html).not.toMatch(/sk_(test|live)_|whsec_/);
  });

  it('carga desde la ruta `pagos/<id>`', () => {
    expect(renderToStaticMarkup(<AreaAdmin path="/admin/area-penasagra/pagos/12" previewOnly={false} areaActiva onSinSesion={nada} />)).toContain('Cargando el pago…');
  });
});

describe('US7.6: incidencias (primero las abiertas; resolver con nota)', () => {
  it('filtros de estado y tipo desde la dirección', () => {
    expect(filtrosIncidenciasDeUrl('?estado=abierta&tipo=importe&desplazamiento=25')).toEqual({ estado: 'abierta', tipo: 'importe', desplazamiento: 25 });
    expect(filtrosIncidenciasDeUrl('?estado=cerrada&tipo=otro&desplazamiento=-1')).toEqual({ estado: '', tipo: '', desplazamiento: 0 });
    expect(parametrosDeIncidencias({ estado: 'resuelta', tipo: '', desplazamiento: 0 })).toEqual({ estado: 'resuelta' });
  });

  it('cada fila: fecha, tipo, pago, persona, detalle y estado; «Resolver» solo en las abiertas', () => {
    const resuelta: IncidenciaPago = { ...INCIDENCIA, id: 6, pago_id: null, persona: null, tipo: 'pago_desconocido', tipo_texto: 'Pago desconocido', estado: 'resuelta', nota_resolucion: 'Era un cobro de prueba.', resuelta_por: 'admin', resuelta_en: '2026-12-21T12:00:00Z', version: 2 };
    const html = renderToStaticMarkup(<TablaIncidencias datos={{ total: 2, incidencias: [INCIDENCIA, resuelta] }} desplazamiento={0} filtrando={false} onResolver={nada} onPagina={nada} />);
    expect(html).toContain('<td>21/12/2026, 11:06</td><td><strong>Importe distinto</strong></td><td><a href="/admin/area-penasagra/pagos/13">Pago n.º 13</a></td><td>Ana Vega · socio n.º 0042</td>');
    // US8: con lo esperado y lo recibido bajo el detalle.
    expect(html).toContain('<td>Stripe cobró 25,00 € y se esperaban 20,00 €.<small>Esperado: 20,00\u00a0€ · Recibido: 25,00\u00a0€</small></td>');
    expect(html.match(/>.*?Resolver<\/button>/g)).toHaveLength(1);
    expect(html).toContain('aria-label="Resolver la incidencia «Importe distinto» del 21/12/2026, 11:06"');
    expect(html).toContain('<td>Sin pago en la web</td><td>Sin identificar</td>');
    expect(html).toContain('<small>El 21/12/2026, 13:00 por admin: «Era un cobro de prueba.»</small>');
  });

  it('vacío y carga', () => {
    expect(renderToStaticMarkup(<TablaIncidencias datos={{ total: 0, incidencias: [] }} desplazamiento={0} filtrando={false} onPagina={nada} />)).toContain('No hay incidencias.');
    expect(renderToStaticMarkup(<TablaIncidencias datos={{ total: 0, incidencias: [] }} desplazamiento={0} filtrando onPagina={nada} />)).toContain('No hay incidencias que coincidan.');
    const html = renderToStaticMarkup(<AreaAdmin path="/admin/area-penasagra/incidencias" previewOnly={false} areaActiva onSinSesion={nada} />);
    expect(html).toContain('Cargando incidencias…');
    expect(html).toContain('<option value="" selected="">Todas (primero las abiertas)</option>');
  });

  it('la nota es obligatoria (3–500 caracteres), como en la API', () => {
    expect(errorNota('  ab ')).toBe('Escribe la nota (al menos 3 caracteres).');
    expect(errorNota('abc')).toBeNull();
    expect(errorNota('x'.repeat(500))).toBeNull();
    expect(errorNota('x'.repeat(501))).toBe('La nota no puede pasar de 500 caracteres.');
  });

  it('el diálogo «Resolver» explica que no cambia el pago y marca el error en la nota', () => {
    const html = renderToStaticMarkup(<DialogoResolver incidencia={INCIDENCIA} nota="" error="Escribe la nota (al menos 3 caracteres)." enviando={false} onNota={nada} onConfirmar={nada} onCerrar={nada} />);
    expect(html).toContain('¿Resolver esta incidencia?');
    expect(html).toContain('Importe distinto · pago n.º 13.');
    expect(html).toContain('Resolverla no cambia el pago ni concede nada');
    expect(html).toMatch(/<textarea id="nota-incidencia" rows="3" maxLength="500" required="" aria-invalid="true" aria-describedby="nota-incidencia-ayuda nota-incidencia-error">/);
    expect(html).toContain('<span id="nota-incidencia-error" class="area-error-campo">Escribe la nota (al menos 3 caracteres).</span>');
    expect(html).toContain('Marcar como resuelta</button>');
    expect(renderToStaticMarkup(<DialogoResolver incidencia={null} nota="" error={null} enviando={false} onNota={nada} onConfirmar={nada} onCerrar={nada} />)).toBe('');
  });

  it('tras un conflicto, el aviso dice que la lista ya se ha recargado', () => {
    expect(textoConflicto('Otra persona ha modificado estos datos. Recarga la página antes de guardar.')).toBe('Otra persona ha cambiado esta incidencia. La lista se ha recargado con los datos actuales.');
    expect(textoConflicto('La incidencia ya está resuelta.')).toBe('La incidencia ya está resuelta. La lista se ha recargado con los datos actuales.');
    expect(textoConflicto(null)).toBe('La incidencia no existe. La lista se ha recargado con los datos actuales.');
  });
});

const CUOTAS: ResumenCuotas = {
  cobradas: { total: 2, importe_centimos: 4000, filtro: { finalidad: 'cuota', estado: 'cobrado', pagado_desde: '2026-11-22', pagado_hasta: '2026-12-21' }, listado: 'pagos' },
  reembolsado_centimos: 500,
  neto_centimos: 3500,
  por_administracion: { total: 3, importe_centimos: 6000, filtro: { admin_desde: '2026-11-22', admin_hasta: '2026-12-21' }, listado: 'socios' },
  pendientes: { total: 1, filtro: { finalidad: 'cuota', estado: 'abierto' }, listado: 'pagos' },
  fallidas: { total: 5, filtro: { finalidad: 'cuota', estado: 'fallido', desde: '2026-11-22', hasta: '2026-12-21' }, listado: 'pagos' },
  incidencias_abiertas: { total: 4, filtro: { estado: 'abierta' }, listado: 'incidencias' },
  estado_pagos: 'activos_pruebas',
};

describe('US7.8: bloque «Cuotas del periodo» del resumen (FR-046)', () => {
  it('números, importes y estado de los pagos; cada número enlaza a su listado filtrado', () => {
    const html = renderToStaticMarkup(<CuotasDelPeriodo c={CUOTAS} periodo={{ desde: '2026-11-22', hasta: '2026-12-21' }} />);
    expect(html).toContain('Del 22/11/2026 al 21/12/2026.');
    expect(html).toContain('no el saldo que liquida Stripe');
    expect(html).toContain('Pagos en línea: <strong>Activos · modo de pruebas</strong>');
    expect(html).toContain(`<a href="/admin/area-penasagra/pagos?finalidad=cuota&amp;estado=cobrado&amp;pagado_desde=2026-11-22&amp;pagado_hasta=2026-12-21"><svg`);
    expect(html).toContain(`<strong>2</strong><span>Cuotas cobradas en línea · ${euros(4000)} brutos</span>`);
    expect(html).toContain('<a href="/admin/area-penasagra/socios?admin_desde=2026-11-22&amp;admin_hasta=2026-12-21"><svg');
    expect(html).toContain('<strong>3</strong><span>Anualidades registradas por administración</span>');
    expect(html).toContain('<a href="/admin/area-penasagra/pagos?finalidad=cuota&amp;estado=abierto"><svg');
    expect(html).toContain('<a href="/admin/area-penasagra/incidencias?estado=abierta"><svg');
    expect(html).toContain('<strong>4</strong><span>Incidencias abiertas</span>');
    // Feature 017 (FR-039): los cobros que no salieron en el periodo.
    expect(html).toContain('<strong>5</strong><span>Cobros de cuota fallidos</span>');
    expect(html).toContain(`<dt>Reembolsado</dt><dd>${euros(500)}</dd>`);
    expect(html).toContain(`<dt>Neto</dt><dd><strong>${euros(3500)}</strong></dd>`);
  });

  it('cada listado lee de la dirección exactamente el filtro del indicador (SC-006)', () => {
    for (const i of [CUOTAS.cobradas, CUOTAS.pendientes, CUOTAS.fallidas]) {
      const url = new URL(enlaceCuotas(i), BASE_URL);
      expect(ordenados(new URLSearchParams(parametrosDePagos(filtrosPagosDeUrl(url.search)) as Record<string, string>).toString())).toEqual(ordenados(new URLSearchParams(i.filtro as Record<string, string>).toString()));
    }
    const socios = new URL(enlaceCuotas(CUOTAS.por_administracion), BASE_URL);
    expect(parametrosDeFiltros(filtrosDeUrl(socios.search))).toEqual(CUOTAS.por_administracion.filtro);
    const incidencias = new URL(enlaceCuotas(CUOTAS.incidencias_abiertas), BASE_URL);
    expect(parametrosDeIncidencias(filtrosIncidenciasDeUrl(incidencias.search))).toEqual(CUOTAS.incidencias_abiertas.filtro);
  });

  it('va en el resumen debajo de las altas del periodo, con el mismo periodo', () => {
    const cero = { total: 0, filtro: {} };
    const r: ResumenArea = {
      cuentas: { total: 0, verificadas: 0, activas: 0, suspendidas: 0, bajas: 0 },
      correos: { pendientes: 0, fallidos: 0 },
      worker: { ultimo_intento_en: null, ultimo_exito_en: null, ultimo_envio_en: null, ultimo_error: null },
      socios: { vigentes: cero, caducan_7: cero, caducan_30: cero, caducados: cero, suspendidos: cero, periodo: { desde: '2026-11-22', hasta: '2026-12-21' }, altas: { stripe: cero, manual: cero, cortesia: cero } },
      cuotas: CUOTAS,
      avisos: { en_cola: cero, fallidos: cero },
      procesos: [],
      ventajas: { empresas_habilitadas: cero, visibles: cero },
      pasaporte: { acceso: 'cerrado', en_pausa: false, pendientes: cero, en_revision: cero },
      quedadas: { proximas: cero, sin_organizador: cero },
      articulos: { cobrados: cero, reembolsado_centimos: 0, neto_centimos: 0, pendientes: cero },
    };
    const html = renderToStaticMarkup(<VistaResumen r={r} />);
    expect(html.indexOf('Altas de socios del periodo')).toBeLessThan(html.indexOf('Cuotas del periodo'));
    expect(html.indexOf('Cuotas del periodo')).toBeLessThan(html.indexOf('Cuentas registradas'));
  });

  it('estado de los pagos en palabras, sin secretos', () => {
    expect(ESTADOS_PAGOS).toEqual({ desactivados: 'Desactivados', sin_configurar: 'Sin configurar', activos_pruebas: 'Activos · modo de pruebas', activos_reales: 'Activos · modo real' });
  });
});

describe('US7.8 y US7.9: enlaces desde socios, ficha del socio y ficha de la cuenta', () => {
  it('socios lee `admin_desde`/`admin_hasta` de la dirección, lo avisa y se puede quitar', () => {
    const f = filtrosDeUrl('?admin_desde=2026-11-22&admin_hasta=2026-12-21');
    expect([f.admin_desde, f.admin_hasta]).toEqual(['2026-11-22', '2026-12-21']);
    expect(filtrosDeUrl('?admin_desde=2026-02-30').admin_desde).toBe('');
    expect(errorFiltros({ ...f, admin_desde: '2026-12-22' })?.grupo).toBe('admin');
    const html = renderToStaticMarkup(<FiltroAdministracion desde="2026-11-22" hasta="2026-12-21" onQuitar={nada} />);
    expect(texto(html)).toContain('Solo socios con anualidades registradas por administración del 22/11/2026 al 21/12/2026.');
    expect(html).toContain('Quitar este filtro</button>');
  });

  it('la anualidad pagada en línea enlaza a su pago; las demás, no', () => {
    const comun: AnualidadPanel = { id: 1, plan: { codigo: 'base', nombre: 'Base' }, inicio: '2026-12-21T10:05:00Z', fin: '2027-12-21T10:05:00Z', origen: 'stripe', medio: null, importe_centimos: 2000, moneda: 'EUR', motivo: null, cobrado_el: null, registrada_por: null, registrada_en: '2026-12-21T10:05:00Z', vigente: true, revocada_en: null, motivo_revocacion: null, revocada_por: null, pago_id: 12 };
    const html = renderToStaticMarkup(<TablaAnualidades anualidades={[comun, { ...comun, id: 2, origen: 'manual', medio: 'efectivo', motivo: 'Cuota de la asamblea', pago_id: null }]} ahora={Date.parse('2026-12-22T00:00:00Z')} />);
    expect(html.match(/Ver pago<\/a>/g)).toHaveLength(1);
    expect(html).toContain('<a class="area-admin-ver-pago" href="/admin/area-penasagra/pagos/12" aria-label="Ver pago de la anualidad del 21/12/2026, 11:05">Ver pago</a>');
  });

  it('la ficha de la cuenta enlaza a sus pagos', () => {
    const c = { id: 7, estado: 'activa', membresia: { socio_id: null, numero: null, estado: 'sin_membresia', vigente_hasta: null, inicio_siguiente: null } } as unknown as CuentaPanelFicha;
    expect(renderToStaticMarkup(<MembresiaDeCuenta c={c} />)).toContain('<a href="/admin/area-penasagra/pagos?cuenta=7">Ver pagos de esta cuenta</a>');
  });

  it('las acciones nuevas de la auditoría tienen nombre y los estados, su color', () => {
    expect(nombreAccion('pagos.exportados')).toBe('Pagos exportados');
    expect(nombreAccion('incidencia.resuelta')).toBe('Incidencia resuelta');
    expect(nombreAccion('pago.confirmado')).toBe('Pago confirmado');
    expect([clasePago('pagado'), clasePago('pagado', true), clasePago('pendiente'), clasePago('cancelado'), clasePago('disputado')]).toEqual(['published', 'draft', 'draft', 'area-estado-baja', 'draft']);
  });
});

// ── US8 · Pago en revisión y revisado (T081, FR-040, FR-017) ──────────────────────────────

describe('US8: un cobro en revisión o revisado nunca presenta a la persona como socia (FR-040)', () => {
  const EN_REVISION: PagoResultado = { ...PAGADO, en_revision: true, membresia: null, estado_texto: ESTADOS_PAGO.en_revision };
  const REVISADO: PagoResultado = { ...PAGADO, en_revision: false, membresia: null, estado_texto: ESTADOS_PAGO.revisado };
  const NUNCA_SOCIA = ['Pago confirmado', 'Ya eres socio', 'Hemos renovado tu cuota', 'Ver mi carnet', 'Vigente hasta', 'N.º de socio'];

  it('resultado en revisión: cobrado, en revisión y sin alta', () => {
    const html = resultado(conPago(EN_REVISION));
    expect(html).toContain('<h2 id="resultado-pago" tabindex="-1">Pago recibido y en revisión</h2>');
    expect(texto(html)).toContain('Hemos recibido tu pago y la asociación lo está revisando.');
    for (const frase of NUNCA_SOCIA) expect(texto(html)).not.toContain(frase);
  });

  it('resultado revisado: lo dice, sin «está revisando» y sin alta', () => {
    const html = resultado(conPago(REVISADO));
    expect(html).toContain('<h2 id="resultado-pago" tabindex="-1">Pago revisado por la asociación</h2>');
    expect(texto(html)).toContain('La asociación ya ha revisado este pago. Por sí solo no cuenta como alta ni como renovación');
    expect(texto(html)).not.toContain('lo está revisando');
    for (const frase of NUNCA_SOCIA) expect(texto(html)).not.toContain(frase);
    expect(html).toContain('<a class="button" href="/area-penasagra/pagos">Ver mis pagos</a>');
  });

  it('aunque llegara un bloque de membresía, en revisión no se presenta como confirmado', () => {
    const html = resultado(conPago({ ...EN_REVISION, membresia: { numero: 42, vigente_hasta: '2027-12-21T10:05:00Z', alta: true } }));
    expect(texto(html)).not.toContain('Pago confirmado');
  });

  it('Mis pagos: «Pagado · en revisión» y «Pagado · revisado por la asociación», sin carnet', () => {
    const html = renderToStaticMarkup(<ListaPagos pagina={{ total: 2, pagos: [{ ...EN_REVISION, id: 7 }, { ...REVISADO, id: 6 }] }} desplazamiento={0} />);
    expect(html).toContain('<dt>Estado</dt><dd>Pagado · en revisión</dd>');
    expect(html).toContain('<dt>Estado</dt><dd>Pagado · revisado por la asociación</dd>');
    expect(texto(html)).not.toMatch(/carnet|socio n\.º/i);
  });

  it('panel: la lista colorea como pendiente lo que está en revisión, y como cobrado lo revisado', () => {
    const enRevision = { ...FILA, id: 20, estado_texto: ESTADOS_PAGO.en_revision, en_revision: true, incidencia_abierta: true };
    const revisado = { ...FILA, id: 21, estado_texto: ESTADOS_PAGO.revisado, en_revision: false };
    const html = renderToStaticMarkup(<TablaPagos datos={{ total: 2, pagos: [enRevision, revisado] }} desplazamiento={0} filtrando={false} onPagina={() => undefined} />);
    expect(html).toContain('<span class="status-pill draft">Pagado · en revisión</span>');
    expect(html).toContain('<span class="status-pill published">Pagado · revisado por la asociación</span>');
  });

  it('ficha revisada: sin el aviso de revisión, sin anualidad y con la incidencia resuelta', () => {
    const resuelta: IncidenciaPago = { ...INCIDENCIA, estado: 'resuelta', nota_resolucion: 'Devuelto en efectivo', resuelta_por: 'admin', resuelta_en: '2026-12-22T09:00:00Z', version: 2 };
    const html = renderToStaticMarkup(<VistaFichaPago p={{ ...FICHA, estado_texto: ESTADOS_PAGO.revisado, en_revision: false, anualidad: null, cobrado_centimos: 2500, incidencias: [resuelta] }} />);
    expect(html).toContain('<span class="status-pill published">Pagado · revisado por la asociación</span>');
    expect(html).not.toContain('no se ha concedido ninguna anualidad. Revisa');
    expect(html).toContain('Este pago no ha concedido ninguna anualidad.');
    expect(html).toContain('<p>Esperado: 20,00\u00a0€ · Recibido: 25,00\u00a0€</p>');
    expect(html).not.toContain('Resolver en Incidencias');
  });
});

describe('US8: lo esperado y lo recibido de cada incidencia (FR-017)', () => {
  const caso = (tipo: IncidenciaPago['tipo'], datos: Record<string, unknown>) => esperadoRecibido({ tipo, datos });

  it('cada tipo en una línea, en palabras', () => {
    expect(caso('importe', { esperado: 2000, recibido: 1500, sesion: 'cs_test_1' })).toBe('Esperado: 20,00\u00a0€ · Recibido: 15,00\u00a0€');
    expect(caso('moneda', { esperado: 'eur', recibido: 'usd' })).toBe('Esperada: EUR · Recibida: USD');
    expect(caso('plan', { esperado: 'base', recibido: 'colaborador' })).toBe('Esperada: Base · Recibida: Colaborador');
    expect(caso('finalidad', { esperado: 'cuota_alta', recibido: 'cuota_renovacion' })).toBe('Esperado: Alta · Recibido: Renovación');
    expect(caso('sesion', { esperado: 'cs_test_a', recibido: 'cs_test_b' })).toBe('Operación registrada: cs_test_a · Recibida: cs_test_b');
    expect(caso('duplicado', { esperado: 'pi_test_1', recibido: 'pi_test_2' })).toBe('Operación registrada: pi_test_1 · Recibida: pi_test_2');
    expect(caso('pago_desconocido', { recibido: 2000, sesion: 'cs_test_x' })).toBe('Cobrado: 20,00\u00a0€');
    expect(caso('entorno', { esperado: 'pruebas', recibido: 'real' })).toBe('Esperado: modo de pruebas · Recibido: modo real');
    expect(caso('cuenta_no_activa', { esperado: 'activa', recibido: 'baja' })).toBe('Estado de la cuenta al cobrar: dada de baja');
    expect(caso('pago_cerrado', { esperado: 'expirado' })).toBe('El pago constaba como caducado.');
    expect(caso('concesion_fallida', { motivo: 'La anualidad se solapa con otra del socio.' })).toBe('Motivo: La anualidad se solapa con otra del socio.');
    expect(caso('concesion_fallida', {})).toBeNull();
  });

  it('del titular dice qué cuenta llegó, nunca el cliente de Stripe (FR-042)', () => {
    const otraCuenta = caso('titular', { esperado: { cuenta_id: 7, cliente: 'cus_test_a' }, recibido: { cuenta_id: '999', cliente: 'cus_test_a' } });
    expect(otraCuenta).toBe('Cuenta esperada: n.º 7 · Recibida: n.º 999');
    const otroCliente = caso('titular', { esperado: { cuenta_id: 7, cliente: 'cus_test_a' }, recibido: { cuenta_id: '7', cliente: 'cus_test_b' } });
    expect(otroCliente).toBe('La cuenta coincide, pero el cliente de Stripe del cobro no es el suyo.');
    expect(`${otraCuenta}${otroCliente}`).not.toContain('cus_');
    expect(caso('titular', { esperado: { cuenta_id: 7 }, recibido: { cuenta_id: null } })).toBe('Cuenta esperada: n.º 7 · Recibida: ninguna');
  });

  it('la tabla de incidencias lo muestra bajo el detalle', () => {
    const html = renderToStaticMarkup(<TablaIncidencias datos={{ total: 1, incidencias: [{ ...INCIDENCIA, datos: { esperado: 2000, recibido: 2500 } }] }} desplazamiento={0} filtrando={false} onPagina={() => undefined} />);
    expect(html).toContain('<td>Stripe cobró 25,00 € y se esperaban 20,00 €.<small>Esperado: 20,00\u00a0€ · Recibido: 25,00\u00a0€</small></td>');
  });
});

// ── US9 · Funcionar sin configuración de pagos y precio único comprobado (T087) ─────────────

const PLAN_PANEL: PlanPanel = {
  id: 1,
  codigo: 'base',
  nombre: 'Base',
  descripcion: '',
  importe_centimos: 2000,
  moneda: 'EUR',
  visible: true,
  renovacion_manual: true,
  renovacion_automatica: false,
  stripe_price_unico: null,
  stripe_price_recurrente: null,
  contratable: false,
  motivo_no_contratable: 'El alta en línea está temporalmente indisponible.',
  contratable_automatica: false,
  motivo_no_contratable_automatica: 'La renovación automática no está disponible para esta modalidad.',
  renovaciones_activas: 0,
  version: 1,
  actualizado_en: '2026-12-21T10:00:00.000Z',
};

describe('US9: el editor del plan con la referencia de precio único (FR-049, R14)', () => {
  const vista = (p: PlanPanel, extra: Partial<Parameters<typeof VistaEditorPlan>[0]> = {}) =>
    renderToStaticMarkup(<VistaEditorPlan plan={p} f={formularioDePlan(p)} errores={{}} enviando={false} aviso={null} onCambio={nada} onGuardar={nada} onRecargar={nada} {...extra} />);

  it('«Referencia de precio único» se edita, con su ayuda', () => {
    const html = vista({ ...PLAN_PANEL, stripe_price_unico: 'price_1AbC' });
    expect(html).toContain('<label for="plan-precio-unico">Referencia de precio único</label>');
    expect(html).toContain('<input id="plan-precio-unico" autoComplete="off" spellCheck="false" placeholder="price_…" aria-describedby="plan-precio-unico-ayuda" value="price_1AbC"/>');
    expect(html).toContain(`<span id="plan-precio-unico-ayuda" class="form-help">${AYUDA_PRECIO_UNICO}</span>`);
    expect(AYUDA_PRECIO_UNICO).toContain('se comprueba en Stripe');
    expect(texto(html)).toContain(NOTA_PAGO_EN_LINEA);
    // Nunca muestra un precio inventado: sin precio, el campo queda vacío.
    expect(vista(PLAN_PANEL)).toMatch(/<input id="plan-precio-unico"[^>]* value=""/);
  });

  it('el estado de los pagos en línea, en palabras y sin secretos (FR-050)', () => {
    for (const [estado, palabras] of Object.entries(ESTADOS_PAGOS)) {
      const html = vista(PLAN_PANEL, { estadoPagos: estado as EstadoPagos });
      expect(html).toContain(`Pagos en línea: <strong>${palabras}</strong>`);
      expect(html).not.toMatch(/sk_|rk_|whsec_/);
    }
    // Mientras no se ha leído (o si falla), no se dice nada.
    expect(vista(PLAN_PANEL)).not.toContain('Pagos en línea:');
  });

  it('el resumen dice los cuatro estados', () => {
    for (const [estado, palabras] of Object.entries(ESTADOS_PAGOS)) {
      const html = renderToStaticMarkup(<CuotasDelPeriodo c={{ ...CUOTAS, estado_pagos: estado as EstadoPagos }} periodo={{ desde: '2026-11-22', hasta: '2026-12-21' }} />);
      expect(html).toContain(`Pagos en línea: <strong>${palabras}</strong>`);
    }
  });

  it('valida el formato como la API y lo envía (o nulo para quitarlo)', () => {
    const f = formularioDePlan({ ...PLAN_PANEL, stripe_price_unico: 'price_1AbC' });
    expect(f.precio).toBe('price_1AbC');
    expect(validarPlan(f)).toEqual({});
    for (const malo of ['prod_1AbC', 'price_', 'price_1-2', 'price_1 2', `price_${'a'.repeat(91)}`]) expect(validarPlan({ ...f, precio: malo })).toEqual({ precio: ERROR_PRECIO });
    expect(validarPlan({ ...f, precio: `  price_${'a'.repeat(90)} ` })).toEqual({});
    expect(cuerpoPlan({ ...f, precio: ' price_9Z ' }, 4).stripe_price_unico).toBe('price_9Z');
    expect(cuerpoPlan({ ...f, precio: '   ' }, 4).stripe_price_unico).toBeNull();
  });

  it('el error del formato queda junto al campo', () => {
    const html = vista(PLAN_PANEL, { errores: { precio: ERROR_PRECIO } });
    expect(html).toMatch(/id="plan-precio-unico"[^>]*aria-invalid="true"[^>]*aria-describedby="plan-precio-unico-ayuda plan-precio-unico-error"/);
    expect(html).toContain(`<span id="plan-precio-unico-error" class="area-error-campo">${ERROR_PRECIO}</span>`);
  });

  it('un 409 del precio muestra su motivo; el de versión, el conflicto con «Recargar el plan»', () => {
    const motivo = 'Sin la clave de Stripe no se puede comprobar el precio.';
    expect(avisoConflicto(motivo)).toEqual({ tipo: 'error', texto: motivo });
    expect(avisoConflicto('El precio cobra 25,00 € y el plan, 20,00 €.')).toEqual({ tipo: 'error', texto: 'El precio cobra 25,00 € y el plan, 20,00 €.' });
    expect(avisoConflicto(CONFLICTO_VERSION_API)).toEqual({ tipo: 'conflicto', texto: CONFLICTO_PLAN });
    const t = texto(vista(PLAN_PANEL, { aviso: avisoConflicto(motivo) }));
    expect(t).toContain(motivo);
    expect(t).not.toContain('Recargar el plan');
  });
});
