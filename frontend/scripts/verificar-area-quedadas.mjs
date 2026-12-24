// Feature 020 · Quedadas y archivos privados: recorridos a través de Caddy (quickstart.md).
// Uso (desde frontend/, con el Compose de desarrollo en marcha y la migración 0018 aplicada):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-quedadas.mjs [url-base]
//   Con CAPTURAS=<carpeta> guarda además cada vista a 360 y 1440 px, para revisarlas a ojo.
//   Usa el buzón de Mailpit en 127.0.0.1:8025 (MAILPIT_URL para otro).
//
// Todo es local y ficticio: seis cuentas inventadas, sus quedadas y dos tracks. Comprueba los
// dieciséis puntos del quickstart y, además, el error con «Reintentar», la sesión que caduca a medio
// rellenar o al apuntarse, los conflictos al cancelar y al liberar una plaza, y el área apagada. Mide SC-001 y SC-002. Deja los datos como estaban: cuentas, designaciones, quedadas,
// plazas, archivos (también en el disco), auditoría, correos, sesiones, contador y límites.
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { delimiter, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ANCHOS, abrirModulos, fallo, navegador, ok } from './comun.mjs';

const base = process.argv[2] ?? 'http://localhost:8080';
const MAILPIT = process.env.MAILPIT_URL ?? 'http://127.0.0.1:8025';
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
const API = '/api/area/quedadas';
const TITULO = `Vuelta ficticia ${sufijo}`;
const MOTIVO = `Aviso naranja inventado ${sufijo}`;
const APELLIDOS = 'Prueba Peñasagra';

const gpx = (nombre) => Buffer.from(`<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="prueba" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>${nombre} ${sufijo}</name><trkseg><trkpt lat="43.2" lon="-4.4"><ele>200</ele></trkpt><trkpt lat="43.21" lon="-4.41"><ele>260</ele></trkpt></trkseg></trk></gpx>\n`);
const TRACK = gpx('Track ficticio');
const TRACK_NUEVO = gpx('Track corregido');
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
const TABLAS = ['cuentas', 'socios', 'anualidades', 'carnets', 'designaciones_organizador', 'quedadas', 'inscripciones_quedada', 'archivos_privados', 'archivos', 'auditoria', 'correos', 'avisos', 'sesiones', 'sesiones_cuenta', 'tokens_cuenta'];
const RECUENTO = `SELECT concat_ws(' ', ${TABLAS.map((t) => `(SELECT count(*) FROM ${t})`).join(', ')}, (SELECT valor FROM contadores WHERE nombre = 'socios'))`;
const DISCO = "import pathlib; r = pathlib.Path('/data/media'); print(*sorted(str(p.relative_to(r)) for p in r.rglob('*') if p.is_file()), sep='\\n')";
const recuentoPrevio = psql(RECUENTO);
const discoPrevio = enApi(DISCO);
const clavesPrevias = new Set(lista('SELECT clave FROM limites_login'));
const [auditoriaPrevia, sesionPrevia] = psql('SELECT (SELECT coalesce(max(id), 0) FROM auditoria), (SELECT coalesce(max(id), 0) FROM sesiones)').split('|').map(Number);
const contadorPrevio = numero("SELECT valor FROM contadores WHERE nombre = 'socios'");
const quedadasPrevias = numero('SELECT count(*) FROM quedadas');

function borrarLimites() {
  const nuevas = lista('SELECT clave FROM limites_login').filter((c) => !clavesPrevias.has(c));
  if (nuevas.length) psql(`DELETE FROM limites_login WHERE clave IN (${nuevas.map(literal).join(',')})`);
  return nuevas.length;
}

const NUESTROS = `subido_por_cuenta IN (SELECT id FROM cuentas WHERE correo LIKE ${patronCorreo}) OR id IN (SELECT gpx_id FROM quedadas WHERE titulo LIKE ${literal(`%${sufijo}%`)})`;
function limpiar() {
  const objetos = lista(`SELECT clave FROM archivos_privados WHERE ${NUESTROS}`);
  psql(
    [
      'BEGIN',
      `CREATE TEMP TABLE c020 AS SELECT id FROM cuentas WHERE correo LIKE ${patronCorreo}`,
      `CREATE TEMP TABLE q020 AS SELECT id FROM quedadas WHERE titulo LIKE ${literal(`%${sufijo}%`)}`,
      `CREATE TEMP TABLE a020 AS SELECT id FROM archivos_privados WHERE ${NUESTROS}`,
      'CREATE TEMP TABLE s020 AS SELECT id FROM socios WHERE cuenta_id IN (SELECT id FROM c020)',
      `DELETE FROM auditoria WHERE id > ${auditoriaPrevia} AND ((entidad = 'quedada' AND entidad_id IN (SELECT id::text FROM q020)) OR (entidad = 'cuenta' AND entidad_id IN (SELECT id::text FROM c020)) OR (entidad = 'socio' AND entidad_id IN (SELECT id::text FROM s020)) OR (actor_tipo = 'cuenta' AND actor_id IN (SELECT id FROM c020)))`,
      'DELETE FROM inscripciones_quedada WHERE quedada_id IN (SELECT id FROM q020)',
      'DELETE FROM quedadas WHERE id IN (SELECT id FROM q020)',
      'DELETE FROM archivos_privados WHERE id IN (SELECT id FROM a020)',
      'DELETE FROM designaciones_organizador WHERE cuenta_id IN (SELECT id FROM c020)',
      // El trabajador puede haber dejado ya el aviso del alta (feature 017): se retira antes que su cuota.
      'DELETE FROM avisos WHERE cuenta_id IN (SELECT id FROM c020)',
      'DELETE FROM carnets WHERE socio_id IN (SELECT id FROM s020)',
      'DELETE FROM anualidades WHERE socio_id IN (SELECT id FROM s020)',
      'DELETE FROM socios WHERE id IN (SELECT id FROM s020)',
      `DELETE FROM correos WHERE cuenta_id IN (SELECT id FROM c020) OR destinatario LIKE ${patronCorreo}`,
      'DELETE FROM sesiones_cuenta WHERE cuenta_id IN (SELECT id FROM c020)',
      'DELETE FROM tokens_cuenta WHERE cuenta_id IN (SELECT id FROM c020)',
      'DELETE FROM cuentas WHERE id IN (SELECT id FROM c020)',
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
  return { id: numero(`UPDATE cuentas SET correo_verificado_en = now(), visible_en_listados = ${['Ana', 'Bea'].includes(nombre)} WHERE correo = ${literal(correo)} RETURNING id`), correo, nombre };
}

/** Una cuota de cortesía desde el panel, como la registra la asociación. */
const hacerSocio = (panel, cuenta) => exigir(panel, 'POST', `/api/admin/area/cuentas/${cuenta.id}/anualidades`, { plan: 'base', origen: 'cortesia', importe_centimos: 0, motivo: 'Verificación 020', inicio_previsto: null });

/** Una quedada ya puesta en su situación: las fechas pasadas no se pueden crear por la API. */
function sembrar(titulo, organizador, { inicio = "now() + interval '9 days'", limite = 'NULL', aforo = 'NULL', audiencia = 'socios', con = [] } = {}) {
  const id = numero(
    `INSERT INTO quedadas (organizador_id, responsable, titulo, inicio, limite_inscripcion, punto_encuentro, recorrido, distancia_km, desnivel_m, dificultad, ritmo, aforo, audiencia) VALUES (${organizador.id}, 'Olga Ficticia', ${literal(`${titulo} ${sufijo}`)}, ${inicio}, ${limite}, 'Plaza inventada', 'De un sitio a otro y vuelta.', 12.5, 640, 'media', 'Tranquilo', ${aforo}, ${literal(audiencia)}) RETURNING id`,
  );
  if (con.length) psql(`INSERT INTO inscripciones_quedada (quedada_id, cuenta_id) VALUES ${con.map((c) => `(${id}, ${c.id})`).join(', ')}`);
  return id;
}

const contenidoPublico = async () => JSON.stringify((await (await fetch(`${base}/api/content`)).json()).data);

async function correosDe(asunto) {
  const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`subject:"${asunto}"`)}&limit=50`);
  if (!r.ok) throw Error(`Mailpit respondió ${r.status}`);
  return (await r.json()).messages;
}
/** Espera a que el trabajador entregue `n` correos con ese asunto. */
async function esperarCorreos(asunto, n) {
  let vistos = [];
  for (let i = 0; i < 60; i++) {
    vistos = await correosDe(asunto);
    if (vistos.length >= n) break;
    await new Promise((r) => setTimeout(r, 500));
  }
  return vistos;
}

// ── Recorridos ───────────────────────────────────────────────────────────────────────────────

/** 1: sin quedadas. */
async function vacia(olga, ana) {
  const c = comprobador('1 sin quedadas');
  await Promise.all(
    [
      [olga, 'agenda vacía sin cuota', true],
      [ana, 'agenda vacía', false],
    ].map(async ([ctx, nombre, explica]) => {
      const pg = await abrir(ctx, '/area-penasagra', `a[href="${AGENDA}"]`);
      await pg.click(`main a[href="${AGENDA}"]`);
      await pg.waitForSelector('.area-pestanas');
      const texto = await textoDe(pg, 'main');
      if (!quedadasPrevias) c.que(texto.includes('No hay ninguna quedada próxima'), `${nombre}: no lo dice`);
      c.que(texto.includes('Con la cuota de socio verás todas') === explica, `${nombre}: la explicación de la cuota no corresponde`);
      c.que((await pg.locator('text=Organizar quedada').count()) === 0, `${nombre}: ofrece organizar`);
      await revisar(pg, nombre);
      await pg.close();
    }),
  );
  const pg = await abrir(olga, `${AGENDA}/nueva`, 'text=No puedes organizar quedadas');
  await revisar(pg, 'organizar sin designación');
  c.que((await pedir(olga, 'POST', API, {})).estado !== 201, 'la API deja crear sin designación');
  await pg.close();
  c.fin('la agenda lo dice, explica la cuota solo a quien no la tiene, y nadie organiza sin designación');
}

/** 2: designar desde el panel. */
async function designa(panel, olga) {
  const c = comprobador('2 designar');
  const pg = await abrir(panel, `${PANEL}/organizadores`, '#organizador-nuevo');
  await revisar(pg, 'organizadores sin nadie');
  await pg.fill('.area-admin-filtros input[type="search"]', `olga-${sufijo}`);
  const elegir = pg.locator(`button[aria-label="Designar a Olga ${APELLIDOS}"]`);
  await elegir.waitFor();
  await revisar(pg, 'organizadores con la búsqueda');
  await elegir.click();
  await pg.waitForSelector('.area-dialogo');
  await revisar(pg, 'diálogo de designar');
  await pg.locator('.area-dialogo button:has-text("Designar")').click();
  await pg.waitForSelector('.success-message');
  const tabla = await textoDe(pg, '.admin-table tbody');
  for (const t of ['Olga', correoDe('Olga'), ADMIN]) c.que(tabla.includes(t), `la designación no dice «${t}»: ${tabla}`);
  await revisar(pg, 'organizadores');
  await pg.close();
  const suya = await abrir(olga, AGENDA, `a[href="${AGENDA}/nueva"]`);
  await suya.close();
  c.fin('una cuenta que no es socia, con su confirmación; en su agenda aparece «Organizar quedada»');
}

/** 3 y 4: crear desde un móvil, con sus errores. SC-002. */
async function crea(olga, ana) {
  const c = comprobador('3 y 4 crear desde el móvil');
  const desde = Date.now();
  const pg = await abrir(olga, AGENDA, `a[href="${AGENDA}/nueva"]`);
  await pg.setViewportSize({ width: 360, height: 740 });
  await pg.click(`a[href="${AGENDA}/nueva"]`);
  await pg.waitForSelector('#quedada-titulo');
  c.que((await pg.inputValue('#quedada-responsable')) === `Olga ${APELLIDOS}`, 'el responsable no viene escrito');
  c.que(await pg.isChecked('#quedada-audiencia-socios'), 'la audiencia no empieza en «solo socios»');
  await boton(pg, 'Publicar la quedada').click();
  await pg.waitForSelector('#quedada-titulo-error');
  c.que(await espera(pg, 'quedada-titulo'), 'el foco no va al primer error');
  await revisar(pg, 'crear con errores');

  await pg.fill('#quedada-titulo', TITULO);
  await pg.fill('#quedada-inicio', enDias(-1));
  await pg.fill('#quedada-punto_encuentro', 'Plaza inventada, junto a la fuente');
  await pg.fill('#quedada-recorrido', 'Subida por la pista ficticia y bajada por el hayedo inventado.');
  await pg.fill('#quedada-distancia_km', '12,5');
  await pg.fill('#quedada-desnivel_m', '640');
  await pg.selectOption('#quedada-dificultad', 'media');
  await pg.fill('#quedada-ritmo', 'Tranquilo, con paradas');
  await pg.fill('#quedada-descripcion', `Salida de prueba ${sufijo}.\nSegunda línea.`);
  await pg.fill('#quedada-recomendaciones', 'Agua, frontal y ropa de abrigo.');
  await pg.fill('#quedada-aforo', '3');
  await pg.setInputFiles('#quedada-gpx', archivo('fotografía.gpx', Buffer.from('esto no es un track')));
  await pg.waitForSelector('#quedada-gpx-error');
  c.que((await textoDe(pg, '#quedada-gpx-error')).includes('GPX'), 'el rechazo del archivo no explica qué se espera');
  await boton(pg, 'Publicar la quedada').click();
  await pg.waitForSelector('#quedada-inicio-error');
  c.que(await espera(pg, 'quedada-inicio'), 'con la fecha pasada, el foco no va a la fecha');
  c.que((await pg.inputValue('#quedada-recorrido')).startsWith('Subida') && (await pg.inputValue('#quedada-aforo')) === '3', 'con un error se pierde lo escrito');
  await pg.fill('#quedada-inicio', enDias(12));
  await pg.fill('#quedada-limite_inscripcion', enDias(11));
  await pg.setInputFiles('#quedada-gpx', archivo('vuelta-ficticia.gpx', TRACK));
  await pg.waitForSelector('text=Track listo');
  await revisar(pg, 'crear completa');
  await boton(pg, 'Publicar la quedada').click();
  await pg.waitForSelector('text=La quedada está publicada');
  const segundos = Math.round((Date.now() - desde) / 1000);
  c.que(segundos < 180, `SC-002: tarda ${segundos} s`);
  await revisar(pg, 'quedada publicada');
  await pg.click('text=Ver la ficha');
  await pg.waitForSelector('#titulo-tu-quedada');
  const id = Number(new URL(pg.url()).pathname.split('/').pop());
  await pg.close();

  const suya = await abrir(ana, AGENDA, `a[href="${AGENDA}/${id}"]`);
  const fila = await textoDe(suya, `li:has(a[href="${AGENDA}/${id}"])`);
  for (const t of [TITULO, 'Plaza inventada', '12,5 km', '640 m', 'Dificultad media', '0 de 3 plazas ocupadas', 'Abierta']) c.que(fila.includes(t), `la agenda no dice «${t}»: ${fila}`);
  await suya.click(`a[href="${AGENDA}/${id}"]`);
  await suya.waitForSelector('#titulo-recorrido');
  await suya.waitForSelector('text=Todavía no se ha apuntado nadie'); // la lista llega en otra petición
  const ficha = await textoDe(suya, 'main');
  for (const t of [`Olga ${APELLIDOS}`, 'junto a la fuente', 'hayedo inventado', 'Tranquilo, con paradas', 'frontal', 'Segunda línea', 'Límite para apuntarse', 'vuelta-ficticia.gpx', 'Todavía no se ha apuntado nadie']) c.que(ficha.includes(t), `la ficha no dice «${t}»`);
  await revisar(suya, 'ficha abierta');
  await suya.close();
  c.fin(`errores en su campo sin perder lo escrito, con todos los datos y su track (SC-002: ${segundos} s, con sus errores)`);
  return id;
}

const apuntarse = async (pg) => {
  await boton(pg, 'Me apunto').click();
  await pg.waitForSelector('.area-tu-plaza .success-message, .area-tu-plaza [role="alert"]');
  return textoDe(pg, '.area-tu-plaza');
};

/** 5 y 6: la última plaza, y pasarla de una persona a otra. SC-001. */
async function plazas(id, personas) {
  const c = comprobador('5 y 6 la última plaza');
  const desde = Date.now();
  const paginas = await Promise.all(
    personas.map(async (ctx) => {
      const pg = await abrir(ctx, AGENDA, `a[href="${AGENDA}/${id}"]`);
      await pg.setViewportSize({ width: 360, height: 740 });
      await pg.click(`a[href="${AGENDA}/${id}"]`);
      await boton(pg, 'Me apunto').waitFor();
      return pg;
    }),
  );
  const textos = await Promise.all(paginas.map(apuntarse));
  const segundos = Math.round((Date.now() - desde) / 1000);
  c.que(segundos < 30, `SC-001: tarda ${segundos} s`);
  const dentro = textos.findIndex((t) => t.includes('Plaza confirmada'));
  const fuera = 1 - dentro;
  c.que(textos.filter((t) => t.includes('Plaza confirmada')).length === 1, `no entra exactamente una: ${textos.join(' / ')}`);
  c.que(psql(`SELECT count(*) FROM inscripciones_quedada WHERE quedada_id = ${id} AND estado = 'confirmada'`) === '3', 'las plazas confirmadas no son tres');
  if (dentro < 0) throw Error(`nadie entra: ${textos.join(' / ')}`);
  await paginas[fuera].waitForSelector('.area-tu-plaza:has-text("3 de 3 plazas ocupadas")');
  const suya = await textoDe(paginas[fuera], '.area-tu-plaza');
  c.que(suya.includes('Completa') && suya.includes('3 de 3 plazas ocupadas'), `quien no entra no ve que está completa: ${suya}`);
  c.que((await boton(paginas[fuera], 'Me apunto').count()) === 0, 'quien no entra sigue viendo «Me apunto»');
  c.que(await paginas[dentro].evaluate(() => document.activeElement?.classList.contains('area-plaza-hecha')), 'el foco no va a la confirmación');
  await Promise.all([revisar(paginas[dentro], 'plaza confirmada'), revisar(paginas[fuera], 'quedada completa')]);

  // 6: cancela quien entró; ocupa la plaza quien no.
  await boton(paginas[dentro], 'Cancelar mi plaza').click();
  await paginas[dentro].waitForSelector('.area-dialogo');
  await revisar(paginas[dentro], 'diálogo de cancelar la plaza');
  await paginas[dentro].locator('.area-dialogo button:has-text("Conservar mi plaza")').click();
  c.que(psql(`SELECT count(*) FROM inscripciones_quedada WHERE quedada_id = ${id} AND estado = 'confirmada'`) === '3', 'al conservar la plaza, se cancela');
  await boton(paginas[dentro], 'Cancelar mi plaza').click();
  await paginas[dentro].locator('.area-dialogo button:has-text("Cancelar mi plaza")').click();
  await paginas[dentro].waitForSelector('text=Tu plaza está cancelada');
  c.que((await textoDe(paginas[dentro], '.area-tu-plaza')).includes('2 de 3 plazas ocupadas'), 'tras cancelar, el recuento no baja');
  await ir(paginas[fuera], `${AGENDA}/${id}`, 'button:has-text("Me apunto")');
  c.que((await apuntarse(paginas[fuera])).includes('Plaza confirmada'), 'la plaza liberada no se puede ocupar');
  await Promise.all(paginas.map((pg) => pg.close()));
  c.fin(`una entra y la otra lee «Completa»; la plaza cancelada la ocupa la otra (SC-001: ${segundos} s)`);
  return dentro;
}

/** 9: quien fue socio conserva su plaza y puede dejarla. */
async function antiguo(id, dani, track) {
  const c = comprobador('9 antiguo socio con plaza');
  const pg = await abrir(dani, AGENDA, `a[href="${AGENDA}/${id}"]`);
  await pg.click(`a[href="${AGENDA}/${id}"]`);
  await pg.waitForSelector('.area-tu-plaza');
  const texto = await textoDe(pg, 'main');
  c.que(texto.includes('Tienes plaza en esta quedada'), 'no ve su plaza');
  c.que(!texto.includes('Quién va') && !texto.includes('Descargar GPX'), 've los nombres o el track');
  c.que((await pedir(dani, 'GET', `${API}/${id}/inscritos`)).estado === 404, 'la API le da los nombres');
  c.que((await pedir(dani, 'GET', `/api/area/archivos/${track}`)).estado === 404, 'la API le da el track');
  await revisar(pg, 'ficha del antiguo socio');
  await boton(pg, 'Cancelar mi plaza').click();
  await pg.locator('.area-dialogo button:has-text("Cancelar mi plaza")').click();
  await pg.waitForSelector('text=Tu plaza está cancelada');
  await ir(pg, `${AGENDA}/${id}`, 'text=Esta quedada no existe');
  await revisar(pg, 'quedada que no existe');
  await pg.close();
  c.fin('la ve y la cancela, sin nombres ni track; después ya no la ve');
}

/** 7 y 8: quién va, y el track. */
async function nombresYTrack(id, ana, olga, otto, track) {
  const c = comprobador('7 y 8 nombres y track');
  const pg = await abrir(ana, `${AGENDA}/${id}`, '.area-nombres');
  const quien = await textoDe(pg, 'section[aria-labelledby="titulo-quien-va"]');
  for (const t of ['Ana P.', 'Bea P.', 'y 1 persona más']) c.que(quien.includes(t), `«Quién va» no dice «${t}»: ${quien}`);
  c.que(!(await pg.content()).includes('Carla') && !quien.includes(APELLIDOS), 'sale un nombre sin consentimiento o un apellido entero');
  await revisar(pg, 'ficha con quién va');
  const bajada = pg.waitForEvent('download');
  await boton(pg, 'Descargar GPX').click();
  const d = await bajada;
  c.que(d.suggestedFilename() === 'vuelta-ficticia.gpx', `se llama ${d.suggestedFilename()}`);
  c.que((await readFile(await d.path())).equals(TRACK), 'el track descargado no es idéntico');
  await pg.close();
  const ruta = `/api/area/archivos/${track}`;
  const visita = await nuevoContexto();
  const clave = psql(`SELECT clave FROM archivos_privados WHERE id = ${track}`);
  for (const [ctx, r, codigo] of [
    [olga, ruta, 200],
    [otto, ruta, 404],
    [visita, ruta, 401],
    [ana, `/media/${clave}`, 404],
    [ana, `/media/${clave.replace('/', '%2F')}`, 404],
    [ana, `/media/${clave.split('/').pop()}`, 404],
  ]) {
    const { estado } = await pedir(ctx, 'GET', r);
    c.que(estado === codigo, `${r} da ${estado} y no ${codigo}`);
  }
  const cabeceras = (await ana.request.get(`${base}${ruta}`)).headers();
  c.que(cabeceras['cache-control'] === 'private, no-store' && cabeceras['content-disposition'].startsWith('attachment'), 'la descarga puede quedarse en una memoria o abrirse como página');
  await visita.close();
  c.fin('dos nombres abreviados y «1 persona más»; track idéntico, y nada sin sesión, con otra cuenta ni por /media');
}

/** 10: por qué no puede apuntarse. */
async function situaciones(olga, carla, ana, otto) {
  const c = comprobador('10 situaciones');
  const casos = [
    ['Plazo terminado', { limite: "now() - interval '1 hour'" }, 'El plazo para apuntarse terminó el', 'quedada con el plazo terminado'],
    ['Realizada', { inicio: "now() - interval '3 days'", con: [carla.cuenta] }, 'ya se ha realizado', 'quedada realizada'],
  ];
  const ids = casos.map(([titulo, opciones]) => sembrar(titulo, olga.cuenta, opciones));
  const abierta = sembrar('Para cualquiera', olga.cuenta, { audiencia: 'cuentas', con: [carla.cuenta] });
  await Promise.all([
    ...casos.map(async ([etiqueta, , motivo, nombre], i) => {
      const pg = await abrir(ana.ctx, `${AGENDA}/${ids[i]}`, '.area-tu-plaza');
      const texto = await textoDe(pg, '.area-tu-plaza');
      c.que(texto.includes(etiqueta) && texto.includes(motivo), `${etiqueta}: ${texto}`);
      c.que((await boton(pg, 'Me apunto').count()) === 0 && (await boton(pg, 'Cancelar mi plaza').count()) === 0, `${etiqueta}: ofrece cambiar la plaza`);
      await revisar(pg, nombre);
      await pg.close();
    }),
    (async () => {
      const pg = await abrir(otto.ctx, `${AGENDA}/${abierta}`, '.area-tu-plaza');
      c.que((await textoDe(pg, '.area-tu-plaza')).includes('necesitas una membresía activa'), 'a quien no es socio no le explica qué falta');
      c.que((await boton(pg, 'Me apunto').count()) === 0 && (await pg.locator('.area-tu-plaza a[href="/area-penasagra/membresia"]').count()) === 1, 'no le lleva a su membresía');
      c.que((await pedir(otto.ctx, 'PUT', `${API}/${abierta}/yo`)).estado === 403, 'la API le deja apuntarse');
      await revisar(pg, 'quedada abierta a quien no es socio');
      await pg.close();
    })(),
  ]);
  const pg = await abrir(ana.ctx, `${AGENDA}?ver=pasadas`, `a[href="${AGENDA}/${ids[1]}"]`);
  c.que((await pg.locator(`a[href="${AGENDA}/${ids[0]}"]`).count()) === 0, 'una próxima sale entre las pasadas');
  await revisar(pg, 'agenda de pasadas');
  await pg.close();
  const estuvo = await abrir(carla.ctx, `${AGENDA}/${ids[1]}`, '.area-tu-plaza');
  c.que((await textoDe(estuvo, '.area-tu-plaza')).includes('Tenías plaza en esta quedada'), 'quien fue no lee que tenía plaza');
  await estuvo.close();
  c.fin('plazo terminado, realizada y solo para socios, con su texto y sin «Me apunto»; la pasada, en su lista');
}

/** 11: editar con gente apuntada. */
async function edita(id, olga, track) {
  const c = comprobador('11 editar');
  const clave = psql(`SELECT clave FROM archivos_privados WHERE id = ${track}`);
  const pg = await abrir(olga, `${AGENDA}/${id}/editar`, '#quedada-aforo');
  c.que((await textoDe(pg, 'form')).includes('Hay 3 personas con plaza'), 'no avisa de que hay gente con plaza');
  await pg.fill('#quedada-aforo', '2');
  await pg.fill('#quedada-ritmo', 'Más tranquilo todavía');
  await boton(pg, 'Guardar los cambios').click();
  await pg.waitForSelector('#quedada-aforo-error');
  c.que((await textoDe(pg, '#quedada-aforo-error')).includes('al menos 3 plazas'), 'el aforo corto no dice cuántas hacen falta');
  c.que((await pg.inputValue('#quedada-ritmo')) === 'Más tranquilo todavía', 'con el aforo corto se pierde lo escrito');
  await revisar(pg, 'editar con el aforo corto');
  // Alguien la cambia mientras tanto: aviso y «Recargar», sin sobrescribir.
  psql(`UPDATE quedadas SET version = version + 1, ritmo = 'Cambiado desde otro sitio' WHERE id = ${id}`);
  await pg.fill('#quedada-aforo', '4');
  await boton(pg, 'Guardar los cambios').click();
  await boton(pg, 'Recargar').waitFor();
  await revisar(pg, 'editar con una versión anticuada');
  await boton(pg, 'Recargar').click();
  await pg.waitForFunction(() => document.querySelector('#quedada-ritmo')?.value === 'Cambiado desde otro sitio');
  await pg.fill('#quedada-aforo', '4');
  await pg.setInputFiles('#quedada-gpx', archivo('vuelta-corregida.gpx', TRACK_NUEVO));
  await pg.waitForSelector('text=Track listo');
  c.que(enApi(DISCO).includes(clave), 'el track anterior se borra antes de guardar');
  await boton(pg, 'Guardar los cambios').click();
  await pg.waitForSelector('text=Los cambios están guardados');
  c.que(!enApi(DISCO).includes(clave) && psql(`SELECT count(*) FROM archivos_privados WHERE id = ${track}`) === '0', 'el track sustituido sigue guardado');
  c.que(psql(`SELECT count(*) FROM inscripciones_quedada WHERE quedada_id = ${id} AND estado = 'confirmada'`) === '3', 'al editar se pierde alguna plaza');
  await pg.close();
  c.fin('aforo corto en su campo, versión anticuada con «Recargar» y track sustituido sin dejar el anterior');
}

/** 12 y 13: el listado de quien la organiza y la cancelación con su correo. */
async function cancela(id, olga, otto, ana) {
  const c = comprobador('12 y 13 listado y cancelación');
  const pg = await abrir(olga, `${AGENDA}/${id}`, '.area-tabla-participantes');
  const filas = await textoDe(pg, '.area-tabla-participantes');
  for (const n of ['Ana', 'Bea', 'Carla', 'Dani']) c.que(filas.includes(`${n} ${APELLIDOS}`), `el listado no lleva a ${n}`);
  c.que(!(await pg.content()).includes('@example.test'), 'el listado lleva algún correo');
  c.que((await textoDe(pg, 'section[aria-labelledby="titulo-tu-quedada"]')).includes('3 plazas confirmadas'), 'el listado no cuenta tres plazas');
  await revisar(pg, 'ficha de quien la organiza');
  for (const ruta of [`${API}/${id}/participantes`, `${API}/${id}`]) c.que((await pedir(otto, 'GET', ruta)).estado === 404, `otro organizador accede a ${ruta}`);

  await boton(pg, 'Cancelar la quedada').click();
  await pg.waitForSelector('#cancelar-motivo');
  await pg.locator('.area-dialogo button[type="submit"]').click();
  await pg.waitForSelector('#cancelar-motivo-error');
  c.que(await espera(pg, 'cancelar-motivo'), 'sin motivo, el foco no va a él');
  await revisar(pg, 'diálogo de cancelar la quedada');
  await pg.fill('#cancelar-motivo', MOTIVO);
  await pg.locator('.area-dialogo button[type="submit"]').click();
  await pg.waitForSelector('.area-quedada-cancelada');
  c.que((await textoDe(pg, '.area-quedada-cancelada')).includes(MOTIVO), 'la ficha no dice el motivo');
  c.que((await pg.locator('.area-tabla-participantes').count()) === 1 && (await boton(pg, 'Cancelar la quedada').count()) === 0, 'no conserva el listado, o deja cancelarla otra vez');
  await revisar(pg, 'quedada cancelada de quien la organiza');
  await ir(pg, `${AGENDA}/${id}/editar`, 'text=Esta quedada ya no se puede editar');
  await pg.close();

  const suya = await abrir(ana, AGENDA, `a[href="${AGENDA}/${id}"]`);
  const marcas = await textoDe(suya, `li:has(a[href="${AGENDA}/${id}"])`);
  c.que(marcas.includes('Cancelada') && marcas.includes('Tenías plaza'), `la agenda no la marca como cancelada: ${marcas}`);
  await revisar(suya, 'agenda con quedadas');
  await suya.click(`a[href="${AGENDA}/${id}"]`);
  await suya.waitForSelector('.area-quedada-cancelada');
  c.que((await boton(suya, 'Descargar GPX').count()) === 0 && (await boton(suya, 'Cancelar mi plaza').count()) === 0, 'cancelada, ofrece el track o la plaza');
  await revisar(suya, 'quedada cancelada');
  await suya.close();
  const correos = await esperarCorreos(`Se ha cancelado la quedada «${TITULO}»`, 3);
  const para = correos.flatMap((m) => m.To.map((t) => t.Address)).sort();
  c.que(JSON.stringify(para) === JSON.stringify(['Ana', 'Bea', 'Carla'].map(correoDe)), `los correos van a ${para.join(', ')}`);
  const [uno] = correos;
  if (uno) c.que((await (await fetch(`${MAILPIT}/api/v1/message/${uno.ID}`)).json()).Text.includes(MOTIVO), 'el correo no lleva el motivo');
  c.fin('listado sin correos y solo para quien la organiza; cancelada en la ficha y la agenda, y un correo por plaza');
}

/** Lo obligatorio del formulario, sin track. */
async function rellenar(pg, titulo) {
  await pg.waitForSelector('#quedada-titulo');
  for (const [campo, valor] of Object.entries({ titulo, inicio: enDias(8), punto_encuentro: 'Plaza inventada', responsable: 'Olga Ficticia', recorrido: 'De un sitio a otro y vuelta.', distancia_km: '9', desnivel_m: '300', ritmo: 'Tranquilo' })) await pg.fill(`#quedada-${campo}`, valor);
  await pg.selectOption('#quedada-dificultad', 'baja');
}

async function volverAEntrar(pg, cuenta) {
  await pg.fill('main input[type="email"]', cuenta.correo);
  await pg.fill('main input[autocomplete="current-password"]', PASSWORD);
  await pg.locator('main form button[type="submit"]').click();
}
const caducar = (cuenta) => psql(`DELETE FROM sesiones_cuenta WHERE cuenta_id = ${cuenta.id}`);

/** La sesión caduca a medio rellenar y al apuntarse, y la quedada cambia al ir a cancelarla. */
async function caducidad(otto, carla) {
  const c = comprobador('sesión caducada y cancelación con conflicto');
  const titulo = `Con la sesión caducada ${sufijo}`;
  const pg = await abrir(otto.ctx, `${AGENDA}/nueva`, '#quedada-titulo');
  await rellenar(pg, titulo);
  caducar(otto.cuenta);
  await boton(pg, 'Publicar la quedada').click();
  await pg.waitForSelector('#envio-volver-a-entrar');
  c.que(await espera(pg, 'envio-volver-a-entrar'), 'con la sesión caducada, el foco no va a «Volver a entrar»');
  await revisar(pg, 'crear con la sesión caducada');
  const [otra] = await Promise.all([otto.ctx.waitForEvent('page'), pg.click('#envio-volver-a-entrar')]);
  await volverAEntrar(otra, otto.cuenta);
  await otra.waitForURL(`**${AGENDA}`);
  await otra.close();
  c.que((await pg.inputValue('#quedada-titulo')) === titulo, 'al volver a entrar se pierde lo escrito');
  await boton(pg, 'Publicar la quedada').click();
  await pg.waitForSelector('text=La quedada está publicada');
  await pg.click('text=Ver la ficha');
  await pg.waitForSelector('#titulo-tu-quedada');
  const id = Number(new URL(pg.url()).pathname.split('/').pop());

  const suya = await abrir(carla.ctx, `${AGENDA}/${id}`, 'button:has-text("Me apunto")');
  caducar(carla.cuenta);
  await boton(suya, 'Me apunto').click();
  await suya.waitForSelector('main a[href*="/acceso?destino="]');
  await suya.click('main a[href*="/acceso?destino="]');
  await volverAEntrar(suya, carla.cuenta);
  await suya.waitForURL(`**${AGENDA}/${id}`);
  await boton(suya, 'Me apunto').waitFor();
  c.que((await apuntarse(suya)).includes('Plaza confirmada'), 'tras volver a entrar no puede apuntarse');
  await suya.close();

  const enviar = pg.locator('.area-dialogo button[type="submit"]');
  await boton(pg, 'Cancelar la quedada').click();
  await pg.fill('#cancelar-motivo', MOTIVO);
  psql(`UPDATE quedadas SET version = version + 1 WHERE id = ${id}`);
  await enviar.click();
  const recargar = pg.locator('.area-dialogo button:has-text("Recargar")');
  await recargar.waitFor();
  await revisar(pg, 'cancelar con una versión anticuada');
  await recargar.click();
  await pg.waitForSelector('.area-dialogo', { state: 'detached' });
  await pg.waitForLoadState('networkidle');
  await boton(pg, 'Cancelar la quedada').click();
  await pg.waitForSelector('#cancelar-motivo');
  c.que((await enviar.count()) === 1 && (await recargar.count()) === 0, 'tras recargar, el diálogo sigue sin dejar cancelar');
  await pg.fill('#cancelar-motivo', MOTIVO);
  await enviar.click();
  await pg.waitForSelector('.area-quedada-cancelada');
  await pg.close();
  c.fin('se vuelve a entrar sin perder lo escrito y a la misma ficha; tras el conflicto se puede cancelar');
}

/** 14: sin organizador, el panel la edita, libera una plaza y la cancela. */
async function panelGestiona(panel, olga, ana) {
  const c = comprobador('14 el panel');
  const titulo = 'Sin nadie al frente';
  const id = sembrar(titulo, olga.cuenta, { aforo: 5, con: [ana.cuenta, olga.cuenta] });
  const pg = await abrir(panel, `${PANEL}/organizadores`, `button[aria-label="Revocar a Olga ${APELLIDOS}"]`);
  await pg.click(`button[aria-label="Revocar a Olga ${APELLIDOS}"]`);
  await pg.waitForSelector('#motivo-texto');
  await pg.locator('.area-dialogo button[type="submit"]').click();
  await pg.waitForSelector('#motivo-texto-error');
  await revisar(pg, 'diálogo de revocar');
  await pg.fill('#motivo-texto', 'Lo ha pedido');
  await pg.locator('.area-dialogo button[type="submit"]').click();
  await pg.waitForSelector('.success-message');
  await ir(pg, `${PANEL}/organizadores?estado=revocadas`, '.admin-table');
  c.que((await textoDe(pg, '.admin-table tbody')).includes('Lo ha pedido'), 'la revocación no guarda su motivo');
  await revisar(pg, 'organizadores revocados');
  c.que((await pedir(olga.ctx, 'GET', `${API}/${id}/participantes`)).estado === 404, 'revocada, sigue viendo el listado');

  // El resumen y su listado, con el mismo número (SC-010).
  await ir(pg, PANEL, '#quedadas-titulo');
  const enlace = pg.locator(`a[href="${PANEL}/quedadas?situacion=sin_organizador"]`);
  const cuenta = Number(limpio(await enlace.locator('strong').textContent()));
  c.que(cuenta >= 3, `el resumen cuenta ${cuenta} sin organizador`);
  await revisar(pg, 'resumen con las quedadas');
  await enlace.click();
  await pg.waitForSelector(`a[href="${PANEL}/quedadas/${id}"]`);
  const { total } = await exigir(panel, 'GET', '/api/admin/area/quedadas?situacion=sin_organizador');
  c.que(total === cuenta, `el resumen dice ${cuenta} y el listado ${total}`);
  await revisar(pg, 'listado de quedadas del panel');
  await pg.fill('.area-admin-filtros input[type="search"]', `nadie al frente ${sufijo}`);
  await pg.waitForFunction(() => document.querySelectorAll('.admin-table tbody tr').length === 1);
  await pg.click(`a[href="${PANEL}/quedadas/${id}"]`);
  await pg.waitForSelector('#quedada-titulo');
  await pg.waitForSelector(`button[aria-label="Liberar la plaza de Ana ${APELLIDOS}"]`);
  await revisar(pg, 'ficha del panel');
  await pg.fill('#quedada-punto_encuentro', 'Otra plaza inventada');
  await boton(pg, 'Guardar los cambios').click();
  await pg.waitForSelector('text=Los cambios están guardados.');
  c.que(psql(`SELECT punto_encuentro FROM quedadas WHERE id = ${id}`) === 'Otra plaza inventada', 'el panel no guarda el cambio');
  // Con un cambio a medias, y otra persona que la edita: liberar una plaza no toca el formulario.
  await pg.fill('#quedada-ritmo', 'A medio escribir');
  psql(`UPDATE quedadas SET version = version + 1 WHERE id = ${id}`);
  await pg.click(`button[aria-label="Liberar la plaza de Ana ${APELLIDOS}"]`);
  await pg.waitForSelector('#motivo-texto');
  await revisar(pg, 'diálogo de liberar una plaza');
  await pg.fill('#motivo-texto', 'Avisa por teléfono de que no viene');
  await pg.locator('.area-dialogo button[type="submit"]').click();
  await pg.waitForSelector(`text=La plaza de Ana ${APELLIDOS} queda libre.`);
  await pg.waitForSelector('text=1 de 5 plazas ocupadas');
  c.que((await pg.inputValue('#quedada-ritmo')) === 'A medio escribir', 'al liberar una plaza se pierde lo que se estaba escribiendo');
  await boton(pg, 'Guardar los cambios').click();
  await boton(pg, 'Recargar').click();
  await pg.waitForFunction(() => document.querySelector('#quedada-ritmo')?.value === 'Tranquilo');
  await boton(pg, 'Cancelar la quedada').click();
  await pg.waitForSelector('#motivo-texto');
  await pg.fill('#motivo-texto', MOTIVO);
  await pg.locator('.area-dialogo button[type="submit"]').click();
  await pg.waitForSelector('#quedada-datos');
  c.que((await textoDe(pg, '.area-admin-estado')).includes(MOTIVO), 'el panel no enseña el motivo');
  await revisar(pg, 'ficha cancelada del panel');
  await ir(pg, `${PANEL}/cuentas/${olga.cuenta.id}`, 'main h2');
  await ir(pg, `${PANEL}/quedadas/nueva`, '#quedada-titulo');
  await revisar(pg, 'organizar desde el panel');
  // Publicada, y mientras se abre su ficha, el botón sigue desactivado: otra pulsación la duplicaría.
  const suya = `Desde el panel ${sufijo}`;
  await rellenar(pg, suya);
  await pg.route(/\/quedadas\/\d+$/, async (r) => {
    if (r.request().isNavigationRequest()) await new Promise((listo) => setTimeout(listo, 1000));
    await r.continue();
  });
  // Se mira y se pulsa desde la propia página: Playwright espera a que termine la navegación.
  await pg.evaluate(() => {
    const original = window.fetch;
    window.fetch = async (...args) => {
      const r = await original(...args);
      if (args[1]?.method === 'POST')
        setTimeout(() => {
          const enviar = document.querySelector('form button[type="submit"]');
          sessionStorage.setItem('recien-publicada', String(enviar?.disabled));
          enviar?.click();
        }, 200);
      return r;
    };
  });
  await boton(pg, 'Publicar la quedada').click();
  await pg.waitForURL(/\/quedadas\/\d+$/);
  await pg.waitForSelector('#quedada-participantes');
  const desactivado = await pg.evaluate(() => sessionStorage.getItem('recien-publicada'));
  c.que(desactivado === 'true', `recién publicada, el botón no está desactivado (${desactivado})`);
  c.que(psql(`SELECT count(*) FROM quedadas WHERE titulo = ${literal(suya)}`) === '1', 'el panel la publica dos veces');
  const correos = await esperarCorreos(`Se ha cancelado la quedada «${titulo} ${sufijo}»`, 1);
  c.que(correos.length === 1 && correos[0].To[0].Address === olga.cuenta.correo, 'el correo no va solo a quien conservaba su plaza');
  await pg.close();
  c.fin('revocada con su motivo; el resumen y su listado coinciden, y el panel edita, libera y cancela');
}

/** Los estados de error y de sesión (FR-052). */
async function errores(panel, ana) {
  const c = comprobador('error y sesión caducada');
  const pg = await ana.newPage();
  await pg.route(`**${API}?**`, (r) => r.abort());
  await ir(pg, AGENDA, 'button:has-text("Reintentar")');
  await revisar(pg, 'agenda con error');
  await pg.unroute(`**${API}?**`);
  await boton(pg, 'Reintentar').click();
  await pg.waitForSelector('.area-pestanas');
  await pg.route(`**${API}?**`, (r) => r.fulfill({ status: 401, json: { error: 'Sesión no válida.' } }));
  await ir(pg, AGENDA, 'main a[href*="/acceso"]');
  await pg.close();
  const suya = await panel.newPage();
  await suya.route('**/api/admin/area/quedadas?**', (r) => r.abort());
  await ir(suya, `${PANEL}/quedadas`, 'button:has-text("Reintentar")');
  await suya.unroute('**/api/admin/area/quedadas?**');
  await boton(suya, 'Reintentar').click();
  await suya.waitForSelector('.area-admin-paginacion');
  await ir(suya, `${PANEL}/quedadas/999999`, 'text=Esta quedada no existe.');
  await suya.close();
  c.fin('el reintento en el área y en el panel, y la vuelta al acceso');
}

/** Con el área apagada no existe nada de esto. */
async function apagada(ana, track) {
  const c = comprobador('área apagada');
  await recrearApi({ AREA_ACTIVA: 'no' });
  const panel = await contextoPanel();
  for (const ruta of ['quedadas', 'organizadores', `archivos/${track}`]) c.que((await pedir(panel, 'GET', `/api/admin/area/${ruta}`)).estado === 404, `/api/admin/area/${ruta} no da 404`);
  for (const ruta of [API, `/api/area/archivos/${track}`]) c.que((await pedir(ana, 'GET', ruta)).estado === 404, `${ruta} no da 404`);
  await panel.close();
  await recrearApi();
  c.fin('404 en el área y en el panel');
}

try {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) throw Error('faltan ADMIN_USUARIO y ADMIN_PASSWORD');
  const publicoAntes = await contenidoPublico();
  const nombres = ['Olga', 'Ana', 'Bea', 'Carla', 'Dani', 'Otto'];
  const [cuentas, panel] = await Promise.all([Promise.all(nombres.map(crearCuenta)), contextoPanel()]);
  const [olga, ana, bea, carla, dani, otto] = await Promise.all(cuentas.map(async (cuenta) => ({ cuenta, ctx: await contextoArea(cuenta) })));
  for (const p of [ana, bea, carla, dani]) await hacerSocio(panel, p.cuenta);

  await vacia(olga.ctx, ana.ctx);
  await designa(panel, olga.ctx);
  await exigir(panel, 'POST', '/api/admin/area/organizadores', { cuenta_id: otto.cuenta.id });
  const id = await crea(olga.ctx, ana.ctx);
  const track = numero(`SELECT gpx_id FROM quedadas WHERE id = ${id}`);
  for (const p of [carla, dani]) await exigir(p.ctx, 'PUT', `${API}/${id}/yo`);
  const dentro = await plazas(id, [ana.ctx, bea.ctx]);
  psql(`UPDATE anualidades SET inicio = inicio - interval '13 months', fin = fin - interval '13 months' WHERE socio_id = (SELECT id FROM socios WHERE cuenta_id = ${dani.cuenta.id})`);
  await antiguo(id, dani.ctx, track);
  await exigir([ana, bea][dentro].ctx, 'PUT', `${API}/${id}/yo`);
  await Promise.all([nombresYTrack(id, ana.ctx, olga.ctx, otto.ctx, track), situaciones(olga, carla, ana, otto)]);
  await edita(id, olga.ctx, track);
  await cancela(id, olga.ctx, otto.ctx, ana.ctx);
  await Promise.all([panelGestiona(panel, olga, ana), errores(panel, bea.ctx), caducidad(otto, carla)]);
  const publico = await contenidoPublico();
  if (publico !== publicoAntes) fallo('15 /api/content cambia con las quedadas');
  else ok('15 /api/content, idéntico antes y después');
  await panel.close();
  await apagada(ana.ctx, numero(`SELECT gpx_id FROM quedadas WHERE id = ${id}`));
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
    await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(sufijo)}`, { method: 'DELETE' }).catch(() => null);
    const recuento = psql(RECUENTO);
    if (recuento !== recuentoPrevio) fallo(`limpieza: queda «${recuento}» y había «${recuentoPrevio}»`);
    else if (enApi(DISCO) !== discoPrevio) fallo('limpieza: el disco no queda como estaba');
    else ok('datos como estaban: cuentas, designaciones, quedadas, plazas, archivos y disco, auditoría, correos, sesiones, contador y límites');
  } catch (e) {
    fallo(`limpieza: ${e.message}`);
  }
  console.log(`Tiempo: ${Math.round((Date.now() - comienzo) / 1000)} s.`);
}
