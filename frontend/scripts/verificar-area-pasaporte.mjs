// Feature 019 · Pasaporte: recorridos a través de Caddy (quickstart.md).
// Uso (desde frontend/, con el Compose de desarrollo en marcha y la migración 0017 aplicada):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-pasaporte.mjs [url-base]
//   Con CAPTURAS=<carpeta> guarda además cada vista a 360 y 1440 px, para revisarlas a ojo.
//
// Todo es local y ficticio: una prueba «Prueba ficticia <sufijo>» en las ediciones 2091 y 2092, con
// personas inventadas. Comprueba los quince puntos del quickstart y, además, el error con
// «Reintentar», la sesión caducada y el área apagada. Mide SC-001 y SC-002.
// Deja los datos como estaban: prueba, clasificaciones, cuentas, solicitudes, vinculaciones, ajuste,
// auditoría, sesiones, contador y límites.
import AxeBuilder from '@axe-core/playwright';
import { execFile, execFileSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { delimiter, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ANCHOS, fallo, navegador, ok } from './comun.mjs';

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
const SECCION = `${PANEL}/vinculaciones`;
const PASAPORTE = '/area-penasagra/pasaporte';
const VINCULAR = `${PASAPORTE}/vincular`;
const SLUG = `ficticia-${sufijo}`;
const PRUEBA = `Prueba ficticia ${sufijo}`;
const [ANTIGUA, NUEVA] = [2091, 2092];
const CLASE = `${SLUG}-${NUEVA}`;
const CLASE_ANTIGUA = `${SLUG}-${ANTIGUA}`;
const COMENTARIO = `Comentario privado ${sufijo}`;
const PREGUNTA = `¿Con qué club te inscribiste? ${sufijo}`;
const RESPUESTA = `Con el Club ficticio ${sufijo}`;
const NOTA = `Nota interna ${sufijo}`;
const MOTIVO = `Ese dorsal consta a nombre de otra persona ${sufijo}`;

const CABECERA = 'Puesto,Dorsal,Nombre,Tiempo,Categoría,Club,Sexo,Estado';
/** Con un abandono y una persona sin tiempo ni categoría. */
const CSV_NUEVA = [CABECERA, '1,301,Ficticia Primera,02:30:00,Senior,Club ficticio,Femenino,Finalizado', '2,302,Ana Ficticia Peña,02:41:30,Veterana,Club ficticio,Femenino,Finalizado', '3,303,Ficticio Tercero,02:50:00,Senior,Club ficticio,Masculino,Finalizado', ',304,Carla Ficticia,,Senior,Club ficticio,Femenino,Retirada'].join('\n');
/** La corrección: Ana baja un puesto y el 304 pasa a ser de otra persona. */
const CSV_CORREGIDA = [CABECERA, '1,301,Ficticia Primera,02:30:00,Senior,Club ficticio,Femenino,Finalizado', '2,303,Ficticio Tercero,02:40:00,Senior,Club ficticio,Masculino,Finalizado', '3,302,Ana Ficticia Peña,02:43:00,Veterana,Club ficticio,Femenino,Finalizado', '4,304,Otra Persona Ficticia,03:10:00,Senior,Club ficticio,Femenino,Finalizado'].join('\n');
const CSV_ANTIGUA = [CABECERA, '1,12,Ana Ficticia Peña,02:51:30,Senior,Club ficticio,Femenino,Finalizado', '2,13,Ficticio Segundo,03:00:00,Senior,Club ficticio,Masculino,Finalizado'].join('\n');

const correoDe = (n) => `${n.toLowerCase()}-${sufijo}@example.test`;
const literal = (texto) => `'${String(texto).replaceAll("'", "''")}'`;
const patronCorreo = literal(`%-${sufijo}@example.test`);

// ── Docker ───────────────────────────────────────────────────────────────────────────────────

const docker = (args, env = process.env) => execFileSync('docker', args, { cwd: raiz, env, stdio: ['ignore', 'pipe', 'pipe'] }).toString().trim();
const psql = (sql) => docker(['compose', 'exec', '-T', 'db', 'psql', '-U', 'trail', '-At', '-v', 'ON_ERROR_STOP=1', '-c', sql]);
const lista = (sql) => psql(sql).split('\n').filter(Boolean);
/** Una orden con datos por la entrada, sin bloquear lo demás. */
function dockerCon(args, entrada, env = process.env) {
  return new Promise((bien, mal) => {
    const hijo = execFile('docker', args, { cwd: raiz, env, encoding: 'utf8' }, (error, salida, errores) => (error ? mal(Error(errores || error.message)) : bien(salida)));
    hijo.stdin.end(entrada);
  });
}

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

const RECUENTO = `SELECT concat_ws(' ', ${['carreras', 'ediciones', 'carreras_edicion', 'clasificaciones', 'resultados', 'importaciones_csv', 'cuentas', 'socios', 'sesiones', 'solicitudes_vinculo', 'aclaraciones_vinculo', 'vinculos_resultado', 'auditoria', 'correos'].map((t) => `(SELECT count(*) FROM ${t})`).join(', ')}, (SELECT valor FROM contadores WHERE nombre = 'socios'), (SELECT a::text FROM ajustes_area a))`;
const recuentoPrevio = psql(RECUENTO);
const clavesPrevias = new Set(lista('SELECT clave FROM limites_login'));
const [auditoriaPrevia, sesionPrevia] = psql('SELECT (SELECT coalesce(max(id), 0) FROM auditoria), (SELECT coalesce(max(id), 0) FROM sesiones)').split('|').map(Number);
const contadorPrevio = Number(psql("SELECT valor FROM contadores WHERE nombre = 'socios'"));
const [accesoPrevio, versionPrevia, actualizadoPrevio] = psql('SELECT pasaporte_acceso, version, actualizado_en FROM ajustes_area').split('|');
const edicionesPrevias = new Set(lista('SELECT anio FROM ediciones').map(Number));

function borrarLimites() {
  const nuevas = lista('SELECT clave FROM limites_login').filter((c) => !clavesPrevias.has(c));
  if (nuevas.length) psql(`DELETE FROM limites_login WHERE clave IN (${nuevas.map(literal).join(',')})`);
  return nuevas.length;
}

function limpiar() {
  psql(
    [
      'BEGIN',
      `CREATE TEMP TABLE c019 AS SELECT id FROM cuentas WHERE correo LIKE ${patronCorreo}`,
      `CREATE TEMP TABLE p019 AS SELECT ce.id, k.id AS clase FROM carreras_edicion ce JOIN carreras c ON c.id = ce.carrera_id LEFT JOIN clasificaciones k ON k.carrera_edicion_id = ce.id WHERE c.slug = ${literal(SLUG)}`,
      'CREATE TEMP TABLE s019 AS SELECT id FROM solicitudes_vinculo WHERE cuenta_id IN (SELECT id FROM c019)',
      `DELETE FROM auditoria WHERE id > ${auditoriaPrevia} AND ((entidad = 'solicitud_vinculo' AND entidad_id IN (SELECT id::text FROM s019)) OR (entidad = 'cuenta' AND entidad_id IN (SELECT id::text FROM c019)) OR (entidad = 'clasificacion' AND entidad_id IN (SELECT clase::text FROM p019)) OR accion = 'ajustes.modificados')`,
      'DELETE FROM vinculos_resultado WHERE cuenta_id IN (SELECT id FROM c019)',
      'DELETE FROM aclaraciones_vinculo WHERE solicitud_id IN (SELECT id FROM s019)',
      'DELETE FROM solicitudes_vinculo WHERE id IN (SELECT id FROM s019)',
      `DELETE FROM importaciones_csv WHERE sesion_id > ${sesionPrevia}`,
      'DELETE FROM resultados WHERE clasificacion_id IN (SELECT clase FROM p019)',
      'DELETE FROM clasificaciones WHERE id IN (SELECT clase FROM p019)',
      'DELETE FROM carreras_edicion WHERE id IN (SELECT id FROM p019)',
      `DELETE FROM carreras WHERE slug = ${literal(SLUG)}`,
      ...[ANTIGUA, NUEVA].filter((a) => !edicionesPrevias.has(a)).map((a) => `DELETE FROM ediciones WHERE anio = ${a}`),
      `DELETE FROM correos WHERE cuenta_id IN (SELECT id FROM c019) OR destinatario LIKE ${patronCorreo}`,
      'DELETE FROM sesiones_cuenta WHERE cuenta_id IN (SELECT id FROM c019)',
      'DELETE FROM tokens_cuenta WHERE cuenta_id IN (SELECT id FROM c019)',
      'DELETE FROM cuentas WHERE id IN (SELECT id FROM c019)',
      `DELETE FROM sesiones WHERE id > ${sesionPrevia} AND administrador_id = (SELECT id FROM administradores WHERE usuario = ${literal(ADMIN)})`,
      `UPDATE contadores SET valor = ${contadorPrevio} WHERE nombre = 'socios'`,
      `UPDATE ajustes_area SET pasaporte_acceso = ${literal(accesoPrevio)}, version = ${versionPrevia}, actualizado_en = ${literal(actualizadoPrevio)}`,
      'COMMIT',
    ].join('; '),
  );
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
const enfocado = (pg) => pg.evaluate(() => document.activeElement?.id || document.activeElement?.getAttribute('name'));
const boton = (pg, nombre) => pg.locator(`button:has-text("${nombre}")`);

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
const solicitar = (ctx, clasificacion, dorsal, comentario = '') => exigir(ctx, 'POST', '/api/area/yo/vinculos', { clasificacion, dorsal, comentario });
/** Aprueba con la fila de su dorsal, por la API. */
async function aprobar(panel, id) {
  const f = await exigir(panel, 'GET', `/api/admin/area/vinculos/${id}`);
  return exigir(panel, 'PATCH', `/api/admin/area/vinculos/${id}`, { decision: 'aprobar', resultado_id: f.candidata.id, evidencia: true, version: f.version });
}

async function crearCuenta(nombre) {
  const correo = correoDe(nombre);
  const registrar = () =>
    fetch(`${base}/api/area/cuentas`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origen }, body: JSON.stringify({ nombre, apellidos: 'Prueba Peñasagra', correo, password: PASSWORD, acepta_condiciones: true }) });
  let r = await registrar();
  // El límite de registros por IP (10 por hora, feature 013) se libera si lo abrió esta pasada.
  if (r.status === 429 && borrarLimites()) r = await registrar();
  if (r.status !== 201) throw Error(`no se pudo crear ${correo}: ${r.status}`);
  return { id: Number(psql(`UPDATE cuentas SET correo_verificado_en = now() WHERE correo = ${literal(correo)} RETURNING id`).split('\n')[0]), correo, nombre };
}

const importar = (anio, csv, ...mas) => dockerCon(['compose', 'exec', '-T', 'api', 'python', '-m', 'app.cli', 'importar-clasificacion', '--carrera', SLUG, '--edicion', String(anio), '--titulo', `${PRUEBA} · ${anio}`, '--archivo', 'ficticia.csv', '--publicar', ...mas], csv);

/** La prueba en las dos ediciones, con la misma distancia, y sus dos clasificaciones publicadas. */
async function sembrarPrueba() {
  psql(
    [
      `INSERT INTO ediciones (anio) VALUES (${ANTIGUA}), (${NUEVA}) ON CONFLICT DO NOTHING`,
      `INSERT INTO carreras (slug, nombre) VALUES (${literal(SLUG)}, ${literal(PRUEBA)})`,
      `INSERT INTO carreras_edicion (carrera_id, edicion_id, km, desnivel, precio, imagen) SELECT c.id, e.id, 27, 1700, '0 €', '/reused/logos/logo1.webp' FROM carreras c, ediciones e WHERE c.slug = ${literal(SLUG)} AND e.anio IN (${ANTIGUA}, ${NUEVA})`,
    ].join('; '),
  );
  await Promise.all([importar(ANTIGUA, CSV_ANTIGUA), importar(NUEVA, CSV_NUEVA)]);
}

const contenidoPublico = async () => JSON.stringify((await (await fetch(`${base}/api/content`)).json()).data);

// ── Recorridos ───────────────────────────────────────────────────────────────────────────────

/** 1: cerrado, como nace. */
async function cerrado(area) {
  const c = comprobador('1 cerrado');
  const pg = await abrir(area, '/area-penasagra', '.area-destinos, .area-destino');
  c.que((await pg.locator(`a[href="${PASAPORTE}"]`).count()) === 0, 'el destino «Pasaporte» ya enlaza');
  for (const ruta of [PASAPORTE, VINCULAR]) {
    await ir(pg, ruta, 'text=Disponible próximamente');
    c.que((await pg.locator('main form').count()) === 0, `${ruta} enseña un formulario`);
  }
  await revisar(pg, 'pasaporte cerrado');
  await ir(pg, '/clasificaciones', 'main');
  c.que((await pg.locator(`main a[href="${PASAPORTE}"]`).count()) === 0, 'las clasificaciones enlazan al Pasaporte');
  c.que((await pedir(area, 'POST', '/api/area/yo/vinculos', { clasificacion: CLASE, dorsal: '302' })).estado === 403, 'la API deja solicitar');
  await pg.close();
  c.fin('«Disponible próximamente» en el área y clasificaciones sin enlace');
}

async function elegirAcceso(pg, valor) {
  await pg.check(`input[name="ajustes-pasaporte"][value="${valor}"]`);
  await boton(pg, 'Guardar cambios').click();
  await pg.waitForSelector('.area-admin-aviso-accion .success-message', { timeout: 15000 });
}

/** 2: se abre desde Ajustes, y el enlace público pasa por el acceso y vuelve. */
async function abrirlo(panel, ana) {
  const c = comprobador('2 abrirlo en Ajustes y llegar desde las clasificaciones');
  const pg = await abrir(panel, `${PANEL}/ajustes`, '#ajustes-pasaporte');
  c.que(await pg.isChecked('input[name="ajustes-pasaporte"][value="cerrado"]'), 'no nace cerrado');
  await revisar(pg, 'ajustes con el acceso al pasaporte');
  await elegirAcceso(pg, 'cuentas');
  await pg.close();
  const visita = await nuevoContexto();
  const web = await abrir(visita, '/clasificaciones', `main a[href="${PASAPORTE}"]`);
  await revisar(web, 'clasificaciones con el enlace');
  await web.click(`main a[href="${PASAPORTE}"]`);
  await web.waitForURL(/\/acceso/, { timeout: 15000 });
  await web.waitForSelector('input[type="password"]');
  await web.fill('input[type="email"]', ana.correo);
  await web.fill('input[type="password"]', PASSWORD);
  await web.click('main button[type="submit"]');
  await web.waitForURL(`${base}${PASAPORTE}`, { timeout: 15000 });
  await web.waitForSelector('text=Aún no tienes participaciones');
  await revisar(web, 'pasaporte vacío');
  await visita.close();
  c.fin('con el acceso por medio, se vuelve al Pasaporte');
}

/** 3: solicitar desde el formulario. */
async function solicita(area) {
  const c = comprobador('3 solicitar');
  const desde = Date.now();
  const pg = await abrir(area, PASAPORTE, `a[href="${VINCULAR}"]`);
  await pg.click(`a[href="${VINCULAR}"]`);
  await pg.waitForSelector('#vincular-anio');
  await boton(pg, 'Enviar la solicitud').click();
  await pg.waitForSelector('#vincular-anio-error');
  // El foco se mueve en el fotograma siguiente al del error.
  await pg.waitForFunction(() => document.activeElement?.id === 'vincular-anio', null, { timeout: 2000 }).catch(() => c.que(false, 'el foco no va a la edición'));
  await revisar(pg, 'vincular con errores');
  await pg.selectOption('#vincular-anio', String(NUEVA));
  await pg.selectOption('#vincular-clasificacion', CLASE);
  await pg.fill('#vincular-dorsal', '999');
  await pg.fill('#vincular-comentario', COMENTARIO);
  await boton(pg, 'Enviar la solicitud').click();
  await pg.waitForSelector('#vincular-dorsal-error');
  c.que((await pg.inputValue('#vincular-comentario')) === COMENTARIO, 'al fallar se pierde el comentario');
  await pg.fill('#vincular-dorsal', '302');
  await boton(pg, 'Enviar la solicitud').click();
  await pg.waitForSelector('text=Solicitud enviada');
  const segundos = Math.round((Date.now() - desde) / 1000);
  c.que(segundos < 120, `SC-001: tarda ${segundos} s`);
  await revisar(pg, 'solicitud enviada');
  await boton(pg, 'Vincular otra').click();
  await pg.waitForSelector('#vincular-anio');
  await pg.selectOption('#vincular-anio', String(NUEVA));
  c.que(await pg.locator(`#vincular-clasificacion option[value="${CLASE}"]`).evaluate((o) => o.disabled && o.textContent.includes('ya la tienes o la has pedido')), 'se puede elegir otra vez la misma prueba');
  const otra = await pedir(area, 'POST', '/api/area/yo/vinculos', { clasificacion: CLASE, dorsal: '301' });
  c.que(otra.estado === 409, `una segunda para la misma prueba da ${otra.estado}`);
  await ir(pg, PASAPORTE, '#solicitudes');
  const tarjeta = await textoDe(pg, '#solicitudes');
  for (const t of ['Pendiente', 'No tienes que hacer nada', COMENTARIO, '302']) c.que(tarjeta.includes(t), `la solicitud no dice «${t}»`);
  await pg.close();
  c.fin(`dorsal inexistente en su campo, enviada (SC-001: ${segundos} s, con sus errores) y sin repetir`);
  return Number(psql(`SELECT id FROM solicitudes_vinculo WHERE comentario_privado = ${literal(COMENTARIO)}`));
}

/** 4: la conversación entera. */
async function aclara(panel, area, id) {
  const c = comprobador('4 aclaración');
  const pg = await abrir(panel, SECCION, `a[href="${SECCION}/${id}"]`);
  await revisar(pg, 'listado de vinculaciones');
  await pg.click(`a[href="${SECCION}/${id}"]`);
  await pg.waitForSelector('#vinculo-evidencia');
  c.que((await textoDe(pg, 'main')).includes(COMENTARIO), 'la ficha no enseña el comentario');
  await revisar(pg, 'ficha pendiente');
  await boton(pg, 'Pedir una aclaración').click();
  await pg.waitForSelector('#vinculo-texto');
  await pg.fill('#vinculo-texto', 'ab');
  await pg.locator('.area-dialogo button[type="submit"]').click();
  await pg.waitForSelector('#vinculo-texto-error');
  c.que((await enfocado(pg)) === 'vinculo-texto', 'el foco no vuelve al texto');
  await revisar(pg, 'diálogo de la aclaración con su error');
  await pg.fill('#vinculo-texto', PREGUNTA);
  await pg.keyboard.press('Escape');
  await pg.fill('#vinculo-nota', NOTA);
  await boton(pg, 'Pedir una aclaración').click();
  c.que((await pg.inputValue('#vinculo-texto')) === PREGUNTA, 'al cerrar el diálogo se pierde lo escrito');
  await pg.locator('.area-dialogo button[type="submit"]').click();
  await pg.waitForSelector('.area-admin-decidir .success-message');
  c.que((await textoDe(pg, '.area-admin-decidir .status-pill')) === 'Requiere información', 'no queda a la espera');

  // El corredor: aviso en el inicio, un fallo de red que no pierde lo escrito, y la respuesta.
  const suya = await abrir(area, '/area-penasagra', `a[href="${PASAPORTE}#solicitudes"]`);
  await revisar(suya, 'inicio con el aviso');
  await suya.click(`a[href="${PASAPORTE}#solicitudes"]`);
  await suya.waitForSelector(`#respuesta-${id}`);
  c.que((await textoDe(suya, '#solicitudes')).includes(PREGUNTA), 'no se lee la pregunta');
  c.que(!(await suya.content()).includes(NOTA), 'al corredor le llega la nota interna');
  await revisar(suya, 'pasaporte con una pregunta');
  await suya.fill(`#respuesta-${id}`, RESPUESTA);
  await suya.route('**/respuesta', (r) => r.abort());
  await boton(suya, 'Enviar la respuesta').click();
  await suya.waitForSelector('#solicitudes [role="alert"]');
  c.que((await suya.inputValue(`#respuesta-${id}`)) === RESPUESTA, 'si falla el envío se pierde la respuesta');
  await suya.unroute('**/respuesta');
  await boton(suya, 'Enviar la respuesta').click();
  await suya.waitForSelector('#solicitudes .success-message');
  await suya.close();

  await ir(pg, SECCION, `a[href="${SECCION}/${id}"]`);
  c.que((await textoDe(pg, `tr:has(a[href="${SECCION}/${id}"])`)).includes('Ha respondido'), 'el listado no dice que ha respondido');
  c.fin('pregunta, aviso, respuesta sin perder lo escrito y vuelta a «Por atender»');
  return pg;
}

/** 5: aprobar desde el panel; SC-002 se mide desde que se abre la ficha. */
async function aprueba(pg, area, id) {
  const c = comprobador('5 aprobar');
  await pg.click(`a[href="${SECCION}/${id}"]`);
  const desde = Date.now();
  await pg.waitForSelector('#vinculo-evidencia');
  c.que((await textoDe(pg, 'main')).includes(RESPUESTA), 'la ficha no enseña la respuesta');
  c.que((await pg.inputValue('#vinculo-nota')) === NOTA, 'la nota interna no se conserva');
  c.que((await pg.locator('input[name="vinculo-fila"]:checked').count()) === 0, 'la fila viene elegida');
  await boton(pg, 'Aprobar y vincular').click();
  await pg.waitForSelector('#vinculo-evidencia-error');
  c.que((await enfocado(pg)) === 'vinculo-fila', `sin fila, el foco va a «${await enfocado(pg)}»`);
  // Otra fila de la clasificación se encuentra por nombre, dorsal o club.
  await pg.fill('#vinculo-buscar', 'tercero');
  await pg.waitForSelector('text=Filas encontradas');
  c.que((await textoDe(pg, '.area-admin-buscar-fila')).includes('Ficticio Tercero'), 'la búsqueda no encuentra la fila');
  await revisar(pg, 'ficha con la búsqueda y los errores');
  await pg.check('.area-admin-resultado > .area-admin-filas input[name="vinculo-fila"]');
  await boton(pg, 'Aprobar y vincular').click();
  c.que((await enfocado(pg)) === 'vinculo-evidencia', 'sin la casilla, el foco no va a ella');
  c.que(psql(`SELECT count(*) FROM vinculos_resultado WHERE solicitud_id = ${id}`) === '0', 'se vincula sin la casilla');
  await pg.check('#vinculo-evidencia');
  await boton(pg, 'Aprobar y vincular').click();
  await pg.waitForSelector('.area-admin-decidir .success-message');
  const segundos = Math.round((Date.now() - desde) / 1000);
  c.que(segundos < 60, `SC-002: tarda ${segundos} s`);
  await revisar(pg, 'ficha aprobada');

  const suyo = await abrir(area, PASAPORTE, '.area-tabla');
  const fila = await textoDe(suyo, '.area-tabla tbody tr');
  for (const t of [String(NUEVA), PRUEBA, '302', '02:41:30', '2.º', '1.º Veterana', '5:59 min/km', 'Finalizado']) c.que(fila.includes(t), `la participación no dice «${t}»: ${fila}`);
  const cifras = await textoDe(suyo, '.area-cifras');
  for (const t of ['27 km', '1700 m']) c.que(cifras.includes(t), `el resumen no suma «${t}»: ${cifras}`);
  await suyo.close();
  c.fin(`con fila y casilla; aparece con sus datos y suma (SC-002: ${segundos} s, con sus errores)`);
}

/** 6: el diploma, y nada para quien no es el titular. */
async function diploma(area, otra) {
  const c = comprobador('6 diploma');
  const pg = await abrir(area, PASAPORTE, '.area-diploma button');
  const [descarga] = await Promise.all([pg.waitForEvent('download'), pg.click('.area-diploma button')]);
  c.que(/^diploma-2092-[a-z0-9-]+\.pdf$/.test(descarga.suggestedFilename()), `se llama «${descarga.suggestedFilename()}»`);
  const pdf = await readFile(await descarga.path());
  const leer = 'import base64, io, sys; from pypdf import PdfReader; r = PdfReader(io.BytesIO(base64.b64decode(sys.stdin.read()))); print(len(r.pages)); print(r.metadata); print(r.pages[0].extract_text())';
  const contenido = limpio(await dockerCon(['compose', '--profile', 'test', 'run', '--rm', '--no-deps', '-T', 'api-test', 'python', '-c', leer], pdf.toString('base64'), { ...process.env, COMPOSE_FILE: archivosCompose }));
  for (const t of ['Ana Ficticia Peña', PRUEBA, String(NUEVA), '27 km', '02:41:30']) c.que(contenido.includes(t), `el diploma no dice «${t}»: ${contenido}`);
  c.que(!contenido.includes(correoDe('Ana')) && !contenido.includes('Prueba Peñasagra'), 'el diploma lleva datos de la cuenta');
  const [participacion] = (await exigir(area, 'GET', '/api/area/yo/pasaporte')).participaciones;
  const ruta = `/api/area/yo/participaciones/${participacion.id}/diploma`;
  c.que((await pedir(otra, 'GET', ruta)).estado === 404, 'otra cuenta no recibe 404');
  c.que((await fetch(`${base}${ruta}`)).status === 401, 'sin sesión no da 401');
  // Un error se lee junto al botón, sin salir de la pantalla.
  await pg.route('**/diploma', (r) => r.fulfill({ status: 429, headers: { 'Retry-After': '60' }, json: { error: 'Has descargado muchos diplomas.' } }));
  await pg.click('.area-diploma button');
  await pg.waitForSelector('.area-diploma [role="alert"]');
  await pg.close();
  c.fin('se descarga con sus datos y solo para su titular');
  return ruta;
}

/** 7: el mismo dorsal, desde otra cuenta. */
async function conflicto(panel, bea) {
  const c = comprobador('7 mismo dorsal desde otra cuenta');
  const { id } = await solicitar(bea, CLASE, '302');
  const pg = await abrir(panel, `${SECCION}/${id}`, '#vinculo-evidencia');
  c.que((await textoDe(pg, '.area-admin-filas')).includes('Ya está vinculada a Ana Prueba Peñasagra'), 'no dice de quién es la fila');
  c.que(await pg.isDisabled('.area-admin-filas input[name="vinculo-fila"]'), 'se puede elegir la fila de otra cuenta');
  c.que((await textoDe(pg, '.area-admin-otras')).includes('Ana Prueba Peñasagra · Aprobada'), 'no enseña la otra solicitud');
  await revisar(pg, 'ficha con conflicto');
  const f = await exigir(panel, 'GET', `/api/admin/area/vinculos/${id}`);
  const r = await pedir(panel, 'PATCH', `/api/admin/area/vinculos/${id}`, { decision: 'aprobar', resultado_id: f.candidata.id, evidencia: true, version: f.version });
  c.que(r.estado === 409, `aprobarla por la API da ${r.estado}`);
  await boton(pg, 'Rechazar').first().click();
  await pg.fill('#vinculo-texto', MOTIVO);
  await pg.locator('.area-dialogo button[type="submit"]').click();
  await pg.waitForSelector('.area-admin-decidir .success-message');
  await pg.close();
  const suyo = await abrir(bea, PASAPORTE, '#solicitudes');
  c.que((await textoDe(suyo, '#solicitudes')).includes(MOTIVO), 'no lee el motivo');
  c.que(!(await suyo.content()).includes('Ana'), 'se le revela a quién pertenece');
  await revisar(suyo, 'pasaporte con una rechazada');
  await suyo.close();
  c.fin('el revisor lo ve, no lo puede aprobar y lo rechaza con su motivo');
}

/** 10: un abandono consta como tal. */
async function abandono(panel, carla) {
  const c = comprobador('10 abandono');
  await aprobar(panel, (await solicitar(carla, CLASE, '304')).id);
  const pg = await abrir(carla, PASAPORTE, '.area-tabla');
  const fila = await textoDe(pg, '.area-tabla tbody tr');
  c.que(fila.includes('Retirada'), `no dice «Retirada»: ${fila}`);
  c.que((await pg.locator('.area-tabla .area-oculto:has-text("Sin dato")').count()) === 3, 'tiempo, puesto y ritmo no llevan su raya');
  c.que((await pg.locator('.area-diploma, .area-cifras').count()) === 0, 'tiene diploma o cifras');
  await revisar(pg, 'pasaporte con un abandono');
  await pg.close();
  c.fin('con rayas, sin cifras y sin diploma');
}

/** 8: corregir la clasificación desde el panel. */
async function corrige(panel, area, rutaDiploma) {
  const c = comprobador('8 corregir la clasificación');
  const pg = await abrir(panel, `/admin/clasificaciones/${CLASE}`, '.info-bar');
  c.que((await textoDe(pg, 'form .info-bar')).includes('tiene 2 resultados vinculados'), 'no avisa antes de sustituir');
  await revisar(pg, 'clasificación con vinculaciones');
  await pg.setInputFiles('input[type="file"]', { name: 'corregida.csv', mimeType: 'text/csv', buffer: Buffer.from(CSV_CORREGIDA) });
  await boton(pg, 'Usar estos resultados').click();
  await pg.waitForSelector('.csv-current');
  await Promise.all([pg.waitForResponse('**/vinculos-resultado'), boton(pg, 'Guardar cambios').click()]);
  await pg.waitForSelector(`a[href="${SECCION}?situacion=en_revision"]`);
  c.que((await textoDe(pg, 'main')).includes('Hay 2 resultados del Pasaporte que hay que volver a comprobar'), 'no dice cuántas quedan en revisión');
  await ir(pg, '/admin/clasificaciones', `a[href="${SECCION}?situacion=en_revision"]`);
  await revisar(pg, 'clasificaciones con vinculaciones en revisión');
  await pg.click(`button[aria-label="Eliminar ${PRUEBA} · ${ANTIGUA}"]`);
  c.que((await textoDe(pg, '.confirm-modal')).includes('1 resultado vinculado'), 'no avisa antes de borrar');
  await revisar(pg, 'borrar una clasificación con vinculaciones');
  await boton(pg, 'Cancelar').click();

  const suyo = await abrir(area, PASAPORTE, '.area-pausa');
  c.que((await textoDe(suyo, '.area-pausa')).includes('la organización tiene que confirmar tu resultado'), 'no dice por qué no cuenta');
  c.que(!(await textoDe(suyo, '.area-tabla')).includes(String(NUEVA)), 'sigue en la tabla');
  c.que(!(await textoDe(suyo, 'main')).includes('54 km'), 'sigue sumando');
  c.que((await pedir(area, 'GET', rutaDiploma)).estado === 409, 'el diploma no se deniega');
  await revisar(suyo, 'pasaporte con una en revisión');
  await suyo.close();
  c.fin('avisa antes; después, las dos en revisión, sin sumar y sin diploma');
  return pg;
}

/** 9 y 13: confirmar una, retirar la otra, y los números que llevan hasta ellas. */
async function revisa(pg, area, carla) {
  const c = comprobador('9 y 13 volver a comprobar');
  await ir(pg, PANEL, '#pasaporte-titulo');
  await revisar(pg, 'resumen del área');
  for (const situacion of ['pendiente', 'en_revision']) {
    await ir(pg, PANEL, '#pasaporte-titulo');
    const enlace = pg.locator(`a[href="${SECCION}?situacion=${situacion}"]`);
    const n = Number(await enlace.locator('strong').textContent());
    await enlace.click();
    await pg.waitForSelector('.area-admin-paginacion');
    const total = await textoDe(pg, '.area-admin-paginacion .table-total');
    c.que(n ? total.endsWith(`de ${n}`) : total === 'Sin resultados', `${situacion}: el resumen dice ${n} y el listado, «${total}»`);
  }
  await pg.click('tr:has-text("ana-") a');
  await pg.waitForSelector('#vinculo-evidencia');
  const contraste = await textoDe(pg, '.area-admin-resultado');
  c.que(contraste.includes('Ha cambiado: tiempo, puesto.'), `no señala las diferencias: ${contraste}`);
  c.que((await pg.locator('input[name="vinculo-fila"]:checked').count()) === 0, 'la fila propuesta viene elegida');
  await revisar(pg, 'ficha en revisión');

  // Se importa otra vez con la ficha abierta: las filas encontradas ya no existen, y recargar las renueva.
  const primera = pg.locator('.area-admin-buscar-fila label:has-text("Ficticia Primera") input');
  await pg.fill('#vinculo-buscar', 'primera');
  await primera.check();
  await pg.check('#vinculo-evidencia');
  await importar(NUEVA, CSV_CORREGIDA, '--sustituir');
  await boton(pg, 'Confirmar el resultado').click();
  await boton(pg, 'Recargar los datos').waitFor();
  const renovadas = pg.waitForResponse('**/filas?**', { timeout: 5000 }).catch(() => null);
  await boton(pg, 'Recargar los datos').click();
  c.que(await renovadas, 'al recargar, la búsqueda sigue con las filas de antes');
  await primera.waitFor();
  c.que(!(await primera.isChecked()) && !(await pg.isChecked('#vinculo-evidencia')), 'al recargar queda algo elegido');
  await pg.check('.area-admin-resultado > .area-admin-filas input[name="vinculo-fila"]');
  await pg.check('#vinculo-evidencia');
  await boton(pg, 'Confirmar el resultado').click();
  await pg.waitForSelector('.area-admin-decidir .success-message');

  // El 304 ahora es de otra persona: la ficha lo enseña y se retira.
  await ir(pg, `${SECCION}?situacion=en_revision&q=carla`, 'tr:has-text("carla-") a');
  await pg.click('tr:has-text("carla-") a');
  await pg.waitForSelector('#vinculo-evidencia');
  c.que((await textoDe(pg, '.area-admin-contraste')).includes('Otra Persona Ficticia Ha cambiado'), 'no señala que el nombre ha cambiado');
  await boton(pg, 'Retirar la vinculación').click();
  await pg.fill('#vinculo-texto', MOTIVO);
  await revisar(pg, 'diálogo de retirar');
  await pg.locator('.area-dialogo button[type="submit"]').click();
  await pg.waitForSelector('.area-admin-decidir .success-message');
  await revisar(pg, 'ficha retirada');

  const suyo = await abrir(area, PASAPORTE, '.area-marcas');
  const main = await textoDe(suyo, 'main');
  for (const t of ['02:43:00', '3.º', '54 km', '8 min 30 s menos que en 2091']) c.que(main.includes(t), `tras confirmar no dice «${t}»`);
  await revisar(suyo, 'pasaporte con dos ediciones');
  await suyo.close();
  const p = await exigir(carla, 'GET', '/api/area/yo/pasaporte');
  c.que(!p.participaciones.length && !p.en_pausa.length, 'la retirada sigue en su Pasaporte');
  c.fin('diferencias señaladas, una confirmada que vuelve a sumar y otra retirada; el resumen y sus listados coinciden');
}

/** 11: despublicar y volver a publicar, desde el panel. */
async function despublica(panel, area) {
  const c = comprobador('11 despublicar');
  const pg = await abrir(panel, `/admin/clasificaciones/${CLASE_ANTIGUA}`, 'input[role="switch"]');
  const estados = async () => {
    const p = await exigir(area, 'GET', '/api/area/yo/pasaporte');
    return `${p.participaciones.length} ${p.en_pausa.map((e) => e.causa)}`;
  };
  const alternar = async (publicar) => {
    await pg.setChecked('input[role="switch"]', publicar);
    await boton(pg, 'Guardar cambios').click();
    await pg.waitForSelector('text=Guardado correctamente.');
  };
  await alternar(false);
  c.que((await estados()) === '1 sin_publicar', `sin publicar: ${await estados()}`);
  await alternar(true);
  c.que((await estados()) === '2 ', `publicada otra vez: ${await estados()}`);
  await pg.close();
  c.fin('sale del cómputo y vuelve sin otra revisión');
}

/** 12, y los estados de error y de sesión de FR-049. */
async function soloSocios(panel, area, bea) {
  const c = comprobador('12 «solo socios», error y sesión caducada');
  const ajustes = await abrir(panel, `${PANEL}/ajustes`, '#ajustes-pasaporte');
  await elegirAcceso(ajustes, 'socios');
  const pg = await abrir(bea, PASAPORTE, 'text=El Pasaporte es para los socios');
  await revisar(pg, 'pasaporte solo para socios');
  c.que((await pedir(bea, 'POST', '/api/area/yo/vinculos', { clasificacion: CLASE, dorsal: '301' })).estado === 403, 'quien no es socio puede solicitar');
  await elegirAcceso(ajustes, 'cuentas');
  await ajustes.close();
  await pg.close();

  const suyo = await area.newPage();
  await suyo.route('**/api/area/yo/pasaporte', (r) => r.abort());
  await ir(suyo, PASAPORTE, 'button:has-text("Reintentar")');
  await revisar(suyo, 'pasaporte con error');
  await suyo.unroute('**/api/area/yo/pasaporte');
  await boton(suyo, 'Reintentar').click();
  await suyo.waitForSelector('.area-tabla');
  await suyo.route('**/api/area/yo/pasaporte', (r) => r.fulfill({ status: 401, json: { error: 'Sesión no válida.' } }));
  await ir(suyo, PASAPORTE, 'main a[href*="/acceso"]');
  await suyo.close();

  const lista = await panel.newPage();
  await lista.route('**/api/admin/area/vinculos?**', (r) => r.abort());
  await ir(lista, SECCION, 'button:has-text("Reintentar")');
  await lista.unroute('**/api/admin/area/vinculos?**');
  await boton(lista, 'Reintentar').click();
  await lista.waitForSelector('.area-admin-paginacion');
  await ir(lista, `${SECCION}/999999`, 'text=Esta vinculación no existe.');
  await lista.close();
  c.fin('la explicación, el reintento en el área y en el panel, y la vuelta al acceso');
}

/** Con el área apagada no existe nada de esto y las clasificaciones quedan como siempre. */
async function apagada(area) {
  const c = comprobador('área apagada');
  await recrearApi({ AREA_ACTIVA: 'no' });
  const panel = await contextoPanel();
  for (const ruta of ['vinculos', 'vinculos-resultado']) c.que((await pedir(panel, 'GET', `/api/admin/area/${ruta}`)).estado === 404, `/api/admin/area/${ruta} no da 404`);
  c.que((await pedir(area, 'GET', '/api/area/yo/pasaporte')).estado === 404, 'el Pasaporte no da 404');
  const pg = await abrir(panel, '/admin/clasificaciones', '.admin-table');
  c.que((await pg.locator('main .info-bar').count()) === 0, 'Clasificaciones enseña algún aviso');
  await ir(pg, '/clasificaciones', 'main');
  c.que((await pg.locator(`a[href="${PASAPORTE}"]`).count()) === 0, 'las clasificaciones enlazan al Pasaporte');
  await panel.close();
  await recrearApi();
  c.fin('404, y Clasificaciones sin avisos ni enlace');
}

try {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) throw Error('faltan ADMIN_USUARIO y ADMIN_PASSWORD');
  psql("UPDATE ajustes_area SET pasaporte_acceso = 'cerrado'");
  const publicoAntes = await contenidoPublico();
  await sembrarPrueba();
  const [ana, bea, carla] = await Promise.all(['Ana', 'Bea', 'Carla'].map(crearCuenta));
  const [panel, area, areaBea, areaCarla] = await Promise.all([contextoPanel(), contextoArea(ana), contextoArea(bea), contextoArea(carla)]);
  const conPrueba = await contenidoPublico();

  await cerrado(area);
  await abrirlo(panel, ana);
  const id = await solicita(area);
  const pg = await aclara(panel, area, id);
  await aprueba(pg, area, id);
  const [rutaDiploma] = await Promise.all([diploma(area, areaBea), conflicto(panel, areaBea), abandono(panel, areaCarla)]);
  await aprobar(panel, (await solicitar(area, CLASE_ANTIGUA, '12')).id);
  const publico = await contenidoPublico();
  if (publico !== conPrueba) fallo('14 /api/content cambia al vincular');
  else if ([COMENTARIO, NOTA, PREGUNTA, 'vinculo'].some((t) => publico.includes(t))) fallo('14 /api/content lleva algo de las solicitudes');
  else ok('14 /api/content, con sus clasificaciones, idéntico antes y después de vincular');
  const enRevision = await corrige(panel, area, rutaDiploma);
  await revisa(enRevision, area, areaCarla);
  await despublica(panel, area);
  await soloSocios(panel, area, areaBea);
  await panel.close();
  await apagada(area);
  if (accesibilidad.length) fallo(`15 accesibilidad y desbordamiento:\n  ${[...new Set(accesibilidad)].join('\n  ')}`);
  else ok(`15 axe 0 y sin desbordamiento en ${vistas} vistas`);
  if (externas.size) fallo(`peticiones a otros orígenes: ${[...externas].join(', ')}`);
  if (erroresJs.length) fallo(`errores de JavaScript: ${erroresJs.join(' | ')}`);
  limpiar();
  if ((await contenidoPublico()) !== publicoAntes) fallo('/api/content no es el de antes');
  else ok('/api/content, como antes de empezar');
} catch (e) {
  fallo(`recorrido interrumpido: ${e.stack ?? e}`);
} finally {
  await browser.close();
  try {
    if (apiCambiada) await recrearApi();
    limpiar();
    const recuento = psql(RECUENTO);
    if (recuento !== recuentoPrevio) fallo(`limpieza: queda «${recuento}» y había «${recuentoPrevio}»`);
    else ok('datos como estaban: prueba, clasificaciones, cuentas, vinculaciones, ajuste, auditoría, sesiones, contador y límites');
  } catch (e) {
    fallo(`limpieza: ${e.message}`);
  }
  console.log(`Tiempo: ${Math.round((Date.now() - comienzo) / 1000)} s.`);
}
