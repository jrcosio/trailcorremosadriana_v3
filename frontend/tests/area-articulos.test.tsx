/** Artículos exclusivos del Área Peñasagra (feature 022): área y panel, sin red. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup as pintar } from 'react-dom/server';
import { clavePantalla, conArticulo } from '@/area/Area';
import ProgresoPedido from '@/area/componentes/ProgresoPedido';
import {
  anularPedido,
  avisoPagoAnulado,
  desplazamientoDeUrl,
  explicaPedido,
  pedirMisPedidos,
  porRecoger,
  rangoPedidos,
  solicitar,
  TEXTOS_ARTICULOS as T,
  textoMiPedido,
  textoPrecio,
  urlMisPedidos,
  validarPedido,
  type Articulo,
  type ArticuloFila,
  type Catalogo,
  type EstadoPedido,
  type PasoPedido,
  type Pedido,
} from '@/area/lib/articulos';
import { destinoSeguro, rutaAcceso } from '@/area/lib/destino';
import { euros } from '@/area/lib/formato';
import type { PagoResultado } from '@/area/lib/pagos';
import { CuerpoCatalogo } from '@/area/pantallas/Articulos';
import { CuerpoArticulo, Pedirlo, PedidoReservado } from '@/area/pantallas/FichaArticulo';
import { ListaPagos } from '@/area/pantallas/MisPagos';
import { AnularRegalo, CuerpoMisPedidos, TarjetaPedido } from '@/area/pantallas/MisPedidos';
import { CuerpoResultado } from '@/area/pantallas/ResultadoPago';
import AreaAdmin from '@/components/admin/area/AreaAdmin';
import { SinCampanas, TablaCampanas } from '@/components/admin/area/Campanas';
import EditorArticulo from '@/components/admin/area/EditorArticulo';
import { afectados, ArticulosDeCampana, AvanzarPedidos, ConfirmarCampana, EstadoCampanaPanel, textosDe, UnidadesDeCampana, type Confirmacion } from '@/components/admin/area/FichaCampana';
import { TablaAuditoria } from '@/components/admin/area/FichaCuenta';
import { PedidoDelPago, VistaFichaPago } from '@/components/admin/area/FichaPago';
import { AccionesPedido, DatosPedido, PagoDelPedido } from '@/components/admin/area/FichaPedido';
import { DatosSocio } from '@/components/admin/area/FichaSocio';
import FormularioCampana from '@/components/admin/area/FormularioCampana';
import type { PagoFicha, RegistroAuditoria, SocioFicha } from '@/components/admin/area/lib/api';
import {
  ARTICULO_VACIO,
  borrarArticulo,
  cambiosDeCampana,
  campoDeArticulo,
  campoDeCampana,
  CAMPANA_VACIA,
  cuerpoArticulo,
  cuerpoCampana,
  darPaso,
  datosDeArticulo,
  datosDeCampana,
  editarCampana,
  filtrosCampanasDeUrl,
  filtrosPedidosDeUrl,
  guardarArticulo,
  hayFiltrosPedidos,
  leerVariantes,
  LIMITES,
  resolverPedido,
  SIN_FILTROS_PEDIDOS,
  urlDeCampanas,
  urlDePedidos,
  validarArticulo,
  validarCampana,
  type ArticuloPanel,
  type CampanaPanel,
  type DatosArticulo,
  type DatosCampana,
  type PasoSiguiente,
  type PedidoFila,
  type PedidoPanel,
  type UnidadFila,
} from '@/components/admin/area/lib/articulos';
import { nombreAccion } from '@/components/admin/area/lib/formato';
import { filtrosPagosDeUrl, SIN_FILTROS_PAGOS, urlDePagos } from '@/components/admin/area/Pagos';
import { FiltrosListaPedidos, SinPedidos, TablaPedidos } from '@/components/admin/area/Pedidos';
import { ArticulosDelPeriodo } from '@/components/admin/area/Resumen';

const nada = () => {};
const nunca = () => new Promise<never>(nada);
const texto = (html: string) => plano(html.replace(/<[^>]+>/g, ' ').replace(/&nbsp;/g, ' ')).replace(/\s+/g, ' ');
const plano = (t: string) => t.replace(/\u00a0/g, ' ');
const FOTO = '/media/2026/12/prueba.webp';

/** Responde a todas las peticiones con lo mismo y guarda lo que se envió. */
function conRed(estado: number, cuerpo: unknown) {
  const red = vi.fn(async (_url: string, _opciones?: RequestInit) => new Response(estado === 204 ? null : JSON.stringify(cuerpo), { status: estado, headers: { 'Content-Type': 'application/json' } }));
  vi.stubGlobal('fetch', red);
  return () => {
    const [url, opciones] = red.mock.calls.at(-1)!;
    return { url, metodo: opciones?.method ?? 'GET', cuerpo: opciones?.body ? JSON.parse(String(opciones.body)) : null };
  };
}
afterEach(() => vi.unstubAllGlobals());

// ── Datos de prueba ──────────────────────────────────────────────────────────────────────────

const REGALO: ArticuloFila = { id: 3, nombre: 'Artículo de prueba', foto: FOTO, modalidad: 'gratis', precio_centimos: 0, pedido: null };
const DE_PAGO: ArticuloFila = { id: 4, nombre: 'Prenda de prueba', foto: FOTO, modalidad: 'de_pago', precio_centimos: 2550, pedido: null };
const CATALOGO: Catalogo = { campanas: [{ id: 1, titulo: 'Campaña de prueba', descripcion: 'Texto de prueba', fin: '2027-03-31T21:59:00.000Z', articulos: [REGALO, DE_PAGO] }] };
const CAMPANA = { titulo: 'Campaña de prueba', fin: '2027-03-31T21:59:00.000Z', recogida: 'Local de prueba', recogida_fechas: 'Fechas de prueba', condiciones: 'Condiciones de prueba', condiciones_version: 2 };
const FICHA: Articulo = { ...REGALO, descripcion: 'Descripción de prueba', variantes: [], version: 5, pagos_disponibles: true, campana: CAMPANA };
const PRENDA: Articulo = { ...FICHA, ...DE_PAGO, variantes: ['S', 'M'] };

const paso = (t: string, hecho: boolean, actual = false, en: string | null = null): PasoPedido => ({ texto: t, hecho, actual, en });
const PASOS = [paso('Reservado', true, true, '2027-03-02T10:00:00.000Z'), paso('Disponible para recogida', false), paso('Entregado', false)];
const PEDIDO: Pedido = {
  id: 21,
  articulo: 'Artículo de prueba',
  articulo_id: 3,
  foto: FOTO,
  variante: null,
  modalidad: 'gratis',
  precio_centimos: 0,
  estado: 'reservado',
  estado_texto: 'Reservado',
  pasos: PASOS,
  campana: 'Campaña de prueba',
  recogida: 'Local de prueba',
  recogida_fechas: 'Fechas de prueba',
  condiciones: 'Condiciones de prueba',
  creado_en: '2027-03-02T10:00:00.000Z',
  anulable: true,
  pago: null,
};
const PAGINA = 'https://checkout.stripe.com/c/pay/cs_test_1';
const PAGADO: Pedido = { ...PEDIDO, articulo: 'Prenda de prueba', articulo_id: 4, variante: 'M', modalidad: 'de_pago', precio_centimos: 2550, anulable: false, pago: { id: 9, estado: 'pagado', abierto: false, checkout_url: null, url_recibo: 'https://pay.stripe.com/receipts/prueba' } };
const SIN_PAGAR: Pedido = { ...PAGADO, estado: 'pendiente_pago', estado_texto: 'Pendiente de pago', pasos: [], pago: { id: 9, estado: 'pendiente', abierto: true, checkout_url: PAGINA, url_recibo: null } };

const PAGO: PagoResultado = {
  id: 9,
  finalidad: 'pedido_articulo',
  concepto: 'Prenda de prueba · M',
  plan: null,
  renovacion: null,
  importe_centimos: 2550,
  reembolsado_centimos: 0,
  moneda: 'EUR',
  estado: 'pagado',
  estado_texto: 'Pagado',
  abierto: false,
  en_revision: false,
  creado_en: '2027-03-02T10:00:00.000Z',
  pagado_en: '2027-03-02T10:01:00.000Z',
  url_recibo: 'https://pay.stripe.com/receipts/prueba',
  checkout_url: null,
  membresia: null,
  pedido: PAGADO,
};

// ── Área ─────────────────────────────────────────────────────────────────────────────────────

describe('Direcciones del área (R20)', () => {
  it('el catálogo, la ficha y mis pedidos', () => {
    expect(clavePantalla('/area-penasagra/articulos-exclusivos/')).toBe('articulos-exclusivos');
    expect(clavePantalla('/area-penasagra/pedidos')).toBe('pedidos');
    expect(conArticulo('/area-penasagra/articulos-exclusivos/12')).toBe('12');
    expect(conArticulo('/area-penasagra/articulos-exclusivos/12/')).toBe('12');
    for (const mala of ['0', '012', 'abc', '12/editar', '12345678901', '-1']) expect(conArticulo(`/area-penasagra/articulos-exclusivos/${mala}`)).toBeNull();
  });

  it('se vuelve a ellas tras entrar', () => {
    for (const r of ['/area-penasagra/articulos-exclusivos', '/area-penasagra/articulos-exclusivos/12', '/area-penasagra/pedidos']) {
      expect(destinoSeguro(r)).toBe(r);
      expect(rutaAcceso(r)).toBe(`/area-penasagra/acceso?destino=${encodeURIComponent(r)}`);
    }
  });

  it('la página de mis pedidos vive en la dirección', () => {
    expect(urlMisPedidos(0)).toBe('/area-penasagra/pedidos');
    expect(desplazamientoDeUrl(urlMisPedidos(20).split('?')[1])).toBe(20);
    for (const mala of ['', '?desplazamiento=-1', '?desplazamiento=abc', '?desplazamiento=1.5', '?desplazamiento=9999999999']) expect(desplazamientoDeUrl(mala)).toBe(0);
  });
});

describe('Catálogo (US2)', () => {
  const ver = (c: Catalogo) => pintar(<CuerpoCatalogo resultado={{ tipo: 'ok', datos: c }} />);

  it('por campaña, con foto, precio final o «Gratis» y hasta cuándo', () => {
    const html = ver(CATALOGO);
    expect(html).toContain('<section class="area-campana" aria-labelledby="campana-1"><h2 id="campana-1">Campaña de prueba</h2>');
    expect(html).toContain('href="/area-penasagra/articulos-exclusivos/3">Artículo de prueba</a>');
    expect(html).toContain(`<img src="${FOTO}" alt=""`);
    expect(texto(html)).toContain('Gratis');
    expect(texto(html)).toContain(plano(euros(2550)));
    expect(texto(html)).toContain('Se pueden pedir hasta el miércoles, 31 de marzo de 2027');
    expect(html).toContain('<a href="/area-penasagra/articulos-exclusivos" aria-current="page">Catálogo</a>');
    expect(html).not.toContain('Tu pedido:');
  });

  it('dice lo que ya he pedido', () => {
    const pedido = { id: 21, estado_texto: 'Reservado', variante: 'M', por_abrir: false };
    expect(textoMiPedido(pedido)).toBe('Tu pedido: reservado · M');
    expect(ver({ campanas: [{ ...CATALOGO.campanas[0], articulos: [{ ...DE_PAGO, pedido }] }] })).toContain('Tu pedido: reservado · M');
  });

  it('sin nada que pedir, lo dice y deja ir a mis pedidos', () => {
    const html = ver({ campanas: [] });
    expect(html).toContain(T.sinArticulos);
    expect(html).toContain('href="/area-penasagra/pedidos"');
  });

  it('sin cuota no se dice si hay algo: solo cómo verlo y dónde está lo pedido', () => {
    const html = pintar(<CuerpoCatalogo resultado={{ tipo: 'denegado', mensaje: 'No' }} />);
    expect(html).toContain(T.soloSocios);
    expect(html).toContain('href="/area-penasagra/membresia"');
    expect(html).toContain('href="/area-penasagra/pedidos"');
    expect(html).not.toContain('area-pestanas');
  });

  it('carga, sesión caducada y error con reintento', () => {
    expect(pintar(<CuerpoCatalogo resultado={null} />)).toContain(T.cargando);
    expect(pintar(<CuerpoCatalogo resultado={{ tipo: 'sin_sesion', mensaje: '' }} />)).toContain(`destino=${encodeURIComponent('/area-penasagra/articulos-exclusivos')}`);
    expect(pintar(<CuerpoCatalogo resultado={{ tipo: 'error', mensaje: 'Fallo de prueba' }} onReintentar={nada} />)).toContain('Fallo de prueba');
  });
});

describe('Ficha y solicitud (US2 a US5)', () => {
  const ver = (a: Articulo, resto: Partial<Parameters<typeof CuerpoArticulo>[0]> = {}) => pintar(<CuerpoArticulo id={String(a.id)} resultado={{ tipo: 'ok', datos: a }} {...resto} />);

  it('un regalo: qué es, recogida, condiciones y «Solicitar gratis», sin Stripe', () => {
    const html = ver(FICHA);
    for (const t of ['Descripción de prueba', 'Campaña de prueba', 'Local de prueba', 'Fechas de prueba', 'Condiciones de prueba', T.unaUnidad, T.solicitarGratis]) expect(html).toContain(t);
    expect(html).toContain('id="pedido-acepta"');
    expect(html).not.toContain('id="pedido-variante"');
    expect(html).not.toContain('Stripe');
    // Una unidad por socio (P42): no hay dónde elegir cantidad.
    expect(html).not.toContain('type="number"');
    expect(texto(html)).not.toMatch(/cantidad/i);
  });

  it('una compra: precio final, variante obligatoria y pago en Stripe', () => {
    const html = ver(PRENDA);
    expect(texto(html)).toContain(plano(euros(2550)));
    expect(html).toContain('<option value="" selected="">Elige una</option><option value="S">S</option><option value="M">M</option>');
    expect(html).toContain(T.reservarYPagar);
    expect(html).toContain(T.comoSePaga);
    expect(html).not.toMatch(/tarjeta|cvc|iban/i);
  });

  it('sin pagos en línea no se ofrece comprar, y un regalo sí se puede pedir', () => {
    const html = ver({ ...PRENDA, pagos_disponibles: false });
    expect(html).toContain(T.sinPagos);
    expect(html).not.toContain('<form');
    expect(ver({ ...FICHA, pagos_disponibles: false })).toContain(T.solicitarGratis);
  });

  it('con el pedido hecho no se ofrece otro', () => {
    const html = ver({ ...PRENDA, pedido: { id: 21, estado_texto: 'Reservado', variante: 'M', por_abrir: false } });
    expect(html).toContain(T.yaPedido);
    expect(html).toContain('href="/area-penasagra/pedidos"');
    expect(html).not.toContain('<form');
  });

  it('si la página de pago no se abrió, se reintenta con la misma variante', () => {
    const html = ver({ ...PRENDA, pedido: { id: 21, estado_texto: 'Pendiente de pago', variante: 'M', por_abrir: true } });
    expect(html).toContain(T.sinAbrir);
    expect(html).toMatch(/<select[^>]*id="pedido-variante"[^>]*disabled=""/);
    expect(html).toContain('<option value="M" selected="">M</option>');
    expect(html).toContain(T.reservarYPagar);
  });

  it('exige variante y condiciones antes de enviar', () => {
    expect(validarPedido(PRENDA, '', false)).toEqual({ variante: T.faltaVariante, acepta: T.faltaAceptar });
    expect(validarPedido(PRENDA, 'XL', true)).toEqual({ variante: T.faltaVariante });
    expect(validarPedido(PRENDA, 'M', true)).toEqual({});
    expect(validarPedido(FICHA, '', true)).toEqual({});
    const html = pintar(<Pedirlo articulo={PRENDA} errores={{ variante: T.faltaVariante, acepta: T.faltaAceptar }} />);
    expect(html.match(/aria-invalid="true"/g)).toHaveLength(2);
    expect(html).toContain('aria-describedby="pedido-variante-error"');
  });

  it('envía el artículo y lo que se ha leído; nunca el precio ni la cuenta', async () => {
    const enviado = conRed(201, { pedido: PEDIDO, checkout_url: null });
    expect((await solicitar(PRENDA, 'M')).tipo).toBe('ok');
    expect(enviado()).toEqual({ url: '/api/area/yo/pedidos', metodo: 'POST', cuerpo: { articulo_id: 4, variante: 'M', version: 5, condiciones_version: 2, acepta_condiciones: true } });
    await solicitar(FICHA, '');
    expect(enviado().cuerpo.variante).toBeNull();
  });

  it('si ha cambiado algo, se ve lo nuevo con el motivo y sin aceptar', () => {
    const html = ver(FICHA, { motivo: 'Las condiciones han cambiado.' });
    expect(html).toContain('role="alert"');
    expect(html).toContain('Las condiciones han cambiado.');
    expect(html).toMatch(/<input[^>]*id="pedido-acepta"[^>]*>/);
    expect(html).not.toContain('checked=""');
  });

  it('recién pedido: reservado, con el foco en el título', () => {
    expect(pintar(<PedidoReservado />)).toContain(`tabindex="-1">${T.reservado}</h2>`);
    expect(ver(FICHA, { reservado: true })).not.toContain('<form');
  });

  it('sin cuota, retirado o sin sesión', () => {
    expect(pintar(<CuerpoArticulo id="3" resultado={{ tipo: 'denegado', mensaje: '' }} />)).toContain(T.soloSocios);
    expect(pintar(<CuerpoArticulo id="3" resultado={{ tipo: 'no_disponible' }} />)).toContain(T.noExiste);
    expect(pintar(<CuerpoArticulo id="3" resultado={{ tipo: 'sin_sesion', mensaje: '' }} />)).toContain(encodeURIComponent('/area-penasagra/articulos-exclusivos/3'));
    expect(pintar(<CuerpoArticulo id="3" resultado={null} />)).toContain(T.cargandoFicha);
  });
});

describe('Mis pedidos (US7 y US9)', () => {
  const tarjeta = (cambios: Partial<Pedido> = {}, base = PEDIDO) => pintar(<TarjetaPedido pedido={{ ...base, ...cambios }} />);
  const lista = (pedidos: Pedido[], total = pedidos.length, desplazamiento = 0) => pintar(<CuerpoMisPedidos resultado={{ tipo: 'ok', datos: { total, pedidos } }} desplazamiento={desplazamiento} />);

  it('el progreso dice en palabras lo hecho y lo que falta', () => {
    const html = pintar(<ProgresoPedido pasos={PASOS} />);
    expect(html).toContain('aria-label="En qué punto está"');
    expect(html.match(/aria-current="step"/g)).toHaveLength(1);
    expect(texto(html)).toMatch(/Reservado Hecho .*2027.* Disponible para recogida Pendiente Entregado Pendiente/);
  });

  it('un regalo por recoger: dónde, cuándo y anular', () => {
    const html = tarjeta();
    for (const t of ['Local de prueba', 'Fechas de prueba', 'Condiciones de prueba', T.anularPedido, 'Pedido n.º 21']) expect(html).toContain(t);
    expect(html).not.toContain(T.paraAnular);
    expect(html).not.toContain(T.verCondiciones + '</summary></details>');
  });

  it('uno pagado se remite a la organización y enlaza el recibo', () => {
    const html = tarjeta({}, PAGADO);
    expect(html).toContain(T.paraAnular);
    expect(html).toContain('href="/contacto"');
    expect(html).toContain('href="https://pay.stripe.com/receipts/prueba" target="_blank" rel="noopener noreferrer"');
    expect(html).not.toContain(T.anularPedido);
  });

  it('sin pagar: seguir en Stripe o anular el pago; no hay recogida todavía', () => {
    const html = tarjeta({}, SIN_PAGAR);
    expect(html).toContain(T.pendienteTexto);
    expect(html).toContain('Continuar el pago');
    expect(html).toContain('Anularlo');
    expect(html).not.toContain('Local de prueba');
    expect(html).not.toContain('area-progreso');
  });

  it('si la página no llegó a abrirse, se vuelve a la ficha', () => {
    const html = tarjeta({ pago: { ...SIN_PAGAR.pago!, checkout_url: null } }, SIN_PAGAR);
    expect(html).toContain(T.porAbrirTexto);
    expect(html).toContain(`href="/area-penasagra/articulos-exclusivos/4">${T.volverAPagar}</a>`);
    // Con el plazo terminado ya no hay ficha a la que volver.
    expect(tarjeta({ articulo_id: null, pago: { ...SIN_PAGAR.pago!, checkout_url: null } }, SIN_PAGAR)).not.toContain(T.volverAPagar);
  });

  it.each([
    ['en_revision', T.enRevisionTexto],
    ['expirado', T.expiradoTexto],
    ['reservado', ''],
    ['disponible', ''],
    ['entregado', ''],
    ['cancelado', ''],
  ] as [EstadoPedido, string][])('%s explica lo que hace falta', (estado, esperado) => {
    expect(explicaPedido({ ...PAGADO, estado })).toBe(esperado);
  });

  it('un cobro en curso no invita a pagar otra vez', () => {
    expect(explicaPedido({ ...SIN_PAGAR, pago: { ...SIN_PAGAR.pago!, estado: 'procesando', checkout_url: null } })).toBe(T.procesandoTexto);
  });

  it('entregado, anulado o caducado ya no tienen recogida ni acciones de anular', () => {
    for (const estado of ['entregado', 'cancelado', 'expirado'] as const) {
      expect(porRecoger({ estado })).toBe(false);
      const html = tarjeta({ estado, anulable: false });
      expect(html).not.toContain('Local de prueba');
      expect(html).not.toContain(T.anularPedido);
      expect(html).not.toContain(T.paraAnular);
    }
  });

  it('anular pide confirmación', () => {
    const html = pintar(<AnularRegalo pedido={PEDIDO} confirmando fallo="Fallo de prueba" />);
    for (const t of [T.confirmarAnular, T.confirmarAnularTexto, T.conservar, 'Fallo de prueba']) expect(html).toContain(t);
  });

  it('lo que pasó con el pago al anularlo', () => {
    expect(avisoPagoAnulado({ estado: 'cancelado' })).toBe(T.anuladoSinCobro);
    expect(avisoPagoAnulado({ estado: 'expirado' })).toBe(T.caducadoSinCobro);
    expect(avisoPagoAnulado({ estado: 'pagado' })).toBe(T.yaCobrado);
  });

  it('peticiones de la lista y de anular', async () => {
    const enviado = conRed(200, { total: 0, pedidos: [] });
    await pedirMisPedidos(20);
    expect(enviado().url).toBe('/api/area/yo/pedidos?limite=20&desplazamiento=20');
    await anularPedido(21);
    expect(enviado()).toMatchObject({ url: '/api/area/yo/pedidos/21/anular', metodo: 'POST' });
  });

  it('cuántos hay y páginas', () => {
    expect(rangoPedidos(1, 0, 1)).toBe('1 pedido');
    expect(rangoPedidos(3, 0, 3)).toBe('3 pedidos');
    expect(rangoPedidos(45, 20, 20)).toBe('Pedidos del 21 al 40 de 45');
    expect(lista([PEDIDO])).not.toContain('area-paginacion');
    const primera = lista([PEDIDO], 45);
    expect(primera).toMatch(/<button type="button" class="button secondary" disabled="">.*?Más recientes/);
    expect(primera).toContain('Más antiguos');
  });

  it('vacío, carga, sesión caducada y el aviso, que se lee fuera de la lista', () => {
    expect(lista([])).toContain(T.sinPedidos);
    expect(pintar(<CuerpoMisPedidos resultado={null} desplazamiento={0} aviso="Aviso de prueba" />)).toMatch(/Aviso de prueba.*Cargando tus pedidos/s);
    expect(pintar(<CuerpoMisPedidos resultado={{ tipo: 'sin_sesion', mensaje: '' }} desplazamiento={0} />)).toContain(encodeURIComponent('/area-penasagra/pedidos'));
  });
});

describe('El pago de un artículo (US4, FR-039)', () => {
  const ver = (cambios: Partial<PagoResultado>, agotado = false, cancelado = false) => pintar(<CuerpoResultado vista={{ tipo: 'pago', pago: { ...PAGO, ...cambios }, agotado }} id={9} cancelado={cancelado} />);

  it('confirmado: habla del pedido y nunca de la cuota', () => {
    const html = ver({});
    expect(html).toContain(T.pedidoReservado);
    for (const t of ['Prenda de prueba', 'M', 'Local de prueba', 'Fechas de prueba', 'Ver recibo']) expect(html).toContain(t);
    expect(html).toContain('href="/area-penasagra/pedidos"');
    expect(html).not.toContain('href="/area-penasagra/membresia"');
    expect(texto(html)).not.toMatch(/socio n\.º|vigente hasta/i);
  });

  it('en revisión, sin terminar, caducado y pendiente', () => {
    const revision = ver({ en_revision: true, pedido: { ...PAGADO, estado: 'en_revision', estado_texto: 'En revisión', pasos: [] } });
    expect(revision).toContain(T.pagoEnRevision);
    expect(revision).not.toContain(T.pedidoReservado);
    const abierto = { estado: 'pendiente', estado_texto: 'Pendiente de pago', abierto: true, checkout_url: PAGINA, url_recibo: null, pagado_en: null, pedido: SIN_PAGAR } as const;
    const sinTerminar = ver(abierto, false, true);
    expect(sinTerminar).toContain(T.pagoNoTerminado);
    expect(sinTerminar).not.toContain('href="/area-penasagra/membresia"');
    expect(ver(abierto, true)).toContain(T.siguePendiente);
    const caducado = { ...abierto, estado: 'expirado', estado_texto: 'Caducado', abierto: false, checkout_url: null } as const;
    const html = ver({ ...caducado, pedido: { ...PAGADO, estado: 'expirado', estado_texto: 'Caducado', pasos: [] } });
    expect(html).toContain(T.pagoCerrado);
    expect(html).toContain(`<a class="button" href="/area-penasagra/articulos-exclusivos/4">${T.volverAlArticulo}</a>`);
    // Si ya no se puede pedir, el camino es Mis pedidos.
    const sinFicha = ver({ ...caducado, pedido: { ...PAGADO, articulo_id: null, estado: 'expirado', estado_texto: 'Caducado', pasos: [] } });
    expect(sinFicha).toContain('<a class="button" href="/area-penasagra/pedidos">');
    expect(sinFicha).not.toContain(T.volverAlArticulo);
  });

  it('un pago cobrado cuyo pedido se anuló no dice que esté reservado', () => {
    expect(ver({ estado: 'reembolsado', estado_texto: 'Reembolsado', reembolsado_centimos: 2550, pedido: { ...PAGADO, estado: 'cancelado', estado_texto: 'Anulado', pasos: [] } })).not.toContain(T.pedidoReservado);
  });

  it('en Mis pagos el concepto es el artículo', () => {
    const html = pintar(<ListaPagos pagina={{ total: 1, pagos: [PAGO] }} desplazamiento={0} />);
    expect(html).toContain('<h3>Prenda de prueba · M</h3>');
    expect(html).not.toContain('Renovación automática');
  });
});

// ── Panel ────────────────────────────────────────────────────────────────────────────────────

const ARTICULO: ArticuloPanel = { id: 3, nombre: 'Artículo de prueba', foto: FOTO, descripcion: '', modalidad: 'gratis', precio_centimos: 0, variantes: [], orden: 0, se_ofrece: true, pedidos: 0, version: 1 };
const CON_PEDIDOS: ArticuloPanel = { ...ARTICULO, id: 4, nombre: 'Prenda de prueba', modalidad: 'de_pago', precio_centimos: 2550, variantes: ['S', 'M'], pedidos: 3, se_ofrece: false, version: 2 };
const unidad = (cambios: Partial<UnidadFila> = {}): UnidadFila => ({ articulo_id: 4, articulo: 'Prenda de prueba', variante: 'M', unidades: 3, corte: null, ajustes: null, por_estado: { reservado: 2, en_produccion: 1, disponible: 0, entregado: 0 }, ...cambios });
const ABIERTA: CampanaPanel = {
  id: 1,
  titulo: 'Campaña de prueba',
  situacion: 'abierta',
  situacion_texto: 'Abierta',
  inicio: '2027-03-01T08:00:00.000Z',
  fin: '2027-03-31T21:59:00.000Z',
  unidades: 4,
  articulos: [ARTICULO, CON_PEDIDOS],
  descripcion: 'Descripción de prueba',
  recogida: 'Local de prueba.',
  recogida_fechas: 'Fechas de prueba.',
  condiciones: 'Condiciones de prueba',
  fabricacion: true,
  version: 6,
  tabla_unidades: [unidad(), unidad({ articulo_id: 3, articulo: 'Artículo de prueba', variante: null, unidades: 1, por_estado: { reservado: 1, en_produccion: 0, disponible: 0, entregado: 0 } })],
  pendientes_pago: 0,
  cobros_en_revision: 0,
  falta: [],
  pagos_disponibles: true,
  cerrada_en: null,
  cerrada_por: null,
};
const BORRADOR: CampanaPanel = { ...ABIERTA, situacion: 'borrador', situacion_texto: 'Borrador', unidades: 0, tabla_unidades: [] };
const CERRADA: CampanaPanel = { ...ABIERTA, situacion: 'cerrada', situacion_texto: 'Cerrada', cerrada_en: '2027-04-01T08:00:00.000Z', cerrada_por: 'prueba', tabla_unidades: [unidad({ corte: 4, ajustes: -1 }), unidad({ variante: 'S', corte: 1, ajustes: 2 }), unidad({ variante: null, corte: 1, ajustes: 0 })] };

describe('Panel: direcciones (R20)', () => {
  it('campañas y pedidos abren su pantalla; con segmentos de más, no existen', () => {
    const ver = (ruta: string) => pintar(<AreaAdmin path={`/admin/area-penasagra/${ruta}`} previewOnly={false} areaActiva onSinSesion={nada} />);
    expect(ver('campanas')).toContain('Cargando campañas…');
    expect(ver('campanas/nueva')).toContain('Campaña nueva');
    expect(ver('campanas/1')).toContain('Cargando la campaña…');
    expect(ver('pedidos')).toContain('Cargando pedidos…');
    expect(ver('pedidos/21')).toContain('Cargando el pedido…');
    for (const mala of ['campanas/1/editar', 'pedidos/21/anular']) expect(ver(mala)).toContain('Esta sección no existe.');
  });

  it('la vista de demostración no consulta nada', () => {
    const red = vi.fn();
    vi.stubGlobal('fetch', red);
    for (const s of ['campanas', 'pedidos']) expect(pintar(<AreaAdmin path={`/admin/area-penasagra/${s}`} previewOnly areaActiva onSinSesion={nada} />)).toContain('Vista de diseño');
    expect(red).not.toHaveBeenCalled();
  });

  it('los filtros van y vuelven por la dirección; lo desconocido se descarta', () => {
    const pedidos = { q: 'ana', campana: '1', articulo: '4', estado: 'por_entregar', cuenta: '7', desplazamiento: 25 };
    expect(filtrosPedidosDeUrl(new URL(urlDePedidos(pedidos), 'http://x').search)).toEqual(pedidos);
    expect(filtrosPedidosDeUrl('?estado=raro&campana=abc&cuenta=0&desplazamiento=-2&articulo=4')).toEqual(SIN_FILTROS_PEDIDOS);
    expect(hayFiltrosPedidos({ ...SIN_FILTROS_PEDIDOS, desplazamiento: 25 })).toBe(false);
    expect(hayFiltrosPedidos({ ...SIN_FILTROS_PEDIDOS, cuenta: '7' })).toBe(true);
    const campanas = { estado: 'abierta', desplazamiento: 25 };
    expect(filtrosCampanasDeUrl(new URL(urlDeCampanas(campanas), 'http://x').search)).toEqual(campanas);
    expect(filtrosCampanasDeUrl('?estado=rara').estado).toBe('');
  });
});

describe('Panel: campañas y artículos (US1)', () => {
  it('el listado y el vacío', () => {
    const html = pintar(<TablaCampanas filas={[{ id: 1, titulo: 'Campaña de prueba', situacion: 'borrador', situacion_texto: 'Borrador', inicio: null, fin: null, articulos: 2, unidades: 0 }]} />);
    expect(html).toContain('href="/admin/area-penasagra/campanas/1"');
    expect(html).toContain('Sin fijar');
    expect(html).toContain('<span class="status-pill draft">Borrador</span>');
    expect(pintar(<SinCampanas f={{ estado: '', desplazamiento: 0 }} />)).toContain('Todavía no hay ninguna campaña.');
    expect(pintar(<SinCampanas f={{ estado: 'abierta', desplazamiento: 0 }} />)).toContain('No hay campañas en esa situación.');
  });

  it('un borrador solo necesita título; abierta, todo', () => {
    const d: DatosCampana = { ...CAMPANA_VACIA, titulo: 'Campaña de prueba' };
    expect(validarCampana(d, false)).toEqual({});
    expect(Object.keys(validarCampana(d, true)).sort()).toEqual(['condiciones', 'descripcion', 'fin', 'inicio', 'recogida', 'recogida_fechas']);
    expect(validarCampana({ ...d, titulo: 'ab' }, false)).toHaveProperty('titulo');
    expect(validarCampana({ ...d, inicio: '2027-03-02T10:00', fin: '2027-03-02T10:00' }, false)).toEqual({ fin: 'El fin del plazo tiene que ser posterior al inicio.' });
    for (const c of ['titulo', 'descripcion', 'recogida', 'recogida_fechas', 'condiciones'] as const) {
      expect(validarCampana({ ...d, [c]: 'x'.repeat(LIMITES[c]) }, false)).toEqual({});
      expect(validarCampana({ ...d, [c]: 'x'.repeat(LIMITES[c] + 1) }, false)).toHaveProperty(c);
    }
  });

  it('guardar envía solo lo que cambia y la versión leída', async () => {
    const enviado = conRed(200, ABIERTA);
    const cambios = cambiosDeCampana(ABIERTA, cuerpoCampana({ ...datosDeCampana(ABIERTA), recogida: ' Otro local ' }));
    expect(cambios).toEqual({ recogida: 'Otro local' });
    await editarCampana(ABIERTA, cambios);
    expect(enviado()).toEqual({ url: '/api/admin/area/campanas/1', metodo: 'PATCH', cuerpo: { recogida: 'Otro local', version: 6 } });
    expect(cambiosDeCampana(ABIERTA, cuerpoCampana(datosDeCampana(ABIERTA)))).toEqual({});
  });

  it('cerrada solo deja corregir la recogida', () => {
    const html = pintar(<FormularioCampana inicial={datosDeCampana(CERRADA)} nueva={false} cerrada completa onGuardar={nunca} />);
    expect(html).toContain('id="campana-recogida"');
    expect(html).toContain('id="campana-recogida_fechas"');
    for (const c of ['titulo', 'inicio', 'condiciones', 'fabricacion']) expect(html).not.toContain(`id="campana-${c}"`);
    expect(pintar(<FormularioCampana inicial={CAMPANA_VACIA} nueva onGuardar={nunca} />)).toContain('Guardar borrador');
  });

  it('los errores de la API caen en su campo', () => {
    expect(campoDeCampana('Revisa el campo «fechas de recogida».')).toBe('recogida_fechas');
    expect(campoDeCampana('Revisa el campo «fin del plazo».')).toBe('fin');
    expect(campoDeArticulo('Revisa el campo «precio».')).toBe('precio');
    expect(campoDeArticulo('Revisa el campo «nombre del artículo».')).toBe('nombre');
    expect(campoDeArticulo('Otra cosa.')).toBeNull();
  });

  const VALIDO: DatosArticulo = { ...ARTICULO_VACIO, nombre: 'Prenda de prueba', foto: FOTO, modalidad: 'de_pago', precio: '25,50', variantes: ' S \n\nM' };

  it('el artículo: modalidad explícita, precio con sus límites y variantes sin repetir', () => {
    expect(Object.keys(validarArticulo(ARTICULO_VACIO, true)).sort()).toEqual(['foto', 'modalidad', 'nombre']);
    expect(validarArticulo(VALIDO, true)).toEqual({});
    for (const precio of ['', '0', '0,49', '10000', '1.000,00', 'gratis']) expect(validarArticulo({ ...VALIDO, precio }, true)).toHaveProperty('precio');
    for (const precio of ['0,50', '9999,99', '25', '12.50']) expect(validarArticulo({ ...VALIDO, precio }, true)).toEqual({});
    expect(validarArticulo({ ...VALIDO, variantes: 'S\ns' }, true)).toEqual({ variantes: 'Hay una variante repetida.' });
    expect(validarArticulo({ ...VALIDO, variantes: 'x'.repeat(41) }, true)).toHaveProperty('variantes');
    expect(validarArticulo({ ...VALIDO, variantes: Array.from({ length: 31 }, (_, i) => `V${i}`).join('\n') }, true)).toHaveProperty('variantes');
    expect(validarArticulo({ ...VALIDO, orden: '' }, false)).toHaveProperty('orden');
    expect(leerVariantes(' Talla  S \n\n M ')).toEqual(['Talla S', 'M']);
  });

  it('el cuerpo: un regalo va a cero aunque se escribiera un precio', () => {
    expect(cuerpoArticulo(VALIDO)).toEqual({ nombre: 'Prenda de prueba', foto: FOTO, descripcion: '', modalidad: 'de_pago', precio_centimos: 2550, variantes: ['S', 'M'], orden: null, se_ofrece: true });
    expect(cuerpoArticulo({ ...VALIDO, modalidad: 'gratis' }).precio_centimos).toBe(0);
    expect(datosDeArticulo(CON_PEDIDOS)).toMatchObject({ precio: '25,50', variantes: 'S\nM', orden: '0', se_ofrece: false });
    expect(cuerpoArticulo(datosDeArticulo(CON_PEDIDOS)).precio_centimos).toBe(2550);
  });

  it('crear, editar y borrar un artículo', async () => {
    const enviado = conRed(200, ARTICULO);
    await guardarArticulo(1, null, cuerpoArticulo(VALIDO));
    expect(enviado()).toMatchObject({ url: '/api/admin/area/campanas/1/articulos', metodo: 'POST' });
    expect(enviado().cuerpo).not.toHaveProperty('version');
    await guardarArticulo(1, CON_PEDIDOS, cuerpoArticulo(VALIDO));
    expect(enviado()).toMatchObject({ url: '/api/admin/area/articulos/4', metodo: 'PATCH', cuerpo: { version: 2 } });
    const borrado = conRed(204, null);
    expect((await borrarArticulo(ARTICULO)).tipo).toBe('ok');
    expect(borrado()).toMatchObject({ url: '/api/admin/area/articulos/3?version=1', metodo: 'DELETE' });
  });

  it('con pedidos no se borra y avisa de que conservan lo suyo', () => {
    const html = pintar(<ArticulosDeCampana c={ABIERTA} />);
    expect(html).toContain('aria-label="Borrar «Artículo de prueba»"');
    expect(html).not.toContain('aria-label="Borrar «Prenda de prueba»"');
    expect(texto(html)).toContain('Pedidos, contando los anulados: 3 · No se ofrece');
    expect(pintar(<ArticulosDeCampana c={CERRADA} />)).not.toContain('<button');
    const editor = (a: ArticuloPanel | null) => pintar(<EditorArticulo articulo={a} onGuardar={nunca} onCerrar={nada} onSinSesion={nada} />);
    expect(editor(CON_PEDIDOS)).toContain('Los pedidos ya hechos conservan el nombre');
    expect(editor(CON_PEDIDOS)).toContain('value="25,50"');
    expect(editor(null)).toContain('Añadir el artículo');
    expect(editor(null)).not.toContain('id="articulo-precio"');
  });

  it('el borrador dice todo lo que falta y no ofrece abrirlo', () => {
    const falta = pintar(<EstadoCampanaPanel c={{ ...BORRADOR, falta: ['Las condiciones.', 'Un artículo que se ofrezca.'] }} />);
    expect(falta).toContain('<li>Las condiciones.</li><li>Un artículo que se ofrezca.</li>');
    expect(falta).not.toContain('Abrir la campaña');
    const lista = pintar(<EstadoCampanaPanel c={BORRADOR} />);
    expect(lista).toContain('Abrir la campaña');
    expect(lista).toContain('Borrar el borrador');
    expect(lista).not.toContain('Cerrar la campaña');
  });

  it('avisa si hay artículos de pago y los pagos no están disponibles', () => {
    const conPago = { ...ABIERTA, pagos_disponibles: false, articulos: [{ ...CON_PEDIDOS, se_ofrece: true }] };
    expect(pintar(<EstadoCampanaPanel c={conPago} />)).toContain('no se podrán comprar');
    expect(pintar(<EstadoCampanaPanel c={{ ...conPago, articulos: [ARTICULO] }} />)).not.toContain('no se podrán comprar');
  });
});

describe('Panel: unidades, cierre y encargo (US6)', () => {
  it('abierta: por artículo y variante, y los pagos sin terminar no cuentan', () => {
    const html = pintar(<UnidadesDeCampana c={{ ...ABIERTA, pendientes_pago: 2 }} />);
    expect(html).toContain('<strong>Prenda de prueba</strong></td><td>M</td><td><strong>3</strong></td><td>2</td><td>1</td><td>0</td><td>0</td>');
    expect(html).toContain('Hay 2 pagos sin terminar, que no cuentan.');
    expect(html).not.toContain('Encargadas');
    expect(html).toContain('href="/admin/area-penasagra/pedidos?campana=1"');
    expect(pintar(<UnidadesDeCampana c={{ ...ABIERTA, fabricacion: false }} />)).not.toContain('En producción');
  });

  it('cerrada: lo encargado y los cambios de después, con su signo', () => {
    const html = pintar(<UnidadesDeCampana c={CERRADA} />);
    expect(html).toContain('<th scope="col">Encargadas</th><th scope="col">Cambios</th>');
    expect(html).toContain('<td>4</td><td>−1</td>');
    expect(html).toContain('<td>1</td><td>+2</td>');
    expect(html).toContain('<td>1</td><td>—</td>');
  });

  it('cerrar avisa de que no se reabre y de los pagos a medias', () => {
    expect(textosDe(ABIERTA, { tipo: 'cerrar' }).textos).toHaveLength(1);
    const t = textosDe({ ...ABIERTA, pendientes_pago: 1 }, { tipo: 'cerrar' });
    expect(t.textos.join(' ')).toContain('No se puede volver a abrir.');
    expect(t.textos.join(' ')).toContain('Hay 1 pago sin terminar.');
  });

  it('con cobros por revisar no se puede cerrar: lleva a ellos', () => {
    const html = pintar(<ConfirmarCampana c={{ ...ABIERTA, cobros_en_revision: 1 }} conf={{ tipo: 'cerrar' }} enviando={false} />);
    expect(html).toContain('Hay cobros por revisar');
    expect(html).toContain('href="/admin/area-penasagra/pedidos?campana=1&amp;estado=en_revision"');
    expect(html).not.toContain('Cerrar la campaña');
    expect(pintar(<ConfirmarCampana c={ABIERTA} conf={{ tipo: 'cerrar' }} enviando={false} />)).toContain('Cerrar la campaña');
  });

  it('el encargo se descarga con la campaña cerrada', () => {
    expect(pintar(<EstadoCampanaPanel c={CERRADA} />)).toContain('Descargar el encargo');
    expect(pintar(<EstadoCampanaPanel c={ABIERTA} />)).not.toContain('Descargar el encargo');
  });

  it('cada confirmación dice lo que hará', () => {
    const casos: [Confirmacion, string][] = [
      [{ tipo: 'abrir' }, '¿Abrir la campaña?'],
      [{ tipo: 'borrar' }, '¿Borrar el borrador?'],
      [{ tipo: 'borrar_articulo', articulo: ARTICULO }, '¿Borrar «Artículo de prueba»?'],
      [{ tipo: 'avanzar', avance: { estado: 'en_produccion', articulo: null } }, '¿Marcar 3 pedidos como «En producción»?'],
      [{ tipo: 'avanzar', avance: { estado: 'disponible', articulo: 4 } }, '¿Marcar 3 pedidos como «Disponible para recogida»?'],
    ];
    for (const [conf, titulo] of casos) expect(textosDe(ABIERTA, conf).titulo).toBe(titulo);
    // El correo lleva la recogida: se enseña antes de enviarlo (P40).
    expect(textosDe(ABIERTA, casos[4][0]).textos).toContain('Local de prueba. Fechas de prueba.');
  });
});

describe('Panel: pedidos (US8 y US10)', () => {
  const DISPONIBLE: PasoSiguiente = { estado: 'disponible', texto: 'Disponible para recogida', exige_motivo: false };
  const DESHACER: PasoSiguiente = { estado: 'disponible', texto: 'Disponible para recogida', exige_motivo: true };
  const FILA: PedidoFila = {
    id: 21,
    persona: { cuenta_id: 7, nombre: 'Ana Prueba', numero_socio: 4, estado_cuenta: 'activa' },
    campana: 'Campaña de prueba',
    articulo: 'Prenda de prueba',
    variante: 'M',
    modalidad: 'de_pago',
    precio_centimos: 2550,
    estado: 'reservado',
    estado_texto: 'Reservado',
    creado_en: '2027-03-02T10:00:00.000Z',
    entregado_en: null,
    siguientes: [DISPONIBLE],
    version: 3,
  };
  const FICHA_PANEL: PedidoPanel = {
    ...FILA,
    campana_id: 1,
    condiciones: 'Condiciones de prueba',
    ajuste: null,
    confirmado_en: '2027-03-02T10:01:00.000Z',
    disponible_en: null,
    cancelado_en: null,
    anulable: false,
    admisible: false,
    pago: { id: 9, estado_texto: 'Pagado', importe_centimos: 2550, reembolsado_centimos: 0 },
    historial: [],
  };
  const acciones = (cambios: Partial<PedidoPanel>) => pintar(<AccionesPedido p={{ ...FICHA_PANEL, ...cambios }} />);

  it('avanzar en bloque cuenta lo que cambiaría', () => {
    expect(afectados(ABIERTA, { estado: 'en_produccion', articulo: null })).toBe(3);
    expect(afectados(ABIERTA, { estado: 'disponible', articulo: null })).toBe(4);
    expect(afectados(ABIERTA, { estado: 'disponible', articulo: 4 })).toBe(3);
    expect(pintar(<AvanzarPedidos c={ABIERTA} />)).toContain('Cambiarán 3 pedidos.');
    const sinFabricar = pintar(<AvanzarPedidos c={{ ...ABIERTA, fabricacion: false }} />);
    expect(sinFabricar).not.toContain('id="avanzar-estado"');
    expect(sinFabricar).toContain('Marcar como «Disponible para recogida»');
    const nadaQueHacer = pintar(<AvanzarPedidos c={{ ...ABIERTA, tabla_unidades: [unidad({ por_estado: { reservado: 0, en_produccion: 0, disponible: 0, entregado: 3 } })] }} />);
    expect(nadaQueHacer).toContain('Ningún pedido está pendiente de ese paso.');
    expect(nadaQueHacer).toContain('disabled=""');
  });

  it('cada fila ofrece su siguiente paso; deshacer una entrega, no', () => {
    const html = pintar(<TablaPedidos filas={[FILA]} />);
    expect(html).toContain('aria-label="Marcar el pedido n.º 21 de Ana Prueba como «Disponible para recogida»"');
    expect(html).toContain('Socio n.º 0004');
    expect(html).toContain('href="/admin/area-penasagra/pedidos/21"');
    expect(pintar(<TablaPedidos filas={[{ ...FILA, estado: 'entregado', estado_texto: 'Entregado', siguientes: [DESHACER] }]} />)).not.toContain('<button');
    expect(pintar(<TablaPedidos filas={[{ ...FILA, persona: null }]} />)).toContain('Cuenta dada de baja');
  });

  it('los filtros: el artículo aparece con su campaña', () => {
    const ver = (f: Partial<typeof SIN_FILTROS_PEDIDOS>) => pintar(<FiltrosListaPedidos filtros={{ ...SIN_FILTROS_PEDIDOS, ...f }} campanas={[['1', 'Campaña de prueba']]} onCambiar={nada} onSinSesion={nada} />);
    expect(ver({})).not.toContain('Artículo<select');
    const conCampana = ver({ campana: '1', articulo: '4' });
    expect(conCampana).toContain('<option value="1" selected="">Campaña de prueba</option>');
    // Mientras llegan los artículos, el elegido no se pierde.
    expect(texto(conCampana)).toContain('Artículo Todos N.º 4');
    expect(pintar(<SinPedidos filtrando />)).toContain('No hay pedidos que coincidan.');
    expect(pintar(<SinPedidos filtrando={false} />)).toContain('Todavía no hay pedidos.');
  });

  it('la ficha: de quién, qué, cuándo y su pago', () => {
    const html = pintar(<DatosPedido p={FICHA_PANEL} />);
    expect(html).toContain('<a href="/admin/area-penasagra/cuentas/7">Ana Prueba</a>');
    expect(html).toContain('<a href="/admin/area-penasagra/campanas/1">Campaña de prueba</a>');
    expect(html).toContain('<dt>Variante</dt><dd>M</dd>');
    for (const rotulo of ['Disponible desde el', 'Entregado el', 'Anulado el', 'Respecto al encargo']) expect(html).not.toContain(rotulo);
    expect(pintar(<DatosPedido p={{ ...FICHA_PANEL, estado: 'cancelado', cancelado_en: '2027-04-02T10:00:00.000Z', ajuste: 'Anulado tras el corte' }} />)).toContain('<dd>Anulado tras el corte</dd>');
    expect(pintar(<DatosPedido p={{ ...FICHA_PANEL, estado: 'expirado', cancelado_en: '2027-04-02T10:00:00.000Z' }} />)).toContain('<dt>Caducado el</dt>');
    expect(pintar(<DatosPedido p={{ ...FICHA_PANEL, persona: { ...FILA.persona!, estado_cuenta: 'baja' } }} />)).not.toContain('/cuentas/7');
    expect(pintar(<PagoDelPedido p={FICHA_PANEL} />)).toContain('href="/admin/area-penasagra/pagos/9"');
    expect(texto(pintar(<PagoDelPedido p={{ ...FICHA_PANEL, pago: { ...FICHA_PANEL.pago!, reembolsado_centimos: 500 } }} />))).toContain(`Devuelto: ${plano(euros(500))}`);
    expect(pintar(<PagoDelPedido p={{ ...FICHA_PANEL, pago: null }} />)).toBe('');
  });

  it('solo ofrece lo que el servidor admite', () => {
    const pagado = acciones({});
    expect(pagado).toContain('Marcar como «Disponible para recogida»');
    expect(pagado).toContain('devuelve el importe completo en Stripe');
    expect(pagado).not.toContain('Anular el pedido');
    expect(acciones({ modalidad: 'gratis', anulable: true, pago: null })).toContain('Anular el pedido');
    const revision = acciones({ estado: 'en_revision', siguientes: [], admisible: true });
    expect(revision).toContain('Admitir el pedido');
    expect(revision).toContain('Está cobrado, pero no confirmado.');
    const entregado = acciones({ estado: 'entregado', siguientes: [DESHACER] });
    expect(entregado).toContain('Deshacer la entrega');
    expect(entregado).not.toContain('devuelve el importe completo');
    expect(acciones({ estado: 'cancelado', siguientes: [] })).toContain('Este pedido ya no admite cambios.');
    expect(acciones({ estado: 'pendiente_pago', siguientes: [] })).toContain('Espera a que Stripe confirme el cobro.');
  });

  it('peticiones: el paso, su motivo y la versión', async () => {
    const enviado = conRed(200, FICHA_PANEL);
    await darPaso(FILA, 'disponible');
    expect(enviado()).toEqual({ url: '/api/admin/area/pedidos/21', metodo: 'PATCH', cuerpo: { estado: 'disponible', version: 3 } });
    await darPaso(FILA, 'disponible', ' Error al marcar ');
    expect(enviado().cuerpo.motivo).toBe('Error al marcar');
    await resolverPedido(FILA, 'admitir', ' Queda una ');
    expect(enviado()).toEqual({ url: '/api/admin/area/pedidos/21/admitir', metodo: 'POST', cuerpo: { motivo: 'Queda una', version: 3 } });
  });

  it('las ventas van aparte de las cuotas', () => {
    const filtro = { finalidad: 'pedido_articulo', estado: 'cobrado' };
    const html = pintar(<ArticulosDelPeriodo periodo={{ desde: '2027-03-01', hasta: '2027-03-31' }} a={{ cobrados: { total: 2, importe_centimos: 5100, filtro, listado: 'pagos' }, reembolsado_centimos: 2550, neto_centimos: 2550, pendientes: { total: 1, filtro: { finalidad: 'pedido_articulo', estado: 'abierto' }, listado: 'pagos' } }} />);
    expect(html).toContain('No se suman a las cuotas.');
    expect(html).toContain('href="/admin/area-penasagra/pagos?finalidad=pedido_articulo&amp;estado=cobrado"');
    expect(texto(html)).toContain(plano(euros(5100)));
    expect(filtrosPagosDeUrl('?finalidad=pedido_articulo').finalidad).toBe('pedido_articulo');
    expect(urlDePagos({ ...SIN_FILTROS_PAGOS, finalidad: 'pedido_articulo' })).toBe('/admin/area-penasagra/pagos?finalidad=pedido_articulo');
  });

  it('la ficha del pago enlaza el pedido, sin modalidad ni anualidad', () => {
    const p = { id: 9, persona: FILA.persona, plan: null, finalidad: 'pedido_articulo', concepto: 'Prenda de prueba · M', renovacion: null, importe_centimos: 2550, cobrado_centimos: 2550, moneda: 'EUR', reembolsado_centimos: 0, estado: 'pagado', estado_texto: 'Pagado', creado_en: '2027-03-02T10:00:00Z', pagado_en: '2027-03-02T10:01:00Z', incidencia_abierta: false, en_revision: false, modo_real: false, stripe: { checkout: 'cs_1', payment_intent: 'pi_1', precio: null, checkout_expira_en: null, factura: null, suscripcion: null }, disputa: null, anualidad: null, pedido: { id: 21, estado_texto: 'Reservado' }, avisos: [], incidencias: [], url_recibo: null, motivo_fallo: null } as unknown as PagoFicha;
    const html = pintar(<VistaFichaPago p={p} />);
    expect(html).toContain('href="/admin/area-penasagra/pedidos/21"');
    expect(html).not.toContain('<dt>Modalidad</dt>');
    expect(html).not.toContain('<dt>Renovación</dt>');
    expect(html).not.toMatch(/anualidad/i);
    expect(pintar(<PedidoDelPago pedido={{ id: 21, estado_texto: 'Reservado' }} />)).toContain('Ver el pedido n.º 21');
  });

  it('desde la ficha del socio se llega a sus pedidos', () => {
    const s = { cuenta_id: 7, correo: 'a@example.com', telefono: '', estado_cuenta: 'activa', invitacion_pendiente: false, verificada: true, alta: '2027-01-01T10:00:00Z', plan: { codigo: 'base', nombre: 'Base' }, renovacion: 'manual', origen_alta: 'manual', carnet_emitido_en: null } as unknown as SocioFicha;
    expect(pintar(<DatosSocio s={s} />)).toContain('href="/admin/area-penasagra/pedidos?cuenta=7"');
  });

  it('la auditoría nombra cada acción y enlaza a qué se refiere', () => {
    const NOMBRES = ['campana.creada', 'campana.editada', 'campana.abierta', 'campana.cerrada', 'campana.exportada', 'campana.borrada', 'articulo.creado', 'articulo.editado', 'articulo.borrado', 'pedido.solicitado', 'pedido.confirmado', 'pedido.anulado', 'pedido.expirado', 'pedido.estado', 'pedido.admitido'];
    for (const a of NOMBRES) expect(nombreAccion(a)).not.toBe(a);
    const fila = (id: number, entidad: string, entidad_id: number, datos: Record<string, unknown> = {}) => ({ id, creado_en: '2027-03-02T10:00:00Z', accion: 'pedido.estado', actor: null, origen: 'panel', motivo: null, entidad, entidad_id, datos }) as unknown as RegistroAuditoria;
    const html = pintar(<TablaAuditoria conEntidad etiqueta="Prueba" filas={[fila(1, 'campana', 1), fila(2, 'articulo', 4, { campana_id: 1 }), fila(3, 'articulo', 5), fila(4, 'pedido', 21)]} />);
    expect(html).toContain('<a href="/admin/area-penasagra/campanas/1">Campaña 1</a>');
    expect(html).toContain('<a href="/admin/area-penasagra/campanas/1">Artículo 4</a>');
    expect(html).toContain('<a href="/admin/area-penasagra/pedidos/21">Pedido n.º 21</a>');
    expect(html).toContain('Artículo 5');
  });
});

describe('Precios', () => {
  it('«Gratis» o el importe final', () => {
    expect(textoPrecio(REGALO)).toBe('Gratis');
    expect(textoPrecio(DE_PAGO)).toBe(euros(2550));
  });
});
