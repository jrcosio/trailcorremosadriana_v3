// Feature 021 · Biblioteca de rutas: recorridos a través de Caddy (specs/021-rutas/quickstart.md).
// Uso (desde frontend/, con el Compose de desarrollo en marcha y la migración 0019 aplicada):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-rutas.mjs [url-base]
//   Con CAPTURAS=<carpeta> guarda además cada vista a 360 y 1440 px, para revisarlas a ojo.
//
// Todo es local y ficticio: cinco cuentas inventadas, sus rutas, una quedada y tres tracks. Comprueba
// los dieciséis puntos del quickstart y, además, el error con «Reintentar», la sesión que caduca a
// medio rellenar, llegar desde la ficha de una ruta y el área apagada. Mide SC-001 y SC-002. Deja los
// datos como estaban: cuentas, rutas, quedadas, archivos (también en el disco), auditoría y sesiones.
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { delimiter, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ANCHOS, abrirModulos, fallo, navegador, ok } from './comun.mjs';

const base = process.argv[2] ?? 'http://localhost:8080';
const origen = new URL(base).origin;
const raiz = fileURLToPath(new URL('../..', import.meta.url));
const sufijo = Date.now().toString(36);
const PASSWORD = 'una frase de prueba larga';
const ETIQUETAS_AXE = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const ADMIN = process.env.ADMIN_USUARIO ?? '';
const CAPTURAS = process.env.CAPTURAS ?? '';
if (CAPTURAS) mkdirSync(CAPTURAS, { recursive: true });
const comienzo = Date.now();

const PANEL = '/admin/area-penasagra';
const AGENDA = '/area-penasagra/entrenamientos';
const RUTAS = `${AGENDA}/rutas`;
const API = '/api/area/rutas';
const API_PANEL = '/api/admin/area/rutas';
const APELLIDOS = 'Prueba Peñasagra';
const TITULO = `Senda ficticia ${sufijo}`;
const WIKILOC = 'https://es.wikiloc.com/rutas-senderismo/inventada-1';

/** Unos 11 km con una subida y su bajada, o un ida y vuelta corto y llano. */
function gpx(nombre, puntos, cima) {
  const trazo = Array.from({ length: puntos }, (_, i) => `<trkpt lat="${(43.2 + i * 0.001).toFixed(4)}" lon="-4.4"><ele>${Math.round(200 + cima * (1 - Math.abs((2 * i) / (puntos - 1) - 1)))}</ele></trkpt>`);
  return Buffer.from(`<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="prueba" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>${nombre} ${sufijo}</name><trkseg>${trazo.join('')}</trkseg></trk></gpx>\n`);
}
const TRACK = gpx('Track ficticio', 101, 600);
const TRACK_NUEVO = gpx('Track corregido', 41, 100);
const archivo = (name, buffer) => ({ name, mimeType: 'application/octet-stream', buffer });

const correoDe = (n) => `${n.toLowerCase()}-${sufijo}@example.test`;
const literal = (texto) => `'${String(texto).replaceAll("'", "''")}'`;
const patronCorreo = literal(`%-${sufijo}@example.test`);
/** Hora peninsular dentro de esos días, como la escribe un campo de fecha y hora. */
const enDias = (dias) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid', dateStyle: 'short', timeStyle: 'short' }).format(Date.now() + dias * 86400000).replace(' ', 'T');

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

abrirModulos('entrenamientos'); // 025: al instalar nace cerrado
const TABLAS = ['cuentas', 'socios', 'anualidades', 'carnets', 'designaciones_organizador', 'rutas', 'quedadas', 'archivos_privados', 'archivos', 'auditoria', 'correos', 'avisos', 'sesiones', 'sesiones_cuenta', 'tokens_cuenta'];
const RECUENTO = `SELECT concat_ws(' ', ${TABLAS.map((t) => `(SELECT count(*) FROM ${t})`).join(', ')}, (SELECT valor FROM contadores WHERE nombre = 'socios'))`;
const DISCO = "import pathlib; r = pathlib.Path('/data/media'); print(*sorted(str(p.relative_to(r)) for p in r.rglob('*') if p.is_file()), sep='\\n')";
const recuentoPrevio = psql(RECUENTO);
const discoPrevio = enApi(DISCO);
const clavesPrevias = new Set(lista('SELECT clave FROM limites_login'));
const [auditoriaPrevia, sesionPrevia, archivoPrevio, contadorPrevio, rutasPrevias] = psql("SELECT (SELECT coalesce(max(id), 0) FROM auditoria), (SELECT coalesce(max(id), 0) FROM sesiones), (SELECT coalesce(max(id), 0) FROM archivos_privados), (SELECT valor FROM contadores WHERE nombre = 'socios'), (SELECT count(*) FROM rutas)").split('|').map(Number);

function borrarLimites() {
  const nuevas = lista('SELECT clave FROM limites_login').filter((c) => !clavesPrevias.has(c));
  if (nuevas.length) psql(`DELETE FROM limites_login WHERE clave IN (${nuevas.map(literal).join(',')})`);
  return nuevas.length;
}

/** Los tracks de esta pasada: de sus cuentas o subidos por el administrador temporal desde que empezó. */
const NUESTROS = `subido_por_cuenta IN (SELECT id FROM cuentas WHERE correo LIKE ${patronCorreo}) OR (id > ${archivoPrevio} AND subido_por_admin = (SELECT id FROM administradores WHERE usuario = ${literal(ADMIN)}))`;
function limpiar() {
  const objetos = lista(`SELECT clave FROM archivos_privados WHERE ${NUESTROS}`);
  psql(
    [
      'BEGIN',
      `CREATE TEMP TABLE c021 AS SELECT id FROM cuentas WHERE correo LIKE ${patronCorreo}`,
      `CREATE TEMP TABLE r021 AS SELECT id FROM rutas WHERE titulo LIKE ${literal(`%${sufijo}%`)}`,
      `CREATE TEMP TABLE q021 AS SELECT id FROM quedadas WHERE titulo LIKE ${literal(`%${sufijo}%`)}`,
      `CREATE TEMP TABLE a021 AS SELECT id FROM archivos_privados WHERE ${NUESTROS}`,
      'CREATE TEMP TABLE s021 AS SELECT id FROM socios WHERE cuenta_id IN (SELECT id FROM c021)',
      `DELETE FROM auditoria WHERE id > ${auditoriaPrevia} AND ((entidad = 'ruta' AND entidad_id IN (SELECT id::text FROM r021)) OR (entidad = 'quedada' AND entidad_id IN (SELECT id::text FROM q021)) OR (entidad = 'cuenta' AND entidad_id IN (SELECT id::text FROM c021)) OR (entidad = 'socio' AND entidad_id IN (SELECT id::text FROM s021)) OR (actor_tipo = 'cuenta' AND actor_id IN (SELECT id FROM c021)))`,
      'DELETE FROM quedadas WHERE id IN (SELECT id FROM q021)',
      'DELETE FROM rutas WHERE id IN (SELECT id FROM r021)',
      'DELETE FROM archivos_privados WHERE id IN (SELECT id FROM a021)',
      'DELETE FROM designaciones_organizador WHERE cuenta_id IN (SELECT id FROM c021)',
      // El trabajador puede haber dejado ya el aviso del alta (feature 017): se retira antes que su cuota.
      'DELETE FROM avisos WHERE cuenta_id IN (SELECT id FROM c021)',
      'DELETE FROM carnets WHERE socio_id IN (SELECT id FROM s021)',
      'DELETE FROM anualidades WHERE socio_id IN (SELECT id FROM s021)',
      'DELETE FROM socios WHERE id IN (SELECT id FROM s021)',
      `DELETE FROM correos WHERE cuenta_id IN (SELECT id FROM c021) OR destinatario LIKE ${patronCorreo}`,
      'DELETE FROM sesiones_cuenta WHERE cuenta_id IN (SELECT id FROM c021)',
      'DELETE FROM tokens_cuenta WHERE cuenta_id IN (SELECT id FROM c021)',
      'DELETE FROM cuentas WHERE id IN (SELECT id FROM c021)',
      `DELETE FROM sesiones WHERE id > ${sesionPrevia} AND administrador_id = (SELECT id FROM administradores WHERE usuario = ${literal(ADMIN)})`,
      `UPDATE contadores SET valor = ${contadorPrevio} WHERE nombre = 'socios'`,
      'COMMIT',
    ].join('; '),
  );
  if (objetos.length) enApi('import sys; from app.core.config import get_settings; from app.storage import crear_almacenamiento; a = crear_almacenamiento(get_settings()); [a.borrar(c) for c in sys.argv[1:]]', ...objetos);
  return borrarLimites();
}

// ── Navegador ────────────────────────────────────────────────────────────────────────────────

const browser = await navegador();
const externas = new Set();
const erroresJs = [];

async function nuevoContexto(ancho = 1440) {
  const ctx = await browser.newContext({ viewport: { width: ancho, height: 900 }, acceptDownloads: true });
  ctx.on('request', (r) => {
    const u = new URL(r.url());
    if (u.origin !== origen && !['data:', 'blob:'].includes(u.protocol)) externas.add(u.origin);
  });
  ctx.on('page', (pg) => pg.on('pageerror', (e) => erroresJs.push(e.message)));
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
  // Otto no quiere figurar en listados: su ruta sale como de la organización (FR-007).
  return { id: numero(`UPDATE cuentas SET correo_verificado_en = now(), visible_en_listados = ${nombre !== 'Otto'} WHERE correo = ${literal(correo)} RETURNING id`), correo, nombre };
}

/** Una cuota de cortesía desde el panel, como la registra la asociación. */
const hacerSocio = (panel, cuenta) => exigir(panel, 'POST', `/api/admin/area/cuentas/${cuenta.id}/anualidades`, { plan: 'base', origen: 'cortesia', importe_centimos: 0, motivo: 'Verificación 021', inicio_previsto: null });

const datosRuta = (titulo, cambios = {}) => ({ titulo: `${titulo} ${sufijo}`, descripcion: 'De un sitio inventado a otro.', punto_salida: 'Plaza inventada', distancia_km: 8, desnivel_m: 200, dificultad: 'baja', wikiloc_url: null, gpx_id: null, ...cambios });

const contenidoPublico = async () => JSON.stringify((await (await fetch(`${base}/api/content`)).json()).data);
const idDe = (pg) => Number(new URL(pg.url()).pathname.split('/').pop());
const valores = (pg, campos) => Promise.all(campos.map((x) => pg.inputValue(`#${x}`)));

async function descargado(pg) {
  const bajada = pg.waitForEvent('download');
  await boton(pg, 'Descargar GPX').click();
  const d = await bajada;
  return { nombre: d.suggestedFilename(), bytes: await readFile(await d.path()) };
}

// ── Recorridos ───────────────────────────────────────────────────────────────────────────────

/** 1: sin rutas, y a quién no le corresponde verlas. */
async function vacia(ana, nora, olga) {
  const c = comprobador('1 sin rutas');
  await Promise.all([
    (async () => {
      const pg = await abrir(ana, AGENDA, `.area-pestanas a[href="${RUTAS}"]`);
      await revisar(pg, 'agenda con la pestaña de rutas');
      await pg.click(`.area-pestanas a[href="${RUTAS}"]`);
      await pg.waitForSelector('.area-pestanas a[aria-current="page"]:has-text("Rutas")');
      if (!rutasPrevias) await pg.waitForSelector('text=Todavía no hay rutas');
      c.que((await pg.locator('text=Crear ruta').count()) === 0 && (await pg.locator('#rutas-mias').count()) === 0, 'a una socia le ofrece crear rutas o «Mis rutas»');
      await revisar(pg, 'biblioteca vacía');
      await pg.close();
    })(),
    (async () => {
      const pg = await abrir(nora, AGENDA, '.area-pestanas');
      c.que((await pg.locator(`a[href="${RUTAS}"]`).count()) === 0, 'sin cuota, la agenda enlaza con la biblioteca');
      await ir(pg, RUTAS, 'text=La biblioteca de rutas es para los socios');
      c.que((await pg.locator('main a[href="/area-penasagra/membresia"]').count()) > 0, 'no enlaza con Mi membresía');
      await revisar(pg, 'biblioteca sin cuota');
      await ir(pg, `${RUTAS}/nueva`, 'text=No puedes crear rutas');
      await revisar(pg, 'crear sin designación');
      c.que((await pedir(nora, 'POST', API, datosRuta('No'))).estado === 403, 'la API le deja crear');
      await pg.close();
    })(),
    (async () => {
      const pg = await abrir(olga, `${RUTAS}?ver=mias`, 'text=Todavía no has creado ninguna ruta');
      await revisar(pg, 'mis rutas vacías');
      await pg.close();
    })(),
  ]);
  c.fin('la biblioteca lo dice; sin cuota ni designación explica la cuota, y nadie crea sin designación');
}

/** 2, 3 y 4: crear una ruta desde un móvil, con sus errores y lo que propone el track. */
async function crea(olga) {
  const c = comprobador('2, 3 y 4 crear desde el móvil');
  const pg = await abrir(olga, RUTAS, `a[href="${RUTAS}/nueva"]`);
  await pg.setViewportSize({ width: 360, height: 740 });
  await pg.click(`a[href="${RUTAS}/nueva"]`);
  await pg.waitForSelector('#ruta-titulo');
  await boton(pg, 'Publicar la ruta').click();
  await pg.waitForSelector('#ruta-titulo-error');
  c.que(await espera(pg, 'ruta-titulo'), 'el foco no va al primer error');
  await revisar(pg, 'crear ruta con errores');

  await pg.fill('#ruta-titulo', TITULO);
  await pg.fill('#ruta-punto_salida', 'Plaza inventada, junto a la fuente');
  await pg.fill('#ruta-descripcion', 'Subida por la pista ficticia.\nBajada por el hayedo inventado.');
  await pg.fill('#ruta-wikiloc_url', 'https://wikiloc.com.otra-web.test/ruta');
  await pg.setInputFiles('#ruta-gpx', archivo('fotografía.gpx', Buffer.from('esto no es un track')));
  await pg.waitForSelector('#ruta-gpx-error');
  c.que((await textoDe(pg, '#ruta-gpx-error')).includes('GPX'), 'el rechazo del archivo no explica qué se espera');
  // 4: lo escrito no se pisa; se ofrece.
  await pg.fill('#ruta-distancia_km', '9');
  await pg.setInputFiles('#ruta-gpx', archivo('senda-ficticia.gpx', TRACK));
  await pg.waitForSelector('text=Track listo');
  c.que((await pg.inputValue('#ruta-distancia_km')) === '9', 'el track cambia la distancia escrita');
  const desnivel = Number(await pg.inputValue('#ruta-desnivel_m'));
  c.que(desnivel >= 540 && desnivel <= 660, `propone ${desnivel} m de desnivel y son 600`);
  c.que((await textoDe(pg, '.area-propuesta')).startsWith('Según el track: 11,1 km'), `no ofrece lo del track: ${await textoDe(pg, '.area-propuesta')}`);
  await revisar(pg, 'crear ruta con otra distancia');
  await boton(pg, 'Usar los datos del track').click();
  c.que((await pg.inputValue('#ruta-distancia_km')) === '11,1', 'no usa la distancia del track');
  c.que(await espera(pg, 'ruta-distancia_km'), 'al usar los datos del track se pierde el foco');
  c.que((await textoDe(pg, '.area-propuesta')).includes('salen del track'), 'no dice que los datos salen del track');
  await pg.selectOption('#ruta-dificultad', 'media');
  await boton(pg, 'Publicar la ruta').click();
  await pg.waitForSelector('#ruta-wikiloc_url-error');
  c.que(await espera(pg, 'ruta-wikiloc_url'), 'con un enlace de otra web, el foco no va al enlace');
  c.que((await pg.inputValue('#ruta-titulo')) === TITULO && (await pg.locator('.area-track-archivo:has-text("senda-ficticia.gpx")').count()) === 1, 'con un error se pierde lo escrito o el track');
  await pg.fill('#ruta-wikiloc_url', WIKILOC);
  await boton(pg, 'Publicar la ruta').click();
  await pg.waitForSelector('text=La ruta está publicada');
  await revisar(pg, 'ruta publicada');
  await pg.click('text=Ver la ficha');
  await pg.waitForSelector('#titulo-tu-ruta');
  const id = idDe(pg);
  await revisar(pg, 'ficha de su autora');
  await pg.close();
  c.fin('errores en su campo sin perder lo escrito; el track propone 11,1 km y el desnivel, y respeta lo ya escrito');
  return id;
}

/** 5, 6 y 7: buscarla con los filtros, leerla y bajar el track. SC-001. */
async function consulta(id, otra, ana, nora) {
  const c = comprobador('5, 6 y 7 biblioteca, ficha y track');
  const desde = Date.now();
  const pg = await abrir(ana, RUTAS, `a[href="${RUTAS}/${id}"]`);
  await pg.setViewportSize({ width: 360, height: 740 });
  await pg.selectOption('#rutas-dificultad', 'media');
  await pg.locator(`a[href="${RUTAS}/${otra}"]`).waitFor({ state: 'detached' });
  await pg.selectOption('#rutas-distancia', '10-20');
  await pg.waitForFunction(() => document.querySelector('.area-rutas-total')?.textContent);
  await pg.click(`a[href="${RUTAS}/${id}"]`);
  await pg.waitForSelector('#titulo-ruta');
  const d = await descargado(pg);
  const segundos = Math.round((Date.now() - desde) / 1000);
  c.que(segundos < 30, `SC-001: tarda ${segundos} s`);
  c.que(d.nombre === 'senda-ficticia.gpx' && d.bytes.equals(TRACK), `el track descargado no es idéntico (${d.nombre})`);
  const ficha = await textoDe(pg, 'main');
  for (const t of ['junto a la fuente', 'hayedo inventado', '11,1 km', 'Distancia aproximada', 'Desnivel positivo aproximado', 'Media', 'Olga P.', 'entre 200 m y', 'Ver la ruta en Wikiloc', 'No hay ninguna quedada próxima']) c.que(ficha.includes(t), `la ficha no dice «${t}»`);
  c.que(!(await pg.content()).includes(APELLIDOS), 'sale el apellido entero de la autora');
  c.que((await pg.getAttribute(`a[href="${WIKILOC}"]`, 'rel')) === 'noopener noreferrer', 'Wikiloc sabría de dónde viene la visita');
  c.que((await pg.getAttribute('.area-altitud svg', 'aria-label')).includes('11,1 km'), 'el perfil no tiene nombre');
  c.que((await pg.locator('text=Retirar la ruta').count()) === 0 && (await pg.locator('text=Organizar una quedada').count()) === 0, 'una socia puede gestionarla o partir de ella');
  await revisar(pg, 'ficha de una ruta');

  // Los filtros quedan en la dirección: al recargar siguen, y se quitan sin perder el foco.
  await pg.goBack();
  await pg.waitForSelector(`a[href="${RUTAS}/${id}"]`);
  c.que(new URL(pg.url()).search === '?dificultad=media&distancia=10-20', `el filtro no queda en la dirección: ${pg.url()}`);
  await pg.reload();
  await pg.waitForSelector(`a[href="${RUTAS}/${id}"]`);
  c.que((await valores(pg, ['rutas-dificultad', 'rutas-distancia'])).join() === 'media,10-20', 'al recargar se pierde el filtro');
  await revisar(pg, 'biblioteca filtrada');
  await pg.selectOption('#rutas-distancia', 'mas-20');
  await pg.waitForSelector('text=Ninguna ruta cumple esos filtros');
  await revisar(pg, 'biblioteca sin coincidencias');
  await boton(pg, 'Quitar los filtros').click();
  await pg.waitForSelector(`a[href="${RUTAS}/${otra}"]`);
  c.que(new URL(pg.url()).search === '' && (await espera(pg, 'rutas-dificultad')), 'quitar los filtros no limpia la dirección o pierde el foco');
  const titulos = await pg.locator('.area-agenda h2').allTextContents();
  c.que(titulos.findIndex((t) => t.startsWith('Ábaco')) < titulos.findIndex((t) => t.startsWith('Senda')), `el orden no es el del español: ${titulos.join(' / ')}`);
  await revisar(pg, 'biblioteca');
  await ir(pg, `${RUTAS}/${otra}`, '#titulo-ruta');
  c.que((await textoDe(pg, '.area-dato:has(dt:text("La propuso")) dd')) === 'Organización' && !(await pg.content()).includes('Otto'), 'sin consentimiento sale quién la creó');
  await ir(pg, `${RUTAS}/999999999`, 'text=Esta ruta no existe');
  await revisar(pg, 'ruta que no existe');
  await pg.close();

  const track = numero(`SELECT gpx_id FROM rutas WHERE id = ${id}`);
  const clave = psql(`SELECT clave FROM archivos_privados WHERE id = ${track}`);
  const visita = await nuevoContexto();
  for (const [ctx, r, codigo] of [
    [visita, `/api/area/archivos/${track}`, 401],
    [visita, `${API}/${id}`, 401],
    [nora, `/api/area/archivos/${track}`, 404],
    [nora, `${API}/${id}`, 403],
    [ana, `/media/${clave}`, 404],
    [ana, `/media/${clave.split('/').pop()}`, 404],
  ]) {
    const { estado } = await pedir(ctx, 'GET', r);
    c.que(estado === codigo, `${r} da ${estado} y no ${codigo}`);
  }
  const vuelta = await abrir(visita, `${RUTAS}?dificultad=media`, 'input[type="password"]');
  c.que(new URL(vuelta.url()).searchParams.get('destino') === `${RUTAS}?dificultad=media`, `sin sesión no vuelve a la biblioteca filtrada: ${vuelta.url()}`);
  await visita.close();
  c.fin(`se filtra, se recarga y se quita; ficha completa con la autora abreviada, y track idéntico solo para quien puede (SC-001: ${segundos} s)`);
}

const DEL_RECORRIDO = ['quedada-recorrido', 'quedada-distancia_km', 'quedada-desnivel_m', 'quedada-dificultad'];

async function elegirRuta(pg, titulo) {
  await pg.locator('#quedada-ruta').click();
  await pg.locator(`button[aria-label="Elegir «${titulo}»"]`).click();
}

/** Con dos páginas simuladas: el foco va a la lista al cambiar de página y no se mueve al filtrar. */
async function paginasDelSelector(c, pg) {
  const deLaLista = (url) => url.pathname === API;
  await pg.route(deLaLista, (r) => {
    const desplazamiento = Number(new URL(r.request().url()).searchParams.get('desplazamiento'));
    const elementos = Array.from({ length: desplazamiento ? 2 : 10 }, (_, i) => ({ id: i + 1, titulo: `Simulada ${desplazamiento + i + 1}`, punto_salida: 'Plaza inventada', distancia_km: 8, desnivel_m: 200, dificultad: 'media', estado: 'publicada', tiene_track: false }));
    return r.fulfill({ json: { elementos, total: 12, limite: 10, desplazamiento, organizador: true } });
  });
  await pg.locator('#quedada-ruta').click();
  await pg.locator('.area-dialogo button:has-text("Siguientes")').click();
  await pg.waitForSelector('.area-dialogo >> text=Simulada 12');
  c.que(await pg.evaluate(() => document.activeElement?.classList.contains('area-rutas-elegibles')), 'al cambiar de página el foco no va a la lista');
  await pg.focus('#elegir-ruta-dificultad');
  await pg.selectOption('#elegir-ruta-dificultad', 'media');
  await pg.waitForSelector('.area-dialogo >> text=Simulada 10');
  c.que(await pg.evaluate(() => document.activeElement?.id === 'elegir-ruta-dificultad'), 'al filtrar desde la segunda página se pierde el foco');
  await pg.keyboard.press('Escape');
  await pg.locator('.area-dialogo').waitFor({ state: 'detached' });
  await pg.unroute(deLaLista);
}

/** 8, 9 y 10: una quedada a partir de una ruta. SC-002. */
async function organiza(id, otra, olga, ana) {
  const c = comprobador('8, 9 y 10 una quedada con su ruta');
  const desde = Date.now();
  const pg = await abrir(olga, `${AGENDA}/nueva`, '#quedada-ruta');
  await pg.setViewportSize({ width: 360, height: 740 });
  await elegirRuta(pg, TITULO);
  await pg.waitForSelector('.area-track-archivo:has-text("senda-ficticia.gpx")');
  const [recorrido, distancia, desnivel, dificultad] = await valores(pg, DEL_RECORRIDO);
  c.que(recorrido.includes('hayedo inventado') && distancia === '11,1' && Number(desnivel) > 500 && dificultad === 'media', `no rellena el recorrido: ${[recorrido, distancia, desnivel, dificultad].join(' / ')}`);
  c.que((await valores(pg, ['quedada-titulo', 'quedada-punto_encuentro'])).join() === `${TITULO},Plaza inventada, junto a la fuente`, 'no rellena el título o el punto de encuentro vacíos');
  c.que(await espera(pg, 'quedada-ruta'), 'al cerrar el diálogo se pierde el foco');
  await pg.fill('#quedada-inicio', enDias(12));
  await pg.fill('#quedada-ritmo', 'Tranquilo, con paradas');
  await pg.fill('#quedada-distancia_km', '10,5');
  await boton(pg, 'Publicar la quedada').click();
  await pg.waitForSelector('text=La quedada está publicada');
  const segundos = Math.round((Date.now() - desde) / 1000);
  c.que(segundos < 90, `SC-002: tarda ${segundos} s`);
  await pg.click('text=Ver la ficha');
  await pg.waitForSelector('#titulo-tu-quedada');
  const quedada = idDe(pg);

  // 9: con el recorrido ya escrito, pregunta antes; si no, no toca nada.
  await ir(pg, `${AGENDA}/nueva`, '#quedada-ruta');
  await revisar(pg, 'quedada nueva con el bloque de la ruta');
  await pg.fill('#quedada-titulo', `Otra salida ${sufijo}`);
  await pg.fill('#quedada-recorrido', 'Lo que ya tenía escrito.');
  await paginasDelSelector(c, pg);
  await pg.locator('#quedada-ruta').click();
  await pg.waitForSelector('.area-rutas-elegibles');
  await revisar(pg, 'diálogo para elegir una ruta');
  await pg.selectOption('#elegir-ruta-dificultad', 'alta');
  await pg.waitForSelector('.area-dialogo >> text=Ninguna ruta cumple esos filtros');
  await pg.locator('.area-dialogo >> text=Quitar los filtros').click();
  await pg.locator(`button[aria-label="Elegir «${TITULO}»"]`).click();
  await pg.waitForSelector('text=¿Sustituir lo que ya tienes?');
  c.que((await textoDe(pg, '.area-dialogo')).includes('se sustituirán: el recorrido.'), `no dice qué se sustituye: ${await textoDe(pg, '.area-dialogo')}`);
  await revisar(pg, 'diálogo de sustituir');
  await pg.locator('.area-dialogo >> text=Volver a la lista').click();
  c.que(await espera(pg, 'elegir-ruta-dificultad'), 'al volver a la lista se pierde el foco');
  await pg.keyboard.press('Escape');
  await pg.locator('.area-dialogo').waitFor({ state: 'detached' });
  c.que((await pg.inputValue('#quedada-recorrido')) === 'Lo que ya tenía escrito.', 'sin confirmar cambia lo escrito');
  await elegirRuta(pg, TITULO);
  await pg.locator('.area-dialogo >> text=Usar esta ruta').click();
  await pg.waitForSelector('.area-track-archivo:has-text("senda-ficticia.gpx")');
  c.que((await pg.inputValue('#quedada-titulo')) === `Otra salida ${sufijo}` && (await pg.inputValue('#quedada-recorrido')).includes('hayedo'), 'al confirmar no sustituye el recorrido o cambia el título');
  await revisar(pg, 'quedada con su ruta elegida');
  await boton(pg, 'Quitar el enlace').click();
  await pg.waitForSelector('text=¿Repites un recorrido?');
  c.que((await pg.inputValue('#quedada-distancia_km')) === '11,1' && (await pg.locator('.area-track-archivo').count()) === 1, 'al quitar el enlace se pierden los datos');

  // Si el track no se puede copiar, lo demás queda relleno y se dice.
  await ir(pg, `${AGENDA}/nueva`, '#quedada-ruta');
  await pg.route(`**${API}/*/copiar-track`, (r) => r.abort());
  await elegirRuta(pg, TITULO);
  await pg.waitForSelector('#quedada-gpx-error');
  c.que((await textoDe(pg, '#quedada-gpx-error')).includes('No se ha podido copiar') && (await pg.inputValue('#quedada-distancia_km')) === '11,1', 'con la copia fallida no lo explica o pierde lo demás');
  await pg.unroute(`**${API}/*/copiar-track`);

  // Desde la ficha de una ruta sin track, ya elegida.
  // Aunque tarde, llega antes que el formulario: después pisaría lo escrito.
  await ir(pg, `${RUTAS}/${otra}`, `a[href="${AGENDA}/nueva?ruta=${otra}"]`);
  await pg.route(`**${API}/${otra}`, async (r) => {
    await new Promise((listo) => setTimeout(listo, 700));
    await r.continue();
  });
  await pg.click(`a[href="${AGENDA}/nueva?ruta=${otra}"]`);
  await pg.waitForSelector('#quedada-titulo');
  c.que((await pg.inputValue('#quedada-distancia_km')) === '8', 'desde la ficha de la ruta no llega rellena');
  await pg.close();

  // 10: los dos enlaces.
  const suya = await abrir(ana, `${AGENDA}/${quedada}`, `main a[href="${RUTAS}/${id}"]`);
  c.que((await textoDe(suya, 'main')).includes('10,5 km'), 'la quedada no guarda el dato ajustado');
  await revisar(suya, 'quedada con su ruta');
  await suya.click(`main a[href="${RUTAS}/${id}"]`);
  await suya.waitForSelector(`main a[href="${AGENDA}/${quedada}"]`);
  c.que((await textoDe(suya, 'main')).includes('11,1 km'), 'ajustar la quedada cambia la ruta');
  await revisar(suya, 'ruta con sus quedadas');
  await suya.close();
  c.fin(`se rellena, se ajusta y se publica; pregunta antes de sustituir, y los dos enlaces (SC-002: ${segundos} s)`);
  return quedada;
}

const FOTO = (q) => `SELECT concat_ws('|', recorrido, distancia_km, desnivel_m, dificultad, titulo, punto_encuentro, gpx_id, version) FROM quedadas WHERE id = ${q}`;

/** 11, 12 y 13: cambiar, retirar y volver a publicar; quién puede y con qué datos. SC-003. */
async function cambia(id, quedada, olga, otto, ana) {
  const c = comprobador('11, 12 y 13 editar y retirar');
  const antes = psql(FOTO(quedada));
  const copia = numero(`SELECT gpx_id FROM quedadas WHERE id = ${quedada}`);
  c.que(copia !== numero(`SELECT gpx_id FROM rutas WHERE id = ${id}`), 'la quedada comparte el track de la ruta');

  const [pg, vieja] = await Promise.all([abrir(olga, `${RUTAS}/${id}/editar`, '#ruta-titulo'), abrir(olga, `${RUTAS}/${id}/editar`, '#ruta-titulo')]);
  await pg.fill('#ruta-descripcion', 'Otro recorrido, ya corregido.');
  await pg.fill('#ruta-punto_salida', 'Aparcamiento inventado');
  await pg.fill('#ruta-desnivel_m', '');
  await pg.fill('#ruta-distancia_km', '');
  await pg.setInputFiles('#ruta-gpx', archivo('corregida.gpx', TRACK_NUEVO));
  await pg.waitForSelector('text=Track listo');
  c.que((await valores(pg, ['ruta-distancia_km', 'ruta-desnivel_m'])).join() === '4,4,100', `con los datos vacíos no propone los del track: ${await valores(pg, ['ruta-distancia_km', 'ruta-desnivel_m'])}`);
  await pg.selectOption('#ruta-dificultad', 'baja');
  await boton(pg, 'Guardar los cambios').click();
  await pg.waitForSelector('text=Los cambios están guardados');
  await revisar(pg, 'ruta guardada');
  await vieja.fill('#ruta-titulo', `Con datos viejos ${sufijo}`);
  await boton(vieja, 'Guardar los cambios').click();
  await vieja.waitForSelector('.area-envio button:has-text("Recargar")');
  c.que(psql(`SELECT titulo FROM rutas WHERE id = ${id}`) === TITULO, 'una edición con datos viejos se guarda');
  c.que((await vieja.inputValue('#ruta-titulo')) === `Con datos viejos ${sufijo}`, 'con el conflicto se pierde lo escrito');
  await revisar(vieja, 'editar con conflicto');

  // Otra persona que organiza la ve, pero no la edita.
  c.que((await pedir(otto, 'PATCH', `${API}/${id}`, { ...datosRuta('Ajena'), version: 2 })).estado === 404, 'otro organizador puede editarla');
  c.que((await pedir(otto, 'POST', `${API}/${id}/retirar`, { version: 2 })).estado === 404, 'otro organizador puede retirarla');
  const ajena = await abrir(otto, `${RUTAS}/${id}/editar`, 'text=No puedes editar esta ruta');
  await revisar(ajena, 'editar una ruta ajena');

  await ir(pg, `${RUTAS}/${id}`, 'text=Retirar la ruta');
  await ir(vieja, `${RUTAS}/${id}`, 'text=Retirar la ruta');
  await boton(pg, 'Retirar la ruta').click();
  await pg.waitForSelector('.area-dialogo');
  await revisar(pg, 'diálogo de retirar la ruta');
  await pg.locator('.area-dialogo >> text=Volver sin retirar').click();
  c.que(psql(`SELECT estado FROM rutas WHERE id = ${id}`) === 'publicada', 'sin confirmar, se retira');
  await boton(pg, 'Retirar la ruta').click();
  await pg.locator('.area-dialogo button:has-text("Retirar la ruta")').click();
  await pg.waitForSelector('text=Esta ruta está retirada.');
  c.que(await pg.evaluate(() => document.activeElement?.classList.contains('success-message')), 'el foco no va a lo que ha pasado');
  await revisar(pg, 'ruta retirada');
  await boton(vieja, 'Retirar la ruta').click();
  await vieja.locator('.area-dialogo button:has-text("Retirar la ruta")').click();
  await vieja.waitForSelector('[aria-labelledby="titulo-tu-ruta"] button:has-text("Recargar")');
  await vieja.close();

  // 11: la quedada, igual; la ruta ya no existe para los demás.
  c.que(psql(FOTO(quedada)) === antes, 'cambiar o retirar la ruta cambia la quedada');
  const suya = await abrir(ana, `${AGENDA}/${quedada}`, '#titulo-recorrido');
  c.que((await suya.locator(`a[href="${RUTAS}/${id}"]`).count()) === 0 && !(await textoDe(suya, 'main')).includes('retirada'), 'una socia se entera de la ruta retirada');
  c.que((await descargado(suya)).bytes.equals(TRACK), 'el track de la quedada no es el que tenía');
  await suya.close();
  for (const ctx of [ana, otto]) c.que((await pedir(ctx, 'GET', `${API}/${id}`)).estado === 404, 'la retirada se ve sin ser suya');
  await ir(ajena, `${RUTAS}/${id}`, 'text=Esta ruta no existe');
  await ajena.close();

  // 12: editar la quedada conserva la ruta retirada, y «Mis rutas» la enseña.
  await ir(pg, `${AGENDA}/${quedada}`, 'text=(retirada de la biblioteca)');
  await ir(pg, `${AGENDA}/${quedada}/editar`, 'text=Está retirada');
  await revisar(pg, 'editar una quedada con su ruta retirada');
  await pg.fill('#quedada-ritmo', 'Más suave');
  await boton(pg, 'Guardar los cambios').click();
  await pg.waitForSelector('text=Los cambios están guardados');
  c.que(numero(`SELECT ruta_id FROM quedadas WHERE id = ${quedada}`) === id, 'editar la quedada pierde la ruta retirada');
  await ir(pg, RUTAS, '#rutas-mias');
  c.que((await pg.locator(`a[href="${RUTAS}/${id}"]`).count()) === 0, 'la retirada sigue en la biblioteca');
  await pg.check('#rutas-mias');
  await pg.waitForSelector(`li:has(a[href="${RUTAS}/${id}"]):has-text("Retirada")`);
  c.que(new URL(pg.url()).search === '?ver=mias', '«Mis rutas» no queda en la dirección');
  await revisar(pg, 'mis rutas');
  await pg.click(`a[href="${RUTAS}/${id}"]`);
  await boton(pg, 'Volver a publicar').click();
  await pg.waitForSelector('text=La ruta vuelve a estar en la biblioteca.');
  c.que((await pedir(ana, 'GET', `${API}/${id}`)).estado === 200, 'publicada de nuevo, una socia no la ve');
  c.que(lista(`SELECT accion FROM auditoria WHERE entidad = 'ruta' AND entidad_id = '${id}' ORDER BY id`).join() === 'ruta.creada,ruta.editada,ruta.retirada,ruta.publicada', 'la auditoría no lo cuenta todo');
  await pg.close();
  c.fin('la quedada y su track no cambian (SC-003); la retirada solo la ve su autora, que la vuelve a publicar; el conflicto no guarda nada');
}

/** 14: el panel gestiona cualquiera. */
async function panelGestiona(panel, id, olga) {
  const c = comprobador('14 el panel');
  const pg = await abrir(panel, `${PANEL}/rutas/nueva`, '#ruta-titulo');
  await revisar(pg, 'panel: crear una ruta');
  const titulo = `Ñandú del panel ${sufijo}`;
  await pg.fill('#ruta-titulo', titulo);
  await pg.fill('#ruta-punto_salida', 'Collado inventado');
  await pg.fill('#ruta-descripcion', 'Por el cordal ficticio.');
  await pg.setInputFiles('#ruta-gpx', archivo('panel.gpx', TRACK));
  await pg.waitForSelector('text=Track listo');
  await pg.selectOption('#ruta-dificultad', 'alta');
  await boton(pg, 'Publicar la ruta').click();
  await pg.waitForSelector('.area-admin-estado');
  const suya = idDe(pg);
  c.que((await textoDe(pg, '.area-admin-estado')).includes('La administración'), 'no dice que la creó la administración');
  c.que((await descargado(pg)).bytes.equals(TRACK), 'el panel no descarga el track');
  await revisar(pg, 'panel: ficha de una ruta');

  await ir(pg, `${PANEL}/rutas`, '.admin-table');
  await pg.fill('input[type="search"]', 'Collado');
  await pg.waitForFunction(() => document.querySelectorAll('.admin-table tbody tr').length === 1);
  await pg.fill('input[type="search"]', sufijo);
  await pg.selectOption('select[aria-label="Dificultad"]', 'baja');
  await pg.waitForSelector(`.admin-table:has(a[href="${PANEL}/rutas/${id}"]):not(:has(a[href="${PANEL}/rutas/${suya}"]))`);
  c.que((await textoDe(pg, '.admin-table')).includes(`Olga ${APELLIDOS}`), 'el panel no dice quién la creó');
  await revisar(pg, 'panel: rutas');
  await pg.reload();
  await pg.waitForSelector('.admin-table');
  c.que((await pg.inputValue('select[aria-label="Dificultad"]')) === 'baja', 'el filtro no queda en la dirección');

  // Edita y retira la de otra persona.
  await ir(pg, `${PANEL}/rutas/${id}`, '#ruta-punto_salida');
  await pg.fill('#ruta-punto_salida', 'Corregido por la administración');
  await boton(pg, 'Retirar la ruta').click();
  await pg.waitForSelector('text=Tienes cambios sin guardar');
  c.que((await pg.locator('.area-dialogo').count()) === 0 && (await pg.inputValue('#ruta-punto_salida')) === 'Corregido por la administración', 'retirarla descarta los cambios sin guardar');
  await boton(pg, 'Guardar los cambios').click();
  await pg.waitForSelector('.success-message');
  await boton(pg, 'Retirar la ruta').click();
  await pg.waitForSelector('.area-dialogo');
  await revisar(pg, 'panel: diálogo de retirar');
  await pg.locator('.area-dialogo button:has-text("Retirar la ruta")').click();
  await pg.waitForSelector('.success-message:has-text("está retirada")');
  c.que((await pedir(olga, 'GET', `${API}/${id}`)).datos.punto_salida === 'Corregido por la administración', 'su autora no ve lo que corrige el panel');
  await ir(pg, `${PANEL}/rutas?estado=retiradas&q=${sufijo}`, `a[href="${PANEL}/rutas/${id}"]`);

  // Una quedada del panel, con su ruta y su track.
  await ir(pg, `${PANEL}/quedadas/nueva`, '#quedada-ruta');
  await pg.locator('#quedada-ruta').click();
  await pg.locator(`button[aria-label="Elegir «${titulo}»"]`).waitFor();
  c.que((await pg.locator(`button[aria-label="Elegir «${TITULO}»"]`).count()) === 0, 'el panel deja elegir una retirada');
  await revisar(pg, 'panel: diálogo para elegir una ruta');
  await pg.locator(`button[aria-label="Elegir «${titulo}»"]`).click();
  await pg.waitForSelector('.area-track-archivo:has-text("panel.gpx")');
  await pg.fill('#quedada-inicio', enDias(9));
  await pg.fill('#quedada-responsable', 'Persona inventada');
  await pg.fill('#quedada-ritmo', 'Suave');
  await revisar(pg, 'panel: quedada con su ruta');
  await boton(pg, 'Publicar la quedada').click();
  await pg.waitForSelector('.area-admin-estado-quedada');
  c.que(numero(`SELECT ruta_id FROM quedadas WHERE id = ${idDe(pg)}`) === suya, 'la quedada del panel no guarda su ruta');
  await ir(pg, `${PANEL}/rutas/999999`, 'text=Esta ruta no existe.');
  await pg.close();
  c.fin('crea, busca, filtra, corrige y retira cualquiera, y la elige en una quedada');
}

/** Los estados de error y de sesión (FR-036). */
async function errores(panel, ana, otto) {
  const c = comprobador('error y sesión caducada');
  await Promise.all([
    (async () => {
      const pg = await ana.newPage();
      await pg.route(`**${API}?**`, (r) => r.abort());
      await ir(pg, RUTAS, 'button:has-text("Reintentar")');
      await revisar(pg, 'biblioteca con error');
      await pg.unroute(`**${API}?**`);
      await boton(pg, 'Reintentar').click();
      await pg.waitForSelector('.area-pestanas');
      await pg.route(`**${API}?**`, (r) => r.fulfill({ status: 401, json: { error: 'Sesión no válida.' } }));
      await ir(pg, `${RUTAS}?dificultad=alta`, 'main a[href*="/acceso"]');
      c.que((await pg.getAttribute('main a[href*="/acceso"]', 'href')).includes(encodeURIComponent('dificultad=alta')), 'al volver a entrar se pierde el filtro');
      await pg.close();
    })(),
    (async () => {
      const pg = await panel.newPage();
      await pg.route(`**${API_PANEL}?**`, (r) => r.abort());
      await ir(pg, `${PANEL}/rutas`, 'button:has-text("Reintentar")');
      await pg.unroute(`**${API_PANEL}?**`);
      await boton(pg, 'Reintentar').click();
      await pg.waitForSelector('.area-admin-paginacion');
      await pg.close();
    })(),
    (async () => {
      // La sesión caduca a medio rellenar: se entra en otra pestaña y no se pierde nada.
      const pg = await abrir(otto, `${RUTAS}/nueva`, '#ruta-titulo');
      await pg.fill('#ruta-titulo', `A medias ${sufijo}`);
      await pg.route('**/api/area/archivos?**', (r) => r.fulfill({ status: 401, json: { error: 'Sesión no válida.' } }));
      await pg.setInputFiles('#ruta-gpx', archivo('x.gpx', TRACK));
      await pg.waitForSelector('#envio-volver-a-entrar');
      c.que((await espera(pg, 'envio-volver-a-entrar')) && (await pg.inputValue('#ruta-titulo')) === `A medias ${sufijo}`, 'con la sesión caducada se pierde lo escrito o el foco');
      await pg.close();
    })(),
  ]);
  c.fin('el reintento en el área y en el panel, y la vuelta al acceso con el filtro y sin perder lo escrito');
}

/** Con el área apagada no existe nada de esto. */
async function apagada(ana, id) {
  const c = comprobador('área apagada');
  await recrearApi({ AREA_ACTIVA: 'no' });
  const panel = await contextoPanel();
  for (const [ctx, ruta] of [[panel, API_PANEL], [panel, `${API_PANEL}/${id}`], [ana, API], [ana, `${API}/${id}`]]) c.que((await pedir(ctx, 'GET', ruta)).estado === 404, `${ruta} no da 404`);
  await panel.close();
  await recrearApi();
  c.fin('404 en el área y en el panel');
}

try {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) throw Error('faltan ADMIN_USUARIO y ADMIN_PASSWORD');
  const publicoAntes = await contenidoPublico();
  const nombres = ['Olga', 'Otto', 'Ana', 'Nora'];
  const [cuentas, panel] = await Promise.all([Promise.all(nombres.map(crearCuenta)), contextoPanel()]);
  const [olga, otto, ana, nora] = await Promise.all(cuentas.map((cuenta) => contextoArea(cuenta)));
  await hacerSocio(panel, cuentas[2]);
  for (const cuenta of cuentas.slice(0, 2)) await exigir(panel, 'POST', '/api/admin/area/organizadores', { cuenta_id: cuenta.id });

  await vacia(ana, nora, olga);
  // Sin acento iría detrás de la «S»; en español va delante (R9).
  const { id: otra } = await exigir(otto, 'POST', API, datosRuta('Ábaco'));
  const id = await crea(olga);
  await consulta(id, otra, ana, nora);
  const quedada = await organiza(id, otra, olga, ana);
  await cambia(id, quedada, olga, otto, ana);
  await Promise.all([panelGestiona(panel, id, olga), errores(panel, ana, otto)]);
  const publico = await contenidoPublico();
  if (publico !== publicoAntes) fallo('15 /api/content cambia con las rutas');
  else ok('15 /api/content, idéntico antes y después');
  await panel.close();
  await apagada(ana, otra);
  if (accesibilidad.length) fallo(`16 accesibilidad y desbordamiento:\n  ${[...new Set(accesibilidad)].join('\n  ')}`);
  else ok(`16 axe 0 y sin desbordamiento en ${vistas} vistas`);
  if (externas.size) fallo(`peticiones a otros orígenes: ${[...externas].join(', ')}`);
  if (erroresJs.length) fallo(`errores de JavaScript: ${erroresJs.join(' | ')}`);
} catch (e) {
  fallo(`recorrido interrumpido: ${e.stack ?? e}`);
} finally {
  await browser.close();
  try {
    if (apiCambiada) await recrearApi();
    limpiar();
    const recuento = psql(RECUENTO);
    if (recuento !== recuentoPrevio) fallo(`limpieza: queda «${recuento}» y había «${recuentoPrevio}»`);
    else if (enApi(DISCO) !== discoPrevio) fallo('limpieza: el disco no queda como estaba');
    else ok('datos como estaban: cuentas, designaciones, rutas, quedadas, archivos y disco, auditoría, correos, sesiones, contador y límites');
  } catch (e) {
    fallo(`limpieza: ${e.message}`);
  }
  console.log(`Tiempo: ${Math.round((Date.now() - comienzo) / 1000)} s.`);
}
