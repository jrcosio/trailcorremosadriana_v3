/**
 * Feature 018 · Empresas colaboradoras y ventajas: el directorio del socio (US3), la invitación
 * (US5) y las pantallas del panel (US1, US2 y US7). Vitest corre sin jsdom: se prueban las
 * funciones puras y el marcado estático (BASE_COMUN §11); el uso real, en
 * `scripts/verificar-area-ventajas.mjs`. Las empresas de aquí son de prueba (FR-035).
 */
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import Ventajas, { CodigoVentaja } from '@/area/componentes/Ventajas';
import { diaCorto, enlaceTelefono, textoHasta, textoVigencia, type EmpresaSocio } from '@/area/lib/ventajas';
import type { Membresia } from '@/area/lib/cuenta';
import { InvitacionVentajas, VentajasDelSocio } from '@/area/pantallas/Inicio';
import Admin from '@/components/admin/Admin';
import AreaAdmin from '@/components/admin/area/AreaAdmin';
import { FormularioExistente, FormularioNueva } from '@/components/admin/area/AltaEmpresa';
import { AvisoGuardar, avisoSinGuardar } from '@/components/admin/area/comun';
import { CamposVentaja, PublicacionVentaja, VistaPreviaVentaja } from '@/components/admin/area/EditorVentaja';
import { FiltrosListaVentajas, PestanasVentajas, TablaEmpresas, TablaVentajas } from '@/components/admin/area/EmpresasVentajas';
import { TablaAuditoria } from '@/components/admin/area/FichaCuenta';
import { DialogoArchivar, VentajasDeLaEmpresa, VistaFichaEmpresa } from '@/components/admin/area/FichaEmpresa';
import { ERROR_TIPO, errorDeSubida } from '@/components/admin/area/CampoImagen';
import { EmpresasYVentajas, enlaceCuotas } from '@/components/admin/area/Resumen';
import type { RegistroAuditoria } from '@/components/admin/area/lib/api';
import { nombreAccion } from '@/components/admin/area/lib/formato';
import {
  cambiosDe,
  cuantasVentajas,
  cuerpoVentajaNueva,
  FILTRO_ESTADO,
  filtrosVentajasDeUrl,
  formularioDeEmpresa,
  formularioDeVentaja,
  pantallaVentajas,
  sinEnviar,
  urlDeVentajas,
  validarEmpresa,
  validarVentaja,
  VENTAJA_VACIA,
  type EmpresaPanel,
  type FormularioVentaja,
  type VentajaPanel,
} from '@/components/admin/area/lib/ventajas';
import { SECCIONES_AREA } from '@/components/admin/area/secciones';

const nada = () => {};
const texto = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/&nbsp;/g, ' ').replace(/\s+/g, ' ');
const CODIGO = 'PRUEBA-018';

const EMPRESA: EmpresaSocio = {
  id: 4,
  nombre: 'Empresa de prueba',
  logo: '/media/0123456789abcdef0123456789abcdef.png',
  web: 'https://empresa.example',
  descripcion: 'Primera línea\nSegunda línea',
  direccion: 'Calle de Prueba, 1',
  correo: 'hola@empresa.example',
  telefono: '+34 600 00 00 00',
  ventajas: [
    { id: 9, titulo: 'Ventaja de prueba', descripcion: 'Qué es', tipo_beneficio: 'porcentaje', tipo_texto: 'Descuento porcentual', valor: '10 %', condiciones: 'Una vez\nal año', ambito: 'Solo en la tienda', imagen: null, desde: '2026-12-01', hasta: '2026-12-31', codigo: CODIGO },
    { id: 10, titulo: '<b>Otra</b>', descripcion: '', tipo_beneficio: 'regalo', tipo_texto: 'Regalo', valor: 'Un café', condiciones: 'Al enseñar el carnet', ambito: null, imagen: '/media/fedcba9876543210fedcba9876543210.webp', desde: '2026-12-01', hasta: null, codigo: null },
  ],
};

const EMPRESA_PANEL: EmpresaPanel = {
  id: 4,
  entidad_id: 12,
  nombre: 'Empresa de prueba',
  logo: EMPRESA.logo,
  web: '',
  descripcion: '',
  direccion: '',
  correo: null,
  telefono: null,
  estado: 'habilitada',
  estado_texto: 'Habilitada',
  publicada_web: false,
  orden: 3,
  ventajas_total: 3,
  ventajas_visibles: 1,
  archivada_en: null,
  version: 2,
  version_web: 5,
};
const ARCHIVADA: EmpresaPanel = { ...EMPRESA_PANEL, estado: 'archivada', estado_texto: 'Archivada', archivada_en: '2026-12-20T10:00:00Z' };

const VENTAJA: VentajaPanel = {
  id: 9,
  titulo: 'Ventaja de prueba',
  tipo_beneficio: 'porcentaje',
  tipo_texto: 'Descuento porcentual',
  valor: '10 %',
  desde: '2026-12-01',
  hasta: null,
  empresa: { id: 4, nombre: 'Empresa de prueba' },
  modalidad: null,
  estado: 'borrador',
  estado_texto: 'Borrador',
  motivo: 'Aún no está publicada.',
  con_codigo: true,
  orden: 1,
  descripcion: '',
  condiciones: 'Al enseñar el carnet',
  ambito: null,
  imagen: null,
  codigo: CODIGO,
  publicada: false,
  version: 3,
};

describe('directorio del socio (US3, FR-019–FR-022)', () => {
  it('los días se escriben sin pasar por ninguna zona horaria', () => {
    expect(diaCorto('2026-03-01')).toBe('01/03/2026');
    expect(textoHasta('2026-12-31')).toBe('Hasta el 31/12/2026');
    expect(textoHasta(null)).toBe('Sin fecha de fin');
    expect(textoVigencia('2026-12-01', '2026-12-31')).toBe('Del 01/12/2026 al 31/12/2026');
    expect(textoVigencia('2026-12-01', '2026-12-01')).toBe('Solo el 01/12/2026');
    expect(textoVigencia('2026-12-01', null)).toBe('Desde el 01/12/2026, sin fecha de fin');
    expect(enlaceTelefono('+34 600 00-00+00')).toBe('tel:+34600000000');
    expect(enlaceTelefono('(+34) 942 000 000')).toBe('tel:+34942000000');
    expect(enlaceTelefono('(942) 00.00.00')).toBe('tel:942000000');
  });

  it('agrupa por empresa, con su enlace aparte y sin decir desde qué página se llega', () => {
    const html = renderToStaticMarkup(<Ventajas empresas={[EMPRESA]} />);
    expect(html.match(/<h3>/g)).toHaveLength(1);
    expect(html).toContain('href="https://empresa.example" target="_blank" rel="noopener noreferrer"');
    expect(html).toContain('href="tel:+34600000000"');
    expect(html).toContain('href="mailto:hola@empresa.example"');
    expect(html.match(/<details>/g)).toHaveLength(2);
    expect(html).toContain('Una vez\nal año');
    for (const dato of ['10 %', 'Hasta el 31/12/2026', 'Sin fecha de fin', 'Del 01/12/2026 al 31/12/2026', 'Solo en la tienda', 'Calle de Prueba, 1']) expect(texto(html)).toContain(dato);
    // Los textos de la empresa se pintan como texto, y nada lleva estilos en línea (CSP).
    expect(html).toContain('&lt;b&gt;Otra&lt;/b&gt;');
    expect(html).not.toContain('style=');
  });

  it('lo que falta no deja huecos', () => {
    const html = renderToStaticMarkup(<Ventajas empresas={[{ ...EMPRESA, web: '', descripcion: '', direccion: '', correo: null, telefono: null, ventajas: [EMPRESA.ventajas[1]] }]} />);
    for (const rotulo of ['Dirección', 'Teléfono', 'Correo', 'Sobre la empresa', 'Dónde se aplica', 'Ver código', 'Ver su web']) expect(html).not.toContain(rotulo);
    expect(html).toContain('Condiciones');
  });

  it('el código no está en la página hasta pulsar «Ver código» (FR-021)', () => {
    const html = renderToStaticMarkup(<Ventajas empresas={[EMPRESA]} abiertas />);
    expect(html).toContain('Ver código');
    expect(html).not.toContain(CODIGO);
    const oculto = renderToStaticMarkup(<CodigoVentaja codigo={CODIGO} visible={false} onCambiar={nada} />);
    expect(oculto).toContain('<p role="status"></p>');
    const visible = renderToStaticMarkup(<CodigoVentaja codigo={CODIGO} visible onCambiar={nada} />);
    expect(visible).toContain(`<code>${CODIGO}</code>`);
    expect(visible).toContain('Ocultar código');
  });

  it('vacío, carga y error, sin tocar el carnet', () => {
    expect(texto(renderToStaticMarkup(<VentajasDelSocio ventajas={{ tipo: 'ok', datos: { empresas: [] } }} />))).toContain('Aún no hay ventajas publicadas.');
    expect(renderToStaticMarkup(<VentajasDelSocio ventajas={null} />)).toContain('Cargando las ventajas…');
    const error = renderToStaticMarkup(<VentajasDelSocio ventajas={{ tipo: 'red', mensaje: 'Sin conexión.' }} onReintentar={nada} />);
    expect(error).toContain('>Reintentar</button>');
    expect(error).not.toContain('Aún no hay ventajas publicadas.');
  });
});

describe('invitación a quien no es socio (US5, FR-023 y FR-024)', () => {
  const de = (estado: Membresia['estado'], pago: number | null = null) => ({ estado, pago_abierto_id: pago }) as Membresia;
  const pintar = (m: Membresia, enCobro = false) => renderToStaticMarkup(<InvitacionVentajas membresia={m} enCobro={enCobro} />);
  const ENLACE = 'href="/area-penasagra/membresia"';

  it('sin cuota o con la cuota caducada: enlace a Mi membresía', () => {
    expect(pintar(de('sin_membresia'))).toContain(ENLACE);
    expect(pintar(de('caducada'))).toContain(ENLACE);
    expect(texto(pintar(de('caducada')))).toContain('Renueva');
  });

  it('con un pago o un cobro en marcha no se ofrece otro', () => {
    for (const html of [pintar(de('pendiente')), pintar(de('caducada', 8)), pintar(de('sin_membresia', 8)), pintar(de('caducada'), true)]) {
      expect(html).toContain('Ventajas');
      expect(html).not.toContain('<a ');
    }
  });

  it('activa o suspendida: nada', () => {
    expect(pintar(de('activa'))).toBe('');
    expect(pintar(de('suspendida'))).toBe('');
  });

  it('no dice cuántas hay', () => {
    for (const estado of ['sin_membresia', 'caducada', 'pendiente'] as const) expect(texto(pintar(de(estado)))).not.toMatch(/\d/);
  });
});

describe('panel: direcciones y filtros (US7, FR-026)', () => {
  it('la sección va entre Planes y Auditoría', () => {
    const rutas = SECCIONES_AREA.map((s) => s.ruta);
    expect(rutas.slice(rutas.indexOf('planes'), rutas.indexOf('auditoria') + 1)).toEqual(['planes', 'ventajas', 'campanas', 'pedidos', 'publicaciones', 'vinculaciones', 'quedadas', 'rutas', 'organizadores', 'auditoria']);
    expect(renderToStaticMarkup(<Admin path="/admin" previewOnly />)).toContain('href="/admin/area-penasagra/ventajas"');
  });

  it('cada dirección abre su pantalla y las demás no existen', () => {
    expect(pantallaVentajas()).toEqual({ tipo: 'listado' });
    expect(pantallaVentajas('nueva')).toEqual({ tipo: 'alta' });
    expect(pantallaVentajas('4')).toEqual({ tipo: 'empresa', empresa: '4' });
    expect(pantallaVentajas('4', 'nueva')).toEqual({ tipo: 'nueva', empresa: '4' });
    expect(pantallaVentajas('4', '9')).toEqual({ tipo: 'ventaja', empresa: '4', ventaja: '9' });
    for (const [a, b] of [['0'], ['x'], ['04'], ['1234567890'], ['nueva', '9'], ['4', '0'], ['4', 'x']]) expect(pantallaVentajas(a, b)).toBeNull();
  });

  it('una ruta que no existe lo dice; en la vista de diseño no se pide nada', () => {
    const abrir = (ruta: string, previewOnly = false) => renderToStaticMarkup(<AreaAdmin path={`/admin/area-penasagra/${ruta}`} previewOnly={previewOnly} areaActiva onSinSesion={nada} />);
    for (const ruta of ['ventajas/x', 'ventajas/4/x', 'ventajas/4/9/1', 'ventajas/nueva/9', 'planes/1/2', 'socios/1/nueva']) expect(abrir(ruta)).toContain('Esta sección no existe.');
    for (const ruta of ['ventajas', 'ventajas/nueva', 'ventajas/4', 'ventajas/4/nueva', 'ventajas/4/9']) {
      expect(abrir(ruta)).not.toContain('Esta sección no existe.');
      expect(abrir(ruta, true)).toContain('Vista de diseño');
    }
  });

  it('los filtros van y vuelven por la dirección, y lo desconocido se descarta', () => {
    const f = filtrosVentajasDeUrl('?vista=ventajas&q=caf%C3%A9&estado=caducada&desplazamiento=25');
    expect(f).toEqual({ vista: 'ventajas', q: 'café', estado: 'caducada', desplazamiento: 25 });
    expect(filtrosVentajasDeUrl(new URL(urlDeVentajas(f), 'http://x').search)).toEqual(f);
    // Cada listado tiene sus estados.
    expect(filtrosVentajasDeUrl('?estado=caducada&desplazamiento=-1')).toEqual({ vista: 'empresas', q: '', estado: '', desplazamiento: 0 });
    expect(filtrosVentajasDeUrl('?vista=ventajas&estado=archivada').estado).toBe('');
    expect(urlDeVentajas({ vista: 'empresas', q: ' ', estado: '', desplazamiento: 0 })).toBe('/admin/area-penasagra/ventajas');
  });

  it('los números del resumen abren el listado que los reproduce (FR-029)', () => {
    const v = { empresas_habilitadas: { total: 2, filtro: { estado: 'habilitada' }, listado: 'ventajas' as const }, visibles: { total: 5, filtro: { vista: 'ventajas', estado: 'visible' }, listado: 'ventajas' as const } };
    expect(filtrosVentajasDeUrl(new URL(enlaceCuotas(v.empresas_habilitadas), 'http://x').search)).toMatchObject({ vista: 'empresas', estado: 'habilitada' });
    expect(filtrosVentajasDeUrl(new URL(enlaceCuotas(v.visibles), 'http://x').search)).toMatchObject({ vista: 'ventajas', estado: 'visible' });
    expect(texto(renderToStaticMarkup(<EmpresasYVentajas v={v} />))).toMatch(/2 Empresas habilitadas .*5 Ventajas a la vista/);
  });
});

describe('panel: listados (US7, FR-027 y FR-028)', () => {
  it('empresas: estado, web, ventajas y enlace a su ficha', () => {
    const html = renderToStaticMarkup(<TablaEmpresas filas={[EMPRESA_PANEL]} />);
    expect(html).toContain('href="/admin/area-penasagra/ventajas/4"');
    expect(html).toContain('<span class="status-pill published">Habilitada</span>');
    expect(texto(html)).toContain('No se ve 3 (se ve 1) 3');
    expect(cuantasVentajas({ ventajas_total: 0, ventajas_visibles: 0 })).toBe('Ninguna');
    expect(cuantasVentajas({ ventajas_total: 4, ventajas_visibles: 2 })).toBe('4 (se ven 2)');
  });

  it('ventajas: dice si hay código, nunca cuál, y por qué no se ve', () => {
    const html = renderToStaticMarkup(<TablaVentajas filas={[VENTAJA, { ...VENTAJA, id: 10, con_codigo: false, modalidad: { codigo: 'colaborador', nombre: 'Colaborador' } }]} />);
    expect(html).toContain('href="/admin/area-penasagra/ventajas/4/9"');
    expect(html.match(/Con código/g)).toHaveLength(1);
    expect(html).not.toContain(CODIGO);
    for (const dato of ['Todos los socios', 'Socios Colaborador', 'Aún no está publicada.', 'Descuento porcentual', 'Desde el 01/12/2026, sin fecha de fin']) expect(texto(html)).toContain(dato);
    expect(renderToStaticMarkup(<TablaVentajas filas={[VENTAJA]} conEmpresa={false} />)).not.toContain('<th scope="col">Empresa</th>');
  });

  it('las pestañas y el filtro de estado cambian con el listado', () => {
    const html = renderToStaticMarkup(<PestanasVentajas vista="ventajas" onAbrir={nada} />);
    expect(html).toContain('href="/admin/area-penasagra/ventajas?vista=ventajas" aria-current="page"');
    const filtros = renderToStaticMarkup(<FiltrosListaVentajas filtros={{ vista: 'empresas', q: '', estado: '', desplazamiento: 0 }} onCambiar={nada} />);
    expect(filtros).toContain(`<option value="" selected="">${FILTRO_ESTADO.empresas.sinFiltro}</option>`);
    expect(filtros).toContain('Archivadas');
  });
});

describe('panel: empresas (US1, FR-001–FR-008)', () => {
  const vista = (e: EmpresaPanel) => renderToStaticMarkup(<VistaFichaEmpresa e={e} f={formularioDeEmpresa(e)} errores={{}} enviando={false} subiendo={false} aviso={null} onCambio={nada} onSubiendo={nada} onGuardar={nada} onRecargar={nada} onArchivar={nada} onSinSesion={nada} />);

  it('el alta ofrece los colaboradores que faltan y avisa de que la nueva no sale en la web', () => {
    const alta = (elementos: { entidad_id: number; nombre: string; logo: string; publicada_web: boolean }[], total = elementos.length) => renderToStaticMarkup(<FormularioExistente disponibles={{ elementos, total }} elegido="" error={null} enviando={false} onElegir={nada} onEnviar={nada} onRecargar={nada} />);
    const uno = { entidad_id: 12, nombre: 'Colaborador de prueba', logo: '', publicada_web: false };
    expect(texto(alta([uno]))).toContain('Colaborador de prueba (sin publicar en la web)');
    expect(texto(alta([uno], 140))).toContain('Se muestran los 1 primeros de 140.');
    expect(texto(alta([]))).toContain('No queda ninguno por añadir.');
    const nueva = renderToStaticMarkup(<FormularioNueva f={{ nombre: '', logo: '', web: '' }} errores={{ logo: 'Sube el logotipo de la empresa.' }} enviando={false} subiendo={false} onCambio={nada} onSubiendo={nada} onEnviar={nada} onRecargar={nada} onSinSesion={nada} />);
    expect(texto(nueva)).toContain('su logotipo no sale en la web hasta que lo decidas');
    expect(nueva).toMatch(/<input id="empresa-logo" type="file" accept="image\/jpeg,image\/png,image\/webp" aria-invalid="true" aria-describedby="empresa-logo-error"/);
  });

  it('dos interruptores independientes, y cada uno dice a quién afecta (FR-005)', () => {
    const html = vista(EMPRESA_PANEL);
    expect(html.match(/role="switch"/g)).toHaveLength(2);
    expect(texto(html)).toContain('Lo ve cualquier visitante de la web.');
    expect(texto(html)).toContain('Los socios ven sus ventajas publicadas.');
    expect(texto(html)).toContain('Los socios los ven en el detalle de cada ventaja.');
    expect(html).toMatch(/aria-label="Habilitada en el área"[^>]*checked=""/);
    expect(html).not.toMatch(/aria-label="Logotipo en la web pública"[^>]*checked=""/);
  });

  it('archivada: no se puede habilitar ni añadirle ventajas, y se recupera', () => {
    const html = vista(ARCHIVADA);
    expect(html).toMatch(/aria-label="Habilitada en el área"[^>]*disabled=""/);
    expect(html).toContain('Recuperar la empresa');
    const pagina = { elementos: [], total: 0, limite: 50, desplazamiento: 0 };
    expect(renderToStaticMarkup(<VentajasDeLaEmpresa e={ARCHIVADA} pagina={pagina} onPagina={nada} />)).not.toContain('Nueva ventaja');
    expect(renderToStaticMarkup(<VentajasDeLaEmpresa e={EMPRESA_PANEL} pagina={pagina} onPagina={nada} />)).toContain('href="/admin/area-penasagra/ventajas/4/nueva"');
  });

  it('archivar avisa de que la web pública no cambia (FR-008)', () => {
    const dialogo = (publicada_web: boolean) => texto(renderToStaticMarkup(<DialogoArchivar abierto e={{ ...EMPRESA_PANEL, publicada_web }} onConfirmar={nada} onCerrar={nada} />));
    expect(dialogo(true)).toContain('Su logotipo seguirá en la web pública.');
    expect(dialogo(false)).toContain('Su logotipo no está en la web pública');
    expect(dialogo(false)).toContain('No se borra nada');
  });

  it('se envía solo lo que cambia', () => {
    const antes = formularioDeEmpresa(EMPRESA_PANEL);
    expect(cambiosDe(antes, antes)).toEqual({});
    expect(cambiosDe({ ...antes, nombre: ' Empresa de prueba ', orden: '0', correo: ' hola@empresa.example ', habilitada: false }, antes)).toEqual({ orden: 0, correo: 'hola@empresa.example', habilitada: false });
    expect(cambiosDe({ ...antes, telefono: '' }, { ...antes, telefono: '600 00 00 00' })).toEqual({ telefono: null });
    expect(cambiosDe({ ...antes, descripcion: '' }, { ...antes, descripcion: 'Algo' })).toEqual({ descripcion: '' });
  });

  it('revisa lo obligatorio, el enlace y el orden', () => {
    const f = formularioDeEmpresa(EMPRESA_PANEL);
    expect(validarEmpresa(f)).toEqual({});
    expect(Object.keys(validarEmpresa({ ...f, nombre: ' ', logo: '', web: 'http://x.example', orden: '1,5' }))).toEqual(['nombre', 'logo', 'web', 'orden']);
  });
});

describe('panel: ventajas (US2, FR-011–FR-018)', () => {
  const VALIDA = { ...VENTAJA_VACIA, titulo: 'Título', tipo_beneficio: 'regalo' as const, valor: 'Un café', condiciones: 'Con el carnet', desde: '2026-12-01' };

  it('lo mínimo para guardar un borrador, y las fechas al revés', () => {
    expect(Object.keys(validarVentaja(VENTAJA_VACIA, true))).toEqual(['titulo', 'tipo_beneficio', 'valor', 'condiciones', 'desde']);
    expect(validarVentaja(VALIDA, true)).toEqual({});
    expect(validarVentaja({ ...VALIDA, hasta: '2026-12-01' }, true)).toEqual({});
    expect(validarVentaja({ ...VALIDA, hasta: '2026-11-30' }, true)).toHaveProperty('hasta');
    // El orden solo puede quedar vacío en una nueva: va la última.
    expect(validarVentaja(VALIDA, false)).toHaveProperty('orden');
    expect(cuerpoVentajaNueva(VALIDA, 4)).toEqual({ empresa_id: 4, titulo: 'Título', tipo_beneficio: 'regalo', valor: 'Un café', condiciones: 'Con el carnet', desde: '2026-12-01' });
  });

  it('se envía solo lo que cambia, y lo vacío como nulo', () => {
    const antes = formularioDeVentaja(VENTAJA);
    expect(cambiosDe(antes, antes)).toEqual({});
    expect(cambiosDe({ ...antes, codigo: ' ', hasta: '2026-12-31', modalidad: 'base' }, antes)).toEqual({ codigo: null, hasta: '2026-12-31', modalidad: 'base' });
  });

  it('el editor distingue la modalidad de socio de la empresa y avisa de la imagen', () => {
    const html = renderToStaticMarkup(<CamposVentaja f={formularioDeVentaja(VENTAJA)} errores={{ condiciones: 'Escribe las condiciones de uso.' }} onCambio={nada} onSubiendo={nada} onSinSesion={nada} />);
    expect(texto(html)).toContain('es una modalidad de socio, no una empresa colaboradora');
    expect(texto(html)).toContain('no pongas el código en la imagen');
    expect(html).toMatch(/<textarea id="ventaja-condiciones"[^>]*aria-invalid="true" aria-describedby="ventaja-condiciones-ayuda ventaja-condiciones-error"/);
  });

  it('publicar y despublicar, según cómo está', () => {
    const columna = (v: VentajaPanel) => renderToStaticMarkup(<PublicacionVentaja v={v} enviando={false} subiendo={false} aviso={null} onPublicar={nada} onDespublicar={nada} onRecargar={nada} />);
    expect(columna(VENTAJA)).toContain('Guardar y publicar');
    expect(texto(columna(VENTAJA))).toContain('Aún no está publicada. Es para todos los socios.');
    const visible = columna({ ...VENTAJA, publicada: true, estado: 'visible', estado_texto: 'Visible', motivo: null, modalidad: { codigo: 'base', nombre: 'Base' } });
    expect(visible).toContain('Despublicar');
    expect(visible).not.toContain('Guardar y publicar');
    expect(texto(visible)).toContain('Los socios la ven ahora.');
  });

  it('la vista previa es lo que ve el socio, con el detalle abierto (FR-017)', () => {
    const previa = { directorio: { empresas: [EMPRESA] }, estado: 'oculta' as const, estado_texto: 'No se ve', motivo: 'La empresa no está habilitada en el área.', modalidad: null };
    const html = renderToStaticMarkup(<VistaPreviaVentaja previa={previa} sinGuardar />);
    expect(html).toContain(renderToStaticMarkup(<Ventajas empresas={[EMPRESA]} abiertas />));
    expect(html).toContain('<details open="">');
    expect(texto(html)).toContain('aquí se ve lo último guardado');
    expect(texto(html)).toContain('La empresa no está habilitada en el área.');
  });
});

describe('panel: guardar y auditoría', () => {
  it('al guardar solo se descarta lo enviado: lo escrito entre medias sigue pendiente', () => {
    const enviados: Partial<FormularioVentaja> = { titulo: 'Uno', condiciones: 'Las primeras' };
    expect(sinEnviar({ titulo: 'Uno', condiciones: 'Corregidas', codigo: 'NUEVO' }, enviados)).toEqual({ condiciones: 'Corregidas', codigo: 'NUEVO' });
    expect(sinEnviar(enviados, enviados)).toEqual({});
  });

  it('con una imagen a medio subir no se puede guardar ni publicar, pero sí despublicar', () => {
    const botones = (html: string) => [...html.matchAll(/<button[^>]*>/g)].map(([b]) => b.includes('disabled'));
    const publicacion = (publicada: boolean) => renderToStaticMarkup(<PublicacionVentaja v={{ ...VENTAJA, publicada }} enviando={false} subiendo aviso={null} onPublicar={nada} onDespublicar={nada} onRecargar={nada} />);
    expect(botones(publicacion(false))).toEqual([true, true]);
    expect(botones(publicacion(true))).toEqual([true, false]);
    expect(botones(renderToStaticMarkup(<FormularioNueva f={{ nombre: '', logo: '', web: '' }} errores={{}} enviando={false} subiendo onCambio={nada} onSubiendo={nada} onEnviar={nada} onRecargar={nada} onSinSesion={nada} />))).toEqual([true]);
  });

  it('una imagen rechazada no ofrece subir un PDF ni un GPX; el resto de avisos se respetan', () => {
    expect(errorDeSubida('Sube imágenes JPG, PNG o WebP, documentos PDF o rutas GPX.')).toBe(ERROR_TIPO);
    expect(errorDeSubida('Máximo 10 MB por archivo.')).toBe('Máximo 10 MB por archivo.');
  });

  it('el conflicto de versión ofrece recargar; los demás dicen su motivo', () => {
    const conflicto = avisoSinGuardar({ tipo: 'conflicto', mensaje: 'Otra persona ha modificado estos datos. Recarga la página antes de guardar.' });
    expect(conflicto.tipo).toBe('conflicto');
    expect(renderToStaticMarkup(<AvisoGuardar aviso={conflicto} onRecargar={nada} />)).toContain('Recargar los datos');
    expect(avisoSinGuardar({ tipo: 'conflicto', mensaje: 'La empresa está archivada.' })).toEqual({ tipo: 'error', texto: 'La empresa está archivada.' });
    expect(avisoSinGuardar({ tipo: 'no_disponible' }).texto).toBe('Esto ya no existe.');
    expect(renderToStaticMarkup(<AvisoGuardar aviso={{ tipo: 'ok', texto: 'Hecho.' }} onRecargar={nada} />)).toContain('role="status"');
  });

  it('las acciones tienen nombre y enlazan a la empresa y a la ventaja', () => {
    for (const accion of ['creada', 'actualizada', 'habilitada', 'deshabilitada', 'archivada', 'recuperada']) expect(nombreAccion(`empresa.${accion}`)).toMatch(/^Empresa /);
    for (const accion of ['creada', 'actualizada', 'publicada', 'despublicada']) expect(nombreAccion(`ventaja.${accion}`)).toMatch(/^Ventaja /);
    const fila = (id: number, entidad: string, entidad_id: string, datos: Record<string, unknown>): RegistroAuditoria => ({ id, creado_en: '2026-12-22T10:00:00Z', actor_tipo: 'administrador', actor_id: 1, actor: 'admin', accion: `${entidad}.creada`, entidad, entidad_id, motivo: null, datos });
    const html = renderToStaticMarkup(<TablaAuditoria conEntidad etiqueta="Auditoría" filas={[fila(1, 'empresa', '4', {}), fila(2, 'ventaja', '9', { empresa: 4 }), fila(3, 'plan', '1', {})]} />);
    expect(html).toContain('<a href="/admin/area-penasagra/ventajas/4">Empresa 4</a>');
    expect(html).toContain('<a href="/admin/area-penasagra/ventajas/4/9">Ventaja 9</a>');
    expect(html).toContain('<td>plan 1</td>');
  });
});
