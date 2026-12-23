/**
 * Feature 016 · Renovación automática, reembolsos y conciliación (T019, T020, T026, T030, T035,
 * T040, T044, T049, T053 y T056). Vitest corre sin jsdom: se prueban las funciones puras y el
 * marcado estático (BASE_COMUN §11).
 */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import BloqueRenovacion, { DialogoRenovacion, mensajeDeFallo, VistaRenovacion } from '@/area/componentes/BloqueRenovacion';
import type { Membresia as DatosMembresia } from '@/area/lib/cuenta';
import { destinoSeguro, INICIO_AREA, rutaAcceso } from '@/area/lib/destino';
import { euros } from '@/area/lib/formato';
import { iniciarPago, membresia as pedirMembresia, type MembresiaPagos, type PagoResultado, type PlanMembresia } from '@/area/lib/pagos';
import { abrirPortal, cambiarRenovacion, descartarActivacion, planParaActivar, renovacionesDe, renovacionInicial, RUTA_VUELTA, TEXTOS_RENOVACION as T, textoAceptacion, textoDesactivar, textoIntento, textoPrimerCargo, type Renovacion } from '@/area/lib/renovacion';
import { BloqueMembresia, lineaRenovacion } from '@/area/pantallas/Inicio';
import { CuerpoMembresia, esVuelta, modalidadInicial, VistaMembresia } from '@/area/pantallas/Membresia';
import { ListaPagos } from '@/area/pantallas/MisPagos';
import { DarseDeBaja } from '@/area/pantallas/Perfil';
import { CuerpoResultado } from '@/area/pantallas/ResultadoPago';
import BloqueSuscripcion, { AYUDA_RESINCRONIZAR, CANCELACION_PENDIENTE, EFECTOS_ACCIONES, renovacionEnMarcha, SIN_SUSCRIPCION, TODO_AL_DIA } from '@/components/admin/area/BloqueSuscripcion';
import { AYUDA_PRECIO_RECURRENTE, cuerpoPlan, DialogoCuota, ERROR_PRECIO, formularioDePlan, renovacionesAfectadas, validarPlan, VistaEditorPlan } from '@/components/admin/area/EditorPlan';
import { VistaFichaPago } from '@/components/admin/area/FichaPago';
import { DialogoAccionSocio, EFECTO_DESACTIVA, EFECTO_NO_REACTIVA, efectoEnRenovacion, VistaFichaSocio } from '@/components/admin/area/FichaSocio';
import { TablaIncidencias } from '@/components/admin/area/Incidencias';
import type { AnualidadPanel, IncidenciaPago, PagoFicha, PlanPanel, SocioFicha, SuscripcionPanel } from '@/components/admin/area/lib/api';
import { esperadoRecibido, ESTADOS_FILTRO_PAGO, nombreAccion, TIPOS_INCIDENCIA } from '@/components/admin/area/lib/formato';
import { FiltrosListaPagos, filtrosPagosDeUrl, SIN_FILTROS_PAGOS, urlDePagos } from '@/components/admin/area/Pagos';
import { socios, textoAutomatica, VistaPlanes } from '@/components/admin/area/Planes';

const nada = () => {};
const texto = (html: string) => html.replace(/<[^>]+>/g, '').replace(/&quot;/g, '"');

const SOCIA: DatosMembresia = { estado: 'activa', numero: 7, plan: { codigo: 'base', nombre: 'Base' }, renovacion: 'manual', vigente_hasta: '2027-12-21T10:00:00.000Z', caducada_en: null, pago_abierto_id: null };
const NUEVA: DatosMembresia = { estado: 'sin_membresia', numero: null, plan: null, renovacion: null, vigente_hasta: null, caducada_en: null, pago_abierto_id: null };
const BASE: PlanMembresia = { codigo: 'base', nombre: 'Base', descripcion: '', importe_centimos: 2000, moneda: 'EUR', contratable: true, motivo_no_contratable: null, renovaciones: ['manual', 'automatica'] };
const COLABORADOR: PlanMembresia = { ...BASE, codigo: 'colaborador', nombre: 'Colaborador', importe_centimos: 3500, renovaciones: ['manual'] };
const NINGUNA: Renovacion = { modo: 'manual', estado: 'ninguna', plan: null, importe_centimos: null, proximo_cargo_en: null, periodo_fin: null, proximo_intento_en: null, motivo: null, motivo_texto: null, desactivada_en: null, checkout_url: null, version: 0, acciones: [] };
const ACTIVA: Renovacion = { ...NINGUNA, modo: 'automatica', estado: 'activa', plan: { codigo: 'base', nombre: 'Base' }, importe_centimos: 2000, proximo_cargo_en: '2027-12-21T10:00:00.000Z', periodo_fin: '2027-12-21T10:00:00.000Z', version: 3, acciones: ['metodo_pago', 'desactivar'] };
const DESACTIVADA: Renovacion = { ...ACTIVA, modo: 'manual', estado: 'desactivada', proximo_cargo_en: null, motivo: 'persona', desactivada_en: '2027-02-01T10:00:00.000Z', acciones: ['reanudar'] };
const FALLIDA: Renovacion = { ...ACTIVA, estado: 'cobro_fallido', proximo_cargo_en: null, proximo_intento_en: '2027-12-24T10:00:00.000Z' };
const SIN_TERMINAR: Renovacion = { ...ACTIVA, modo: 'manual', estado: 'sin_terminar', checkout_url: 'https://checkout.stripe.com/c/pay/cs_test_1', acciones: ['continuar', 'descartar'] };
const DATOS: MembresiaPagos = {
  membresia: NUEVA,
  pagos_disponibles: true,
  motivo_no_disponible: null,
  bloqueo: null,
  planes: [BASE, COLABORADOR],
  pago_abierto: null,
  finalidad: 'cuota_alta',
  inicio_previsto: null,
  condiciones: { version: '2027-01', aceptadas_en: '2027-01-10T09:00:00.000Z' },
  renovacion: NINGUNA,
  automatica: { disponible: true, motivo: null, primer_cargo_en: null, siguiente_cargo_en: '2028-01-10T09:00:00.000Z' },
};
/** Con un año ya pagado: solo se puede activar la automática, sin cobrar nada hoy (US6). */
const PAGADA: MembresiaPagos = {
  ...DATOS,
  membresia: SOCIA,
  finalidad: 'cuota_renovacion',
  bloqueo: { motivo: 'anualidad_futura', texto: 'Ya tienes pagada la cuota hasta el 21/12/2027.', hasta: '2027-12-21T10:00:00.000Z' },
  automatica: { disponible: true, motivo: null, primer_cargo_en: '2027-12-21T10:00:00.000Z', siguiente_cargo_en: '2028-12-21T10:00:00.000Z' },
};
const form = (extra: Partial<Parameters<typeof VistaMembresia>[0]['form']> = {}) => ({ elegido: 'base' as const, renovacion: 'manual' as const, acepta: false, faltaAceptar: false, enviando: false, error: '', onElegir: nada, onRenovacion: nada, onAceptar: nada, onContinuar: nada, ...extra });
const vista = (datos: MembresiaPagos = DATOS, f: Parameters<typeof VistaMembresia>[0]['form'] = form()) => renderToStaticMarkup(<VistaMembresia datos={datos} form={f} />);
const automatica = (extra = {}) => form({ renovacion: 'automatica', ...extra });

afterEach(() => vi.unstubAllGlobals());

// ── US1 · Contratar con renovación automática ──────────────────────────────────────────────

describe('US1: elegir la renovación y aceptarla (FR-001–FR-004)', () => {
  it('la manual aparece elegida; la automática es siempre una elección activa', () => {
    expect(renovacionInicial(DATOS, BASE)).toBe('manual');
    expect(renovacionInicial(DATOS, null)).toBeNull();
    const html = vista();
    expect(html).toMatch(/<input type="radio" id="renovacion-manual"[^>]* checked=""/);
    expect(html).not.toMatch(/<input type="radio" id="renovacion-automatica"[^>]* checked=""/);
    expect(texto(html)).toContain('Automática · cargo anual');
    expect(html).not.toContain('id="acepta-renovacion"');
    expect(texto(html)).toContain('Continuar al pago');
  });

  it('una modalidad que solo admite la manual queda como en la 015 (US1.7)', () => {
    const html = vista(DATOS, form({ elegido: 'colaborador' }));
    expect(html).not.toContain('name="renovacion"');
    expect(texto(html)).toContain('Pago único que cubre doce meses. Sin renovación automática.');
  });

  it('el resumen dice cada cargo, el primero, el siguiente y cómo desactivarla; la casilla, el importe', () => {
    const html = vista(DATOS, automatica());
    const t = texto(html);
    expect(t).toContain(`Hoy${euros(2000)}`);
    expect(t).toContain(`Cada cargo${euros(2000)} una vez al año, hasta que la desactives.`);
    expect(t).toContain('Primer cargoHoy, al completar el pago en Stripe.');
    expect(t).toContain('Siguiente cargoEl 10/01/2028, y después, cada año.');
    expect(t).toContain('Cuando quieras, desde Mi membresía.');
    expect(t).toContain('No se te cobrará el importe nuevo sin que vuelvas a aceptarlo.');
    expect(t).toContain(`Acepto que se me cobren ${euros(2000)} cada año hasta que desactive la renovación automática.`);
    // La casilla nunca llega marcada.
    expect(html).toMatch(/<input id="acepta-renovacion" type="checkbox"/);
    expect(html).not.toMatch(/<input id="acepta-renovacion"[^>]* checked=""/);
  });

  it('sin aceptar, el error queda junto a la casilla', () => {
    const html = vista(DATOS, automatica({ faltaAceptar: true }));
    expect(html).toMatch(/<input id="acepta-renovacion"[^>]*aria-invalid="true"/);
    expect(texto(html)).toContain(T.faltaAceptar);
  });

  it('la aceptación viaja solo con la automática', async () => {
    const pedidos: [string, unknown][] = [];
    vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
      pedidos.push([url, init.body ? JSON.parse(String(init.body)) : null]);
      return new Response(JSON.stringify({}), { status: 200, headers: { 'Content-Type': 'application/json' } });
    });
    await iniciarPago('base');
    await iniciarPago('base', 'automatica');
    await cambiarRenovacion('manual', 3);
    await cambiarRenovacion('automatica', 4);
    await descartarActivacion();
    await abrirPortal();
    await pedirMembresia();
    await pedirMembresia(true);
    expect(pedidos.map(([url]) => url)).toEqual(['/api/area/yo/checkout', '/api/area/yo/checkout', '/api/area/yo/renovacion', '/api/area/yo/renovacion', '/api/area/yo/renovacion/descartar', '/api/area/yo/portal', '/api/area/yo/membresia', '/api/area/yo/membresia?actualizar=1']);
    expect(pedidos.slice(0, 4).map(([, cuerpo]) => cuerpo)).toEqual([
      { plan: 'base', renovacion: 'manual' },
      { plan: 'base', renovacion: 'automatica', acepta_renovacion: true },
      { modo: 'manual', version: 3 },
      { modo: 'automatica', version: 4, acepta_renovacion: true },
    ]);
  });
});

// ── US6 · Activarla con un año ya pagado ───────────────────────────────────────────────────

describe('US6: activarla sin cobrar hoy (FR-008, FR-030–FR-032)', () => {
  it('solo se ofrece la automática y se dice que hoy no se cobra nada', () => {
    expect(renovacionesDe(PAGADA, BASE)).toEqual(['automatica']);
    expect(renovacionInicial(PAGADA, BASE)).toBeNull();
    expect(modalidadInicial(PAGADA)).toBe('base');
    const html = vista(PAGADA, automatica());
    const t = texto(html);
    expect(t).toContain('Ya tienes pagada la cuota hasta el 21/12/2027.');
    expect(t).toContain('Hoy no se cobra nada.');
    expect(t).toContain(`Hoy${euros(0)}`);
    expect(t).toContain('Primer cargoEl 21/12/2027, 11:00, cuando termina lo que ya has pagado.');
    expect(t).toContain('Continuar en Stripe');
    expect(html).not.toContain('id="renovacion-manual"');
    // Las modalidades que no la admiten no se ofrecen.
    expect(html).not.toContain('id="modalidad-colaborador"');
    expect(textoPrimerCargo(null)).toBe(T.primerCargoHoy);
  });

  it('sin margen para programar el cargo, solo el motivo', () => {
    const motivo = 'Tu cuota termina en menos de una hora.';
    const html = vista({ ...PAGADA, automatica: { disponible: false, motivo, primer_cargo_en: null, siguiente_cargo_en: null } });
    expect(texto(html)).toContain(motivo);
    expect(html).not.toContain('type="submit"');
    expect(texto(html)).not.toContain(T.activarTitulo);
  });

  it('una activación sin terminar se continúa o se descarta; no se ofrece pagar', () => {
    const html = vista({ ...PAGADA, renovacion: SIN_TERMINAR });
    const t = texto(html);
    expect(t).toContain(T.sinTerminar);
    expect(t).toContain('Hoy no se cobra nada.');
    expect(html).toContain('>Continuar</button>');
    expect(html).toContain('>Descartarla</button>');
    expect(html).not.toContain('type="radio"');
    // Una dirección que no sea https nunca se ofrece.
    expect(vista({ ...PAGADA, renovacion: { ...SIN_TERMINAR, checkout_url: 'javascript:alert(1)' } })).not.toContain('>Continuar</button>');
  });

  it('cuándo se puede activar', () => {
    expect(planParaActivar(PAGADA, null)).toBe('base');
    expect(planParaActivar(PAGADA, 'colaborador')).toBe('base');
    expect(planParaActivar({ ...PAGADA, pagos_disponibles: false }, null)).toBeNull();
    expect(planParaActivar({ ...PAGADA, renovacion: ACTIVA }, null)).toBeNull();
    expect(planParaActivar({ ...PAGADA, automatica: { ...PAGADA.automatica, disponible: false } }, null)).toBeNull();
    expect(planParaActivar({ ...PAGADA, bloqueo: { motivo: 'suspendida', texto: 'No.', hasta: null } }, null)).toBeNull();
    expect(planParaActivar({ ...PAGADA, planes: [COLABORADOR] }, null)).toBeNull();
  });
});

// ── US3–US5 · El bloque Renovación ─────────────────────────────────────────────────────────

describe('US3: el bloque Renovación (FR-019, FR-020)', () => {
  const bloque = (renovacion: Renovacion, membresia = SOCIA, extra = {}) => renderToStaticMarkup(<VistaRenovacion renovacion={renovacion} membresia={membresia} {...extra} />);

  it('activa: importe, próximo cargo y fin de la anualidad, con sus dos acciones', () => {
    const t = texto(bloque(ACTIVA));
    expect(t).toContain('ModoAutomática · cargo anual');
    expect(t).toContain(`Importe${euros(2000)}`);
    expect(t).toContain('Próximo cargo21/12/2027, 11:00');
    expect(t).toContain('Tu anualidad termina21/12/2027, 11:00');
    expect(t).toContain('Gestionar el método de pago');
    expect(t).toContain('Desactivar la renovación');
    expect(t).not.toContain('Volver a activarla');
  });

  it('desactivada por la persona o por la asociación, con su motivo', () => {
    const propia = texto(bloque(DESACTIVADA));
    expect(propia).toContain('Renovación desactivada');
    expect(propia).toContain('No se te hará ningún cargo más.');
    expect(propia).toContain('Volver a activarla');
    const motivo = 'La cuota ha cambiado.';
    const ajena = texto(bloque({ ...DESACTIVADA, motivo: 'cambio_cuota', motivo_texto: motivo, acciones: [] }));
    expect(ajena).toContain(motivo);
    expect(ajena).not.toContain('Volver a activarla');
  });

  it('cobro fallido: el importe, el próximo intento y qué hacer (US5)', () => {
    const html = bloque(FALLIDA);
    const t = texto(html);
    expect(t).toContain('No hemos podido cobrar tu renovación');
    expect(t).toContain(`${euros(2000)} · Se volverá a intentar el 24/12/2027.`);
    expect(t).toContain('Tu membresía no se amplía hasta que se complete el pago.');
    expect(html).toMatch(/<button type="button" class="button"[^>]*>.*Gestionar el método de pago/);
    expect(textoIntento(null)).toBe('No hay más intentos de cobro previstos.');
  });

  it('cobrando y manual', () => {
    expect(texto(bloque({ ...ACTIVA, estado: 'cobrando', acciones: [] }))).toContain('Se está cobrando tu renovación');
    expect(texto(bloque(NINGUNA))).toContain('tu cuota no se renueva sola');
    expect(bloque(NINGUNA)).not.toContain('<button');
    expect(texto(bloque(NINGUNA, SOCIA, { onActivar: nada }))).toContain('Activar la renovación automática');
  });

  it('con la automática en marcha basta su bloque; quien nunca ha sido socio no lo ve', () => {
    const enMarcha = vista({ ...PAGADA, renovacion: ACTIVA, bloqueo: { motivo: 'renovacion_automatica', texto: 'Ya la tienes.', hasta: null } });
    expect(enMarcha).toContain('id="renovacion"');
    expect(enMarcha).not.toContain('id="pagar"');
    expect(vista()).not.toContain('id="renovacion"');
    // Quien la tuvo conserva el acceso a su tarjeta, aunque ya no se ofrezca (FR-025, T070).
    const conTarjeta: Renovacion = { ...NINGUNA, acciones: ['metodo_pago'] };
    expect(vista({ ...DATOS, membresia: SOCIA, planes: [COLABORADOR], renovacion: conTarjeta })).toContain('Gestionar el método de pago');
    // Si ningún plan la admite, la pantalla es la de la 015 (FR-056).
    expect(vista({ ...DATOS, membresia: SOCIA, planes: [COLABORADOR] })).not.toContain('id="renovacion"');
  });

  it('el componente con estado pinta lo mismo, sin diálogo abierto', () => {
    const html = renderToStaticMarkup(<BloqueRenovacion renovacion={ACTIVA} membresia={SOCIA} onCambio={nada} onSinSesion={nada} />);
    expect(html).toContain('aria-haspopup="dialog"');
    expect(html).not.toContain('role="dialog"');
  });
});

describe('US3: confirmar cada acción (FR-022–FR-025)', () => {
  const dialogo = (accion: 'desactivar' | 'reanudar' | 'descartar', renovacion: Renovacion, extra = {}) => renderToStaticMarkup(<DialogoRenovacion accion={accion} renovacion={renovacion} vigenteHasta={SOCIA.vigente_hasta} {...extra} />);

  it('desactivar dice qué se conserva y hasta cuándo', () => {
    expect(texto(dialogo('desactivar', ACTIVA))).toContain('Conservas tu membresía, tu número y tu carnet hasta el 21/12/2027, 11:00.');
    expect(textoDesactivar(ACTIVA, null)).toBe('No se te hará ningún cargo más.');
    expect(textoDesactivar(FALLIDA, null)).toBe(T.desactivarConFallo);
  });

  it('volver a activarla pide aceptar otra vez el importe', () => {
    const html = dialogo('reanudar', DESACTIVADA, { faltaAceptar: true });
    expect(texto(html)).toContain(`El próximo cargo será de ${euros(2000)}, el 21/12/2027, 11:00.`);
    expect(texto(html)).toContain(textoAceptacion(2000));
    expect(texto(html)).toContain(T.faltaAceptar);
    expect(html).not.toMatch(/id="reanudar-acepta"[^>]* checked=""/);
  });

  it('un fallo queda en el diálogo y se puede reintentar', () => {
    const html = dialogo('desactivar', ACTIVA, { error: 'Stripe no responde. No se ha cambiado nada.' });
    expect(html).toContain('role="alert"');
    expect(html).toContain('>Reintentar</button>');
    expect(texto(dialogo('descartar', SIN_TERMINAR))).toContain('Tu membresía no cambia');
    expect(mensajeDeFallo({ tipo: 'limite', mensaje: 'Demasiados intentos.', segundos: 60 })).toContain('Demasiados intentos.');
    expect(mensajeDeFallo({ tipo: 'no_disponible' })).not.toBe('');
  });
});

// ── US4 · Volver del portal ────────────────────────────────────────────────────────────────

describe('US4: la vuelta de Stripe (FR-026)', () => {
  it('pide el estado real y, sin sesión, vuelve aquí tras entrar', () => {
    expect(esVuelta('?actualizar=1')).toBe(true);
    expect(esVuelta('?actualizar=0')).toBe(false);
    expect(esVuelta('')).toBe(false);
    expect(destinoSeguro(RUTA_VUELTA)).toBe(RUTA_VUELTA);
    for (const otra of [`${RUTA_VUELTA}&x=1`, '/area-penasagra/membresia?actualizar=2', `//malo.example${RUTA_VUELTA}`]) expect(destinoSeguro(otra)).toBe(INICIO_AREA);
    const caducada = renderToStaticMarkup(<CuerpoMembresia resultado={{ tipo: 'sin_sesion', mensaje: '' }} form={form()} vuelta />);
    expect(caducada).toContain(`href="${rutaAcceso(RUTA_VUELTA).replace(/&/g, '&amp;')}"`);
  });
});

// ── Inicio, Mis pagos, resultado y Perfil ──────────────────────────────────────────────────

describe('US3 y US5: la renovación en el resto del área (FR-018, FR-021, FR-039)', () => {
  it('Inicio: el próximo cargo tras el carnet y el fallo antes, sin ofrecer otro pago', () => {
    expect(lineaRenovacion(ACTIVA, SOCIA)).toBe(`Próximo cargo: ${euros(2000)}, el 21/12/2027, 11:00.`);
    expect(lineaRenovacion(DESACTIVADA, SOCIA)).toBe('No se te hará ningún cargo más. Tu anualidad termina el 21/12/2027, 11:00.');
    const caducada: DatosMembresia = { ...SOCIA, estado: 'caducada', vigente_hasta: null, caducada_en: '2027-12-21T10:00:00.000Z' };
    const fallo = renderToStaticMarkup(<BloqueMembresia membresia={caducada} renovacion={FALLIDA} />);
    expect(fallo.indexOf('id="mi-renovacion"')).toBeLessThan(fallo.indexOf('id="renovar"'));
    expect(texto(fallo)).toContain('No hemos podido cobrar tu renovación');
    expect(texto(fallo)).not.toContain('Renovar mi cuota');
    expect(texto(renderToStaticMarkup(<BloqueMembresia membresia={caducada} />))).toContain('Renovar mi cuota');
  });

  const pago = { id: 9, finalidad: 'cuota_renovacion' as const, concepto: 'Cuota anual de socio · Base · Renovación', plan: { codigo: 'base' as const, nombre: 'Base' }, renovacion: 'automatica' as const, importe_centimos: 2000, reembolsado_centimos: 500, moneda: 'EUR' as const, estado: 'reembolsado_parcial' as const, estado_texto: 'Reembolsado en parte', abierto: false, en_revision: false, creado_en: '2027-01-10T09:00:00.000Z', pagado_en: '2027-01-10T09:00:00.000Z', url_recibo: null, checkout_url: null };

  it('Mis pagos: la renovación automática, lo devuelto y el cobro fallido', () => {
    const t = texto(renderToStaticMarkup(<ListaPagos pagina={{ total: 1, pagos: [pago] }} desplazamiento={0} />));
    expect(t).toContain('Renovación automática');
    expect(t).toContain(`Devuelto${euros(500)}`);
    const fallido = renderToStaticMarkup(<ListaPagos pagina={{ total: 1, pagos: [{ ...pago, estado: 'fallido', estado_texto: 'Cobro fallido', reembolsado_centimos: 0 }] }} desplazamiento={0} />);
    expect(fallido).toContain('href="/area-penasagra/membresia"');
    expect(texto(fallido)).not.toContain('Devuelto');
  });

  it('el resultado de un cobro fallido lleva a Mi membresía', () => {
    const resultado: PagoResultado = { ...pago, estado: 'fallido', estado_texto: 'Cobro fallido', reembolsado_centimos: 0, membresia: null, pedido: null };
    const html = renderToStaticMarkup(<CuerpoResultado vista={{ tipo: 'pago', pago: resultado, agotado: false }} id={9} cancelado={false} />);
    expect(texto(html)).toContain(T.cobroFallidoResultado);
  });

  it('Mi perfil explica la diferencia antes de la baja, solo a quien le sirve', () => {
    expect(texto(renderToStaticMarkup(<DarseDeBaja renovacion={ACTIVA} />))).toContain('desactiva la renovación automática en Mi membresía');
    for (const renovacion of [null, DESACTIVADA]) expect(texto(renderToStaticMarkup(<DarseDeBaja renovacion={renovacion} />))).not.toContain('renovación automática');
  });
});

// ── Panel ──────────────────────────────────────────────────────────────────────────────────

const PLAN: PlanPanel = { id: 1, codigo: 'base', nombre: 'Base', descripcion: '', importe_centimos: 2000, moneda: 'EUR', visible: true, renovacion_manual: true, renovacion_automatica: true, stripe_price_unico: null, stripe_price_recurrente: 'price_Rec1', contratable: false, motivo_no_contratable: 'No.', contratable_automatica: true, motivo_no_contratable_automatica: null, renovaciones_activas: 3, version: 4, actualizado_en: '2026-12-22T10:00:00.000Z' };

describe('US1 y US10: el plan en el panel (FR-035, FR-048)', () => {
  const editor = (p: PlanPanel, extra = {}) => renderToStaticMarkup(<VistaEditorPlan plan={p} f={formularioDePlan(p)} errores={{}} enviando={false} aviso={null} onCambio={nada} onGuardar={nada} onRecargar={nada} {...extra} />);

  it('se editan la renovación automática y su precio, y se envían', () => {
    const html = editor(PLAN);
    expect(html).toMatch(/<input id="plan-precio-recurrente"[^>]* value="price_Rec1"/);
    expect(html).toContain(AYUDA_PRECIO_RECURRENTE);
    expect(html).not.toContain('disabled=""');
    const f = formularioDePlan(PLAN);
    expect(cuerpoPlan({ ...f, recurrente: ' price_Otro ' }, 4)).toMatchObject({ renovacion_automatica: true, stripe_price_recurrente: 'price_Otro', version: 4 });
    expect(cuerpoPlan({ ...f, recurrente: ' ' }, 4).stripe_price_recurrente).toBeNull();
    expect(validarPlan({ ...f, recurrente: 'prod_1' })).toEqual({ recurrente: ERROR_PRECIO });
    expect(editor(PLAN, { errores: { recurrente: ERROR_PRECIO } })).toMatch(/id="plan-precio-recurrente"[^>]*aria-invalid="true"/);
  });

  it('la tarjeta dice si se puede contratar y, si no, por qué', () => {
    expect(textoAutomatica({ ...PLAN, renovacion_automatica: false })).toBe('No disponible');
    expect(textoAutomatica(PLAN)).toBe('Disponible');
    expect(textoAutomatica({ ...PLAN, contratable_automatica: false, motivo_no_contratable_automatica: 'Importe pendiente de aprobación.' })).toBe('Activada, pero no se puede contratar. Importe pendiente de aprobación.');
    expect(texto(renderToStaticMarkup(<VistaPlanes planes={[PLAN]} />))).toContain('Renovación automáticaDisponible');
  });

  it('cambiar la cuota dice antes a cuántos socios afecta; dejarla vacía o igual, a ninguno', () => {
    const f = formularioDePlan(PLAN);
    expect(renovacionesAfectadas(PLAN, f)).toBe(0);
    expect(renovacionesAfectadas(PLAN, { ...f, importe: '' })).toBe(0);
    expect(renovacionesAfectadas(PLAN, { ...f, importe: '25' })).toBe(3);
    expect(renovacionesAfectadas({ ...PLAN, renovaciones_activas: 0 }, { ...f, importe: '25' })).toBe(0);
    const t = texto(renderToStaticMarkup(<DialogoCuota abierto plan={PLAN} f={{ ...f, importe: '25' }} onConfirmar={nada} onCerrar={nada} />));
    expect(t).toContain(`La cuota Base pasará a ${euros(2500)}. Se desactivará la renovación automática de 3 socios, que aceptaron otro importe.`);
    expect(t).toContain('Se les avisará por correo.');
    expect(texto(editor(PLAN))).toContain('La tienen en marcha 3 socios.');
    expect(socios(1)).toBe('1 socio');
  });
});

const SUSCRIPCION: SuscripcionPanel = { estado: 'activa', estado_texto: 'Activa', plan: { codigo: 'base', nombre: 'Base' }, importe_centimos: 2000, aceptada_en: '2026-12-21T10:00:00.000Z', condiciones_version: '2027-01', proximo_cargo_en: '2027-12-21T10:00:00.000Z', periodo_fin: '2027-12-21T10:00:00.000Z', motivo_texto: null, desactivada_en: null, cancelacion_pendiente: false, stripe_subscription_id: 'sub_test_1' };
const ANUALIDAD: AnualidadPanel = { id: 5, plan: { codigo: 'base', nombre: 'Base' }, inicio: '2026-12-21T10:00:00.000Z', fin: '2027-12-21T10:00:00.000Z', origen: 'stripe', medio: null, importe_centimos: 2000, moneda: 'EUR', motivo: null, cobrado_el: null, registrada_por: null, registrada_en: '2026-12-21T10:00:00.000Z', vigente: true, revocada_en: null, motivo_revocacion: null, revocada_por: null, pago_id: 12 };
const SOCIO: SocioFicha = { id: 9, cuenta_id: 3, numero: 1, nombre: 'Ana', apellidos: 'Vega', correo: 'ana@example.test', plan: { codigo: 'base', nombre: 'Base' }, estado: 'activa', estado_cuenta: 'activa', alta: '2026-12-21T10:00:00.000Z', vencimiento: '2027-12-21T10:00:00.000Z', renovacion: 'automatica', origen_alta: 'stripe', telefono: null, verificada: true, invitacion_pendiente: false, vigente_hasta: '2027-12-21T10:00:00.000Z', inicio_siguiente: null, suspendido_en: null, motivo_suspension: null, version: 1, anualidades: [ANUALIDAD], carnet_emitido_en: null, ultimas_acciones: [], suscripcion: SUSCRIPCION, avisos: { ultimos: [], total: 0, reenviables: [] } };

describe('US8: la renovación en la ficha del socio y «Resincronizar» (FR-046, FR-047)', () => {
  const bloque = (s: SocioFicha, extra = {}) => renderToStaticMarkup(<BloqueSuscripcion s={s} onResincronizar={nada} {...extra} />);

  it('estado, lo aceptado, el próximo cargo y la referencia', () => {
    const t = texto(bloque(SOCIO));
    expect(t).toContain(`Importe aceptado${euros(2000)} / año`);
    expect(t).toContain('Aceptada el21/12/2026, 11:00 · condiciones 2027-01');
    expect(t).toContain('Próximo cargo21/12/2027, 11:00');
    expect(t).toContain('sub_test_1');
    expect(t).toContain(AYUDA_RESINCRONIZAR);
    for (const [accion, efecto] of EFECTOS_ACCIONES) expect(t).toContain(accion + efecto);
  });

  it('desactivada: desde cuándo y por qué, y la cancelación pendiente', () => {
    const t = texto(bloque({ ...SOCIO, suscripcion: { ...SUSCRIPCION, estado: 'terminada', estado_texto: 'Terminada', proximo_cargo_en: null, periodo_fin: null, desactivada_en: '2027-02-01T10:00:00.000Z', motivo_texto: 'La cuota ha cambiado.', cancelacion_pendiente: true } }));
    expect(t).toContain('Desactivada el01/02/2027, 11:00');
    expect(t).toContain('MotivoLa cuota ha cambiado.');
    expect(t).toContain(CANCELACION_PENDIENTE);
    expect(t).not.toContain('Próximo cargo');
  });

  it('quien nunca la tuvo también se puede resincronizar', () => {
    const t = texto(bloque({ ...SOCIO, suscripcion: null }));
    expect(t).toContain(SIN_SUSCRIPCION);
    expect(t).toContain('Resincronizar');
    expect(t).not.toContain('Qué hace cada acción');
  });

  it('el resultado: los cambios, «Todo estaba al día» o el fallo', () => {
    const cambios = ['Anualidad concedida del 21/12/2027 al 21/12/2028.', 'Próximo cargo: 21/12/2028.'];
    const hecha = bloque(SOCIO, { sincronizacion: { tipo: 'hecha', cambios } });
    for (const c of cambios) expect(hecha).toContain(`<li>${c}</li>`);
    expect(texto(bloque(SOCIO, { sincronizacion: { tipo: 'hecha', cambios: [] } }))).toContain(TODO_AL_DIA);
    expect(bloque(SOCIO, { sincronizacion: { tipo: 'error', mensaje: 'Stripe no responde.' } })).toMatch(/role="alert">Stripe no responde\./);
    expect(bloque(SOCIO, { sincronizacion: { tipo: 'enviando' } })).toMatch(/disabled="" aria-busy="true"/);
  });

  it('suspender y revocar avisan de que la desactivan; reactivar, de que no vuelve (FR-034, FR-036)', () => {
    const ahora = Date.parse('2027-03-01T00:00:00Z');
    expect(renovacionEnMarcha(SOCIO)).toBe(true);
    expect(efectoEnRenovacion('suspender', SOCIO, null, ahora)).toBe(EFECTO_DESACTIVA);
    expect(efectoEnRenovacion('revocar', SOCIO, ANUALIDAD, ahora)).toBe(EFECTO_DESACTIVA);
    expect(efectoEnRenovacion('revocar', SOCIO, ANUALIDAD, Date.parse('2028-01-01T00:00:00Z'))).toBeNull();
    expect(efectoEnRenovacion('regenerar', SOCIO, null, ahora)).toBeNull();
    expect(efectoEnRenovacion('reactivar', SOCIO, null, ahora)).toBe(EFECTO_NO_REACTIVA);
    for (const accion of ['suspender', 'reactivar'] as const) expect(efectoEnRenovacion(accion, { ...SOCIO, suscripcion: null }, null, ahora)).toBeNull();
    const dialogo = renderToStaticMarkup(<DialogoAccionSocio accion="suspender" s={SOCIO} motivo="" error={null} enviando={false} onMotivo={nada} onConfirmar={nada} onCerrar={nada} />);
    expect(texto(dialogo)).toContain(EFECTO_DESACTIVA);
  });

  it('ninguna acción de la ficha cobra, devuelve o cambia la renovación (FR-045)', () => {
    const html = renderToStaticMarkup(<VistaFichaSocio s={SOCIO} onAccion={nada} onRevocar={nada} onResincronizar={nada} />);
    const botones = [...html.matchAll(/<button[^>]*>(.*?)<\/button>/g)].map((m) => texto(m[1]).trim());
    expect(botones).toEqual(['Resincronizar', 'Revocar', 'Suspender membresía', 'Regenerar carnet']);
  });
});

describe('US2, US5 y US7: pagos, reembolsos, disputas e incidencias en el panel', () => {
  it('el filtro por renovación viaja en la dirección (FR-046)', () => {
    expect(urlDePagos({ ...SIN_FILTROS_PAGOS, renovacion: 'automatica' })).toBe('/admin/area-penasagra/pagos?renovacion=automatica');
    expect(filtrosPagosDeUrl('?renovacion=automatica').renovacion).toBe('automatica');
    expect(filtrosPagosDeUrl('?renovacion=anual').renovacion).toBe('');
    expect(renderToStaticMarkup(<FiltrosListaPagos filtros={SIN_FILTROS_PAGOS} error={null} onCambiar={nada} />)).toContain('<option value="automatica">Automática</option>');
    expect(ESTADOS_FILTRO_PAGO.fallido).toBe('No se pudo iniciar o cobrar');
  });

  it('la ficha del pago: renovación, factura, suscripción, reembolso y disputa', () => {
    const p: PagoFicha = { id: 12, persona: { cuenta_id: 3, nombre: 'Ana Vega', numero_socio: 1, estado_cuenta: 'activa' }, plan: { codigo: 'base', nombre: 'Base' }, finalidad: 'cuota_renovacion', concepto: 'Cuota', renovacion: 'automatica', importe_centimos: 2000, cobrado_centimos: 2000, moneda: 'EUR', reembolsado_centimos: 500, estado: 'disputado', estado_texto: 'Disputa perdida', creado_en: '2026-12-21T10:00:00Z', pagado_en: '2026-12-21T10:00:00Z', incidencia_abierta: false, en_revision: false, modo_real: false, stripe: { checkout: null, payment_intent: 'pi_1', precio: null, checkout_expira_en: null, factura: 'in_1', suscripcion: 'sub_1' }, disputa: 'Perdida', anualidad: null, pedido: null, avisos: [], incidencias: [], url_recibo: null, motivo_fallo: null };
    const html = renderToStaticMarkup(<VistaFichaPago p={p} />);
    expect(html).toContain('<dt>Renovación</dt><dd>Automática</dd>');
    expect(html).toContain(`<dt>Reembolsado</dt><dd>${euros(500)}</dd>`);
    expect(html).toContain('<dt>Disputa</dt><dd>Perdida</dd>');
    expect(html).toContain('<code>in_1</code>');
    expect(html).toContain('aria-label="Copiar la referencia de la suscripción"');
    expect(renderToStaticMarkup(<VistaFichaPago p={{ ...p, disputa: null }} />)).not.toContain('<dt>Disputa</dt>');
  });

  it('las incidencias nuevas, con lo necesario para revisarlas, y las que cierra el sistema', () => {
    for (const tipo of ['factura', 'cobro_fallido', 'reembolso', 'disputa', 'suscripcion'] as const) expect(TIPOS_INCIDENCIA[tipo]).toBeTruthy();
    expect(esperadoRecibido({ tipo: 'cobro_fallido', datos: { esperado: 2000, factura: 'in_1' } })).toBe(`Importe de la renovación: ${euros(2000)}`);
    expect(esperadoRecibido({ tipo: 'disputa', datos: { disputa: 'needs_response', recibido: 2000 } })).toBe(`Importe disputado: ${euros(2000)}`);
    expect(esperadoRecibido({ tipo: 'suscripcion', datos: { suscripcion: 'sub_9' } })).toBe('Suscripción en Stripe: sub_9');
    expect(esperadoRecibido({ tipo: 'reembolso', datos: { esperado: 2000, recibido: 500 } })).toBeNull();
    const i: IncidenciaPago = { id: 1, pago_id: 12, persona: null, tipo: 'cobro_fallido', tipo_texto: 'Cobro fallido', detalle: 'Stripe no ha podido cobrar.', datos: { esperado: 2000 }, estado: 'resuelta', nota_resolucion: 'Stripe cobró después la factura.', resuelta_por: 'el sistema', resuelta_en: '2026-12-22T10:00:00Z', creado_en: '2026-12-21T10:00:00Z', version: 2 };
    expect(texto(renderToStaticMarkup(<TablaIncidencias datos={{ total: 1, incidencias: [i] }} desplazamiento={0} filtrando={false} onPagina={nada} />))).toContain('por el sistema: «Stripe cobró después la factura.»');
  });

  it('la auditoría nombra cada acción nueva (FR-052)', () => {
    for (const accion of ['renovacion.aceptada', 'renovacion.activada', 'renovacion.desactivada', 'renovacion.reanudada', 'renovacion.descartada', 'renovacion.cancelada_en_stripe', 'pago.cobro_fallido', 'pago.reembolsado', 'pago.disputa', 'socio.resincronizado']) expect(nombreAccion(accion)).not.toBe(accion);
  });
});
