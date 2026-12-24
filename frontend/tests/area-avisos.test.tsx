/**
 * Feature 017 · Avisos de la cuota en el panel (US6, US7 y US8). Vitest corre sin jsdom: se prueban
 * las funciones puras y el marcado estático (BASE_COMUN §11); el uso real, en
 * `scripts/verificar-area-avisos.mjs`.
 */
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import Admin from '@/components/admin/Admin';
import AreaAdmin from '@/components/admin/area/AreaAdmin';
import { AJUSTES_GUARDADOS, CONFLICTO_AJUSTES, ERROR_DIAS, ERROR_HORAS, formularioDeAjustes, leerDias, leerHoras, ListaPlantillas, resumenDias, SIN_RECORDATORIOS, validarAjustes, VistaAjustes } from '@/components/admin/area/Ajustes';
import { detalleAviso, diasTexto, errorFiltrosAvisos, filtrosAvisosDeUrl, FiltroSocio, FiltrosListaAvisos, hayFiltrosAvisos, MensajeAccion, parametrosDeAvisos, Pestanas, PESTANAS, SIN_FILTROS_AVISOS, TablaAvisos, TIPOS_AVISO, urlDeAvisos } from '@/components/admin/area/Avisos';
import { CUENTA_NO_ACTIVA, DialogoReenviar, NADA_QUE_REENVIAR, SIN_AVISOS, VistaAvisosSocio } from '@/components/admin/area/BloqueAvisos';
import { NOTA_EJEMPLO, VistaPlantilla } from '@/components/admin/area/Plantilla';
import { AlertasProcesos, AvisosYProcesos, enlaceCuotas } from '@/components/admin/area/Resumen';
import { nombreAccion } from '@/components/admin/area/lib/formato';
import { SECCIONES_AREA } from '@/components/admin/area/secciones';
import type { AjustesPanel, AvisoPanel, AvisosSocio, PaginaAvisos, PlantillaPanel, ProcesoPanel } from '@/components/admin/area/lib/api';
import { TODO_ABIERTO_PANEL } from './ajustes';

const nada = () => {};
const texto = (html: string) => html.replace(/<[^>]+>/g, '').replace(/&nbsp;/g, ' ');
const AHORA = new Date('2027-01-10T12:00:00Z');

const aviso = (cambios: Partial<AvisoPanel> = {}): AvisoPanel => ({
  id: 7,
  tipo: 'vencimiento',
  tipo_texto: 'Fin de la cuota',
  dias: 30,
  persona: { cuenta_id: 3, nombre: 'Ana Vega', numero_socio: 12, estado_cuenta: 'activa', socio_id: 9 },
  estado: 'enviado',
  estado_texto: 'Enviado',
  debido_en: '2027-01-10T08:00:00Z',
  creado_en: '2027-01-10T08:05:00Z',
  resuelto_en: '2027-01-10T08:06:00Z',
  intentos: 1,
  proximo_intento_en: null,
  error: null,
  motivo_texto: null,
  reenvio: false,
  ...cambios,
});
const pagina = (elementos: AvisoPanel[], total = elementos.length): PaginaAvisos => ({ elementos, total, limite: 25, desplazamiento: 0, totales: { pendiente: 2, fallido: 1, enviado: 40, omitido: 3 } });

describe('panel: Avisos y Ajustes del área en la barra lateral', () => {
  it('van al final del grupo, con su icono y su dirección', () => {
    expect(SECCIONES_AREA.slice(-2).map((s) => [s.menu, s.ruta])).toEqual([
      ['Avisos', 'avisos'],
      ['Ajustes del área', 'ajustes'],
    ]);
    const html = renderToStaticMarkup(<Admin path="/admin" previewOnly />);
    const orden = ['/auditoria', '/avisos', '/ajustes'].map((r) => html.indexOf(`href="/admin/area-penasagra${r}"`));
    expect(orden.every((i) => i > 0)).toBe(true);
    expect([...orden].sort((a, b) => a - b)).toEqual(orden);
  });

  it('en la vista de diseño no se pide nada; con el área apagada no hay sección', () => {
    for (const ruta of ['avisos', 'ajustes', 'ajustes/vencimiento']) {
      const path = `/admin/area-penasagra/${ruta}`;
      expect(renderToStaticMarkup(<AreaAdmin path={path} previewOnly areaActiva={false} onSinSesion={nada} />)).toContain('Vista de diseño');
      expect(renderToStaticMarkup(<AreaAdmin path={path} previewOnly={false} areaActiva={false} onSinSesion={nada} />)).toContain('Esta sección no está disponible.');
    }
    expect(renderToStaticMarkup(<AreaAdmin path="/admin/area-penasagra/avisos/7" previewOnly={false} areaActiva onSinSesion={nada} />)).toContain('Esta sección no existe.');
  });

  it('las acciones nuevas de la auditoría tienen nombre', () => {
    for (const a of ['aviso.reintentado', 'aviso.reenviado', 'ajustes.modificados']) expect(nombreAccion(a)).not.toBe(a);
  });
});

describe('US6: filtros en la dirección (FR-025)', () => {
  it('sin estado se abre «En cola» y no se admiten valores desconocidos', () => {
    expect(filtrosAvisosDeUrl('')).toEqual(SIN_FILTROS_AVISOS);
    expect(filtrosAvisosDeUrl('?estado=otro&tipo=toString&socio=0&desde=2027-02-30&hasta=ayer&desplazamiento=-5')).toEqual(SIN_FILTROS_AVISOS);
    expect(filtrosAvisosDeUrl('?estado=fallido&tipo=caducada&socio=9&q=ana&desde=2027-01-01&hasta=2027-01-31&desplazamiento=25')).toEqual({ estado: 'fallido', tipo: 'caducada', socio: '9', q: 'ana', desde: '2027-01-01', hasta: '2027-01-31', desplazamiento: 25 });
  });

  it('la dirección se lee igual que se escribe', () => {
    const f = { ...SIN_FILTROS_AVISOS, estado: 'omitido' as const, tipo: 'alta' as const, q: ' Peña ', socio: '9', desde: '2027-01-01', desplazamiento: 50 };
    expect(parametrosDeAvisos(f)).toEqual({ estado: 'omitido', tipo: 'alta', q: 'Peña', desde: '2027-01-01', socio: '9', desplazamiento: 50 });
    expect(filtrosAvisosDeUrl(new URL(urlDeAvisos(f), 'http://localhost').search)).toEqual({ ...f, q: 'Peña' });
    expect(urlDeAvisos(SIN_FILTROS_AVISOS)).toBe('/admin/area-penasagra/avisos?estado=pendiente');
  });

  it('la pestaña no cuenta como filtro y unas fechas al revés se avisan', () => {
    expect(hayFiltrosAvisos({ ...SIN_FILTROS_AVISOS, estado: 'fallido', desplazamiento: 25 })).toBe(false);
    expect(hayFiltrosAvisos({ ...SIN_FILTROS_AVISOS, q: 'ana' })).toBe(true);
    const f = { ...SIN_FILTROS_AVISOS, desde: '2027-02-01', hasta: '2027-01-31' };
    const error = errorFiltrosAvisos(f);
    expect(error).toBe('La fecha final no puede ser anterior a la inicial.');
    const html = renderToStaticMarkup(<FiltrosListaAvisos filtros={f} error={error} onCambiar={nada} />);
    expect(html.match(/aria-describedby="avisos-fechas-error"/g)).toHaveLength(2);
    expect(html).toContain('id="avisos-fechas-error"');
  });
});

describe('US6: pestañas y tabla (FR-025, FR-026)', () => {
  it('una pestaña por resultado, con su total y los filtros puestos', () => {
    const html = renderToStaticMarkup(<Pestanas filtros={{ ...SIN_FILTROS_AVISOS, estado: 'fallido', q: 'ana', desplazamiento: 25 }} totales={pagina([]).totales} onAbrir={nada} />);
    expect(texto(html)).toBe('En cola2Fallidos1Enviados40Omitidos3');
    expect(html).toContain('<a href="/admin/area-penasagra/avisos?estado=fallido&amp;q=ana" aria-current="page">');
    expect(html).toContain('<a href="/admin/area-penasagra/avisos?estado=omitido&amp;q=ana">');
    expect(html.match(/aria-current/g)).toHaveLength(1);
  });

  it('cada fila dice quién, qué, cuándo tocaba y qué pasó', () => {
    const html = renderToStaticMarkup(<TablaAvisos datos={pagina([aviso()])} estado="enviado" desplazamiento={0} filtrando={false} ahora={AHORA} onPagina={nada} />);
    expect(html).toContain('<a href="/admin/area-penasagra/socios/9" class="area-admin-nombre"><strong>Ana Vega</strong></a><small>Socio n.º 0012</small>');
    expect(html).toContain('<strong>Fin de la cuota</strong><small>30 días antes</small>');
    expect(html).toContain('10/01/2027, 09:00');
    expect(html).toContain('<span class="status-pill published">Enviado</span><small>El 10/01/2027, 09:06.</small>');
    expect(html).not.toContain('Reintentar');
  });

  it('el detalle cambia con el resultado', () => {
    expect(detalleAviso(aviso({ intentos: 3 }), AHORA)).toEqual(['El 10/01/2027, 09:06, tras 3 intentos.']);
    expect(detalleAviso(aviso({ estado: 'fallido', intentos: 1, error: 'Error permanente: 550' }), AHORA)).toEqual(['El 10/01/2027, 09:06, tras 1 intento.', 'Error permanente: 550']);
    expect(detalleAviso(aviso({ estado: 'omitido', intentos: 0, motivo_texto: 'Ya había renovado' }), AHORA)).toEqual(['Ya había renovado.', 'El 10/01/2027, 09:06.']);
    const enCola = { estado: 'pendiente' as const, resuelto_en: null };
    expect(detalleAviso(aviso({ ...enCola, intentos: 0, proximo_intento_en: '2027-01-10T11:00:00Z' }), AHORA)).toEqual(['Saldrá en unos momentos.']);
    expect(detalleAviso(aviso({ ...enCola, intentos: 0, proximo_intento_en: '2027-01-11T08:00:00Z' }), AHORA)).toEqual(['Saldrá a partir del 11/01/2027, 09:00.']);
    expect(detalleAviso(aviso({ ...enCola, intentos: 2, proximo_intento_en: '2027-01-10T13:00:00Z', error: 'SMTPServerDisconnected' }), AHORA)).toEqual(['2 intentos sin éxito. El próximo, a partir del 10/01/2027, 14:00.', 'SMTPServerDisconnected']);
  });

  it('el día de aviso, en singular y en plural, y el reenvío', () => {
    expect([diasTexto(null), diasTexto(1), diasTexto(7)]).toEqual([null, '1 día antes', '7 días antes']);
    const html = renderToStaticMarkup(<TablaAvisos datos={pagina([aviso({ reenvio: true, dias: null })])} estado="enviado" desplazamiento={0} filtrando={false} ahora={AHORA} onPagina={nada} />);
    expect(html).toContain('<small>Reenvío</small>');
    expect(html).not.toContain('días antes');
  });

  it('solo un fallido se reintenta, uno cada vez', () => {
    const fallido = aviso({ estado: 'fallido', estado_texto: 'Fallido' });
    const tabla = (enviando: number | null) => renderToStaticMarkup(<TablaAvisos datos={pagina([fallido, aviso({ id: 8 })])} estado="fallido" desplazamiento={0} filtrando={false} ahora={AHORA} enviando={enviando} onReintentar={nada} onPagina={nada} />);
    expect(tabla(null).match(/<button/g)).toHaveLength(1);
    expect(tabla(null)).toContain('aria-label="Reintentar el aviso «Fin de la cuota» de Ana Vega"');
    expect(tabla(7)).toMatch(/disabled="".*Reintentando…/);
  });

  it('quien no es socio enlaza a su cuenta', () => {
    const html = renderToStaticMarkup(<TablaAvisos datos={pagina([aviso({ persona: { cuenta_id: 3, nombre: 'Ana Vega', numero_socio: null, estado_cuenta: 'baja', socio_id: null } })])} estado="omitido" desplazamiento={0} filtrando={false} ahora={AHORA} onPagina={nada} />);
    expect(html).toContain('href="/admin/area-penasagra/cuentas/3"');
    expect(html).not.toContain('Socio n.º');
  });

  it('vacía: se explica qué hay en cada pestaña o que nada coincide', () => {
    for (const estado of ['pendiente', 'fallido', 'enviado', 'omitido'] as const) {
      const html = renderToStaticMarkup(<TablaAvisos datos={pagina([])} estado={estado} desplazamiento={0} filtrando={false} ahora={AHORA} onPagina={nada} />);
      expect(html).toContain(PESTANAS[estado].vacia);
      expect(html).toContain(PESTANAS[estado].explicacion);
      expect(html).not.toContain('<table');
    }
    expect(renderToStaticMarkup(<TablaAvisos datos={pagina([])} estado="enviado" desplazamiento={0} filtrando ahora={AHORA} onPagina={nada} />)).toContain('Ningún aviso coincide.');
  });

  it('el filtro por socio se ve y se puede quitar', () => {
    const html = renderToStaticMarkup(<FiltroSocio socio="9" onQuitar={nada} />);
    expect(html).toContain('href="/admin/area-penasagra/socios/9"');
    expect(html).toContain('Ver todos los avisos</button>');
  });

  it('lo que pasa al reintentar: a la cola, omitido o rechazado', () => {
    expect(renderToStaticMarkup(<MensajeAccion aviso={null} />)).toBe('');
    expect(renderToStaticMarkup(<MensajeAccion aviso={{ tipo: 'ok', texto: 'A la cola.' }} />)).toContain('class="success-message" role="status"');
    expect(renderToStaticMarkup(<MensajeAccion aviso={{ tipo: 'omitido', texto: 'Ya no procede.' }} />)).toContain('class="area-admin-alerta-bloque" role="status"');
    expect(renderToStaticMarkup(<MensajeAccion aviso={{ tipo: 'error', texto: 'No.' }} />)).toContain('role="alert"');
  });

  it('el selector ofrece los nueve tipos', () => {
    expect(Object.keys(TIPOS_AVISO)).toHaveLength(9);
    const html = renderToStaticMarkup(<FiltrosListaAvisos filtros={SIN_FILTROS_AVISOS} error={null} onCambiar={nada} />);
    for (const [valor, nombre] of Object.entries(TIPOS_AVISO)) expect(html).toContain(`<option value="${valor}">${nombre}</option>`);
  });
});

describe('US6: los avisos en la ficha del socio (FR-028, FR-029)', () => {
  const datos: AvisosSocio = { ultimos: [aviso()], total: 1, reenviables: [{ tipo: 'vencimiento', texto: 'Fin de la cuota' }, { tipo: 'alta', texto: 'Confirmación de alta' }] };
  const vista = (a: AvisosSocio, cuentaActiva = true) => renderToStaticMarkup(<VistaAvisosSocio a={a} socioId={9} cuentaActiva={cuentaActiva} ahora={AHORA} onReenviar={nada} />);

  it('el histórico con su resultado y el botón para reenviar', () => {
    const html = vista(datos);
    expect(html).toContain('<strong>Fin de la cuota</strong><small>30 días antes</small>');
    expect(html).toContain('Reenviar un aviso</button>');
    expect(html).not.toContain('Ver los');
    expect(vista({ ...datos, total: 14 })).toContain('<a class="text-link" href="/admin/area-penasagra/avisos?estado=enviado&amp;socio=9">Ver los 14 avisos de este socio</a>');
  });

  it('sin nada que reenviar no hay botón y se dice por qué', () => {
    const vacio = { ultimos: [], total: 0, reenviables: [] };
    expect(vista(vacio)).toContain(SIN_AVISOS);
    expect(vista(vacio)).toContain(NADA_QUE_REENVIAR);
    expect(vista(vacio, false)).toContain(CUENTA_NO_ACTIVA);
    expect(vista(vacio)).not.toContain('<button');
  });

  it('el diálogo solo ofrece lo que procede y explica qué pasa', () => {
    const html = renderToStaticMarkup(<DialogoReenviar abierto a={datos} nombre="Ana Vega" tipo="alta" error="Elige qué aviso quieres reenviar." enviando={false} onTipo={nada} onConfirmar={nada} onCerrar={nada} />);
    expect(html.match(/type="radio"/g)).toHaveLength(2);
    expect(html).toContain('checked="" value="alta"');
    expect(html).toContain('Se enviará ahora a Ana Vega');
    expect(html).toContain('role="alert">Elige qué aviso quieres reenviar.');
    // Ni se redacta ni se ve la dirección (FR-026, FR-031).
    expect(html).not.toContain('<textarea');
    expect(html).not.toContain('@');
  });
});

describe('US7: ajustes del área (FR-032–FR-035)', () => {
  const ajustes: AjustesPanel = { ...TODO_ABIERTO_PANEL, dias_aviso: [30, 7, 1], aviso_caducidad: true, horas_alerta: 3, pasaporte_acceso: 'cerrado', informacion_a_socios: false, horario: { desde: '9:00', hasta: '21:00' }, version: 1, actualizado_en: '2026-12-22T10:00:00Z' };

  it('los días se leen de mayor a menor, con los límites de la API', () => {
    expect(leerDias('1, 30,7')).toEqual([30, 7, 1]);
    expect(leerDias('  ')).toEqual([]);
    expect(leerDias('90')).toEqual([90]);
    for (const malo of ['0', '91', '7, 7', '1, 2, 3, 4, 5, 6', '7,', '-3', '1.5', 'siete', '7 1']) expect(leerDias(malo)).toBeNull();
    expect([leerHoras('2'), leerHoras(' 72 '), leerHoras('1'), leerHoras('73'), leerHoras(''), leerHoras('3,5')]).toEqual([2, 72, null, null, null, null]);
  });

  it('se dice en palabras qué suponen, también sin ninguno', () => {
    expect(resumenDias([30, 7, 1])).toBe('Se avisará 30, 7 y 1 día antes.');
    expect(resumenDias([15, 3])).toBe('Se avisará 15 y 3 días antes.');
    expect(resumenDias([1])).toBe('Se avisará 1 día antes.');
    expect(resumenDias([])).toBe(SIN_RECORDATORIOS);
  });

  it('los valores actuales y el horario, que no se edita', () => {
    const html = renderToStaticMarkup(<VistaAjustes a={ajustes} f={formularioDeAjustes(ajustes)} />);
    expect(html).toContain('value="30, 7, 1"');
    expect(html).toMatch(/role="switch" checked=""/);
    expect(texto(html)).toContain('De 9:00 a 21:00, hora peninsular.');
    // Los tres de los avisos y la información a los socios (024); los módulos, en `admin-modulos.test.tsx`.
    expect(html.match(/<input(?![^>]*(type="radio"|-pausa"))/g)).toHaveLength(4);
  });

  it('cada error va con su campo', () => {
    const f = { ...formularioDeAjustes(ajustes), dias: '0', horas: '1' };
    expect(validarAjustes(f)).toEqual({ dias: ERROR_DIAS, horas: ERROR_HORAS });
    const html = renderToStaticMarkup(<VistaAjustes a={ajustes} f={f} errores={validarAjustes(f)} />);
    expect(html).toContain('aria-describedby="ajustes-dias-ayuda ajustes-dias-error"');
    expect(html).toContain('aria-describedby="ajustes-horas-ayuda ajustes-horas-error"');
    expect(html).not.toContain('Se avisará');
    expect(validarAjustes(formularioDeAjustes(ajustes))).toEqual({});
  });

  it('un conflicto no pisa nada y ofrece recargar', () => {
    const html = renderToStaticMarkup(<VistaAjustes a={ajustes} f={formularioDeAjustes(ajustes)} aviso={{ tipo: 'conflicto', texto: CONFLICTO_AJUSTES }} />);
    expect(html).toContain('Recargar los ajustes</button>');
    const hecho = renderToStaticMarkup(<VistaAjustes a={ajustes} f={formularioDeAjustes(ajustes)} aviso={{ tipo: 'ok', texto: AJUSTES_GUARDADOS }} />);
    expect(hecho).toContain('role="status"');
    expect(hecho).not.toContain('Recargar los ajustes');
  });
});

describe('US7: plantillas en solo lectura (FR-036)', () => {
  const plantilla: PlantillaPanel = { nombre: 'vencimiento', titulo: 'Fin de la cuota', cuando: 'Los días de aviso configurados.', asunto: 'Tu cuota termina', bloques: [{ texto: 'Hola:' }, { texto: 'Renovar mi cuota', url: 'https://ejemplo.test/area-penasagra/membresia' }], pie: [{ texto: 'Corremos por Adriana.' }] };

  it('la lista enlaza cada una', () => {
    const html = renderToStaticMarkup(<ListaPlantillas plantillas={[plantilla]} />);
    expect(html).toContain('<a href="/admin/area-penasagra/ajustes/vencimiento" class="area-admin-nombre"><strong>Fin de la cuota</strong></a>');
    expect(html).toContain('<td>Tu cuota termina</td><td>Los días de aviso configurados.</td>');
  });

  it('una plantilla: asunto, cuándo sale, texto señalado como ejemplo y sin nada que editar', () => {
    const html = renderToStaticMarkup(<VistaPlantilla p={plantilla} />);
    expect(html).toContain(NOTA_EJEMPLO);
    expect(html).toContain('<dt>Asunto</dt><dd><strong>Tu cuota termina</strong></dd>');
    expect(html).toContain('https://ejemplo.test/area-penasagra/membresia');
    // Los enlaces de ejemplo no se pueden pulsar.
    expect(html).not.toContain('href="https://ejemplo.test');
    expect(html).toContain('<div class="area-admin-pie-ejemplo"><p>Corremos por Adriana.</p></div>');
    for (const etiqueta of ['<input', '<textarea', '<button']) expect(html).not.toContain(etiqueta);
  });
});

describe('US8: salud de los procesos en el resumen (FR-037–FR-039)', () => {
  const proceso = (cambios: Partial<ProcesoPanel> = {}): ProcesoPanel => ({ nombre: 'avisos', titulo: 'Avisos de la cuota', ultimo_exito_en: '2027-01-10T11:05:00Z', ultimo_error: null, retrasado: false, alerta: null, ...cambios });
  const parado = proceso({ retrasado: true, alerta: 'Sin funcionar desde el 9 de enero. Comprueba en el servidor la tarea programada.', ultimo_error: 'OperationalError' });
  const correos = proceso({ nombre: 'correos', titulo: 'Envío de correo', ultimo_exito_en: null });

  it('al día no hay ninguna alerta; parado, una por proceso', () => {
    expect(renderToStaticMarkup(<AlertasProcesos procesos={[proceso(), correos]} />)).toBe('');
    const html = renderToStaticMarkup(<AlertasProcesos procesos={[parado, correos]} />);
    expect(html).toContain('role="alert"');
    expect(html.match(/<p /g)).toHaveLength(1);
    expect(texto(html)).toContain('Avisos de la cuota. Sin funcionar desde el 9 de enero.');
  });

  it('avisos en cola y fallidos, con el enlace que los reproduce, y la última vez de cada proceso', () => {
    const avisos = { en_cola: { total: 2, filtro: { estado: 'pendiente' }, listado: 'avisos' as const }, fallidos: { total: 1, filtro: { estado: 'fallido' }, listado: 'avisos' as const } };
    const html = renderToStaticMarkup(<AvisosYProcesos avisos={avisos} procesos={[parado, correos]} />);
    expect(html).toContain('href="/admin/area-penasagra/avisos?estado=pendiente"');
    expect(html).toContain('<strong>1</strong><span>Avisos fallidos</span>');
    expect(html).toContain('<small>Último error: OperationalError</small>');
    expect(texto(html)).toContain('Última vez correcta: 10 ene 2027, 12:05');
    expect(texto(html)).toContain('Sin ejecuciones correctas todavía.');
    for (const i of Object.values(avisos)) expect(parametrosDeAvisos(filtrosAvisosDeUrl(new URL(enlaceCuotas(i), 'http://localhost').search))).toEqual(i.filtro);
  });
});
