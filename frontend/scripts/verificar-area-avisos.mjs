// Feature 017 · Avisos de vencimiento y proceso periódico: recorridos a través de Caddy (quickstart.md).
// Uso (desde frontend/, con el Compose de desarrollo en marcha y la migración 0015 aplicada):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-avisos.mjs [url-base]
//   Con CAPTURAS=<carpeta> guarda además cada vista a 360 y 1440 px, para revisarlas a ojo.
//
// Todo es local: los socios se siembran por SQL, la orden se lanza con `docker compose exec` y los
// correos se leen en Mailpit. Comprueba:
//    1. un aviso por persona, con renovación manual y automática, y nada al repetir la orden;
//    2. renovar con el aviso en la cola: queda «Omitido · Ya había renovado»;
//    3. una cuota terminada: un solo aviso de caducidad;
//    4. los días perdidos: un solo correo y los anteriores, omitidos;
//    5. un aviso fallido: verlo, reintentarlo y recibirlo; y otro que ya no procede;
//    6. reenviar desde la ficha del socio, el rechazo con uno en la cola y la auditoría;
//    7. los días de aviso: error en su campo, guardado y conflicto entre dos pestañas;
//    8. las plantillas con datos de ejemplo;
//    9. la alerta del resumen aparece a las cuatro horas y desaparece al ejecutar la orden;
//   10. la confirmación de una cuota en efectivo y de otra de cortesía;
//   11. axe 0 (A/AA) y sin desbordamiento a 320, 360, 768, 1024 y 1440 px;
//   12. error con «Reintentar», sesión caducada, teclado y área apagada (404 y orden sin efecto).
// Exige estar dentro del horario de envío (9:00–21:00): fuera, lo dice y se salta lo que depende de él.
// Deja los datos como estaban: cuentas, avisos, correos, ajustes, procesos, contador, límites y Mailpit.
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { delimiter, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ANCHOS, fallo, navegador, ok } from './comun.mjs';

const base = process.argv[2] ?? 'http://localhost:8080';
const origen = new URL(base).origin;
const MAILPIT = process.env.MAILPIT_URL ?? 'http://127.0.0.1:8025';
const raiz = fileURLToPath(new URL('../..', import.meta.url));
const sufijo = Date.now().toString(36);
const PASSWORD = 'una frase de prueba larga';
const ETIQUETAS_AXE = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const TODOS_LOS_ANCHOS = [320, ...ANCHOS];
const ADMIN = process.env.ADMIN_USUARIO ?? '';
const CAPTURAS = process.env.CAPTURAS ?? '';
if (CAPTURAS) mkdirSync(CAPTURAS, { recursive: true });
const PANEL = '/admin/area-penasagra';
const comienzo = Date.now();

const correoDe = (nombre) => `${nombre}-${sufijo}@example.test`;
const literal = (texto) => `'${String(texto).replaceAll("'", "''")}'`;
const patron = literal(`%-${sufijo}@example.test`);

// ── Docker ───────────────────────────────────────────────────────────────────────────────────

const docker = (args, env = process.env) => execFileSync('docker', args, { cwd: raiz, env, stdio: ['ignore', 'pipe', 'pipe'] }).toString().trim();
const psql = (sql) => docker(['compose', 'exec', '-T', 'db', 'psql', '-U', 'trail', '-At', '-v', 'ON_ERROR_STOP=1', '-c', sql]);
const filas = (sql) => JSON.parse(psql(`SELECT coalesce(json_agg(f), '[]') FROM (${sql}) f`));

/** La orden que en producción lanza la tarea programada. */
const procesarAvisos = () => docker(['compose', 'exec', '-T', 'api', 'python', '-m', 'app.cli', 'procesar-avisos']);

let pausado = false;
/** El `worker` en pausa deja los avisos en la cola: es inmediato y no pierde nada. */
function pausar(si) {
  if (si === pausado) return;
  docker(['compose', si ? 'pause' : 'unpause', 'worker']);
  pausado = si;
}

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

const clavesPrevias = new Set(psql('SELECT clave FROM limites_login').split('\n').filter(Boolean));
const contadorPrevio = Number(psql("SELECT valor FROM contadores WHERE nombre = 'socios'"));
const auditoriaPrevia = Number(psql('SELECT coalesce(max(id), 0) FROM auditoria'));
const ajustesPrevios = psql('SELECT row_to_json(a) FROM ajustes_area a');
const avisosPrevio = psql("SELECT row_to_json(p) FROM procesos p WHERE nombre = 'avisos'");
const avisosDeAntes = Number(psql('SELECT count(*) FROM avisos'));

function borrarLimites() {
  const nuevas = psql('SELECT clave FROM limites_login').split('\n').filter((c) => c && !clavesPrevias.has(c));
  if (nuevas.length) psql(`DELETE FROM limites_login WHERE clave IN (${nuevas.map(literal).join(',')})`);
  return nuevas.length;
}

const restaurarAjustes = () => psql(`UPDATE ajustes_area a SET dias_aviso = x.dias_aviso, aviso_caducidad = x.aviso_caducidad, horas_alerta = x.horas_alerta, version = x.version, actualizado_en = x.actualizado_en FROM json_populate_record(NULL::ajustes_area, ${literal(ajustesPrevios)}::json) x WHERE a.id = x.id`);

function limpiar() {
  psql(
    [
      'BEGIN',
      `CREATE TEMP TABLE c017 AS SELECT id FROM cuentas WHERE correo LIKE ${patron}`,
      'CREATE TEMP TABLE s017 AS SELECT id FROM socios WHERE cuenta_id IN (SELECT id FROM c017)',
      `DELETE FROM auditoria WHERE id > ${auditoriaPrevia} AND ((entidad = 'socio' AND entidad_id IN (SELECT id::text FROM s017)) OR (entidad = 'cuenta' AND entidad_id IN (SELECT id::text FROM c017)) OR (actor_tipo = 'cuenta' AND actor_id IN (SELECT id FROM c017)) OR (accion = 'ajustes.modificados' AND actor_id = (SELECT id FROM administradores WHERE usuario = ${literal(ADMIN)})))`,
      'DELETE FROM avisos WHERE cuenta_id IN (SELECT id FROM c017)',
      'DELETE FROM carnets WHERE socio_id IN (SELECT id FROM s017)',
      'DELETE FROM anualidades WHERE socio_id IN (SELECT id FROM s017)',
      'DELETE FROM pagos WHERE cuenta_id IN (SELECT id FROM c017)',
      'DELETE FROM suscripciones WHERE cuenta_id IN (SELECT id FROM c017)',
      'DELETE FROM socios WHERE id IN (SELECT id FROM s017)',
      `DELETE FROM correos WHERE cuenta_id IN (SELECT id FROM c017) OR destinatario LIKE ${patron}`,
      'DELETE FROM sesiones_cuenta WHERE cuenta_id IN (SELECT id FROM c017)',
      'DELETE FROM tokens_cuenta WHERE cuenta_id IN (SELECT id FROM c017)',
      'DELETE FROM cuentas WHERE id IN (SELECT id FROM c017)',
      `UPDATE contadores SET valor = ${contadorPrevio} WHERE nombre = 'socios'`,
      "DELETE FROM procesos WHERE nombre = 'avisos'",
      ...(avisosPrevio ? [`INSERT INTO procesos SELECT * FROM json_populate_record(NULL::procesos, ${literal(avisosPrevio)}::json)`] : []),
      'COMMIT',
    ].join('; '),
  );
  restaurarAjustes();
  return borrarLimites();
}

// ── Mailpit ──────────────────────────────────────────────────────────────────────────────────

async function mensajesPara(destinatario) {
  const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:"${destinatario}"`)}&limit=50`);
  if (!r.ok) throw Error(`Mailpit respondió ${r.status}`);
  const { messages } = await r.json();
  return messages.filter((m) => m.To.some((x) => x.Address === destinatario));
}

const textoCorreo = async (m) => (await (await fetch(`${MAILPIT}/api/v1/message/${m.ID}`)).json()).Text;

/** Espera hasta que `condicion` se cumple (o se acaban los segundos) y devuelve su valor. */
async function esperar(condicion, segundos = 40) {
  for (const limite = Date.now() + segundos * 1000; ; ) {
    const valor = await condicion();
    if (valor || Date.now() > limite) return valor;
    await new Promise((r) => setTimeout(r, 400));
  }
}

const enCola = () => Number(psql(`SELECT count(*) FROM avisos WHERE estado = 'pendiente' AND cuenta_id IN (SELECT id FROM cuentas WHERE correo LIKE ${patron})`));
const colaVacia = () => esperar(() => enCola() === 0);

// ── Navegador ────────────────────────────────────────────────────────────────────────────────

const browser = await navegador();
const externas = new Set();
const erroresJs = [];

async function nuevoContexto() {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  ctx.on('request', (r) => {
    const u = new URL(r.url());
    if (u.origin !== origen && !u.protocol.startsWith('data')) externas.add(u.origin);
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

async function abrir(ctx, ruta, selector) {
  const pg = await ctx.newPage();
  await pg.goto(`${base}${ruta}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector(selector, { timeout: 15000 });
  return pg;
}

const limpio = (t) => (t ?? '').replace(/\s+/g, ' ').trim();
const textoDe = async (pg, selector) => limpio(await pg.textContent(selector, { timeout: 15000 }));

const accesibilidad = [];
let vistas = 0;
async function revisar(pg, nombre) {
  for (const ancho of TODOS_LOS_ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    const { violations } = await new AxeBuilder({ page: pg }).withTags(ETIQUETAS_AXE).analyze();
    for (const v of violations) accesibilidad.push(`${ancho}px ${nombre}: ${v.id} (${v.nodes.map((n) => n.target.join(' ')).join(', ')})`);
    const anchoDoc = await pg.evaluate(() => document.documentElement.scrollWidth);
    if (anchoDoc > ancho) accesibilidad.push(`${ancho}px ${nombre}: desborda (${anchoDoc} px)`);
    if (CAPTURAS && (ancho === 360 || ancho === 1440)) await pg.screenshot({ path: join(CAPTURAS, `${nombre.replaceAll(/[^\p{L}\d]+/gu, '-')}-${ancho}.png`), fullPage: true });
    vistas += 1;
  }
  await pg.setViewportSize({ width: 1440, height: 900 });
}

function comprobador(nombre) {
  const mal = [];
  return {
    que: (condicion, detalle) => condicion || mal.push(detalle),
    fin: (mensaje) => (mal.length ? fallo(`${nombre}:\n  ${mal.join('\n  ')}`) : ok(`${nombre}: ${mensaje}`)),
  };
}

// ── Siembra ──────────────────────────────────────────────────────────────────────────────────

const PLAN = "(SELECT id FROM planes_socio WHERE codigo = 'base')";

async function crearCuenta(nombre) {
  const correo = correoDe(nombre.toLowerCase());
  const registrar = () =>
    fetch(`${base}/api/area/cuentas`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origen }, body: JSON.stringify({ nombre, apellidos: 'Prueba Peñasagra', correo, password: PASSWORD, acepta_condiciones: true }) });
  let r = await registrar();
  // El límite de registros por IP (10 por hora, feature 013) se libera si lo abrió esta pasada.
  if (r.status === 429 && borrarLimites()) r = await registrar();
  if (r.status !== 201) throw Error(`no se pudo crear ${correo}: ${r.status}`);
  return { id: Number(psql(`UPDATE cuentas SET correo_verificado_en = now() WHERE correo = ${literal(correo)} RETURNING id`).split('\n')[0]), correo, nombre };
}

/** Un socio con una cuota de un año que termina en `fin` (una expresión de SQL). */
function hacerSocio(cuenta, fin, renovacion = 'manual') {
  psql(
    [
      'BEGIN',
      `WITH n AS (UPDATE contadores SET valor = valor + 1 WHERE nombre = 'socios' RETURNING valor) INSERT INTO socios (cuenta_id, numero, plan_id, renovacion, creado_en) SELECT ${cuenta.id}, valor, ${PLAN}, ${literal(renovacion)}, ${fin} - interval '1 year' FROM n`,
      `INSERT INTO anualidades (socio_id, plan_id, inicio, fin, origen, importe_centimos, motivo, creado_en) SELECT id, plan_id, ${fin} - interval '1 year', ${fin}, 'cortesia', 0, 'Verificación 017', ${fin} - interval '1 year' FROM socios WHERE cuenta_id = ${cuenta.id}`,
      'COMMIT',
    ].join('; '),
  );
  cuenta.socio = Number(psql(`SELECT id FROM socios WHERE cuenta_id = ${cuenta.id}`));
}

function conRenovacion(cuenta, fin) {
  hacerSocio(cuenta, fin, 'automatica');
  psql(`INSERT INTO suscripciones (cuenta_id, plan_id, situacion, importe_centimos, stripe_price_id, modo_real, clave_idempotencia, stripe_checkout_id, stripe_subscription_id, estado_stripe, periodo_fin) VALUES (${cuenta.id}, ${PLAN}, 'vigente', 2000, 'price_verificacion', false, ${literal(`suscripcion-verificacion-${sufijo}`)}, ${literal(`cs_test_${sufijo}`)}, ${literal(`sub_test_${sufijo}`)}, 'active', ${fin})`);
}

/** El servidor de correo rechazó el aviso: como lo deja el `worker` tras un error permanente. */
function hacerFallar(cuenta) {
  psql(
    [
      'BEGIN',
      `UPDATE correos SET estado = 'fallido', intentos = 1, ultimo_error = 'Error permanente: SMTPRecipientsRefused 550' WHERE id IN (SELECT correo_id FROM avisos WHERE cuenta_id = ${cuenta.id} AND estado = 'pendiente')`,
      `UPDATE avisos SET estado = 'fallido', resuelto_en = now() WHERE cuenta_id = ${cuenta.id} AND estado = 'pendiente'`,
      'COMMIT',
    ].join('; '),
  );
}

const avisosDe = (cuenta) => filas(`SELECT tipo, dias, estado, motivo_omision, reenvio FROM avisos WHERE cuenta_id = ${cuenta.id} ORDER BY id`);
const describir = (cuenta) => avisosDe(cuenta).map((a) => `${a.tipo}${a.dias ? ` ${a.dias}` : ''} ${a.estado}${a.motivo_omision ? ` (${a.motivo_omision})` : ''}`).sort().join(', ');

/** Cuota registrada desde el panel, como el diálogo de la ficha. */
async function registrarCuota(panel, cuenta, datos) {
  const csrf = (await panel.cookies()).find((c) => c.name === 'penasagra_csrf')?.value ?? '';
  const r = await panel.request.post(`${base}/api/admin/area/cuentas/${cuenta.id}/anualidades`, { headers: { Origin: origen, 'X-CSRF-Token': csrf }, data: { plan: 'base', motivo: 'Verificación 017', inicio_previsto: null, ...datos } });
  if (r.status() !== 201) throw Error(`no se pudo registrar la cuota de ${cuenta.nombre}: ${r.status()} ${await r.text()}`);
}

// ── Recorridos ───────────────────────────────────────────────────────────────────────────────

const AVISOS = `${PANEL}/avisos`;
const FILAS = '.area-admin-tabla-avisos tbody tr';

/** 1–4 y 10: lo que sale, lo que no y las confirmaciones. */
async function loQueSale(panel, p) {
  const c = comprobador('1–4 y 10 avisos y confirmaciones');
  pausar(true);
  const salida = procesarAvisos();
  c.que(/^Avisos: \d+ revisados, 6 creados, \d+ omitidos, 0 con error\.$/m.test(salida), `la orden dice «${salida}»`);
  c.que(!salida.includes('@') && !salida.includes('Prueba'), 'la salida de la orden lleva datos personales');
  // Con su aviso todavía en la cola, Carla renueva; Eva y Hugo reciben un rechazo del servidor.
  await registrarCuota(panel, p.carla, { origen: 'cortesia', importe_centimos: 0, inicio_previsto: psql(`SELECT to_char(max(fin) AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"') FROM anualidades WHERE socio_id = ${p.carla.socio}`) });
  hacerFallar(p.eva);
  hacerFallar(p.hugo);
  psql(`UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Verificación 017' WHERE id = ${p.hugo.socio}`);
  await registrarCuota(panel, p.fermin, { origen: 'manual', medio: 'efectivo', importe_centimos: 1234 });
  await registrarCuota(panel, p.gala, { origen: 'cortesia', importe_centimos: 0 });
  pausar(false);
  c.que(await colaVacia(), 'la cola no se vacía');

  const esperado = [
    [p.ana, 'vencimiento 30 omitido (atrasado), vencimiento 7 enviado', 1, 'Ana, a 7 días'],
    [p.beto, 'proximo_cargo 30 omitido (atrasado), proximo_cargo 7 enviado', 1, 'Beto, con renovación automática'],
    [p.carla, 'renovacion enviado, vencimiento 30 omitido (atrasado), vencimiento 7 omitido (renovada)', 1, 'Carla, que renovó antes'],
    [p.dani, 'caducada enviado, vencimiento 1 omitido (atrasado), vencimiento 30 omitido (atrasado), vencimiento 7 omitido (atrasado)', 1, 'Dani, con la cuota terminada'],
    [p.fermin, 'alta enviado', 1, 'Fermín, en efectivo'],
    [p.gala, 'alta enviado', 1, 'Gala, de cortesía'],
  ];
  for (const [cuenta, avisos, n, quien] of esperado) {
    c.que(describir(cuenta) === avisos, `${quien}: ${describir(cuenta)}`);
    const correos = await mensajesPara(cuenta.correo);
    // El registro de la cuenta manda su verificación, que no es un aviso.
    c.que(correos.length === n + 1, `${quien}: ${correos.length - 1} correos`);
  }
  const ultimo = async (cuenta) => textoCorreo((await mensajesPara(cuenta.correo))[0]);
  c.que((await ultimo(p.ana)).includes('/area-penasagra/membresia'), 'el aviso manual no enlaza a renovar');
  const cargo = await ultimo(p.beto);
  c.que(!/hemos cobrado|te hemos cargado|cobro realizado/i.test(cargo), 'el aviso del cargo lo da por hecho');
  c.que(cargo.includes('20,00'), 'el aviso del cargo no dice el importe aceptado');
  for (const cuenta of [p.fermin, p.gala]) c.que(!/en línea|Stripe|recibo/i.test(await ultimo(cuenta)), `la confirmación de ${cuenta.nombre} habla de un pago en línea`);

  const otra = procesarAvisos();
  c.que(/ 0 creados, 0 omitidos, 0 con error/.test(otra), `al repetir la orden: «${otra}»`);
  c.que(enCola() === 0, 'al repetir la orden hay avisos nuevos');
  c.fin('uno por persona, los perdidos y lo renovado quedan omitidos, y repetir la orden no manda nada');
}

/** 5: las pestañas, los filtros, reintentar un fallido y otro que ya no procede. */
async function listado(panel, p) {
  const c = comprobador('5 listado y reintentar');
  const pg = await abrir(panel, `${AVISOS}?estado=fallido&q=${sufijo}`, FILAS);
  c.que((await pg.locator(FILAS).count()) === 2, 'no salen los dos fallidos');
  const pestanas = await textoDe(pg, '.area-admin-pestanas');
  const total = (estado) => Number(psql(`SELECT count(*) FROM avisos WHERE estado = '${estado}' AND cuenta_id IN (SELECT id FROM cuentas WHERE correo LIKE ${patron})`));
  c.que(pestanas === `En cola0Fallidos2Enviados${total('enviado')}Omitidos${total('omitido')}`, `las pestañas dicen «${pestanas}»`);
  const fila = limpio(await pg.locator(FILAS, { hasText: 'Eva' }).textContent());
  c.que(fila.includes('SMTPRecipientsRefused 550') && fila.includes('1 intento'), `la fila de Eva dice «${fila}»`);
  c.que(!(await textoDe(pg, 'main, .admin-body')).includes('@example.test'), 'el listado muestra una dirección');
  await revisar(pg, 'avisos fallidos');

  await pg.click('button[aria-label*="de Eva"]');
  await pg.waitForSelector('.area-admin-aviso-accion .success-message');
  c.que((await textoDe(pg, '.area-admin-aviso-accion')).includes('vuelve a la cola'), 'no dice que vuelve a la cola');
  c.que(await pg.evaluate(() => document.activeElement?.classList.contains('area-admin-aviso-accion')), 'el foco no va al mensaje');
  await pg.locator(FILAS, { hasText: 'Eva' }).waitFor({ state: 'detached' });
  await pg.click('button[aria-label*="de Hugo"]');
  await pg.waitForSelector('.area-admin-aviso-accion .area-admin-alerta-bloque');
  c.que((await textoDe(pg, '.area-admin-aviso-accion')).includes('ya no procede'), 'no dice que ya no procede');
  await pg.waitForSelector('.admin-empty');
  await colaVacia();
  c.que(describir(p.eva).includes('vencimiento 1 enviado') && (await mensajesPara(p.eva.correo)).length === 2, `Eva: ${describir(p.eva)}`);
  c.que(describir(p.hugo).includes('omitido (suspendido)') && (await mensajesPara(p.hugo.correo)).length === 1, `Hugo: ${describir(p.hugo)}`);

  // Las pestañas y los filtros cambian la dirección y el listado sin recargar.
  await pg.click('.area-admin-pestanas a:has-text("Omitidos")');
  await pg.waitForSelector(FILAS);
  c.que(new URL(pg.url()).searchParams.get('estado') === 'omitido', `la dirección es ${pg.url()}`);
  c.que((await textoDe(pg, '.area-admin-tabla-avisos')).includes('Ya había renovado.'), 'falta el motivo de Carla');
  await revisar(pg, 'avisos omitidos');
  await pg.selectOption('.area-admin-filtros-socios select', 'proximo_cargo');
  await pg.waitForFunction((s) => document.querySelectorAll(s).length === 1, FILAS);
  c.que((await textoDe(pg, FILAS)).includes('Beto'), 'el filtro por tipo no deja solo a Beto');
  await pg.fill('.area-admin-filtros-socios input[type="date"] >> nth=0', '2099-01-02');
  await pg.waitForSelector('.admin-empty');
  await pg.fill('.area-admin-filtros-socios input[type="date"] >> nth=1', '2099-01-01');
  await pg.waitForSelector('#avisos-fechas-error');
  await revisar(pg, 'avisos vacíos con error de fechas');

  // Con el teclado: la pestaña «Enviados» y sus filas.
  await pg.goto(`${base}${AVISOS}?q=${sufijo}`, { waitUntil: 'networkidle' });
  c.que((await textoDe(pg, '.area-admin-pestanas [aria-current]')).startsWith('En cola'), 'sin estado no se abre «En cola»');
  await pg.focus('.area-admin-pestanas a:has-text("Enviados")');
  await pg.keyboard.press('Enter');
  await pg.waitForSelector(FILAS);
  await revisar(pg, 'avisos enviados');

  // Error con «Reintentar» y sesión caducada (FR-045).
  await pg.route('**/api/admin/area/avisos*', (r) => r.abort());
  await pg.click('.area-admin-pestanas a:has-text("Omitidos")');
  await pg.waitForSelector('.area-admin-error button');
  await revisar(pg, 'avisos con error');
  await pg.unroute('**/api/admin/area/avisos*');
  await pg.click('.area-admin-error button');
  await pg.waitForSelector(FILAS);
  await pg.close();
  const caducada = await contextoPanel();
  const otra = await abrir(caducada, AVISOS, '.area-admin-pestanas');
  await caducada.clearCookies();
  await otra.click('.area-admin-pestanas a:has-text("Enviados")');
  await otra.waitForSelector('input[name="username"]');
  await caducada.close();
  c.fin('pestañas con sus totales, filtros en la dirección, el fallido sale, el suspendido queda omitido, y error, sesión caducada y teclado');
}

/** 6: el histórico del socio y «Reenviar un aviso». */
async function ficha(panel, p) {
  const c = comprobador('6 reenviar desde la ficha');
  const pg = await abrir(panel, `${PANEL}/socios/${p.ana.socio}`, '#avisos-titulo');
  const bloque = '.area-admin-bloque-avisos';
  c.que((await pg.locator(`${bloque} tbody tr`).count()) === 2, 'el histórico no tiene los dos avisos de Ana');
  await revisar(pg, 'ficha del socio con avisos');
  pausar(true);
  await pg.click('text=Reenviar un aviso');
  const opciones = (await pg.locator('.area-admin-reenviables label').allTextContents()).map(limpio);
  c.que(JSON.stringify(opciones) === JSON.stringify(['Fin de la cuota', 'Confirmación de alta']), `se ofrece: ${opciones.join(', ')}`);
  await pg.click('.area-dialogo button[type="submit"]');
  c.que((await textoDe(pg, '.area-dialogo [role="alert"]')) === 'Elige qué aviso quieres reenviar.', 'sin elegir no avisa');
  await revisar(pg, 'reenviar un aviso');
  await pg.check('.area-admin-reenviables input[value="vencimiento"]');
  await pg.click('.area-dialogo button[type="submit"]');
  await pg.waitForSelector(`${bloque} .success-message`);
  await pg.waitForFunction((s) => document.querySelectorAll(s).length === 3, `${bloque} tbody tr`);
  // Otro igual mientras espera en la cola se rechaza y se explica (US6.6).
  await pg.click('text=Reenviar un aviso');
  await pg.check('.area-admin-reenviables input[value="vencimiento"]');
  await pg.click('.area-dialogo button[type="submit"]');
  await pg.waitForSelector(`${bloque} .error-message`);
  c.que((await textoDe(pg, `${bloque} .error-message`)).startsWith('Ya hay un reenvío de este aviso en la cola.'), 'no explica el rechazo');
  pausar(false);
  c.que(await colaVacia(), 'el reenvío no sale');
  c.que((await mensajesPara(p.ana.correo)).length === 3, 'Ana no recibe el reenvío, o recibe más de uno');
  await pg.reload({ waitUntil: 'networkidle' });
  const primera = await textoDe(pg, `${bloque} tbody tr`);
  c.que(primera.includes('Reenvío') && primera.includes('Enviado'), `la primera fila dice «${primera}»`);
  c.que((await textoDe(pg, '.area-admin-auditoria')).includes('Aviso reenviado'), 'no está en las últimas acciones');
  const [auditado] = filas(`SELECT accion, datos::text FROM auditoria WHERE id > ${auditoriaPrevia} AND accion = 'aviso.reenviado'`);
  c.que(auditado && !auditado.datos.includes('@'), `la auditoría guarda ${JSON.stringify(auditado)}`);
  // A quien tiene la membresía suspendida no hay nada que reenviarle.
  await pg.goto(`${base}${PANEL}/socios/${p.hugo.socio}`, { waitUntil: 'networkidle' });
  c.que((await pg.locator(`${bloque} button`).count()) === 0, 'se ofrece reenviar a un socio suspendido');
  await pg.close();
  c.fin('solo lo que procede, con confirmación; sale una vez, se rechaza el repetido y queda auditado sin dirección');
}

/** 7 y 8: los ajustes, el conflicto entre dos pestañas y las plantillas. */
async function ajustes(panel) {
  const c = comprobador('7–8 ajustes y plantillas');
  const pg = await abrir(panel, `${PANEL}/ajustes`, '.area-admin-plantillas');
  const otra = await abrir(panel, `${PANEL}/ajustes`, '.area-admin-plantillas');
  c.que((await pg.inputValue('#ajustes-dias')) === '30, 7, 1', `los días son ${await pg.inputValue('#ajustes-dias')}`);
  await revisar(pg, 'ajustes');
  await pg.fill('#ajustes-dias', '30, 30, 0');
  await pg.fill('#ajustes-horas', '1');
  await pg.click('button[type="submit"]');
  await pg.waitForSelector('#ajustes-dias-error');
  c.que((await pg.evaluate(() => document.activeElement?.id)) === 'ajustes-dias', 'el foco no va al campo con error');
  c.que((await pg.locator('#ajustes-horas-error').count()) === 1, 'falta el error de las horas');
  await revisar(pg, 'ajustes con errores');
  await pg.fill('#ajustes-dias', '3, 15');
  await pg.fill('#ajustes-horas', '4');
  await pg.click('button[type="submit"]');
  await pg.waitForSelector('.area-admin-ajustes .success-message');
  c.que((await pg.inputValue('#ajustes-dias')) === '15, 3', 'los días no quedan de mayor a menor');
  c.que(psql('SELECT dias_aviso, horas_alerta, version FROM ajustes_area') === `{15,3}|4|${JSON.parse(ajustesPrevios).version + 1}`, `se guardó ${psql('SELECT * FROM ajustes_area')}`);
  await otra.fill('#ajustes-dias', '60');
  await otra.click('button[type="submit"]');
  await otra.waitForSelector('.area-admin-ajustes .area-admin-error button');
  c.que(psql('SELECT dias_aviso FROM ajustes_area') === '{15,3}', 'el conflicto ha sobrescrito');
  await revisar(otra, 'ajustes con conflicto');
  await otra.click('.area-admin-ajustes .area-admin-error button');
  await otra.waitForFunction(() => document.querySelector('#ajustes-dias').value === '15, 3');
  await otra.close();
  await pg.fill('#ajustes-dias', '');
  c.que((await textoDe(pg, '#ajustes-dias-ayuda')).includes('Sin recordatorios'), 'sin días no se explica qué pasa');
  restaurarAjustes();

  const nombres = await pg.locator('.area-admin-plantillas a').evaluateAll((as) => as.map((a) => a.getAttribute('href').split('/').pop()));
  c.que(nombres.length >= 18, `solo hay ${nombres.length} plantillas`);
  for (const nombre of nombres) {
    await pg.goto(`${base}${PANEL}/ajustes/${nombre}`, { waitUntil: 'networkidle' });
    const texto = await textoDe(pg, '.area-admin-correo-ejemplo').catch(() => '');
    c.que(texto.length > 60 && !/undefined|null|None|\{\w+\}/.test(texto), `la plantilla ${nombre} dice «${texto.slice(0, 80)}»`);
    c.que((await pg.locator('.admin-body input, .admin-body textarea').count()) === 0, `la plantilla ${nombre} se puede editar`);
    if (nombre === 'proximo_cargo') await revisar(pg, 'plantilla');
  }
  await pg.goto(`${base}${PANEL}/ajustes/no_existe`, { waitUntil: 'networkidle' });
  c.que((await textoDe(pg, '.admin-body')).includes('Esta plantilla no existe.'), 'una plantilla desconocida no lo dice');
  await pg.close();
  c.fin(`errores en su campo, guardado con versión, conflicto sin sobrescribir y ${nombres.length} plantillas de solo lectura`);
}

/** 9: la alerta por un proceso parado. */
async function salud(panel) {
  const c = comprobador('9 salud en el resumen');
  psql("UPDATE procesos SET ultimo_exito_en = now() - interval '4 hours' WHERE nombre = 'avisos'");
  const pg = await abrir(panel, PANEL, '#procesos-titulo');
  const alerta = '.area-admin-alertas';
  c.que((await pg.locator(alerta).count()) === 1 && (await textoDe(pg, alerta)).includes('Avisos de la cuota.'), 'con cuatro horas no hay alerta');
  await revisar(pg, 'resumen con alerta');
  procesarAvisos();
  await pg.reload({ waitUntil: 'networkidle' });
  await pg.waitForSelector('#procesos-titulo');
  // Los demás procesos pueden no haberse lanzado nunca en local: solo cuenta el de los avisos.
  const quedan = (await pg.locator(alerta).count()) ? await textoDe(pg, alerta) : '';
  c.que(!quedan.includes('Avisos de la cuota.'), `sigue la alerta: ${quedan}`);
  // Cada número abre el listado con el mismo total (SC-008).
  for (const [titulo, estado] of [['Avisos en cola', 'pendiente'], ['Avisos fallidos', 'fallido']]) {
    const enlace = pg.locator('.area-admin-avisos-grid a', { hasText: titulo });
    const total = await enlace.locator('strong').textContent();
    c.que(total === psql(`SELECT count(*) FROM avisos WHERE estado = '${estado}'`), `${titulo}: ${total}`);
    c.que((await enlace.getAttribute('href')) === `${AVISOS}?estado=${estado}`, `${titulo} enlaza a ${await enlace.getAttribute('href')}`);
  }
  c.que((await pg.locator('.area-admin-cuotas-grid a', { hasText: 'Cobros de cuota fallidos' }).count()) === 1, 'faltan los cobros fallidos');
  await revisar(pg, 'resumen sin alertas');
  await pg.close();
  c.fin('la alerta aparece a las cuatro horas, desaparece al terminar bien la orden y los números enlazan a su listado');
}

/** 12: con el área apagada no existe nada de esto. */
async function apagada() {
  const c = comprobador('12 área apagada');
  await recrearApi({ AREA_ACTIVA: 'no' });
  const salida = procesarAvisos();
  c.que(salida === 'El área está apagada: no hay nada que hacer.', `la orden dice «${salida}»`);
  const ctx = await contextoPanel();
  for (const ruta of ['avisos', 'ajustes', 'plantillas', 'plantillas/vencimiento']) {
    const r = await ctx.request.get(`${base}/api/admin/area/${ruta}`);
    c.que(r.status() === 404, `/${ruta} responde ${r.status()}`);
  }
  const pg = await abrir(ctx, AVISOS, '.area-admin-aviso');
  c.que((await textoDe(pg, '.area-admin-aviso')).includes('Esta sección no está disponible.'), 'el panel no dice que no está disponible');
  c.que((await pg.locator('.sidebar-label-area').count()) === 0, 'el grupo sigue en la barra lateral');
  await ctx.close();
  await recrearApi();
  c.fin('las rutas dan 404, el panel no muestra el grupo y la orden no hace nada');
}

try {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) throw Error('faltan ADMIN_USUARIO y ADMIN_PASSWORD');
  const hora = Number(new Intl.DateTimeFormat('es-ES', { hour: 'numeric', hourCycle: 'h23', timeZone: 'Europe/Madrid' }).format(new Date()));
  const enHorario = hora >= 9 && hora < 21;
  const panel = await contextoPanel();
  if (enHorario) {
    const p = {};
    for (const nombre of ['Ana', 'Beto', 'Carla', 'Dani', 'Eva', 'Fermin', 'Gala', 'Hugo']) p[nombre.toLowerCase()] = await crearCuenta(nombre);
    hacerSocio(p.ana, "date_trunc('minute', now()) + interval '6 days 12 hours'");
    conRenovacion(p.beto, "date_trunc('minute', now()) + interval '6 days 12 hours'");
    hacerSocio(p.carla, "date_trunc('minute', now()) + interval '6 days 12 hours'");
    hacerSocio(p.dani, "date_trunc('minute', now()) - interval '1 day'");
    hacerSocio(p.eva, "date_trunc('minute', now()) + interval '12 hours'");
    hacerSocio(p.hugo, "date_trunc('minute', now()) + interval '12 hours'");
    // Las verificaciones del registro salen antes de empezar a contar.
    await esperar(() => psql(`SELECT count(*) FROM correos WHERE estado = 'pendiente' AND destinatario LIKE ${patron}`) === '0');
    await loQueSale(panel, p);
    // Los ajustes no cambian nada de lo que miran los otros dos recorridos.
    await Promise.all([listado(panel, p).then(() => ficha(panel, p)), ajustes(panel)]);
  } else {
    console.log('AVISO fuera del horario de envío (9:00–21:00): no se comprueba lo que depende de él (1–6 y 10); lo cubren las pruebas con reloj.');
    procesarAvisos();
    await ajustes(panel);
  }
  await salud(panel);
  await panel.close();
  await apagada();
  if (accesibilidad.length) fallo(`11 accesibilidad y desbordamiento:\n  ${accesibilidad.join('\n  ')}`);
  else ok(`11 axe 0 y sin desbordamiento en ${vistas} vistas`);
  if (externas.size) fallo(`peticiones a otros orígenes: ${[...externas].join(', ')}`);
  if (erroresJs.length) fallo(`errores de JavaScript: ${erroresJs.join(' | ')}`);
} catch (e) {
  fallo(`recorrido interrumpido: ${e.stack ?? e}`);
} finally {
  await browser.close();
  try {
    pausar(false);
    if (apiCambiada) await recrearApi();
    const limites = limpiar();
    const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(sufijo)}`, { method: 'DELETE' }).catch(() => null);
    const restos = psql(`SELECT count(*) FROM cuentas WHERE correo LIKE ${patron}`);
    const iguales = psql('SELECT row_to_json(a) FROM ajustes_area a') === ajustesPrevios && psql("SELECT row_to_json(p) FROM procesos p WHERE nombre = 'avisos'") === avisosPrevio;
    const avisos = Number(psql('SELECT count(*) FROM avisos'));
    if (restos !== '0' || !iguales || avisos !== avisosDeAntes || !r?.ok) fallo(`limpieza: ${restos} cuentas, ${avisos} avisos (antes ${avisosDeAntes}), ajustes y procesos ${iguales ? 'iguales' : 'distintos'}, Mailpit ${r?.ok ? 'limpio' : 'sin limpiar'}`);
    else ok(`datos como estaban: cuentas, avisos, correos, ajustes, procesos y contador; ${limites} claves de límite borradas y Mailpit limpio`);
  } catch (e) {
    fallo(`limpieza: ${e.message}`);
  }
  console.log(`Tiempo: ${Math.round((Date.now() - comienzo) / 1000)} s.`);
}
