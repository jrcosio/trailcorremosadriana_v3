// Feature 018 · Empresas colaboradoras y ventajas: recorridos a través de Caddy (quickstart.md).
// Uso (desde frontend/, con el Compose de desarrollo en marcha y la migración 0016 aplicada):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-ventajas.mjs [url-base]
//   Con CAPTURAS=<carpeta> guarda además cada vista a 360 y 1440 px, para revisarlas a ojo.
//
// Todo es local y ficticio («Ficticia … <sufijo>»): no hay empresas ni ventajas reales que sembrar.
// Comprueba los trece puntos del quickstart:
//    1. alta de una empresa nueva y de un colaborador que ya existe, con errores en su campo;
//    2. habilitar sin cambiar la web, y publicar el logotipo sin habilitar;
//    3. crear una ventaja, verla antes de publicarla y publicarla: el socio la recibe al recargar;
//    4. la modalidad: el socio Base no recibe la de Colaborador;
//    5. el detalle en dos pulsaciones a 360 px, y el código solo tras «Ver código»;
//    6. retirarla por las cuatro vías: despublicar, deshabilitar, archivar y caducar;
//    7. conflicto entre dos pestañas, en la empresa y en la ventaja;
//    8. orden, búsqueda, filtros, páginas y los números del resumen;
//    9. borrar el colaborador desde «Colaboradores»: aviso y nada borrado;
//   10. cuenta gratuita y antiguo socio: invitación, y 403 sin datos si piden las ventajas;
//   11. si fallan las ventajas, el carnet se ve igual y «Reintentar» funciona;
//   12. `/api/content` idéntico antes y después;
//   13. axe 0 (A/AA) y sin desbordamiento a 320, 360, 768, 1024 y 1440 px.
// Y además: error con «Reintentar» y sesión caducada en el panel, y el área apagada (404).
// Deja los datos como estaban: empresas, ventajas, archivos, cuentas, auditoría, contador y límites.
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { delimiter, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ANCHOS, fallo, navegador, ok } from './comun.mjs';

const base = process.argv[2] ?? 'http://localhost:8080';
const origen = new URL(base).origin;
const raiz = fileURLToPath(new URL('../..', import.meta.url));
const sufijo = Date.now().toString(36);
const PASSWORD = 'una frase de prueba larga';
const CODIGO = `FICTICIO-${sufijo}`;
const DIRECCION = 'Calle Ficticia, 7';
const CONDICIONES = 'Enseñando el carnet.\nNo acumulable a otras ofertas.';
const ETIQUETAS_AXE = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const TODOS_LOS_ANCHOS = [320, ...ANCHOS];
const ADMIN = process.env.ADMIN_USUARIO ?? '';
const CAPTURAS = process.env.CAPTURAS ?? '';
if (CAPTURAS) mkdirSync(CAPTURAS, { recursive: true });
const PANEL = '/admin/area-penasagra';
const SECCION = `${PANEL}/ventajas`;
const INICIO = '/area-penasagra';
const comienzo = Date.now();

const nombreDe = (n) => `Ficticia ${n} ${sufijo}`;
const correoDe = (n) => `${n.toLowerCase()}-${sufijo}@example.test`;
const literal = (texto) => `'${String(texto).replaceAll("'", "''")}'`;
const patronCorreo = literal(`%-${sufijo}@example.test`);
const patronEmpresa = literal(`Ficticia % ${sufijo}`);

// ── Docker ───────────────────────────────────────────────────────────────────────────────────

const docker = (args, env = process.env) => execFileSync('docker', args, { cwd: raiz, env, stdio: ['ignore', 'pipe', 'pipe'] }).toString().trim();
const psql = (sql) => docker(['compose', 'exec', '-T', 'db', 'psql', '-U', 'trail', '-At', '-v', 'ON_ERROR_STOP=1', '-c', sql]);

// Los archivos de Compose con los que se arrancó `web`: `api` se recrea con los mismos.
const archivosCompose = docker(['inspect', '--format', '{{index .Config.Labels "com.docker.compose.project.config_files"}}', docker(['compose', 'ps', '-q', 'web'])]);
let apiCambiada = false;
async function recrearApi(variables = {}) {
  const env = { ...process.env, COMPOSE_FILE: archivosCompose.split(',').join(delimiter), ...variables };
  apiCambiada = Object.keys(variables).length > 0;
  docker(['compose', 'up', '-d', '--no-deps', 'api'], env);
  for (let i = 0; i < 240; i++) {
    if ((await fetch(`${base}/api/ready`).catch(() => null))?.ok) return;
    await new Promise((r) => setTimeout(r, 250));
  }
  throw Error('la API no vuelve a estar disponible');
}

// ── Estado previo y limpieza ─────────────────────────────────────────────────────────────────

const lista = (sql) => psql(sql).split('\n').filter(Boolean);
const clavesPrevias = new Set(lista('SELECT clave FROM limites_login'));
const archivosPrevios = new Set(lista('SELECT clave FROM archivos'));
const contadorPrevio = Number(psql("SELECT valor FROM contadores WHERE nombre = 'socios'"));
const auditoriaPrevia = Number(psql('SELECT coalesce(max(id), 0) FROM auditoria'));
const RECUENTO = "SELECT (SELECT count(*) FROM entidades) || ' ' || (SELECT count(*) FROM fichas_colaborador) || ' ' || (SELECT count(*) FROM ventajas) || ' ' || (SELECT count(*) FROM archivos) || ' ' || (SELECT count(*) FROM cuentas) || ' ' || (SELECT count(*) FROM auditoria)";
const recuentoPrevio = psql(RECUENTO);

function borrarLimites() {
  const nuevas = lista('SELECT clave FROM limites_login').filter((c) => !clavesPrevias.has(c));
  if (nuevas.length) psql(`DELETE FROM limites_login WHERE clave IN (${nuevas.map(literal).join(',')})`);
  return nuevas.length;
}

const subidos = [];
/** Solo los archivos que ha subido esta pasada, y que no estaban antes. */
function borrarSubidos() {
  const claves = subidos.map((u) => u.replace('/media/', '')).filter((c) => /^[0-9a-f]{32}\.\w+$/.test(c) && !archivosPrevios.has(c));
  if (!claves.length) return;
  psql(`DELETE FROM archivos WHERE clave IN (${claves.map(literal).join(',')})`);
  docker(['compose', 'exec', '-T', 'api', 'python', '-c', 'import sys; from app.core.config import get_settings; from app.storage import crear_almacenamiento; a = crear_almacenamiento(get_settings()); [a.borrar(c) for c in sys.argv[1:]]', ...claves]);
}

function limpiar() {
  psql(
    [
      'BEGIN',
      `CREATE TEMP TABLE e018 AS SELECT id FROM entidades WHERE tipo = 'colaborador' AND nombre LIKE ${patronEmpresa}`,
      'CREATE TEMP TABLE f018 AS SELECT id FROM fichas_colaborador WHERE entidad_id IN (SELECT id FROM e018)',
      'CREATE TEMP TABLE v018 AS SELECT id FROM ventajas WHERE ficha_id IN (SELECT id FROM f018)',
      `CREATE TEMP TABLE c018 AS SELECT id FROM cuentas WHERE correo LIKE ${patronCorreo}`,
      'CREATE TEMP TABLE s018 AS SELECT id FROM socios WHERE cuenta_id IN (SELECT id FROM c018)',
      `DELETE FROM auditoria WHERE id > ${auditoriaPrevia} AND ((entidad = 'empresa' AND entidad_id IN (SELECT id::text FROM f018)) OR (entidad = 'ventaja' AND entidad_id IN (SELECT id::text FROM v018)) OR (entidad = 'cuenta' AND entidad_id IN (SELECT id::text FROM c018)) OR (entidad = 'socio' AND entidad_id IN (SELECT id::text FROM s018)) OR (actor_tipo = 'cuenta' AND actor_id IN (SELECT id FROM c018)))`,
      'DELETE FROM ventajas WHERE id IN (SELECT id FROM v018)',
      'DELETE FROM fichas_colaborador WHERE id IN (SELECT id FROM f018)',
      'DELETE FROM entidades WHERE id IN (SELECT id FROM e018)',
      // El trabajador puede haber dejado ya el aviso del alta (feature 017): se retira antes que su cuota.
      'DELETE FROM avisos WHERE cuenta_id IN (SELECT id FROM c018)',
      'DELETE FROM carnets WHERE socio_id IN (SELECT id FROM s018)',
      'DELETE FROM anualidades WHERE socio_id IN (SELECT id FROM s018)',
      'DELETE FROM socios WHERE id IN (SELECT id FROM s018)',
      `DELETE FROM correos WHERE cuenta_id IN (SELECT id FROM c018) OR destinatario LIKE ${patronCorreo}`,
      'DELETE FROM sesiones_cuenta WHERE cuenta_id IN (SELECT id FROM c018)',
      'DELETE FROM tokens_cuenta WHERE cuenta_id IN (SELECT id FROM c018)',
      'DELETE FROM cuentas WHERE id IN (SELECT id FROM c018)',
      `UPDATE contadores SET valor = ${contadorPrevio} WHERE nombre = 'socios'`,
      'COMMIT',
    ].join('; '),
  );
  borrarSubidos();
  return borrarLimites();
}

// ── Navegador ────────────────────────────────────────────────────────────────────────────────

const browser = await navegador();
const externas = new Set();
const erroresJs = [];

async function nuevoContexto(ancho = 1440) {
  const ctx = await browser.newContext({ viewport: { width: ancho, height: 900 } });
  ctx.on('request', (r) => {
    const u = new URL(r.url());
    if (u.origin !== origen && !['data:', 'blob:'].includes(u.protocol)) externas.add(u.origin);
  });
  ctx.on('response', async (r) => {
    if (r.url().endsWith('/api/upload') && r.ok()) subidos.push((await r.json()).url);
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

async function abrir(ctx, ruta, selector) {
  const pg = await ctx.newPage();
  await pg.goto(`${base}${ruta}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector(selector, { timeout: 15000 });
  return pg;
}

const limpio = (t) => (t ?? '').replace(/\s+/g, ' ').trim();
const textoDe = async (pg, selector) => limpio(await pg.textContent(selector, { timeout: 15000 }));
const enfocado = (pg) => pg.evaluate(() => document.activeElement?.id);

const accesibilidad = [];
let vistas = 0;
async function revisar(pg, nombre) {
  const { width } = pg.viewportSize();
  for (const ancho of TODOS_LOS_ANCHOS) {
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

// ── Siembra ──────────────────────────────────────────────────────────────────────────────────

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

/** Una cuota de cortesía desde el panel, como la registra la asociación: con su carnet. */
async function hacerSocio(panel, cuenta, plan) {
  const csrf = (await panel.cookies()).find((c) => c.name === 'penasagra_csrf')?.value ?? '';
  const r = await panel.request.post(`${base}/api/admin/area/cuentas/${cuenta.id}/anualidades`, { headers: { Origin: origen, 'X-CSRF-Token': csrf }, data: { plan, origen: 'cortesia', importe_centimos: 0, motivo: 'Verificación 018', inicio_previsto: null } });
  if (r.status() !== 201) throw Error(`no se pudo registrar la cuota de ${cuenta.nombre}: ${r.status()} ${await r.text()}`);
}

const LOGO = '/reused/logos/logo1.webp';
const slugDe = (nombre) => `ficticia-${nombre.normalize('NFD').replaceAll(/\p{M}/gu, '').toLowerCase()}-${sufijo}`;
function sembrarColaborador(nombre) {
  return Number(psql(`INSERT INTO entidades (tipo, slug, nombre, logo) VALUES ('colaborador', ${literal(slugDe(nombre))}, ${literal(nombreDe(nombre))}, ${literal(LOGO)}) RETURNING id`).split('\n')[0]);
}
function sembrarEmpresa(nombre, { orden = 5, habilitada = true } = {}) {
  return Number(psql(`INSERT INTO fichas_colaborador (entidad_id, habilitada, orden) VALUES (${sembrarColaborador(nombre)}, ${habilitada}, ${orden}) RETURNING id`).split('\n')[0]);
}
/** `n` ventajas publicadas y en vigor de una empresa. */
function sembrarVentajas(empresa, titulo, n = 1, { plan = null, codigo = null } = {}) {
  return lista(
    `INSERT INTO ventajas (ficha_id, titulo, tipo_beneficio, valor, condiciones, inicio, publicada, orden, codigo, plan_id) SELECT ${empresa}, ${literal(titulo)} || CASE WHEN ${n} > 1 THEN ' ' || i ELSE '' END, 'regalo', 'Un café ficticio', ${literal(CONDICIONES)}, now() - interval '1 day', true, i, ${codigo ? literal(codigo) : 'NULL'}, (SELECT id FROM planes_socio WHERE codigo = ${plan ? literal(plan) : 'NULL'}) FROM generate_series(1, ${n}) i RETURNING id`,
  )
    .filter((l) => /^\d+$/.test(l))
    .map(Number);
}

const contenidoPublico = async () => JSON.stringify((await (await fetch(`${base}/api/content`)).json()).data);
/** Lo que el socio recibe ahora mismo, sin caché ni pantalla de por medio. */
async function recibe(area) {
  const r = await area.request.get(`${base}/api/area/yo/ventajas`);
  if (!r.ok()) throw Error(`/api/area/yo/ventajas responde ${r.status()}`);
  return (await r.json()).empresas.flatMap((e) => e.ventajas.map((v) => v.titulo));
}
/** Hace lenta una petición mientras dura `hacer`: así se puede escribir a la vez que sube o guarda. */
async function conRetardo(pg, patron, hacer) {
  await pg.route(patron, async (r) => {
    await new Promise((s) => setTimeout(s, 700));
    await r.continue();
  });
  await hacer();
  await pg.unroute(patron);
}
const GUARDADO = '.area-admin-aviso-accion .success-message';
async function guardar(pg, boton = 'Guardar cambios') {
  await pg.click(`button:has-text("${boton}")`);
  await pg.waitForSelector(GUARDADO, { timeout: 15000 });
}
const diaDeAqui = (dias) => new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Madrid' }).format(new Date(Date.now() + dias * 86400000));

// ── Recorridos ───────────────────────────────────────────────────────────────────────────────

/** 1–3 y 12: de no haber nada a que el socio reciba su primera ventaja. */
async function deCeroAlSocio(panel, socio, publicoAntes) {
  const c = comprobador('1–3 y 12 alta, ventaja y publicación');
  const pg = await abrir(panel, SECCION, '.area-admin-pestanas');
  if (Number(psql('SELECT count(*) FROM fichas_colaborador')) === 0) c.que((await textoDe(pg, '.admin-empty')).includes('Todavía no hay empresas en el área.'), 'el listado vacío no lo dice');
  await revisar(pg, 'empresas sin ninguna');

  // 1. Alta con errores en su campo y el foco en el primero. SC-001: se mide hasta publicar.
  const desde = Date.now();
  await pg.click('text=Añadir empresa');
  await pg.waitForSelector('#empresa-nombre');
  c.que((await textoDe(pg, '#empresa-existente + *')).length > 0, 'no dice nada de los colaboradores que ya existen');
  await pg.click('text=Crear la empresa');
  await pg.waitForSelector('#empresa-nombre-error');
  c.que((await enfocado(pg)) === 'empresa-nombre', `el foco va a «${await enfocado(pg)}»`);
  c.que((await pg.locator('#empresa-logo-error').count()) === 1, 'no pide el logotipo');
  await pg.setInputFiles('#empresa-logo', { name: 'folleto.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4') });
  c.que((await textoDe(pg, '#empresa-logo-error')) === 'Elige una imagen JPG, PNG o WebP.', 'admite un PDF como logotipo');
  await Promise.all([pg.waitForResponse('**/api/upload'), pg.setInputFiles('#empresa-logo', { name: 'falsa.png', mimeType: 'image/png', buffer: Buffer.from('no es una imagen') })]);
  await pg.waitForFunction(() => document.querySelector('#empresa-logo-error')?.textContent === 'Elige una imagen JPG, PNG o WebP.');
  c.que((await pg.locator('.upload-preview').count()) === 0, 'una imagen falsa pasa por buena');
  await pg.fill('#empresa-web', 'http://ficticia.example');
  await pg.click('text=Crear la empresa');
  await pg.waitForSelector('#empresa-web-error');
  await revisar(pg, 'alta de empresa con errores');
  // El logotipo primero y lo demás mientras sube: no se pierde, y hasta que termina no se puede crear.
  const logo = await pg.screenshot({ clip: { x: 0, y: 0, width: 240, height: 160 } });
  await conRetardo(pg, '**/api/upload', async () => {
    await pg.setInputFiles('#empresa-logo', { name: 'logo.png', mimeType: 'image/png', buffer: logo });
    await pg.fill('#empresa-nombre', nombreDe('Alfa'));
    await pg.fill('#empresa-web', 'https://ficticia.example');
    c.que(await pg.isDisabled('button:has-text("Crear la empresa")'), 'se puede crear con el logotipo a medio subir');
    await pg.waitForSelector('.upload-preview');
  });
  c.que((await pg.inputValue('#empresa-nombre')) === nombreDe('Alfa') && (await pg.inputValue('#empresa-web')) === 'https://ficticia.example', 'al subir el logotipo se pierde lo escrito');
  await pg.click('text=Crear la empresa');
  await pg.waitForURL(/\/ventajas\/\d+$/);
  await pg.waitForSelector('#empresa-descripcion');
  const empresa = Number(pg.url().split('/').pop());
  c.que((await textoDe(pg, '.area-admin-estado .status-pill')) === 'Sin habilitar', 'no nace sin habilitar');
  c.que((await pg.locator('input[role="switch"]:checked').count()) === 0, 'nace con algún interruptor puesto');

  // 2. Un error del servidor nombra el campo; habilitar no cambia la web pública.
  await pg.fill('#empresa-descripcion', 'Empresa inventada para la verificación.');
  await pg.fill('#empresa-direccion', DIRECCION);
  await pg.fill('#empresa-correo', 'sin arroba');
  await pg.click('button:has-text("Guardar cambios")');
  c.que((await textoDe(pg, '.area-admin-aviso-accion .error-message')).includes('correo de contacto'), 'el error no nombra el correo de contacto');
  await pg.fill('#empresa-correo', 'contacto@ficticia.example');
  await pg.fill('#empresa-telefono', '600 000 000');
  await pg.check('input[aria-label="Habilitada en el área"]');
  // Lo que se escribe mientras se guarda sigue pendiente.
  await conRetardo(pg, '**/api/admin/area/empresas/*', async () => {
    await pg.click('button:has-text("Guardar cambios")');
    await pg.fill('#empresa-descripcion', 'Corregida mientras se guardaba.');
    await pg.waitForSelector(GUARDADO, { timeout: 15000 });
  });
  c.que((await pg.inputValue('#empresa-descripcion')) === 'Corregida mientras se guardaba.', 'se pierde lo escrito mientras se guardaba');
  c.que(psql(`SELECT descripcion FROM fichas_colaborador WHERE id = ${empresa}`) === 'Empresa inventada para la verificación.', 'guarda algo que no se había enviado');
  await guardar(pg);
  c.que(psql(`SELECT descripcion FROM fichas_colaborador WHERE id = ${empresa}`) === 'Corregida mientras se guardaba.', 'no guarda después lo que quedaba pendiente');
  c.que((await textoDe(pg, '.area-admin-estado .status-pill')) === 'Habilitada', 'no queda habilitada');
  c.que((await contenidoPublico()) === publicoAntes, 'habilitarla cambia /api/content');
  await revisar(pg, 'ficha de empresa');

  // 3. Ventaja: errores, borrador, vista previa y publicación.
  await pg.click('text=Nueva ventaja');
  await pg.waitForSelector('#ventaja-titulo');
  await pg.click('text=Guardar borrador');
  await pg.waitForSelector('#ventaja-titulo-error');
  c.que((await enfocado(pg)) === 'ventaja-titulo', `el foco va a «${await enfocado(pg)}»`);
  await revisar(pg, 'ventaja nueva con errores');
  await pg.fill('#ventaja-titulo', nombreDe('ventaja'));
  await pg.selectOption('#ventaja-tipo_beneficio', 'porcentaje');
  await pg.fill('#ventaja-valor', '10 % en toda la compra');
  await pg.fill('#ventaja-condiciones', CONDICIONES);
  await pg.fill('#ventaja-codigo', CODIGO);
  await pg.fill('#ventaja-desde', diaDeAqui(0));
  await pg.fill('#ventaja-hasta', diaDeAqui(-1));
  await pg.click('text=Guardar borrador');
  await pg.waitForSelector('#ventaja-hasta-error');
  await pg.fill('#ventaja-hasta', diaDeAqui(0));
  await pg.click('text=Guardar borrador');
  await pg.waitForURL(/\/ventajas\/\d+\/\d+$/);
  await pg.waitForSelector('.area-admin-vista-previa .area-ventajas-lista');
  c.que((await textoDe(pg, '.publish-card .status-pill')) === 'Borrador', 'no nace en borrador');
  const previa = await textoDe(pg, '.area-admin-vista-previa');
  for (const dato of [nombreDe('ventaja'), '10 % en toda la compra', 'No acumulable', DIRECCION, 'Ver código', 'Es para todos los socios']) c.que(previa.includes(dato), `la vista previa no enseña «${dato}»`);
  c.que((await recibe(socio)).length === 0, 'el socio recibe un borrador');
  await pg.fill('#ventaja-ambito', 'Solo en la tienda ficticia');
  c.que((await textoDe(pg, '.area-admin-vista-previa')).includes('Tienes cambios sin guardar'), 'la vista previa no avisa de lo que falta por guardar');
  await guardar(pg, 'Guardar y publicar');
  c.que((await textoDe(pg, '.publish-card .status-pill')) === 'Visible', 'publicada, no queda visible');
  const segundos = Math.round((Date.now() - desde) / 1000);
  await pg.waitForFunction(() => document.querySelector('.area-admin-vista-previa')?.textContent.includes('Solo en la tienda ficticia'));
  await revisar(pg, 'editor de ventaja');
  c.que((await recibe(socio)).includes(nombreDe('ventaja')), 'el socio no la recibe');
  c.que((await contenidoPublico()) === publicoAntes, 'publicar la ventaja cambia /api/content');
  const ruta = new URL(pg.url()).pathname;

  // Un colaborador que ya está en la web, y su logotipo publicado sin habilitarlo en el área.
  sembrarColaborador('Beta');
  await pg.goto(`${base}${SECCION}/nueva`, { waitUntil: 'networkidle' });
  await pg.click('text=Añadir al área');
  c.que((await enfocado(pg)) === 'empresa-colaborador', 'sin elegir colaborador, el foco no va a la lista');
  await pg.selectOption('#empresa-colaborador', { label: `${nombreDe('Beta')} (sin publicar en la web)` });
  await pg.click('text=Añadir al área');
  await pg.waitForURL(/\/ventajas\/\d+$/);
  await pg.check('input[aria-label="Logotipo en la web pública"]');
  await guardar(pg);
  const publico = await contenidoPublico();
  c.que(publico.includes(nombreDe('Beta')) && !publico.includes(nombreDe('Alfa')), 'publicar el logotipo no lo lleva a la web, o lleva otro');
  c.que((await textoDe(pg, '.area-admin-estado .status-pill')) === 'Sin habilitar', 'publicar el logotipo la habilita en el área');
  await pg.uncheck('input[aria-label="Logotipo en la web pública"]');
  await guardar(pg);
  c.que((await contenidoPublico()) === publicoAntes, 'al retirar el logotipo la web no vuelve a su estado');
  await pg.close();
  c.fin(`de cero a publicada en ${segundos} s sin salir de la sección; los errores van a su campo, la web pública no cambia, el borrador se ve antes de publicar y el socio lo recibe después`);
  return { empresa, ruta };
}

/** 4, 5 y 11: lo que ve cada socio en su inicio. */
async function elSocio(ana, beto) {
  const c = comprobador('4, 5 y 11 el directorio del socio');
  c.que(!(await recibe(ana)).includes('Solo Colaborador'), 'el socio Base recibe la de Colaborador');
  c.que((await recibe(beto)).includes('Solo Colaborador') && (await recibe(beto)).includes(nombreDe('ventaja')), 'el socio Colaborador no recibe las dos');

  const pg = await abrir(ana, INICIO, '.area-ventajas-lista');
  await pg.setViewportSize({ width: 360, height: 900 });
  const orden = await pg.$$eval('.area-carnet, .area-ventajas', (es) => es.map((e) => e.className));
  c.que(orden[0].includes('area-carnet') && orden[1].includes('area-ventajas'), 'las ventajas no van debajo del carnet');
  c.que(!(await pg.content()).includes(CODIGO), 'el código está en la página sin haberlo pedido');
  await revisar(pg, 'inicio con ventajas');
  // SC-007: una pulsación hasta las condiciones y la dirección; y también con el teclado.
  const ventaja = pg.locator('.area-ventajas-lista details', { hasText: nombreDe('ventaja') });
  await ventaja.locator('summary').focus();
  await pg.keyboard.press('Enter');
  for (const dato of ['No acumulable', DIRECCION, 'Solo en la tienda ficticia', 'contacto@ficticia.example']) c.que(await ventaja.getByText(dato).first().isVisible(), `el detalle no enseña «${dato}»`);
  c.que((await ventaja.locator('a[href="tel:600000000"]').count()) === 1, 'el teléfono no se puede pulsar');
  c.que(!(await ventaja.textContent()).includes(CODIGO), 'el código se ve al abrir el detalle');
  await ventaja.getByRole('button', { name: 'Ver código' }).click();
  c.que((await ventaja.locator('code').textContent()) === CODIGO, 'no enseña el código');
  await revisar(pg, 'ventaja abierta con su código');
  await ventaja.getByRole('button', { name: 'Ocultar código' }).click();
  c.que((await ventaja.locator('code').count()) === 0, 'el código no se vuelve a ocultar');
  const web = pg.locator('.area-ventajas-empresa a').first();
  c.que((await web.getAttribute('rel')) === 'noopener noreferrer' && (await web.getAttribute('target')) === '_blank', 'el enlace a su web dice de dónde viene');

  // 11. El directorio falla y el carnet no.
  await pg.route('**/api/area/yo/ventajas', (r) => r.abort());
  await pg.reload({ waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-ventajas button:has-text("Reintentar")');
  c.que((await pg.locator('.area-carnet').count()) === 1, 'sin ventajas no se ve el carnet');
  await revisar(pg, 'inicio con error en las ventajas');
  await pg.unroute('**/api/area/yo/ventajas');
  await pg.click('.area-ventajas button:has-text("Reintentar")');
  await pg.waitForSelector('.area-ventajas-lista');
  await pg.close();
  c.fin('cada uno recibe las de su modalidad; detalle y dirección con una pulsación, el código al pedirlo y, si falla, el carnet se ve igual');
}

/** 6: despublicar, deshabilitar, archivar y caducar, desde sus botones. */
async function retirar(panel, ana, { empresa, ruta }) {
  const c = comprobador('6 retirar por las cuatro vías');
  const titulo = nombreDe('ventaja');
  const ve = async (si, tras) => c.que((await recibe(ana)).includes(titulo) === si, `${tras}: el socio ${si ? 'no la recibe' : 'la sigue recibiendo'}`);
  const editor = await abrir(panel, ruta, '#ventaja-titulo');
  await editor.fill('#ventaja-descripcion', 'Sin guardar todavía');
  await guardar(editor, 'Despublicar');
  await ve(false, 'despublicada');
  c.que((await editor.inputValue('#ventaja-descripcion')) === 'Sin guardar todavía', 'despublicar pierde lo que faltaba por guardar');
  c.que(psql(`SELECT descripcion FROM ventajas WHERE id = ${ruta.split('/').pop()}`) === '', 'despublicar guarda lo que no se ha pedido guardar');
  await guardar(editor, 'Guardar y publicar');
  await ve(true, 'publicada otra vez');

  const ficha = await abrir(panel, `${SECCION}/${empresa}`, '#empresa-nombre');
  await ficha.uncheck('input[aria-label="Habilitada en el área"]');
  await guardar(ficha);
  await ve(false, 'deshabilitada');
  await ficha.waitForFunction(() => document.querySelector('.area-admin-tabla-ventajas')?.textContent.includes('La empresa no está habilitada en el área.'));
  await ficha.check('input[aria-label="Habilitada en el área"]');
  await guardar(ficha);
  await ve(true, 'habilitada otra vez');

  await ficha.fill('#empresa-orden', '7');
  await ficha.click('text=Archivar la empresa');
  await ficha.waitForSelector('.area-dialogo');
  c.que((await textoDe(ficha, '.area-dialogo')).includes('Su logotipo no está en la web pública'), 'la confirmación no habla de la web pública');
  await revisar(ficha, 'archivar una empresa');
  await ficha.keyboard.press('Escape');
  await ficha.waitForSelector('.area-dialogo', { state: 'detached' });
  await ve(true, 'cancelado el archivado');
  await ficha.click('text=Archivar la empresa');
  await ficha.click('.area-dialogo button:has-text("Archivar")');
  await ficha.waitForSelector(GUARDADO);
  await ve(false, 'archivada');
  c.que((await ficha.inputValue('#empresa-orden')) === '7', 'archivar pierde lo que faltaba por guardar');
  c.que(await ficha.isDisabled('input[aria-label="Habilitada en el área"]'), 'archivada, se puede habilitar');
  await ficha.waitForSelector('.area-admin-tabla-ventajas');
  c.que((await ficha.locator('text=Nueva ventaja').count()) === 0, 'archivada, ofrece añadir ventajas');
  await revisar(ficha, 'empresa archivada');
  await ficha.click('text=Recuperar la empresa');
  await ficha.waitForSelector('text=Archivar la empresa');
  await ve(false, 'recuperada, pero sin habilitar');
  await ficha.check('input[aria-label="Habilitada en el área"]');
  await guardar(ficha);
  await ve(true, 'recuperada y habilitada');

  await editor.fill('#ventaja-desde', diaDeAqui(-3));
  await editor.fill('#ventaja-hasta', diaDeAqui(-1));
  await guardar(editor);
  await ve(false, 'caducada');
  c.que((await textoDe(editor, '.publish-card')).includes('Terminó el'), 'caducada, no dice cuándo terminó');
  await editor.fill('#ventaja-hasta', '');
  await guardar(editor);
  await ve(true, 'sin último día');
  for (const pg of [editor, ficha]) await pg.close();
  c.fin('desaparece en la consulta siguiente y vuelve al deshacerlo; lo que faltaba por guardar no se pierde');
}

/** 7 y 9: dos pestañas con los mismos datos, y borrar desde «Colaboradores». */
async function conflictos(panel) {
  const c = comprobador('7 y 9 conflictos y borrado');
  const empresa = sembrarEmpresa('Gamma', { habilitada: false });
  const [ventaja] = sembrarVentajas(empresa, 'Para el conflicto');
  for (const [ruta, campo] of [[`${SECCION}/${empresa}`, '#empresa-nombre'], [`${SECCION}/${empresa}/${ventaja}`, '#ventaja-titulo']]) {
    const [una, otra] = [await abrir(panel, ruta, campo), await abrir(panel, ruta, campo)];
    const nuevo = `${await una.inputValue(campo)}`.replace(' ', ' una ');
    await una.fill(campo, nuevo);
    await guardar(una);
    await otra.fill(campo, 'Ficticia que no debe guardarse');
    await otra.click('button:has-text("Guardar cambios")');
    await otra.waitForSelector('text=Recargar los datos');
    c.que((await textoDe(otra, '.area-admin-aviso-accion .error-message')).includes('No se ha sobrescrito nada'), `${campo}: no lo explica`);
    if (campo === '#empresa-nombre') await revisar(otra, 'conflicto en una empresa');
    await otra.click('text=Recargar los datos');
    await otra.waitForFunction(([s, v]) => document.querySelector(s)?.value === v, [campo, nuevo]);
    for (const pg of [una, otra]) await pg.close();
  }
  c.que(psql("SELECT count(*) FROM entidades WHERE nombre LIKE '%no debe guardarse%'") === '0', 'el conflicto ha sobrescrito la empresa');
  // Una ventaja abierta con el número de otra empresa.
  const ajena = await abrir(panel, `${SECCION}/${empresa + 1000}/${ventaja}`, '.admin-card h2');
  c.que((await textoDe(ajena, '.admin-card h2')) === 'No se encuentra lo que buscas.', 'una ventaja se abre desde otra empresa');
  await ajena.goto(`${base}${SECCION}/999999999`, { waitUntil: 'networkidle' });
  c.que((await textoDe(ajena, '.admin-card h2')) === 'Esta empresa no existe.', 'una empresa que no existe no lo dice');

  await ajena.goto(`${base}/admin/colaboradores`, { waitUntil: 'networkidle' });
  await ajena.click(`button[aria-label^="Eliminar"][aria-label*="${sufijo}"][aria-label*="Gamma"]`);
  await ajena.click('text=Eliminar contenido');
  const aviso = ajena.locator('text=tiene una ficha en el Área Peñasagra');
  await aviso.waitFor({ timeout: 15000 });
  await ajena.waitForSelector('.confirm-modal', { state: 'detached' });
  c.que(await aviso.isVisible(), 'el aviso del borrado no se ve');
  if (CAPTURAS) await ajena.screenshot({ path: join(CAPTURAS, 'borrar-con-ficha-1440.png') });
  c.que(psql(`SELECT count(*) FROM fichas_colaborador WHERE id = ${empresa}`) === '1', 'se ha borrado la ficha');
  await ajena.close();
  c.fin('se guarda una sola edición y la otra puede recargar; un colaborador con ficha no se borra y se explica');
}

/** 8: los dos listados con sus filtros en la dirección y los números del resumen. */
async function listados(panel) {
  const c = comprobador('8 listados y resumen');
  const [delta, epsilon] = [sembrarEmpresa('Delta', { orden: 2 }), sembrarEmpresa('Épsilon', { orden: 1, habilitada: false })];
  sembrarVentajas(delta, 'De Delta', 28, { codigo: CODIGO });
  sembrarVentajas(epsilon, 'De Épsilon', 1);
  const FILAS = '.area-admin-tabla-ventajas tbody tr';
  const cuantas = (pg, n) => pg.waitForFunction(([s, k]) => document.querySelectorAll(s).length === k, [FILAS, n], { timeout: 15000 });
  const pg = await abrir(panel, `${SECCION}?q=${sufijo}`, FILAS);
  const nombres = (await pg.locator(`${FILAS} td:first-child`).allTextContents()).map(limpio);
  // Por su número de orden y, a igual número, por nombre: Épsilon (1) va antes que Delta (2).
  const [i, j] = [nombres.indexOf(nombreDe('Épsilon')), nombres.indexOf(nombreDe('Delta'))];
  c.que(i >= 0 && i < j, `el orden es ${nombres.join(', ')}`);
  c.que(limpio(await pg.locator(FILAS, { hasText: 'Delta' }).textContent()).includes('28 (se ven 28)'), 'no cuenta las ventajas de Delta');
  await revisar(pg, 'listado de empresas');
  await pg.fill('.area-admin-filtros input[type="search"]', `épsilon ${sufijo}`);
  await cuantas(pg, 1);
  await pg.selectOption('.area-admin-filtros select', 'habilitada');
  await pg.waitForSelector('.admin-empty');
  c.que(new URL(pg.url()).searchParams.get('estado') === 'habilitada', `la dirección es ${pg.url()}`);

  await pg.click('.area-admin-pestanas a:has-text("Todas las ventajas")');
  await pg.waitForSelector(FILAS);
  c.que(new URL(pg.url()).search === '?vista=ventajas', `la pestaña lleva a ${new URL(pg.url()).search}`);
  await pg.fill('.area-admin-filtros input[type="search"]', `delta ${sufijo}`);
  await pg.waitForFunction(() => document.querySelector('.area-admin-paginacion')?.textContent.includes('Del 1 al 25 de 28'));
  await cuantas(pg, 25);
  c.que(!(await pg.content()).includes(CODIGO) && (await pg.content()).includes('Con código'), 'el listado enseña el código o no dice que lo hay');
  await revisar(pg, 'listado de ventajas');
  await pg.click('text=Siguiente');
  await cuantas(pg, 3);
  await pg.fill('.area-admin-filtros input[type="search"]', CODIGO);
  await pg.waitForSelector('.admin-empty');
  await pg.fill('.area-admin-filtros input[type="search"]', `épsilon ${sufijo}`);
  await cuantas(pg, 1);
  c.que((await textoDe(pg, FILAS)).includes('La empresa no está habilitada en el área.'), 'no dice por qué no se ve');

  // Error con «Reintentar», y los números del resumen, que abren su listado con el mismo total.
  await pg.route('**/api/admin/area/ventajas?*', (r) => r.abort());
  await pg.selectOption('.area-admin-filtros select', 'oculta');
  await pg.waitForSelector('.area-admin-error button');
  await revisar(pg, 'listado con error');
  await pg.unroute('**/api/admin/area/ventajas?*');
  await pg.click('.area-admin-error button');
  await cuantas(pg, 1);
  await pg.goto(`${base}${PANEL}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('#ventajas-titulo');
  await revisar(pg, 'resumen con empresas y ventajas');
  for (const titulo of ['Empresas habilitadas', 'Ventajas a la vista']) {
    const enlace = pg.locator('.area-admin-avisos-grid a', { hasText: titulo });
    const [href, total] = [await enlace.getAttribute('href'), Number(await enlace.locator('strong').textContent())];
    const suListado = await abrir(panel, href, '.area-admin-paginacion');
    const rango = await textoDe(suListado, '.area-admin-paginacion .table-total');
    c.que(total > 0 && rango.endsWith(` de ${total}`), `${titulo}: ${total} en el resumen y «${rango}» en ${href}`);
    await suListado.close();
  }
  await pg.goto(`${base}${PANEL}/auditoria`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-auditoria a[href*="/ventajas/"]');
  c.que(!(await pg.content()).includes(CODIGO), 'la auditoría enseña un código');
  await pg.close();

  const caducada = await contextoPanel();
  const otra = await abrir(caducada, SECCION, FILAS);
  await caducada.clearCookies();
  await otra.click('.area-admin-pestanas a:has-text("Todas las ventajas")');
  await otra.waitForSelector('input[name="username"]');
  await caducada.close();
  c.fin('orden, búsqueda por nombre y título (nunca por código), estados, páginas, error, sesión caducada y totales iguales que en el resumen');
}

/** 10: quien no es socio. */
async function noSocios(dani, eva) {
  const c = comprobador('10 quien no es socio');
  for (const [cuenta, frase] of [[dani, 'son solo para socios con la cuota al día.'], [eva, 'Renueva para volver a verlas.']]) {
    const ctx = await contextoArea(cuenta);
    const pg = await abrir(ctx, INICIO, '.area-ventajas');
    const invitacion = await textoDe(pg, '.area-ventajas');
    c.que(invitacion.includes(frase), `${cuenta.nombre} lee «${invitacion}»`);
    c.que((await pg.getAttribute('.area-ventajas a', 'href')) === '/area-penasagra/membresia', `${cuenta.nombre} no tiene el enlace a Mi membresía`);
    c.que(!(await pg.content()).includes('Ficticia'), `${cuenta.nombre} ve el nombre de una empresa`);
    await revisar(pg, `invitación a ${cuenta.nombre}`);
    const r = await ctx.request.get(`${base}/api/area/yo/ventajas`);
    const cuerpo = await r.text();
    c.que(r.status() === 403 && !/Ficticia|FICTICIO/.test(cuerpo), `${cuenta.nombre} recibe ${r.status()} ${cuerpo}`);
    await ctx.close();
  }
  c.que((await fetch(`${base}/api/area/yo/ventajas`)).status === 401, 'sin sesión no da 401');
  c.fin('invitación con enlace a Mi membresía, sin nombres ni números, y 403 sin datos');
}

/** Con el área apagada no existe nada de esto. */
async function apagada(ana) {
  const c = comprobador('área apagada');
  await recrearApi({ AREA_ACTIVA: 'no' });
  const ctx = await contextoPanel();
  for (const ruta of ['admin/area/empresas', 'admin/area/ventajas', 'admin/area/empresas/disponibles']) c.que((await ctx.request.get(`${base}/api/${ruta}`)).status() === 404, `/api/${ruta} no da 404`);
  c.que((await ana.request.get(`${base}/api/area/yo/ventajas`)).status() === 404, 'las ventajas del socio no dan 404');
  await ctx.close();
  await recrearApi();
  c.fin('las rutas dan 404');
}

try {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) throw Error('faltan ADMIN_USUARIO y ADMIN_PASSWORD');
  const publicoAntes = await contenidoPublico();
  const panel = await contextoPanel();
  const [ana, beto, dani, eva] = [await crearCuenta('Ana'), await crearCuenta('Beto'), await crearCuenta('Dani'), await crearCuenta('Eva')];
  await hacerSocio(panel, ana, 'base');
  await hacerSocio(panel, beto, 'colaborador');
  await hacerSocio(panel, eva, 'base');
  psql(`UPDATE anualidades SET inicio = inicio - interval '13 months', fin = fin - interval '13 months' WHERE socio_id = (SELECT id FROM socios WHERE cuenta_id = ${eva.id})`);
  const [area, areaColaborador] = [await contextoArea(ana, 360), await contextoArea(beto)];

  const primera = await deCeroAlSocio(panel, area, publicoAntes);
  sembrarVentajas(primera.empresa, 'Solo Colaborador', 1, { plan: 'colaborador' });
  await elSocio(area, areaColaborador);
  // Cada uno con sus empresas: no se estorban.
  await Promise.all([retirar(panel, area, primera).then(() => noSocios(dani, eva)), conflictos(panel), listados(panel)]);
  await panel.close();
  await apagada(area);
  if (accesibilidad.length) fallo(`13 accesibilidad y desbordamiento:\n  ${[...new Set(accesibilidad)].join('\n  ')}`);
  else ok(`13 axe 0 y sin desbordamiento en ${vistas} vistas`);
  if (externas.size) fallo(`peticiones a otros orígenes: ${[...externas].join(', ')}`);
  if (erroresJs.length) fallo(`errores de JavaScript: ${erroresJs.join(' | ')}`);
  limpiar();
  if ((await contenidoPublico()) !== publicoAntes) fallo('12 /api/content no es el de antes');
  else ok('12 /api/content idéntico antes y después');
} catch (e) {
  fallo(`recorrido interrumpido: ${e.stack ?? e}`);
} finally {
  await browser.close();
  try {
    if (apiCambiada) await recrearApi();
    limpiar();
    const recuento = psql(RECUENTO);
    if (recuento !== recuentoPrevio) fallo(`limpieza: quedan ${recuento} y había ${recuentoPrevio} (colaboradores y patrocinadores, fichas, ventajas, archivos, cuentas, auditoría)`);
    else ok(`datos como estaban: empresas, ventajas, archivos (${subidos.length} subido), cuentas, auditoría, contador y límites`);
  } catch (e) {
    fallo(`limpieza: ${e.message}`);
  }
  console.log(`Tiempo: ${Math.round((Date.now() - comienzo) / 1000)} s.`);
}
