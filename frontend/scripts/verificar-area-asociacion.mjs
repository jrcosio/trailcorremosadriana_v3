// Feature 023 · Asociación: recorridos a través de Caddy (specs/023-asociacion/quickstart.md).
// Uso (desde frontend/, con el Compose de desarrollo en marcha y la migración 0021 aplicada):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-asociacion.mjs [url-base]
//   Con CAPTURAS=<carpeta> guarda además cada vista a 360 y 1440 px, para revisarlas a ojo.
//
// Todo es local y ficticio: tres cuentas inventadas, un PDF y una foto de relleno, y publicaciones que
// se llaman «ficticias». Comprueba los quince puntos del quickstart y, además, «Ver más», el error con
// «Reintentar», la sesión caducada, también mientras se escribe, y el área apagada. Mide SC-001 y SC-002.
//
// Deja los datos como estaban: cuentas, publicaciones, archivos (también en el disco), auditoría,
// correos y sesiones.
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { delimiter, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ANCHOS, abrirModulos, fallo, navegador, ok } from './comun.mjs';

const base = process.argv[2] ?? 'http://localhost:8080';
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

const PANEL = '/admin/area-penasagra/publicaciones';
const AREA = '/area-penasagra';
const SECCION = `${AREA}/asociacion`;
const API = '/api/area/asociacion';
const API_PANEL = '/api/admin/area';
const APELLIDOS = 'Prueba Peñasagra';
const ACTA = `Acta ficticia ${sufijo}`;
const ENTRADA = `Entrada ficticia ${sufijo}`;
const RESUMEN = `Resumen ficticio ${sufijo}`;
const ABIERTO = `Documento abierto ficticio ${sufijo}`;
const ESTE_ANO = Number(new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Madrid', year: 'numeric' }).format());
const correoDe = (n) => `${n.toLowerCase()}-${sufijo}@example.test`;
const literal = (texto) => `'${String(texto).replaceAll("'", "''")}'`;
const patronCorreo = literal(`%-${sufijo}@example.test`);

// ── Docker ───────────────────────────────────────────────────────────────────────────────────

const docker = (args, env = process.env) => execFileSync('docker', args, { cwd: raiz, env, stdio: ['ignore', 'pipe', 'pipe'], maxBuffer: 1 << 26 }).toString().trim();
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

// ── Archivos de relleno ──────────────────────────────────────────────────────────────────────

/** Un PDF mínimo; cada uno, con su contenido. */
const pdf = (texto) => Buffer.from(`%PDF-1.4\n% ${texto} ${sufijo}\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n`);
const archivoPdf = (nombre, texto = nombre) => ({ name: nombre, mimeType: 'application/pdf', buffer: pdf(texto) });

/** Como la de un móvil: 2400 × 1800, tumbada (orientación 6), con la ubicación y el modelo de la cámara. */
const CON_UBICACION = `
import base64, io, sys
from PIL import Image
foto = Image.linear_gradient('L').resize((2400, 1800)).convert('RGB')
exif = Image.Exif()
exif[0x0112] = 6
exif[0x010F] = 'CamaraInventada'
exif[0x8825] = {1: 'N', 2: (43.0, 15.0, 0.0), 3: 'W', 4: (4.0, 25.0, 0.0)}
salida = io.BytesIO()
foto.save(salida, 'JPEG', exif=exif, quality=60)
sys.stdout.write(base64.b64encode(salida.getvalue()).decode())
`;

// ── Estado previo y limpieza ─────────────────────────────────────────────────────────────────

abrirModulos('asociacion'); // 025: al instalar nace cerrado
const TABLAS = ['cuentas', 'socios', 'anualidades', 'carnets', 'publicaciones', 'partidas_ejercicio', 'archivos_privados', 'archivos', 'auditoria', 'correos', 'avisos', 'sesiones', 'sesiones_cuenta', 'tokens_cuenta'];
const RECUENTO = `SELECT concat_ws(' ', ${TABLAS.map((t) => `(SELECT count(*) FROM ${t})`).join(', ')}, (SELECT valor FROM contadores WHERE nombre = 'socios'))`;
const DISCO = "import pathlib; r = pathlib.Path('/data/media'); print(*sorted(str(p.relative_to(r)) for p in r.rglob('*') if p.is_file()), sep='\\n')";
const recuentoPrevio = psql(RECUENTO);
const discoPrevio = enApi(DISCO);
const clavesPrevias = new Set(lista('SELECT clave FROM limites_login'));
const [auditoriaPrevia, sesionPrevia, archivoPrevio, contadorPrevio, previas] = psql(
  "SELECT (SELECT coalesce(max(id), 0) FROM auditoria), (SELECT coalesce(max(id), 0) FROM sesiones), (SELECT coalesce(max(id), 0) FROM archivos_privados), (SELECT valor FROM contadores WHERE nombre = 'socios'), (SELECT count(*) FROM publicaciones)",
)
  .split('|')
  .map(Number);
const NUESTRO_ADMIN = `(SELECT id FROM administradores WHERE usuario = ${literal(ADMIN)})`;
const NUESTROS_ARCHIVOS = `id > ${archivoPrevio} AND subido_por_admin = ${NUESTRO_ADMIN}`;

function borrarLimites() {
  const nuevas = lista('SELECT clave FROM limites_login').filter((c) => !clavesPrevias.has(c));
  if (nuevas.length) psql(`DELETE FROM limites_login WHERE clave IN (${nuevas.map(literal).join(',')})`);
  return nuevas.length;
}

function limpiar() {
  const objetos = lista(`SELECT clave FROM archivos_privados WHERE ${NUESTROS_ARCHIVOS}`);
  psql(
    [
      'BEGIN',
      `CREATE TEMP TABLE c023 AS SELECT id FROM cuentas WHERE correo LIKE ${patronCorreo}`,
      `CREATE TEMP TABLE p023 AS SELECT id FROM publicaciones WHERE titulo LIKE ${literal(`%${sufijo}%`)}`,
      'CREATE TEMP TABLE s023 AS SELECT id FROM socios WHERE cuenta_id IN (SELECT id FROM c023)',
      `DELETE FROM auditoria WHERE id > ${auditoriaPrevia} AND ((actor_tipo = 'administrador' AND actor_id = ${NUESTRO_ADMIN}) OR (actor_tipo = 'cuenta' AND actor_id IN (SELECT id FROM c023)) OR (entidad = 'cuenta' AND entidad_id IN (SELECT id::text FROM c023)) OR (entidad = 'socio' AND entidad_id IN (SELECT id::text FROM s023)))`,
      'DELETE FROM publicaciones WHERE id IN (SELECT id FROM p023)',
      `DELETE FROM archivos_privados WHERE ${NUESTROS_ARCHIVOS}`,
      'DELETE FROM avisos WHERE cuenta_id IN (SELECT id FROM c023)',
      'DELETE FROM carnets WHERE socio_id IN (SELECT id FROM s023)',
      'DELETE FROM anualidades WHERE socio_id IN (SELECT id FROM s023)',
      'DELETE FROM socios WHERE id IN (SELECT id FROM s023)',
      `DELETE FROM correos WHERE cuenta_id IN (SELECT id FROM c023) OR destinatario LIKE ${patronCorreo}`,
      'DELETE FROM sesiones_cuenta WHERE cuenta_id IN (SELECT id FROM c023)',
      'DELETE FROM tokens_cuenta WHERE cuenta_id IN (SELECT id FROM c023)',
      'DELETE FROM cuentas WHERE id IN (SELECT id FROM c023)',
      `DELETE FROM sesiones WHERE id > ${sesionPrevia} AND administrador_id = ${NUESTRO_ADMIN}`,
      `UPDATE contadores SET valor = ${contadorPrevio} WHERE nombre = 'socios'`,
      'COMMIT',
    ].join('; '),
  );
  // Solo los que ha subido esta pasada, por su clave.
  if (objetos.length) enApi("import pathlib, sys; r = pathlib.Path('/data/media')\nfor c in sys.argv[1:]: (r / c).unlink(missing_ok=True)", ...objetos);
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
    if (u.origin !== origen && u.protocol !== 'data:') externas.add(u.protocol === 'blob:' ? 'blob:' : u.origin);
  });
  ctx.on('page', (pg) => {
    pg.on('pageerror', (e) => erroresJs.push(e.message));
    pg.on('console', (m) => /Content Security Policy/i.test(m.text()) && erroresJs.push(m.text()));
  });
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
const enDialogo = (pg) => pg.locator('.area-dialogo-botones .button:not(.secondary)');
/** El foco se mueve en el fotograma siguiente: se le da un momento, y si no llega es un fallo. */
const seCumple = (pg, condicion, dato) => pg.waitForFunction(condicion, dato, { timeout: 2000 }).then(
  () => true,
  () => false,
);
const conFoco = (pg, id) => seCumple(pg, (x) => document.activeElement?.id === x, id);

const accesibilidad = [];
let vistas = 0;
/** 15: axe y desbordamiento de lo que se ve en ese momento, a los cuatro anchos. */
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

async function pedir(ctx, metodo, ruta, datos, multipart) {
  const galleta = ruta.startsWith('/api/admin') ? 'penasagra_csrf' : 'penasagra_socio_csrf';
  const csrf = (await ctx.cookies()).find((c) => c.name === galleta)?.value ?? '';
  const r = await ctx.request.fetch(`${base}${ruta}`, { method: metodo, headers: { Origin: origen, 'X-CSRF-Token': csrf }, data: datos, multipart });
  return { estado: r.status(), datos: await r.json().catch(() => ({})) };
}
async function exigir(ctx, metodo, ruta, datos, multipart) {
  const r = await pedir(ctx, metodo, ruta, datos, multipart);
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
const hacerSocio = (panel, cuenta) => exigir(panel, 'POST', `${API_PANEL}/cuentas/${cuenta.id}/anualidades`, { plan: 'base', origen: 'cortesia', importe_centimos: 0, motivo: 'Verificación 023', inicio_previsto: null });

const publicada = async (panel, datos) => {
  const p = await exigir(panel, 'POST', `${API_PANEL}/publicaciones`, datos);
  return exigir(panel, 'POST', `${API_PANEL}/publicaciones/${p.id}/publicar`, { version: p.version, confirma_audiencia: datos.audiencia === 'cuentas' });
};
const enPanel = (panel, id) => exigir(panel, 'GET', `${API_PANEL}/publicaciones/${id}`);
const idDe = (pg) => Number(new URL(pg.url()).pathname.split('/').pop());
const estadoDe = async (ctx, ruta) => (await ctx.request.get(`${base}${ruta}`)).status();
const contenidoPublico = async () => JSON.stringify((await (await fetch(`${base}/api/content`)).json()).data);
const aceptar = async (pg, aviso) => {
  await enDialogo(pg).click();
  await pg.waitForSelector(`.area-admin-aviso-accion:has-text("${aviso}")`);
};
async function guardarBorrador(pg) {
  await boton(pg, 'Guardar borrador').click();
  await pg.waitForURL(/publicaciones\/\d+$/);
  await pg.waitForSelector('#publicacion-ver-vista');
  return idDe(pg);
}

// ── Recorridos ───────────────────────────────────────────────────────────────────────────────

/** 1: sin nada publicado, y «Asociación» ya enlaza desde el inicio. */
async function vacia(ana, nora) {
  const c = comprobador('1 sin nada publicado');
  const [a, n] = await Promise.all([abrir(ana, AREA, `a[href="${SECCION}"]`), abrir(nora, SECCION, '.area-asociacion .area-formulario')]);
  await revisar(a, 'inicio del área');
  await a.click(`a[href="${SECCION}"]`);
  await a.waitForSelector('.area-asociacion .area-formulario');
  const [deAna, deNora] = [await textoDe(a, '.area-asociacion'), await textoDe(n, '.area-asociacion')];
  if (!previas) {
    for (const t of ['Pendiente de publicación', 'No hay ninguna entrada de este ejercicio.', 'No hay ningún documento de este ejercicio.']) c.que(deAna.includes(t), `el socio no lee «${t}»`);
    c.que((await a.inputValue('#asociacion-ejercicio')) === String(ESTE_ANO), 'no sale el año en curso');
    c.que(!deAna.includes('€'), 'aparece un importe');
  }
  c.que(!deNora.includes('Pendiente de publicación') && deNora.includes('además contenido para sus socios'), 'a quien no es socio no se le explica');
  c.que((await n.locator('.area-asociacion a[href="/area-penasagra/membresia"]').count()) === 1, 'sin enlace a Mi membresía');
  await Promise.all([revisar(a, 'sección vacía de un socio'), revisar(n, 'sección vacía sin cuota')]);
  await ir(a, `${SECCION}/999999999`, 'text=Esta publicación no existe');
  await revisar(a, 'publicación que no existe');
  await Promise.all([a.close(), n.close()]);
  c.fin('el socio lo lee en cada bloque y quien no lo es, solo que hay contenido para socios');
}

/** 2, 3 y 4: un acta en borrador, sus errores y su vista previa. */
async function borrador(panel, ana) {
  const c = comprobador('2 a 4 acta en borrador');
  const pg = await abrir(panel, PANEL, 'a:has-text("Crear publicación")');
  if (!previas) await revisar(pg, 'panel: sin publicaciones');
  await pg.click('a:has-text("Crear publicación")');
  await pg.waitForSelector('#publicacion-tipo');
  await pg.selectOption('#publicacion-tipo', 'documento');
  await pg.fill('#publicacion-extracto', 'Extracto que no se pierde');
  await boton(pg, 'Guardar borrador').click();
  c.que((await conFoco(pg, 'publicacion-titulo')) && (await textoDe(pg, '#publicacion-titulo-error')) === 'Escribe el título.', 'el título vacío no se dice en su campo');
  await pg.fill('#publicacion-titulo', ACTA);
  await pg.setInputFiles('#publicacion-archivo', { name: 'falso.pdf', mimeType: 'application/pdf', buffer: Buffer.from('esto no es un PDF') });
  await pg.waitForSelector('#publicacion-archivo-error');
  c.que(/PDF/.test(await textoDe(pg, '#publicacion-archivo-error')), 'no dice por qué se rechaza el archivo');
  c.que((await pg.inputValue('#publicacion-extracto')) === 'Extracto que no se pierde', 'se pierde lo escrito');
  await revisar(pg, 'panel: formulario con error');

  // SC-002: con lo escrito a mano, desde el formulario hasta que se ve.
  const reloj = Date.now();
  await pg.setInputFiles('#publicacion-archivo', archivoPdf('acta-ficticia.pdf'));
  await pg.waitForSelector('.area-track-archivo:has-text("acta-ficticia.pdf")');
  await pg.selectOption('#publicacion-categoria', 'acta');
  await pg.fill('#publicacion-ejercicio', String(ESTE_ANO));
  const id = await guardarBorrador(pg);
  const p = await enPanel(panel, id);
  c.que(p.estado === 'borrador' && p.audiencia === 'socios' && p.categoria === 'acta', `queda ${p.estado}, ${p.audiencia}, ${p.categoria}`);
  const estados = await Promise.all([`${API}/${id}`, `/api/area/archivos/${p.archivo.id}`].map((r) => estadoDe(ana, r)));
  c.que(estados.join() === '404,404', `para el socio, el borrador responde ${estados}`);
  c.que(!JSON.stringify((await pedir(ana, 'GET', API)).datos).includes(sufijo), 'la sección menciona el borrador');

  await pg.click('#publicacion-ver-vista');
  await pg.waitForSelector('.area-admin-vista .area-publicacion');
  c.que(await conFoco(pg, 'publicacion-vista'), 'la vista previa no recibe el foco');
  const vista = await textoDe(pg, '.area-admin-vista');
  for (const t of ['No está publicada', ACTA, 'Acta', `Ejercicio ${ESTE_ANO}`, 'Extracto que no se pierde', 'acta-ficticia.pdf']) c.que(vista.includes(t), `a la vista previa le falta «${t}»`);
  // Antes de descargar: después se añade el aviso de «descargado» para lectores de pantalla.
  const deVista = await textoDe(pg, '.area-admin-vista .area-publicacion');
  const [descarga] = await Promise.all([pg.waitForEvent('download'), pg.click('.area-admin-vista button:has-text("Descargar")')]);
  c.que((await readFile(await descarga.path())).equals(pdf('acta-ficticia.pdf')), 'el PDF de la vista previa no es el subido');
  await revisar(pg, 'panel: borrador con vista previa');
  await boton(pg, 'Cerrar la vista previa').click();
  c.que(await conFoco(pg, 'publicacion-ver-vista'), 'al cerrarla, el foco no vuelve a su botón');
  c.fin('los errores van en su campo, el socio no ve nada y la vista previa lo avisa');
  return { id, pg, archivo: p.archivo.id, deVista, reloj };
}

/** 5 y 6: publicar, leer, descargar, y el enlace copiado. */
async function publica(panel, ana, movil, nora, acta) {
  const c = comprobador('5 y 6 publicar y descargar');
  const { pg, id, archivo } = acta;
  await pg.locator('.area-admin-estado button:has-text("Publicar")').click();
  const dialogo = await textoDe(pg, '[role=dialog]');
  for (const t of ['La verán los socios con la cuota al día', 'acta-ficticia.pdf', 'datos personales']) c.que(dialogo.includes(t), `la confirmación no dice «${t}»`);
  await revisar(pg, 'panel: confirmar publicar');
  await aceptar(pg, 'Publicada. Ya se ve.');
  const sc002 = Date.now() - acta.reloj;
  await revisar(pg, 'panel: publicada');

  // SC-001: desde el inicio del área, a 360 px.
  const reloj = Date.now();
  const m = await abrir(movil, AREA, `a[href="${SECCION}"]`);
  await m.click(`a[href="${SECCION}"]`);
  await m.waitForSelector(`#publicacion-${id}`);
  const [descarga] = await Promise.all([m.waitForEvent('download'), m.click(`#publicacion-${id} button:has-text("Descargar")`)]);
  const sc001 = Date.now() - reloj;
  c.que((await readFile(await descarga.path())).equals(pdf('acta-ficticia.pdf')), 'el PDF descargado no es idéntico');
  c.que(descarga.suggestedFilename() === 'acta-ficticia.pdf', `se guarda como «${descarga.suggestedFilename()}»`);
  await m.click(`#publicacion-${id} h3 a`);
  await m.waitForSelector('.area-publicacion');
  c.que((await textoDe(m, '.area-publicacion')) === acta.deVista, 'el socio no ve lo mismo que la vista previa');
  await revisar(m, 'detalle de un acta');

  const copiado = `/api/area/archivos/${archivo}`;
  const clave = psql(`SELECT clave FROM archivos_privados WHERE id = ${archivo}`);
  const [nadie, ajena, medios, mediosSinCarpeta] = await Promise.all([fetch(base + copiado).then((r) => r.status), estadoDe(nora, copiado), fetch(`${base}/media/${clave}`).then((r) => r.status), fetch(`${base}/media/${clave.split('/').pop()}`).then((r) => r.status)]);
  c.que(nadie === 401 && ajena === 404 && medios === 404 && mediosSinCarpeta === 404, `el enlace copiado responde ${nadie}, ${ajena}, ${medios} y ${mediosSinCarpeta}`);
  c.que((await estadoDe(nora, `${API}/${id}`)) === 404, 'quien no es socio recibe el detalle');
  const cabeceras = (await ana.request.get(base + copiado)).headers();
  c.que(/attachment/.test(cabeceras['content-disposition']) && /no-store/.test(cabeceras['cache-control']), 'sin las cabeceras de un archivo privado');
  c.que(sc001 < 30000 && sc002 < 120000, 'SC-001 o SC-002 no se cumplen');
  c.fin(`el PDF llega idéntico y solo a su audiencia. SC-001: ${(sc001 / 1000).toFixed(1)} s; SC-002: ${(sc002 / 1000).toFixed(1)} s, sin contar lo que se tarda en escribir`);
  return m;
}

/** 7: retirar corta el acceso con la página abierta, y volver a publicar lo devuelve. */
async function retira(ana, m, acta) {
  const c = comprobador('7 retirar y volver a publicar');
  const { pg, id, archivo } = acta;
  await pg.locator('.area-admin-estado button:has-text("Retirar")').click();
  await enDialogo(pg).click();
  c.que(await conFoco(pg, 'motivo-texto'), 'sin motivo no se dice');
  await pg.fill('#motivo-texto', 'Motivo ficticio');
  await revisar(pg, 'panel: retirar');
  await aceptar(pg, 'Retirada. Ya no se ve.');
  c.que((await textoDe(pg, '.area-admin-estado')).includes('Motivo: Motivo ficticio'), 'la ficha no dice el motivo');
  await m.click('.area-publicacion button:has-text("Descargar")');
  await m.waitForSelector('text=Este documento ya no está disponible.');
  const [detalle, fichero] = await Promise.all([estadoDe(ana, `${API}/${id}`), estadoDe(ana, `/api/area/archivos/${archivo}`)]);
  c.que(detalle === 404 && fichero === 404, `retirada, responde ${detalle} y ${fichero}`);
  await m.reload({ waitUntil: 'networkidle' });
  await m.waitForSelector('text=Esta publicación no existe');
  c.que(!(await textoDe(await ir(m, SECCION, '.area-asociacion .area-formulario'), '.area-asociacion')).includes(ACTA), 'sigue en la lista');
  await revisar(pg, 'panel: retirada');
  await boton(pg, 'Volver a publicar').click();
  await aceptar(pg, 'Publicada. Ya se ve.');
  c.que((await estadoDe(ana, `/api/area/archivos/${archivo}`)) === 200, 'al volver a publicarla no se descarga');
  await m.close();
  c.fin('el detalle y el PDF dejan de responder con la página abierta, y vuelven');
}

/** 8: una entrada con foto, sin la ubicación de la original. */
async function boletin(panel, ana) {
  const c = comprobador('8 entrada con foto');
  const original = Buffer.from(enApi(CON_UBICACION), 'base64');
  if (!original.includes('CamaraInventada')) throw Error('la foto de prueba no lleva los datos que hay que quitar');
  const pg = await abrir(panel, `${PANEL}/nueva`, '#publicacion-tipo');
  await pg.fill('#publicacion-titulo', ENTRADA);
  await pg.fill('#publicacion-ejercicio', String(ESTE_ANO));
  await pg.fill('#publicacion-cuerpo', 'Primer párrafo ficticio.\n\nSegundo, con <b>marcas</b>.');
  await pg.setInputFiles('#publicacion-foto', { name: 'foto.jpg', mimeType: 'image/jpeg', buffer: original });
  await pg.waitForSelector('#publicacion-foto_alt');
  c.que(await pg.evaluate(() => document.querySelector('.area-foto-elegida img')?.naturalWidth > 0), 'la foto elegida no se ve en el formulario');
  c.que((await textoDe(pg, '.area-foto-elegida')) === '1200 × 1600 píxeles', `medidas: ${await textoDe(pg, '.area-foto-elegida')}`);
  await boton(pg, 'Guardar borrador').click();
  c.que(await conFoco(pg, 'publicacion-foto_alt'), 'no pide la descripción de la foto');
  await revisar(pg, 'panel: entrada con foto');
  await pg.fill('#publicacion-foto_alt', 'Foto ficticia');
  const id = await guardarBorrador(pg);
  await pg.locator('.area-admin-estado button:has-text("Publicar")').click();
  await aceptar(pg, 'Publicada. Ya se ve.');

  const a = await abrir(ana, `${SECCION}/${id}`, 'img[alt="Foto ficticia"]');
  const foto = await a.$eval('.area-publicacion-foto', (i) => [i.naturalWidth, i.naturalHeight, i.getAttribute('src')]);
  c.que(foto[0] === 1200 && foto[1] === 1600, `se entrega a ${foto[0]} × ${foto[1]}`);
  const entregada = await (await ana.request.get(base + foto[2])).body();
  for (const resto of ['Exif', 'CamaraInventada', 'GPS']) c.que(!entregada.includes(resto), `la foto conserva «${resto}»`);
  c.que((await textoDe(a, '.area-publicacion')).includes('con <b>marcas</b>.'), 'el texto se interpreta');
  await revisar(a, 'detalle de una entrada');
  c.que((await fetch(base + foto[2])).status === 401, 'la foto se ve sin sesión');
  await Promise.all([a.close(), pg.close()]);
  c.fin('enderezada, a 1.600 px como máximo y sin ningún dato de la original');
  return id;
}

const pon = async (pg, fila, concepto, importe) => {
  await pg.fill(`.area-partidas li:nth-child(${fila}) .area-campo:nth-child(1) input`, concepto);
  await pg.fill(`.area-partidas li:nth-child(${fila}) .area-campo:nth-child(2) input`, importe);
};

/** 9: los conceptos con el teclado, el reparto y uno por ejercicio. */
async function resumen(panel, ana) {
  const c = comprobador('9 resumen económico');
  const pg = await abrir(panel, `${PANEL}/nueva`, '#publicacion-tipo');
  await pg.selectOption('#publicacion-tipo', 'resumen_economico');
  await pg.fill('#publicacion-titulo', RESUMEN);
  await pg.fill('#publicacion-ejercicio', String(ESTE_ANO));
  await pon(pg, 1, 'Concepto ficticio A', '1.234,56');
  for (const [i, concepto, importe] of [[2, 'Concepto ficticio B', '10,123'], [3, 'Concepto ficticio C', '500'], [4, 'Sin gasto', '0']]) {
    await pg.click('#publicacion-partidas-anadir');
    c.que(await seCumple(pg, (n) => document.activeElement?.closest('.area-partidas li:last-child') && document.querySelectorAll('.area-partidas li').length === n, i), 'al añadir, el foco no va a la fila nueva');
    await pon(pg, i, concepto, importe);
  }
  await boton(pg, 'Guardar borrador').click();
  await pg.waitForSelector('.area-partidas .area-error-campo');
  c.que(await seCumple(pg, () => document.activeElement?.getAttribute('aria-invalid') === 'true' && document.activeElement.value === '10,123'), 'el foco no va al importe que está mal');
  await revisar(pg, 'panel: resumen con error');
  await pon(pg, 2, 'Concepto ficticio B', '265,44');
  c.que((await textoDe(pg, '.area-partidas-pie')).includes('Total: 2.000,00 €'), `total: ${await textoDe(pg, '.area-partidas-pie')}`);
  // Con el teclado: el tercero sube al principio y el foco lo acompaña.
  await pg.focus('.area-partidas li:nth-child(3) [aria-label^="Subir"]');
  await pg.keyboard.press('Enter');
  c.que(await seCumple(pg, () => document.activeElement?.closest('.area-partidas li:nth-child(2)') && document.activeElement.getAttribute('aria-label') === 'Subir «Concepto ficticio C»'), 'al subir, el foco no acompaña al concepto');
  await pg.keyboard.press('Enter');
  c.que(await seCumple(pg, () => document.activeElement?.getAttribute('aria-label') === 'Bajar «Concepto ficticio C»'), 'arriba del todo se pierde el foco');
  const id = await guardarBorrador(pg);
  const guardado = await enPanel(panel, id);
  c.que(JSON.stringify(guardado.partidas.map((p) => p.importe_centimos)) === '[50000,123456,26544,0]' && guardado.total_centimos === 200000, `se guarda ${JSON.stringify(guardado.partidas)}`);
  c.que((await pg.inputValue('.area-partidas li:nth-child(2) .area-campo:nth-child(2) input')) === '1.234,56', 'el importe no vuelve igual');
  c.que((await pedir(ana, 'GET', API)).datos.resumen === null, 'el borrador se ve');
  await pg.locator('.area-admin-estado button:has-text("Publicar")').click();
  await aceptar(pg, 'Publicada. Ya se ve.');

  const a = await abrir(ana, SECCION, '.area-reparto-anillo');
  const tabla = await textoDe(a, '.area-reparto table');
  for (const t of ['500,00 €25,0 %', '1.234,56 €61,7 %', '265,44 €13,3 %', '0,00 €0,0 %', 'Total2.000,00 €100 %']) c.que(tabla.replaceAll(' ', ' ').includes(t), `la tabla no dice «${t}»: ${tabla}`);
  c.que((await a.locator('.area-reparto-anillo path').count()) === 3, 'el anillo no tiene tres tramos');
  // La línea de cada fila, a la misma altura en sus tres celdas.
  const lineas = await a.$$eval('.area-reparto tbody tr', (trs) => trs.map((tr) => new Set([...tr.children].map((x) => Math.round(x.getBoundingClientRect().bottom * 10))).size));
  c.que(lineas.every((n) => n === 1), `las celdas de una fila no acaban a la vez: ${lineas}`);
  await revisar(a, 'sección con todo');
  await a.click('text=Ver el resumen completo');
  await a.waitForSelector('.area-publicacion .area-reparto');
  await revisar(a, 'detalle de un resumen');

  await ir(pg, `${PANEL}/nueva`, '#publicacion-tipo');
  await pg.selectOption('#publicacion-tipo', 'resumen_economico');
  await pg.fill('#publicacion-titulo', `Segundo ficticio ${sufijo}`);
  await pg.fill('#publicacion-ejercicio', String(ESTE_ANO));
  await pon(pg, 1, 'Único concepto', '10');
  const segundo = await guardarBorrador(pg);
  await pg.locator('.area-admin-estado button:has-text("Publicar")').click();
  await enDialogo(pg).click();
  await pg.waitForSelector('.area-admin-aviso-accion [role=alert]');
  c.que((await textoDe(pg, '.area-admin-aviso-accion')).includes(RESUMEN), `no dice cuál es el otro: ${await textoDe(pg, '.area-admin-aviso-accion')}`);
  c.que((await enPanel(panel, segundo)).estado === 'borrador', 'se publican dos del mismo año');
  await revisar(pg, 'panel: segundo resumen rechazado');
  await Promise.all([a.close(), pg.close()]);
  c.fin('importes al céntimo, orden con el teclado, tabla con su anillo y uno por ejercicio');
  return segundo;
}

/** 10 y «Ver más»: otro año, que queda en la dirección, con más entradas de las que caben. */
async function ejercicios(panel, ana) {
  const c = comprobador('10 cambiar de ejercicio y ver más');
  const otro = ESTE_ANO - 2;
  for (let i = 1; i <= 12; i++) await publicada(panel, { tipo: 'boletin', titulo: `Número ${i} ficticio ${sufijo}`, fecha: `${otro}-03-${String(i).padStart(2, '0')}`, ejercicio: otro, cuerpo: 'Texto ficticio.' });
  await publicada(panel, { tipo: 'documento', categoria: 'estatutos', titulo: `Estatutos ficticios ${sufijo}`, fecha: `${otro}-01-01`, cuerpo: 'Texto ficticio.' });
  const a = await abrir(ana, SECCION, '#asociacion-ejercicio');
  c.que((await textoDe(a, '.area-asociacion')).includes('Estatutos ficticios'), 'los estatutos no salen este año');
  await a.focus('#asociacion-ejercicio');
  await a.selectOption('#asociacion-ejercicio', String(otro));
  await a.waitForSelector('text=Número 12 ficticio');
  c.que(await conFoco(a, 'asociacion-ejercicio'), 'al cambiar de año se pierde el foco');
  c.que(a.url().endsWith(`?ejercicio=${otro}`), `la dirección es ${a.url()}`);
  await a.reload({ waitUntil: 'networkidle' });
  await a.waitForSelector('text=Número 12 ficticio');
  const t = await textoDe(a, '.area-asociacion');
  c.que(t.includes('Pendiente de publicación') && !t.includes('€') && t.includes('Estatutos ficticios'), 'en otro año no lee lo que toca');
  const titulos = () => a.$$eval('section[aria-labelledby="asociacion-boletin"] h3', (hs) => hs.map((h) => Number(/\d+/.exec(h.textContent)[0])));
  c.que((await titulos()).join() === '12,11,10,9,8,7,6,5,4,3', `orden: ${await titulos()}`);
  await a.route(`**${API}/publicaciones?**`, (r) => r.abort());
  await boton(a, 'Ver más').click();
  await a.waitForSelector('section[aria-labelledby="asociacion-boletin"] [role=alert]');
  await revisar(a, 'ver más con error');
  await a.unroute(`**${API}/publicaciones?**`);
  await boton(a, 'Ver más').click();
  await a.waitForSelector('text=Número 1 ficticio');
  c.que((await titulos()).join() === '12,11,10,9,8,7,6,5,4,3,2,1', `tras ver más: ${await titulos()}`);
  c.que(await seCumple(a, () => document.activeElement?.textContent.startsWith('Número 2 ficticio')), 'el foco no va a la primera nueva');
  c.que((await boton(a, 'Ver más').count()) === 0, 'sigue «Ver más» sin que quede nada');
  await ir(a, `${SECCION}?ejercicio=2099`, '.area-asociacion .area-formulario');
  c.que(!a.url().includes('ejercicio') && (await a.inputValue('#asociacion-ejercicio')) === String(ESTE_ANO), 'un año sin nada no lleva al de por defecto');
  await a.close();
  c.fin('se conserva al recargar, lo que no hay se dice y «Ver más» añade sin repetir');
}

/** 11: abrirlo a todas las cuentas se confirma, y es lo único que ve quien no es socio. */
async function abierto(panel, nora) {
  const c = comprobador('11 para todas las cuentas');
  const antes = JSON.stringify((await pedir(nora, 'GET', API)).datos);
  const pg = await abrir(panel, `${PANEL}/nueva`, '#publicacion-tipo');
  await pg.selectOption('#publicacion-tipo', 'documento');
  await pg.fill('#publicacion-titulo', ABIERTO);
  await pg.selectOption('#publicacion-categoria', 'memoria');
  await pg.fill('#publicacion-ejercicio', String(ESTE_ANO));
  await pg.selectOption('#publicacion-audiencia', 'cuentas');
  await pg.setInputFiles('#publicacion-archivo', archivoPdf('memoria-ficticia.pdf'));
  await pg.waitForSelector('.area-track-archivo');
  c.que((await textoDe(pg, '#publicacion-archivo-ayuda')).includes('también quien no es socio'), 'la ayuda no dice quién podrá descargarlo');
  const id = await guardarBorrador(pg);
  await pg.locator('.area-admin-estado button:has-text("Publicar")').click();
  await enDialogo(pg).click();
  c.que((await conFoco(pg, 'publicar-confirma')) && (await enPanel(panel, id)).estado === 'borrador', 'se publica sin confirmarlo');
  await revisar(pg, 'panel: confirmar para todas las cuentas');
  await pg.check('#publicar-confirma');
  await aceptar(pg, 'Publicada. Ya se ve.');
  const n = await abrir(nora, SECCION, `#publicacion-${id}`);
  const t = await textoDe(n, '.area-asociacion');
  c.que(t.includes('además contenido para sus socios') && !t.includes('Pendiente de publicación') && !t.includes('€'), 'quien no es socio no lee lo que toca');
  const { datos } = await pedir(nora, 'GET', API);
  const vistos = [...datos.boletin.elementos, ...datos.documentos.elementos].map((p) => p.titulo).filter((x) => x.includes(sufijo));
  c.que(vistos.join() === ABIERTO && datos.resumen === null, `ve ${vistos.join(', ')}`);
  c.que(!antes.includes(sufijo) && !JSON.stringify(datos.ejercicios).includes(String(ESTE_ANO - 2)), 'los ejercicios le dicen que hay algo reservado');
  const [descarga] = await Promise.all([n.waitForEvent('download'), n.click(`#publicacion-${id} button:has-text("Descargar")`)]);
  c.que((await readFile(await descarga.path())).equals(pdf('memoria-ficticia.pdf')), 'no puede descargar lo abierto');
  await revisar(n, 'sección sin cuota');
  await Promise.all([n.close(), pg.close()]);
  c.fin('se confirma, y quien no es socio ve solo eso y la explicación de la cuota');
}

/** 12: corregir una publicada, ampliar su audiencia y dos ediciones a la vez. */
async function corrige(panel, ana, acta) {
  const c = comprobador('12 corregir lo publicado');
  const { id, archivo } = acta;
  const [uno, dos] = await Promise.all([abrir(panel, `${PANEL}/${id}`, '#publicacion-titulo'), abrir(panel, `${PANEL}/${id}`, '#publicacion-titulo')]);
  c.que((await textoDe(uno, '.area-admin-formulario')).includes('los cambios se verán en cuanto los guardes'), 'no avisa de que está publicada');
  await uno.fill('#publicacion-titulo', `${ACTA} corregida`);
  await uno.locator('.area-admin-estado button:has-text("Retirar")').click();
  c.que((await uno.locator('[role=dialog]').count()) === 0 && (await textoDe(uno, '.area-admin-aviso-accion')).includes('cambios sin guardar'), 'retira sin avisar de lo que no se ha guardado');
  await uno.setInputFiles('#publicacion-archivo', archivoPdf('acta-corregida.pdf'));
  await uno.waitForSelector('.area-track-archivo:has-text("acta-corregida.pdf")');
  await uno.selectOption('#publicacion-audiencia', 'cuentas');
  await boton(uno, 'Guardar los cambios').click();
  c.que(await conFoco(uno, 'publicacion-confirma'), 'amplía la audiencia sin confirmarlo');
  await revisar(uno, 'panel: ampliar la audiencia');
  await uno.selectOption('#publicacion-audiencia', 'socios');
  await boton(uno, 'Guardar los cambios').click();
  await uno.waitForSelector('text=Cambios guardados. Ya se ven.');
  c.que((await pedir(ana, 'GET', `${API}/${id}`)).datos.titulo === `${ACTA} corregida`, 'el socio no ve la corrección');
  c.que((await estadoDe(ana, `/api/area/archivos/${archivo}`)) === 404, 'el enlace al PDF anterior sigue valiendo');

  await dos.fill('#publicacion-titulo', `${ACTA} pisada`);
  await boton(dos, 'Guardar los cambios').click();
  await dos.waitForSelector('.area-admin-formulario .error-message');
  c.que((await dos.inputValue('#publicacion-titulo')) === `${ACTA} pisada`, 'el conflicto borra lo escrito');
  c.que((await enPanel(panel, id)).titulo === `${ACTA} corregida`, 'la segunda edición pisa la primera');
  await revisar(dos, 'panel: conflicto');
  await boton(dos, 'Recargar').click();
  await dos.waitForFunction((t) => document.querySelector('#publicacion-titulo')?.value === t, `${ACTA} corregida`);

  await dos.selectOption('#publicacion-categoria', '');
  await boton(dos, 'Guardar los cambios').click();
  c.que(await conFoco(dos, 'publicacion-categoria'), 'deja quitar algo obligatorio');
  await Promise.all([uno.close(), dos.close()]);
  c.fin('se ve al guardar, el PDF anterior deja de servir y la segunda edición no pisa la primera');
}

/** 13: borrar un borrador y una retirada, con sus archivos. */
async function borra(panel, segundo, entrada) {
  const c = comprobador('13 borrar');
  const p = await enPanel(panel, entrada);
  const clave = psql(`SELECT clave FROM archivos_privados WHERE id = ${p.foto.id}`);
  c.que(enApi(DISCO).includes(clave), 'la foto no está en el disco');
  c.que((await pedir(panel, 'DELETE', `${API_PANEL}/publicaciones/${entrada}?version=${p.version}`)).estado === 409, 'se borra una publicada');
  await exigir(panel, 'POST', `${API_PANEL}/publicaciones/${entrada}/retirar`, { version: p.version, motivo: 'Motivo ficticio' });
  await Promise.all(
    [segundo, entrada].map(async (id) => {
      const pg = await abrir(panel, `${PANEL}/${id}`, '#publicacion-ver-vista');
      await pg.locator('.area-admin-estado button:has-text("Borrar")').click();
      if (id === entrada) await revisar(pg, 'panel: borrar');
      await enDialogo(pg).click();
      await pg.waitForURL(`**${PANEL}`);
      c.que((await pedir(panel, 'GET', `${API_PANEL}/publicaciones/${id}`)).estado === 404, 'sigue existiendo');
      await pg.close();
    }),
  );
  c.que(!enApi(DISCO).includes(clave) && psql(`SELECT count(*) FROM archivos_privados WHERE id = ${p.foto.id}`) === '0', 'la foto sigue guardada');
  c.fin('un borrador y una retirada, con sus archivos; una publicada no se deja');
}

/** La lista con sus filtros y la auditoría. */
async function listado(panel) {
  const c = comprobador('lista del panel');
  const pg = await abrir(panel, PANEL, '.admin-table tbody tr');
  await revisar(pg, 'panel: publicaciones');
  await pg.fill('input[type=search]', sufijo);
  await pg.selectOption('select[aria-label="Tipo"]', 'boletin');
  await pg.waitForURL(/tipo=boletin/);
  await pg.waitForFunction(() => [...document.querySelectorAll('.admin-table tbody tr')].every((f) => f.textContent.includes('Boletín interno')));
  c.que((await pg.locator('.admin-table tbody tr').count()) === 12, `con el filtro salen ${await pg.locator('.admin-table tbody tr').count()}`);
  await pg.reload({ waitUntil: 'networkidle' });
  c.que((await pg.inputValue('select[aria-label="Tipo"]')) === 'boletin' && (await pg.inputValue('input[type=search]')) === sufijo, 'los filtros no quedan en la dirección');
  await pg.selectOption('select[aria-label="Estado"]', 'retirada');
  await pg.waitForSelector('text=No hay publicaciones que coincidan.');
  await ir(pg, '/admin/area-penasagra/auditoria', '.admin-table');
  const auditoria = await textoDe(pg, '.admin-table');
  for (const t of ['Publicación creada', 'Publicación modificada', 'Publicada en Asociación', 'Publicación retirada', 'Publicación borrada']) c.que(auditoria.includes(t), `la auditoría no dice «${t}»`);
  c.que(!auditoria.includes(sufijo), 'la auditoría lleva el texto de una publicación');
  await revisar(pg, 'panel: auditoría con publicaciones');
  await ir(pg, `${PANEL}/999999`, 'text=Esta publicación no existe.');
  await pg.close();
  c.fin('filtros en la dirección y las cinco acciones en la auditoría, sin su texto');
}

/** Los estados de error y de sesión, también mientras se escribe. */
async function errores(panel, ana, id) {
  const c = comprobador('error y sesión caducada');
  await Promise.all([
    (async () => {
      const pg = await ana.newPage();
      for (const [ruta, api] of [[`${SECCION}?ejercicio=${ESTE_ANO}`, `${API}?ejercicio=${ESTE_ANO}`], [`${SECCION}/${id}`, `${API}/${id}`]]) {
        const esa = (u) => u.pathname + u.search === api;
        await pg.route(esa, (r) => r.abort());
        await ir(pg, ruta, 'button:has-text("Reintentar")');
        await revisar(pg, `${ruta.includes('?') ? 'sección' : 'detalle'} con error`);
        await pg.unroute(esa);
        await boton(pg, 'Reintentar').click();
        await pg.waitForSelector('.area-publicacion, .area-publicaciones');
        await pg.route(esa, (r) => r.fulfill({ status: 401, json: { error: 'Sesión no válida.' } }));
        await ir(pg, ruta, 'main a[href*="/acceso"]');
        c.que((await pg.getAttribute('main a[href*="/acceso"]', 'href')).endsWith(encodeURIComponent(ruta)), `al volver a entrar no regresa a ${ruta}`);
        await pg.unroute(esa);
      }
      await pg.close();
    })(),
    (async () => {
      const pg = await panel.newPage();
      await pg.route(`**${API_PANEL}/publicaciones?**`, (r) => r.abort());
      await ir(pg, PANEL, 'button:has-text("Reintentar")');
      await pg.unroute(`**${API_PANEL}/publicaciones?**`);
      await boton(pg, 'Reintentar').click();
      await pg.waitForSelector('.area-admin-paginacion');
      await ir(pg, `${PANEL}/${id}`, '#publicacion-titulo');
      await pg.fill('#publicacion-extracto', 'Lo escrito con la sesión caducada');
      // La vista previa está al lado del formulario: no puede llevárselo por delante (024, T029).
      const previa = `**${API_PANEL}/publicaciones/${id}/vista-previa`;
      await pg.route(previa, (r) => r.fulfill({ status: 401, json: { error: 'Sesión no válida.' } }));
      await pg.click('#publicacion-ver-vista');
      await pg.waitForSelector('.area-admin-vista .error-message:has-text("Tu sesión ha caducado.")');
      c.que((await pg.inputValue('#publicacion-extracto')) === 'Lo escrito con la sesión caducada', 'la vista previa borra lo escrito');
      await pg.unroute(previa);
      await boton(pg, 'Reintentar').click();
      await pg.waitForSelector('.area-admin-vista-titulo');
      const esa = `**${API_PANEL}/publicaciones/${id}`;
      await pg.route(esa, (r) => (r.request().method() === 'PATCH' ? r.fulfill({ status: 401, json: { error: 'Sesión no válida.' } }) : r.continue()));
      await boton(pg, 'Guardar los cambios').click();
      await pg.waitForSelector('a:has-text("Volver a entrar")');
      c.que((await pg.inputValue('#publicacion-extracto')) === 'Lo escrito con la sesión caducada' && (await pg.getAttribute('#envio-volver-a-entrar', 'href')) === '/admin', 'la sesión caducada borra lo escrito');
      await revisar(pg, 'panel: sesión caducada al escribir');
      await pg.unroute(esa);
      await boton(pg, 'Guardar los cambios').click();
      await pg.waitForSelector('text=Cambios guardados. Ya se ven.');
      await pg.close();
    })(),
  ]);
  c.fin('el reintento, la vuelta al mismo sitio y lo escrito, que no se pierde');
}

/** 14: nada de esto sale en la web pública. */
async function publico(antes) {
  const c = comprobador('14 la web pública');
  c.que((await contenidoPublico()) === antes, '/api/content cambia');
  const ctx = await nuevoContexto();
  await Promise.all(
    ['/noticias', '/solidaridad'].map(async (ruta) => {
      const pg = await abrir(ctx, ruta, 'main, #root > *');
      c.que(!(await pg.content()).includes(sufijo), `${ruta} contiene algo de la sección`);
    }),
  );
  await ctx.close();
  c.fin('/api/content idéntico, y /noticias y /solidaridad sin nada de la sección');
}

/** Con el área apagada no existe nada de esto. */
async function apagada(ana, id) {
  const c = comprobador('área apagada');
  await recrearApi({ AREA_ACTIVA: 'no' });
  const panel = await contextoPanel();
  for (const [ctx, ruta] of [[panel, `${API_PANEL}/publicaciones`], [panel, `${API_PANEL}/publicaciones/${id}`], [panel, `${API_PANEL}/publicaciones/${id}/vista-previa`], [ana, API], [ana, `${API}/${id}`], [ana, `${API}/publicaciones?tipo=boletin&ejercicio=${ESTE_ANO}`]]) c.que((await estadoDe(ctx, ruta)) === 404, `${ruta} no da 404`);
  await panel.close();
  await recrearApi();
  c.fin('404 en el área y en el panel');
}

// ── Pasada ───────────────────────────────────────────────────────────────────────────────────

try {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) throw Error('faltan ADMIN_USUARIO y ADMIN_PASSWORD');
  const publicoAntes = await contenidoPublico();
  const [cuentas, panel] = await Promise.all([Promise.all(['Ana', 'Nora'].map(crearCuenta)), contextoPanel()]);
  await hacerSocio(panel, cuentas[0]);
  const [ana, movil, nora] = await Promise.all([contextoArea(cuentas[0]), contextoArea(cuentas[0], 360), contextoArea(cuentas[1])]);
  // Un borrador no se ve: la sección sigue vacía mientras se crea.
  const [acta] = await Promise.all([borrador(panel, ana), vacia(ana, nora)]);
  const m = await publica(panel, ana, movil, nora, acta);
  await retira(ana, m, acta);
  await acta.pg.close();
  const [entrada, segundo] = await Promise.all([boletin(panel, ana), resumen(panel, ana)]);
  await ejercicios(panel, ana);
  await abierto(panel, nora);
  await corrige(panel, ana, acta);
  await borra(panel, segundo, entrada);
  await Promise.all([listado(panel), errores(panel, ana, acta.id), publico(publicoAntes)]);
  await apagada(ana, acta.id);
  if (accesibilidad.length) fallo(`15 accesibilidad y desbordamiento:\n  ${[...new Set(accesibilidad)].join('\n  ')}`);
  else ok(`15 axe 0 y sin desbordamiento en ${vistas} vistas`);
  if (externas.size) fallo(`peticiones a otros orígenes: ${[...externas].join(', ')}`);
  if (erroresJs.length) fallo(`errores de JavaScript: ${erroresJs.join(' | ')}`);
} catch (e) {
  fallo(`recorrido interrumpido: ${e.stack ?? e}`);
} finally {
  try {
    if (apiCambiada) await recrearApi();
    limpiar();
    await browser.close();
    await limpiarMailpit();
    const recuento = psql(RECUENTO);
    if (recuento !== recuentoPrevio) fallo(`limpieza: queda «${recuento}» y había «${recuentoPrevio}»`);
    else if (enApi(DISCO) !== discoPrevio) fallo('limpieza: el disco no queda como estaba');
    else ok('datos como estaban: cuentas, publicaciones, archivos y disco, auditoría, correos, sesiones, contador y límites');
  } catch (e) {
    fallo(`limpieza: ${e.message}`);
  }
  console.log(`Tiempo: ${Math.round((Date.now() - comienzo) / 1000)} s.`);
}
