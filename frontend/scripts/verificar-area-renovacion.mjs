// Feature 016 · Renovación automática de la cuota: recorridos a través de Caddy (quickstart.md).
// Uso (desde frontend/, con el Compose de desarrollo en marcha y la migración 0014 aplicada):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-renovacion.mjs [url-base]
//   Con CAPTURAS=<carpeta> guarda además cada vista a 360 y 1440 px, para revisarlas a ojo.
//   Con --stripe recorre en su lugar Stripe en modo de pruebas, con relojes (nivel 2, más abajo).
//
// Todo es local y Stripe no se toca: `api` se recrea con credenciales ficticias
// (`sk_test_verificacion`), que Stripe rechaza, y los estados se siembran por SQL. Comprueba:
//   - elegir la renovación (US1): la manual aparece elegida, la automática pide una casilla sin
//     marcar, el resumen dice cuánto y cuándo se cobra, sin aceptar no se envía nada, y la
//     petición solo lleva la modalidad, la renovación y la aceptación;
//   - la activación con un año ya pagado (US2): «Hoy no se cobra nada» y el primer cargo al final;
//   - el bloque Renovación en sus estados y el inicio (US3–US5), con sus botones y ninguno más;
//   - desactivarla en tres pulsaciones desde el inicio (SC-005); volver a activarla, descartar y el
//     portal; si Stripe no lo confirma, no cambia nada y se puede reintentar;
//   - Mis pagos, el resultado de un cobro fallido y la explicación antes de la baja;
//   - avisos firmados: uno que no se puede consultar queda para que Stripe lo repita, y uno con
//     otra firma no deja rastro;
//   - panel (US8–US10): ficha del socio y «Resincronizar», cuotas con su aviso, pagos reembolsados
//     y en disputa, incidencias nuevas y el neto del resumen frente a un recuento independiente;
//   - axe 0 (A/AA) y sin desbordamiento a 320, 360, 768, 1024 y 1440 px en todas las vistas.
// Deja los datos como estaban: retira todo lo de `*-<sufijo>@example.test`, las claves nuevas de
// `limites_login` y sus mensajes de Mailpit, y devuelve el contador de socios, los planes y la API.
import AxeBuilder from '@axe-core/playwright';
import { execFile, execFileSync, spawn } from 'node:child_process';
import { createHmac } from 'node:crypto';
import { existsSync, mkdirSync, statSync } from 'node:fs';
import { delimiter, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';
import { ANCHOS, fallo, navegador, ok } from './comun.mjs';

const argumentos = process.argv.slice(2);
const base = argumentos.find((a) => !a.startsWith('--')) ?? 'http://localhost:8080';
const origen = new URL(base).origin;
const CON_STRIPE = argumentos.includes('--stripe');
const ejecutar = promisify(execFile);
const MAILPIT = process.env.MAILPIT_URL ?? 'http://127.0.0.1:8025';
const raiz = fileURLToPath(new URL('../..', import.meta.url));
const sufijo = Date.now().toString(36);
const PASSWORD = 'una frase de prueba larga';
const ETIQUETAS_AXE = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const TODOS_LOS_ANCHOS = [320, ...ANCHOS];
const PRECIO_UNICO = `price_verificacion${sufijo}`;
const PRECIO_ANUAL = `price_verificacionanual${sufijo}`;
// Credenciales ficticias: solo tienen el prefijo de las de Stripe; Stripe las rechaza.
const FICTICIAS = { PAGOS_ACTIVOS: 'si', STRIPE_SECRET_KEY: 'sk_test_verificacion', STRIPE_WEBHOOK_SECRET: 'whsec_verificacion' };
const SIN_CREDENCIALES = { PAGOS_ACTIVOS: 'si', STRIPE_SECRET_KEY: '', STRIPE_WEBHOOK_SECRET: '' };
const VARIABLES_PAGOS = Object.keys(FICTICIAS);
const ADMIN = process.env.ADMIN_USUARIO ?? '';
const CAPTURAS = process.env.CAPTURAS ?? '';
if (CAPTURAS) mkdirSync(CAPTURAS, { recursive: true });

const correoDe = (nombre) => `${nombre}-${sufijo}@example.test`;
const literal = (texto) => `'${String(texto).replaceAll("'", "''")}'`;
const patron = literal(`%-${sufijo}@example.test`);
const creadas = [0]; // sus números: una baja anonimiza el correo
const DE_LA_PASADA = () => `(correo LIKE ${patron} OR id IN (${creadas.join(',')}))`;

// ── Docker: base de datos y la API con otras variables ───────────────────────────────────────

const docker = (args, env = process.env) => execFileSync('docker', args, { cwd: raiz, env, stdio: ['ignore', 'pipe', 'pipe'] }).toString().trim();
const psql = (sql) => docker(['compose', 'exec', '-T', 'db', 'psql', '-U', 'trail', '-At', '-v', 'ON_ERROR_STOP=1', '-c', sql]);

// Archivos de Compose con los que se arrancó `web`: `api` se recrea con los mismos (con solo
// compose.yaml se apagaría el área en local).
const idWeb = docker(['compose', 'ps', '-q', 'web']);
const archivosCompose = docker(['inspect', '--format', '{{index .Config.Labels "com.docker.compose.project.config_files"}}', idWeb]);

async function esperarApi() {
  for (let i = 0; i < 240; i++) {
    const r = await fetch(`${base}/api/ready`).catch(() => null);
    if (r?.ok) return;
    await new Promise((res) => setTimeout(res, 250));
  }
  throw Error('la API no vuelve a estar disponible');
}

/** Recrea solo `api` con esas variables de pagos; sin ninguna, como estaba (las de .env). */
async function recrearApi(variables = {}) {
  const env = { ...process.env, COMPOSE_FILE: archivosCompose.split(',').join(delimiter) };
  for (const v of VARIABLES_PAGOS) delete env[v];
  docker(['compose', 'up', '-d', '--no-deps', 'api'], { ...env, ...variables });
  await esperarApi();
}

// ── Estado previo y limpieza ─────────────────────────────────────────────────────────────────

const clavesPrevias = new Set(psql('SELECT clave FROM limites_login').split('\n').filter(Boolean));
const contadorPrevio = Number(psql("SELECT valor FROM contadores WHERE nombre = 'socios'"));
const planesPrevios = psql('SELECT json_agg(p ORDER BY id) FROM planes_socio p');
const auditoriaPrevia = Number(psql('SELECT coalesce(max(id), 0) FROM auditoria'));

function restaurarPlanes() {
  psql(
    `UPDATE planes_socio p SET importe_centimos = x.importe_centimos, stripe_price_unico = x.stripe_price_unico, stripe_price_recurrente = x.stripe_price_recurrente, visible = x.visible, renovacion_manual = x.renovacion_manual, renovacion_automatica = x.renovacion_automatica, version = x.version, actualizado_en = x.actualizado_en FROM json_populate_recordset(NULL::planes_socio, ${literal(planesPrevios)}::json) x WHERE p.id = x.id`,
  );
}

function borrarLimites() {
  const nuevas = psql('SELECT clave FROM limites_login').split('\n').filter((c) => c && !clavesPrevias.has(c));
  if (nuevas.length) psql(`DELETE FROM limites_login WHERE clave IN (${nuevas.map(literal).join(',')})`);
  return nuevas.length;
}

function limpiar() {
  psql(
    [
      'BEGIN',
      `CREATE TEMP TABLE c016 AS SELECT id FROM cuentas WHERE ${DE_LA_PASADA()}`,
      'CREATE TEMP TABLE s016 AS SELECT id FROM socios WHERE cuenta_id IN (SELECT id FROM c016)',
      'CREATE TEMP TABLE r016 AS SELECT id FROM suscripciones WHERE cuenta_id IN (SELECT id FROM c016)',
      'CREATE TEMP TABLE p016 AS SELECT id FROM pagos WHERE cuenta_id IN (SELECT id FROM c016)',
      `CREATE TEMP TABLE e016 AS SELECT id FROM eventos_stripe WHERE pago_id IN (SELECT id FROM p016) OR stripe_event_id LIKE ${literal(`%${sufijo}%`)}`,
      'CREATE TEMP TABLE i016 AS SELECT id FROM incidencias_pago WHERE pago_id IN (SELECT id FROM p016) OR cuenta_id IN (SELECT id FROM c016) OR evento_id IN (SELECT id FROM e016)',
      // Solo lo que se ha auditado en esta pasada y sobre lo que se ha sembrado en ella.
      `DELETE FROM auditoria WHERE id > ${auditoriaPrevia} AND ((entidad = 'incidencia' AND entidad_id IN (SELECT id::text FROM i016)) OR (entidad = 'pago' AND entidad_id IN (SELECT id::text FROM p016)) OR (entidad = 'socio' AND entidad_id IN (SELECT id::text FROM s016)) OR (entidad = 'cuenta' AND entidad_id IN (SELECT id::text FROM c016)) OR (entidad IN ('suscripcion', 'renovacion') AND entidad_id IN (SELECT id::text FROM r016)) OR (actor_tipo = 'cuenta' AND actor_id IN (SELECT id FROM c016)))`,
      'DELETE FROM incidencias_pago WHERE id IN (SELECT id FROM i016)',
      'DELETE FROM eventos_stripe WHERE id IN (SELECT id FROM e016)',
      // Feature 017: cada cuota deja su aviso, que apunta a la anualidad, al pago y a la suscripción.
      'DELETE FROM avisos WHERE cuenta_id IN (SELECT id FROM c016)',
      'DELETE FROM carnets WHERE socio_id IN (SELECT id FROM s016)',
      'DELETE FROM anualidades WHERE socio_id IN (SELECT id FROM s016)',
      'DELETE FROM pagos WHERE id IN (SELECT id FROM p016)',
      'DELETE FROM aceptaciones_renovacion WHERE suscripcion_id IN (SELECT id FROM r016)',
      'DELETE FROM suscripciones WHERE id IN (SELECT id FROM r016)',
      'DELETE FROM socios WHERE id IN (SELECT id FROM s016)',
      `DELETE FROM correos WHERE cuenta_id IN (SELECT id FROM c016) OR destinatario LIKE ${patron}`,
      'DELETE FROM sesiones_cuenta WHERE cuenta_id IN (SELECT id FROM c016)',
      'DELETE FROM tokens_cuenta WHERE cuenta_id IN (SELECT id FROM c016)',
      'DELETE FROM cuentas WHERE id IN (SELECT id FROM c016)',
      `UPDATE contadores SET valor = ${contadorPrevio} WHERE nombre = 'socios'`,
      'COMMIT',
    ].join('; '),
  );
  restaurarPlanes();
  return borrarLimites();
}

async function limpiarMailpit() {
  const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(sufijo)}`, { method: 'DELETE' }).catch(() => null);
  return Boolean(r?.ok);
}

// ── Cuentas, sesiones y páginas ──────────────────────────────────────────────────────────────

const browser = await navegador();
const externas = new Set();
const simuladas = new Set(); // páginas de Stripe que responde `page.route`, sin salir del equipo
const erroresJs = [];

async function nuevoContexto(opciones = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, ...opciones });
  ctx.on('request', (r) => {
    const u = new URL(r.url());
    if (u.origin !== origen && !u.protocol.startsWith('data') && !simuladas.has(r.url())) externas.add(u.origin);
  });
  ctx.on('page', (pg) => pg.on('pageerror', (e) => pg.url().startsWith(origen) && erroresJs.push(e.message)));
  return ctx;
}

/** Crea una cuenta por la API, como el registro; `verificada` la marca por SQL. */
async function crearCuenta(nombre) {
  const correo = correoDe(nombre);
  const registrar = () =>
    fetch(`${base}/api/area/cuentas`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Origin: origen },
      body: JSON.stringify({ nombre, apellidos: 'Prueba Peñasagra', correo, password: PASSWORD, acepta_condiciones: true }),
    });
  let r = await registrar();
  // El límite de registros por IP (10 por hora, feature 013) se libera si lo abrió esta pasada.
  if (r.status === 429 && borrarLimites()) r = await registrar();
  if (r.status !== 201) throw Error(`no se pudo crear ${correo}: ${r.status}`);
  const id = Number(psql(`UPDATE cuentas SET correo_verificado_en = now() WHERE correo = ${literal(correo)} RETURNING id`).split('\n')[0]);
  creadas.push(id);
  return { id, correo, nombre };
}

async function contextoConSesion(correo, opciones = {}) {
  const ctx = await nuevoContexto(opciones);
  const r = await ctx.request.post(`${base}/api/area/sesion`, { headers: { Origin: origen }, data: { correo, password: PASSWORD } });
  if (r.status() !== 200) throw Error(`no se pudo entrar como ${correo}: ${r.status()}`);
  return ctx;
}

async function contextoPanel() {
  const ctx = await nuevoContexto();
  const r = await ctx.request.post(`${base}/api/login`, { headers: { Origin: origen }, data: { username: ADMIN, password: process.env.ADMIN_PASSWORD } });
  if (r.status() !== 200) throw Error(`el panel no deja entrar (${r.status()})`);
  return ctx;
}

const limpio = (t) => (t ?? '').replace(/\s+/g, ' ').trim();
const textoDe = async (pg, selector) => limpio(await pg.textContent(selector, { timeout: 15000 }));
const botonesDe = async (pg, selector) => (await pg.locator(`${selector} button`).allTextContents()).map(limpio);
const enfocado = (pg) => pg.evaluate(() => document.activeElement?.id ?? '');

async function abrir(ctx, ruta, selector) {
  const pg = await ctx.newPage();
  await pg.goto(`${base}${ruta}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector(selector, { timeout: 15000 });
  return pg;
}

const accesibilidad = []; // incumplimientos de axe y desbordamientos, de todas las vistas
let vistas = 0;

/** axe A/AA y desbordamiento horizontal de la página, tal como está, a los cinco anchos. */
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

/** Hace las tareas de `n` en `n`: cada una tiene su cuenta y su contexto, sin nada en común. */
async function enParalelo(tareas, n = 6) {
  const cola = [...tareas];
  await Promise.all(
    Array.from({ length: n }, async () => {
      for (let t = cola.shift(); t; t = cola.shift()) await t();
    }),
  );
}

/** Junta lo que no cuadra de un recorrido y lo cuenta en una sola línea. */
function comprobador(nombre) {
  const mal = [];
  return {
    que: (condicion, detalle) => condicion || mal.push(detalle),
    fin: (mensaje) => (mal.length ? fallo(`${nombre}:\n  ${mal.join('\n  ')}`) : ok(`${nombre}: ${mensaje}`)),
  };
}

// ── Estados sembrados ────────────────────────────────────────────────────────────────────────

const PLAN = "(SELECT id FROM planes_socio WHERE codigo = 'base')";
const idStripe = (tipo, cuenta) => `${tipo}_verificacion_${sufijo}_${cuenta.id}`;

/** Socio con una anualidad de cortesía en vigor (y otra a continuación con `futura`). */
function hacerSocio(cuenta, { inicio = "now() - interval '20 days'", futura = false } = {}) {
  const anualidad = (desde) => `INSERT INTO anualidades (socio_id, plan_id, inicio, fin, origen, importe_centimos, motivo) SELECT id, plan_id, ${desde}, ${desde} + interval '1 year', 'cortesia', 0, 'Verificación 016' FROM socios WHERE cuenta_id = ${cuenta.id}`;
  psql(
    [
      'BEGIN',
      `WITH n AS (UPDATE contadores SET valor = valor + 1 WHERE nombre = 'socios' RETURNING valor) INSERT INTO socios (cuenta_id, numero, plan_id) SELECT ${cuenta.id}, valor, ${PLAN} FROM n`,
      anualidad(inicio),
      ...(futura ? [anualidad(`${inicio} + interval '1 year'`)] : []),
      'COMMIT',
    ].join('; '),
  );
}

/**
 * Un socio que contrató la renovación automática: su suscripción, lo que aceptó, el pago de la
 * primera factura y la anualidad que concedió. `inicio` es el de esa anualidad.
 */
function sembrarRenovacion(cuenta, { inicio = "now() - interval '20 days'", situacion = 'vigente', estadoStripe = 'active', periodos = 1, alFinal = false, motivo = null, intento = 'NULL', cancelacionPendiente = false, estadoPago = 'pagado', reembolsado = 0, disputa = null, revocada = false } = {}) {
  const fin = `${inicio} + interval '${periodos} year'`;
  const cerrada = alFinal || situacion === 'terminada';
  psql(
    [
      'BEGIN',
      `UPDATE cuentas SET stripe_customer_id = ${literal(idStripe('cus', cuenta))} WHERE id = ${cuenta.id}`,
      `WITH n AS (UPDATE contadores SET valor = valor + 1 WHERE nombre = 'socios' RETURNING valor) INSERT INTO socios (cuenta_id, numero, plan_id, renovacion) SELECT ${cuenta.id}, valor, ${PLAN}, ${cerrada ? "'manual'" : "'automatica'"} FROM n`,
      `INSERT INTO suscripciones (cuenta_id, plan_id, situacion, importe_centimos, stripe_price_id, modo_real, clave_idempotencia, stripe_checkout_id, stripe_subscription_id, estado_stripe, periodo_fin, cancelar_al_final, proximo_intento_en, motivo_fin, desactivada_en, cancelacion_pendiente) VALUES (${cuenta.id}, ${PLAN}, ${literal(situacion)}, 2000, ${literal(PRECIO_ANUAL)}, false, ${literal(`suscripcion-verificacion-${sufijo}-${cuenta.id}`)}, ${literal(idStripe('cs', cuenta))}, ${literal(idStripe('sub', cuenta))}, ${literal(estadoStripe)}, ${fin}, ${alFinal}, ${intento}, ${motivo ? literal(motivo) : 'NULL'}, ${cerrada ? 'now()' : 'NULL'}, ${cancelacionPendiente})`,
      `INSERT INTO aceptaciones_renovacion (cuenta_id, suscripcion_id, plan_id, importe_centimos, condiciones_version, aceptada_en) SELECT ${cuenta.id}, id, plan_id, 2000, (SELECT condiciones_version FROM cuentas WHERE id = ${cuenta.id}), ${inicio} FROM suscripciones WHERE cuenta_id = ${cuenta.id}`,
      `INSERT INTO pagos (cuenta_id, socio_id, plan_id, suscripcion_id, finalidad, renovacion, importe_centimos, cobrado_centimos, reembolsado_centimos, estado, disputa_estado, modo_real, stripe_price_id, stripe_payment_intent_id, stripe_invoice_id, clave_idempotencia, pagado_en, creado_en) SELECT ${cuenta.id}, s.id, r.plan_id, r.id, 'cuota_alta', 'automatica', 2000, 2000, ${reembolsado}, ${literal(estadoPago)}, ${disputa ? literal(disputa) : 'NULL'}, false, r.stripe_price_id, ${literal(idStripe('pi', cuenta))}, ${literal(idStripe('in', cuenta))}, ${literal(`factura-verificacion-${sufijo}-${cuenta.id}`)}, ${inicio}, ${inicio} FROM suscripciones r JOIN socios s ON s.cuenta_id = r.cuenta_id WHERE r.cuenta_id = ${cuenta.id}`,
      `INSERT INTO anualidades (socio_id, plan_id, inicio, fin, origen, importe_centimos, pago_id, revocada_en, motivo_revocacion) SELECT s.id, s.plan_id, ${inicio}, ${inicio} + interval '1 year', 'stripe', 2000, p.id, ${revocada ? "now(), 'Reembolso total en Stripe'" : 'NULL, NULL'} FROM pagos p JOIN socios s ON s.cuenta_id = p.cuenta_id WHERE p.cuenta_id = ${cuenta.id}`,
      'COMMIT',
    ].join('; '),
  );
}

/** La renovación que Stripe no pudo cobrar: el pago fallido de la factura y su incidencia. */
function sembrarCobroFallido(cuenta) {
  psql(
    [
      'BEGIN',
      `INSERT INTO pagos (cuenta_id, socio_id, plan_id, suscripcion_id, finalidad, renovacion, importe_centimos, estado, modo_real, stripe_price_id, stripe_invoice_id, clave_idempotencia, motivo_fallo) SELECT ${cuenta.id}, s.id, r.plan_id, r.id, 'cuota_renovacion', 'automatica', 2000, 'fallido', false, r.stripe_price_id, ${literal(`${idStripe('in', cuenta)}_2`)}, ${literal(`factura-verificacion-${sufijo}-${cuenta.id}-2`)}, 'Stripe no ha podido cobrar la renovación' FROM suscripciones r JOIN socios s ON s.cuenta_id = r.cuenta_id WHERE r.cuenta_id = ${cuenta.id}`,
      `INSERT INTO incidencias_pago (cuenta_id, pago_id, tipo, detalle, datos) SELECT cuenta_id, id, 'cobro_fallido', 'Stripe no ha podido cobrar la renovación.', jsonb_build_object('esperado', 2000) FROM pagos WHERE cuenta_id = ${cuenta.id} AND estado = 'fallido'`,
      'COMMIT',
    ].join('; '),
  );
}

function sembrarIncidencia(cuenta, tipo, detalle, datos) {
  psql(`INSERT INTO incidencias_pago (cuenta_id, pago_id, tipo, detalle, datos) SELECT cuenta_id, id, ${literal(tipo)}, ${literal(detalle)}, ${literal(JSON.stringify(datos))} FROM pagos WHERE cuenta_id = ${cuenta.id} LIMIT 1`);
}

/** Una activación diferida a medias: se salió de la página de Stripe sin terminar. */
function sembrarSinTerminar(cuenta) {
  hacerSocio(cuenta);
  const url = `https://checkout.stripe.com/c/pay/${idStripe('cs', cuenta)}`;
  psql(
    `INSERT INTO suscripciones (cuenta_id, plan_id, situacion, importe_centimos, stripe_price_id, modo_real, clave_idempotencia, primer_cargo_en, stripe_checkout_id, checkout_url, checkout_expira_en) SELECT ${cuenta.id}, ${PLAN}, 'pendiente', 2000, ${literal(PRECIO_ANUAL)}, false, ${literal(`suscripcion-verificacion-${sufijo}-${cuenta.id}`)}, a.fin, ${literal(idStripe('cs', cuenta))}, ${literal(url)}, now() + interval '20 minutes' FROM anualidades a JOIN socios s ON s.id = a.socio_id WHERE s.cuenta_id = ${cuenta.id}`,
  );
  return url;
}

/** Todo lo que puede cambiar de una renovación: sirve para comprobar que no ha cambiado. */
const foto = (cuenta) =>
  psql(`SELECT coalesce(json_agg(json_build_array(situacion, estado_stripe, cancelar_al_final, motivo_fin, desactivada_en, version, stripe_checkout_id) ORDER BY id)::text, 'ninguna') FROM suscripciones WHERE cuenta_id = ${cuenta.id}`);

const NO_RESPONDE = 'Stripe no responde. No ha cambiado nada: inténtalo de nuevo.';
const PORTAL = 'Gestionar el método de pago';
const DESACTIVAR = 'Desactivar la renovación';
const RUTA_INICIO = '/area-penasagra';
const RUTA_MEMBRESIA = '/area-penasagra/membresia';
const BLOQUE = 'section.area-renovacion:has(#renovacion)';

// ── US1 · Elegir la renovación, con cobro hoy ────────────────────────────────────────────────

async function elegirAutomatica(ana) {
  const c = comprobador('US1 elegir la renovación');
  const ctx = await contextoConSesion(ana.correo);
  const pg = await abrir(ctx, RUTA_MEMBRESIA, '#renovacion-manual');
  const cuerpos = [];
  pg.on('request', (r) => r.url().endsWith('/api/area/yo/checkout') && cuerpos.push(JSON.parse(r.postData() ?? '{}')));
  c.que(await pg.isChecked('#renovacion-manual'), 'la manual no aparece elegida');
  c.que(!(await pg.isChecked('#renovacion-automatica')), 'la automática aparece elegida');
  c.que((await pg.locator('#acepta-renovacion').count()) === 0, 'la casilla se ve con la manual');
  c.que((await textoDe(pg, '.area-pago-resumen')).includes('Sin renovación automática.'), 'el resumen manual no es el de la 015');

  await pg.click('label[for="renovacion-automatica"]');
  const resumen = await textoDe(pg, '.area-pago-resumen');
  for (const t of ['Hoy20,00 €', '20,00 € una vez al año, hasta que la desactives.', 'Hoy, al completar el pago en Stripe.', 'y después, cada año.', 'Cuando quieras, desde Mi membresía. Conservas lo que ya hayas pagado.', 'No se te cobrará el importe nuevo sin que vuelvas a aceptarlo.', 'Aceptaste las condiciones del Área Peñasagra'])
    c.que(resumen.includes(t), `el resumen no dice «${t}»: «${resumen}»`);
  c.que(!/reembols|desist|devoluci/i.test(resumen), 'el resumen habla de reembolsos (P27)');
  c.que(!(await pg.isChecked('#acepta-renovacion')), 'la casilla aparece marcada');
  c.que((await textoDe(pg, 'label[for="acepta-renovacion"]')).includes('Acepto que se me cobren 20,00 € cada año hasta que desactive la renovación automática.'), 'texto de la casilla');

  await pg.click('#pagar button[type="submit"]');
  await pg.waitForSelector('#acepta-renovacion[aria-invalid="true"]');
  c.que((await textoDe(pg, '.area-pago-aceptacion')).includes('Marca la casilla para aceptar los cargos anuales.'), 'sin error al no aceptar');
  c.que((await enfocado(pg)) === 'acepta-renovacion', `el foco va a «${await enfocado(pg)}»`);
  c.que(cuerpos.length === 0 && foto(ana) === 'ninguna', `se envió algo sin aceptar: ${JSON.stringify(cuerpos)} ${foto(ana)}`);
  await revisar(pg, 'elegir la automática, sin aceptar');

  // Aceptar vale para lo que se ve: cambiar de renovación la retira.
  await pg.click('label[for="acepta-renovacion"]');
  await pg.click('label[for="renovacion-manual"]');
  await pg.click('label[for="renovacion-automatica"]');
  c.que(!(await pg.isChecked('#acepta-renovacion')), 'la aceptación se conserva al cambiar de renovación');

  await pg.click('label[for="acepta-renovacion"]');
  await pg.click('#pagar button[type="submit"]');
  await pg.waitForSelector('#pagar > .error-message[role="alert"], #pagar .error-message[role="alert"]', { timeout: 60000 });
  c.que((await textoDe(pg, '#pagar .error-message[role="alert"]')) === 'No se ha podido iniciar el pago. Inténtalo de nuevo.', 'aviso al rechazar Stripe la clave');
  c.que((await textoDe(pg, '#pagar button[type="submit"]')) === 'Reintentar', 'sin Reintentar');
  c.que(JSON.stringify(cuerpos) === '[{"plan":"base","renovacion":"automatica","acepta_renovacion":true}]', `cuerpo enviado ${JSON.stringify(cuerpos)}`);
  const aceptada = psql(`SELECT importe_centimos || '|' || periodicidad || '|' || (condiciones_version <> '') || '|' || origen FROM aceptaciones_renovacion WHERE cuenta_id = ${ana.id}`);
  c.que(aceptada === '2000|anual|true|web', `aceptación guardada «${aceptada}»`);
  await ctx.close();
  c.fin('la manual elegida; la automática, con su casilla sin marcar y su resumen; sin aceptar no se envía nada; al aceptar se guarda qué se aceptó y la petición no lleva importes ni fechas (FR-001–FR-005)');
}

// ── US2 · Activarla con lo que ya está pagado ────────────────────────────────────────────────

async function activarDiferida(beto) {
  const c = comprobador('US2 activación con una anualidad en vigor');
  hacerSocio(beto);
  const ctx = await contextoConSesion(beto.correo);
  const pg = await abrir(ctx, RUTA_MEMBRESIA, BLOQUE);
  c.que((await textoDe(pg, BLOQUE)).includes('Manual: tu cuota no se renueva sola.'), 'no dice que la renovación es manual');
  c.que((await botonesDe(pg, BLOQUE)).join('|') === 'Activar la renovación automática', `botones ${await botonesDe(pg, BLOQUE)}`);
  await pg.click(`${BLOQUE} button`);
  await pg.waitForSelector('#acepta-renovacion');
  const fin = psql(`SELECT to_char(a.fin AT TIME ZONE 'Europe/Madrid', 'DD/MM/YYYY, HH24:MI') FROM anualidades a JOIN socios s ON s.id = a.socio_id WHERE s.cuenta_id = ${beto.id}`);
  const resumen = await textoDe(pg, '.area-pago-resumen');
  for (const t of ['Hoy no se cobra nada.', 'Hoy0,00 €', `El ${fin}, cuando termina lo que ya has pagado.`]) c.que(resumen.includes(t), `el resumen no dice «${t}»: «${resumen}»`);
  c.que((await textoDe(pg, '#pagar button[type="submit"]')) === 'Continuar en Stripe', 'botón');
  await revisar(pg, 'activación diferida');
  await ctx.close();
  c.fin(`«Hoy no se cobra nada», 0,00 € hoy y el primer cargo el ${fin}, cuando termina lo pagado (FR-008)`);
}

async function soloActivar(caro) {
  const c = comprobador('US2 con el año siguiente ya pagado');
  hacerSocio(caro, { inicio: "now() - interval '360 days'", futura: true });
  const ctx = await contextoConSesion(caro.correo);
  const pg = await abrir(ctx, RUTA_MEMBRESIA, '.area-mi-membresia');
  const texto = await textoDe(pg, '.area-mi-membresia');
  const manual = await pg.locator('#renovacion-manual').count();
  c.que(manual === 0, 'ofrece pagar otra anualidad a mano');
  c.que(texto.includes('Ya tienes pagada la cuota hasta el '), `no dice hasta cuándo está pagada: «${texto}»`);
  await revisar(pg, 'año siguiente pagado');
  await ctx.close();
  c.fin('no se ofrece pagar otra vez a mano y se explica hasta cuándo está pagado (FR-030)');
}

// ── US3–US5 · El bloque Renovación en sus estados, y el inicio ───────────────────────────────

/** Inicio y Mi membresía de una cuenta en un estado, con sus textos y sus botones exactos. Con
 *  `inicio` nulo, el inicio no debe decir nada de la renovación. */
async function comprobarEstado(cuenta, { nombre, inicio, titulo, textos, botones, formulario }) {
  const c = comprobador(`US3 «${nombre}»`);
  const ctx = await contextoConSesion(cuenta.correo);
  const pg = await abrir(ctx, RUTA_INICIO, inicio ? '#mi-renovacion' : `a[href="${RUTA_MEMBRESIA}"]`);
  if (inicio) {
    const aviso = await textoDe(pg, 'section:has(> #mi-renovacion)');
    for (const t of inicio) c.que(aviso.includes(t), `el inicio no dice «${t}»: «${aviso}»`);
  } else c.que((await pg.locator('#mi-renovacion').count()) === 0, 'el inicio habla de una renovación que ya no hay');
  await revisar(pg, `inicio, ${nombre}`);
  if (inicio) await pg.click('section:has(> #mi-renovacion) a:has-text("Ver mi renovación")');
  else await pg.goto(`${base}${RUTA_MEMBRESIA}`);
  await pg.waitForSelector(BLOQUE, { timeout: 15000 });
  c.que((await textoDe(pg, '#renovacion')) === titulo, `título «${await textoDe(pg, '#renovacion')}»`);
  const bloque = await textoDe(pg, BLOQUE);
  for (const t of textos) c.que(bloque.includes(t), `el bloque no dice «${t}»: «${bloque}»`);
  const visibles = await botonesDe(pg, BLOQUE);
  c.que(visibles.join('|') === botones.join('|'), `botones ${visibles.join('|')}, se esperaban ${botones.join('|')}`);
  const pagar = (await pg.locator('#pagar').count()) > 0;
  c.que(pagar === formulario, `${pagar ? 'ofrece' : 'no ofrece'} pagar de otra forma`);
  await revisar(pg, `Mi membresía, ${nombre}`);
  await ctx.close();
  c.fin(`«${titulo}», ${visibles.length ? visibles.map((b) => `«${b}»`).join(', ') : 'sin botones'}${formulario ? '' : ', sin otra forma de pagar'}, y el inicio ${inicio ? 'lo resume' : 'no lo menciona'}`);
}

const HACE_UN_ANIO = "now() - interval '1 year' - interval '2 hours'";

function sembrarEstados(cu) {
  sembrarRenovacion(cu.diego);
  sembrarRenovacion(cu.elsa, { alFinal: true, motivo: 'persona' });
  sembrarRenovacion(cu.fran, { situacion: 'terminada', estadoStripe: 'canceled', motivo: 'cambio_cuota', cancelacionPendiente: true });
  sembrarRenovacion(cu.gema, { inicio: HACE_UN_ANIO, periodos: 2, estadoStripe: 'past_due', intento: "now() + interval '3 days'" });
  sembrarCobroFallido(cu.gema);
  sembrarRenovacion(cu.hugo, { inicio: HACE_UN_ANIO });
  sembrarRenovacion(cu.quino, { inicio: HACE_UN_ANIO, situacion: 'terminada', estadoStripe: 'canceled', motivo: 'persona' });
  return { ines: sembrarSinTerminar(cu.ines) };
}

const ESTADOS = (cu) => [
  () => comprobarEstado(cu.diego, { nombre: 'activa', inicio: ['Renovación automática', 'Próximo cargo: 20,00 €, el '], titulo: 'Renovación', textos: ['ModoAutomática · cargo anual', 'ModalidadBase', 'Importe20,00 €', 'Próximo cargo', 'Tu anualidad termina'], botones: [PORTAL, DESACTIVAR], formulario: false }),
  () => comprobarEstado(cu.elsa, { nombre: 'desactivada por la persona', inicio: ['Renovación desactivada', 'No se te hará ningún cargo más. Tu anualidad termina el '], titulo: 'Renovación desactivada', textos: ['No se te hará ningún cargo más.', 'Tu anualidad termina'], botones: [PORTAL, 'Volver a activarla'], formulario: true }),
  () => comprobarEstado(cu.fran, { nombre: 'terminada por la cuota', inicio: ['Renovación desactivada'], titulo: 'Renovación desactivada', textos: ['La cuota ha cambiado y hay que aceptar el importe nuevo.'], botones: [PORTAL], formulario: true }),
  () => comprobarEstado(cu.gema, { nombre: 'cobro fallido', inicio: ['No hemos podido cobrar tu renovación', '20,00 € · Se volverá a intentar el '], titulo: 'No hemos podido cobrar tu renovación', textos: ['Se volverá a intentar el ', 'Tu membresía no se amplía hasta que se complete el pago.'], botones: [PORTAL, DESACTIVAR], formulario: false }),
  () => comprobarEstado(cu.hugo, { nombre: 'cobrando', inicio: ['Se está cobrando tu renovación'], titulo: 'Se está cobrando tu renovación', textos: ['Stripe suele tardar alrededor de una hora'], botones: [PORTAL, DESACTIVAR], formulario: false }),
  () => comprobarEstado(cu.ines, { nombre: 'sin terminar', inicio: ['Tienes una activación sin terminar'], titulo: 'Tienes una activación sin terminar', textos: ['Hoy no se cobra nada.', 'Cada cargo20,00 €', 'Primer cargo'], botones: ['Continuar', 'Descartarla'], formulario: false }),
  // Su tarjeta sigue en Stripe: puede gestionarla aunque la membresía haya caducado (FR-025, T070).
  () => comprobarEstado(cu.quino, { nombre: 'caducada, sin renovación', inicio: null, titulo: 'Renovación', textos: ['tu cuota no se renueva sola'], botones: [PORTAL, 'Activar la renovación automática'], formulario: true }),
];

// ── US4 y US6 · Las acciones, cuando Stripe no las confirma ──────────────────────────────────

/** Desde el inicio hasta desactivarla, contando pulsaciones (SC-005). */
async function desactivarEnTres(juan) {
  const c = comprobador('SC-005 desactivar desde el inicio');
  sembrarRenovacion(juan);
  const antes = foto(juan);
  const ctx = await contextoConSesion(juan.correo);
  const pg = await abrir(ctx, RUTA_INICIO, '#mi-renovacion');
  let pulsaciones = 0;
  const pulsar = async (selector) => {
    await pg.click(selector);
    pulsaciones += 1;
  };
  await pulsar('a:has-text("Ver mi renovación")');
  await pg.waitForSelector(BLOQUE, { timeout: 15000 });
  await pulsar(`${BLOQUE} button:has-text("${DESACTIVAR}")`);
  await pg.waitForSelector('.area-dialogo');
  const dialogo = await textoDe(pg, '.area-dialogo');
  c.que(dialogo.includes('¿Desactivar la renovación automática?') && dialogo.includes('Conservas tu membresía, tu número y tu carnet hasta el '), `diálogo «${dialogo}»`);
  await revisar(pg, 'diálogo de desactivar');
  await pulsar(`.area-dialogo button:has-text("${DESACTIVAR}")`);
  await pg.waitForSelector('.area-dialogo .error-message[role="alert"]', { timeout: 60000 });
  c.que(pulsaciones === 3, `${pulsaciones} pulsaciones`);
  c.que((await textoDe(pg, '.area-dialogo .error-message')) === NO_RESPONDE, `aviso «${await textoDe(pg, '.area-dialogo .error-message')}»`);
  c.que((await botonesDe(pg, '.area-dialogo')).includes('Reintentar'), 'sin Reintentar');
  c.que(foto(juan) === antes, `la renovación ha cambiado: ${foto(juan)}`);
  // «Reintentar» vuelve a pedirlo de verdad: la misma respuesta de Stripe, no un 409.
  const segunda = pg.waitForResponse((r) => r.url().endsWith('/api/area/yo/renovacion'));
  await pg.click('.area-dialogo button:has-text("Reintentar")');
  c.que((await segunda).status() === 503, `Reintentar responde ${(await segunda).status()}`);
  await pg.waitForSelector('.area-dialogo button:has-text("Reintentar"):not([disabled])', { timeout: 60000 });
  await pg.keyboard.press('Escape');
  await pg.waitForSelector('.area-dialogo', { state: 'detached' });

  // El portal tampoco se abre con esa clave: se dice y se puede volver a intentar.
  await pg.click(`${BLOQUE} button:has-text("${PORTAL}")`);
  await pg.waitForSelector(`${BLOQUE} .error-message[role="alert"]`, { timeout: 60000 });
  c.que((await textoDe(pg, `${BLOQUE} .error-message`)).startsWith('Ahora no se puede abrir la gestión del método de pago.'), 'aviso del portal');
  c.que((await botonesDe(pg, BLOQUE)).join('|') === `${PORTAL}|${DESACTIVAR}`, 'botones tras fallar el portal');
  await ctx.close();
  c.fin('tres pulsaciones, con lo que se conserva antes de confirmar; si Stripe no lo confirma no cambia nada y ofrece Reintentar, y el portal avisa igual (FR-022, FR-025)');
}

async function reanudar(kira) {
  const c = comprobador('US4 volver a activarla');
  sembrarRenovacion(kira, { alFinal: true, motivo: 'persona' });
  const antes = foto(kira);
  const ctx = await contextoConSesion(kira.correo);
  const pg = await abrir(ctx, RUTA_MEMBRESIA, BLOQUE);
  const cuerpos = [];
  pg.on('request', (r) => r.url().endsWith('/api/area/yo/renovacion') && r.method() === 'POST' && cuerpos.push(JSON.parse(r.postData() ?? '{}')));
  await pg.click(`${BLOQUE} button:has-text("Volver a activarla")`);
  await pg.waitForSelector('#reanudar-acepta');
  c.que((await textoDe(pg, '.area-dialogo')).includes('Hoy no se cobra nada. El próximo cargo será de 20,00 €, el '), 'no dice cuándo es el próximo cargo');
  c.que(!(await pg.isChecked('#reanudar-acepta')), 'la casilla aparece marcada');
  await pg.click('.area-dialogo button:has-text("Volver a activarla")');
  await pg.waitForSelector('#reanudar-acepta[aria-invalid="true"]');
  c.que((await enfocado(pg)) === 'reanudar-acepta' && cuerpos.length === 0, `sin aceptar: foco «${await enfocado(pg)}», ${cuerpos.length} peticiones`);
  // `.confirm-modal>div` pone los botones en fila: el aviso va debajo de la casilla, no al lado.
  const cajas = await pg.evaluate(() => ['label[for="reanudar-acepta"]', '.area-dialogo .area-casilla .area-error-campo'].map((s) => document.querySelector(s).getBoundingClientRect().toJSON()));
  c.que(cajas[1].top >= cajas[0].bottom - 1, 'el aviso de la casilla no queda debajo de ella');
  await revisar(pg, 'diálogo de volver a activarla');
  await pg.click('label[for="reanudar-acepta"]');
  await pg.click('.area-dialogo button:has-text("Volver a activarla")');
  await pg.waitForSelector('.area-dialogo .error-message[role="alert"]', { timeout: 60000 });
  c.que(cuerpos.length === 1 && Object.keys(cuerpos[0]).sort().join() === 'acepta_renovacion,modo,version', `cuerpo ${JSON.stringify(cuerpos)}`);
  c.que(foto(kira) === antes, `la renovación ha cambiado: ${foto(kira)}`);
  await ctx.close();
  c.fin('pide una aceptación nueva con el importe y la fecha; sin ella no envía nada, y si Stripe no lo confirma sigue desactivada (FR-024)');
}

async function continuarODescartar(ines, url) {
  const c = comprobador('US2 activación sin terminar');
  const antes = foto(ines);
  const ctx = await contextoConSesion(ines.correo);
  const pg = await abrir(ctx, RUTA_MEMBRESIA, BLOQUE);
  await pg.click(`${BLOQUE} button:has-text("Descartarla")`);
  await pg.waitForSelector('.area-dialogo');
  await revisar(pg, 'diálogo de descartar');
  await pg.click('.area-dialogo button:has-text("Descartarla")');
  await pg.waitForSelector('.area-dialogo .error-message[role="alert"]', { timeout: 60000 });
  c.que(foto(ines) === antes, 'se ha descartado sin cerrarla en Stripe');
  await pg.keyboard.press('Escape');
  await pg.waitForSelector('.area-dialogo', { state: 'detached' });
  simuladas.add(url);
  await pg.route(url, (r) => r.fulfill({ contentType: 'text/html', body: '<!doctype html><html lang="es"><title>Stripe simulado</title><h1>Stripe simulado</h1></html>' }));
  await Promise.all([pg.waitForURL(url, { timeout: 15000 }), pg.click(`${BLOQUE} button:has-text("Continuar")`)]);
  await ctx.close();
  c.fin('«Continuar» vuelve a la misma página de Stripe; «Descartarla» no la da por cerrada si Stripe no lo confirma (FR-011)');
}

/** Alguien la cambió en otra pestaña: se avisa y se enseña cómo está ahora (FR-023). */
async function otraPestana(lola) {
  const c = comprobador('FR-023 cambio en otra pestaña');
  sembrarRenovacion(lola);
  const ctx = await contextoConSesion(lola.correo);
  const pg = await abrir(ctx, RUTA_MEMBRESIA, BLOQUE);
  psql(`UPDATE suscripciones SET version = version + 1, cancelar_al_final = true, motivo_fin = 'persona', desactivada_en = now() WHERE cuenta_id = ${lola.id}`);
  await pg.click(`${BLOQUE} button:has-text("${DESACTIVAR}")`);
  await pg.waitForSelector('.area-dialogo');
  await pg.click(`.area-dialogo button:has-text("${DESACTIVAR}")`);
  await pg.waitForFunction(() => document.querySelector('#renovacion')?.textContent === 'Renovación desactivada', null, { timeout: 15000 });
  c.que((await botonesDe(pg, BLOQUE)).join('|') === `${PORTAL}|Volver a activarla`, 'no enseña las acciones del estado real');
  await ctx.close();
  c.fin('no se aplica sobre lo que ya no es, y la página enseña el estado real');
}

// ── US7 · Mis pagos, resultado y la baja ─────────────────────────────────────────────────────

async function pagosYBaja(gema, diego, mario) {
  const c = comprobador('US5 y US7 Mis pagos, resultado y baja');
  sembrarRenovacion(mario, { estadoPago: 'reembolsado_parcial', reembolsado: 500 });
  const pagoFallido = psql(`SELECT id FROM pagos WHERE cuenta_id = ${gema.id} AND estado = 'fallido'`);
  let ctx = await contextoConSesion(gema.correo);
  let pg = await abrir(ctx, '/area-penasagra/pagos', '.area-pago-fila');
  const filas = (await pg.locator('.area-pago-fila').allTextContents()).map(limpio);
  c.que(filas.length === 2 && filas[0].includes('Renovación automática') && filas[0].includes('Ver mi renovación'), `Mis pagos: ${filas.join(' | ')}`);
  await revisar(pg, 'Mis pagos con un cobro fallido');
  await pg.goto(`${base}/area-penasagra/pagos/resultado?pago=${pagoFallido}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('text=Stripe no ha podido cobrar tu renovación.', { timeout: 15000 });
  await revisar(pg, 'resultado de un cobro fallido');
  await ctx.close();
  ctx = await contextoConSesion(mario.correo);
  pg = await abrir(ctx, '/area-penasagra/pagos', '.area-pago-fila');
  const devuelto = await textoDe(pg, '.area-pago-fila');
  c.que(devuelto.includes('Devuelto5,00 €') && devuelto.includes('Importe20,00 €'), `pago devuelto en parte: «${devuelto}»`);
  await ctx.close();
  ctx = await contextoConSesion(diego.correo);
  pg = await abrir(ctx, '/area-penasagra/perfil', '#baja .area-baja-renovacion');
  const baja = await textoDe(pg, '#baja');
  c.que(baja.includes('no hace falta que te des de baja: desactiva la renovación automática') && baja.includes('Si te das de baja, cancelamos antes los cargos futuros.'), `baja: «${baja}»`);
  await revisar(pg, 'Mi perfil con la renovación activa');
  await ctx.close();
  c.fin('el cobro fallido lleva a la renovación, lo devuelto se ve en su pago y la baja explica la diferencia con desactivar (FR-039, FR-044)');
}

// ── Avisos firmados ──────────────────────────────────────────────────────────────────────────

/** Envía un aviso a través de Caddy, como Stripe: con su firma y sin sesión, Origin ni CSRF. */
async function enviarAviso(cuerpo, secreto = FICTICIAS.STRIPE_WEBHOOK_SECRET) {
  const t = Math.floor(Date.now() / 1000);
  const firma = `t=${t},v1=${createHmac('sha256', secreto).update(`${t}.${cuerpo}`).digest('hex')}`;
  const r = await fetch(`${base}/api/stripe/webhook`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Stripe-Signature': firma }, body: cuerpo });
  return r.status;
}

async function avisos(diego) {
  const c = comprobador('FR-012 avisos firmados');
  const antes = foto(diego);
  const pagosAntes = psql(`SELECT count(*) FROM pagos WHERE cuenta_id = ${diego.id}`);
  const aviso = (id, tipo, objeto) => JSON.stringify({ id, object: 'event', api_version: '2026-12-16.endive', created: Math.floor(Date.now() / 1000), livemode: false, type: tipo, data: { object: objeto } });
  const evento = `evt_verificacion_${sufijo}_factura`;
  const cuerpo = aviso(evento, 'invoice.paid', { id: `in_verificacion_${sufijo}_nueva`, object: 'invoice', livemode: false, customer: idStripe('cus', diego), amount_paid: 2000, currency: 'eur', status: 'paid', parent: { type: 'subscription_details', subscription_details: { subscription: idStripe('sub', diego) } } });
  const estado = await enviarAviso(cuerpo);
  const registrado = psql(`SELECT estado || '|' || intentos || '|' || (ultimo_error <> '') FROM eventos_stripe WHERE stripe_event_id = ${literal(evento)}`);
  c.que(estado === 500 && registrado === 'error|1|true', `aviso que no se puede consultar: ${estado}, «${registrado}»`);
  c.que(foto(diego) === antes && psql(`SELECT count(*) FROM pagos WHERE cuenta_id = ${diego.id}`) === pagosAntes, 'el aviso cambió algo sin confirmarlo en Stripe');
  const falso = `evt_verificacion_${sufijo}_falso`;
  const rechazo = await enviarAviso(aviso(falso, 'customer.subscription.deleted', { id: idStripe('sub', diego), object: 'subscription', livemode: false, status: 'canceled' }), 'whsec_otro');
  c.que(rechazo === 400 && psql(`SELECT count(*) FROM eventos_stripe WHERE stripe_event_id = ${literal(falso)}`) === '0' && foto(diego) === antes, `firma falsa: ${rechazo}`);
  c.fin('una factura que no se puede consultar no concede nada y queda para que Stripe la repita; con otra firma, 400 y sin rastro');
}

// ── Panel (US7–US10) ─────────────────────────────────────────────────────────────────────────

const RUTA_PANEL = '/admin/area-penasagra';
const socioDe = (cuenta) => psql(`SELECT id FROM socios WHERE cuenta_id = ${cuenta.id}`);
const pagoDe = (cuenta) => psql(`SELECT id FROM pagos WHERE cuenta_id = ${cuenta.id} ORDER BY id LIMIT 1`);

async function panelFicha(panel, { diego, fran, beto }) {
  const c = comprobador('US8 ficha del socio');
  const pg = await abrir(panel, `${RUTA_PANEL}/socios/${socioDe(diego)}`, '.area-admin-suscripcion');
  const ficha = await textoDe(pg, '.area-admin-suscripcion');
  for (const t of ['Activa', 'Importe aceptado20,00 € / año', 'Aceptada el', 'Próximo cargo', idStripe('sub', diego), 'Qué hace cada acción']) c.que(ficha.includes(t), `la ficha no dice «${t}»: «${ficha}»`);
  c.que((await botonesDe(pg, '.area-admin-suscripcion')).join('|') === 'Resincronizar', `botones ${await botonesDe(pg, '.area-admin-suscripcion')}`);
  const antes = foto(diego);
  await pg.click('.area-admin-suscripcion button:has-text("Resincronizar")');
  await pg.waitForSelector('.area-admin-suscripcion .error-message[role="alert"]', { timeout: 60000 });
  c.que((await textoDe(pg, '.area-admin-suscripcion .error-message')) === 'Stripe no responde. Inténtalo de nuevo en unos minutos.' && foto(diego) === antes, 'resincronizar sin Stripe');
  await revisar(pg, 'ficha del socio con la renovación activa');
  await pg.click('button:has-text("Suspender membresía")');
  await pg.waitForSelector('.area-dialogo');
  const suspender = await textoDe(pg, '.area-dialogo');
  c.que(/renovación automática/i.test(suspender), `suspender no avisa de la renovación (P28): «${suspender}»`);
  await revisar(pg, 'diálogo de suspender');
  await pg.keyboard.press('Escape');
  await pg.goto(`${base}${RUTA_PANEL}/socios/${socioDe(fran)}`, { waitUntil: 'networkidle' });
  const pendiente = await textoDe(pg, '.area-admin-suscripcion');
  c.que(pendiente.includes('Stripe todavía no ha confirmado la cancelación') && pendiente.includes('La cuota ha cambiado y hay que aceptar el importe nuevo.'), `cancelación pendiente: «${pendiente}»`);
  await revisar(pg, 'ficha del socio con la cancelación pendiente');
  await pg.goto(`${base}${RUTA_PANEL}/socios/${socioDe(beto)}`, { waitUntil: 'networkidle' });
  c.que((await textoDe(pg, '.area-admin-suscripcion')).includes('Nunca ha tenido la renovación automática.'), 'ficha sin renovación');
  await pg.close();
  c.fin('estado, importe aceptado, próximo cargo y referencia; «Resincronizar» avisa si Stripe no responde y no cambia nada; suspender avisa de que se desactiva, y una cancelación sin confirmar se ve (FR-046, FR-047, P28)');
}

async function panelPagos(panel, { nuria, mario, oscar, pilar }) {
  const c = comprobador('US7 reembolsos y disputas en el panel');
  const ficha = async (cuenta, textos, nombre) => {
    const pg = await abrir(panel, `${RUTA_PANEL}/pagos/${pagoDe(cuenta)}`, '.area-admin-ficha');
    const texto = await textoDe(pg, '.area-admin-ficha');
    for (const t of textos) c.que(texto.includes(t), `${nombre}: no dice «${t}»: «${texto}»`);
    c.que(!(await botonesDe(pg, '.area-admin-ficha')).some((b) => b !== 'Copiar'), `${nombre}: hay otras acciones`);
    c.que(!/whsec_|sk_test_|sk_live_|rk_/.test(texto), `${nombre}: hay un secreto`);
    await revisar(pg, `ficha del pago, ${nombre}`);
    await pg.close();
  };
  await enParalelo([
    () => ficha(nuria, ['Reembolsado20,00 €', 'Revocada el', idStripe('in', nuria), idStripe('sub', nuria)], 'reembolso total'),
    () => ficha(mario, ['Reembolsado5,00 €', 'RenovaciónAutomática'], 'reembolso parcial'),
    () => ficha(oscar, ['DisputaAbierta', 'En disputa'], 'disputa abierta'),
    () => ficha(pilar, ['DisputaPerdida', 'Disputa perdida'], 'disputa perdida'),
  ]);

  const pg = await abrir(panel, `${RUTA_PANEL}/pagos?renovacion=automatica`, '.area-admin-pagos');
  const automaticos = psql("SELECT count(*) FROM pagos WHERE renovacion = 'automatica'");
  const rango = await textoDe(pg, '.area-admin-paginacion .table-total');
  c.que(rango.endsWith(`de ${automaticos}`) && (await pg.inputValue('select:has(option[value="automatica"])')) === 'automatica', `filtro de renovación: «${rango}», en la base ${automaticos}`);
  await revisar(pg, 'pagos automáticos');

  await pg.goto(`${base}${RUTA_PANEL}/incidencias?estado=abierta`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-incidencias');
  const lista = await textoDe(pg, '.area-admin-incidencias');
  for (const t of ['Disputa', 'Reembolso', 'Cobro fallido']) c.que(lista.includes(t), `incidencias: falta «${t}»`);
  await revisar(pg, 'incidencias');

  // SC-008: el neto del resumen, contra un recuento hecho aparte.
  const respuesta = pg.waitForResponse((r) => r.url().includes('/api/admin/area/resumen'));
  await pg.goto(`${base}${RUTA_PANEL}`, { waitUntil: 'networkidle' });
  const { desde, hasta } = (await (await respuesta).json()).socios.periodo;
  const [bruto, devuelto] = psql(
    `SELECT coalesce(sum(cobrado_centimos), 0) || '|' || coalesce(sum(reembolsado_centimos), 0) FROM pagos WHERE finalidad IN ('cuota_alta', 'cuota_renovacion') AND pagado_en IS NOT NULL AND (pagado_en AT TIME ZONE 'Europe/Madrid')::date BETWEEN ${literal(desde)} AND ${literal(hasta)}`,
  ).split('|').map(Number);
  const euros = (c2) => `${(c2 / 100).toLocaleString('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: 'always' })} €`;
  const importes = await textoDe(pg, '.area-admin-importes');
  c.que(devuelto > 0 && importes.includes(`Reembolsado${euros(devuelto)}`) && importes.includes(`Neto${euros(bruto - devuelto)}`), `resumen «${importes}», recuento ${euros(bruto)} − ${euros(devuelto)}`);
  await pg.close();
  c.fin(`el total revoca la anualidad y el parcial y la disputa no; ${automaticos} pagos automáticos en el filtro y en la base; neto ${euros(bruto - devuelto)} igual que el recuento aparte (FR-040–FR-043, P30, SC-008)`);
}

async function panelCuota(panel, diego) {
  const c = comprobador('US10 cambiar la cuota');
  const plan = psql("SELECT id FROM planes_socio WHERE codigo = 'base'");
  const fotoPlan = () => psql(`SELECT importe_centimos || '|' || stripe_price_recurrente || '|' || version FROM planes_socio WHERE id = ${plan}`);
  const antes = fotoPlan();
  const enMarcha = Number(psql(`SELECT count(*) FROM suscripciones WHERE plan_id = ${plan} AND situacion = 'vigente' AND NOT cancelar_al_final`));
  const lista = await abrir(panel, `${RUTA_PANEL}/planes`, '.admin-card');
  await revisar(lista, 'planes');
  await lista.close();
  const pg = await abrir(panel, `${RUTA_PANEL}/planes/${plan}`, '#plan-precio-recurrente');
  const cambios = [];
  pg.on('request', (r) => r.method() === 'PATCH' && cambios.push(r.url()));
  c.que((await pg.inputValue('#plan-precio-recurrente')) === PRECIO_ANUAL, 'el precio anual no se ve');
  c.que((await textoDe(pg, '.area-admin-estado')).includes(`La tienen en marcha ${enMarcha} socios.`), `no dice que hay ${enMarcha} en marcha`);
  await revisar(pg, 'editor del plan');
  await pg.fill('#plan-importe', '25,00');
  await pg.click('.area-admin-editor-plan button[type="submit"]');
  await pg.waitForSelector('.area-dialogo');
  const dialogo = await textoDe(pg, '.area-dialogo');
  c.que(dialogo.includes(`Se desactivará la renovación automática de ${enMarcha} socios, que aceptaron otro importe.`) && dialogo.includes('Se les avisará por correo.'), `diálogo «${dialogo}»`);
  c.que(cambios.length === 0, 'se envió antes de confirmar');
  await revisar(pg, 'diálogo de cambiar la cuota');
  await pg.click('.area-dialogo button:has-text("Cambiar la cuota")');
  await pg.waitForSelector('.area-admin-aviso-accion [role="alert"]', { timeout: 60000 });
  c.que(cambios.length === 1 && fotoPlan() === antes, `el plan ha cambiado: ${fotoPlan()}`);
  c.que(psql(`SELECT situacion FROM suscripciones WHERE cuenta_id = ${diego.id}`) === 'vigente', 'se desactivó una renovación sin cambiar la cuota');
  await pg.close();
  c.fin(`avisa de los ${enMarcha} socios afectados y pide confirmación; como Stripe no da por bueno el precio, ni la cuota ni las renovaciones cambian (FR-035, P29)`);
}

async function sinCredenciales({ diego, beto }) {
  await recrearApi(SIN_CREDENCIALES);
  const c = comprobador('Sin credenciales');
  const panel = await contextoPanel();
  const ficha = await abrir(panel, `${RUTA_PANEL}/socios/${socioDe(diego)}`, '.area-admin-suscripcion');
  await ficha.click('.area-admin-suscripcion button:has-text("Resincronizar")');
  await ficha.waitForSelector('.area-admin-suscripcion .error-message[role="alert"]', { timeout: 15000 });
  c.que((await textoDe(ficha, '.area-admin-suscripcion .error-message')) === 'Los pagos no están configurados.', 'resincronizar');
  await panel.close();
  const ctx = await contextoConSesion(beto.correo);
  const pg = await abrir(ctx, RUTA_MEMBRESIA, '.area-mi-membresia');
  c.que((await pg.locator('#renovacion-automatica, #pagar').count()) === 0, 'ofrece contratar');
  await ctx.close();
  c.fin('no se ofrece contratar y «Resincronizar» dice que los pagos no están configurados');
}

// ── Recorrido ────────────────────────────────────────────────────────────────────────────────

const tiempos = [];
async function medir(nombre, tarea) {
  const t = Date.now();
  const r = await tarea();
  tiempos.push(`${nombre} ${((Date.now() - t) / 1000).toFixed(1)} s`);
  return r;
}

async function nivelSimulado() {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) throw Error('faltan ADMIN_USUARIO y ADMIN_PASSWORD (el administrador de la verificación)');
  await medir('API', () => recrearApi(FICTICIAS));
  psql(`UPDATE planes_socio SET importe_centimos = 2000, stripe_price_unico = ${literal(PRECIO_UNICO)}, stripe_price_recurrente = ${literal(PRECIO_ANUAL)}, visible = true, renovacion_manual = true, renovacion_automatica = true WHERE codigo = 'base'`);
  const cu = {};
  await medir('cuentas', async () => {
    for (const n of ['ana', 'beto', 'caro', 'diego', 'elsa', 'fran', 'gema', 'hugo', 'ines', 'juan', 'kira', 'lola', 'mario', 'nuria', 'oscar', 'pilar', 'quino']) cu[n] = await crearCuenta(n);
  });
  const { ines: urlInes } = sembrarEstados(cu);
  sembrarRenovacion(cu.nuria, { situacion: 'terminada', estadoStripe: 'canceled', motivo: 'reembolso', estadoPago: 'reembolsado', reembolsado: 2000, revocada: true });
  sembrarIncidencia(cu.nuria, 'reembolso', 'Se ha devuelto todo el importe en Stripe.', { recibido: 2000 });
  sembrarRenovacion(cu.oscar, { estadoPago: 'disputado', disputa: 'needs_response' });
  sembrarIncidencia(cu.oscar, 'disputa', 'La persona o su banco han disputado el cobro.', { disputa: 'needs_response', recibido: 2000 });
  sembrarRenovacion(cu.pilar, { estadoPago: 'disputado', disputa: 'lost' });
  await medir('área', () =>
    enParalelo([
      ...ESTADOS(cu),
      () => elegirAutomatica(cu.ana),
      () => activarDiferida(cu.beto),
      () => soloActivar(cu.caro),
      () => desactivarEnTres(cu.juan),
      () => reanudar(cu.kira),
      () => otraPestana(cu.lola),
      () => pagosYBaja(cu.gema, cu.diego, cu.mario),
    ]),
  );
  await continuarODescartar(cu.ines, urlInes);
  await avisos(cu.diego);
  await medir('panel', async () => {
    const panel = await contextoPanel();
    await enParalelo([() => panelFicha(panel, cu), () => panelPagos(panel, cu), () => panelCuota(panel, cu.diego)]);
    await panel.close();
  });
  await medir('sin credenciales', () => sinCredenciales(cu));
  if (accesibilidad.length) fallo(`accesibilidad y anchos:\n  ${accesibilidad.join('\n  ')}`);
  else ok(`axe 0 incumplimientos A/AA y sin desbordamiento en ${vistas} vistas a ${TODOS_LOS_ANCHOS.join(', ')} px (SC-012)`);
}

// ── Nivel 2 · Stripe en modo de pruebas (T065, SC-010) ───────────────────────────────────────
//
// Con `--stripe`, en lugar de lo anterior. Necesita `.env.stripe-pruebas` en la raíz (permisos 600,
// fuera de Git; no se lee: Compose lo pasa a `api`), con una clave restringida con los permisos de
// docs/operacion.md §17; Stripe CLI con `stripe login` hecho; los cuatro precios de pruebas de
// `APODOS`, y el portal configurado (docs/operacion.md §18). Si la API no dice «activos_pruebas» o
// Stripe responde algo en modo real, no se sigue: nunca un cargo real.
//
// Cada cuenta tiene su cliente en su propio reloj de pruebas, y su año pasa en segundos. Al
// terminar se borran los relojes, y con ellos sus clientes y suscripciones.

const ARCHIVO_STRIPE = '.env.stripe-pruebas';
const VERSION_STRIPE = '2026-12-16.endive';
const EVENTOS = 'checkout.session.completed,checkout.session.expired,invoice.paid,invoice.payment_failed,customer.subscription.created,customer.subscription.updated,customer.subscription.deleted,charge.refunded,refund.updated,refund.failed,charge.dispute.created,charge.dispute.updated,charge.dispute.closed';
const APODOS = { base: 'Cuota Base (pruebas)', colaborador: 'Cuota Colaborador (pruebas)', baseAnual: 'Cuota Base anual (pruebas)', colaboradorAnual: 'Cuota Colaborador anual (pruebas)' };
const PAGINA_STRIPE = /^https:\/\/checkout\.stripe\.com\//;
const PAGINA_PORTAL = /^https:\/\/billing\.stripe\.com\//;
const enLaWeb = (u) => u.origin === origen;
const TARJETA = '4242424242424242';
const TARJETA_NUEVA = '5555555555554444';
const TARJETA_DISPUTADA = '4000000000000259';
const DIA = 86400;
// Stripe deja la factura en borrador una hora antes de cobrarla: con dos y cuarto ya está cobrada.
const COBRADA = 2 * 3600 + 900;
const procesosPrevios = new Set(psql('SELECT nombre FROM procesos').split('\n').filter(Boolean));
const inicioPasada = psql("SELECT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS.US')");
const relojes = [];
const ocultar = (texto) =>
  String(texto)
    .replace(/whsec_[A-Za-z0-9]+/g, 'whsec_[oculto]')
    .replace(/\b(sk|rk)_(test|live)_[A-Za-z0-9]+/g, '[oculto]');
const pausa = (ms) => new Promise((res) => setTimeout(res, ms));

/** Una petición a la API de Stripe con Stripe CLI (su propia sesión, siempre en modo de pruebas). */
async function stripe(metodo, ruta, datos = {}) {
  const args = [metodo, ruta, '--stripe-version', VERSION_STRIPE, ...(metodo === 'get' ? [] : ['--confirm']), ...Object.entries(datos).flatMap(([k, v]) => ['-d', `${k}=${v}`])];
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

/** El archivo es del propietario: se comprueba que existe, sus permisos y que Git lo ignora. */
function comprobarArchivoStripe() {
  let modo;
  try {
    modo = statSync(join(raiz, ARCHIVO_STRIPE)).mode & 0o777;
  } catch {
    throw Error(`falta ${ARCHIVO_STRIPE} en la raíz del repositorio`);
  }
  if (modo !== 0o600) throw Error(`${ARCHIVO_STRIPE} tiene permisos ${modo.toString(8)}; deben ser 600`);
  try {
    execFileSync('git', ['check-ignore', '-q', ARCHIVO_STRIPE], { cwd: raiz });
  } catch {
    throw Error(`Git no ignora ${ARCHIVO_STRIPE}`);
  }
}

function entornoCompose() {
  const env = { ...process.env, COMPOSE_FILE: archivosCompose.split(',').join(delimiter) };
  for (const v of VARIABLES_PAGOS) delete env[v];
  return env;
}
// Con `--env-file`, Compose deja de leer el `.env` de la raíz: si lo hay, se pasan los dos.
const archivosEntorno = () => [...(existsSync(join(raiz, '.env')) ? ['--env-file', '.env'] : []), '--env-file', ARCHIVO_STRIPE];
const enLaApi = (...args) => docker(['compose', 'exec', '-T', 'api', 'python', ...args]);

/** `api` con las variables del archivo: solo se sigue en modo de pruebas y con los permisos. */
async function recrearApiStripe() {
  docker(['compose', ...archivosEntorno(), 'up', '-d', '--no-deps', 'api'], entornoCompose());
  await esperarApi();
  const estado = enLaApi('-c', 'from app.core.config import get_settings as g; print(g().estado_pagos)');
  if (estado !== 'activos_pruebas') throw Error(`la API no está en modo de pruebas («${estado}»): no se sigue`);
  const faltan = enLaApi(
    '-c',
    [
      'import stripe',
      'from app.core.config import get_settings',
      's = get_settings()',
      `c = stripe.StripeClient(s.stripe_secret_key.get_secret_value(), stripe_version='${VERSION_STRIPE}')`,
      "pedir = {'Subscriptions': c.v1.subscriptions, 'Invoices': c.v1.invoices, 'Disputes': c.v1.disputes, 'Refunds': c.v1.refunds, 'Charges': c.v1.charges}",
      'faltan = []',
      'for nombre, servicio in pedir.items():',
      '    try:',
      "        servicio.list({'limit': 1})",
      '    except stripe.PermissionError:',
      '        faltan.append(nombre)',
      "print(', '.join(faltan))",
    ].join('\n'),
  );
  if (faltan) throw Error(`a la clave restringida le faltan permisos: ${faltan} (docs/operacion.md §17)`);
}

const conciliar = () => ocultar(enLaApi('-m', 'app.cli', 'conciliar-pagos', '--horas', '0')).replace(/\s+/g, ' ');

let escucha = null;
const lineasEscucha = [];

/** `stripe listen` con los avisos del endpoint de producción; el secreto que imprime se oculta. */
async function iniciarEscucha() {
  escucha = spawn('stripe', ['listen', '--latest', '--events', EVENTOS, '--forward-to', `${base}/api/stripe/webhook`], { stdio: ['ignore', 'pipe', 'pipe'] });
  const proceso = escucha;
  await new Promise((resolver, rechazar) => {
    const espera = setTimeout(() => rechazar(Error('stripe listen no está listo en 60 s')), 60000);
    const leer = (trozo) => {
      for (const linea of ocultar(trozo).split('\n').map((l) => l.trim()).filter(Boolean)) {
        lineasEscucha.push(linea);
        if (!linea.includes('Ready!')) continue;
        clearTimeout(espera);
        resolver();
      }
    };
    proceso.stdout.on('data', leer);
    proceso.stderr.on('data', leer);
    proceso.once('exit', (codigo) => {
      clearTimeout(espera);
      rechazar(Error(`stripe listen terminó (${codigo}): ${lineasEscucha.slice(-2).join(' | ')}`));
    });
  });
  await pausa(2000);
}

function pararEscucha() {
  if (escucha && escucha.exitCode === null) escucha.kill('SIGTERM');
  escucha = null;
}

/** Repite la comprobación hasta que se cumpla o pasen esos segundos; devuelve si se cumplió. */
async function hasta(condicion, segundos = 45) {
  const limite = Date.now() + segundos * 1000;
  for (;;) {
    if (await condicion()) return true;
    if (Date.now() > limite) return false;
    await pausa(1000);
  }
}

/** El cliente de la cuenta, en su propio reloj de pruebas. */
async function ponerReloj(cuenta) {
  const reloj = await stripe('post', '/v1/test_helpers/test_clocks', { frozen_time: Math.floor(Date.now() / 1000), name: `verificacion-016-${sufijo}` });
  relojes.push(reloj.id);
  const cliente = await stripe('post', '/v1/customers', { test_clock: reloj.id, 'metadata[cuenta_id]': cuenta.id });
  psql(`UPDATE cuentas SET stripe_customer_id = ${literal(cliente.id)} WHERE id = ${cuenta.id}`);
  Object.assign(cuenta, { reloj: reloj.id, cliente: cliente.id });
}

/** Adelanta el reloj de la cuenta y espera a que Stripe haya hecho todo lo de ese tiempo. */
async function avanzar(cuenta, instante) {
  await stripe('post', `/v1/test_helpers/test_clocks/${cuenta.reloj}/advance`, { frozen_time: Math.ceil(instante) });
  const listo = await hasta(async () => (await stripe('get', `/v1/test_helpers/test_clocks/${cuenta.reloj}`)).status === 'ready', 120);
  if (!listo) throw Error(`el reloj de ${cuenta.nombre} no termina de avanzar`);
}

const suscripcionDe = (cuenta) => psql(`SELECT stripe_subscription_id FROM suscripciones WHERE cuenta_id = ${cuenta.id} AND stripe_subscription_id IS NOT NULL ORDER BY id DESC LIMIT 1`);
const enStripe = async (cuenta) => stripe('get', `/v1/subscriptions/${suscripcionDe(cuenta)}`);
const finDePeriodo = async (cuenta) => (await enStripe(cuenta)).items.data[0].current_period_end;
const seDetiene = (s) => s.cancel_at_period_end || s.cancel_at !== null;
const facturas = async (cuenta) => (await stripe('get', '/v1/invoices', { customer: cuenta.cliente, limit: 100 })).data;
const cobradas = async (cuenta) => (await facturas(cuenta)).filter((f) => f.status === 'paid' && f.amount_paid > 0).length;
/** situación | estado en Stripe | se detiene al final | motivo | cancelación pendiente */
const situacion = (cuenta) => psql(`SELECT concat_ws('|', situacion, coalesce(estado_stripe, '-'), cancelar_al_final::text, coalesce(motivo_fin, '-'), cancelacion_pendiente::text) FROM suscripciones WHERE cuenta_id = ${cuenta.id} ORDER BY id DESC LIMIT 1`);
/** cuántas anualidades | sin huecos ni solapes (la tolerancia es la de la aplicación) | revocadas */
const anualidades = (cuenta) =>
  psql(`SELECT count(*) || '|' || coalesce(bool_and(abs(extract(epoch FROM inicio - previa)) <= 2), true) || '|' || count(revocada_en) FROM (SELECT a.inicio, a.revocada_en, lag(a.fin) OVER (ORDER BY a.inicio) AS previa FROM anualidades a JOIN socios s ON s.id = a.socio_id WHERE s.cuenta_id = ${cuenta.id}) x`);
const pagosDe = (cuenta) => psql(`SELECT coalesce(string_agg(estado || ':' || coalesce(cobrado_centimos, 0) || ':' || reembolsado_centimos, ',' ORDER BY id), '') FROM pagos WHERE cuenta_id = ${cuenta.id}`);
const incidenciasDe = (cuenta) => psql(`SELECT coalesce(string_agg(tipo || ':' || estado, ',' ORDER BY id), '') FROM incidencias_pago WHERE cuenta_id = ${cuenta.id}`);
const correosDe = (cuenta) => psql(`SELECT coalesce(string_agg(plantilla, ',' ORDER BY id), '') FROM correos WHERE cuenta_id = ${cuenta.id} AND plantilla NOT IN ('verificar_correo')`);
const intentoDe = (cuenta) => psql(`SELECT stripe_payment_intent_id FROM pagos WHERE cuenta_id = ${cuenta.id} AND stripe_payment_intent_id IS NOT NULL ORDER BY id DESC LIMIT 1`);

/** El marco de Stripe con el formulario de la tarjeta (en Checkout y en el portal es el mismo). */
async function marcoTarjeta(pg) {
  for (let i = 0; i < 120; i++) {
    for (const marco of pg.frames()) if (await marco.$('#payment-numberInput').catch(() => null)) return marco;
    await pg.waitForTimeout(500);
  }
  throw Error(`no aparece el formulario de la tarjeta en ${new URL(pg.url()).host}`);
}

async function escribirTarjeta(pg, cuenta, tarjeta) {
  const marco = await marcoTarjeta(pg);
  const escribir = async (selector, texto) => {
    const campo = await marco.$(selector);
    if (!campo || !(await campo.isEditable()) || (await campo.inputValue())) return;
    await marco.click(selector);
    await marco.locator(selector).pressSequentially(texto, { delay: 15 });
  };
  await escribir('#linkAuthentication-emailInput', cuenta.correo);
  await escribir('#payment-numberInput', tarjeta);
  await escribir('#payment-expiryInput', '1235');
  await escribir('#payment-cvcInput', '123');
  await escribir('#payment-nameInput', `${cuenta.nombre} Prueba`);
  if (await marco.$('#payment-countryInput')) await marco.selectOption('#payment-countryInput', 'ES');
  return marco;
}

/** Contrata la automática desde Mi membresía y la termina en la página de Stripe. */
async function contratar(cuenta, tarjeta = TARJETA) {
  await ponerReloj(cuenta);
  const ctx = await contextoConSesion(cuenta.correo);
  const pg = await abrir(ctx, RUTA_MEMBRESIA, `#renovacion-automatica, ${BLOQUE}`);
  const activar = pg.locator(`${BLOQUE} button:has-text("Activar la renovación automática")`);
  if (await activar.count()) await activar.click();
  else await pg.click('label[for="renovacion-automatica"]');
  await pg.click('label[for="acepta-renovacion"]');
  const resumen = await textoDe(pg, '.area-pago-resumen');
  await Promise.all([pg.waitForURL(PAGINA_STRIPE, { timeout: 60000 }), pg.click('#pagar button[type="submit"]')]);
  const marco = await escribirTarjeta(pg, cuenta, tarjeta);
  const pagina = limpio(await pg.evaluate(() => document.body.innerText));
  await Promise.all([pg.waitForURL(enLaWeb, { timeout: 120000 }), marco.click('[data-testid="payment-form-submit-button"]')]);
  if (!(await hasta(() => situacion(cuenta).startsWith('vigente|active|false|-|false')))) throw Error(`${cuenta.nombre}: la renovación queda «${situacion(cuenta)}»`);
  return { ctx, pg, resumen, pagina };
}

/** Desactiva o reanuda desde Mi membresía, con su confirmación. */
async function cambiarEnLaWeb(pg, boton, titulo) {
  await pg.goto(`${base}${RUTA_MEMBRESIA}`, { waitUntil: 'networkidle' });
  await pg.click(`${BLOQUE} button:has-text("${boton}")`);
  await pg.waitForSelector('.area-dialogo');
  if (await pg.locator('#reanudar-acepta').count()) await pg.click('label[for="reanudar-acepta"]');
  await pg.click(`.area-dialogo button:has-text("${boton}")`);
  await pg.waitForFunction((t) => document.querySelector('#renovacion')?.textContent === t, titulo, { timeout: 60000 });
}

async function preciosDePruebas() {
  const { data } = await stripe('get', '/v1/prices', { active: 'true', currency: 'eur', limit: 100 });
  const precios = Object.fromEntries(Object.entries(APODOS).map(([k, apodo]) => [k, data.find((p) => p.nickname === apodo)]));
  const faltan = Object.keys(APODOS).filter((k) => !precios[k]);
  if (faltan.length) throw Error(`faltan precios en el modo de pruebas de Stripe: ${faltan.map((k) => `«${APODOS[k]}»`).join(', ')}`);
  return precios;
}

/** Guarda el plan Base desde el editor y devuelve el aviso. */
async function guardarPlan(panel, importe, unico, anual, { confirmar = false } = {}) {
  const pg = await abrir(panel, `${RUTA_PANEL}/planes/${psql("SELECT id FROM planes_socio WHERE codigo = 'base'")}`, '#plan-precio-recurrente');
  await pg.fill('#plan-importe', importe);
  await pg.fill('#plan-precio-unico', unico);
  await pg.fill('#plan-precio-recurrente', anual);
  const automatica = pg.locator('.area-admin-pago-en-linea input[role="switch"]');
  if (!(await automatica.isChecked())) await automatica.check({ force: true });
  await pg.click('.area-admin-editor-plan button[type="submit"]');
  if (confirmar) await pg.click('.area-dialogo button:has-text("Cambiar la cuota")');
  const aviso = '.area-admin-aviso-accion [role="alert"], .area-admin-aviso-accion [role="status"]';
  await pg.waitForSelector(aviso, { timeout: 60000 });
  const texto = await textoDe(pg, aviso);
  await pg.close();
  return texto;
}

async function stripePrecios(panel, precios) {
  const c = comprobador('Stripe 1 · precios');
  const plan = () => psql("SELECT concat_ws('|', importe_centimos, stripe_price_unico, stripe_price_recurrente, renovacion_automatica::text) FROM planes_socio WHERE codigo = 'base'");
  const antes = plan();
  const otroImporte = await guardarPlan(panel, '10,00', precios.base.id, precios.colaboradorAnual.id);
  const unico = await guardarPlan(panel, '10,00', precios.base.id, precios.base.id);
  c.que(plan() === antes, 'un precio rechazado ha cambiado el plan');
  c.que(!/guardado/i.test(otroImporte) && !/guardado/i.test(unico), `se aceptó: «${otroImporte}», «${unico}»`);
  const bueno = await guardarPlan(panel, '10,00', precios.base.id, precios.baseAnual.id);
  c.que(bueno === 'Plan guardado.' && plan() === `1000|${precios.base.id}|${precios.baseAnual.id}|true`, `al guardar: «${bueno}»`);
  c.fin(`Stripe rechaza un precio anual de otro importe («${otroImporte}») y uno de pago único («${unico}»), y el bueno queda guardado desde el panel (US10)`);
}

async function stripeRenueva(panel, ana) {
  const c = comprobador('Stripe 2 · alta y dos renovaciones');
  const { ctx, pagina } = await contratar(ana);
  c.que(pagina.includes('10,00'), 'la página de Stripe no dice el importe');
  await ctx.close();
  for (const n of [2, 3]) {
    await avanzar(ana, (await finDePeriodo(ana)) + COBRADA);
    c.que(await hasta(() => anualidades(ana) === `${n}|true|0`), `tras la renovación ${n - 1}: anualidades ${anualidades(ana)}`);
  }
  c.que(pagosDe(ana) === Array(3).fill('pagado:1000:0').join(','), `pagos ${pagosDe(ana)}`);
  c.que((await cobradas(ana)) === 3, `${await cobradas(ana)} facturas cobradas en Stripe`);
  c.que(correosDe(ana) === 'cuota_alta,cuota_renovacion,cuota_renovacion', `correos ${correosDe(ana)}`);

  const pg = await abrir(panel, `${RUTA_PANEL}/socios/${socioDe(ana)}`, '.area-admin-suscripcion');
  await pg.click('.area-admin-suscripcion button:has-text("Resincronizar")');
  await pg.waitForSelector('.area-admin-suscripcion >> text=Todo estaba al día.', { timeout: 60000 }).catch(() => c.que(false, 'resincronizar encuentra cambios'));
  await pg.close();

  // Devolver una parte no toca la anualidad; devolverlo todo la revoca y detiene la renovación (P30).
  const intento = intentoDe(ana);
  await stripe('post', '/v1/refunds', { payment_intent: intento, amount: 400 });
  c.que(await hasta(() => pagosDe(ana).endsWith('reembolsado_parcial:1000:400')), `tras devolver 4 €: ${pagosDe(ana)}`);
  c.que(anualidades(ana) === '3|true|0' && situacion(ana).startsWith('vigente|active|false'), `el parcial cambió la membresía: ${anualidades(ana)}, ${situacion(ana)}`);
  await stripe('post', '/v1/refunds', { payment_intent: intento });
  c.que(await hasta(() => situacion(ana) === 'terminada|canceled|false|reembolso|false'), `tras devolver el resto: ${situacion(ana)}`);
  c.que(pagosDe(ana).endsWith('reembolsado:1000:1000') && anualidades(ana) === '3|true|1', `reembolso total: ${pagosDe(ana)}, anualidades ${anualidades(ana)}`);
  c.que((await enStripe(ana)).status === 'canceled', 'la suscripción sigue viva en Stripe');
  c.fin('tres anualidades contiguas, tres facturas y tres pagos de 10,00 €, un correo por cada uno y nada que resincronizar; el reembolso parcial no cambia la membresía y el total revoca su anualidad y cancela la renovación (US2, US7, P30)');
}

/** Cambia la tarjeta y cancela en el portal, como la persona, y vuelve a la web. */
async function enElPortal(pg, cuenta) {
  await pg.goto(`${base}${RUTA_MEMBRESIA}`, { waitUntil: 'networkidle' });
  await Promise.all([pg.waitForURL(PAGINA_PORTAL, { timeout: 60000 }), pg.click(`${BLOQUE} button:has-text("${PORTAL}")`)]);
  const plan = pg.locator(':is([data-test^="overview-active-plan"],[data-testid^="overview-active-plan"])').first();
  await plan.click({ timeout: 60000 });
  await pg.getByText('Cambiar método de pago').first().click({ timeout: 30000 });
  await pg.getByText('Añade un método de pago').last().click({ timeout: 30000 });
  await escribirTarjeta(pg, cuenta, TARJETA_NUEVA);
  await pg.click('[data-testid="add-payment-method-confirm-button"]');
  await pg.click('[data-testid="update-subscription-payment-method-save-button"]', { timeout: 60000 });
  await pg.click('[data-testid="cancel-subscription-button"]', { timeout: 60000 });
  await pg.waitForURL(/\/cancel/, { timeout: 30000 });
  await pg.getByRole('button', { name: 'Cancelar plan' }).last().click({ timeout: 30000 });
  await pg.waitForURL(/\/confirmed/, { timeout: 60000 });
  await Promise.all([pg.waitForURL(enLaWeb, { timeout: 60000 }), pg.click('[data-testid="return-url-link"]')]);
}

async function stripeDiferida(bea) {
  const c = comprobador('Stripe 3 y 5 · activación diferida y portal');
  hacerSocio(bea, { inicio: "date_trunc('second', now()) - interval '305 days'" });
  const fin = Number(psql(`SELECT ceil(extract(epoch FROM a.fin)) FROM anualidades a JOIN socios s ON s.id = a.socio_id WHERE s.cuenta_id = ${bea.id}`));
  const { ctx, pg, resumen, pagina } = await contratar(bea);
  c.que(resumen.includes('Hoy0,00 €') && pagina.includes('0,00'), 'no dice que hoy son 0,00 €');
  c.que((await cobradas(bea)) === 0 && pagosDe(bea) === '', `hoy se cobró algo: ${pagosDe(bea)}`);
  c.que((await finDePeriodo(bea)) === fin, `el primer cargo no es el fin de la anualidad: ${await finDePeriodo(bea)} y ${fin}`);
  c.que(correosDe(bea) === 'renovacion_activada', `correos ${correosDe(bea)}`);
  await avanzar(bea, fin - DIA);
  c.que((await cobradas(bea)) === 0, 'cobró antes de tiempo');
  await avanzar(bea, fin + COBRADA);
  c.que(await hasta(() => anualidades(bea) === '2|true|0' && pagosDe(bea) === 'pagado:1000:0'), `tras el primer cargo: ${anualidades(bea)}, ${pagosDe(bea)}`);

  const tarjeta = async () => (await stripe('get', `/v1/payment_methods/${(await enStripe(bea)).default_payment_method}`)).card.last4;
  const antes = await tarjeta();
  await enElPortal(pg, bea);
  await pg.waitForSelector(BLOQUE, { timeout: 30000 });
  c.que(await hasta(() => situacion(bea) === 'vigente|active|true|persona|false'), `cancelada en el portal: ${situacion(bea)}`);
  c.que((await textoDe(pg, '#renovacion')) === 'Renovación desactivada', `al volver dice «${await textoDe(pg, '#renovacion')}»`);
  c.que(antes === '4242' && (await tarjeta()) === '4444', `tarjeta ${antes} → ${await tarjeta()}`);
  await ctx.close();
  await avanzar(bea, (await finDePeriodo(bea)) + COBRADA);
  c.que(await hasta(() => situacion(bea) === 'terminada|canceled|true|persona|false'), `al acabar: ${situacion(bea)}`);
  c.que((await cobradas(bea)) === 1, `${await cobradas(bea)} cobros después de cancelar en el portal`);
  c.fin('hoy 0,00 € y ninguna factura; el primer cargo, en el fin exacto de lo pagado; en el portal cambia la tarjeta y cancela, la web lo enseña al volver y no hay más cargos (US2, US4)');
}

async function stripeDesactiva(ciro) {
  const c = comprobador('Stripe 4 · desactivar y reanudar');
  const { ctx, pg } = await contratar(ciro);
  await cambiarEnLaWeb(pg, DESACTIVAR, 'Renovación desactivada');
  c.que(seDetiene(await enStripe(ciro)), 'Stripe la renovaría');
  await cambiarEnLaWeb(pg, 'Volver a activarla', 'Renovación');
  c.que(!seDetiene(await enStripe(ciro)), 'Stripe no la ha reanudado');
  const aceptaciones = psql(`SELECT count(*) FROM aceptaciones_renovacion WHERE cuenta_id = ${ciro.id}`);
  c.que(aceptaciones === '2', `${aceptaciones} aceptaciones`);
  await cambiarEnLaWeb(pg, DESACTIVAR, 'Renovación desactivada');
  await ctx.close();
  await avanzar(ciro, (await finDePeriodo(ciro)) + COBRADA);
  c.que(await hasta(() => situacion(ciro) === 'terminada|canceled|true|persona|false'), `al acabar el año: ${situacion(ciro)}`);
  c.que((await cobradas(ciro)) === 1 && anualidades(ciro) === '1|true|0', `${await cobradas(ciro)} cobros, anualidades ${anualidades(ciro)}`);
  c.fin('se detiene, se reanuda con otra aceptación guardada y, detenida otra vez, llega el fin del año sin ningún cargo (US3, US4)');
}

async function stripeImpago(dani) {
  const c = comprobador('Stripe 6 · cobro fallido');
  const { ctx } = await contratar(dani);
  await ctx.close();
  const usar = async (tarjeta) => {
    const pm = await stripe('post', `/v1/payment_methods/${tarjeta}/attach`, { customer: dani.cliente });
    await stripe('post', `/v1/subscriptions/${suscripcionDe(dani)}`, { default_payment_method: pm.id });
    return pm.id;
  };
  await usar('pm_card_chargeCustomerFail');
  await avanzar(dani, (await finDePeriodo(dani)) + COBRADA);
  c.que(await hasta(() => situacion(dani).startsWith('vigente|past_due') && pagosDe(dani) === 'pagado:1000:0,fallido:0:0'), `tras fallar: ${situacion(dani)}, ${pagosDe(dani)}`);
  c.que(incidenciasDe(dani) === 'cobro_fallido:abierta' && correosDe(dani) === 'cuota_alta,cobro_fallido', `incidencias ${incidenciasDe(dani)}, correos ${correosDe(dani)}`);
  c.que(anualidades(dani) === '1|true|0', `un cobro fallido concedió algo: ${anualidades(dani)}`);
  const buena = await usar('pm_card_visa');
  const [abierta] = (await facturas(dani)).filter((f) => f.status === 'open');
  await stripe('post', `/v1/invoices/${abierta.id}/pay`, { payment_method: buena });
  c.que(await hasta(() => anualidades(dani) === '2|true|0' && situacion(dani).startsWith('vigente|active|false')), `tras pagar: ${anualidades(dani)}, ${situacion(dani)}`);
  c.que(pagosDe(dani) === 'pagado:1000:0,pagado:1000:0' && incidenciasDe(dani) === 'cobro_fallido:resuelta', `pagos ${pagosDe(dani)}, incidencias ${incidenciasDe(dani)}`);
  c.fin('el fallo no concede nada, abre una incidencia y avisa por correo; al pagarse la misma factura, el mismo pago queda cobrado con el periodo facturado y la incidencia se resuelve (US5)');
}

/** Escritura con la sesión del panel o de la persona, como la hace la página. */
async function escribirApi(ctx, ruta, data, cookie) {
  const csrf = (await ctx.cookies()).find((x) => x.name === cookie)?.value ?? '';
  const r = await ctx.request.post(`${base}${ruta}`, { headers: { Origin: origen, 'X-CSRF-Token': csrf }, data });
  if (!r.ok()) throw Error(`${ruta}: ${r.status()} ${await r.text()}`);
}

async function stripeSuspendeYBaja(panel, eva, fran) {
  const c = comprobador('Stripe 8 · suspensión y baja');
  const [deEva, deFran] = [await contratar(eva), await contratar(fran)];
  await deEva.ctx.close();
  const socio = socioDe(eva);
  await escribirApi(panel, `/api/admin/area/socios/${socio}/suspender`, { motivo: 'Verificación 016', version: Number(psql(`SELECT version FROM socios WHERE id = ${socio}`)) }, 'penasagra_csrf');
  await escribirApi(deFran.ctx, '/api/area/yo/baja', { password: PASSWORD }, 'penasagra_socio_csrf');
  await deFran.ctx.close();
  for (const [cuenta, motivo] of [[eva, 'suspension'], [fran, 'baja']]) {
    c.que(await hasta(() => situacion(cuenta) === `terminada|canceled|false|${motivo}|false`), `${motivo}: ${situacion(cuenta)}`);
    c.que((await enStripe(cuenta)).status === 'canceled', `${motivo}: sigue viva en Stripe`);
    await avanzar(cuenta, Date.now() / 1000 + 366 * DIA + COBRADA);
    c.que((await cobradas(cuenta)) === 1, `${motivo}: ${await cobradas(cuenta)} cobros un año después`);
  }
  c.que(psql(`SELECT estado || '|' || nombre FROM cuentas WHERE id = ${fran.id}`) === 'baja|', 'la baja no se completó');
  c.fin('las dos quedan canceladas en Stripe en el momento y un año después no hay ningún cargo (P28, US10)');
}

async function stripeDisputa(iris) {
  const c = comprobador('Stripe 7 · disputa');
  const { ctx } = await contratar(iris, TARJETA_DISPUTADA);
  await ctx.close();
  const disputa = () => psql(`SELECT coalesce(disputa_estado, '-') FROM pagos WHERE cuenta_id = ${iris.id}`);
  c.que(await hasta(() => disputa() === 'needs_response'), `disputa «${disputa()}»`);
  c.que(incidenciasDe(iris).includes('disputa:abierta') && anualidades(iris) === '1|true|0' && situacion(iris).startsWith('vigente|active|false'), `en disputa: ${incidenciasDe(iris)}, ${anualidades(iris)}, ${situacion(iris)}`);
  const [abierta] = (await stripe('get', '/v1/disputes', { payment_intent: intentoDe(iris) })).data;
  await stripe('post', `/v1/disputes/${abierta.id}`, { 'evidence[uncategorized_text]': 'winning_evidence', submit: 'true' });
  c.que(await hasta(() => disputa() === 'won'), `tras ganarla: «${disputa()}»`);
  c.que(anualidades(iris) === '1|true|0' && pagosDe(iris) === 'pagado:1000:0', `ganada: ${anualidades(iris)}, ${pagosDe(iris)}`);
  c.fin('abre una incidencia y no toca la anualidad ni la renovación; al ganarla, el pago vuelve a «Pagado» (US7, P30)');
}

async function stripeAvisosPerdidos(hugo) {
  const c = comprobador('Stripe 9 · avisos perdidos');
  pararEscucha();
  const alta = intentoDe(hugo);
  await avanzar(hugo, (await finDePeriodo(hugo)) + COBRADA);
  await stripe('post', '/v1/refunds', { payment_intent: alta, amount: 300 });
  c.que(anualidades(hugo) === '1|true|0' && pagosDe(hugo) === 'pagado:1000:0', `sin avisos ya había cambios: ${anualidades(hugo)}, ${pagosDe(hugo)}`);
  // El año solo ha pasado en el reloj de Stripe: aquí se le dice a la base que también.
  psql(`UPDATE suscripciones SET periodo_fin = now() - interval '3 hours' WHERE cuenta_id = ${hugo.id}`);
  const primera = conciliar();
  const tras = [anualidades(hugo), pagosDe(hugo), incidenciasDe(hugo), correosDe(hugo)].join(' ');
  c.que(anualidades(hugo) === '2|true|0' && pagosDe(hugo) === 'reembolsado_parcial:1000:300,pagado:1000:0', `tras conciliar: ${tras} («${primera}»)`);
  const segunda = conciliar();
  c.que([anualidades(hugo), pagosDe(hugo), incidenciasDe(hugo), correosDe(hugo)].join(' ') === tras, 'la segunda pasada cambia algo');
  c.que(/Con cambios: 0\. Errores: 0\./.test(segunda), `segunda pasada: «${segunda}»`);
  c.fin(`\`conciliar-pagos\` recupera la renovación cobrada y la devolución («${primera}»), y repetirla no cambia nada (US9)`);
}

async function stripeCuota(panel, precios, vigentes) {
  const c = comprobador('Stripe 8 · cambio de cuota');
  const antes = vigentes.map((v) => situacion(v));
  c.que(antes.every((s) => s.startsWith('vigente|active|false')), `no estaban activas: ${antes.join(' ')}`);
  const cobros = await Promise.all(vigentes.map(cobradas));
  const aviso = await guardarPlan(panel, '12,00', precios.colaborador.id, precios.colaboradorAnual.id, { confirmar: true });
  c.que(aviso.startsWith('Plan guardado.'), `al guardar: «${aviso}»`);
  for (const [i, v] of vigentes.entries()) {
    c.que(await hasta(() => situacion(v) === 'terminada|canceled|false|cambio_cuota|false'), `${v.nombre}: ${situacion(v)}`);
    c.que(correosDe(v).endsWith('cuota_cambiada'), `${v.nombre}: correos ${correosDe(v)}`);
    c.que((await enStripe(v)).status === 'canceled' && (await cobradas(v)) === cobros[i], `${v.nombre}: sigue viva o se cobró algo`);
  }
  c.fin(`al pasar de 10,00 € a 12,00 €, las ${vigentes.length} renovaciones aceptadas por el importe anterior se cancelan en Stripe, sin cargos, y se avisa por correo (P29)`);
}

/** Ni los metadatos ni los registros llevan datos personales o claves (SC-011). */
async function stripePrivacidad(cuentas) {
  const c = comprobador('Stripe · privacidad');
  const personales = (t) => t.includes('@') || t.includes('Prueba Peñasagra');
  await enParalelo(cuentas.map((cuenta) => async () => {
    const s = await enStripe(cuenta);
    c.que(!personales(JSON.stringify(s.metadata)) && s.metadata.cuenta_id === String(cuenta.id), `${cuenta.nombre}: metadatos ${Object.keys(s.metadata)}`);
  }), 4);
  const registros = docker(['compose', 'logs', '--no-color', '--since', `${Math.ceil((Date.now() - inicioReloj) / 1000)}s`, 'api']);
  const hallados = [['un correo', '@example.test'], ['un nombre', 'Prueba Peñasagra'], ['una clave', /\b(?:sk|rk|whsec)_\w{8}/], ['el portal', 'billing.stripe.com/p/']].filter(([, t]) => (t instanceof RegExp ? t.test(registros) : registros.includes(t)));
  c.que(registros.length > 0 && !hallados.length, `los registros de la API llevan ${hallados.map(([n]) => n).join(', ') || 'nada'}`);
  c.fin(`los metadatos de ${cuentas.length} suscripciones solo llevan números internos, y los registros de la API no tienen correos, nombres, claves ni direcciones del portal`);
}

const inicioReloj = Date.now();

async function nivelStripe() {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) throw Error('faltan ADMIN_USUARIO y ADMIN_PASSWORD (el administrador de la verificación)');
  comprobarArchivoStripe();
  const precios = await preciosDePruebas();
  await medir('API', recrearApiStripe);
  await iniciarEscucha();
  ok(`${ARCHIVO_STRIPE} con permisos 600 e ignorado por Git (sin leerlo); la API en «activos_pruebas» y con sus permisos; \`stripe listen\` reenvía ${EVENTOS.split(',').length} tipos de aviso`);
  psql("UPDATE planes_socio SET visible = true, renovacion_manual = true WHERE codigo = 'base'; UPDATE planes_socio SET visible = false WHERE codigo <> 'base'");
  const cu = {};
  for (const n of ['ana', 'bea', 'ciro', 'dani', 'eva', 'fran', 'iris', 'hugo']) cu[n] = await crearCuenta(n);
  const panel = await contextoPanel();
  await stripePrecios(panel, precios);
  const intentar = (nombre, tarea) => async () => tarea().catch((e) => fallo(`Stripe · ${nombre}, interrumpido: ${e.message}`));
  await medir('recorridos', () =>
    enParalelo(
      [
        intentar('renovaciones', () => stripeRenueva(panel, cu.ana)),
        intentar('diferida', () => stripeDiferida(cu.bea)),
        intentar('impago', () => stripeImpago(cu.dani)),
        intentar('desactivar', () => stripeDesactiva(cu.ciro)),
        intentar('suspensión y baja', () => stripeSuspendeYBaja(panel, cu.eva, cu.fran)),
        intentar('disputa', () => stripeDisputa(cu.iris)),
        intentar('alta de Hugo', async () => (await contratar(cu.hugo)).ctx.close()),
      ],
      4,
    ),
  );
  await medir('avisos perdidos', intentar('avisos perdidos', () => stripeAvisosPerdidos(cu.hugo)));
  await medir('cuota', intentar('cambio de cuota', () => stripeCuota(panel, precios, [cu.dani, cu.iris, cu.hugo])));
  await intentar('privacidad', () => stripePrivacidad(Object.values(cu)))();
  await panel.close();
}

/** Lo que solo deja el nivel 2: relojes, avisos sin pago, auditoría de los planes y procesos. */
async function limpiarStripe() {
  pararEscucha();
  for (const reloj of relojes) await stripe('delete', `/v1/test_helpers/test_clocks/${reloj}`);
  const nuevos = ['revisar-pagos', 'conciliar-pagos'].filter((p) => !procesosPrevios.has(p));
  const desde = `${literal(inicioPasada)}::timestamp AT TIME ZONE 'UTC'`;
  psql(
    [
      'BEGIN',
      `DELETE FROM eventos_stripe WHERE pago_id IS NULL AND recibido_en >= ${desde}`,
      `DELETE FROM auditoria WHERE entidad = 'plan' AND actor_tipo = 'administrador' AND actor_id = (SELECT id FROM administradores WHERE usuario = ${literal(ADMIN)}) AND creado_en >= ${desde}`,
      ...(nuevos.length ? [`DELETE FROM procesos WHERE nombre IN (${nuevos.map(literal).join(',')})`] : []),
      'COMMIT',
    ].join('; '),
  );
  ok(`Stripe: ${relojes.length} relojes de prueba borrados, con sus clientes y suscripciones; 0 cargos reales`);
}

try {
  await (CON_STRIPE ? nivelStripe() : nivelSimulado());
  if (erroresJs.length) fallo(`errores de JavaScript: ${[...new Set(erroresJs)].join(' | ')}`);
  else ok('sin errores de JavaScript en las páginas');
  // En el nivel 2 la persona sale a Stripe: lo que carga su página no es de la web.
  if (CON_STRIPE) ok('recorrido con Stripe terminado');
  else if (externas.size) fallo(`peticiones a otros orígenes: ${[...externas].join(', ')}`);
  else ok('ninguna petición del navegador a otro origen');
} catch (e) {
  fallo(`recorrido interrumpido: ${e.stack ?? e}`);
} finally {
  await browser.close();
  if (CON_STRIPE) await limpiarStripe().catch((e) => fallo(`limpieza de Stripe: ${e.message}`));
  try {
    await recrearApi();
    ok('la API vuelve a su configuración anterior');
  } catch (e) {
    fallo(`no se pudo restaurar la API: ${e.message}`);
  }
  try {
    const limites = limpiar();
    const mailpit = await limpiarMailpit();
    const restos = psql(`SELECT count(*) FROM cuentas WHERE ${DE_LA_PASADA()}`);
    const contador = Number(psql("SELECT valor FROM contadores WHERE nombre = 'socios'"));
    const planes = psql('SELECT json_agg(p ORDER BY id) FROM planes_socio p');
    if (restos !== '0' || contador !== contadorPrevio || planes !== planesPrevios) fallo(`limpieza: ${restos} cuentas, contador ${contador} (antes ${contadorPrevio}), planes ${planes === planesPrevios ? 'iguales' : 'distintos'}`);
    else ok(`datos como estaban: cuentas, renovaciones, pagos, socios y correos retirados, ${limites} claves de límite nuevas borradas, contador y planes restaurados${mailpit ? ', Mailpit limpio' : ''}`);
  } catch (e) {
    fallo(`limpieza: ${e.message}`);
  }
  console.log(`Tiempos: ${tiempos.join(', ')}.`);
}
