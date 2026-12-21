// Feature 015 · Pago de la cuota con Stripe: recorridos a través de Caddy (research R23).
// Uso (desde frontend/, con el Compose de desarrollo en marcha y la migración 0013 aplicada):
//   node scripts/verificar-area-pagos.mjs [url-base]
//
// Recrea solo `api` con las variables de cada parte, con los mismos archivos de Compose que tiene
// `web` (como verificar-cierre.mjs), y la deja como estaba al terminar, pase lo que pase:
//   - sin credenciales: el alta aparece como temporalmente indisponible y no se crea nada;
//   - con credenciales ficticias (`sk_test_verificacion`): la página completa, y Stripe rechaza la
//     clave al iniciar el pago. Nunca se usa una clave real ni se cobra nada;
//   - avisos de Stripe (US2): el script los firma con el secreto ficticio (HMAC-SHA256, como
//     Stripe) y los envía a `/api/stripe/webhook` a través de Caddy, sobre un pago sembrado por SQL.
// Deja los datos como estaban: retira los pagos, avisos, incidencias, anualidades, socios,
// carnets, correos, auditoría y cuentas de esta pasada (`*-<sufijo>@example.test`), las claves
// nuevas de `limites_login`, devuelve el contador de socios y los planes a su valor anterior y
// borra sus mensajes de Mailpit.
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { createHmac } from 'node:crypto';
import { delimiter } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ANCHOS, fallo, navegador, ok } from './comun.mjs';

const base = process.argv[2] ?? 'http://localhost:8080';
const origen = new URL(base).origin;
const MAILPIT = process.env.MAILPIT_URL ?? 'http://127.0.0.1:8025';
const raiz = fileURLToPath(new URL('../..', import.meta.url));
const sufijo = Date.now().toString(36);
const PASSWORD = 'una frase de prueba larga';
const ETIQUETAS_AXE = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const PRECIO = `price_verificacion${sufijo}`;
// Credenciales ficticias: solo tienen el prefijo de las de Stripe; Stripe las rechaza.
const FICTICIAS = { PAGOS_ACTIVOS: 'si', STRIPE_SECRET_KEY: 'sk_test_verificacion', STRIPE_WEBHOOK_SECRET: 'whsec_verificacion' };
const SIN_CREDENCIALES = { PAGOS_ACTIVOS: 'si', STRIPE_SECRET_KEY: '', STRIPE_WEBHOOK_SECRET: '' };
const VARIABLES_PAGOS = Object.keys(FICTICIAS);

const correoDe = (nombre) => `${nombre}-${sufijo}@example.test`;
const literal = (texto) => `'${String(texto).replaceAll("'", "''")}'`;
const patron = literal(`%-${sufijo}@example.test`);

// ── Docker: base de datos y la API con otras variables ───────────────────────────────────────

const docker = (args, env = process.env) => execFileSync('docker', args, { cwd: raiz, env, stdio: ['ignore', 'pipe', 'pipe'] }).toString().trim();
const psql = (sql) => docker(['compose', 'exec', '-T', 'db', 'psql', '-U', 'trail', '-At', '-v', 'ON_ERROR_STOP=1', '-c', sql]);

// Archivos de Compose con los que se arrancó `web`: `api` se recrea con los mismos (con solo
// compose.yaml se apagaría el área en local).
const idWeb = docker(['compose', 'ps', '-q', 'web']);
const archivosCompose = docker(['inspect', '--format', '{{index .Config.Labels "com.docker.compose.project.config_files"}}', idWeb]);

async function esperarApi() {
  for (let i = 0; i < 120; i++) {
    const r = await fetch(`${base}/api/ready`).catch(() => null);
    if (r?.ok) return;
    await new Promise((res) => setTimeout(res, 500));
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

function restaurarPlanes() {
  psql(
    `UPDATE planes_socio p SET importe_centimos = x.importe_centimos, stripe_price_unico = x.stripe_price_unico, visible = x.visible, renovacion_manual = x.renovacion_manual, version = x.version, actualizado_en = x.actualizado_en FROM json_populate_recordset(NULL::planes_socio, ${literal(planesPrevios)}::json) x WHERE p.id = x.id`,
  );
}

function limpiar() {
  psql(
    [
      'BEGIN',
      `CREATE TEMP TABLE c015 AS SELECT id FROM cuentas WHERE correo LIKE ${patron}`,
      'CREATE TEMP TABLE s015 AS SELECT id FROM socios WHERE cuenta_id IN (SELECT id FROM c015)',
      'CREATE TEMP TABLE p015 AS SELECT id FROM pagos WHERE cuenta_id IN (SELECT id FROM c015)',
      'CREATE TEMP TABLE i015 AS SELECT id FROM incidencias_pago WHERE pago_id IN (SELECT id FROM p015) OR cuenta_id IN (SELECT id FROM c015)',
      "DELETE FROM auditoria WHERE entidad = 'incidencia' AND entidad_id IN (SELECT id::text FROM i015)",
      'DELETE FROM incidencias_pago WHERE id IN (SELECT id FROM i015)',
      `DELETE FROM eventos_stripe WHERE pago_id IN (SELECT id FROM p015) OR stripe_event_id LIKE ${literal(`%${sufijo}%`)}`,
      'DELETE FROM carnets WHERE socio_id IN (SELECT id FROM s015)',
      'DELETE FROM anualidades WHERE socio_id IN (SELECT id FROM s015)',
      'DELETE FROM pagos WHERE id IN (SELECT id FROM p015)',
      'DELETE FROM socios WHERE id IN (SELECT id FROM s015)',
      "DELETE FROM auditoria WHERE (entidad = 'pago' AND entidad_id IN (SELECT id::text FROM p015)) OR (entidad = 'socio' AND entidad_id IN (SELECT id::text FROM s015)) OR (entidad = 'cuenta' AND entidad_id IN (SELECT id::text FROM c015)) OR (actor_tipo = 'cuenta' AND actor_id IN (SELECT id FROM c015))",
      `DELETE FROM correos WHERE cuenta_id IN (SELECT id FROM c015) OR destinatario LIKE ${patron}`,
      'DELETE FROM sesiones_cuenta WHERE cuenta_id IN (SELECT id FROM c015)',
      'DELETE FROM tokens_cuenta WHERE cuenta_id IN (SELECT id FROM c015)',
      'DELETE FROM cuentas WHERE id IN (SELECT id FROM c015)',
      `UPDATE contadores SET valor = ${contadorPrevio} WHERE nombre = 'socios'`,
      'COMMIT',
    ].join('; '),
  );
  const nuevas = psql('SELECT clave FROM limites_login')
    .split('\n')
    .filter((c) => c && !clavesPrevias.has(c));
  if (nuevas.length) psql(`DELETE FROM limites_login WHERE clave IN (${nuevas.map(literal).join(',')})`);
  restaurarPlanes();
  return nuevas.length;
}

async function limpiarMailpit() {
  const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(sufijo)}`, { method: 'DELETE' }).catch(() => null);
  return Boolean(r?.ok);
}

// ── Cuentas y sesiones ───────────────────────────────────────────────────────────────────────

const browser = await navegador();
const externas = new Set();
const erroresJs = [];

async function nuevoContexto(opciones = {}) {
  const ctx = await browser.newContext(opciones);
  ctx.on('request', (r) => {
    const u = new URL(r.url());
    if (u.origin !== origen && !u.protocol.startsWith('data')) externas.add(u.origin);
  });
  ctx.on('page', (pg) => pg.on('pageerror', (e) => erroresJs.push(e.message)));
  return ctx;
}

/**
 * Crea una cuenta por la API (como el registro); `verificada` la marca por SQL. El límite de
 * registros por IP (10 por hora, feature 013) se libera si lo abrió esta pasada.
 */
async function crearCuenta(nombre, { verificada = true } = {}) {
  const correo = correoDe(nombre);
  const ctx = await nuevoContexto();
  const registrar = () => ctx.request.post(`${base}/api/area/cuentas`, { headers: { Origin: origen }, data: { nombre, apellidos: 'Prueba Peñasagra', correo, password: PASSWORD, acepta_condiciones: true } });
  let r = await registrar();
  if (r.status() === 429) {
    const nuevas = psql('SELECT clave FROM limites_login').split('\n').filter((c) => c && !clavesPrevias.has(c));
    if (nuevas.length) psql(`DELETE FROM limites_login WHERE clave IN (${nuevas.map(literal).join(',')})`);
    r = await registrar();
  }
  await ctx.close();
  if (r.status() !== 201) throw Error(`no se pudo crear ${correo}: ${r.status()}`);
  if (verificada) psql(`UPDATE cuentas SET correo_verificado_en = now() WHERE correo = ${literal(correo)}`);
  return { id: Number(psql(`SELECT id FROM cuentas WHERE correo = ${literal(correo)}`)), correo, nombre };
}

/** Socio con una anualidad de cortesía en vigor (y otra a continuación con `futura`). */
function hacerSocio(cuentaId, { suspendido = false, futura = false } = {}) {
  const socio = psql(
    `WITH n AS (UPDATE contadores SET valor = valor + 1 WHERE nombre = 'socios' RETURNING valor) INSERT INTO socios (cuenta_id, numero, plan_id, suspendido_en, motivo_suspension) SELECT ${cuentaId}, n.valor, (SELECT id FROM planes_socio WHERE codigo = 'base'), ${suspendido ? "now(), 'Verificación 015'" : 'NULL, NULL'} FROM n RETURNING id`,
  ).split('\n')[0];
  const anualidad = (inicio) =>
    psql(`INSERT INTO anualidades (socio_id, plan_id, inicio, fin, origen, importe_centimos, motivo) SELECT ${socio}, plan_id, ${inicio}, ${inicio} + interval '1 year', 'cortesia', 0, 'Verificación 015' FROM socios WHERE id = ${socio}`);
  anualidad("now() - interval '1 day'");
  if (futura) anualidad("now() - interval '1 day' + interval '1 year'");
  return Number(socio);
}

async function contextoConSesion(correo, opciones = {}) {
  const ctx = await nuevoContexto(opciones);
  const r = await ctx.request.post(`${base}/api/area/sesion`, { headers: { Origin: origen }, data: { correo, password: PASSWORD } });
  if (r.status() !== 200) throw Error(`no se pudo entrar como ${correo}: ${r.status()}`);
  return ctx;
}

const textoDe = async (pg, selector) => ((await pg.textContent(selector)) ?? '').replace(/\s+/g, ' ').trim();
const pagosDe = (cuentaId) => psql(`SELECT estado || ':' || coalesce(stripe_checkout_id, '-') FROM pagos WHERE cuenta_id = ${cuentaId} ORDER BY id`).split('\n').filter(Boolean);

/** axe A/AA y desbordamiento horizontal de la página en su estado actual. */
async function revisar(pg, ancho, nombre, incidencias) {
  const { violations } = await new AxeBuilder({ page: pg }).withTags(ETIQUETAS_AXE).analyze();
  for (const v of violations) incidencias.push(`${ancho}px ${nombre}: ${v.id} (${v.nodes.length})`);
  const anchoDoc = await pg.evaluate(() => document.documentElement.scrollWidth);
  if (anchoDoc > ancho) incidencias.push(`${ancho}px ${nombre}: desborda (${anchoDoc} px)`);
}

async function abrirMembresia(ctx) {
  const pg = await ctx.newPage();
  await pg.goto(`${base}/area-penasagra/membresia`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-mi-membresia', { timeout: 15000 });
  return pg;
}

// ── US1 · Sin credenciales: alta indisponible (FR-047, SC-008) ──────────────────────────────

async function us1SinCredenciales(pablo) {
  await recrearApi(SIN_CREDENCIALES);
  const incidencias = [];
  const textos = [];
  for (const ancho of ANCHOS) {
    const ctx = await contextoConSesion(pablo.correo, { viewport: { width: ancho, height: 900 } });
    const pg = await abrirMembresia(ctx);
    const bloque = await textoDe(pg, '.area-mi-membresia');
    const botones = await pg.locator('.area-mi-membresia button[type="submit"], .area-mi-membresia input[type="radio"]').count();
    if (!bloque.includes('El alta está temporalmente indisponible') || !bloque.includes('La asociación puede registrar tu cuota a mano.') || botones) textos.push(`${ancho}px «${bloque}» con ${botones} controles de pago`);
    await revisar(pg, ancho, 'indisponible', incidencias);
    await ctx.close();
  }
  const pagos = pagosDe(pablo.id);
  if (textos.length || pagos.length) fallo(`US1 sin credenciales: ${textos.join(' | ')} pagos ${pagos.join(',')}`);
  else ok('US1 sin credenciales: «El alta está temporalmente indisponible», sin botón de pago ni modalidades y sin crear ningún pago (SC-008)');
  if (incidencias.length) fallo(`US1 sin credenciales a 360–1440 px: ${incidencias.join(' | ')}`);
  else ok(`US1 sin credenciales a ${ANCHOS.join(', ')} px: axe 0 incumplimientos A/AA y sin desbordamiento`);
}

// ── US1 · Con credenciales ficticias: resumen, bloqueos e inicio rechazado por Stripe ────────

async function us1ConCredenciales(cuentas) {
  await recrearApi(FICTICIAS);
  // Resumen de FR-002 con sus seis datos, a los cuatro anchos.
  const incidencias = [];
  const faltan = [];
  for (const ancho of ANCHOS) {
    const ctx = await contextoConSesion(cuentas.pablo.correo, { viewport: { width: ancho, height: 900 } });
    const pg = await abrirMembresia(ctx);
    await pg.check('#modalidad-base');
    await pg.waitForSelector('.area-pago-resumen');
    const resumen = await textoDe(pg, '.area-pago-resumen');
    const datos = await pg.locator('.area-pago-resumen dt').count();
    for (const t of ['Cuota anual de socio · Base · Alta', '20,00 €', 'Pago único que cubre doce meses. Sin renovación automática.', 'El día en que se confirme el pago.', 'Stripe procesa el cobro; esta web no ve los datos de tu tarjeta.', 'Aceptaste las condiciones del Área Peñasagra'])
      if (!resumen.includes(t)) faltan.push(`${ancho}px «${t}»`);
    if (datos !== 6) faltan.push(`${ancho}px ${datos} datos`);
    if (/reembols|desist|devoluci/i.test(resumen)) faltan.push(`${ancho}px texto de reembolso`);
    await revisar(pg, ancho, 'resumen', incidencias);
    await ctx.close();
  }
  if (faltan.length) fallo(`US1 resumen: ${faltan.join(' | ')}`);
  else ok('US1 resumen antes de pagar con sus seis datos (concepto, total, periodicidad sin renovación automática, inicio, cobro por Stripe y condiciones aceptadas), sin textos de reembolso (P27)');

  // Bloqueos: sin verificar (con el reenvío), suspendida y anualidad futura con su fecha.
  const casos = [
    { cuenta: cuentas.sara, textos: ['Confirma tu correo para poder pagar la cuota.', 'Reenviar'] },
    { cuenta: cuentas.olga, textos: ['Tu membresía está suspendida. Contacta con la asociación.'] },
    { cuenta: cuentas.fede, textos: ['Ya tienes pagada la cuota hasta el '] },
  ];
  const bloqueos = [];
  for (const caso of casos)
    for (const ancho of ANCHOS) {
      const ctx = await contextoConSesion(caso.cuenta.correo, { viewport: { width: ancho, height: 900 } });
      const pg = await abrirMembresia(ctx);
      const bloque = await textoDe(pg, '.area-mi-membresia');
      const pagar = await pg.locator('.area-mi-membresia input[type="radio"], .area-mi-membresia button:has-text("Continuar al pago")').count();
      for (const t of caso.textos) if (!bloque.includes(t)) bloqueos.push(`${caso.cuenta.nombre} ${ancho}px sin «${t}»`);
      if (pagar) bloqueos.push(`${caso.cuenta.nombre} ${ancho}px con botón de pago`);
      await revisar(pg, ancho, `bloqueo ${caso.cuenta.nombre}`, incidencias);
      await ctx.close();
    }
  if (bloqueos.length) fallo(`US1 bloqueos: ${bloqueos.join(' | ')}`);
  else ok('US1 bloqueos: sin verificar con el reenvío, membresía suspendida y anualidad ya pagada por delante con su fecha, sin botón de pago');
  if (incidencias.length) fallo(`US1 con credenciales a 360–1440 px: ${incidencias.join(' | ')}`);
  else ok(`US1 resumen y bloqueos a ${ANCHOS.join(', ')} px: axe 0 incumplimientos A/AA y sin desbordamiento`);

  // Desde el inicio hasta «Continuar al pago» en tres pulsaciones (SC-001); Stripe rechaza la
  // clave ficticia: «No se ha podido iniciar el pago» con Reintentar (US1.9).
  const ctx = await contextoConSesion(cuentas.pablo.correo, { viewport: { width: 1440, height: 900 } });
  const pg = await ctx.newPage();
  const cuerpos = [];
  pg.on('request', (r) => {
    if (r.url().endsWith('/api/area/yo/checkout')) cuerpos.push(r.postData());
  });
  await pg.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
  let pulsaciones = 0;
  await pg.click('a:has-text("Elegir modalidad")');
  pulsaciones++;
  await pg.waitForSelector('#modalidad-base');
  await pg.click('label[for="modalidad-base"]');
  pulsaciones++;
  await pg.click('button[type="submit"]:has-text("Continuar al pago")');
  pulsaciones++;
  await pg.waitForSelector('.area-pago .error-message[role="alert"]', { timeout: 60000 });
  const aviso = await textoDe(pg, '.area-pago .error-message');
  const boton = await textoDe(pg, '.area-pago button[type="submit"]');
  const url = pg.url();
  const pagos = pagosDe(cuentas.pablo.id);
  await ctx.close();
  const enviado = cuerpos.map((c) => Object.keys(JSON.parse(c ?? '{}')).sort().join(','));
  if (pulsaciones > 3 || !url.endsWith('/area-penasagra/membresia')) fallo(`US1 SC-001: ${pulsaciones} pulsaciones, ${url}`);
  else ok(`US1 desde el inicio hasta «Continuar al pago» en ${pulsaciones} pulsaciones (SC-001)`);
  if (enviado.join('|') !== 'plan,renovacion') fallo(`US1 el navegador envió ${enviado.join(' | ')}`);
  else ok('US1 el navegador solo envía la modalidad y la renovación (FR-003)');
  if (aviso !== 'No se ha podido iniciar el pago. Inténtalo de nuevo.' || !boton.includes('Reintentar') || pagos.length !== 1 || !/^(fallido|pendiente):-$/.test(pagos[0]))
    fallo(`US1 Stripe rechaza la clave: «${aviso}», botón «${boton}», pagos ${pagos.join(',')}`);
  else ok(`US1 Stripe rechaza la clave ficticia: «${aviso}» con Reintentar; el pago queda ${pagos[0].split(':')[0]} y sin sesión (US1.9)`);
}

// ── US2 · Avisos firmados: el cobro se aplica una sola vez (R6, R7) ─────────────────────────

/** Cabecera `Stripe-Signature` como la calcula Stripe: `t=…,v1=HMAC-SHA256(secreto, "t.cuerpo")`. */
function firmar(cuerpo, secreto = FICTICIAS.STRIPE_WEBHOOK_SECRET) {
  const t = Math.floor(Date.now() / 1000);
  return `t=${t},v1=${createHmac('sha256', secreto).update(`${t}.${cuerpo}`).digest('hex')}`;
}

/** Envía un aviso a través de Caddy, sin sesión, Origin ni CSRF (como Stripe). */
async function enviarAviso(cuerpo, firma = firmar(cuerpo)) {
  const r = await fetch(`${base}/api/stripe/webhook`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Stripe-Signature': firma }, body: cuerpo });
  return { estado: r.status, cuerpo: await r.json().catch(() => null) };
}

/** Pago pendiente con su sesión, como lo deja `POST /yo/checkout` (Stripe no es real aquí). */
function sembrarPago(cuenta) {
  const sesion = `cs_test_verificacion_${sufijo}`;
  const cliente = `cus_test_verificacion_${sufijo}`;
  psql(`UPDATE cuentas SET stripe_customer_id = ${literal(cliente)} WHERE id = ${cuenta.id}`);
  const id = Number(
    psql(
      `INSERT INTO pagos (cuenta_id, plan_id, finalidad, renovacion, importe_centimos, estado, modo_real, stripe_price_id, stripe_checkout_id, checkout_url, clave_idempotencia) SELECT ${cuenta.id}, id, 'cuota_alta', 'manual', 2000, 'pendiente', false, ${literal(PRECIO)}, ${literal(sesion)}, ${literal(`https://checkout.stripe.com/c/pay/${sesion}`)}, ${literal(`pago-verificacion-${sufijo}`)} FROM planes_socio WHERE codigo = 'base' RETURNING id`,
    ).split('\n')[0],
  );
  return { id, sesion, cliente };
}

function avisoDeCobro(pago, cuenta, eventoId) {
  return JSON.stringify({
    id: eventoId,
    object: 'event',
    api_version: '2026-12-16.endive',
    created: Math.floor(Date.now() / 1000),
    livemode: false,
    type: 'checkout.session.completed',
    data: {
      object: {
        id: pago.sesion,
        object: 'checkout.session',
        mode: 'payment',
        status: 'complete',
        payment_status: 'paid',
        amount_total: 2000,
        currency: 'eur',
        customer: pago.cliente,
        client_reference_id: String(pago.id),
        metadata: { pago_id: String(pago.id), cuenta_id: String(cuenta.id), finalidad: 'cuota_alta', plan: 'base' },
        livemode: false,
        payment_intent: `pi_test_verificacion_${sufijo}`,
      },
    },
  });
}

/** Mensajes de Mailpit con ese asunto para ese destinatario (espera hasta `segundos`). */
async function mensajesEnMailpit(correo, asunto, segundos = 30) {
  let iguales = 0;
  for (let i = 0; i < segundos * 2; i++) {
    const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:"${correo}"`)}`).catch(() => null);
    iguales = r?.ok ? ((await r.json()).messages ?? []).filter((m) => m.Subject === asunto).length : 0;
    if (iguales) return iguales;
    await new Promise((res) => setTimeout(res, 500));
  }
  return iguales;
}

const ALTA = 'Ya eres socio de la Asociación Peñasagra';

const estadoCobro = (pagoId) =>
  psql(
    `SELECT p.estado || '|' || (SELECT count(*) FROM anualidades a WHERE a.pago_id = p.id AND a.origen = 'stripe') || '|' || (SELECT count(*) FROM socios s WHERE s.cuenta_id = p.cuenta_id) || '|' || (SELECT count(*) FROM correos c WHERE c.clave_unica = 'pago-' || p.id || '-confirmacion' AND c.plantilla = 'cuota_alta') || '|' || (SELECT count(*) FROM eventos_stripe e WHERE e.pago_id = p.id) || '|' || (SELECT coalesce(sum(intentos), 0) FROM eventos_stripe e WHERE e.pago_id = p.id) FROM pagos p WHERE p.id = ${pagoId}`,
  );

async function us2Avisos(lucia) {
  // La API sigue con las credenciales ficticias de US1: el secreto de avisos es el del script.
  const pago = sembrarPago(lucia);
  const cuerpo = avisoDeCobro(pago, lucia, `evt_verificacion_${sufijo}_1`);
  const primero = await enviarAviso(cuerpo);
  const tras1 = estadoCobro(pago.id);
  const llegados = await mensajesEnMailpit(lucia.correo, ALTA);
  if (primero.estado !== 200 || primero.cuerpo?.recibido !== true || tras1 !== 'pagado|1|1|1|1|1' || llegados !== 1)
    fallo(`US2 aviso de cobro: ${primero.estado} ${JSON.stringify(primero.cuerpo)}, estado ${tras1}, ${llegados} correos «${ALTA}» en Mailpit`);
  else ok('US2 aviso firmado a través de Caddy: el pago pasa a «pagado» con su anualidad «stripe», el socio y un correo «Ya eres socio de la Asociación Peñasagra» que llega a Mailpit');

  // El mismo aviso repetido (y firmado de nuevo, como en los reintentos de Stripe) no cambia nada.
  const repetido = await enviarAviso(cuerpo);
  const tras2 = estadoCobro(pago.id);
  // El trabajador revisa la cola cada pocos segundos: se le da tiempo a enviar un segundo correo.
  await new Promise((res) => setTimeout(res, 6000));
  const llegados2 = await mensajesEnMailpit(lucia.correo, ALTA, 1);
  if (repetido.estado !== 200 || tras2 !== tras1 || llegados2 !== 1) fallo(`US2 aviso repetido: ${repetido.estado}, estado ${tras2}, ${llegados2} correos «${ALTA}»`);
  else ok('US2 el mismo aviso repetido responde «recibido» sin duplicar el pago, la anualidad, el socio, el correo ni el registro del aviso');

  // Firma alterada y otro secreto: 400 sin ningún efecto ni registro del aviso.
  const otro = avisoDeCobro(pago, lucia, `evt_verificacion_${sufijo}_2`);
  const alterada = await enviarAviso(otro, firmar(otro).replace(/v1=./, (m) => (m.endsWith('0') ? 'v1=1' : 'v1=0')));
  const ajena = await enviarAviso(otro, firmar(otro, 'whsec_otro_secreto'));
  const registrados = psql(`SELECT count(*) FROM eventos_stripe WHERE stripe_event_id = ${literal(`evt_verificacion_${sufijo}_2`)}`);
  const ok400 = (r) => r.estado === 400 && r.cuerpo?.error === 'Firma no válida.';
  if (!ok400(alterada) || !ok400(ajena) || registrados !== '0' || estadoCobro(pago.id) !== tras1)
    fallo(`US2 firma no válida: ${alterada.estado} ${JSON.stringify(alterada.cuerpo)}, ${ajena.estado}, ${registrados} avisos registrados`);
  else ok('US2 un aviso con la firma alterada o de otro secreto da 400 «Firma no válida.» sin registrar nada ni cambiar el pago');
}

// ── Recorrido ────────────────────────────────────────────────────────────────────────────────

let limitesBorrados = 0;
try {
  psql(`UPDATE planes_socio SET importe_centimos = 2000, stripe_price_unico = ${literal(PRECIO)}, visible = true, renovacion_manual = true WHERE codigo = 'base'`);
  const cuentas = {
    pablo: await crearCuenta('pablo'),
    sara: await crearCuenta('sara', { verificada: false }),
    olga: await crearCuenta('olga'),
    fede: await crearCuenta('fede'),
    lucia: await crearCuenta('lucia'),
  };
  hacerSocio(cuentas.olga.id, { suspendido: true });
  hacerSocio(cuentas.fede.id, { futura: true });
  await us1SinCredenciales(cuentas.pablo);
  await us1ConCredenciales(cuentas);
  await us2Avisos(cuentas.lucia);
  if (erroresJs.length) fallo(`errores de JavaScript: ${[...new Set(erroresJs)].join(' | ')}`);
  else ok('sin errores de JavaScript en las páginas');
  if (externas.size) fallo(`peticiones a otros orígenes: ${[...externas].join(', ')}`);
  else ok('ninguna petición del navegador a otro origen');
} catch (e) {
  fallo(`recorrido interrumpido: ${e.stack ?? e}`);
} finally {
  await browser.close();
  try {
    await recrearApi();
    ok('la API vuelve a su configuración anterior');
  } catch (e) {
    fallo(`no se pudo restaurar la API: ${e.message}`);
  }
  try {
    limitesBorrados = limpiar();
    const mailpit = await limpiarMailpit();
    const restos = psql(`SELECT count(*) FROM cuentas WHERE correo LIKE ${patron}`);
    const contador = Number(psql("SELECT valor FROM contadores WHERE nombre = 'socios'"));
    const planes = psql('SELECT json_agg(p ORDER BY id) FROM planes_socio p');
    if (restos !== '0' || contador !== contadorPrevio || planes !== planesPrevios) fallo(`limpieza: ${restos} cuentas, contador ${contador} (antes ${contadorPrevio}), planes ${planes === planesPrevios ? 'iguales' : 'distintos'}`);
    else ok(`datos como estaban: cuentas, pagos, socios y correos de la pasada retirados, ${limitesBorrados} claves de límite nuevas borradas, contador y planes restaurados${mailpit ? ', Mailpit limpio' : ''}`);
  } catch (e) {
    fallo(`limpieza: ${e.message}`);
  }
}
