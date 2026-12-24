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
import { condicionesTexto, DatosCuenta, DialogoAccion, EstadoCuenta, MembresiaDeCuenta, TEXTO_PENDIENTE, TEXTOS_ACCION } from '@/components/admin/area/FichaCuenta';
import { DialogoInvitar, FORMULARIO_INVITAR, INVITACION_PENDIENTE, INVITAR_INICIAL, TablaCuentas, TEXTO_INVITAR, validarInvitar, type FaseInvitar } from '@/components/admin/area/Cuentas';
import { FormularioInvitacion, InvitacionNoSirve, PantallaInvitacion } from '@/area/pantallas/Invitacion';
import { TEXTOS } from '@/area/lib/textos';
import { DEBES_ACEPTAR } from '@/area/lib/validacion';
import { NOTA_PLANES, textoImporte, VistaPlanes } from '@/components/admin/area/Planes';
import { CONFLICTO_PLAN, cuerpoPlan, formularioDePlan, importeEnEuros, NOTA_PAGO_EN_LINEA, validarPlan, VistaEditorPlan, type FormularioPlan } from '@/components/admin/area/EditorPlan';
import AreaAdminPlanes from '@/components/admin/area/AreaAdmin';
import { AccionesSocio, anualidadSiguiente, CONFLICTO_FICHA, DialogoAccionSocio, EFECTO_REVOCAR_VIGENTE, mensajeConflicto, rutaAccion, situacionAnualidad, TEXTOS_ACCION_SOCIO, VistaFichaSocio, type AccionSocio } from '@/components/admin/area/FichaSocio';
import { DialogoExportar, errorFiltros, filtrosDeUrl, FiltrosListaSocios, nombreArchivo, SIN_FILTROS, TablaSocios, textoExportar, urlDeFiltros, type FiltrosSocios } from '@/components/admin/area/Socios';
import { ESTADOS_MEMBRESIA, origenTexto } from '@/components/admin/area/lib/formato';
import type { AnualidadPanel, CuentaPanelFicha, Pagina, PlanPanel, ResumenArea, SocioFicha, SocioFila } from '@/components/admin/area/lib/api';
import { enlaceIndicador, fechaDia, validarPeriodo, VistaResumen } from '@/components/admin/area/Resumen';
import { VistaCarnet } from '@/area/componentes/Carnet';
import { AvisoSuspension, BloqueMembresia, CarnetDelSocio, HazteSocio, Renovar } from '@/area/pantallas/Inicio';
import type { Carnet, Membresia, PlanArea } from '@/area/lib/cuenta';
import { comprobar, textoLimite, tokenDeRuta, VistaVerificador } from '@/area/pantallas/Verificador';
import Site from '@/components/Site';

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
  it('Socios y Planes en su sitio (la 015 añade Cuotas y pagos e Incidencias entre Cuentas y Planes; la 017, Avisos y Ajustes al final; la 018, Empresas y ventajas; la 019, Vinculaciones; la 020, Quedadas y Organizadores; la 021, Rutas; la 022, Campañas y Pedidos; la 023, Publicaciones; la 024, Comunicaciones)', () => {
    const menus = SECCIONES_AREA.map((s) => s.menu).filter((m) => !['Cuotas y pagos', 'Incidencias', 'Empresas y ventajas', 'Campañas', 'Pedidos', 'Publicaciones', 'Vinculaciones', 'Quedadas', 'Rutas', 'Organizadores', 'Comunicaciones', 'Avisos', 'Ajustes del área'].includes(m));
    expect(menus).toEqual(['Resumen', 'Socios', 'Cuentas', 'Planes', 'Auditoría']);
    expect(CON_FICHA.filter((r) => !['pagos', 'ventajas', 'campanas', 'pedidos', 'publicaciones', 'vinculaciones', 'quedadas', 'rutas', 'comunicaciones', 'ajustes'].includes(r))).toEqual(['socios', 'cuentas', 'planes']);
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
  invitacion_pendiente: false,
  invitada_en: null,
  invitada_por: null,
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
  // Feature 015 · US7.9: campo aditivo; nulo en las anualidades que no vienen de un pago.
  pago_id: null,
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
  suscripcion: null,
  // Feature 017 · US6 (se prueba en area-avisos.test.tsx).
  avisos: { ultimos: [], total: 0, reenviables: [] },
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

// ── US2 · Carnet e inicio según la membresía (FR-018–FR-023, FR-052) ─────────────────────────

const CARNET: Carnet = {
  numero: 42,
  nombre: 'Ana',
  apellidos: 'Vega Ruiz',
  plan: { codigo: 'base', nombre: 'Base' },
  estado: 'activa',
  vigente_hasta: '2027-12-21T10:32:00.000Z',
  emitido_en: '2026-12-21T10:32:00.000Z',
  qr: { tamano: 29, trazado: 'M4 4h7v1h-7zM4 5h1v1h-1z' },
};

const SIN_IMPORTE: PlanArea = {
  codigo: 'base',
  nombre: 'Base',
  descripcion: '',
  importe_centimos: null,
  moneda: 'EUR',
  renovacion_manual: true,
  renovacion_automatica: false,
  contratable: false,
  motivo_no_contratable: 'Importe pendiente de aprobación.',
};

const CON_IMPORTE: PlanArea = {
  ...SIN_IMPORTE,
  codigo: 'colaborador',
  nombre: 'Colaborador',
  descripcion: 'Descripción de prueba.',
  importe_centimos: 3000,
  motivo_no_contratable: 'El alta en línea está temporalmente indisponible.',
};

const MEMBRESIA: Membresia = { estado: 'sin_membresia', numero: null, plan: null, renovacion: null, vigente_hasta: null, caducada_en: null, pago_abierto_id: null };

/** Texto visible del marcado, sin etiquetas. */
const texto = (html: string) => html.replace(/<[^>]+>/g, '');

describe('Carnet (US2, FR-018–FR-020)', () => {
  it('número, nombre, modalidad, estado, vigencia, QR y «Corremos por Adriana»', () => {
    const html = renderToStaticMarkup(<VistaCarnet carnet={CARNET} />);
    expect(texto(html)).toContain('N.º de socio 0042');
    expect(texto(html)).toContain('Ana Vega Ruiz');
    expect(html).toContain('<span class="area-carnet-etiqueta">Base</span>');
    expect(html).toContain('<span class="area-carnet-etiqueta area-carnet-activa">Activa</span>');
    expect(texto(html)).toContain('Válida hasta 21/12/2027, 11:32');
    expect(html).toContain('<time dateTime="2027-12-21T10:32:00.000Z">');
    expect(texto(html)).toContain('Ampliar QR');
    expect(texto(html)).toContain('Corremos por Adriana');
    // El género no se guarda: nada de «Socia n.º» (FR-018).
    expect(html).not.toMatch(/Socia|Socio n\.º/);
  });

  it('el QR es un <svg role="img"> propio con un único <path>, sin estilos en línea (R11)', () => {
    const html = renderToStaticMarkup(<VistaCarnet carnet={CARNET} />);
    expect(html).toMatch(/<svg class="area-carnet-qr" viewBox="0 0 29 29" role="img" aria-label="Código QR del carnet" shape-rendering="crispEdges">/);
    expect(html).toContain('<path d="M4 4h7v1h-7zM4 5h1v1h-1z" fill="#000"></path>');
    expect(html.match(/fill="#000"/g)).toHaveLength(1);
    expect(html).not.toContain('style=');
    expect(html).not.toContain('role="dialog"');
  });

  it('«Ampliar QR»: diálogo modal con el QR grande y «Cerrar» (FR-020)', () => {
    const html = renderToStaticMarkup(<VistaCarnet carnet={CARNET} ampliado />);
    expect(html).toContain('role="dialog"');
    expect(html).toContain('aria-modal="true"');
    expect(html).toMatch(/<h2 id="[^"]+">Código QR del carnet<\/h2>/);
    expect(html).toContain('class="area-carnet-qr-grande"');
    expect(texto(html)).toContain('Enséñalo en el comercio');
    expect(html).toContain('>Cerrar</button>');
  });
});

// Feature 018: el directorio se pide aparte; aquí, sin ninguna ventaja.
const SIN_VENTAJAS = { tipo: 'ok' as const, datos: { empresas: [] } };

describe('Inicio según la membresía (US2, FR-022)', () => {
  it('activa: el carnet y, sin ninguna ventaja, «Aún no hay ventajas publicadas»', () => {
    const html = renderToStaticMarkup(<CarnetDelSocio ventajas={SIN_VENTAJAS} carnet={{ tipo: 'ok', datos: CARNET }} />);
    expect(html).toContain('class="area-carnet"');
    expect(texto(html)).toContain('Ventajas');
    expect(texto(html)).toContain('Aún no hay ventajas publicadas.');
    expect(html.indexOf('area-carnet')).toBeLessThan(html.indexOf('Aún no hay ventajas'));
  });

  it('activa: las cinco variantes de la petición del carnet (FR-052)', () => {
    const carga = renderToStaticMarkup(<CarnetDelSocio ventajas={SIN_VENTAJAS} carnet={null} />);
    expect(carga).toContain('aria-busy="true"');
    expect(carga).toContain('Cargando tu carnet…');
    expect(carga).toContain('Aún no hay ventajas publicadas.');
    const error = renderToStaticMarkup(<CarnetDelSocio ventajas={SIN_VENTAJAS} carnet={{ tipo: 'red', mensaje: 'Sin conexión.' }} onReintentar={nada} />);
    expect(error).toContain('role="alert"');
    expect(error).toContain('Sin conexión.');
    expect(error).toContain('>Reintentar</button>');
    const caducada = renderToStaticMarkup(<CarnetDelSocio ventajas={SIN_VENTAJAS} carnet={{ tipo: 'sin_sesion', mensaje: '' }} />);
    expect(caducada).toContain('Volver a entrar');
    const denegado = renderToStaticMarkup(<CarnetDelSocio ventajas={SIN_VENTAJAS} carnet={{ tipo: 'denegado', mensaje: 'No tienes una membresía activa.' }} />);
    expect(denegado).toContain('No tienes una membresía activa.');
    expect(denegado).not.toContain('class="area-carnet"');
    const apagada = renderToStaticMarkup(<CarnetDelSocio ventajas={SIN_VENTAJAS} carnet={{ tipo: 'no_disponible' }} />);
    expect(apagada).toContain('Esta sección no está disponible.');
  });

  it('sin membresía: «Hazte socio» con «Importe pendiente de aprobación», sin importes inventados', () => {
    const html = renderToStaticMarkup(<HazteSocio planes={{ tipo: 'ok', datos: { planes: [SIN_IMPORTE] } }} />);
    expect(html).toContain('<h2 id="hazte-socio">Hazte socio</h2>');
    expect(html).toContain('<h3>Base</h3>');
    expect(texto(html)).toContain('Importe pendiente de aprobación');
    // El motivo coincide con el importe pendiente: aparece una sola vez.
    expect(texto(html).match(/Importe pendiente de aprobación/g)).toHaveLength(1);
    expect(html).not.toMatch(/€|\d+,\d\d/);
    expect(texto(html)).toContain('la asociación puede registrar tu cuota a mano');
    expect(html).toContain('<a class="text-link" href="/contacto">Contactar con la asociación</a>');
  });

  it('sin membresía: una modalidad con importe muestra los euros y por qué aún no se contrata', () => {
    const html = renderToStaticMarkup(<HazteSocio planes={{ tipo: 'ok', datos: { planes: [SIN_IMPORTE, CON_IMPORTE] } }} />);
    expect(texto(html)).toContain('30,00\u00a0€');
    expect(texto(html)).toContain('Descripción de prueba.');
    expect(texto(html)).toContain('El alta en línea está temporalmente indisponible.');
    expect(html.indexOf('Base')).toBeLessThan(html.indexOf('Colaborador'));
  });

  it('sin membresía: sin modalidades visibles y variantes de carga y error', () => {
    expect(texto(renderToStaticMarkup(<HazteSocio planes={{ tipo: 'ok', datos: { planes: [] } }} />))).toContain('La asociación aún no ha publicado las modalidades.');
    const carga = renderToStaticMarkup(<HazteSocio planes={null} />);
    expect(carga).toContain('Cargando las modalidades…');
    expect(carga).toContain('href="/contacto"');
    const error = renderToStaticMarkup(<HazteSocio planes={{ tipo: 'error', mensaje: 'Fallo.' }} onReintentar={nada} />);
    expect(error).toContain('>Reintentar</button>');
  });

  it('caducada: «Renovar» con «Caducó el …», el número que se conserva y el enlace a /contacto', () => {
    const html = renderToStaticMarkup(<Renovar membresia={{ ...MEMBRESIA, estado: 'caducada', numero: 42, plan: { codigo: 'base', nombre: 'Base' }, caducada_en: '2027-12-21T10:32:00.000Z' }} />);
    expect(html).toContain('<h2 id="renovar">Renovar</h2>');
    expect(texto(html)).toContain('Caducó el 21/12/2027, 11:32.');
    expect(texto(html)).toContain('Tu carnet ya no es válido.');
    expect(texto(html)).toContain('Al renovar conservas tu número de socio, 0042.');
    expect(html).toContain('href="/contacto"');
    expect(html).not.toContain('area-carnet');
  });

  it('suspendida: aviso sin carnet', () => {
    const html = renderToStaticMarkup(<AvisoSuspension />);
    expect(html).toContain('Membresía suspendida');
    expect(texto(html)).toContain('tu carnet no es válido');
    expect(html).not.toContain('area-carnet');
  });

  it('el bloque elige según el estado', () => {
    const bloque = (estado: Membresia['estado']) => renderToStaticMarkup(<BloqueMembresia membresia={{ ...MEMBRESIA, estado, numero: 7, caducada_en: '2027-12-21T10:32:00.000Z' }} />);
    expect(bloque('activa')).toContain('Cargando tu carnet…');
    expect(bloque('sin_membresia')).toContain('Hazte socio');
    expect(bloque('caducada')).toContain('Renovar');
    expect(bloque('suspendida')).toContain('Membresía suspendida');
  });
});

// ── US3 · Verificador público (FR-024–FR-030, research R19) ──────────────────────────────────

const TOKEN = 'a'.repeat(43);

/** `fetch` falso que responde una vez con el estado, las cabeceras y el cuerpo indicados. */
function respuesta(status: number, cuerpo: unknown, cabeceras: Record<string, string> = {}): { pedir: typeof fetch; llamadas: [string, RequestInit | undefined][] } {
  const llamadas: [string, RequestInit | undefined][] = [];
  const pedir = (async (url: string, init?: RequestInit) => {
    llamadas.push([url, init]);
    return new Response(cuerpo === undefined ? null : JSON.stringify(cuerpo), { status, headers: cabeceras });
  }) as typeof fetch;
  return { pedir, llamadas };
}

describe('Verificador: marcado (US3)', () => {
  it('carga: «Comprobando el carnet…» en role="status" con aria-busy', () => {
    const html = renderToStaticMarkup(<VistaVerificador estado={{ tipo: 'carga' }} />);
    expect(html).toContain('role="status" aria-busy="true"');
    expect(html).toContain('<h1 id="verificador-titulo">Comprobando el carnet…</h1>');
  });

  it('activo: «Socio activo — Asociación Peñasagra», titular y «Válida hasta»', () => {
    const html = renderToStaticMarkup(<VistaVerificador estado={{ tipo: 'activo', titular: 'Ana V.', valido_hasta: '2027-12-21T10:32:00.000Z' }} />);
    expect(html).toMatch(/<div class="area-verificador-resultado" role="status">/);
    expect(html).toContain('<h1 id="verificador-titulo">Socio activo</h1>');
    expect(html).toContain('<p class="area-verificador-asociacion">Asociación Peñasagra</p>');
    expect(html).toContain('<dt>Titular</dt><dd>Ana V.</dd>');
    expect(texto(html)).toContain('Válida hasta21/12/2027, 11:32');
    expect(html).not.toContain('>Reintentar<');
  });

  it('no activo: «Membresía no activa» sin ningún dato del socio', () => {
    const html = renderToStaticMarkup(<VistaVerificador estado={{ tipo: 'no_activo' }} />);
    expect(html).toContain('<h1 id="verificador-titulo">Membresía no activa</h1>');
    expect(texto(html)).toContain('Este carnet no corresponde a una membresía activa.');
    expect(html).not.toContain('<dl');
    expect(html).not.toContain('Titular');
  });

  it('error: «No se ha podido verificar» y «Reintentar»', () => {
    const html = renderToStaticMarkup(<VistaVerificador estado={{ tipo: 'error' }} onReintentar={nada} />);
    expect(html).toContain('<h1 id="verificador-titulo">No se ha podido verificar</h1>');
    expect(html).toContain('>Reintentar</button>');
  });

  it('límite: los minutos que hay que esperar', () => {
    const html = renderToStaticMarkup(<VistaVerificador estado={{ tipo: 'limite', minutos: 12 }} />);
    expect(html).toContain('Demasiadas comprobaciones');
    expect(texto(html)).toContain('Prueba de nuevo en 12 minutos.');
    expect(textoLimite(1)).toBe('Prueba de nuevo en 1 minuto.');
  });

  it('en todos los estados: logotipo y enlace a la web, sin la cabecera ni el pie de la web', () => {
    for (const estado of [{ tipo: 'carga' }, { tipo: 'no_activo' }, { tipo: 'error' }] as const) {
      const html = renderToStaticMarkup(<VistaVerificador estado={estado} />);
      expect(html).toContain('<a class="button area-verificador-web" href="/">trailpeñasagra.com</a>');
      expect(html).toContain('alt="Trail Peñasagra · Corremos por Adriana"');
      expect(html).not.toContain('class="header"');
      expect(html).not.toContain('<footer');
      expect(html).not.toContain('style=');
    }
  });

  it('Site: /verificar/<token> no pinta la cabecera ni el pie de la web', () => {
    const html = renderToStaticMarkup(<Site path={`/verificar/${TOKEN}`} />);
    expect(html).not.toContain('class="header"');
    expect(html).not.toContain('<footer');
    expect(html).not.toContain('Saltar al contenido');
  });
});

describe('Verificador: la petición (US3)', () => {
  it('el token sale de la ruta', () => {
    expect(tokenDeRuta(`/verificar/${TOKEN}`)).toBe(TOKEN);
    expect(tokenDeRuta('/verificar')).toBe('');
    expect(tokenDeRuta('/otra/cosa')).toBe('');
  });

  it('pide la API sin cookies, sin Referer y sin caché', async () => {
    const { pedir, llamadas } = respuesta(200, { resultado: 'no_activo' });
    await comprobar(TOKEN, pedir);
    expect(llamadas).toHaveLength(1);
    const [url, init] = llamadas[0];
    expect(url).toBe(`/api/area/verificar/${TOKEN}`);
    expect(init).toMatchObject({ credentials: 'omit', cache: 'no-store', referrerPolicy: 'no-referrer' });
  });

  it('activo, no activo y 404 (mal formado) → «Membresía no activa»', async () => {
    expect(await comprobar(TOKEN, respuesta(200, { resultado: 'activo', titular: 'Ana V.', valido_hasta: '2027-12-21T10:32:00.000Z' }).pedir)).toEqual({ tipo: 'activo', titular: 'Ana V.', valido_hasta: '2027-12-21T10:32:00.000Z' });
    expect(await comprobar(TOKEN, respuesta(200, { resultado: 'no_activo' }).pedir)).toEqual({ tipo: 'no_activo' });
    expect(await comprobar(TOKEN, respuesta(404, { error: 'No encontrado.' }).pedir)).toEqual({ tipo: 'no_activo' });
  });

  it('429 → minutos de Retry-After; 500, cuerpo raro o red caída → error', async () => {
    expect(await comprobar(TOKEN, respuesta(429, { error: 'x' }, { 'Retry-After': '700' }).pedir)).toEqual({ tipo: 'limite', minutos: 12 });
    expect(await comprobar(TOKEN, respuesta(429, { error: 'x' }).pedir)).toEqual({ tipo: 'limite', minutos: 1 });
    expect(await comprobar(TOKEN, respuesta(500, { error: 'x' }).pedir)).toEqual({ tipo: 'error' });
    expect(await comprobar(TOKEN, respuesta(200, { resultado: 'otro' }).pedir)).toEqual({ tipo: 'error' });
    const caida = (async () => {
      throw new TypeError('sin red');
    }) as typeof fetch;
    expect(await comprobar(TOKEN, caida)).toEqual({ tipo: 'error' });
  });
});

// ── US5 · Socios: filtros en la dirección, tabla, ficha y exportación (FR-031–FR-033) ──────────

const TODOS: FiltrosSocios = {
  q: 'Ana Vega',
  estado: 'activa',
  estado_cuenta: 'suspendida',
  plan: 'colaborador',
  renovacion: 'automatica',
  origen_alta: 'cortesia',
  alta_desde: '2026-01-01',
  alta_hasta: '2026-01-31',
  vence_desde: '2027-02-28',
  vence_hasta: '2028-02-29',
  caducan_en_dias: '30',
  // Feature 015 · US7.8: filtro del resumen (anualidades registradas por administración).
  admin_desde: '2026-11-22',
  admin_hasta: '2026-12-21',
  desplazamiento: 50,
};

describe('US5: filtros del listado de socios en la dirección', () => {
  it('ida y vuelta: urlDeFiltros → filtrosDeUrl devuelve lo mismo', () => {
    const url = new URL(urlDeFiltros(TODOS), 'https://example.test');
    expect(url.pathname).toBe('/admin/area-penasagra/socios');
    expect(filtrosDeUrl(url.search)).toEqual(TODOS);
    expect(filtrosDeUrl(new URL(urlDeFiltros(SIN_FILTROS), 'https://example.test').searchParams)).toEqual(SIN_FILTROS);
  });

  it('sin filtros, la dirección limpia; la búsqueda va recortada y la primera página no se anota', () => {
    expect(urlDeFiltros(SIN_FILTROS)).toBe('/admin/area-penasagra/socios');
    expect(urlDeFiltros({ ...SIN_FILTROS, q: '  ana  ' })).toBe('/admin/area-penasagra/socios?q=ana');
    expect(urlDeFiltros({ ...SIN_FILTROS, q: '   ' })).toBe('/admin/area-penasagra/socios');
  });

  it('los filtros de un indicador del resumen abren el listado con los mismos parámetros (R15)', () => {
    expect(urlDeFiltros(filtrosDeUrl('?estado=activa&estado_cuenta=activa&caducan_en_dias=7'))).toBe('/admin/area-penasagra/socios?estado=activa&estado_cuenta=activa&caducan_en_dias=7');
    expect(urlDeFiltros(filtrosDeUrl('?origen_alta=manual&alta_desde=2026-11-21&alta_hasta=2026-12-21'))).toBe('/admin/area-penasagra/socios?origen_alta=manual&alta_desde=2026-11-21&alta_hasta=2026-12-21');
  });

  it('descarta los valores desconocidos o mal formados', () => {
    const raro = filtrosDeUrl('?estado=desconocido&estado_cuenta=borrada&plan=oro&renovacion=nunca&origen_alta=regalo&alta_desde=2026-02-30&alta_hasta=15/01/2026&vence_desde=ayer&caducan_en_dias=367&desplazamiento=-5&otro=1');
    expect(raro).toEqual(SIN_FILTROS);
    for (const dias of ['0', '367', 'abc', '07', '1.5']) expect(filtrosDeUrl(`?caducan_en_dias=${dias}`).caducan_en_dias).toBe('');
    expect(filtrosDeUrl('?caducan_en_dias=366').caducan_en_dias).toBe('366');
    expect(filtrosDeUrl('?desplazamiento=abc').desplazamiento).toBe(0);
    expect(filtrosDeUrl(`?q=${'x'.repeat(150)}`).q).toHaveLength(100);
    expect(filtrosDeUrl('?alta_desde=2028-02-29').alta_desde).toBe('2028-02-29');
  });

  it('un intervalo al revés se avisa y no se pide', () => {
    expect(errorFiltros(SIN_FILTROS)).toBeNull();
    expect(errorFiltros({ ...SIN_FILTROS, alta_desde: '2026-02-01', alta_hasta: '2026-01-31' })?.grupo).toBe('alta');
    expect(errorFiltros({ ...SIN_FILTROS, vence_desde: '2026-02-01', vence_hasta: '2026-01-31' })?.mensaje).toBe('La fecha final del vencimiento no puede ser anterior a la inicial.');
    expect(errorFiltros({ ...SIN_FILTROS, alta_desde: '2026-01-31', alta_hasta: '2026-01-31' })).toBeNull();
  });

  it('el formulario: búsqueda, desplegables y fechas con etiqueta; el error marca su intervalo', () => {
    const f = { ...SIN_FILTROS, alta_desde: '2026-02-01', alta_hasta: '2026-01-31' };
    const html = renderToStaticMarkup(<FiltrosListaSocios filtros={f} error={errorFiltros(f)} onCambiar={nada} />);
    expect(html).toContain('role="search" aria-label="Buscar y filtrar socios"');
    expect(html).toContain('aria-label="Buscar socios" placeholder="Nombre, apellidos, correo o número"');
    for (const etiqueta of ['Membresía', 'Cuenta', 'Modalidad', 'Renovación', 'Origen del alta', 'Alta desde', 'Alta hasta', 'Vence desde', 'Vence hasta', 'Caducan en (días)']) expect(html).toContain(`<label>${etiqueta}<`);
    expect(html.match(/aria-invalid="true"/g)).toHaveLength(2);
    expect(html).toContain('<p id="socios-fechas-error" class="area-error-campo" role="alert">La fecha final del alta no puede ser anterior a la inicial.</p>');
    expect(html).toContain('<option value="pendiente">Pendiente de pago</option>');
    expect(html).toContain('<option value="manual">Registrada por administración</option>');
  });
});

const fila = (cambios: Partial<SocioFila> = {}): SocioFila => ({
  id: 9,
  cuenta_id: 3,
  numero: 7,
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
  ...cambios,
});

const pagina = (elementos: SocioFila[], total = elementos.length): Pagina<SocioFila> => ({ elementos, total, limite: 25, desplazamiento: 0 });

describe('US5: tabla de socios', () => {
  it('número con cuatro cifras, enlace a la ficha, estado y origen en palabras', () => {
    const html = renderToStaticMarkup(
      <TablaSocios
        pagina={pagina([
          fila(),
          fila({ id: 10, numero: 12, nombre: '', apellidos: '', correo: 'baja-4-0@baja.invalid', estado: 'caducada', estado_cuenta: 'baja', origen_alta: 'cortesia', vencimiento: null, renovacion: 'automatica', plan: { codigo: 'colaborador', nombre: 'Colaborador' } }),
        ])}
        filtrando={false}
        onPagina={nada}
      />,
    );
    const t = texto(html);
    expect(html).toContain('role="region" aria-label="Socios" tabindex="0"');
    expect(html).toContain('<strong>0007</strong>');
    expect(html).toContain('href="/admin/area-penasagra/socios/9"');
    expect(html).toContain('class="status-pill published">Activa');
    expect(t).toContain('Registrada por administración');
    expect(t).toContain('Cortesía');
    expect(t).toContain('21/12/2026');
    expect(t).toContain('21/12/2027');
    // Una cuenta dada de baja no conserva el nombre: se dice así, y el estado de la cuenta.
    expect(t).toContain('Cuenta dada de bajabaja-4-0@baja.invalid');
    expect(html).toContain('<small>Cuenta dada de baja</small>');
    expect(t).toContain('Automática');
    expect(t).toContain('—');
    expect(t).toContain('Del 1 al 2 de 2');
    expect(t).not.toContain('Pago en línea');
  });

  it('vacía: sin socios o sin coincidencias', () => {
    expect(texto(renderToStaticMarkup(<TablaSocios pagina={pagina([])} filtrando={false} onPagina={nada} />))).toContain('Todavía no hay socios.');
    const filtrada = texto(renderToStaticMarkup(<TablaSocios pagina={pagina([])} filtrando onPagina={nada} />));
    expect(filtrada).toContain('No hay socios que coincidan.');
    expect(filtrada).toContain('Sin resultados');
  });

  it('en el panel real, la sección Socios pide la lista (carga)', () => {
    const html = renderToStaticMarkup(<AreaAdmin path="/admin/area-penasagra/socios" previewOnly={false} areaActiva onSinSesion={nada} />);
    expect(html).toContain('Cargando socios…');
    expect(html).toContain('Exportar CSV');
    expect(html).not.toContain('Esta sección se está preparando.');
  });
});

describe('US5: exportación', () => {
  it('el diálogo dice cuántas filas lleva y que queda auditada', () => {
    expect(textoExportar(1, false)).toBe('El archivo llevará 1 socio: número, nombre, apellidos, correo, modalidad, estados, fechas, renovación y origen del alta. La exportación queda registrada en la auditoría.');
    expect(textoExportar(12, true)).toContain('12 socios con los filtros actuales');
    const html = renderToStaticMarkup(<DialogoExportar abierto total={3} filtrando={false} enviando={false} error={null} onConfirmar={nada} onCerrar={nada} />);
    expect(html).toContain('role="dialog" aria-modal="true"');
    expect(html).toContain('Exportar los socios a CSV');
    expect(texto(html)).toContain('El archivo llevará 3 socios');
    expect(renderToStaticMarkup(<DialogoExportar abierto={false} total={3} filtrando={false} enviando={false} error={null} onConfirmar={nada} onCerrar={nada} />)).toBe('');
  });

  it('el nombre del archivo sale de Content-Disposition', () => {
    expect(nombreArchivo('attachment; filename="socios-2026-12-21.csv"')).toBe('socios-2026-12-21.csv');
    expect(nombreArchivo(null)).toBe('socios.csv');
  });
});

describe('US5: ficha del socio completa (FR-032)', () => {
  it('una anualidad revocada dice cuándo, quién y por qué', () => {
    const revocada = anualidad({ id: 2, vigente: false, origen: 'cortesia', medio: null, importe_centimos: 0, revocada_en: '2026-12-22T09:00:00.000Z', revocada_por: 'admin', motivo_revocacion: 'Registrada por error' });
    const t = texto(renderToStaticMarkup(<VistaFichaSocio s={socio({ anualidades: [revocada, anualidad()] })} />));
    expect(t).toContain('Revocada el 22/12/2026, 10:00Por adminMotivo: «Registrada por error»');
    expect(t).toContain('Cortesía');
    expect(t).toContain('Emitido el');
    expect(t).toContain('Una anualidad registrada ahora empezaría el 21/12/2027, 11:32.');
  });
});

// ── US6 · Suspender, reactivar y regenerar el carnet (FR-034, FR-035) ─────────────────────────

describe('US6: acciones de la ficha del socio', () => {
  const dialogo = (accion: AccionSocio | null, cambios: Partial<{ motivo: string; error: string | null; enviando: boolean }> = {}) =>
    renderToStaticMarkup(<DialogoAccionSocio accion={accion} s={socio()} motivo="" error={null} enviando={false} onMotivo={nada} onConfirmar={nada} onCerrar={nada} {...cambios} />);

  it('una membresía sin suspender ofrece suspender y regenerar, nunca reactivar', () => {
    const t = texto(renderToStaticMarkup(<VistaFichaSocio s={socio()} onAccion={nada} />));
    expect(t).toContain('Suspender membresía');
    expect(t).toContain('Regenerar carnet');
    expect(t).not.toContain('Reactivar membresía');
  });

  it('una membresía suspendida ofrece reactivar y regenerar', () => {
    const s = socio({ estado: 'suspendida', suspendido_en: '2026-12-22T09:00:00.000Z', motivo_suspension: 'Revisión' });
    const t = texto(renderToStaticMarkup(<AccionesSocio s={s} onAccion={nada} />));
    expect(t).toContain('Reactivar membresía');
    expect(t).toContain('Regenerar carnet');
    expect(t).not.toContain('Suspender membresía');
  });

  it('una cuenta dada de baja no admite acciones', () => {
    const html = renderToStaticMarkup(<VistaFichaSocio s={socio({ nombre: '', apellidos: '', estado_cuenta: 'baja', estado: 'caducada' })} onAccion={nada} />);
    expect(html).toContain('Una cuenta dada de baja no admite acciones.');
    expect(html).not.toContain('<button');
  });

  it('sin manejador (vista de solo lectura) no hay botones', () => {
    expect(renderToStaticMarkup(<VistaFichaSocio s={socio()} />)).not.toContain('Suspender membresía');
  });

  it('cada diálogo pide el motivo obligatorio y avisa del efecto', () => {
    for (const accion of ['suspender', 'reactivar', 'regenerar'] as const) {
      const html = dialogo(accion);
      expect(html).toContain('role="dialog" aria-modal="true"');
      expect(html).toContain(TEXTOS_ACCION_SOCIO[accion].titulo);
      expect(html).toContain('<label for="motivo-socio">Motivo</label>');
      expect(html).toMatch(/<textarea id="motivo-socio"[^>]* maxLength="500" required=""/);
      expect(texto(html)).toContain('Socio n.º 0001 · Ana Vega.');
      expect(texto(html)).toContain(TEXTOS_ACCION_SOCIO[accion].efecto);
      expect(texto(html)).toContain(TEXTOS_ACCION_SOCIO[accion].boton);
    }
    expect(texto(dialogo('suspender'))).toContain('El carnet dejará de valer al instante');
    expect(texto(dialogo('regenerar'))).toContain('El carnet actual dejará de valer al instante');
    expect(texto(dialogo('reactivar'))).toContain('No se crea ninguna anualidad ni equivale a un pago.');
    expect(dialogo(null)).toBe('');
  });

  it('el error del motivo queda asociado al campo', () => {
    const html = dialogo('suspender', { error: 'Escribe el motivo (al menos 3 caracteres).' });
    expect(html).toContain('aria-invalid="true"');
    expect(html).toMatch(/aria-describedby="[^"]*motivo-socio-error/);
    expect(texto(html)).toContain('Escribe el motivo (al menos 3 caracteres).');
  });

  it('mientras se envía no se puede confirmar dos veces', () => {
    expect(dialogo('regenerar', { enviando: true })).toMatch(/<button type="submit" class="button" disabled="">/);
  });

  it('el conflicto avisa de que la ficha se ha recargado', () => {
    expect(mensajeConflicto('Otra persona ha modificado estos datos. Recarga la página antes de guardar.')).toBe(CONFLICTO_FICHA);
    expect(CONFLICTO_FICHA).toContain('Se ha recargado con los datos actuales');
    expect(mensajeConflicto('La membresía ya está suspendida.')).toBe('La membresía ya está suspendida. La ficha se ha recargado con los datos actuales.');
    const t = texto(renderToStaticMarkup(<VistaFichaSocio s={socio()} aviso={{ tipo: 'error', texto: CONFLICTO_FICHA }} onAccion={nada} />));
    expect(t).toContain(CONFLICTO_FICHA);
  });

  it('el aviso de lo hecho se anuncia como estado', () => {
    const html = renderToStaticMarkup(<VistaFichaSocio s={socio()} aviso={{ tipo: 'ok', texto: TEXTOS_ACCION_SOCIO.regenerar.hecho }} onAccion={nada} />);
    expect(html).toContain('role="status"');
    expect(texto(html)).toContain('Carnet regenerado. El código QR anterior ya no es válido.');
  });

  it('cada acción va a su dirección de la API', () => {
    expect(rutaAccion(7, 'suspender')).toBe('/api/admin/area/socios/7/suspender');
    expect(rutaAccion(7, 'reactivar')).toBe('/api/admin/area/socios/7/reactivar');
    expect(rutaAccion(7, 'regenerar')).toBe('/api/admin/area/socios/7/carnet/regenerar');
  });
});

// ── US9 · Revocar una anualidad (FR-009, FR-036) ─────────────────────────────────────────────

describe('US9: revocar una anualidad', () => {
  const vigente = anualidad();
  const terminada = anualidad({ id: 2, vigente: false, inicio: '2025-12-21T10:32:00.000Z', fin: '2026-12-21T10:32:00.000Z' });
  const revocada = anualidad({ id: 3, vigente: false, revocada_en: '2026-12-22T09:00:00.000Z', revocada_por: 'admin', motivo_revocacion: 'Registrada por error' });
  const dialogo = (a: AnualidadPanel) =>
    renderToStaticMarkup(<DialogoAccionSocio accion="revocar" s={socio()} anualidad={a} motivo="" error={null} enviando={false} onMotivo={nada} onConfirmar={nada} onCerrar={nada} />);

  it('cada anualidad no revocada ofrece «Revocar» con un nombre que dice cuál', () => {
    const html = renderToStaticMarkup(<VistaFichaSocio s={socio({ anualidades: [revocada, vigente, terminada] })} onAccion={nada} onRevocar={nada} />);
    expect(html.match(/<button type="button" class="area-admin-revocar"/g)).toHaveLength(2);
    expect(html).toContain('aria-label="Revocar la anualidad del 21/12/2026, 11:32"');
    expect(html).toContain('aria-label="Revocar la anualidad del 21/12/2025, 11:32"');
    // La revocada se queda en el historial con su marca, sin botón.
    expect(texto(html)).toContain('Revocada el 22/12/2026, 10:00Por adminMotivo: «Registrada por error»');
  });

  it('sin manejador o con la cuenta dada de baja no se puede revocar', () => {
    expect(renderToStaticMarkup(<VistaFichaSocio s={socio()} onAccion={nada} />)).not.toContain('area-admin-revocar');
    const baja = socio({ nombre: '', apellidos: '', estado_cuenta: 'baja', estado: 'caducada' });
    expect(renderToStaticMarkup(<VistaFichaSocio s={baja} onAccion={nada} onRevocar={nada} />)).not.toContain('<button');
  });

  it('el diálogo dice qué anualidad se revoca, pide el motivo y avisa del efecto', () => {
    const html = dialogo(terminada);
    expect(html).toContain('role="dialog" aria-modal="true"');
    expect(html).toContain('¿Revocar esta anualidad?');
    expect(html).toMatch(/<textarea id="motivo-socio"[^>]* maxLength="500" required=""/);
    const t = texto(html);
    expect(t).toContain('Socio n.º 0001 · Ana Vega. Anualidad Base del 21/12/2025, 11:32 al 21/12/2026, 11:32. Dejará de contar al instante');
    expect(t).toContain('seguirá en el historial marcada como revocada. Las demás anualidades no cambian de fechas. No se puede deshacer.');
    expect(t).toContain('Revocar anualidad');
    expect(t).not.toContain(EFECTO_REVOCAR_VIGENTE);
    // La vigente avisa además de que el carnet deja de valer.
    expect(texto(dialogo(vigente))).toContain(`No se puede deshacer. ${EFECTO_REVOCAR_VIGENTE}`);
  });

  it('va a la dirección de la anualidad, no a la del socio', () => {
    expect(rutaAccion(7, 'revocar', 12)).toBe('/api/admin/area/anualidades/12/revocar');
  });

  it('revocada la vigente con otra registrada a continuación, la ficha explica el hueco', () => {
    const ahora = Date.parse('2027-03-01T10:00:00.000Z');
    const sinVigente = anualidad({ vigente: false, revocada_en: '2027-02-01T09:00:00.000Z', revocada_por: 'admin', motivo_revocacion: 'Duplicada' });
    const siguiente = anualidad({ id: 4, vigente: false, inicio: '2027-12-21T10:32:00.000Z', fin: '2028-12-21T10:32:00.000Z' });
    const s = socio({ estado: 'caducada', vencimiento: null, vigente_hasta: null, anualidades: [sinVigente, siguiente] });
    expect(anualidadSiguiente(s, ahora)?.id).toBe(4);
    const t = texto(renderToStaticMarkup(<VistaFichaSocio s={s} ahora={ahora} onAccion={nada} onRevocar={nada} />));
    expect(t).toContain('Sin anualidad en vigor: la siguiente empieza el 21/12/2027, 11:32.');
    expect(t).not.toContain('Caducó el');
    // En el área, sin fecha de caducidad no queda un «Caducó el .» vacío.
    const area = texto(renderToStaticMarkup(<Renovar membresia={{ ...MEMBRESIA, estado: 'caducada', numero: 1, caducada_en: null }} />));
    expect(area).not.toContain('Caducó el');
    expect(area).toContain('Tu carnet ya no es válido.');
    // Una caducada sin anualidades futuras no tiene siguiente.
    expect(anualidadSiguiente(socio({ estado: 'caducada', anualidades: [anualidad({ vigente: false, inicio: '2025-12-21T10:32:00.000Z', fin: '2026-12-21T10:32:00.000Z' })] }), ahora)).toBeNull();
  });

  it('el aviso tras revocar y el conflicto si ya estaba revocada', () => {
    expect(TEXTOS_ACCION_SOCIO.revocar.hecho).toBe('Anualidad revocada. Ya no cuenta para la membresía.');
    expect(mensajeConflicto('La anualidad ya está revocada.')).toBe('La anualidad ya está revocada. La ficha se ha recargado con los datos actuales.');
  });
});

// ── US7 · Configurar los planes (FR-037–FR-040, R14) ─────────────────────────────────────────

const plan = (cambios: Partial<PlanPanel> = {}): PlanPanel => ({
  id: 1,
  codigo: 'base',
  nombre: 'Base',
  descripcion: '',
  importe_centimos: null,
  moneda: 'EUR',
  visible: true,
  renovacion_manual: true,
  renovacion_automatica: false,
  stripe_price_unico: null,
  stripe_price_recurrente: null,
  contratable: false,
  motivo_no_contratable: 'Importe pendiente de aprobación.',
  contratable_automatica: false,
  motivo_no_contratable_automatica: 'Importe pendiente de aprobación.',
  renovaciones_activas: 0,
  version: 1,
  actualizado_en: '2026-12-21T10:00:00.000Z',
  ...cambios,
});

describe('US7: lista de planes', () => {
  it('dos tarjetas, sin «Nuevo plan» ni importes inventados', () => {
    const colaborador = plan({ id: 2, codigo: 'colaborador', nombre: 'Colaborador', importe_centimos: 3000, visible: false, motivo_no_contratable: 'El alta en línea está temporalmente indisponible.' });
    const html = renderToStaticMarkup(<VistaPlanes planes={[plan(), colaborador]} />);
    const t = texto(html);
    expect(t).not.toContain('Nuevo plan');
    expect(t).not.toMatch(/(?<!\d)0,00/);
    expect(t).toContain(NOTA_PLANES);
    expect(t).toContain('Importe pendiente de aprobación');
    expect(t).toContain('30,00\u00a0€ / año');
    expect(t).toContain('Visible en el área');
    expect(t).toContain('Oculto en el área');
    expect(t).toContain('Contratación en línea');
    expect(t).toContain('El alta en línea está temporalmente indisponible.');
    // Sin importe, la contratación no repite «Importe pendiente de aprobación».
    expect(t).toContain('No disponible: falta el importe.');
    expect(t.match(/Importe pendiente de aprobación/g)?.length).toBe(1);
    expect(html).toContain('href="/admin/area-penasagra/planes/1"');
    expect(html).toContain('aria-label="Editar el plan Colaborador"');
    expect((html.match(/class="admin-card area-admin-plan"/g) ?? []).length).toBe(2);
  });

  it('sin planes, el vacío lo explica', () => {
    expect(texto(renderToStaticMarkup(<VistaPlanes planes={[]} />))).toContain('No hay planes.');
  });

  it('el importe nunca se muestra como 0 €', () => {
    expect(textoImporte(null)).toBe('Importe pendiente de aprobación');
    expect(textoImporte(2000)).toBe('20,00\u00a0€ / año');
  });

  it('la sección del panel ya no es provisional', () => {
    const html = renderToStaticMarkup(<AreaAdminPlanes path="/admin/area-penasagra/planes" previewOnly={false} areaActiva onSinSesion={nada} />);
    expect(html).not.toContain('Esta sección se está preparando.');
    expect(html).toContain('Cargando los planes…');
    expect(renderToStaticMarkup(<AreaAdminPlanes path="/admin/area-penasagra/planes/1" previewOnly={false} areaActiva onSinSesion={nada} />)).toContain('Cargando el plan…');
  });
});

describe('US7: editor del plan', () => {
  const vista = (p: PlanPanel, cambios: Partial<{ f: FormularioPlan; errores: Record<string, string>; enviando: boolean; aviso: { tipo: 'ok' | 'conflicto' | 'error'; texto: string } | null }> = {}) =>
    renderToStaticMarkup(<VistaEditorPlan plan={p} f={formularioDePlan(p)} errores={{}} enviando={false} aviso={null} onCambio={nada} onGuardar={nada} onRecargar={nada} {...cambios} />);

  it('el importe se escribe en euros', () => {
    expect(importeEnEuros(null)).toBe('');
    expect(importeEnEuros(2000)).toBe('20,00');
    expect(importeEnEuros(1250)).toBe('12,50');
    expect(importeEnEuros(5)).toBe('0,05');
    const html = vista(plan({ importe_centimos: 1250 }));
    expect(html).toMatch(/<input id="plan-importe" inputMode="decimal"[^>]* value="12,50"/);
    expect(html).toContain('<label for="plan-importe">Importe anual en euros</label>');
  });

  it('todo se edita: también la renovación automática y su precio recurrente', () => {
    // Feature 015 · US9 (R14): el precio único; feature 016 · US1 (FR-048): la automática y el suyo.
    const html = vista(plan({ stripe_price_unico: 'price_123' }));
    expect(html).toMatch(/<input id="plan-precio-unico"[^>]* value="price_123"/);
    expect(html).not.toMatch(/<input id="plan-precio-unico" disabled/);
    expect(html).toMatch(/<input id="plan-precio-recurrente"[^>]* value=""/);
    expect(texto(html)).toContain('Renovación automática');
    expect(texto(html)).toContain(NOTA_PAGO_EN_LINEA);
    expect(html).not.toContain('disabled=""');
    expect(texto(html)).toContain('Visible en el área');
    expect(texto(html)).toContain('Renovación manual disponible');
  });

  it('valida como la API', () => {
    const f = formularioDePlan(plan());
    expect(validarPlan(f)).toEqual({});
    expect(validarPlan({ ...f, nombre: '   ' })).toEqual({ nombre: 'Escribe el nombre del plan.' });
    expect(validarPlan({ ...f, nombre: 'x'.repeat(61) }).nombre).toBe('El nombre no puede pasar de 60 caracteres.');
    expect(validarPlan({ ...f, descripcion: 'x'.repeat(1001) }).descripcion).toBe('La descripción no puede pasar de 1000 caracteres.');
    expect(validarPlan({ ...f, importe: '12,345' }).importe).toBe('Escribe el importe en euros, por ejemplo 20 o 12,50.');
    expect(validarPlan({ ...f, importe: '-5' }).importe).toBe('Escribe el importe en euros, por ejemplo 20 o 12,50.');
    expect(validarPlan({ ...f, importe: '0' }).importe).toBe('El importe tiene que ser mayor que cero. Déjalo vacío si aún no está aprobado.');
    expect(validarPlan({ ...f, importe: '1000000,01' }).importe).toBe('El importe no puede pasar de 1.000.000,00\u00a0€.');
    expect(validarPlan({ ...f, importe: '1000000' })).toEqual({});
  });

  it('envía céntimos, textos recortados y la versión leída', () => {
    const f: FormularioPlan = { nombre: '  Base anual ', descripcion: ' Cuota. ', importe: '12,5', precio: '', recurrente: '', visible: false, renovacion_manual: true, renovacion_automatica: false };
    expect(cuerpoPlan(f, 3)).toEqual({ nombre: 'Base anual', descripcion: 'Cuota.', importe_centimos: 1250, stripe_price_unico: null, stripe_price_recurrente: null, visible: false, renovacion_manual: true, renovacion_automatica: false, version: 3 });
    expect(cuerpoPlan({ ...f, importe: '  ' }, 3).importe_centimos).toBeNull();
  });

  it('los errores quedan asociados a su campo', () => {
    const html = vista(plan(), { errores: { importe: 'Escribe el importe en euros, por ejemplo 20 o 12,50.' } });
    expect(html).toMatch(/id="plan-importe"[^>]*aria-invalid="true"[^>]*aria-describedby="plan-importe-ayuda plan-importe-error"/);
    expect(html).toContain('<span id="plan-importe-error" class="area-error-campo">Escribe el importe en euros, por ejemplo 20 o 12,50.</span>');
  });

  it('el conflicto avisa y ofrece recargar el plan', () => {
    const t = texto(vista(plan(), { aviso: { tipo: 'conflicto', texto: CONFLICTO_PLAN } }));
    expect(t).toContain('No se ha sobrescrito nada');
    expect(t).toContain('Recargar el plan');
    expect(texto(vista(plan(), { aviso: { tipo: 'ok', texto: 'Plan guardado.' } }))).toContain('Plan guardado.');
    expect(vista(plan(), { enviando: true })).toContain('Guardando…');
  });
});

// ── US10 · Crear cuenta e invitar (decisión P22, FR-042–FR-046) ─────────────────────────────

describe('US10: pantalla «Activa tu cuenta» del área', () => {
  it('con el enlace: contraseña con «Mostrar», condiciones y «Activar mi cuenta»; el token no sale en la página', () => {
    const html = renderToStaticMarkup(<PantallaInvitacion token="token-secreto-de-prueba" condicionesPendientes={false} />);
    expect(html).toContain('Activa tu cuenta');
    expect(html).toContain(TEXTOS.activaTuCuentaTexto);
    expect(html).toContain('<h2>Elige tu contraseña</h2>');
    expect(html).toMatch(/<input id="invitacion-password" type="password"[^>]*autoComplete="new-password"[^>]*maxLength="128"/);
    expect(html).toContain('aria-label="Mostrar contraseña"');
    expect(html).toContain(TEXTOS.ayudaPassword);
    expect(html).toMatch(/<input id="invitacion-acepta" type="checkbox"/);
    expect(html).toContain(TEXTOS.aceptoCondiciones);
    expect(html).not.toContain(TEXTOS.condicionesPendientes);
    expect(html).toContain('<button type="submit" class="button">Activar mi cuenta</button>');
    expect(html).not.toContain('token-secreto-de-prueba');
  });

  it('si las condiciones están pendientes de aprobación, lo dice junto a la casilla', () => {
    const html = renderToStaticMarkup(<PantallaInvitacion token="t" condicionesPendientes />);
    expect(html).toContain(TEXTOS.condicionesPendientes);
  });

  it('sin enlace: explica que hay que abrir el del correo y cómo pedir otro', () => {
    const html = renderToStaticMarkup(<PantallaInvitacion token={null} condicionesPendientes={false} />);
    expect(html).toContain('role="status"');
    expect(html).toContain('Abre el enlace de tu correo');
    expect(html).toContain(TEXTOS.pedirOtraInvitacion);
    expect(html).toContain('<a class="button" href="/area-penasagra/recuperar">Pedir otro enlace</a>');
    expect(html).toContain('href="/area-penasagra/acceso"');
    expect(html).not.toContain('<form');
  });

  it('enlace usado o caducado: lo anuncia como error y ofrece pedir otro o acceder', () => {
    for (const mensaje of ['Este enlace ya se ha usado.', 'Este enlace ha caducado. Pide uno nuevo.']) {
      const html = renderToStaticMarkup(<InvitacionNoSirve mensaje={mensaje} />);
      expect(html).toContain('role="alert"');
      expect(html).toContain('<h2>Este enlace no sirve</h2>');
      expect(html).toContain(`<p>${mensaje}</p>`);
      expect(html).toContain('Pedir otro enlace');
      expect(html).toContain(`<a class="text-link" href="/area-penasagra/acceso">${TEXTOS.acceder}</a>`);
    }
  });

  it('los errores van junto a su campo y se anuncian; un fallo de red queda en el formulario', () => {
    const html = renderToStaticMarkup(
      <FormularioInvitacion token="t" condicionesPendientes={false} errores={{ password: 'La contraseña debe tener al menos 10 caracteres.', acepta: DEBES_ACEPTAR }} general="No se ha podido conectar con el servidor." />,
    );
    expect(html).toMatch(/id="invitacion-password"[^>]*aria-invalid="true"[^>]*aria-describedby="invitacion-password-ayuda invitacion-password-error"/);
    expect(html).toContain('La contraseña debe tener al menos 10 caracteres.');
    expect(html).toMatch(/id="invitacion-acepta"[^>]*aria-invalid="true"/);
    expect(html).toContain(DEBES_ACEPTAR);
    expect(html).toContain('No se ha podido conectar con el servidor.');
    expect(html).toContain('Activar mi cuenta');
  });
});

describe('US10: «Crear cuenta e invitar» en el panel', () => {
  const dialogo = (fase: FaseInvitar = FORMULARIO_INVITAR, enviando = false) =>
    renderToStaticMarkup(<DialogoInvitar abierto datos={{ nombre: 'Rosa', apellidos: 'Gómez', correo: 'rosa@example.test' }} fase={fase} enviando={enviando} onCambio={nada} onEnviar={nada} onCerrar={nada} />);

  it('pide nombre, apellidos y correo y explica qué recibirá la persona', () => {
    const html = dialogo();
    expect(html).toContain('role="dialog"');
    expect(html).toContain('Crear cuenta e invitar');
    expect(html).toContain(TEXTO_INVITAR);
    expect(html).toMatch(/<input id="invitar-nombre"[^>]*maxLength="80"/);
    expect(html).toMatch(/<input id="invitar-apellidos"[^>]*maxLength="120"/);
    expect(html).toMatch(/<input id="invitar-correo" type="email"/);
    expect(html).toContain('Crear e invitar');
    expect(dialogo(FORMULARIO_INVITAR, true)).toContain('Creando…');
  });

  it('un correo con cuenta: lo dice y enlaza a la ficha existente (FR-042)', () => {
    const html = dialogo({ ...FORMULARIO_INVITAR, error: 'Ya existe una cuenta con ese correo.', existente: 4 });
    expect(html).toContain('role="alert"');
    expect(html).toContain('Ya existe una cuenta con ese correo.');
    expect(html).toContain('<a href="/admin/area-penasagra/cuentas/4">Abrir la ficha de esa cuenta</a>');
  });

  it('un campo no válido se señala junto a él', () => {
    const html = dialogo({ ...FORMULARIO_INVITAR, errores: { correo: 'Revisa el campo «correo».' } });
    expect(html).toMatch(/id="invitar-correo"[^>]*aria-invalid="true"/);
    expect(html).toContain('Revisa el campo «correo».');
  });

  it('hecho: confirma el envío y ofrece abrir la ficha para registrar la anualidad', () => {
    const html = dialogo({ tipo: 'hecho', cuenta: fichaCuenta({ id: 12, correo: 'rosa@example.test', invitacion_pendiente: true }) });
    expect(html).toContain('Cuenta creada');
    expect(html).toContain('Hemos enviado la invitación a rosa@example.test.');
    expect(html).toContain('sin esperar a que active la cuenta');
    expect(html).toContain('<a id="invitar-ficha" class="button" href="/admin/area-penasagra/cuentas/12">Abrir la ficha</a>');
    expect(html).not.toContain('<form');
  });

  it('valida como el servidor', () => {
    expect(validarInvitar(INVITAR_INICIAL)).toEqual({ nombre: 'Revisa el campo «nombre».', apellidos: 'Revisa el campo «apellidos».', correo: 'Revisa el campo «correo».' });
    expect(validarInvitar({ nombre: 'x'.repeat(81), apellidos: 'x'.repeat(120), correo: ' Rosa@Example.TEST ' })).toEqual({ nombre: 'Revisa el campo «nombre».' });
    expect(validarInvitar({ nombre: 'Rosa', apellidos: 'Gómez', correo: 'rosa@example.test' })).toEqual({});
  });

  it('el listado señala la invitación pendiente', () => {
    const fila = { ...fichaCuenta({ id: 12, verificada: false, invitacion_pendiente: true }) };
    const html = renderToStaticMarkup(<TablaCuentas pagina={{ elementos: [fila], total: 1, limite: 25, desplazamiento: 0 }} filtrando={false} onPagina={nada} />);
    expect(html).toContain(`<small>${INVITACION_PENDIENTE}</small>`);
    expect(html).not.toContain('Sin verificar');
  });
});

describe('US10: ficha de una cuenta invitada', () => {
  const invitada = fichaCuenta({ id: 12, verificada: false, correo_verificado_en: null, condiciones_version: null, condiciones_aceptadas_en: null, invitacion_pendiente: true, invitada_en: '2026-12-21T09:00:00Z', invitada_por: 'organizacion' });

  it('estado: «Invitación pendiente», por qué no puede entrar y «Reenviar invitación» (no la verificación)', () => {
    const html = renderToStaticMarkup(<EstadoCuenta c={invitada} onAccion={nada} />);
    expect(html).toContain('<span class="status-pill area-admin-invitada">Invitación pendiente</span>');
    expect(html).toContain(TEXTO_PENDIENTE);
    expect(html).toContain('Reenviar invitación');
    expect(html).not.toContain('Reenviar verificación');
    const normal = renderToStaticMarkup(<EstadoCuenta c={fichaCuenta({ verificada: false, correo_verificado_en: null })} onAccion={nada} />);
    expect(normal).toContain('Reenviar verificación');
    expect(normal).not.toContain('Invitación pendiente');
  });

  it('datos: condiciones sin aceptar y quién la creó desde el panel', () => {
    const html = renderToStaticMarkup(<DatosCuenta c={invitada} />);
    expect(html).toContain('Sin aceptar: la invitación está pendiente');
    expect(html).toContain('creada desde el panel por organizacion');
    expect(condicionesTexto({ condiciones_version: 'pendiente', condiciones_aceptadas_en: '2026-12-01T10:00:00Z' })).toBe('Pendientes de aprobación por la asociación');
  });

  it('reenviar la invitación: sin motivo y avisa de que el enlace anterior deja de valer', () => {
    const html = renderToStaticMarkup(<DialogoAccion accion="reenviar_invitacion" c={invitada} motivo="" error={null} enviando={false} onMotivo={nada} onConfirmar={nada} onCerrar={nada} />);
    expect(html).toContain('¿Reenviar la invitación?');
    expect(html).toContain('válido durante 7 días');
    expect(html).toContain('El enlace anterior dejará de valer.');
    expect(html).not.toContain('motivo-accion');
    expect(TEXTOS_ACCION.reenviar_invitacion.hecho).toBe('Se ha enviado una invitación nueva. El enlace anterior ya no vale.');
  });

  it('registrar la anualidad no espera a la activación (FR-045)', () => {
    expect(renderToStaticMarkup(<MembresiaDeCuenta c={invitada} onRegistrar={nada} />)).toContain('Registrar anualidad</button>');
  });
});


const indicador = (total: number, filtro: Record<string, string | number>) => ({ total, filtro });
const PERIODO = { alta_desde: '2026-11-22', alta_hasta: '2026-12-21' };
const RESUMEN: ResumenArea = {
  cuentas: { total: 40, verificadas: 31, activas: 37, suspendidas: 2, bajas: 1 },
  correos: { pendientes: 0, fallidos: 0 },
  worker: { ultimo_intento_en: null, ultimo_exito_en: null, ultimo_envio_en: null, ultimo_error: null },
  socios: {
    vigentes: indicador(24, { estado: 'activa', estado_cuenta: 'activa' }),
    caducan_7: indicador(2, { estado: 'activa', estado_cuenta: 'activa', caducan_en_dias: 7 }),
    caducan_30: indicador(5, { estado: 'activa', estado_cuenta: 'activa', caducan_en_dias: 30 }),
    caducados: indicador(3, { estado: 'caducada' }),
    suspendidos: indicador(1, { estado: 'suspendida' }),
    periodo: { desde: '2026-11-22', hasta: '2026-12-21' },
    altas: {
      stripe: indicador(0, { origen_alta: 'stripe', ...PERIODO }),
      manual: indicador(6, { origen_alta: 'manual', ...PERIODO }),
      cortesia: indicador(2, { origen_alta: 'cortesia', ...PERIODO }),
    },
  },
  // Feature 015 · US7.8: bloque de cuotas (se prueba en area-pagos.test.tsx).
  cuotas: {
    cobradas: { total: 0, importe_centimos: 0, filtro: {}, listado: 'pagos' },
    reembolsado_centimos: 0,
    neto_centimos: 0,
    por_administracion: { total: 0, importe_centimos: 0, filtro: {}, listado: 'socios' },
    pendientes: { total: 0, filtro: {}, listado: 'pagos' },
    fallidas: { total: 0, filtro: {}, listado: 'pagos' },
    incidencias_abiertas: { total: 0, filtro: {}, listado: 'incidencias' },
    estado_pagos: 'desactivados',
  },
  // Feature 017 · US8 (se prueba en area-avisos.test.tsx).
  avisos: { en_cola: { total: 0, filtro: { estado: 'pendiente' }, listado: 'avisos' }, fallidos: { total: 0, filtro: { estado: 'fallido' }, listado: 'avisos' } },
  procesos: [],
  ventajas: { empresas_habilitadas: { total: 0, filtro: {} }, visibles: { total: 0, filtro: {} } },
  pasaporte: { acceso: 'cerrado', en_pausa: false, pendientes: { total: 0, filtro: {} }, en_revision: { total: 0, filtro: {} } },
  quedadas: { proximas: { total: 0, filtro: {} }, sin_organizador: { total: 0, filtro: {} } },
  // Feature 022: y el de los artículos (se prueba en area-articulos.test.tsx).
  articulos: { cobrados: { total: 0, importe_centimos: 0, filtro: {}, listado: 'pagos' }, reembolsado_centimos: 0, neto_centimos: 0, pendientes: { total: 0, filtro: {}, listado: 'pagos' } },
};

describe('US8: bloque «Socios» del resumen (FR-041, research R15)', () => {
  it('cada indicador enlaza al listado con su filtro exacto, que el listado lee igual', () => {
    const html = renderToStaticMarkup(<VistaResumen r={RESUMEN} />);
    expect(html).toContain('<a href="/admin/area-penasagra/socios?estado=activa&amp;estado_cuenta=activa"><svg');
    expect(html).toMatch(/<strong>24<\/strong><span>Socios vigentes<\/span>/);
    expect(html).toContain('href="/admin/area-penasagra/socios?estado=activa&amp;estado_cuenta=activa&amp;caducan_en_dias=7"');
    expect(html).toMatch(/<strong>5<\/strong><span>Caducan en 30 días<\/span>/);
    expect(html).toMatch(/<strong>3<\/strong><span>Socios caducados<\/span>/);
    expect(html).toMatch(/<strong>1<\/strong><span>Socios suspendidos<\/span>/);
    // El listado reconstruye exactamente el mismo filtro a partir de la dirección (SC-006).
    for (const i of [RESUMEN.socios.caducan_7, RESUMEN.socios.altas.manual]) {
      const url = new URL(enlaceIndicador(i), 'http://localhost');
      expect(url.pathname).toBe('/admin/area-penasagra/socios');
      expect(urlDeFiltros(filtrosDeUrl(url.search))).toBe(`${url.pathname}${url.search}`);
    }
    // Los bloques de la 013 siguen detrás.
    expect(html.indexOf('Socios vigentes')).toBeLessThan(html.indexOf('Cuentas registradas'));
    expect(html).toContain('<strong>40</strong><span>Cuentas registradas</span>');
  });

  it('las altas del periodo van separadas por origen, con el periodo en palabras y sus fechas', () => {
    const html = renderToStaticMarkup(<VistaResumen r={RESUMEN} />);
    expect(html).toContain('<h3 id="altas-titulo">Altas de socios del periodo</h3>');
    expect(texto(html)).toContain('Socios nuevos del 22/11/2026 al 21/12/2026, según cómo se registró su primera anualidad.');
    expect(html).toMatch(/<strong>0<\/strong><span>Pago en línea<\/span>/);
    expect(html).toMatch(/<strong>6<\/strong><span>Registradas por administración<\/span>/);
    expect(html).toMatch(/<strong>2<\/strong><span>Cortesía<\/span>/);
    expect(html).toContain('href="/admin/area-penasagra/socios?origen_alta=manual&amp;alta_desde=2026-11-22&amp;alta_hasta=2026-12-21"');
    expect(html).toContain('<label>Desde<input id="periodo-desde" type="date" required="" value="2026-11-22"/></label>');
    expect(html).toContain('<label>Hasta<input id="periodo-hasta" type="date" required="" value="2026-12-21"/></label>');
    expect(html).toContain('<button class="button" type="submit">Ver el periodo</button>');
    expect(html).toContain('<p aria-live="polite">');
  });

  it('el periodo se valida como en la API y las fechas se muestran en día/mes/año', () => {
    expect(validarPeriodo({ desde: '2026-12-01', hasta: '2026-12-21' })).toEqual({});
    expect(validarPeriodo({ desde: '2026-12-21', hasta: '2026-12-21' })).toEqual({});
    expect(validarPeriodo({ desde: '2026-12-22', hasta: '2026-12-21' })).toEqual({ hasta: 'La fecha final no puede ser anterior a la inicial.' });
    expect(validarPeriodo({ desde: '', hasta: '' })).toEqual({ desde: 'Indica la fecha de inicio del periodo.', hasta: 'Indica la fecha final del periodo.' });
    expect(fechaDia('2026-01-05')).toBe('05/01/2026');
  });
});
