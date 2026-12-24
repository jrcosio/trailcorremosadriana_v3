// Feature 022 · Artículos exclusivos: recorridos a través de Caddy (specs/022-articulos-exclusivos/quickstart.md).
// Uso (desde frontend/, con el Compose de desarrollo en marcha y la migración 0020 aplicada):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-articulos.mjs [url-base]
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-articulos.mjs --stripe [url-base]
//   Con CAPTURAS=<carpeta> guarda además cada vista a 360 y 1440 px, para revisarlas a ojo.
//
// Todo es local y ficticio: cinco cuentas inventadas, sus campañas y una foto de relleno. Comprueba los
// quince puntos del quickstart y, además, el error con «Reintentar», la sesión caducada y el área
// apagada. Mide SC-001 y SC-002. Recrea `api` con credenciales ficticias de Stripe para los pagos: los
// avisos los firma el script y las páginas de Stripe se simulan aquí. Nunca se cobra nada.
//
// Con `--stripe`, contra Stripe en modo de pruebas (`.env.stripe-pruebas`, docs/desarrollo.md): una
// compra con la tarjeta 4242, su devolución total, que anula el pedido, y un cierre que cancela una
// página de pago abierta. Si la API no está en modo de pruebas, no sigue.
//
// Deja los datos como estaban: cuentas, campañas, pedidos, pagos, archivos (también en el disco),
// auditoría, correos y sesiones.
import AxeBuilder from '@axe-core/playwright';
import { execFile, execFileSync, spawn } from 'node:child_process';
import { createHmac } from 'node:crypto';
import { existsSync, mkdirSync, statSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { delimiter, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';
import { ANCHOS, abrirModulos, fallo, limpiezaDeSubidas, navegador, ok } from './comun.mjs';

const argumentos = process.argv.slice(2);
const STRIPE = argumentos.includes('--stripe');
const base = argumentos.find((a) => !a.startsWith('--')) ?? 'http://localhost:8080';
const origen = new URL(base).origin;
const MAILPIT = process.env.MAILPIT_URL ?? 'http://127.0.0.1:8025';
const raiz = fileURLToPath(new URL('../..', import.meta.url));
const sufijo = Date.now().toString(36);
const PASSWORD = 'una frase de prueba larga';
const ETIQUETAS_AXE = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const ADMIN = process.env.ADMIN_USUARIO ?? '';
const CAPTURAS = process.env.CAPTURAS ?? '';
if (CAPTURAS) mkdirSync(CAPTURAS, { recursive: true });
const comienzo = Date.now();

const PANEL = '/admin/area-penasagra';
const AREA = '/area-penasagra';
const CATALOGO = `${AREA}/articulos-exclusivos`;
const PEDIDOS = `${AREA}/pedidos`;
const API = '/api/area';
const API_PANEL = '/api/admin/area';
const APELLIDOS = 'Prueba Peñasagra';
const CAMPANA = `Campaña ficticia ${sufijo}`;
const REGALO = `Pulsera ficticia ${sufijo}`;
const PRENDA = `Sudadera ficticia ${sufijo}`;
// Credenciales ficticias: solo tienen el prefijo de las de Stripe, que las rechaza.
const FICTICIAS = { PAGOS_ACTIVOS: 'si', STRIPE_SECRET_KEY: 'sk_test_verificacion', STRIPE_WEBHOOK_SECRET: 'whsec_verificacion' };

const correoDe = (n) => `${n.toLowerCase()}-${sufijo}@example.test`;
const literal = (texto) => `'${String(texto).replaceAll("'", "''")}'`;
const patronCorreo = literal(`%-${sufijo}@example.test`);
/** Hora peninsular dentro de esos días, como la escribe un campo de fecha y hora. */
const enDias = (dias) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid', dateStyle: 'short', timeStyle: 'short' }).format(Date.now() + dias * 86400000).replace(' ', 'T');

/** Una foto de relleno: un cuadrado verde. */
const FOTO = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAACgAAAAoCAIAAAADnC86AAAAMUlEQVR42u3NQQkAAAgEsGtkFQvYv4YlBD+D/ZeafhGxWCwWi8VisVgsFovFYrH4zgJKYF9M0BWvqQAAAABJRU5ErkJggg==', 'base64');

// ── Docker ───────────────────────────────────────────────────────────────────────────────────

const docker = (args, env = process.env) => execFileSync('docker', args, { cwd: raiz, env, stdio: ['ignore', 'pipe', 'pipe'] }).toString().trim();
const psql = (sql) => docker(['compose', 'exec', '-T', 'db', 'psql', '-U', 'trail', '-At', '-v', 'ON_ERROR_STOP=1', '-c', sql]);
const lista = (sql) => psql(sql).split('\n').filter(Boolean);
const numero = (sql) => Number(psql(sql).split('\n')[0]);
const enApi = (orden, ...args) => docker(['compose', 'exec', '-T', 'api', 'python', '-c', orden, ...args]);

// Los archivos de Compose con los que se arrancó `web`: `api` se recrea con los mismos.
const archivosCompose = docker(['inspect', '--format', '{{index .Config.Labels "com.docker.compose.project.config_files"}}', docker(['compose', 'ps', '-q', 'web'])])
  .split(',')
  .join(delimiter);
let apiCambiada = false;
async function recrearApi(variables = {}) {
  apiCambiada = Object.keys(variables).length > 0;
  docker(['compose', 'up', '-d', '--no-deps', 'api'], { ...process.env, COMPOSE_FILE: archivosCompose, ...variables });
  for (let i = 0; i < 240; i++) {
    if ((await fetch(`${base}/api/ready`).catch(() => null))?.ok) return;
    await new Promise((r) => setTimeout(r, 250));
  }
  throw Error('la API no vuelve a estar disponible');
}

// ── Estado previo y limpieza ─────────────────────────────────────────────────────────────────

abrirModulos('articulos'); // 025: al instalar nace cerrado
const TABLAS = ['cuentas', 'socios', 'anualidades', 'carnets', 'campanas', 'articulos', 'pedidos', 'pagos', 'incidencias_pago', 'eventos_stripe', 'archivos', 'auditoria', 'correos', 'avisos', 'sesiones', 'sesiones_cuenta', 'tokens_cuenta'];
const RECUENTO = `SELECT concat_ws(' ', ${TABLAS.map((t) => `(SELECT count(*) FROM ${t})`).join(', ')}, (SELECT valor FROM contadores WHERE nombre = 'socios'))`;
const DISCO = "import pathlib; r = pathlib.Path('/data/media'); print(*sorted(str(p.relative_to(r)) for p in r.rglob('*') if p.is_file()), sep='\\n')";
const recuentoPrevio = psql(RECUENTO);
const discoPrevio = enApi(DISCO);
const clavesPrevias = new Set(lista('SELECT clave FROM limites_login'));
const [auditoriaPrevia, sesionPrevia, contadorPrevio, campanasPrevias] = psql("SELECT (SELECT coalesce(max(id), 0) FROM auditoria), (SELECT coalesce(max(id), 0) FROM sesiones), (SELECT valor FROM contadores WHERE nombre = 'socios'), (SELECT count(*) FROM campanas)").split('|').map(Number);
const NUESTRO_ADMIN = `(SELECT id FROM administradores WHERE usuario = ${literal(ADMIN)})`;

function borrarLimites() {
  const nuevas = lista('SELECT clave FROM limites_login').filter((c) => !clavesPrevias.has(c));
  if (nuevas.length) psql(`DELETE FROM limites_login WHERE clave IN (${nuevas.map(literal).join(',')})`);
  return nuevas.length;
}

const DE = (tabla) => `(SELECT id FROM ${tabla})`;
const DE_TEXTO = (tabla) => `(SELECT id::text FROM ${tabla})`;
function limpiar() {
  psql(
    [
      'BEGIN',
      `CREATE TEMP TABLE c022 AS SELECT id FROM cuentas WHERE correo LIKE ${patronCorreo}`,
      `CREATE TEMP TABLE k022 AS SELECT id FROM campanas WHERE titulo LIKE ${literal(`%${sufijo}%`)}`,
      'CREATE TEMP TABLE s022 AS SELECT id FROM socios WHERE cuenta_id IN (SELECT id FROM c022)',
      'CREATE TEMP TABLE p022 AS SELECT id FROM pagos WHERE cuenta_id IN (SELECT id FROM c022)',
      'CREATE TEMP TABLE d022 AS SELECT id FROM pedidos WHERE cuenta_id IN (SELECT id FROM c022)',
      'CREATE TEMP TABLE i022 AS SELECT id FROM incidencias_pago WHERE pago_id IN (SELECT id FROM p022) OR cuenta_id IN (SELECT id FROM c022)',
      `DELETE FROM auditoria WHERE id > ${auditoriaPrevia} AND ((actor_tipo = 'administrador' AND actor_id = ${NUESTRO_ADMIN}) OR (actor_tipo = 'cuenta' AND actor_id IN ${DE('c022')}) OR (entidad = 'pedido' AND entidad_id IN ${DE_TEXTO('d022')}) OR (entidad = 'pago' AND entidad_id IN ${DE_TEXTO('p022')}) OR (entidad = 'incidencia' AND entidad_id IN ${DE_TEXTO('i022')}) OR (entidad = 'cuenta' AND entidad_id IN ${DE_TEXTO('c022')}) OR (entidad = 'socio' AND entidad_id IN ${DE_TEXTO('s022')}))`,
      `DELETE FROM incidencias_pago WHERE id IN ${DE('i022')}`,
      `DELETE FROM eventos_stripe WHERE pago_id IN ${DE('p022')} OR stripe_event_id LIKE ${literal(`%${sufijo}%`)}`,
      `DELETE FROM pedidos WHERE id IN ${DE('d022')}`,
      `DELETE FROM campanas WHERE id IN ${DE('k022')}`,
      `DELETE FROM avisos WHERE cuenta_id IN ${DE('c022')}`,
      `DELETE FROM carnets WHERE socio_id IN ${DE('s022')}`,
      `DELETE FROM anualidades WHERE socio_id IN ${DE('s022')}`,
      `DELETE FROM pagos WHERE id IN ${DE('p022')}`,
      `DELETE FROM socios WHERE id IN ${DE('s022')}`,
      `DELETE FROM correos WHERE cuenta_id IN ${DE('c022')} OR destinatario LIKE ${patronCorreo}`,
      `DELETE FROM sesiones_cuenta WHERE cuenta_id IN ${DE('c022')}`,
      `DELETE FROM tokens_cuenta WHERE cuenta_id IN ${DE('c022')}`,
      `DELETE FROM cuentas WHERE id IN ${DE('c022')}`,
      `DELETE FROM sesiones WHERE id > ${sesionPrevia} AND administrador_id = ${NUESTRO_ADMIN}`,
      `UPDATE contadores SET valor = ${contadorPrevio} WHERE nombre = 'socios'`,
      'COMMIT',
    ].join('; '),
  );
  return borrarLimites();
}
const limpiarMailpit = () => fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(sufijo)}`, { method: 'DELETE' }).catch(() => null);

// ── Navegador ────────────────────────────────────────────────────────────────────────────────

const browser = await navegador();
const externas = new Set();
const erroresJs = [];

async function nuevoContexto(ancho = 1440) {
  const ctx = await browser.newContext({ viewport: { width: ancho, height: 900 }, acceptDownloads: true });
  ctx.on('request', (r) => {
    const u = new URL(r.url());
    if (u.origin !== origen && !['data:', 'blob:'].includes(u.protocol) && u.origin !== 'https://checkout.stripe.com') externas.add(u.origin);
  });
  // Los errores de la página de Stripe no son nuestros.
  ctx.on('page', (pg) => pg.on('pageerror', (e) => pg.url().startsWith(origen) && erroresJs.push(e.message)));
  return ctx;
}

async function contextoPanel() {
  const ctx = await nuevoContexto();
  const r = await ctx.request.post(`${base}/api/login`, { headers: { Origin: origen }, data: { username: ADMIN, password: process.env.ADMIN_PASSWORD } });
  if (r.status() !== 200) throw Error(`el panel no deja entrar (${r.status()})`);
  return ctx;
}

async function contextoArea(cuenta, ancho) {
  const ctx = await nuevoContexto(ancho);
  const r = await ctx.request.post(`${base}/api/area/sesion`, { headers: { Origin: origen }, data: { correo: cuenta.correo, password: PASSWORD } });
  if (r.status() !== 200) throw Error(`${cuenta.nombre} no puede entrar (${r.status()})`);
  return ctx;
}

async function ir(pg, ruta, selector) {
  await pg.goto(`${base}${ruta}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector(selector, { timeout: 15000 });
  return pg;
}
const abrir = async (ctx, ruta, selector) => ir(await ctx.newPage(), ruta, selector);

const limpio = (t) => (t ?? '').replace(/\s+/g, ' ').trim();
const textoDe = async (pg, selector) => limpio(await pg.textContent(selector, { timeout: 15000 }));
const boton = (pg, nombre) => pg.locator(`button:has-text("${nombre}")`);
/** El foco se mueve en el fotograma siguiente al del error. */
const espera = (pg, id) => pg.waitForFunction((x) => document.activeElement?.id === x, id, { timeout: 2000 }).then(
  () => true,
  () => false,
);

const accesibilidad = [];
let vistas = 0;
/** 16: axe y desbordamiento de lo que se ve en ese momento, a los cuatro anchos. */
async function revisar(pg, nombre) {
  const { width } = pg.viewportSize();
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    const { violations } = await new AxeBuilder({ page: pg }).withTags(ETIQUETAS_AXE).analyze();
    for (const v of violations) accesibilidad.push(`${ancho}px ${nombre}: ${v.id} (${v.nodes.map((n) => n.target.join(' ')).join(', ')})`);
    const anchoDoc = await pg.evaluate(() => document.documentElement.scrollWidth);
    if (anchoDoc > ancho) accesibilidad.push(`${ancho}px ${nombre}: desborda (${anchoDoc} px)`);
    if (CAPTURAS && (ancho === 360 || ancho === 1440)) await pg.screenshot({ path: join(CAPTURAS, `${nombre.replaceAll(/[^\p{L}\d]+/gu, '-')}-${ancho}.png`), fullPage: true });
    vistas += 1;
  }
  await pg.setViewportSize({ width, height: 900 });
}

function comprobador(nombre) {
  const mal = [];
  return {
    que: (condicion, detalle) => condicion || mal.push(detalle),
    fin: (mensaje) => (mal.length ? fallo(`${nombre}:\n  ${mal.join('\n  ')}`) : ok(`${nombre}: ${mensaje}`)),
  };
}

// ── Peticiones y siembra ─────────────────────────────────────────────────────────────────────

async function pedir(ctx, metodo, ruta, datos) {
  const galleta = ruta.startsWith('/api/admin') ? 'penasagra_csrf' : 'penasagra_socio_csrf';
  const csrf = (await ctx.cookies()).find((c) => c.name === galleta)?.value ?? '';
  const r = await ctx.request.fetch(`${base}${ruta}`, { method: metodo, headers: { Origin: origen, 'X-CSRF-Token': csrf }, data: datos });
  return { estado: r.status(), datos: await r.json().catch(() => ({})) };
}
async function exigir(ctx, metodo, ruta, datos) {
  const r = await pedir(ctx, metodo, ruta, datos);
  if (r.estado >= 300) throw Error(`${metodo} ${ruta}: ${r.estado} ${JSON.stringify(r.datos)}`);
  return r.datos;
}

async function crearCuenta(nombre) {
  const correo = correoDe(nombre);
  const registrar = () =>
    fetch(`${base}/api/area/cuentas`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origen }, body: JSON.stringify({ nombre, apellidos: APELLIDOS, correo, password: PASSWORD, acepta_condiciones: true }) });
  let r = await registrar();
  // El límite de registros por IP (10 por hora, feature 013) se libera si lo abrió esta pasada.
  if (r.status === 429 && borrarLimites()) r = await registrar();
  if (r.status !== 201) throw Error(`no se pudo crear ${correo}: ${r.status}`);
  return { id: numero(`UPDATE cuentas SET correo_verificado_en = now() WHERE correo = ${literal(correo)} RETURNING id`), correo, nombre };
}

/** Una cuota de cortesía desde el panel, como la registra la asociación. */
const hacerSocio = (panel, cuenta) => exigir(panel, 'POST', `${API_PANEL}/cuentas/${cuenta.id}/anualidades`, { plan: 'base', origen: 'cortesia', importe_centimos: 0, motivo: 'Verificación 022', inicio_previsto: null });

const contenidoPublico = async () => JSON.stringify((await (await fetch(`${base}/api/content`)).json()).data);
const idDe = (pg) => Number(new URL(pg.url()).pathname.split('/').pop());
const ficha = (id) => `${CATALOGO}/${id}`;
const enlace = (id) => `a[href="${ficha(id)}"]`;
const fichaCampana = (panel, id) => exigir(panel, 'GET', `${API_PANEL}/campanas/${id}`);
const solicitud = async (ctx, id, variante = null) => {
  const { datos: a } = await pedir(ctx, 'GET', `${API}/articulos/${id}`);
  return { articulo_id: id, variante, version: a.version ?? 1, condiciones_version: a.campana?.condiciones_version ?? 1, acepta_condiciones: true };
};
const pide = async (ctx, id, variante) => pedir(ctx, 'POST', `${API}/yo/pedidos`, await solicitud(ctx, id, variante));
const anualidadesDe = (cuenta) => psql(`SELECT count(*) || '|' || coalesce(max(fin)::text, '-') FROM anualidades WHERE socio_id IN (SELECT id FROM socios WHERE cuenta_id = ${cuenta.id})`);
const correosDe = (cuenta, plantilla) => numero(`SELECT count(*) FROM correos WHERE cuenta_id = ${cuenta.id} AND plantilla = ${literal(plantilla)}`);
const situacion = (pedido) => psql(`SELECT estado_economico || '|' || coalesce(estado_logistico, '-') || '|' || coalesce(en_corte::text, '-') FROM pedidos WHERE id = ${pedido}`);
const vivos = (cuenta, articulo) => numero(`SELECT count(*) FROM pedidos WHERE cuenta_id = ${cuenta.id} AND articulo_id = ${articulo} AND estado_economico IN ('pendiente_pago', 'confirmado')`);
async function hasta(condicion, segundos = 30) {
  const limite = Date.now() + segundos * 1000;
  do {
    if (await condicion()) return true;
    await new Promise((r) => setTimeout(r, 400));
  } while (Date.now() < limite);
  return false;
}

const PLAZO = { inicio: enDias(-1), fin: enDias(20) };
const datosCampana = (nombre, cambios = {}) => ({ titulo: `${nombre} ${sufijo}`, descripcion: 'Campaña inventada para la verificación.', ...PLAZO, recogida: 'Local inventado, en horario de prueba', recogida_fechas: 'Cuando se avise', condiciones: 'Condiciones inventadas para la verificación.', fabricacion: false, ...cambios });
let foto = '';
const datosArticulo = (nombre, cambios = {}) => ({ nombre: `${nombre} ${sufijo}`, foto, descripcion: '', modalidad: 'gratis', precio_centimos: 0, variantes: [], orden: null, se_ofrece: true, ...cambios });
/** Una campaña abierta con esos artículos, por la API del panel. */
async function campanaAbierta(panel, nombre, articulos, cambios) {
  const { id } = await exigir(panel, 'POST', `${API_PANEL}/campanas`, datosCampana(nombre, cambios));
  const ids = [];
  for (const a of articulos) ids.push((await exigir(panel, 'POST', `${API_PANEL}/campanas/${id}/articulos`, a)).id);
  await exigir(panel, 'POST', `${API_PANEL}/campanas/${id}/abrir`, { version: (await fichaCampana(panel, id)).version });
  return { id, articulos: ids };
}

// ── Stripe simulado: avisos firmados con el secreto ficticio ─────────────────────────────────

/** Una compra a medias, como la deja `POST /yo/pedidos` cuando Stripe abre su página. */
function sembrarCompra(cuenta, articulo, variante, estado = 'pendiente') {
  const marca = `${sufijo}_${cuenta.id}_${articulo}`;
  const cliente = `cus_test_${sufijo}_${cuenta.id}`;
  const sesion = `cs_test_${marca}`;
  psql(`UPDATE cuentas SET stripe_customer_id = ${literal(cliente)} WHERE id = ${cuenta.id}`);
  const pago = numero(`INSERT INTO pagos (cuenta_id, finalidad, importe_centimos, estado, modo_real, stripe_checkout_id, checkout_url, clave_idempotencia) SELECT ${cuenta.id}, 'pedido_articulo', precio_centimos, ${literal(estado)}, false, ${literal(sesion)}, ${literal(`https://checkout.stripe.com/c/pay/${sesion}`)}, ${literal(`pago-${marca}`)} FROM articulos WHERE id = ${articulo} RETURNING id`);
  const caducado = estado === 'expirado';
  const id = numero(`INSERT INTO pedidos (cuenta_id, articulo_id, articulo_nombre, variante, modalidad, precio_centimos, condiciones, estado_economico, cancelado_en, en_corte, pago_id) SELECT ${cuenta.id}, a.id, a.nombre, ${literal(variante)}, a.modalidad, a.precio_centimos, c.condiciones, ${literal(caducado ? 'expirado' : 'pendiente_pago')}, ${caducado ? 'now()' : 'NULL'}, CASE WHEN c.estado = 'cerrada' THEN false END, ${pago} FROM articulos a JOIN campanas c ON c.id = a.campana_id WHERE a.id = ${articulo} RETURNING id`);
  return { id, pago, sesion, cliente, cuenta: cuenta.id, importe: numero(`SELECT importe_centimos FROM pagos WHERE id = ${pago}`) };
}

async function cobrar(compra, importe = compra.importe) {
  const cuerpo = JSON.stringify({
    id: `evt_${sufijo}_${compra.pago}`,
    object: 'event',
    api_version: '2026-12-16.endive',
    created: Math.floor(Date.now() / 1000),
    livemode: false,
    type: 'checkout.session.completed',
    data: {
      object: {
        id: compra.sesion,
        object: 'checkout.session',
        mode: 'payment',
        status: 'complete',
        payment_status: 'paid',
        amount_total: importe,
        currency: 'eur',
        customer: compra.cliente,
        client_reference_id: String(compra.pago),
        metadata: { pago_id: String(compra.pago), cuenta_id: String(compra.cuenta), finalidad: 'pedido_articulo', pedido_id: String(compra.id) },
        livemode: false,
        payment_intent: `pi_test_${sufijo}_${compra.pago}`,
      },
    },
  });
  const t = Math.floor(Date.now() / 1000);
  const firma = `t=${t},v1=${createHmac('sha256', FICTICIAS.STRIPE_WEBHOOK_SECRET).update(`${t}.${cuerpo}`).digest('hex')}`;
  const r = await fetch(`${base}/api/stripe/webhook`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Stripe-Signature': firma }, body: cuerpo });
  if (r.status !== 200) throw Error(`el aviso de cobro responde ${r.status}`);
}

// ── Recorridos ───────────────────────────────────────────────────────────────────────────────

/** 1: sin campañas, y quien no tiene cuota. */
async function vacio(ana, nora) {
  const c = comprobador('1 sin campañas y sin cuota');
  await Promise.all([
    (async () => {
      const pg = await abrir(ana, AREA, `a[href="${CATALOGO}"]`);
      await pg.click(`a[href="${CATALOGO}"]`);
      await pg.waitForSelector('.area-pestanas a[aria-current="page"]:has-text("Catálogo")');
      if (!campanasPrevias) await pg.waitForSelector('text=Ahora no hay artículos que pedir');
      await revisar(pg, 'catálogo vacío');
      await pg.click(`.area-pestanas a[href="${PEDIDOS}"]`);
      await pg.waitForSelector('text=Aún no has pedido nada');
      await revisar(pg, 'mis pedidos vacío');
      await pg.close();
    })(),
    (async () => {
      const pg = await abrir(nora, CATALOGO, 'text=Los artículos exclusivos son para socios');
      await revisar(pg, 'catálogo sin cuota');
      c.que((await pg.locator(`main a[href="${AREA}/membresia"]`).count()) > 0, 'no enlaza con Mi membresía');
      await pg.click(`main a[href="${PEDIDOS}"]`);
      await pg.waitForSelector('text=Aún no has pedido nada');
      c.que((await pedir(nora, 'GET', `${API}/campanas`)).estado === 403, 'la API le enseña el catálogo');
      await pg.close();
    })(),
  ]);
  c.fin('el catálogo lo dice; sin cuota explica cómo verlo y lleva a Mis pedidos');
}

/** 2: la campaña y sus artículos, desde el panel. */
async function crea(panel) {
  const c = comprobador('2 crear la campaña en el panel');
  const pg = await abrir(panel, `${PANEL}/campanas`, `a[href="${PANEL}/campanas/nueva"]`);
  await revisar(pg, 'panel: campañas');
  await pg.click(`a[href="${PANEL}/campanas/nueva"]`);
  await pg.waitForSelector('#campana-titulo');
  await boton(pg, 'Guardar borrador').click();
  await pg.waitForSelector('#campana-titulo-error');
  c.que(await espera(pg, 'campana-titulo'), 'el foco no va al título que falta');
  await revisar(pg, 'panel: campaña nueva con error');
  await pg.fill('#campana-titulo', CAMPANA);
  await boton(pg, 'Guardar borrador').click();
  await pg.waitForSelector('.area-admin-falta');
  const id = idDe(pg);
  const falta = await pg.locator('.area-admin-falta li').allTextContents();
  c.que(falta.length === 7 && (await boton(pg, 'Abrir la campaña').count()) === 0, `no dice todo lo que falta: «${falta.join(', ')}»`);
  await revisar(pg, 'panel: borrador incompleto');

  await boton(pg, 'Añadir un artículo').click();
  c.que(await espera(pg, 'articulo-editor'), 'al abrir el artículo, el foco no va a su título');
  await boton(pg, 'Añadir el artículo').click();
  await pg.waitForSelector('#articulo-nombre-error');
  c.que(await espera(pg, 'articulo-nombre'), 'el foco no va al nombre que falta');
  await revisar(pg, 'panel: artículo con errores');
  await pg.fill('#articulo-nombre', PRENDA);
  await pg.setInputFiles('#articulo-foto', { name: 'foto.png', mimeType: 'image/png', buffer: FOTO });
  await pg.waitForSelector('.area-admin-imagen img.upload-preview');
  await pg.selectOption('#articulo-modalidad', 'de_pago');
  await pg.fill('#articulo-precio', '0,49');
  await pg.fill('#articulo-variantes', 'S\nM\nL');
  await boton(pg, 'Añadir el artículo').click();
  await pg.waitForSelector('#articulo-precio-error');
  c.que(await espera(pg, 'articulo-precio'), 'con 0,49 € el foco no va al precio');
  await pg.fill('#articulo-precio', '25,50');
  await boton(pg, 'Añadir el artículo').click();
  await pg.waitForSelector(`text=Artículo «${PRENDA}» guardado.`);
  foto = await pg.getAttribute('.area-admin-articulos img', 'src');
  const { articulos } = await fichaCampana(panel, id);
  c.que((await pedir(panel, 'POST', `${API_PANEL}/campanas/${id}/articulos`, datosArticulo('No', { modalidad: 'de_pago', precio_centimos: 49 }))).estado === 400, 'la API admite 0,49 €');
  const regalo = (await exigir(panel, 'POST', `${API_PANEL}/campanas/${id}/articulos`, { ...datosArticulo('x'), nombre: REGALO, descripcion: 'Una por persona.' })).id;

  // Abrir no puede dejar atrás lo escrito: hay que guardarlo antes.
  await pg.reload({ waitUntil: 'networkidle' });
  await pg.waitForSelector('#campana-descripcion');
  const d = datosCampana('x', { fabricacion: true });
  for (const campo of ['descripcion', 'inicio', 'fin', 'recogida', 'recogida_fechas', 'condiciones']) await pg.fill(`#campana-${campo}`, d[campo]);
  await pg.check('#campana-fabricacion');
  await boton(pg, 'Guardar los cambios').click();
  await pg.waitForSelector('text=Campaña guardada.');
  c.que((await pg.locator('.area-admin-falta').count()) === 0, 'completa, aún dice que falta algo');
  await revisar(pg, 'panel: borrador completo');
  c.fin(`le pide ${falta.length} cosas para abrirla, señala cada error y rechaza 0,49 €`);
  return { pg, id, prenda: articulos[0].id, regalo };
}

/** 3: qué se ve en borrador, programada y abierta. */
async function abre(panel, k, ana) {
  const c = comprobador('3 borrador, programada y abierta');
  const seVe = async (id) => (await pedir(ana, 'GET', `${API}/articulos/${id}`)).estado === 200;
  c.que(!(await seVe(k.regalo)), 'en borrador se ve');
  const futura = await campanaAbierta(panel, 'Programada', [datosArticulo('Gorra ficticia')], { inicio: enDias(5) });
  c.que(!(await seVe(futura.articulos[0])), 'programada se ve');
  const { pg } = k;
  await pg.fill('#campana-descripcion', 'Sin guardar');
  await boton(pg, 'Abrir la campaña').click();
  await pg.waitForSelector('text=Tienes cambios sin guardar');
  await pg.reload({ waitUntil: 'networkidle' });
  await boton(pg, 'Abrir la campaña').click();
  await pg.waitForSelector('[role="dialog"], dialog[open]');
  await revisar(pg, 'panel: confirmar apertura');
  await pg.locator('.area-dialogo-botones .button:not(.secondary)').click();
  await pg.waitForSelector('text=Campaña abierta.');
  await revisar(pg, 'panel: campaña abierta');
  const socia = await abrir(ana, CATALOGO, enlace(k.regalo));
  const texto = await textoDe(socia, 'main');
  c.que(texto.includes(CAMPANA) && texto.includes('Gratis') && /25,50\s€/.test(texto) && !texto.includes('Gorra ficticia'), `el catálogo no es el esperado: «${texto.slice(0, 200)}»`);
  await revisar(socia, 'catálogo');
  await socia.close();
  c.fin('solo se ve abierta y en plazo, con «Gratis» y el precio');
}

/** 4: un regalo desde un móvil, con los pagos desactivados. SC-001. */
async function regalo(k, ana, cuenta) {
  const c = comprobador('4 solicitar un regalo a 360 px');
  const antes = anualidadesDe(cuenta);
  const desde = Date.now();
  const pg = await ana.newPage();
  await pg.setViewportSize({ width: 360, height: 740 });
  await ir(pg, CATALOGO, enlace(k.regalo));
  await pg.click(enlace(k.regalo));
  await pg.waitForSelector('#pedido-acepta');
  await boton(pg, 'Solicitar gratis').click();
  await pg.waitForSelector('#pedido-acepta-error');
  c.que(await espera(pg, 'pedido-acepta'), 'sin aceptar, el foco no va a las condiciones');
  await pg.check('#pedido-acepta');
  await boton(pg, 'Solicitar gratis').click();
  await pg.waitForSelector('text=Tu pedido está reservado');
  const segundos = (Date.now() - desde) / 1000;
  c.que(await espera(pg, 'titulo-hecho'), 'al reservar, el foco no va a lo que ha pasado');
  await revisar(pg, 'regalo reservado');
  await pg.click(`main a[href="${PEDIDOS}"]`);
  await pg.waitForSelector('.area-pedido');
  c.que((await textoDe(pg, '.area-pedido')).includes('Local inventado'), 'Mis pedidos no dice dónde se recoge');
  c.que(correosDe(cuenta, 'pedido_confirmado') === 1, 'no hay un correo de confirmación');
  c.que(anualidadesDe(cuenta) === antes, 'el pedido cambia la cuota');
  c.que(segundos < 30, `tarda ${segundos} s`);
  await revisar(pg, 'mis pedidos con un regalo');
  await pg.close();
  c.fin(`reservado en ${segundos.toFixed(1)} s con un error de por medio (SC-001: 30 s), con su correo y la cuota igual`);
}

/** 5: una unidad por socio, también con dos pestañas (P42). */
async function unaUnidad(panel, k, bea, cuenta) {
  const c = comprobador('5 una unidad por socio');
  const [uno, dos] = await Promise.all([1, 2].map(() => abrir(bea, ficha(k.regalo), '#pedido-acepta')));
  for (const pg of [uno, dos]) await pg.check('#pedido-acepta');
  await Promise.all([uno, dos].map((pg) => boton(pg, 'Solicitar gratis').click()));
  await Promise.all([uno, dos].map((pg) => pg.waitForSelector('text=Tu pedido está reservado')));
  c.que(vivos(cuenta, k.regalo) === 1, `dos pestañas dejan ${vivos(cuenta, k.regalo)} pedidos`);
  c.que(correosDe(cuenta, 'pedido_confirmado') === 1, 'sale más de un correo');
  await dos.close();
  await ir(uno, ficha(k.regalo), 'text=Ya has pedido este artículo');
  c.que((await uno.locator('main form').count()) === 0, 'ofrece pedir otro');
  await revisar(uno, 'ficha de un artículo ya pedido');
  await uno.close();
  // Otra variante del mismo artículo también es otra unidad.
  const con = await campanaAbierta(panel, 'Con tallas', [datosArticulo('Camiseta ficticia', { variantes: ['S', 'M'] })]);
  c.que((await pide(bea, con.articulos[0], 'S')).estado === 201, 'no puede pedir la talla S');
  const otra = await pide(bea, con.articulos[0], 'M');
  c.que(otra.estado === 409 && vivos(cuenta, con.articulos[0]) === 1, `otra variante responde ${otra.estado}`);
  c.que((await pide(bea, con.articulos[0], 'XL')).estado !== 201, 'admite una variante que no existe');
  c.fin('dos pestañas a la vez dejan un pedido y un correo; otra variante se rechaza');
}

/** 6: anular un regalo, repetirlo y el plazo vencido (P39). */
async function anula(k, ana, cuenta) {
  const c = comprobador('6 anular un regalo');
  const pg = await abrir(ana, PEDIDOS, '.area-pedido');
  await boton(pg, 'Anular el pedido').click();
  await revisar(pg, 'confirmar la anulación');
  await pg.locator('.area-dialogo-botones button:has-text("Conservar el pedido")').click();
  await boton(pg, 'Anular el pedido').click();
  await pg.locator('.area-dialogo-botones button:has-text("Anular el pedido")').click();
  await pg.waitForSelector(`text=${REGALO}: pedido anulado.`);
  c.que(vivos(cuenta, k.regalo) === 0 && (await textoDe(pg, '.area-pedido')).includes('Anulado'), 'no queda anulado');
  await revisar(pg, 'pedido anulado');
  c.que((await pide(ana, k.regalo)).estado === 201, 'no puede volver a pedirlo');
  // El plazo termina: ni anular ni pedir.
  psql(`UPDATE campanas SET fin = now() - interval '1 minute' WHERE id = ${k.id}`);
  await ir(pg, PEDIDOS, '.area-pedido');
  c.que((await boton(pg, 'Anular el pedido').count()) === 0 && (await pg.locator('main a[href="/contacto"]').count()) > 0, 'con el plazo vencido deja anular');
  c.que((await pedir(ana, 'GET', `${API}/articulos/${k.regalo}`)).estado === 404, 'con el plazo vencido se ve');
  await ir(pg, ficha(k.regalo), 'text=Este artículo no se puede pedir');
  await revisar(pg, 'artículo fuera de plazo');
  psql(`UPDATE campanas SET fin = now() + interval '20 days' WHERE id = ${k.id}`);
  await pg.close();
  c.fin('se anula con confirmación, se vuelve a pedir y, vencido el plazo, ni una cosa ni la otra');
}

/** 7: comprar sin pagos, con Stripe rechazando la clave y con el pago a medias. SC-002. */
async function compra(k, bea, cuenta) {
  const c = comprobador('7 comprar');
  const pg = await abrir(bea, ficha(k.prenda), 'text=Ahora no se puede comprar en línea');
  await revisar(pg, 'compra sin pagos en línea');
  await recrearApi(FICTICIAS);
  await ir(pg, ficha(k.prenda), '#pedido-variante');
  await revisar(pg, 'ficha de un artículo de pago');
  await boton(pg, 'Reservar y pagar').click();
  await pg.waitForSelector('#pedido-variante-error');
  c.que(await espera(pg, 'pedido-variante'), 'sin variante, el foco no va a ella');
  await pg.selectOption('#pedido-variante', 'M');
  await pg.check('#pedido-acepta');
  await boton(pg, 'Reservar y pagar').click();
  // La clave ficticia no abre ninguna página: lo dice y no queda nada reservado.
  await pg.waitForSelector('main .error-message', { timeout: 60000 });
  await revisar(pg, 'Stripe no abre la página');
  c.que(numero(`SELECT count(*) FROM pedidos WHERE cuenta_id = ${cuenta.id} AND articulo_id = ${k.prenda} AND estado_economico = 'confirmado'`) === 0, 'queda un pedido confirmado sin cobro');

  // Lo que deja una página de Stripe abierta: se continúa o se anula desde Mis pedidos.
  const suya = sembrarCompra(cuenta, k.prenda, 'M');
  const pagina = `https://checkout.stripe.com/c/pay/${suya.sesion}`;
  await pg.route('https://checkout.stripe.com/**', (r) => r.fulfill({ contentType: 'text/html; charset=utf-8', body: '<!doctype html><html lang="es"><title>Stripe simulado</title><p>Stripe simulado</p></html>' }));
  await ir(pg, PEDIDOS, '.area-pedido:has-text("Pendiente de pago")');
  await revisar(pg, 'mis pedidos con un pago pendiente');
  await boton(pg, 'Continuar el pago').click();
  await pg.waitForURL(pagina);
  await ir(pg, CATALOGO, enlace(k.prenda));
  c.que((await textoDe(pg, 'main')).includes('Tu pedido: pendiente de pago · M'), 'el catálogo no dice que está pendiente');
  // SC-002: del catálogo a la página de pago, con la API simulada a partir del último paso.
  const desde = Date.now();
  await pg.route('**/api/area/yo/pedidos', (r) => r.fulfill({ status: 201, json: { pedido: {}, checkout_url: pagina } }));
  await pg.route(`**${API}/articulos/${k.prenda}`, async (r) => {
    const respuesta = await r.fetch();
    await r.fulfill({ response: respuesta, json: { ...(await respuesta.json()), pedido: null } });
  });
  await ir(pg, CATALOGO, enlace(k.prenda));
  await pg.click(enlace(k.prenda));
  await pg.selectOption('#pedido-variante', 'M');
  await pg.check('#pedido-acepta');
  await boton(pg, 'Reservar y pagar').click();
  await pg.waitForURL(pagina);
  const segundos = (Date.now() - desde) / 1000;
  c.que(segundos < 45, `tarda ${segundos} s`);
  await pg.unroute('**/api/area/yo/pedidos');
  await pg.unroute(`**${API}/articulos/${k.prenda}`);
  // Anularlo: con la clave ficticia Stripe no responde, así que el pago sigue abierto y se dice.
  await ir(pg, PEDIDOS, '.area-pedido:has-text("Pendiente de pago")');
  await boton(pg, 'Anularlo').click();
  await pg.locator('.area-dialogo-botones button:has-text("Anular el pago")').click();
  await pg.waitForSelector('.area-dialogo-botones button:has-text("Reintentar")', { timeout: 60000 });
  c.que(situacion(suya.id).startsWith('pendiente_pago'), 'sin respuesta de Stripe, el pedido se da por anulado');
  await pg.close();
  c.fin(`sin pagos lo explica; un rechazo no reserva nada; el pago a medias se continúa; ${segundos.toFixed(1)} s hasta Stripe (SC-002: 45 s)`);
  return suya;
}

/** 8: el cobro verificado reserva el pedido y no toca la cuota (SC-007). */
async function pagado(suya, bea, cuenta) {
  const c = comprobador('8 pedido pagado');
  const antes = anualidadesDe(cuenta);
  const pg = await abrir(bea, `${AREA}/pagos/resultado?pago=${suya.pago}`, '#resultado-pago');
  c.que(!(await textoDe(pg, 'main')).includes('Pago confirmado'), 'confirma sin cobro');
  await cobrar(suya);
  await pg.waitForSelector('#resultado-pago:has-text("Pago confirmado")', { timeout: 30000 });
  const texto = await textoDe(pg, 'main');
  c.que(texto.includes('Tu pedido está reservado. Tu cuota de socio no cambia.') && texto.includes(PRENDA) && !texto.includes('N.º de socio'), `el resultado dice «${texto.slice(0, 240)}»`);
  await revisar(pg, 'resultado del pago de un artículo');
  await pg.click(`main a[href="${PEDIDOS}"]`);
  await pg.waitForSelector(`.area-pedido:has-text("${PRENDA}")`);
  const pedido = await textoDe(pg, `.area-pedido:has-text("${PRENDA}")`);
  c.que(pedido.includes('Reservado') && pedido.includes('Escribir a la organización') && !pedido.includes('Anular el pedido'), `Mis pedidos dice «${pedido}»`);
  c.que(anualidadesDe(cuenta) === antes, 'la compra cambia la cuota');
  c.que(situacion(suya.id) === 'confirmado|reservado|-', situacion(suya.id));
  await revisar(pg, 'mis pedidos con uno pagado');
  await ir(pg, `${AREA}/pagos`, '.area-pago-fila');
  c.que((await textoDe(pg, '.area-pago-fila')).includes(PRENDA), 'Mis pagos no nombra el artículo');
  await pg.close();
  c.fin('reservado solo tras el cobro verificado, con a quién escribir y la vigencia idéntica');
}

/** 9: un cobro por revisar impide cerrar; el fichero coincide con lo confirmado y no dice de quién es. */
async function cierra(panel, k, dani, cuentas) {
  const c = comprobador('9 cerrar y encargar');
  // Un cobro de menos: el dinero está, el pedido no se confirma (US10).
  const dudosa = sembrarCompra(dani, k.prenda, 'S');
  await cobrar(dudosa, 1000);
  c.que(situacion(dudosa.id) === 'pendiente_pago|-|-', `un cobro que no coincide deja el pedido ${situacion(dudosa.id)}`);
  const { pg } = k;
  await ir(pg, `${PANEL}/campanas/${k.id}`, '.area-admin-unidades');
  await boton(pg, 'Cerrar la campaña').click();
  await pg.waitForSelector('text=Hay cobros por revisar');
  await revisar(pg, 'panel: cierre con cobros por revisar');
  await pg.click('.area-dialogo a:has-text("Ver los pedidos en revisión"), dialog a:has-text("Ver los pedidos en revisión")');
  await pg.waitForSelector('.area-admin-pedidos');
  await revisar(pg, 'panel: pedidos en revisión');
  await pg.click(`a[href="${PANEL}/pedidos/${dudosa.id}"]`);
  await pg.waitForSelector('text=Está cobrado, pero no confirmado');
  await revisar(pg, 'panel: pedido en revisión');
  await boton(pg, 'Admitir el pedido').click();
  await pg.locator('.area-dialogo-botones button[type="submit"]').click();
  await pg.waitForSelector('#motivo-texto-error');
  await revisar(pg, 'panel: motivo que falta');
  await pg.fill('#motivo-texto', 'Se acepta el importe de la verificación');
  await pg.locator('.area-dialogo-botones button[type="submit"]').click();
  await pg.waitForSelector('text=Pedido actualizado: reservado.');
  c.que(situacion(dudosa.id) === 'confirmado|reservado|-', `al admitirlo queda ${situacion(dudosa.id)}`);

  const antes = await fichaCampana(panel, k.id);
  await ir(pg, `${PANEL}/campanas/${k.id}`, '.area-admin-unidades');
  await boton(pg, 'Cerrar la campaña').click();
  await revisar(pg, 'panel: confirmar cierre');
  await pg.locator('.area-dialogo-botones .button:not(.secondary)').click();
  await pg.waitForSelector('text=Campaña cerrada. Ya puedes descargar el encargo.');
  await revisar(pg, 'panel: campaña cerrada');
  const fichero = await encargo(pg);
  const esperado = antes.tabla_unidades.filter((u) => u.unidades).map((u) => [u.articulo, u.variante ?? '', u.unidades, 0, u.unidades].join(';'));
  c.que(fichero.filas.length === esperado.length && esperado.every((f) => fichero.filas.includes(f)), `el fichero dice ${JSON.stringify(fichero.filas)} y se esperaba ${JSON.stringify(esperado)}`);
  const personales = cuentas.flatMap((x) => [x.nombre, x.correo, APELLIDOS]);
  c.que(!personales.some((x) => fichero.texto.includes(x)), 'el fichero lleva datos personales');
  c.que(numero(`SELECT count(*) FROM auditoria WHERE accion = 'campana.exportada' AND entidad_id = '${k.id}'`) === 1, 'la descarga no queda en la auditoría');
  c.que((await pg.locator('#campana-titulo').count()) === 0 && (await pg.locator('#campana-recogida').count()) === 1, 'cerrada, deja cambiar algo más que la recogida');
  c.fin('un cobro por revisar lo impide y se admite; el fichero coincide y no lleva datos de nadie');
}

async function encargo(pg) {
  const bajada = pg.waitForEvent('download');
  await boton(pg, 'Descargar el encargo').click();
  const texto = (await readFile(await (await bajada).path())).toString('utf8');
  return { texto, filas: texto.replace(/^\uFEFF/, '').trim().split('\r\n').slice(1) };
}

/** 10: disponibles de una vez, y entregar, deshacer y volver a entregar. */
async function entrega(panel, k, suya, cuentas) {
  const c = comprobador('10 recogida y entrega');
  const { pg } = k;
  await ir(pg, `${PANEL}/campanas/${k.id}`, '#avanzar-estado');
  await pg.selectOption('#avanzar-estado', 'disponible');
  await boton(pg, 'Marcar como «Disponible para recogida»').click();
  await revisar(pg, 'panel: confirmar disponibles');
  c.que((await textoDe(pg, '.area-dialogo-cuerpo, [role="dialog"], dialog[open]')).includes('Local inventado'), 'no enseña la recogida antes de enviar los correos');
  await pg.locator('.area-dialogo-botones .button:not(.secondary)').click();
  await pg.waitForSelector('text=pedidos marcados como «Disponible para recogida».');
  const confirmados = numero(`SELECT count(*) FROM pedidos d JOIN articulos a ON a.id = d.articulo_id WHERE a.campana_id = ${k.id} AND d.estado_logistico = 'disponible'`);
  const correos = numero(`SELECT count(*) FROM correos WHERE plantilla = 'pedido_disponible' AND cuenta_id IN (${cuentas.map((x) => x.id).join(',')})`);
  c.que(confirmados === 4 && correos === confirmados, `${confirmados} disponibles y ${correos} correos`);
  c.que(await hasta(async () => (await (await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:"${cuentas[1].correo}"`)}`)).json()).messages.some((m) => /recog/i.test(m.Subject))), 'el correo de la recogida no llega');

  await ir(pg, `${PANEL}/pedidos?campana=${k.id}&estado=por_entregar`, '.area-admin-pedidos');
  await revisar(pg, 'panel: pedidos por entregar');
  await pg.fill('input[aria-label="Buscar pedidos"]', String(suya.id));
  await pg.waitForFunction(() => document.querySelectorAll('.area-admin-pedidos tbody tr').length === 1);
  await pg.click(`button[aria-label^="Marcar el pedido n.º ${suya.id} "]`);
  await pg.waitForSelector(`text=Pedido n.º ${suya.id} de Bea`);
  c.que(situacion(suya.id) === 'confirmado|entregado|true', situacion(suya.id));
  await ir(pg, `${PANEL}/pedidos/${suya.id}`, 'button:has-text("Deshacer la entrega")');
  await revisar(pg, 'panel: pedido entregado');
  await boton(pg, 'Deshacer la entrega').click();
  await pg.fill('#motivo-texto', 'Se marcó por error');
  await pg.locator('.area-dialogo-botones button[type="submit"]').click();
  await pg.waitForSelector('text=Pedido actualizado: disponible para recogida.');
  await boton(pg, 'Marcar como «Entregado»').click();
  await pg.waitForSelector('text=Pedido actualizado: entregado.');
  c.que((await textoDe(pg, '[aria-labelledby="pedido-historial"]')).includes('Se marcó por error'), 'el historial no dice el motivo');
  c.que(numero(`SELECT count(*) FROM correos WHERE clave_unica = 'pedido:${suya.id}:disponible'`) === 1, 'deshacer la entrega repite el correo');
  c.fin(`${confirmados} disponibles con un correo cada uno; se entrega desde el listado, se deshace con motivo y se vuelve a entregar`);
}

/** 11: dos personas a la vez, y un cobro que llega con la campaña cerrada (R5). */
async function tardio(panel, k, elia) {
  const c = comprobador('11 conflicto y cobro tardío');
  const { pg } = k;
  const tarde = sembrarCompra(elia, k.prenda, 'L', 'expirado');
  await cobrar(tarde);
  c.que(situacion(tarde.id).startsWith('expirado|-'), `con la campaña cerrada el cobro tardío deja ${situacion(tarde.id)}`);
  await ir(pg, `${PANEL}/pedidos/${tarde.id}`, 'button:has-text("Admitir el pedido")');
  psql(`UPDATE pedidos SET version = version + 1 WHERE id = ${tarde.id}`);
  const admitir = async () => {
    await boton(pg, 'Admitir el pedido').click();
    await pg.fill('#motivo-texto', 'Queda una unidad');
    await pg.locator('.area-dialogo-botones button[type="submit"]').click();
  };
  await admitir();
  await pg.waitForSelector('text=Otra persona ha guardado cambios');
  await revisar(pg, 'panel: conflicto en un pedido');
  await boton(pg, 'Recargar los datos').click();
  await pg.waitForSelector('.area-admin-aviso-accion:not(:has(*))', { state: 'attached' });
  await admitir();
  await pg.waitForSelector('text=Pedido actualizado: reservado.');
  c.que((await textoDe(pg, '[aria-labelledby="pedido-datos"]')).includes('Admitido tras el corte'), 'no dice que se admitió tras el corte');
  await ir(pg, `${PANEL}/campanas/${k.id}`, '.area-admin-unidades');
  c.que((await textoDe(pg, `.area-admin-unidades tr:has(td:text-is("L"))`)).includes('+1'), 'la tabla no separa el cambio');
  await revisar(pg, 'panel: unidades con cambios tras el corte');
  const { filas } = await encargo(pg);
  c.que(filas.includes(`${PRENDA};L;0;1;1`), `el fichero dice ${JSON.stringify(filas)}`);
  c.fin('avisa del conflicto sin sobrescribir; el cobro tardío se admite y consta aparte de lo encargado');
}

/** 12: quien deja de ser socio conserva sus pedidos y no puede hacer otros (US9). */
async function antigua(panel, k, elia, cuenta) {
  const c = comprobador('12 antigua socia');
  const otra = await campanaAbierta(panel, 'Otra', [datosArticulo('Buff ficticio')]);
  const previa = await solicitud(elia, otra.articulos[0]);
  psql(`UPDATE anualidades SET inicio = now() - interval '400 days', fin = now() - interval '35 days' WHERE socio_id IN (SELECT id FROM socios WHERE cuenta_id = ${cuenta.id})`);
  const pg = await abrir(elia, CATALOGO, 'text=Los artículos exclusivos son para socios');
  c.que((await pedir(elia, 'POST', `${API}/yo/pedidos`, previa)).estado === 403, 'la API le deja pedir');
  await pg.click(`main a[href="${PEDIDOS}"]`);
  await pg.waitForSelector(`.area-pedido:has-text("${PRENDA}")`);
  c.que((await textoDe(pg, '.area-pedido')).includes('Local inventado'), 'no ve dónde recogerlo');
  await pg.close();
  c.fin('ve su pedido y dónde se recoge, y no puede pedir');
}

/** 13: las ventas, aparte de las cuotas, y los enlaces entre cuenta, socio, pago y pedido. */
async function ventas(panel, suya, cuenta) {
  const c = comprobador('13 ventas en el panel');
  const pg = await abrir(panel, PANEL, '[aria-labelledby="articulos-titulo"]');
  const bloque = await textoDe(pg, '[aria-labelledby="articulos-titulo"]');
  // 25,50 + 10,00 (el que no coincidía) + 25,50 del tardío.
  c.que(/61,00\s€/.test(bloque) && !/61,00\s€/.test(await textoDe(pg, '[aria-labelledby="cuotas-titulo"]')), `el resumen dice «${bloque}»`);
  await revisar(pg, 'panel: resumen con las ventas');
  await pg.click('[aria-labelledby="articulos-titulo"] a[href*="finalidad=pedido_articulo"]');
  await pg.waitForSelector('.admin-table tbody tr');
  c.que((await pg.locator('.admin-table tbody tr').count()) === 3, 'el listado no coincide con el indicador');
  await revisar(pg, 'panel: pagos de artículos');
  await ir(pg, `${PANEL}/pagos/${suya.pago}`, `a[href="${PANEL}/pedidos/${suya.id}"]`);
  c.que(!/Modalidad|Anualidad/.test(await textoDe(pg, 'main')), 'la ficha del pago habla de la cuota');
  await revisar(pg, 'panel: pago de un artículo');
  await ir(pg, `${PANEL}/cuentas/${cuenta.id}`, `a[href="${PANEL}/pedidos?cuenta=${cuenta.id}"]`);
  await pg.click(`a[href="${PANEL}/pedidos?cuenta=${cuenta.id}"]`);
  await pg.waitForSelector('.area-admin-filtro-fijo');
  c.que((await pg.locator('.area-admin-pedidos tbody tr').count()) === 4, 'los pedidos de la cuenta no son los suyos');
  // Con el teclado: `selectOption` no pone el foco.
  await pg.focus('.area-admin-filtros-socios label:has-text("Campaña") select');
  await pg.selectOption('.area-admin-filtros-socios label:has-text("Campaña") select', { label: CAMPANA });
  await pg.waitForSelector(`label:has-text("Artículo") option:has-text("${PRENDA}")`, { state: 'attached' });
  c.que(await pg.evaluate(() => document.activeElement?.closest('label')?.textContent.startsWith('Campaña') ?? false), 'al elegir campaña se pierde el foco');
  await revisar(pg, 'panel: pedidos de una cuenta');
  await ir(pg, `${PANEL}/auditoria`, '.admin-table');
  await revisar(pg, 'panel: auditoría con pedidos');
  await ir(pg, `${PANEL}/campanas/999999`, 'text=Esta campaña no existe.');
  await ir(pg, `${PANEL}/pedidos/999999`, 'text=Este pedido no existe.');
  await pg.close();
  c.fin('61,00 € en el bloque de artículos y no en el de cuotas, con sus pagos y pedidos enlazados');
}

/** Los estados de error y de sesión. */
async function errores(panel, ana, k) {
  const c = comprobador('error y sesión caducada');
  await Promise.all([
    (async () => {
      const pg = await ana.newPage();
      await pg.route(`**${API}/campanas`, (r) => r.abort());
      await ir(pg, CATALOGO, 'button:has-text("Reintentar")');
      await revisar(pg, 'catálogo con error');
      await pg.unroute(`**${API}/campanas`);
      await boton(pg, 'Reintentar').click();
      await pg.waitForSelector('.area-pestanas');
      for (const [ruta, api] of [[CATALOGO, '/campanas'], [PEDIDOS, '/yo/pedidos?**']]) {
        await pg.route(`**${API}${api}`, (r) => r.fulfill({ status: 401, json: { error: 'Sesión no válida.' } }));
        await ir(pg, ruta, 'main a[href*="/acceso"]');
        c.que((await pg.getAttribute('main a[href*="/acceso"]', 'href')).endsWith(encodeURIComponent(ruta)), `al volver a entrar no regresa a ${ruta}`);
      }
      await pg.close();
    })(),
    (async () => {
      const pg = await panel.newPage();
      for (const seccion of ['campanas', 'pedidos']) {
        await pg.route(`**${API_PANEL}/${seccion}?**`, (r) => r.abort());
        await ir(pg, `${PANEL}/${seccion}`, 'button:has-text("Reintentar")');
        await pg.unroute(`**${API_PANEL}/${seccion}?**`);
        await boton(pg, 'Reintentar').first().click();
        await pg.waitForSelector('.area-admin-paginacion');
      }
      await pg.close();
    })(),
    (async () => {
      // Lo leído ha cambiado: se ve lo nuevo y hay que aceptarlo otra vez (FR-011).
      const pg = await abrir(ana, ficha(k), '#pedido-acepta');
      await pg.check('#pedido-acepta');
      psql(`UPDATE campanas SET condiciones = 'Condiciones nuevas inventadas', condiciones_version = condiciones_version + 1 WHERE id = (SELECT campana_id FROM articulos WHERE id = ${k})`);
      await boton(pg, 'Solicitar gratis').click();
      await pg.waitForSelector('text=Condiciones nuevas inventadas');
      c.que(!(await pg.isChecked('#pedido-acepta')) && (await pg.locator('.area-articulo-motivo .error-message').count()) === 1, 'da por aceptadas las condiciones nuevas');
      await revisar(pg, 'condiciones que han cambiado');
      await pg.close();
    })(),
  ]);
  c.fin('el reintento, la vuelta al acceso y las condiciones que cambian mientras se leen');
}

/** Con el área apagada no existe nada de esto. */
async function apagada(ana, id) {
  const c = comprobador('área apagada');
  await recrearApi({ AREA_ACTIVA: 'no' });
  const panel = await contextoPanel();
  for (const [ctx, ruta] of [[panel, `${API_PANEL}/campanas`], [panel, `${API_PANEL}/campanas/${id}`], [panel, `${API_PANEL}/pedidos`], [ana, `${API}/campanas`], [ana, `${API}/yo/pedidos`]]) c.que((await pedir(ctx, 'GET', ruta)).estado === 404, `${ruta} no da 404`);
  await panel.close();
  await recrearApi();
  c.fin('404 en el área y en el panel');
}

async function recorridoLocal(panel, cuentas, ctx) {
  const [ana, bea, dani, elia, nora] = ctx;
  const [deAna, deBea, deDani, deElia] = cuentas;
  // Un borrador no se ve: el catálogo sigue vacío mientras se crea.
  const [k] = await Promise.all([crea(panel), vacio(ana, nora)]);
  await abre(panel, k, ana);
  await regalo(k, ana, deAna);
  await unaUnidad(panel, k, bea, deBea);
  await anula(k, ana, deAna);
  const suya = await compra(k, bea, deBea);
  await pagado(suya, bea, deBea);
  await cierra(panel, k, deDani, cuentas);
  await entrega(panel, k, suya, cuentas);
  await tardio(panel, k, deElia);
  const ultima = await campanaAbierta(panel, 'Última', [datosArticulo('Taza ficticia')]);
  await Promise.all([antigua(panel, k, elia, deElia), ventas(panel, suya, deBea), errores(panel, dani, ultima.articulos[0])]);
  await k.pg.close();
  await apagada(ana, k.id);
}

// ── Stripe en modo de pruebas ────────────────────────────────────────────────────────────────

const ARCHIVO_STRIPE = '.env.stripe-pruebas';
const EVENTOS = 'checkout.session.completed,checkout.session.expired,charge.refunded,refund.updated,refund.failed';
const PAGINA_STRIPE = /^https:\/\/checkout\.stripe\.com\//;
const ejecutar = promisify(execFile);
const ocultar = (texto) => String(texto).replace(/whsec_\w+/g, 'whsec_[oculto]').replace(/\b(sk|rk)_(test|live)_\w+/g, '[oculto]');
let escucha = null;

function entornoStripe() {
  const env = { ...process.env, COMPOSE_FILE: archivosCompose };
  for (const v of Object.keys(FICTICIAS)) delete env[v];
  return env;
}

/** El archivo no se lee: Compose lo pasa a `api`, y la API dice en qué modo está. */
async function apiDeStripe() {
  const modo = statSync(join(raiz, ARCHIVO_STRIPE)).mode & 0o777;
  if (modo !== 0o600) throw Error(`${ARCHIVO_STRIPE} tiene permisos ${modo.toString(8)}; deben ser 600`);
  execFileSync('git', ['check-ignore', '-q', ARCHIVO_STRIPE], { cwd: raiz });
  apiCambiada = true;
  const entorno = [...(existsSync(join(raiz, '.env')) ? ['--env-file', '.env'] : []), '--env-file', ARCHIVO_STRIPE];
  docker(['compose', ...entorno, 'up', '-d', '--no-deps', 'api'], entornoStripe());
  if (!(await hasta(async () => (await fetch(`${base}/api/ready`).catch(() => null))?.ok, 60))) throw Error('la API no vuelve a estar disponible');
  const estado = enApi('from app.core.config import get_settings as g; print(g().estado_pagos)');
  if (estado !== 'activos_pruebas') throw Error(`la API no está en modo de pruebas («${estado}»): no se sigue`);
}

/** Una orden de Stripe CLI, con la sesión de `stripe login`. */
async function stripe(metodo, ruta, datos = {}) {
  const args = [metodo, ruta, ...(metodo === 'get' ? [] : ['--confirm']), ...Object.entries(datos).flatMap(([k, v]) => ['-d', `${k}=${v}`])];
  const { stdout, stderr } = await ejecutar('stripe', args, { maxBuffer: 1 << 24, timeout: 90000 }).catch((e) => e);
  let r;
  try {
    r = JSON.parse(stdout);
  } catch {
    throw Error(`stripe ${metodo} ${ruta}: ${ocultar(stderr || stdout).slice(0, 300)}`);
  }
  if (r.error) throw Error(`stripe ${metodo} ${ruta}: ${ocultar(r.error.message)}`);
  if (r.livemode) throw Error(`stripe ${metodo} ${ruta}: respuesta en modo real, no se sigue`);
  return r;
}

async function escuchar() {
  escucha = spawn('stripe', ['listen', '--latest', '--events', EVENTOS, '--forward-to', `${base}/api/stripe/webhook`], { stdio: ['ignore', 'pipe', 'pipe'] });
  await new Promise((listo, rechazar) => {
    const limite = setTimeout(() => rechazar(Error('stripe listen no está listo en 60 s')), 60000);
    const leer = (trozo) => {
      if (!String(trozo).includes('Ready!')) return;
      clearTimeout(limite);
      listo();
    };
    escucha.stdout.on('data', leer);
    escucha.stderr.on('data', leer);
    escucha.once('exit', (codigo) => rechazar(Error(`stripe listen terminó (${codigo})`)));
  });
  await new Promise((r) => setTimeout(r, 2000));
}

/** Del catálogo a la página de Stripe, como la persona. */
async function aStripe(ctx, id, variante) {
  const pg = await abrir(ctx, ficha(id), '#pedido-variante');
  await pg.selectOption('#pedido-variante', variante);
  await pg.check('#pedido-acepta');
  await Promise.all([pg.waitForURL(PAGINA_STRIPE, { timeout: 60000 }), boton(pg, 'Reservar y pagar').click()]);
  return pg;
}

/** Paga con la tarjeta de pruebas 4242 en el marco de Stripe. */
async function pagarConTarjeta(pg, cuenta) {
  let marco = null;
  await hasta(async () => {
    for (const f of pg.frames()) if (await f.$('#payment-numberInput').catch(() => null)) marco = f;
    return marco;
  }, 60);
  if (!marco) throw Error('no aparece el formulario de la tarjeta en la página de Stripe');
  const escribir = async (selector, texto) => {
    await marco.click(selector);
    await marco.locator(selector).pressSequentially(texto, { delay: 15 });
  };
  await escribir('#linkAuthentication-emailInput', cuenta.correo);
  await escribir('#payment-numberInput', '4242424242424242');
  await escribir('#payment-expiryInput', '1234');
  await escribir('#payment-cvcInput', '123');
  await escribir('#payment-nameInput', `${cuenta.nombre} Prueba`);
  if (await marco.$('#payment-countryInput')) await marco.selectOption('#payment-countryInput', 'ES');
  await Promise.all([pg.waitForURL((u) => u.href.startsWith(`${origen}${AREA}/pagos/resultado`), { timeout: 120000 }), marco.click('[data-testid="payment-form-submit-button"]')]);
}

const ultimaCompra = (cuenta) => {
  const [id, pago, sesion, intento] = psql(`SELECT d.id, p.id, p.stripe_checkout_id, coalesce(p.stripe_payment_intent_id, '') FROM pedidos d JOIN pagos p ON p.id = d.pago_id WHERE d.cuenta_id = ${cuenta.id} ORDER BY d.id DESC LIMIT 1`).split('|');
  return { id: Number(id), pago: Number(pago), sesion, intento };
};

async function recorridoStripe(panel, [deAna, deBea], [ana, bea]) {
  await apiDeStripe();
  await escuchar();
  foto = (await exigirFoto(panel)).url;
  const k = await campanaAbierta(panel, 'De pago', [datosArticulo('Prenda ficticia', { modalidad: 'de_pago', precio_centimos: 1250, variantes: ['S', 'M'] })]);
  const [articulo] = k.articulos;

  const c = comprobador('Stripe · comprar');
  const cuota = anualidadesDe(deAna);
  const pg = await aStripe(ana, articulo, 'M');
  await pg.waitForFunction(() => /12,50/.test(document.body?.innerText ?? ''), null, { timeout: 30000 }).catch(() => c.que(false, 'la página de Stripe no dice 12,50 €'));
  c.que((await pg.evaluate(() => document.body.innerText)).includes('Prenda ficticia'), 'la página de Stripe no nombra el artículo');
  await pagarConTarjeta(pg, deAna);
  await pg.waitForSelector('#resultado-pago:has-text("Pago confirmado")', { timeout: 60000 });
  c.que((await textoDe(pg, 'main')).includes('Tu pedido está reservado. Tu cuota de socio no cambia.'), 'el resultado no habla del pedido');
  const compra1 = ultimaCompra(deAna);
  c.que(situacion(compra1.id) === 'confirmado|reservado|-' && anualidadesDe(deAna) === cuota, `pedido ${situacion(compra1.id)}, cuota ${anualidadesDe(deAna)}`);
  const sesion = await stripe('get', `/v1/checkout/sessions/${compra1.sesion}`);
  const claves = Object.keys(sesion.metadata).sort().join(',');
  c.que(claves === 'cuenta_id,finalidad,pago_id,pedido_id' && !JSON.stringify(sesion.metadata).includes(deAna.nombre), `metadatos ${claves}`);
  await pg.goto(`${base}${PEDIDOS}`, { waitUntil: 'networkidle' });
  c.que(await hasta(async () => (await pg.reload({ waitUntil: 'networkidle' })) && (await pg.locator('.area-pedido a[href^="https://pay.stripe.com/receipts/"]').count()) === 1, 30), 'Mis pedidos no enlaza el recibo de Stripe');
  c.fin('12,50 € con la tarjeta 4242: pedido reservado, la cuota igual, el recibo y solo números internos en Stripe');

  const d = comprobador('Stripe · devolver');
  const intento = ultimaCompra(deAna).intento;
  await stripe('post', '/v1/refunds', { payment_intent: intento, amount: 250 });
  d.que(await hasta(() => numero(`SELECT reembolsado_centimos FROM pagos WHERE id = ${compra1.pago}`) === 250, 60), 'la devolución parcial no llega');
  d.que(situacion(compra1.id).startsWith('confirmado|reservado'), `una devolución parcial deja el pedido ${situacion(compra1.id)}`);
  await stripe('post', '/v1/refunds', { payment_intent: intento });
  d.que(await hasta(() => situacion(compra1.id).startsWith('cancelado|-'), 60), `tras devolverlo todo, el pedido queda ${situacion(compra1.id)}`);
  d.que(anualidadesDe(deAna) === cuota, 'la devolución cambia la cuota');
  await pg.reload({ waitUntil: 'networkidle' });
  d.que((await textoDe(pg, '.area-pedido')).includes('Anulado'), 'Mis pedidos no dice que está anulado');
  await pg.close();
  d.fin('una parte no cambia el pedido; el total lo anula solo (P41)');

  const e = comprobador('Stripe · cerrar con un pago a medias');
  const abierta = await aStripe(bea, articulo, 'S');
  const compra2 = ultimaCompra(deBea);
  const admin = await abrir(panel, `${PANEL}/campanas/${k.id}`, 'button:has-text("Cerrar la campaña")');
  await boton(admin, 'Cerrar la campaña').click();
  await admin.waitForSelector('text=Hay 1 pago sin terminar.');
  await admin.locator('.area-dialogo-botones .button:not(.secondary)').click();
  await admin.waitForSelector('text=Campaña cerrada.', { timeout: 60000 });
  const cerrada = await stripe('get', `/v1/checkout/sessions/${compra2.sesion}`);
  e.que(cerrada.status === 'expired', `la página de Stripe sigue ${cerrada.status}`);
  e.que(situacion(compra2.id).startsWith('cancelado|-|false') || situacion(compra2.id).startsWith('expirado|-|false'), `el pedido queda ${situacion(compra2.id)}`);
  await Promise.all([abierta.close(), admin.close()]);
  e.fin('la página de pago abierta se cierra en Stripe y ese pedido no cuenta');
}

async function exigirFoto(panel) {
  const csrf = (await panel.cookies()).find((c) => c.name === 'penasagra_csrf')?.value ?? '';
  const pg = await panel.newPage();
  await pg.goto(`${base}${PANEL}`, { waitUntil: 'networkidle' });
  // Desde la página: así la limpieza de subidas la apunta.
  const r = await pg.evaluate(async ([datos, token]) => {
    const cuerpo = new FormData();
    cuerpo.set('file', new File([Uint8Array.from(datos)], 'foto.png', { type: 'image/png' }));
    return (await fetch('/api/upload', { method: 'POST', headers: { 'X-CSRF-Token': token }, body: cuerpo })).json();
  }, [[...FOTO], csrf]);
  await pg.close();
  return r;
}

// ── Pasada ───────────────────────────────────────────────────────────────────────────────────

let retirarSubidas = async () => {};
try {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) throw Error('faltan ADMIN_USUARIO y ADMIN_PASSWORD');
  const publicoAntes = await contenidoPublico();
  const [cuentas, panel] = await Promise.all([Promise.all(['Ana', 'Bea', 'Dani', 'Elia', 'Nora'].map(crearCuenta)), contextoPanel()]);
  retirarSubidas = limpiezaDeSubidas(panel);
  const contextos = await Promise.all(cuentas.map((cuenta) => contextoArea(cuenta)));
  for (const cuenta of cuentas.slice(0, 4)) await hacerSocio(panel, cuenta);
  if (STRIPE) await recorridoStripe(panel, cuentas, contextos);
  else await recorridoLocal(panel, cuentas, contextos);
  if ((await contenidoPublico()) !== publicoAntes) fallo('14 /api/content cambia con los artículos');
  else ok('14 /api/content, idéntico antes y después');
  if (accesibilidad.length) fallo(`15 accesibilidad y desbordamiento:\n  ${[...new Set(accesibilidad)].join('\n  ')}`);
  else if (vistas) ok(`15 axe 0 y sin desbordamiento en ${vistas} vistas`);
  if (externas.size && !STRIPE) fallo(`peticiones a otros orígenes: ${[...externas].join(', ')}`);
  if (erroresJs.length) fallo(`errores de JavaScript: ${erroresJs.join(' | ')}`);
} catch (e) {
  fallo(`recorrido interrumpido: ${e.stack ?? e}`);
} finally {
  escucha?.kill('SIGTERM');
  try {
    if (apiCambiada) await recrearApi();
    limpiar();
    await retirarSubidas();
    await browser.close();
    await limpiarMailpit();
    const recuento = psql(RECUENTO);
    if (recuento !== recuentoPrevio) fallo(`limpieza: queda «${recuento}» y había «${recuentoPrevio}»`);
    else if (enApi(DISCO) !== discoPrevio) fallo('limpieza: el disco no queda como estaba');
    else ok('datos como estaban: cuentas, campañas, pedidos, pagos, archivos y disco, auditoría, correos, sesiones, contador y límites');
  } catch (e) {
    fallo(`limpieza: ${e.message}`);
  }
  console.log(`Tiempo: ${Math.round((Date.now() - comienzo) / 1000)} s.`);
}
