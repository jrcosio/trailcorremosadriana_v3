// Feature 015 · Pago de la cuota con Stripe: recorridos a través de Caddy (research R23).
// Uso (desde frontend/, con el Compose de desarrollo en marcha y la migración 0013 aplicada):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-pagos.mjs [url-base]
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-pagos.mjs --stripe [url-base]
//
// Con `--stripe` hace el nivel 2, contra Stripe en modo de pruebas (T102, research R24): ver
// «Nivel 2» más abajo. Sin él, todo es local y Stripe no se toca:
//
// Recrea solo `api` con las variables de cada parte, con los mismos archivos de Compose que tiene
// `web` (como verificar-cierre.mjs), y la deja como estaba al terminar, pase lo que pase:
//   - sin credenciales: el alta aparece como temporalmente indisponible y no se crea nada;
//   - con credenciales ficticias (`sk_test_verificacion`): la página completa, y Stripe rechaza la
//     clave al iniciar el pago. Nunca se usa una clave real ni se cobra nada;
//   - avisos de Stripe (US2): el script los firma con el secreto ficticio (HMAC-SHA256, como
//     Stripe) y los envía a `/api/stripe/webhook` a través de Caddy, sobre un pago sembrado por SQL;
//   - resultado del pago (US3): «Verificando el pago» y su paso a «Pago confirmado» con el aviso,
//     «Sigue pendiente de confirmar» con el reloj simulado de Playwright, `cancelado=1`, un pago
//     ajeno y la vuelta desde otro origen con y sin sesión;
//   - renovación (US4): el resumen de un socio vigente con su fecha de inicio y, tras el aviso,
//     la vigencia nueva con el mismo número;
//   - Mis pagos (US5): 23 pagos sembrados (uno con recibo), la paginación y la lista vacía;
//   - pago sin terminar (US6, P26): «Continuar el pago» vuelve a la página de Stripe sembrada
//     (interceptada con `page.route`, sin salir del equipo), el diálogo «Anularlo», el rechazo de
//     la clave ficticia con el pago aún abierto y la anulación en dos pulsaciones (SC-009);
//   - panel (US7, con la sesión de ADMIN_USUARIO): «Cuotas y pagos» con búsqueda y filtros con el
//     mismo total que la base, la dirección que los conserva, la ficha del pago con «Copiar», el
//     CSV descargado y leído (fórmula neutralizada, una sola auditoría sin el texto buscado),
//     «Resolver» una incidencia sembrada (foco atrapado, Esc, nota obligatoria, el pago sin
//     cambios), los enlaces del bloque «Cuotas» del resumen con el mismo total que su listado,
//     «Ver pago» desde la ficha del socio y «Ver pagos» desde la ficha de la cuenta;
//   - cobro que no coincide (US8): un aviso firmado de 15,00 € para un pago de 20,00 € deja el
//     pago cobrado sin anualidad; la persona ve «en revisión» (y puede elegir modalidad otra vez),
//     el panel la incidencia con lo esperado y lo recibido, y tras resolverla, «revisado»;
//   - precio único del plan (US9): con las credenciales ficticias el editor dice «Activos · modo
//     de pruebas» y Stripe no da por bueno otro precio; sin credenciales, «Sin configurar» en el
//     editor y en el resumen, «Sin la clave de Stripe no se puede comprobar el precio.» al
//     guardar, un formato no válido avisado junto al campo, y el plan sin cambios.
// Deja los datos como estaban: retira los pagos, avisos, incidencias, anualidades, socios,
// carnets, correos, auditoría y cuentas de esta pasada (`*-<sufijo>@example.test`), las claves
// nuevas de `limites_login`, devuelve el contador de socios y los planes a su valor anterior y
// borra sus mensajes de Mailpit, y borra las exportaciones auditadas de esta pasada.
import AxeBuilder from '@axe-core/playwright';
import { execFileSync, spawn } from 'node:child_process';
import { createHmac } from 'node:crypto';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { delimiter } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ANCHOS, fallo, navegador, ok } from './comun.mjs';

const argumentos = process.argv.slice(2);
const STRIPE = argumentos.includes('--stripe');
const base = argumentos.find((a) => !a.startsWith('--')) ?? 'http://localhost:8080';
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
// Las exportaciones de esta pasada (US7) se auditan con el administrador de la verificación.
const ADMIN = process.env.ADMIN_USUARIO ?? '';
const inicioPasada = psql("SELECT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS.US')");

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
      // Feature 017: cada cuota deja su aviso, que apunta a la anualidad, al pago y a la suscripción.
      'DELETE FROM avisos WHERE cuenta_id IN (SELECT id FROM c015)',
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
      `DELETE FROM auditoria WHERE accion = 'pagos.exportados' AND actor_tipo = 'administrador' AND actor_id = (SELECT id FROM administradores WHERE usuario = ${literal(ADMIN)}) AND creado_en >= ${literal(inicioPasada)}::timestamp AT TIME ZONE 'UTC'`,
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
// Páginas de Stripe que `page.route` responde sin salir del equipo (US6): no cuentan como externas.
const simuladas = new Set();
const erroresJs = [];

async function nuevoContexto(opciones = {}) {
  const ctx = await browser.newContext(opciones);
  ctx.on('request', (r) => {
    const u = new URL(r.url());
    if (u.origin !== origen && !u.protocol.startsWith('data') && !simuladas.has(r.url())) externas.add(u.origin);
  });
  // En el nivel 2 solo cuentan los errores de nuestras páginas, no los de la de Stripe.
  ctx.on('page', (pg) => pg.on('pageerror', (e) => (!STRIPE || pg.url().startsWith(origen)) && erroresJs.push(e.message)));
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
function sembrarPago(cuenta, finalidad = 'cuota_alta') {
  const marca = `${sufijo}_${cuenta.id}`;
  const sesion = `cs_test_verificacion_${marca}`;
  const cliente = `cus_test_verificacion_${marca}`;
  psql(`UPDATE cuentas SET stripe_customer_id = ${literal(cliente)} WHERE id = ${cuenta.id}`);
  const id = Number(
    psql(
      `INSERT INTO pagos (cuenta_id, plan_id, finalidad, renovacion, importe_centimos, estado, modo_real, stripe_price_id, stripe_checkout_id, checkout_url, clave_idempotencia) SELECT ${cuenta.id}, id, ${literal(finalidad)}, 'manual', 2000, 'pendiente', false, ${literal(PRECIO)}, ${literal(sesion)}, ${literal(`https://checkout.stripe.com/c/pay/${sesion}`)}, ${literal(`pago-verificacion-${marca}`)} FROM planes_socio WHERE codigo = 'base' RETURNING id`,
    ).split('\n')[0],
  );
  return { id, sesion, cliente, finalidad };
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
        metadata: { pago_id: String(pago.id), cuenta_id: String(cuenta.id), finalidad: pago.finalidad, plan: 'base' },
        livemode: false,
        payment_intent: `pi_test_verificacion_${sufijo}_${pago.id}`,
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

// Feature 017: la confirmación deja su aviso, con el pago; ya no se busca por la clave del correo.
const confirmacionDe = (pagoId) =>
  psql(`SELECT c.plantilla FROM correos c JOIN avisos v ON v.correo_id = c.id WHERE v.pago_id = ${pagoId} AND v.tipo IN ('alta', 'renovacion')`);

const estadoCobro = (pagoId) =>
  psql(
    `SELECT p.estado || '|' || (SELECT count(*) FROM anualidades a WHERE a.pago_id = p.id AND a.origen = 'stripe') || '|' || (SELECT count(*) FROM socios s WHERE s.cuenta_id = p.cuenta_id) || '|' || (SELECT count(*) FROM correos c JOIN avisos v ON v.correo_id = c.id WHERE v.pago_id = p.id AND c.plantilla = 'cuota_alta') || '|' || (SELECT count(*) FROM eventos_stripe e WHERE e.pago_id = p.id) || '|' || (SELECT coalesce(sum(intentos), 0) FROM eventos_stripe e WHERE e.pago_id = p.id) FROM pagos p WHERE p.id = ${pagoId}`,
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

// ── US3 · Volver de Stripe: «Verificando el pago» y su resultado (R10, R17) ─────────────────

const RESULTADO = '#resultado-pago';
const rutaResultado = (id, cancelado = false) => `/area-penasagra/pagos/resultado?pago=${id}${cancelado ? '&cancelado=1' : ''}`;
const esConsulta = (id) => (r) => r.url().endsWith(`/api/area/yo/pagos/${id}`);

/** Abre el resultado y espera al título del estado (o al de «No encontramos ese pago»). */
async function abrirResultado(pg, id, cancelado = false) {
  await pg.goto(`${base}${rutaResultado(id, cancelado)}`);
  await pg.waitForSelector(`${RESULTADO}, .area-estado-vacio h2`, { timeout: 15000 });
  return textoDe(pg, `${RESULTADO}, .area-estado-vacio h2`);
}

/** axe y desbordamiento del estado que se ve, a los cuatro anchos, en la misma página. */
async function revisarAnchos(pg, nombre, incidencias) {
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    await revisar(pg, ancho, nombre, incidencias);
  }
}

async function us3Resultado(cuentas) {
  const { marta, nora, rita } = cuentas;
  const incidencias = [];
  // Un pago pendiente: el inicio ofrece «Consultar el estado» (FR-030) y el resultado dice
  // «Verificando el pago» sin activar nada. La clave ficticia hace que la consulta a Stripe
  // falle: el servidor devuelve el estado guardado.
  const pago = sembrarPago(marta);
  const ctx = await contextoConSesion(marta.correo, { viewport: { width: 1440, height: 900 } });
  const pg = await ctx.newPage();
  await pg.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('#pago-pendiente');
  const enlace = await pg.getAttribute('#pago-pendiente ~ .area-enlaces a:has-text("Consultar el estado")', 'href');
  if (enlace !== rutaResultado(pago.id)) fallo(`US3 inicio: «Consultar el estado» lleva a ${enlace}`);
  else ok('US3 el inicio con un pago sin terminar: «Tienes un pago sin terminar» y «Consultar el estado» abre su resultado (FR-030)');
  await revisarAnchos(pg, 'inicio con pago sin terminar', incidencias);
  await pg.setViewportSize({ width: 1440, height: 900 });
  await pg.click('a:has-text("Consultar el estado")');
  await pg.waitForSelector(`${RESULTADO}:has-text("Verificando el pago")`, { timeout: 15000 });
  const vivo = await pg.getAttribute('.area-resultado', 'aria-live');
  const antes = estadoCobro(pago.id);
  if (vivo !== 'polite' || antes !== 'pendiente|0|0|0|0|0') fallo(`US3 verificando: aria-live ${vivo}, estado ${antes}`);
  else ok('US3 «Verificando el pago» en una región aria-live="polite", sin activar nada: el pago sigue pendiente, sin anualidad ni socio');
  await revisarAnchos(pg, 'verificando', incidencias);
  await pg.setViewportSize({ width: 1440, height: 900 });

  // El aviso firmado llega con la página abierta: «Pago confirmado» en menos de 10 s (SC-002).
  const inicio = Date.now();
  await enviarAviso(avisoDeCobro(pago, marta, `evt_verificacion_${sufijo}_us3`));
  await pg.waitForSelector(`${RESULTADO}:has-text("Pago confirmado")`, { timeout: 20000 }).catch(() => null);
  const segundos = (Date.now() - inicio) / 1000;
  const numero = psql(`SELECT lpad(numero::text, 4, '0') FROM socios WHERE cuenta_id = ${marta.id}`);
  const dato = (nombre) => textoDe(pg, `.area-resultado-datos dt:text-is("${nombre}") + dd`).catch(() => '');
  const [visto, vigencia] = [await dato('N.º de socio'), await dato('Vigente hasta')];
  const datos = `${visto} · ${vigencia}`;
  const carnet = await pg.getAttribute('a:has-text("Ver mi carnet")', 'href').catch(() => null);
  const misPagos = await pg.getAttribute('.area-resultado a:has-text("Ver mis pagos")', 'href').catch(() => null);
  if (segundos >= 10 || visto !== numero || !/^\d{2}\/\d{2}\/\d{4}, \d{2}:\d{2}$/.test(vigencia) || carnet !== '/area-penasagra' || misPagos !== '/area-penasagra/pagos')
    fallo(`US3 confirmado: ${segundos.toFixed(1)} s, «${datos}», carnet ${carnet}, pagos ${misPagos}`);
  else ok(`US3 tras el aviso firmado, «Pago confirmado» en ${segundos.toFixed(1)} s con el n.º de socio ${numero}, la vigencia y los enlaces al carnet y a Mis pagos (SC-002)`);
  await revisarAnchos(pg, 'confirmado', incidencias);
  await ctx.close();

  // Sin confirmación: «Sigue pendiente de confirmar» al agotar la espera (reloj simulado).
  const pendiente = sembrarPago(nora);
  const ctxN = await contextoConSesion(nora.correo, { viewport: { width: 1440, height: 900 } });
  const pgN = await ctxN.newPage();
  let consultas = 0;
  pgN.on('request', (r) => esConsulta(pendiente.id)(r) && consultas++);
  await pgN.clock.install();
  await abrirResultado(pgN, pendiente.id);
  const sigue = `${RESULTADO}:has-text("Sigue pendiente de confirmar")`;
  for (let i = 0; i < 15 && !(await pgN.locator(sigue).count()); i++) {
    const respuesta = pgN.waitForResponse(esConsulta(pendiente.id), { timeout: 10000 }).catch(() => null);
    await pgN.clock.fastForward(10_000);
    await respuesta;
    await pgN.waitForTimeout(150);
  }
  const textoSigue = await textoDe(pgN, '.area-resultado').catch(() => '');
  const enlacesSigue = await pgN.locator('.area-resultado a').evaluateAll((as) => as.map((a) => a.getAttribute('href')).join(','));
  if (!textoSigue.includes('Te enviaremos un correo cuando se confirme') || enlacesSigue !== '/area-penasagra/pagos,/area-penasagra' || consultas !== 11)
    fallo(`US3 sigue pendiente: «${textoSigue}», enlaces ${enlacesSigue}, ${consultas} consultas`);
  else ok(`US3 sin confirmación, «Sigue pendiente de confirmar» tras ${consultas} consultas espaciadas, con el correo prometido, Mis pagos y el inicio (FR-027)`);
  await revisarAnchos(pgN, 'sigue pendiente', incidencias);
  await ctxN.close();

  // `cancelado=1`: «Pago no completado», una sola consulta y el pago no cambia (FR-032).
  const ctxC = await contextoConSesion(nora.correo, { viewport: { width: 1440, height: 900 } });
  const pgC = await ctxC.newPage();
  let consultasC = 0;
  pgC.on('request', (r) => esConsulta(pendiente.id)(r) && consultasC++);
  const tituloC = await abrirResultado(pgC, pendiente.id, true);
  await pgC.waitForTimeout(4000);
  const estadoC = estadoCobro(pendiente.id);
  if (tituloC !== 'Pago no completado' || consultasC !== 1 || estadoC !== 'pendiente|0|0|0|0|0') fallo(`US3 cancelado=1: «${tituloC}», ${consultasC} consultas, estado ${estadoC}`);
  else ok('US3 con cancelado=1, «Pago no completado» tras una sola consulta; el pago sigue pendiente y nada se activa (FR-032)');
  await revisarAnchos(pgC, 'no completado', incidencias);

  // El pago de otra cuenta o una dirección sin pago: «No encontramos ese pago» (FR-028).
  const ajeno = await abrirResultado(pgC, pago.id);
  await pgC.goto(`${base}/area-penasagra/pagos/resultado?pago=abc`);
  await pgC.waitForSelector('.area-estado-vacio h2');
  const sinPago = await textoDe(pgC, '.area-estado-vacio h2');
  if (ajeno !== 'No encontramos ese pago' || sinPago !== 'No encontramos ese pago') fallo(`US3 pago ajeno: «${ajeno}», sin pago «${sinPago}»`);
  else ok('US3 el pago de otra cuenta y una dirección sin pago muestran «No encontramos ese pago»');
  await revisarAnchos(pgC, 'no encontrado', incidencias);
  await ctxC.close();

  // Vuelta desde otro origen (Stripe) con la sesión abierta: SameSite=Strict no la impide; sin
  // sesión, se pide entrar y se vuelve a la consulta del mismo pago (FR-031).
  const enlaceStripe = `<a id="volver" href="${base}${rutaResultado(pendiente.id, true)}">Volver</a>`;
  const ctxS = await contextoConSesion(nora.correo);
  const pgS = await ctxS.newPage();
  await pgS.setContent(enlaceStripe);
  await pgS.click('#volver');
  await pgS.waitForSelector(`${RESULTADO}, #acceso-correo`, { timeout: 15000 });
  const conSesion = await textoDe(pgS, `${RESULTADO}, #acceso-correo`);
  await ctxS.close();
  const ctxV = await nuevoContexto();
  const pgV = await ctxV.newPage();
  await pgV.setContent(enlaceStripe);
  await pgV.click('#volver');
  await pgV.waitForSelector('#acceso-correo', { timeout: 15000 });
  const destino = new URL(pgV.url()).searchParams.get('destino');
  await pgV.fill('#acceso-correo', nora.correo);
  await pgV.fill('#acceso-password', PASSWORD);
  await pgV.click('form.area-formulario button[type="submit"]');
  await pgV.waitForSelector(RESULTADO, { timeout: 15000 }).catch(() => null);
  const vuelta = pgV.url().replace(base, '');
  const tituloV = await textoDe(pgV, RESULTADO).catch(() => '');
  await ctxV.close();
  if (conSesion !== 'Pago no completado' || destino !== rutaResultado(pendiente.id, true) || vuelta !== rutaResultado(pendiente.id, true) || tituloV !== 'Pago no completado')
    fallo(`US3 vuelta desde otro origen: con sesión «${conSesion}», destino ${destino}, vuelta ${vuelta} «${tituloV}»`);
  else ok('US3 al volver desde otro origen, con sesión se ve el resultado (SameSite=Strict no lo impide) y sin ella se pide entrar y se vuelve a la consulta del mismo pago (FR-031)');

  // Una renovación sin terminar: el inicio la ofrece junto al carnet (FR-030, US3.5).
  hacerSocio(rita.id);
  const renovacion = sembrarPago(rita, 'cuota_renovacion');
  const ctxR = await contextoConSesion(rita.correo, { viewport: { width: 1440, height: 900 } });
  const pgR = await ctxR.newPage();
  await pgR.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
  await pgR.waitForSelector('.area-carnet', { timeout: 15000 }).catch(() => null);
  const enlaceR = await pgR.getAttribute('#pago-pendiente ~ .area-enlaces a:has-text("Consultar el estado")', 'href').catch(() => null);
  const carnetR = await pgR.locator('.area-carnet').count();
  if (enlaceR !== rutaResultado(renovacion.id) || carnetR !== 1) fallo(`US3 renovación: enlace ${enlaceR}, ${carnetR} carnets`);
  else ok('US3 una renovación sin terminar: el inicio muestra el carnet y «Consultar el estado» de ese pago (FR-030)');
  await revisarAnchos(pgR, 'inicio renovando', incidencias);
  await ctxR.close();

  if (incidencias.length) fallo(`US3 a 360–1440 px: ${incidencias.join(' | ')}`);
  else ok(`US3 inicio y resultado (verificando, confirmado, sigue pendiente, no completado y no encontrado) a ${ANCHOS.join(', ')} px: axe 0 incumplimientos A/AA y sin desbordamiento`);
}

// ── US4 · Renovar sin perder días (R8, SC-005) ──────────────────────────────────────────────

const fechaMadrid = (expresion) => psql(`SELECT to_char((${expresion}) AT TIME ZONE 'Europe/Madrid', 'DD/MM/YYYY, HH24:MI')`);

async function us4Renovacion(sofia) {
  const socio = hacerSocio(sofia.id);
  const finVigente = `(SELECT fin FROM anualidades WHERE socio_id = ${socio} ORDER BY id LIMIT 1)`;
  const numero = psql(`SELECT lpad(numero::text, 4, '0') FROM socios WHERE id = ${socio}`);
  // El resumen dice cuándo empezaría la anualidad nueva: al terminar la vigente (US4.3).
  const ctx = await contextoConSesion(sofia.correo, { viewport: { width: 1440, height: 900 } });
  const pg = await abrirMembresia(ctx);
  await pg.check('#modalidad-base');
  await pg.waitForSelector('.area-pago-resumen');
  const empieza = await textoDe(pg, '.area-pago-resumen dt:text-is("Empieza") + dd');
  const conceptoR = await textoDe(pg, '.area-pago-resumen dt:text-is("Concepto") + dd');
  const esperado = `El ${fechaMadrid(finVigente)}, cuando termina tu anualidad vigente.`;
  if (empieza !== esperado || conceptoR !== 'Cuota anual de socio · Base · Renovación') fallo(`US4 resumen: «${conceptoR}», «${empieza}» (esperado «${esperado}»)`);
  else ok(`US4 el resumen de un socio vigente: «${conceptoR}» y «${empieza}» (US4.3)`);

  // Tras el aviso firmado, el resultado muestra la vigencia nueva y el mismo número (US4.1).
  const pago = sembrarPago(sofia, 'cuota_renovacion');
  await enviarAviso(avisoDeCobro(pago, sofia, `evt_verificacion_${sufijo}_us4`));
  const titulo = await abrirResultado(pg, pago.id);
  const dato = (nombre) => textoDe(pg, `.area-resultado-datos dt:text-is("${nombre}") + dd`).catch(() => '');
  const [visto, vigencia] = [await dato('N.º de socio'), await dato('Vigente hasta')];
  const nueva = psql(`SELECT (a.inicio = ${finVigente})::text || '|' || to_char(a.fin AT TIME ZONE 'Europe/Madrid', 'DD/MM/YYYY, HH24:MI') || '|' || (SELECT count(*) FROM socios WHERE cuenta_id = ${sofia.id}) FROM anualidades a WHERE a.pago_id = ${pago.id}`);
  const plantilla = confirmacionDe(pago.id);
  await ctx.close();
  const [encadenada, finNueva, socios] = nueva.split('|');
  if (titulo !== 'Pago confirmado' || visto !== numero || encadenada !== 'true' || vigencia !== finNueva || socios !== '1' || plantilla !== 'cuota_renovacion')
    fallo(`US4 renovación: «${titulo}», n.º ${visto} (era ${numero}), encadenada ${encadenada}, vigente hasta «${vigencia}» (anualidad ${finNueva}), ${socios} socios, correo ${plantilla}`);
  else ok(`US4 tras el aviso, «Pago confirmado» con el mismo n.º ${numero} y la vigencia nueva (${vigencia}); la anualidad empieza en el fin exacto de la vigente y el correo es «cuota_renovacion» (SC-005)`);
}

// ── US5 · Mis pagos y los recibos (FR-038, FR-039) ──────────────────────────────────────────

const RECIBO = 'https://pay.stripe.com/receipts/verificacion-015';

/** 22 pagos cerrados, uno por hora hacia atrás, y uno cobrado (en revisión) con su recibo. */
function sembrarHistorial(cuenta) {
  psql(
    `INSERT INTO pagos (cuenta_id, plan_id, finalidad, renovacion, importe_centimos, estado, modo_real, stripe_price_id, clave_idempotencia, creado_en) SELECT ${cuenta.id}, p.id, 'cuota_alta', 'manual', 2000, (ARRAY['expirado', 'cancelado', 'fallido'])[1 + n % 3], false, ${literal(PRECIO)}, ${literal(`pago-verificacion-${sufijo}-lista-`)} || n, now() - make_interval(hours => n + 1) FROM planes_socio p, generate_series(1, 22) n WHERE p.codigo = 'base'`,
  );
  return Number(
    psql(
      `INSERT INTO pagos (cuenta_id, plan_id, finalidad, renovacion, importe_centimos, cobrado_centimos, estado, modo_real, stripe_price_id, clave_idempotencia, pagado_en, url_recibo) SELECT ${cuenta.id}, id, 'cuota_alta', 'manual', 2000, 2000, 'pagado', false, ${literal(PRECIO)}, ${literal(`pago-verificacion-${sufijo}-recibo`)}, now(), ${literal(RECIBO)} FROM planes_socio WHERE codigo = 'base' RETURNING id`,
    ).split('\n')[0],
  );
}

async function us5MisPagos({ teo, uma }) {
  const incidencias = [];
  const cobrado = sembrarHistorial(teo);
  const ctx = await contextoConSesion(teo.correo, { viewport: { width: 1440, height: 900 } });
  const pg = await ctx.newPage();
  // Se llega desde el resumen del perfil del inicio (R17).
  await pg.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
  await pg.click('.area-resumen a:has-text("Mis pagos")');
  await pg.waitForSelector('.area-pago-fila', { timeout: 15000 });
  const filas = await pg.locator('.area-pago-fila').count();
  const rango = await textoDe(pg, '.area-mis-pagos-rango');
  const primera = await textoDe(pg, '.area-pago-fila:first-child dt:text-is("Estado") + dd');
  const recibo = pg.locator('.area-pago-fila:first-child a:has-text("Ver recibo")');
  const atributos = (await recibo.count()) ? await recibo.evaluate((a) => [a.getAttribute('href'), a.target, a.rel].join(' ')) : '';
  const estados = await pg.locator('.area-pago-fila dt:text-is("Estado") + dd').allTextContents();
  const cuerpo = await pg.textContent('main');
  if (!pg.url().endsWith('/area-penasagra/pagos') || filas !== 20 || rango !== 'Pagos 1–20 de 23' || primera !== 'Pagado · en revisión' || atributos !== `${RECIBO} _blank noopener noreferrer` || /factura/i.test(cuerpo ?? ''))
    fallo(`US5 lista: ${pg.url()}, ${filas} filas, «${rango}», primero «${primera}», recibo «${atributos}»`);
  else ok(`US5 Mis pagos desde el inicio: 20 de 23 pagos del más reciente al más antiguo (${[...new Set(estados)].join(', ')}) y «Ver recibo» en otra pestaña con rel="noopener noreferrer", sin la palabra «factura» (FR-038, FR-039)`);
  await revisarAnchos(pg, 'mis pagos', incidencias);

  // Página siguiente: los 3 más antiguos y el foco en el título de la lista.
  await pg.setViewportSize({ width: 1440, height: 900 });
  await pg.click('button:has-text("Más antiguos")');
  await pg.waitForFunction(() => document.querySelector('.area-mis-pagos-rango')?.textContent === 'Pagos 21–23 de 23', null, { timeout: 15000 }).catch(() => null);
  const filas2 = await pg.locator('.area-pago-fila').count();
  const foco = await pg.evaluate(() => document.activeElement?.id);
  const antiguos = await pg.locator('button:has-text("Más antiguos")').isDisabled();
  if (filas2 !== 3 || foco !== 'historial-pagos' || !antiguos) fallo(`US5 paginación: ${filas2} filas, foco en «${foco}», «Más antiguos» ${antiguos ? 'deshabilitado' : 'activo'}`);
  else ok('US5 paginación: «Más antiguos» muestra los 3 restantes, deja el foco en el título de la lista y se deshabilita en la última página');
  await ctx.close();

  // Sin pagos: «Aún no has hecho ningún pago» con el enlace a Mi membresía.
  const ctxU = await contextoConSesion(uma.correo, { viewport: { width: 1440, height: 900 } });
  const pgU = await ctxU.newPage();
  await pgU.goto(`${base}/area-penasagra/membresia`, { waitUntil: 'networkidle' });
  await pgU.click('.area-membresia-estado a:has-text("Ver mis pagos")');
  await pgU.waitForSelector('.area-estado-vacio', { timeout: 15000 });
  const vacio = await textoDe(pgU, '.area-estado-vacio');
  const enlace = await pgU.getAttribute('.area-estado-vacio a.button', 'href');
  if (!vacio.includes('Aún no has hecho ningún pago') || enlace !== '/area-penasagra/membresia') fallo(`US5 vacía: «${vacio}», enlace ${enlace}`);
  else ok('US5 desde Mi membresía, una cuenta sin pagos ve «Aún no has hecho ningún pago» con el enlace a Mi membresía');
  await revisarAnchos(pgU, 'mis pagos vacía', incidencias);
  await ctxU.close();
  if (cobrado <= 0) fallo('US5 no se sembró el pago con recibo');
  if (incidencias.length) fallo(`US5 a 360–1440 px: ${incidencias.join(' | ')}`);
  else ok(`US5 Mis pagos con pagos y vacía a ${ANCHOS.join(', ')} px: axe 0 incumplimientos A/AA y sin desbordamiento`);
}

// ── US6 · Pago sin terminar: continuar o anular (P26, FR-033, FR-034, SC-009) ────────────────

const ANULAR = 'Anularlo';
const CONFIRMAR = 'Anular el pago';
const esAnulacion = (id) => (r) => r.method() === 'POST' && new URL(r.url()).pathname === `/api/area/yo/pagos/${id}/anular`;
const auditoriaDe = (pagoId) =>
  psql(`SELECT accion || ':' || actor_tipo || ':' || coalesce(datos->>'causa', '-') FROM auditoria WHERE entidad = 'pago' AND entidad_id = ${literal(pagoId)} ORDER BY id`)
    .split('\n')
    .filter(Boolean);

async function us6PagoAbierto({ vera, xavi }) {
  const incidencias = [];
  const pago = sembrarPago(vera);
  const ctx = await contextoConSesion(vera.correo, { viewport: { width: 1440, height: 900 } });
  const pg = await abrirMembresia(ctx);
  let anulaciones = 0;
  pg.on('request', (r) => esAnulacion(pago.id)(r) && anulaciones++);

  // Mi membresía con el pago abierto: sus datos y las dos acciones, a los cuatro anchos.
  await pg.waitForSelector('#pago-sin-terminar');
  const aviso = await textoDe(pg, '.area-pago-aviso');
  const acciones = (await pg.locator('.area-pago-aviso .area-pago-acciones button').allTextContents()).map((t) => t.trim());
  const consultar = await pg.getAttribute('.area-pago-aviso a.text-link:has-text("Consultar el estado")', 'href').catch(() => null);
  if (!aviso.includes('Cuota anual de socio · Base · Alta · 20,00 €') || acciones.join('|') !== 'Continuar el pago|Anularlo' || consultar !== rutaResultado(pago.id))
    fallo(`US6 Mi membresía con el pago abierto: «${aviso}», acciones ${acciones.join('|')}, consultar ${consultar}`);
  else ok('US6 Mi membresía con el pago abierto: concepto e importe, «Continuar el pago», «Anularlo» y «Consultar el estado» (FR-033)');
  await revisarAnchos(pg, 'Mi membresía con el pago abierto', incidencias);

  // El diálogo «Anularlo» abierto, a los cuatro anchos; Esc lo cierra sin anular nada.
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    await pg.click(`.area-pago-acciones button:has-text("${ANULAR}")`);
    await pg.waitForSelector('.area-dialogo');
    await revisar(pg, ancho, 'diálogo «Anularlo»', incidencias);
    await pg.keyboard.press('Escape');
    await pg.waitForSelector('.area-dialogo', { state: 'detached' });
  }
  await pg.setViewportSize({ width: 1440, height: 900 });

  // Con el teclado: el foco entra en el diálogo, no sale con Tab ni Mayús+Tab, Esc cierra y vuelve
  // a «Anularlo». Cerrar no envía nada.
  await pg.focus(`.area-pago-acciones button:has-text("${ANULAR}")`);
  await pg.keyboard.press('Enter');
  await pg.waitForSelector('.area-dialogo');
  const titulo = await textoDe(pg, '.area-dialogo h2');
  const dentro = [await pg.evaluate(() => Boolean(document.activeElement?.closest('.area-dialogo')))];
  for (let i = 0; i < 5; i++) {
    await pg.keyboard.press(i % 2 ? 'Shift+Tab' : 'Tab');
    dentro.push(await pg.evaluate(() => Boolean(document.activeElement?.closest('.area-dialogo'))));
  }
  await pg.keyboard.press('Escape');
  await pg.waitForSelector('.area-dialogo', { state: 'detached' });
  const vuelta = await pg.evaluate((texto) => document.activeElement?.textContent?.trim() === texto, ANULAR);
  if (titulo !== '¿Anular este pago?' || dentro.includes(false) || !vuelta || anulaciones !== 0 || pagosDe(vera.id).join() !== `pendiente:${pago.sesion}`)
    fallo(`US6 diálogo con el teclado: «${titulo}», foco dentro ${dentro}, vuelta ${vuelta}, ${anulaciones} anulaciones, pagos ${pagosDe(vera.id).join()}`);
  else ok('US6 «¿Anular este pago?» con el teclado: el foco no sale del diálogo, Esc cierra y vuelve a «Anularlo», y cerrar no anula nada');

  // «Continuar el pago» abre la misma página de Stripe del pago, sin crear otro (FR-033). La
  // página de Stripe la responde `page.route`: el navegador no sale del equipo.
  const destino = `https://checkout.stripe.com/c/pay/${pago.sesion}`;
  simuladas.add(destino);
  await pg.route('https://checkout.stripe.com/**', (r) => r.fulfill({ contentType: 'text/html; charset=utf-8', body: '<!doctype html><html lang="es"><title>Stripe simulado</title><p>Stripe simulado</p></html>' }));
  await Promise.all([pg.waitForURL(destino, { timeout: 15000 }), pg.click('.area-pago-acciones button:has-text("Continuar el pago")')]);
  const trasContinuar = pagosDe(vera.id);
  await pg.unroute('https://checkout.stripe.com/**');
  if (pg.url() !== destino || trasContinuar.join() !== `pendiente:${pago.sesion}`) fallo(`US6 «Continuar el pago»: ${pg.url()}, pagos ${trasContinuar.join()}`);
  else ok('US6 «Continuar el pago» abre la misma página de Stripe del pago sembrado, sin crear otro pago (FR-033)');

  // Con la sesión ficticia, Stripe rechaza la clave al cerrarla: el error se anuncia en el diálogo,
  // el botón pasa a «Reintentar» y el pago sigue abierto (FR-034).
  await pg.goto(`${base}/area-penasagra/membresia`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('#pago-sin-terminar');
  await pg.click(`.area-pago-acciones button:has-text("${ANULAR}")`);
  await pg.click(`.area-dialogo button:has-text("${CONFIRMAR}")`);
  await pg.waitForSelector('.area-dialogo .error-message[role="alert"]', { timeout: 60000 });
  const error = await textoDe(pg, '.area-dialogo .error-message');
  const reintentar = await textoDe(pg, '.area-dialogo .area-dialogo-botones button:not(.secondary)');
  await revisar(pg, 1440, 'diálogo con el error', incidencias);
  const trasError = pagosDe(vera.id);
  if (error !== 'No se ha podido anular el pago. Inténtalo de nuevo.' || reintentar !== 'Reintentar' || trasError.join() !== `pendiente:${pago.sesion}`)
    fallo(`US6 Stripe rechaza la clave al anular: «${error}», botón «${reintentar}», pagos ${trasError.join()}`);
  else ok(`US6 Stripe rechaza la clave ficticia al anular: «${error}» en el diálogo con «Reintentar», y el pago sigue abierto (FR-034)`);
  await pg.click('.area-dialogo button:has-text("Volver")');
  await pg.waitForSelector('.area-dialogo', { state: 'detached' });

  // Anular en dos pulsaciones (SC-009). Stripe no es real aquí: justo antes de que la petición
  // llegue al servidor, el script retira la sesión del pago, y el servidor lo anula sin llamar a
  // Stripe, como hace con un pago que Stripe no llegó a abrir. El cierre en Stripe se prueba con
  // el doble (pytest) y en modo de pruebas (T101–T103).
  await pg.route('**/api/area/yo/pagos/*/anular', async (r) => {
    psql(`UPDATE pagos SET stripe_checkout_id = NULL WHERE id = ${pago.id}`);
    await r.continue();
  });
  let pulsaciones = 0;
  await pg.click(`.area-pago-acciones button:has-text("${ANULAR}")`);
  pulsaciones++;
  await pg.click(`.area-dialogo button:has-text("${CONFIRMAR}")`);
  pulsaciones++;
  await pg.waitForSelector('.area-aviso-anulacion .success-message', { timeout: 30000 });
  await pg.waitForSelector('#modalidad-base:not([disabled])', { timeout: 15000 });
  await pg.unroute('**/api/area/yo/pagos/*/anular');
  const anunciado = await textoDe(pg, '.area-aviso-anulacion .success-message');
  const enfocado = await pg.evaluate(() => Boolean(document.activeElement?.closest('.area-aviso-anulacion')));
  const sinAviso = await pg.locator('#pago-sin-terminar').count();
  const trasAnular = pagosDe(vera.id);
  const auditado = auditoriaDe(pago.id);
  await revisar(pg, 1440, 'Mi membresía tras anular', incidencias);
  if (pulsaciones !== 2 || anunciado !== 'Pago anulado. Ya puedes empezar otro.' || !enfocado || sinAviso || trasAnular.join() !== 'cancelado:-' || !auditado.includes('pago.anulado:cuenta:anulacion'))
    fallo(`US6 anular: ${pulsaciones} pulsaciones, «${anunciado}», foco ${enfocado}, aviso ${sinAviso}, pagos ${trasAnular.join()}, auditoría ${auditado.join(',')}`);
  else ok(`US6 «Anularlo» en ${pulsaciones} pulsaciones: «${anunciado}» anunciado y con el foco, el pago queda cancelado y auditado (pago.anulado, causa anulación) y las modalidades vuelven (SC-009)`);

  // «En el acto»: el servidor acepta empezar otro pago sin «Ya tienes un pago sin terminar».
  await pg.click('label[for="modalidad-base"]');
  await pg.click('button[type="submit"]:has-text("Continuar al pago")');
  await pg.waitForSelector('.area-pago .error-message[role="alert"]', { timeout: 60000 });
  const nuevo = await textoDe(pg, '.area-pago .error-message');
  const trasNuevo = pagosDe(vera.id);
  if (nuevo !== 'No se ha podido iniciar el pago. Inténtalo de nuevo.' || trasNuevo.length !== 2 || !/^(fallido|pendiente):-$/.test(trasNuevo[1]))
    fallo(`US6 empezar otro tras anular: «${nuevo}», pagos ${trasNuevo.join(',')}`);
  else ok('US6 tras anular se puede empezar otro en el acto: el servidor crea el pago nuevo y solo Stripe rechaza la clave ficticia (SC-009)');
  await ctx.close();

  // El inicio y el resultado con `cancelado=1` ofrecen las mismas acciones (FR-030, FR-032).
  const otro = sembrarPago(xavi);
  const ctxX = await contextoConSesion(xavi.correo, { viewport: { width: 1440, height: 900 } });
  const pgX = await ctxX.newPage();
  await pgX.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
  await pgX.waitForSelector('#pago-pendiente ~ .area-pago-acciones button', { timeout: 15000 });
  const enInicio = (await pgX.locator('#pago-pendiente ~ .area-pago-acciones button').allTextContents()).map((t) => t.trim());
  const consultarInicio = await pgX.getAttribute('#pago-pendiente ~ .area-enlaces a.text-link:has-text("Consultar el estado")', 'href').catch(() => null);
  const tituloR = await abrirResultado(pgX, otro.id, true);
  await pgX.waitForSelector('.area-resultado .area-pago-acciones button', { timeout: 15000 });
  const enResultado = (await pgX.locator('.area-resultado .area-pago-acciones button').allTextContents()).map((t) => t.trim());
  await ctxX.close();
  if (enInicio.join('|') !== 'Continuar el pago|Anularlo' || consultarInicio !== rutaResultado(otro.id) || tituloR !== 'Pago no completado' || enResultado.join('|') !== 'Continuar el pago|Anularlo')
    fallo(`US6 inicio y resultado: inicio ${enInicio.join('|')} (${consultarInicio}), «${tituloR}» ${enResultado.join('|')}`);
  else ok('US6 el inicio y «Pago no completado» ofrecen «Continuar el pago» y «Anularlo» con el pago abierto (FR-030, FR-032)');

  if (incidencias.length) fallo(`US6 a 360–1440 px: ${incidencias.join(' | ')}`);
  else ok(`US6 Mi membresía con el pago abierto y el diálogo «Anularlo» a ${ANCHOS.join(', ')} px, el error y la vuelta tras anular: axe 0 incumplimientos A/AA y sin desbordamiento`);
}

// ── US7 · Panel: cuotas y pagos, ficha, CSV, incidencias y resumen (FR-041–FR-046, R18) ─────

const RUTA_PAGOS = '/admin/area-penasagra/pagos';
const RUTA_INCIDENCIAS = '/admin/area-penasagra/incidencias';
const CABECERA_CSV = 'Creado;Cobrado el;Persona;N.º de socio;Modalidad;Concepto;Renovación;Importe esperado (€);Importe cobrado (€);Reembolsado (€);Estado;Incidencia abierta;Referencia de la operación';

/** Contexto con la sesión del panel abierta por la API (el administrador de la verificación). */
async function contextoPanel(opciones = {}) {
  const ctx = await nuevoContexto(opciones);
  const r = await ctx.request.post(`${base}/api/login`, { headers: { Origin: origen }, data: { username: ADMIN, password: process.env.ADMIN_PASSWORD } });
  if (r.status() !== 200) throw Error(`el panel no deja entrar (${r.status()})`);
  return ctx;
}

/** Espera a que el rango de la paginación diga el total pedido («de N» o «Sin resultados»). */
async function esperarRango(pg, total) {
  const esperado = total ? `de ${total}` : 'Sin resultados';
  await pg.waitForFunction((t) => (document.querySelector('.area-admin-paginacion .table-total')?.textContent ?? '').trim().endsWith(t), esperado, { timeout: 10000 });
}

/** Cambia algo en la lista, espera la respuesta de la API y a que el rango la refleje. */
async function esperarLista(pg, accion) {
  const respuesta = pg.waitForResponse((r) => r.url().includes('/api/admin/area/pagos?') && r.request().method() === 'GET');
  await accion();
  const { total } = await (await respuesta).json();
  await esperarRango(pg, total);
  return total;
}

const filasPagos = (pg) =>
  pg.locator('.area-admin-pagos tbody tr').evaluateAll((trs) =>
    trs.map((tr) => ({
      id: tr.querySelector('td:first-child a')?.getAttribute('href')?.split('/').pop(),
      persona: tr.querySelector('td:nth-child(2) strong')?.textContent?.trim(),
      estado: tr.querySelector('.status-pill')?.textContent?.trim(),
      alerta: Boolean(tr.querySelector('.area-admin-alerta')),
      importe: (tr.querySelector('td:nth-child(6)')?.textContent ?? '').replace(/\s+/g, ' ').trim(),
    })),
  );

const deLaPasada = (condicion = 'true') => Number(psql(`SELECT count(*) FROM pagos p JOIN cuentas c ON c.id = p.cuenta_id WHERE c.correo LIKE ${patron} AND ${condicion}`));
const enfocadoEnDialogo = (pg) => pg.evaluate(() => Boolean(document.activeElement?.closest('.area-dialogo')));

async function us7Panel({ lucia, uma }) {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) {
    fallo('US7 panel: faltan ADMIN_USUARIO y ADMIN_PASSWORD (el administrador de la verificación)');
    return;
  }
  // Un cobro que no coincide (pagado sin anualidad: «en revisión») con su incidencia abierta, de
  // una persona cuyo nombre una hoja de cálculo tomaría por fórmula (FR-043).
  psql(`UPDATE cuentas SET nombre = '=HIPERVINCULO("x")' WHERE id = ${uma.id}`);
  const revision = sembrarPago(uma);
  psql(`UPDATE pagos SET estado = 'pagado', cobrado_centimos = 2500, pagado_en = now(), stripe_payment_intent_id = ${literal(`pi_test_verificacion_${sufijo}_${revision.id}`)} WHERE id = ${revision.id}`);
  const incidencia = Number(psql(`INSERT INTO incidencias_pago (cuenta_id, pago_id, tipo, detalle, datos) VALUES (${uma.id}, ${revision.id}, 'importe', 'Stripe cobró 25,00 € y se esperaban 20,00 €.', '{"esperado": 2000, "recibido": 2500}') RETURNING id`).split('\n')[0]);
  const pagoLucia = Number(psql(`SELECT id FROM pagos WHERE cuenta_id = ${lucia.id} AND estado = 'pagado' ORDER BY id LIMIT 1`));
  const socioLucia = Number(psql(`SELECT id FROM socios WHERE cuenta_id = ${lucia.id}`));
  const panel = await contextoPanel({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
  await panel.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: origen });
  const pg = await panel.newPage();
  const vistas = [];

  // Escenarios 1, 2 y 7: búsqueda y filtros con el total de la base, la dirección que los
  // conserva y ninguna acción que cree, cobre o cambie un pago.
  await pg.goto(`${base}${RUTA_PAGOS}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-pagos, .admin-empty', { timeout: 15000 });
  const problemas = [];
  const porTexto = await esperarLista(pg, () => pg.fill('input[aria-label="Buscar pagos"]', sufijo));
  if (porTexto !== deLaPasada()) problemas.push(`búsqueda: API ${porTexto}, base ${deLaPasada()}`);
  const cobrados = await esperarLista(pg, () => pg.selectOption('label:has-text("Estado") select', 'cobrado'));
  const cobradosBase = deLaPasada("p.estado IN ('pagado', 'reembolsado_parcial', 'reembolsado', 'disputado')");
  if (cobrados !== cobradosBase || (await filasPagos(pg)).length !== Math.min(cobrados, 25)) problemas.push(`cobrados: API ${cobrados}, base ${cobradosBase}`);
  await esperarLista(pg, () => pg.selectOption('label:has-text("Estado") select', ''));
  const conIncidencia = await esperarLista(pg, () => pg.selectOption('label:has-text("Incidencias") select', 'true'));
  const conIncidenciaBase = deLaPasada("EXISTS (SELECT 1 FROM incidencias_pago i WHERE i.pago_id = p.id AND i.estado = 'abierta')");
  const filaRevision = (await filasPagos(pg)).find((f) => f.id === String(revision.id));
  if (conIncidencia !== conIncidenciaBase || !filaRevision?.alerta || filaRevision.estado !== 'Pagado · en revisión' || !filaRevision.importe.includes('Cobrado: 25,00 €')) problemas.push(`con incidencia: API ${conIncidencia}, base ${conIncidenciaBase}, fila ${JSON.stringify(filaRevision)}`);
  const direccion = new URL(pg.url());
  await pg.reload({ waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-pagos', { timeout: 10000 });
  const tras = [await pg.inputValue('input[aria-label="Buscar pagos"]'), await pg.inputValue('label:has-text("Incidencias") select')];
  if (direccion.searchParams.get('q') !== sufijo || direccion.searchParams.get('con_incidencia') !== 'true' || tras.join('|') !== `${sufijo}|true`) problemas.push(`dirección ${direccion.search} → ${tras.join('|')}`);
  const escritura = await pg.locator('.area-admin-pagos :is(button, input, select, textarea)').count();
  const accionesProhibidas = await pg.locator('main :text-matches("Nuevo pago|Marcar como cobrado|Registrar pago|Editar importe", "i")').count();
  if (escritura || accionesProhibidas) problemas.push(`acciones de escritura en la tabla: ${escritura}, textos prohibidos: ${accionesProhibidas}`);
  if (problemas.length) fallo(`US7 listado:\n  ${problemas.join('\n  ')}`);
  else ok(`US7 «Cuotas y pagos»: búsqueda (${porTexto}), «Cobrados» (${cobrados}) y «Con incidencia abierta» (${conIncidencia}) con el mismo total que la base; la fila en revisión lleva la alerta y «Cobrado: 25,00 €»; la dirección ${direccion.search} conserva los filtros al recargar; ninguna acción de escritura (US7.1, US7.2, US7.7)`);

  // Escenario 3: ficha del pago con las referencias de Stripe, la anualidad y los avisos.
  await pg.goto(`${base}${RUTA_PAGOS}/${pagoLucia}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-ficha', { timeout: 15000 });
  const refs = await pg.locator('.area-admin-referencias code').allTextContents();
  const enlaceSocio = await pg.getAttribute('.area-admin-membresia a', 'href');
  const avisos = await pg.locator('.area-admin-avisos code').allTextContents();
  const botonesFicha = (await pg.locator('.area-admin-ficha button').allTextContents()).map((t) => t.trim());
  await pg.click('.area-admin-referencias button[aria-label="Copiar la referencia de la operación de pago"]');
  await pg.waitForFunction(() => (document.querySelector('.area-admin-aviso-copia')?.textContent ?? '').length > 0);
  const avisoCopia = await textoDe(pg, '.area-admin-aviso-copia');
  const copiado = await pg.evaluate(() => navigator.clipboard.readText());
  const textoFicha = await textoDe(pg, '.area-admin-ficha');
  const pi = `pi_test_verificacion_${sufijo}_${pagoLucia}`;
  if (!refs.includes(pi) || !refs.includes(`cs_test_verificacion_${sufijo}_${lucia.id}`) || enlaceSocio !== `/admin/area-penasagra/socios/${socioLucia}` || !avisos.includes('checkout.session.completed') || botonesFicha.some((b) => b !== 'Copiar') || copiado !== pi || avisoCopia !== 'Referencia de la operación de pago copiada.' || /whsec_|sk_test_|sk_live_/.test(textoFicha))
    fallo(`US7 ficha: refs ${refs.join(', ')}, socio ${enlaceSocio}, avisos ${avisos.join(', ')}, botones ${botonesFicha.join('|')}, copiado «${copiado}» «${avisoCopia}»`);
  else ok(`US7 ficha del pago n.º ${pagoLucia}: PaymentIntent, sesión y precio con «Copiar» (al portapapeles y anunciado), la anualidad enlazada al socio, el aviso checkout.session.completed y ningún botón que no sea «Copiar» ni ningún secreto (US7.3)`);

  // Escenario 5: exportación con confirmación, descargada y leída.
  await pg.goto(`${base}${RUTA_PAGOS}?q=${sufijo}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-pagos', { timeout: 15000 });
  await esperarRango(pg, porTexto);
  await pg.click('button:has-text("Exportar CSV")');
  await pg.waitForSelector('.area-dialogo');
  const avisoExportar = await textoDe(pg, '.area-dialogo');
  const dialogo = [];
  await pg.setViewportSize({ width: 360, height: 800 });
  await revisar(pg, 360, 'diálogo de exportación', dialogo);
  await pg.setViewportSize({ width: 1440, height: 900 });
  const [descarga] = await Promise.all([pg.waitForEvent('download'), pg.click('.area-dialogo button:has-text("Exportar")')]);
  await pg.waitForSelector('.area-dialogo', { state: 'detached' });
  const bytes = readFileSync(await descarga.path());
  const lineas = bytes.toString('utf8').replace(/^\uFEFF/, '').split('\r\n').filter(Boolean);
  const filaFormula = lineas.find((l) => l.endsWith(`;${revision.sesion}`)) ?? '';
  const auditoria = psql(`SELECT datos::text FROM auditoria WHERE accion = 'pagos.exportados' AND creado_en >= ${literal(inicioPasada)}::timestamp AT TIME ZONE 'UTC' ORDER BY id DESC LIMIT 1`);
  const exportaciones = Number(psql(`SELECT count(*) FROM auditoria WHERE accion = 'pagos.exportados' AND creado_en >= ${literal(inicioPasada)}::timestamp AT TIME ZONE 'UTC'`));
  const csv = [];
  if (!avisoExportar.includes(`El archivo llevará ${porTexto} pagos con los filtros actuales`) || dialogo.length) csv.push(`diálogo «${avisoExportar}» ${dialogo.join(' ')}`);
  if (!/^pagos-\d{4}-\d{2}-\d{2}\.csv$/.test(descarga.suggestedFilename())) csv.push(`nombre ${descarga.suggestedFilename()}`);
  if (bytes[0] !== 0xef || bytes[1] !== 0xbb || bytes[2] !== 0xbf) csv.push('sin BOM');
  if (lineas[0] !== CABECERA_CSV || lineas.length !== porTexto + 1) csv.push(`cabecera «${lineas[0]}», ${lineas.length - 1} filas de ${porTexto}`);
  if (!/;"?'=HIPERVINCULO\(/.test(filaFormula) || !filaFormula.includes(';Pagado · en revisión;Sí;')) csv.push(`fila de la fórmula: «${filaFormula}»`);
  if (exportaciones !== 1 || !auditoria.includes('"busqueda": true') || !auditoria.includes(`"filas": ${porTexto}`) || auditoria.includes(sufijo)) csv.push(`auditoría ${exportaciones}: ${auditoria}`);
  if (csv.length) fallo(`US7 exportación:\n  ${csv.join('\n  ')}`);
  else ok(`US7 exportación tras confirmar (axe 0 en el diálogo a 360 px): ${descarga.suggestedFilename()} con BOM, cabecera y ${porTexto} filas; la persona «=HIPERVINCULO…» lleva el apóstrofo; un único «pagos.exportados» con busqueda: true y sin el texto buscado (US7.5)`);

  // Escenario 6: «Incidencias» con el diálogo «Resolver» a cuatro anchos (foco atrapado y Esc)…
  const filaIncidencia = `.area-admin-incidencias tr:has(a[href="${RUTA_PAGOS}/${revision.id}"])`;
  const foco = [];
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    await pg.goto(`${base}${RUTA_INCIDENCIAS}?estado=abierta`, { waitUntil: 'networkidle' });
    await pg.waitForSelector(filaIncidencia, { timeout: 15000 });
    await revisar(pg, ancho, 'incidencias', vistas);
    await pg.click(`${filaIncidencia} button:has-text("Resolver")`);
    await pg.waitForSelector('.area-dialogo');
    await revisar(pg, ancho, 'diálogo «Resolver»', vistas);
    let dentro = await enfocadoEnDialogo(pg);
    for (let i = 0; i < 5; i++) {
      await pg.keyboard.press(i % 2 ? 'Shift+Tab' : 'Tab');
      dentro &&= await enfocadoEnDialogo(pg);
    }
    await pg.keyboard.press('Escape');
    await pg.waitForSelector('.area-dialogo', { state: 'detached' });
    const vuelta = await pg.evaluate(() => document.activeElement?.textContent?.trim());
    if (!dentro || vuelta !== 'Resolver') foco.push(`${ancho}px: foco dentro ${dentro}, al cerrar «${vuelta}»`);
  }
  // …y resuelta con su nota: el pago no cambia ni se concede nada.
  await pg.setViewportSize({ width: 1440, height: 900 });
  await pg.click(`${filaIncidencia} button:has-text("Resolver")`);
  await pg.waitForSelector('.area-dialogo');
  await pg.click('.area-dialogo button:has-text("Marcar como resuelta")');
  await pg.waitForSelector('#nota-incidencia-error');
  const errorNota = await textoDe(pg, '#nota-incidencia-error');
  const sinEnviar = psql(`SELECT estado FROM incidencias_pago WHERE id = ${incidencia}`);
  const NOTA = 'Comprobado con la asociación: cobro de prueba de la verificación.';
  await pg.fill('#nota-incidencia', NOTA);
  await pg.click('.area-dialogo button:has-text("Marcar como resuelta")');
  await pg.waitForSelector('.area-admin-aviso-accion .success-message', { timeout: 10000 });
  const avisoResuelta = await textoDe(pg, '.area-admin-aviso-accion .success-message');
  await pg.waitForSelector(filaIncidencia, { state: 'detached', timeout: 10000 });
  const resuelta = psql(`SELECT estado || '|' || nota_resolucion || '|' || (resuelta_por IS NOT NULL) || '|' || version FROM incidencias_pago WHERE id = ${incidencia}`);
  const pagoTras = psql(`SELECT estado || '|' || cobrado_centimos || '|' || (SELECT count(*) FROM anualidades WHERE pago_id = ${revision.id}) FROM pagos WHERE id = ${revision.id}`);
  const auditadas = psql(`SELECT count(*) || '|' || bool_or(datos::text LIKE '%Comprobado%') FROM auditoria WHERE accion = 'incidencia.resuelta' AND entidad_id = '${incidencia}'`);
  if (foco.length || errorNota !== 'Escribe la nota (al menos 3 caracteres).' || sinEnviar !== 'abierta' || avisoResuelta !== 'Incidencia resuelta. El pago no ha cambiado.' || resuelta !== `resuelta|${NOTA}|true|2` || pagoTras !== 'pagado|2500|0' || auditadas !== '1|false')
    fallo(`US7 incidencias: ${foco.join(' ')} error «${errorNota}» (${sinEnviar}), «${avisoResuelta}», ${resuelta}, pago ${pagoTras}, auditoría ${auditadas}`);
  else ok('US7 «Resolver» a 360–1440 px con el foco atrapado en el diálogo y de vuelta en el botón tras Esc; sin nota no se envía; con ella, la incidencia queda resuelta (versión 2) y auditada sin la nota, sale de las abiertas y el pago sigue «pagado» sin anualidad (US7.6)');

  // Escenario 8: cada número del bloque «Cuotas» abre su listado con el mismo total.
  await pg.goto(`${base}/admin/area-penasagra`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-cuotas', { timeout: 15000 });
  const estadoPagos = await textoDe(pg, '.area-admin-estado-pagos strong');
  const tarjetas = await pg.locator('.area-admin-cuotas-grid > a').evaluateAll((as) => as.map((a) => ({ href: a.getAttribute('href'), total: Number(a.querySelector('strong')?.textContent), titulo: a.querySelector('span')?.textContent })));
  const resumen = [];
  for (const t of tarjetas) {
    await pg.goto(`${base}${t.href}`, { waitUntil: 'networkidle' });
    await pg.waitForSelector('.area-admin-paginacion', { timeout: 15000 });
    await esperarRango(pg, t.total).catch(async () => resumen.push(`${t.titulo}: ${t.total} y el listado dice «${await textoDe(pg, '.area-admin-paginacion .table-total')}» (${t.href})`));
  }
  // Cinco desde la feature 017 (US8): se añade «Cobros de cuota fallidos».
  if (tarjetas.length !== 5 || resumen.length || estadoPagos !== 'Activos · modo de pruebas') fallo(`US7 resumen: ${tarjetas.length} tarjetas, «${estadoPagos}», ${resumen.join(' | ')}`);
  else ok(`US7 bloque «Cuotas del periodo»: ${tarjetas.map((t) => `${t.titulo} ${t.total}`).join(', ')}; cada número abre su listado (pagos, socios o incidencias) con el mismo total, y «Pagos en línea: ${estadoPagos}» (US7.8)`);

  // Escenario 9 y «Ver pagos»: de la ficha del socio al pago y de la ficha de la cuenta a sus pagos.
  await pg.goto(`${base}/admin/area-penasagra/socios/${socioLucia}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-anualidades', { timeout: 15000 });
  const verPago = await pg.getAttribute('a.area-admin-ver-pago', 'href');
  await pg.click('a.area-admin-ver-pago');
  await pg.waitForSelector('.area-admin-titulo-ficha', { timeout: 15000 });
  const tituloPago = await textoDe(pg, '.area-admin-titulo-ficha');
  await pg.goto(`${base}/admin/area-penasagra/cuentas/${uma.id}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-membresia', { timeout: 15000 });
  await pg.click('a:has-text("Ver pagos de esta cuenta")');
  await pg.waitForSelector('.area-admin-filtro-fijo', { timeout: 15000 });
  const deUma = deLaPasada(`p.cuenta_id = ${uma.id}`);
  await esperarRango(pg, deUma);
  const personas = [...new Set((await filasPagos(pg)).map((f) => f.persona))];
  const urlCuenta = new URL(pg.url());
  await esperarLista(pg, () => pg.click('.area-admin-filtro-fijo button'));
  const sinCuenta = new URL(pg.url()).searchParams.has('cuenta');
  if (verPago !== `${RUTA_PAGOS}/${pagoLucia}` || tituloPago !== `Pago n.º ${pagoLucia}` || urlCuenta.searchParams.get('cuenta') !== String(uma.id) || personas.length !== 1 || !personas[0]?.startsWith('=HIPERVINCULO') || sinCuenta)
    fallo(`US7 enlaces: «Ver pago» ${verPago} → «${tituloPago}»; «Ver pagos» ${urlCuenta.search} → ${personas.join(', ')} (quitado: ${!sinCuenta})`);
  else ok(`US7 «Ver pago» de la anualidad de Lucía abre el pago n.º ${pagoLucia}; «Ver pagos de esta cuenta» abre sus pagos (${deUma}) con el aviso del filtro, que se quita con un botón (US7.9)`);

  // Vistas a cuatro anchos con axe y sin desbordamiento.
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    for (const [ruta, espera, nombre] of [
      [`${RUTA_PAGOS}?q=${sufijo}&estado=cobrado`, '.area-admin-pagos', 'pagos con filtros'],
      [`${RUTA_PAGOS}?cuenta=${uma.id}`, '.area-admin-filtro-fijo', 'pagos de una cuenta'],
      // Ya resuelta su incidencia (escenario 6): revisado, sin el aviso; la ficha en revisión la
      // revisa US8 a los cuatro anchos.
      [`${RUTA_PAGOS}/${revision.id}`, '.area-admin-incidencias-pago', 'ficha del pago revisado'],
      [`${RUTA_PAGOS}/${pagoLucia}`, '.area-admin-avisos', 'ficha del pago con su anualidad'],
      ['/admin/area-penasagra', '.area-admin-cuotas', 'resumen con «Cuotas»'],
      [`/admin/area-penasagra/socios/${socioLucia}`, '.area-admin-ver-pago', 'ficha del socio con «Ver pago»'],
    ]) {
      await pg.goto(`${base}${ruta}`, { waitUntil: 'networkidle' });
      await pg.waitForSelector(espera, { timeout: 15000 });
      await revisar(pg, ancho, nombre, vistas);
    }
  }
  await panel.close();
  if (vistas.length) fallo(`US7 a 360–1440 px: ${vistas.join(' | ')}`);
  else ok(`US7 listado con filtros, pagos de una cuenta, ficha del pago (revisado y con anualidad), «Incidencias» con «Resolver» abierto, resumen con «Cuotas» y ficha del socio con «Ver pago» a ${ANCHOS.join(', ')} px: axe 0 incumplimientos A/AA y sin desbordamiento`);
}

// ── US8 · Un cobro que no coincide: en revisión, su incidencia y revisado (FR-017, FR-040) ───

const ES_SOCIA = /Ya eres socio|Pago confirmado|N\.º de socio|Ver mi carnet/;

async function us8Revision(yago) {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) {
    fallo('US8 panel: faltan ADMIN_USUARIO y ADMIN_PASSWORD (el administrador de la verificación)');
    return;
  }
  // El aviso firmado dice que Stripe cobró 15,00 € de un pago de 20,00 €; repetido, no cambia nada.
  const pago = sembrarPago(yago);
  const aviso = JSON.parse(avisoDeCobro(pago, yago, `evt_verificacion_${sufijo}_us8`));
  aviso.data.object.amount_total = 1500;
  const cuerpo = JSON.stringify(aviso);
  const respuestas = [await enviarAviso(cuerpo), await enviarAviso(cuerpo)].map((r) => r.estado);
  const cobro = psql(`SELECT estado || '|' || cobrado_centimos || '|' || (SELECT count(*) FROM anualidades WHERE pago_id = ${pago.id}) || '|' || (SELECT count(*) FROM socios WHERE cuenta_id = ${yago.id}) || '|' || (SELECT count(*) FROM correos c JOIN avisos v ON v.correo_id = c.id WHERE v.pago_id = ${pago.id} AND v.tipo IN ('alta', 'renovacion')) FROM pagos WHERE id = ${pago.id}`);
  const incidencia = psql(`SELECT id || '|' || tipo || '|' || estado || '|' || (datos->>'esperado') || '|' || (datos->>'recibido') FROM incidencias_pago WHERE pago_id = ${pago.id}`);
  const abiertas = psql(`SELECT count(*) FROM auditoria WHERE accion = 'incidencia.abierta' AND datos->>'pago_id' = '${pago.id}'`);
  const incidenciaId = incidencia.split('|')[0];
  if (respuestas.join(',') !== '200,200' || cobro !== 'pagado|1500|0|0|0' || incidencia !== `${incidenciaId}|importe|abierta|2000|1500` || abiertas !== '1')
    fallo(`US8 aviso con otro importe: ${respuestas.join(',')}, pago ${cobro}, incidencia «${incidencia}», ${abiertas} auditorías`);
  else ok('US8 aviso firmado con 15,00 € para un pago de 20,00 € (dos veces): el pago queda cobrado por 15,00 € sin anualidad, socio ni correo de alta, y una sola incidencia «importe» abierta con lo esperado y lo recibido (US8.1, FR-017)');

  // La persona: «Pago recibido y en revisión», «Pagado · en revisión» en Mis pagos, y puede elegir
  // modalidad otra vez; nunca se presenta como socia.
  const vistas = [];
  const persona = await contextoConSesion(yago.correo, { viewport: { width: 1440, height: 900 } });
  const pg = await persona.newPage();
  const titulo = await abrirResultado(pg, pago.id);
  const textoResultado = await textoDe(pg, '.area-resultado');
  await revisarAnchos(pg, 'resultado en revisión', vistas);
  await pg.setViewportSize({ width: 1440, height: 900 });
  await pg.goto(`${base}/area-penasagra/pagos`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-pago-fila', { timeout: 15000 });
  const enMisPagos = await textoDe(pg, '.area-pago-fila:first-child dt:text-is("Estado") + dd');
  const membresia = await abrirMembresia(persona);
  const textoMembresia = await textoDe(membresia, '.area-mi-membresia');
  const puedePagar = await membresia.locator('#modalidad-base').count();
  await membresia.close();
  if (titulo !== 'Pago recibido y en revisión' || ES_SOCIA.test(textoResultado) || enMisPagos !== 'Pagado · en revisión' || !puedePagar || /pago sin terminar|suspendida|Ya tienes pagada/i.test(textoMembresia))
    fallo(`US8 persona en revisión: «${titulo}» («${textoResultado}»), Mis pagos «${enMisPagos}», modalidades ${puedePagar}, «${textoMembresia.slice(0, 160)}»`);
  else ok('US8 la persona ve «Pago recibido y en revisión» sin número de socio ni carnet, «Pagado · en revisión» en Mis pagos, y Mi membresía le deja elegir modalidad otra vez (US8.6, FR-040)');

  // El panel: la ficha en revisión con su aviso e «Importe distinto» con lo esperado y lo recibido.
  const panel = await contextoPanel({ viewport: { width: 1440, height: 900 } });
  const admin = await panel.newPage();
  await admin.goto(`${base}${RUTA_PAGOS}/${pago.id}`, { waitUntil: 'networkidle' });
  await admin.waitForSelector('.area-admin-ficha', { timeout: 15000 });
  const pastilla = await admin.locator('.area-admin-ficha .admin-card-head .status-pill').first().evaluate((e) => `${e.className}|${e.textContent}`);
  const alerta = await admin.locator('.area-admin-alerta-bloque').count();
  const lineaFicha = await textoDe(admin, '.area-admin-incidencias-pago li');
  await revisarAnchos(admin, 'ficha del pago en revisión', vistas);
  await admin.setViewportSize({ width: 1440, height: 900 });
  const fila = `.area-admin-incidencias tr:has(a[href="${RUTA_PAGOS}/${pago.id}"])`;
  await admin.goto(`${base}${RUTA_INCIDENCIAS}?estado=abierta`, { waitUntil: 'networkidle' });
  await admin.waitForSelector(fila, { timeout: 15000 });
  const lineaTabla = await textoDe(admin, `${fila} td:nth-child(5) small`);
  const ESPERADO = 'Esperado: 20,00 € · Recibido: 15,00 €';
  if (pastilla !== 'status-pill draft|Pagado · en revisión' || alerta !== 1 || !lineaFicha.includes('Importe distinto') || !lineaFicha.includes(ESPERADO) || lineaTabla !== ESPERADO)
    fallo(`US8 panel en revisión: pastilla «${pastilla}», ${alerta} avisos, ficha «${lineaFicha}», tabla «${lineaTabla}»`);
  else ok(`US8 el panel muestra el pago «Pagado · en revisión» con su aviso, y la incidencia «Importe distinto» con «${ESPERADO}» en la ficha y en Incidencias (FR-017, FR-042)`);

  // Resuelta con su nota: revisado para la persona y para el panel, todavía sin anualidad.
  await admin.click(`${fila} button:has-text("Resolver")`);
  await admin.waitForSelector('.area-dialogo');
  await admin.fill('#nota-incidencia', 'Devuelta la diferencia en la secretaría de la asociación.');
  await admin.click('.area-dialogo button:has-text("Marcar como resuelta")');
  await admin.waitForSelector('.area-admin-aviso-accion .success-message', { timeout: 10000 });
  await admin.goto(`${base}${RUTA_PAGOS}/${pago.id}`, { waitUntil: 'networkidle' });
  await admin.waitForSelector('.area-admin-ficha', { timeout: 15000 });
  const pastillaRevisada = await admin.locator('.area-admin-ficha .admin-card-head .status-pill').first().evaluate((e) => `${e.className}|${e.textContent}`);
  const alertaRevisada = await admin.locator('.area-admin-alerta-bloque').count();
  await panel.close();
  const tituloRevisado = await abrirResultado(pg, pago.id);
  const textoRevisado = await textoDe(pg, '.area-resultado');
  await revisarAnchos(pg, 'resultado revisado', vistas);
  await pg.setViewportSize({ width: 1440, height: 900 });
  await pg.goto(`${base}/area-penasagra/pagos`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-pago-fila', { timeout: 15000 });
  const revisadoMisPagos = await textoDe(pg, '.area-pago-fila:first-child dt:text-is("Estado") + dd');
  await persona.close();
  const tras = psql(`SELECT estado || '|' || cobrado_centimos || '|' || (SELECT count(*) FROM anualidades WHERE pago_id = ${pago.id}) FROM pagos WHERE id = ${pago.id}`);
  if (pastillaRevisada !== 'status-pill published|Pagado · revisado por la asociación' || alertaRevisada || tituloRevisado !== 'Pago revisado por la asociación' || ES_SOCIA.test(textoRevisado) || /lo está revisando/.test(textoRevisado) || revisadoMisPagos !== 'Pagado · revisado por la asociación' || tras !== 'pagado|1500|0')
    fallo(`US8 revisado: panel «${pastillaRevisada}» (${alertaRevisada} avisos), persona «${tituloRevisado}» («${textoRevisado}»), Mis pagos «${revisadoMisPagos}», pago ${tras}`);
  else ok('US8 resuelta la incidencia: «Pagado · revisado por la asociación» en el panel (sin el aviso) y en Mis pagos, y «Pago revisado por la asociación» en el resultado; el pago sigue cobrado sin anualidad y nunca presenta a la persona como socia (FR-040, FR-044)');
  if (vistas.length) fallo(`US8 a 360–1440 px: ${vistas.join(' | ')}`);
  else ok(`US8 resultado en revisión y revisado, y ficha del pago en revisión, a ${ANCHOS.join(', ')} px: axe 0 incumplimientos A/AA y sin desbordamiento`);
}

// ── US9 · Pagos sin configurar y precio único comprobado (FR-049, FR-050, research R14) ────────

const planBase = () => psql("SELECT importe_centimos || ':' || coalesce(stripe_price_unico, '-') || ':' || version FROM planes_socio WHERE codigo = 'base'");
const SIN_CLAVE = 'Sin la clave de Stripe no se puede comprobar el precio.';
const RECHAZADA = 'Stripe ha rechazado la comprobación del precio. Revisa la clave.';
const SIN_RESPUESTA = 'No se ha podido comprobar el precio en Stripe. Inténtalo de nuevo.';
const ESTADO_EDITOR = '.area-admin-pago-en-linea .area-admin-estado-pagos strong';

/** Abre el editor del plan Base y espera al estado de los pagos (lo lee aparte). */
async function abrirEditorBase(ctx) {
  const pg = await ctx.newPage();
  const id = psql("SELECT id FROM planes_socio WHERE codigo = 'base'");
  await pg.goto(`${base}/admin/area-penasagra/planes/${id}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('#plan-precio-unico', { timeout: 15000 });
  await pg.waitForSelector(ESTADO_EDITOR, { timeout: 10000 });
  return pg;
}

/** Escribe un precio, guarda y devuelve el texto del aviso (o del error del campo). */
async function guardarPrecio(pg, precio, selector = '.area-admin-aviso-accion [role="alert"]') {
  await pg.fill('#plan-precio-unico', precio);
  await pg.click('.area-admin-editor-plan button[type="submit"]');
  await pg.waitForSelector(selector, { timeout: 15000 });
  return textoDe(pg, selector);
}

async function us9Configuracion() {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) {
    fallo('US9 panel: faltan ADMIN_USUARIO y ADMIN_PASSWORD (el administrador de la verificación)');
    return;
  }
  const antes = planBase();

  // Con las credenciales ficticias (las de US7 y US8): «Activos · modo de pruebas», el campo
  // editable con el precio actual, y Stripe no da por bueno otro (la clave no existe).
  let ctx = await contextoPanel({ viewport: { width: 1440, height: 900 } });
  let pg = await abrirEditorBase(ctx);
  const estadoFicticias = await textoDe(pg, ESTADO_EDITOR);
  const editable = await pg.$eval('#plan-precio-unico', (e) => !e.disabled && e.value);
  const ayuda = await textoDe(pg, '#plan-precio-unico-ayuda');
  const rechazo = await guardarPrecio(pg, `price_otro${sufijo}`);
  await ctx.close();
  if (estadoFicticias !== 'Activos · modo de pruebas' || editable !== PRECIO || !ayuda.includes('se comprueba en Stripe') || ![RECHAZADA, SIN_RESPUESTA].includes(rechazo) || planBase() !== antes)
    fallo(`US9 con credenciales ficticias: estado «${estadoFicticias}», campo «${editable}», aviso «${rechazo}», plan ${planBase()} (antes ${antes})`);
  else ok(`US9 con credenciales ficticias: el editor dice «Pagos en línea: ${estadoFicticias}», el precio único se edita (con su ayuda) y al guardar otro Stripe no lo da por bueno: «${rechazo}»; el plan no cambia`);

  // Sin credenciales: «Sin configurar» en el editor y en el resumen, y el motivo al guardar.
  await recrearApi(SIN_CREDENCIALES);
  const incidencias = [];
  const avisos = [];
  for (const ancho of ANCHOS) {
    ctx = await contextoPanel({ viewport: { width: ancho, height: 900 } });
    pg = await abrirEditorBase(ctx);
    const estado = await textoDe(pg, ESTADO_EDITOR);
    // Un formato no válido se avisa junto al campo, con el foco en él, sin llamar a la API.
    let peticiones = 0;
    pg.on('request', (r) => {
      if (r.method() === 'PATCH') peticiones += 1;
    });
    const errorCampo = await guardarPrecio(pg, 'prod_123', '#plan-precio-unico-error');
    const foco = await pg.evaluate(() => document.activeElement?.id);
    if (!errorCampo.startsWith('Escribe la referencia tal como la da Stripe') || foco !== 'plan-precio-unico' || peticiones) avisos.push(`${ancho}px formato: «${errorCampo}», foco ${foco}, ${peticiones} PATCH`);
    await revisar(pg, ancho, 'editor con el error del precio', incidencias);
    const aviso = await guardarPrecio(pg, `price_nuevo${sufijo}`);
    const focoAviso = await pg.evaluate(() => Boolean(document.activeElement?.closest('.area-admin-aviso-accion')));
    const recargar = await pg.locator('.area-admin-aviso-accion button').count();
    if (estado !== 'Sin configurar' || aviso !== SIN_CLAVE || !focoAviso || recargar) avisos.push(`${ancho}px «${estado}» «${aviso}» foco ${focoAviso} recargar ${recargar}`);
    await revisar(pg, ancho, 'editor con el motivo del 409', incidencias);
    await ctx.close();
  }
  ctx = await contextoPanel({ viewport: { width: 1440, height: 900 } });
  pg = await ctx.newPage();
  await pg.goto(`${base}/admin/area-penasagra`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-cuotas .area-admin-estado-pagos strong', { timeout: 15000 });
  const resumen = await textoDe(pg, '.area-admin-cuotas .area-admin-estado-pagos strong');
  await ctx.close();
  if (avisos.length || resumen !== 'Sin configurar' || planBase() !== antes) fallo(`US9 sin credenciales: ${avisos.join(' | ')} resumen «${resumen}» plan ${planBase()} (antes ${antes})`);
  else ok(`US9 sin credenciales: «Sin configurar» en el editor y en el resumen; «prod_123» se avisa junto al campo sin enviar nada y un precio con formato da «${SIN_CLAVE}» con el foco en el aviso; el plan no cambia`);
  if (incidencias.length) fallo(`US9 editor del plan a 360–1440 px: ${incidencias.join(' | ')}`);
  else ok(`US9 editor del plan con el error del campo y con el motivo del 409 a ${ANCHOS.join(', ')} px: axe 0 incumplimientos A/AA y sin desbordamiento`);
}

// ── Nivel 2 · Stripe en modo de pruebas (T102, research R24) ─────────────────────────────────
//
// Necesita, preparados por el propietario (T101): `.env.stripe-pruebas` en la raíz (permisos 600,
// fuera de Git) con PAGOS_ACTIVOS, STRIPE_SECRET_KEY y STRIPE_WEBHOOK_SECRET; Stripe CLI con
// `stripe login` hecho, y en el modo de pruebas dos precios de pago único en euros con los apodos
// «Cuota Base (pruebas)» y «Cuota Colaborador (pruebas)». El archivo no se lee: Compose lo pasa a
// `api` y la API dice en qué modo está; si no es «activos_pruebas», no se sigue (nunca un cargo
// real). El script lanza `stripe listen` con los dos avisos del endpoint de producción y con
// `--latest` (los avisos en la versión de la API más reciente, la que fija la web, como el
// endpoint de producción; sin él llegarían en la versión por defecto de la cuenta), y lo para al
// terminar. Recorre, con la tarjeta de pruebas 4242 4242 4242 4242:
//   - precios (US9.6): el importe y el precio de cada plan desde el panel, comprobados en Stripe,
//     y los rechazos de un precio con otro importe y de uno que no existe;
//   - alta (US1–US3): de Mi membresía a Stripe, el pago, «Pago confirmado» con el número de socio
//     en menos de 10 s (SC-002), el correo de alta y «Ver recibo» en Mis pagos;
//   - aviso repetido (US2): `stripe events resend` tres veces sin duplicar nada;
//   - renovación anticipada (US4): encadenada al fin exacto de la anterior, con su correo, y un
//     tercer intento rechazado;
//   - abandono y anulación (US6, P26): «Atrás» en Stripe, «Continuar el pago» a la misma página y
//     «Anularlo», que cierra la sesión en Stripe;
//   - caducidad (US6.6): `stripe checkout sessions expire` deja el pago «Caducado»;
//   - aviso perdido (US6.8): con la escucha parada, el pago solo se confirma con
//     `revisar-pagos --horas 0`, y la segunda vez no cambia nada;
//   - privacidad (FR-014): los metadatos de la sesión y del cobro, y el cliente de Stripe, sin
//     correo ni nombre puestos por la web;
//   - versiones (R1): SDK, API fijada (la de los avisos recibidos ha de ser la misma) y Stripe CLI.
// En Stripe quedan los pagos y clientes de prueba (no se pueden borrar los pagos); aquí se retira
// todo, como en el nivel 1, más los avisos sin pago, la auditoría de los planes y el proceso de la
// revisión.

const ARCHIVO_STRIPE = '.env.stripe-pruebas';
const EVENTOS = 'checkout.session.completed,checkout.session.expired';
const APODOS = { base: 'Cuota Base (pruebas)', colaborador: 'Cuota Colaborador (pruebas)' };
const RENOVADA = 'Hemos renovado tu cuota';
const PAGINA_STRIPE = /^https:\/\/checkout\.stripe\.com\//;
const esResultado = (u) => u.href.startsWith(`${origen}/area-penasagra/pagos/resultado`);
const ocultar = (texto) =>
  String(texto)
    .replace(/whsec_[A-Za-z0-9]+/g, 'whsec_[oculto]')
    .replace(/\b(sk|rk)_(test|live)_[A-Za-z0-9]+/g, '[oculto]');
// Con `--env-file`, Compose deja de leer el `.env` de la raíz: si lo hay, se pasan los dos.
const archivosEntorno = () => [...(existsSync(new URL('../../.env', import.meta.url)) ? ['--env-file', '.env'] : []), '--env-file', ARCHIVO_STRIPE];
const procesosPrevios = new Set(psql('SELECT nombre FROM procesos').split('\n').filter(Boolean));

function entornoCompose() {
  const env = { ...process.env, COMPOSE_FILE: archivosCompose.split(',').join(delimiter) };
  for (const v of VARIABLES_PAGOS) delete env[v];
  return env;
}

/** El archivo es del propietario: se comprueba que existe, sus permisos y que Git lo ignora. */
function comprobarArchivoStripe() {
  let modo;
  try {
    modo = statSync(new URL(`../../${ARCHIVO_STRIPE}`, import.meta.url)).mode & 0o777;
  } catch {
    throw Error(`falta ${ARCHIVO_STRIPE} en la raíz del repositorio (T101)`);
  }
  if (modo !== 0o600) throw Error(`${ARCHIVO_STRIPE} tiene permisos ${modo.toString(8)}; deben ser 600`);
  try {
    execFileSync('git', ['check-ignore', '-q', ARCHIVO_STRIPE], { cwd: raiz });
  } catch {
    throw Error(`Git no ignora ${ARCHIVO_STRIPE}`);
  }
}

/** `api` con las variables del archivo; solo se sigue si la API está en modo de pruebas. */
async function recrearApiStripe() {
  docker(['compose', ...archivosEntorno(), 'up', '-d', '--no-deps', 'api'], entornoCompose());
  await esperarApi();
  const estado = docker(['compose', 'exec', '-T', 'api', 'python', '-c', 'from app.core.config import get_settings as g; print(g().estado_pagos)']);
  if (estado !== 'activos_pruebas') throw Error(`la API no está en modo de pruebas («${estado}»): no se sigue`);
}

/** `revisar-pagos --horas 0` en un contenedor de un solo uso con las variables del archivo. */
function revisarPagos() {
  return ocultar(docker(['compose', ...archivosEntorno(), 'run', '--rm', '--no-deps', 'api', 'python', '-m', 'app.cli', 'revisar-pagos', '--horas', '0'], entornoCompose()));
}

/** Una orden de Stripe CLI (con su propia sesión de `stripe login`) que responde JSON. */
function stripeCli(args) {
  let salida;
  try {
    salida = execFileSync('stripe', args, { stdio: ['ignore', 'pipe', 'pipe'] }).toString();
  } catch (e) {
    throw Error(`stripe ${args.slice(0, 3).join(' ')}: ${ocultar(e.stderr ?? e.message).slice(0, 300)}`);
  }
  const inicio = salida.indexOf('{');
  if (inicio < 0) throw Error(`stripe ${args.slice(0, 3).join(' ')}: respuesta sin JSON`);
  return JSON.parse(salida.slice(inicio));
}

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
        if (linea.includes('Ready!')) {
          clearTimeout(espera);
          resolver();
        }
      }
    };
    proceso.stdout.on('data', leer);
    proceso.stderr.on('data', leer);
    proceso.once('exit', (codigo) => {
      clearTimeout(espera);
      rechazar(Error(`stripe listen terminó (${codigo}): ${lineasEscucha.slice(-2).join(' | ')}`));
    });
  });
  await new Promise((res) => setTimeout(res, 2000));
}

function pararEscucha() {
  if (escucha && escucha.exitCode === null) escucha.kill('SIGTERM');
  escucha = null;
}

/** Entregas de un aviso que la API respondió con 200, según la salida de `stripe listen`. */
const entregas = (eventoId) => lineasEscucha.filter((l) => l.includes(eventoId) && /<--\s*\[200\]/.test(l)).length;

/** Repite la comprobación hasta que se cumpla o pasen esos segundos de reloj (no de vueltas). */
async function esperarQue(condicion, segundos = 30) {
  const limite = Date.now() + segundos * 1000;
  do {
    if (await condicion()) return true;
    await new Promise((res) => setTimeout(res, 500));
  } while (Date.now() < limite);
  return false;
}

/** Los precios de pruebas por su apodo, consultados con Stripe CLI. */
function preciosDePruebas() {
  const lista = stripeCli(['prices', 'list', '--active=true', '--type=one_time', '--currency=eur', '--limit=100']).data ?? [];
  const precio = (apodo) => lista.find((p) => p.nickname === apodo && !p.livemode);
  const precios = { base: precio(APODOS.base), colaborador: precio(APODOS.colaborador) };
  if (!precios.base || !precios.colaborador) throw Error(`faltan en el modo de pruebas de Stripe los precios «${APODOS.base}» y «${APODOS.colaborador}»`);
  return precios;
}

const ultimoPago = (cuentaId) => {
  const [id, sesion, estado] = psql(`SELECT id || '|' || coalesce(stripe_checkout_id, '-') || '|' || estado FROM pagos WHERE cuenta_id = ${cuentaId} ORDER BY id DESC LIMIT 1`).split('|');
  return { id: Number(id), sesion, estado };
};

/** Elige la modalidad en Mi membresía y sale a Stripe; devuelve el resumen que vio. */
async function irAStripe(pg, modalidad) {
  await pg.click(`label[for="modalidad-${modalidad}"]`);
  await pg.waitForSelector('.area-pago-resumen');
  const resumen = await textoDe(pg, '.area-pago-resumen');
  await Promise.all([pg.waitForURL(PAGINA_STRIPE, { timeout: 60000 }), pg.click('button[type="submit"]:has-text("Continuar al pago")')]);
  await pg.waitForLoadState('domcontentloaded');
  return resumen;
}

/** El texto visible de la página de Stripe, cuando ya muestra `esperado` (antes solo hay estilos). */
async function textoDeStripe(pg, esperado) {
  await pg.waitForFunction((t) => document.body?.innerText.includes(t), esperado, { timeout: 30000 }).catch(() => null);
  return (await pg.evaluate(() => document.body?.innerText ?? '')).replace(/\s+/g, ' ');
}

/** El marco de Stripe con el formulario de la tarjeta. */
async function marcoTarjeta(pg) {
  for (let i = 0; i < 120; i++) {
    for (const marco of pg.frames()) if (await marco.$('#payment-numberInput').catch(() => null)) return marco;
    await pg.waitForTimeout(500);
  }
  throw Error('no aparece el formulario de la tarjeta en la página de Stripe');
}

/**
 * Paga en la página de Stripe con la tarjeta de pruebas 4242 y espera a volver a la web. Con
 * `segundoPago`, Stripe ya tiene el correo del cliente (lo guardó en el primero) y lo muestra fijo.
 */
async function pagarConTarjeta(pg, cuenta, { segundoPago = false } = {}) {
  const marco = await marcoTarjeta(pg);
  const escribir = async (selector, texto) => {
    await marco.click(selector);
    await marco.locator(selector).pressSequentially(texto, { delay: 15 });
  };
  if (!segundoPago) await escribir('#linkAuthentication-emailInput', cuenta.correo);
  else {
    // Stripe lo muestra fijo o ni lo muestra; se mira sin esperar (ElementHandle, no Locator), y
    // solo se escribe si de verdad lo pidiera.
    await pg.waitForTimeout(2000);
    const campo = await marco.$('#linkAuthentication-emailInput');
    if (campo && (await campo.isEditable()) && !(await campo.inputValue())) await escribir('#linkAuthentication-emailInput', cuenta.correo);
  }
  await escribir('#payment-numberInput', '4242424242424242');
  await escribir('#payment-expiryInput', '1234');
  await escribir('#payment-cvcInput', '123');
  await escribir('#payment-nameInput', `${cuenta.nombre} Prueba`);
  if (await marco.$('#payment-countryInput')) await marco.selectOption('#payment-countryInput', 'ES');
  await Promise.all([pg.waitForURL(esResultado, { timeout: 120000 }), marco.click('[data-testid="payment-form-submit-button"]')]);
}

/** Desde la llegada al resultado: el primer título que se ve y cuánto tarda «Pago confirmado». */
async function esperarConfirmado(pg) {
  const inicio = Date.now();
  await pg.waitForSelector(RESULTADO, { timeout: 30000 });
  const primero = await textoDe(pg, RESULTADO);
  await pg.waitForFunction((sel) => document.querySelector(sel)?.textContent?.trim() === 'Pago confirmado', RESULTADO, { timeout: 30000 }).catch(() => null);
  return { primero, final: await textoDe(pg, RESULTADO), segundos: (Date.now() - inicio) / 1000 };
}

const numeroDe = (cuentaId) => psql(`SELECT lpad(numero::text, 4, '0') FROM socios WHERE cuenta_id = ${cuentaId}`);
const datoResultado = (pg, nombre) => textoDe(pg, `.area-resultado-datos dt:text-is("${nombre}") + dd`).catch(() => '');
const estadosEnMisPagos = async (pg) => {
  await pg.goto(`${base}/area-penasagra/pagos`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-pago-fila', { timeout: 15000 });
  return (await pg.locator('.area-pago-fila dt:text-is("Estado") + dd').allTextContents()).map((t) => t.trim());
};

async function stripePrecios(precios) {
  const ids = Object.fromEntries(
    psql("SELECT codigo || ':' || id FROM planes_socio WHERE codigo IN ('base', 'colaborador')")
      .split('\n')
      .map((l) => l.split(':')),
  );
  const ctx = await contextoPanel({ viewport: { width: 1440, height: 900 } });
  const pg = await ctx.newPage();
  const guardar = async (codigo, importe, precio) => {
    await pg.goto(`${base}/admin/area-penasagra/planes/${ids[codigo]}`, { waitUntil: 'networkidle' });
    await pg.waitForSelector('#plan-precio-unico', { timeout: 15000 });
    await pg.waitForSelector(ESTADO_EDITOR, { timeout: 15000 });
    const estado = await textoDe(pg, ESTADO_EDITOR);
    await pg.fill('#plan-importe', importe);
    const aviso = await guardarPrecio(pg, precio, '.area-admin-aviso-accion [role="alert"], .area-admin-aviso-accion [role="status"]');
    return { estado, aviso };
  };
  const antes = planBase();
  const otroImporte = await guardar('base', '10,00', precios.colaborador.id);
  const inexistente = await guardar('base', '10,00', `price_noexiste${sufijo}`);
  const sinCambios = planBase() === antes;
  const conBase = await guardar('base', '10,00', precios.base.id);
  const conColaborador = await guardar('colaborador', '12,00', precios.colaborador.id);
  await ctx.close();
  const guardados = psql("SELECT string_agg(codigo || ':' || importe_centimos || ':' || stripe_price_unico, ',' ORDER BY id) FROM planes_socio");
  const esperados = `base:${precios.base.unit_amount}:${precios.base.id},colaborador:${precios.colaborador.unit_amount}:${precios.colaborador.id}`;
  const OTRO = `El precio cobra ${(precios.colaborador.unit_amount / 100).toFixed(2).replace('.', ',')} € y el plan, 10,00 €.`;
  if (otroImporte.estado !== 'Activos · modo de pruebas' || otroImporte.aviso !== OTRO || inexistente.aviso !== 'No existe ese precio en Stripe.' || !sinCambios)
    fallo(`Stripe · precios rechazados: estado «${otroImporte.estado}», «${otroImporte.aviso}», «${inexistente.aviso}», plan sin cambios ${sinCambios}`);
  else ok(`Stripe · el editor dice «${otroImporte.estado}»; Stripe rechaza un precio con otro importe («${otroImporte.aviso}») y uno que no existe («${inexistente.aviso}»), sin tocar el plan`);
  if (conBase.aviso !== 'Plan guardado.' || conColaborador.aviso !== 'Plan guardado.' || guardados !== esperados) fallo(`Stripe · precios guardados: «${conBase.aviso}», «${conColaborador.aviso}», planes ${guardados}`);
  else ok(`Stripe · desde el panel, Base 10,00 € y Colaborador 12,00 € guardados con su precio de pruebas, comprobados en Stripe (US9.6)`);
}

async function stripeAlta(ana) {
  const ctx = await contextoConSesion(ana.correo, { viewport: { width: 1440, height: 900 } });
  const pg = await abrirMembresia(ctx);
  const resumen = await irAStripe(pg, 'base');
  const pago = ultimoPago(ana.id);
  const enStripe = await textoDeStripe(pg, APODOS.base);
  if (!resumen.includes('Cuota anual de socio · Base · Alta') || !resumen.includes('10,00 €') || !pg.url().includes(pago.sesion) || !enStripe.includes(APODOS.base) || !enStripe.includes('10,00'))
    fallo(`Stripe · alta, salida a Stripe: resumen «${resumen.slice(0, 80)}», sesión ${pg.url().includes(pago.sesion)}, página de Stripe «${enStripe.slice(0, 80)}»`);
  else ok('Stripe · alta: el resumen de Base 10,00 € lleva a la página de Stripe de ese pago, con el concepto y el importe');
  await pagarConTarjeta(pg, ana);
  const llegada = new URL(pg.url());
  const r = await esperarConfirmado(pg);
  const numero = await datoResultado(pg, 'N.º de socio');
  await esperarQue(() => /^pagado\|1\|1\|1\|1\|/.test(estadoCobro(pago.id)), 20);
  const estado = estadoCobro(pago.id);
  const correos = await mensajesEnMailpit(ana.correo, ALTA);
  const destino = `${llegada.pathname}${llegada.search}` === rutaResultado(pago.id);
  if (!destino || r.final !== 'Pago confirmado' || r.segundos >= 10 || numero !== numeroDe(ana.id) || !/^pagado\|1\|1\|1\|1\|/.test(estado) || correos !== 1)
    fallo(`Stripe · alta: vuelta a ${llegada.pathname}${llegada.search}, «${r.primero}» → «${r.final}» en ${r.segundos} s, n.º «${numero}», estado ${estado}, ${correos} correos`);
  else ok(`Stripe · alta pagada con la tarjeta 4242: de vuelta, «${r.primero}» → «Pago confirmado» con el n.º de socio ${numero} en ${r.segundos.toFixed(1)} s (SC-002); un pago, una anualidad, un socio, un aviso registrado y un correo «${ALTA}»`);
  // El recibo lo pide la API después de responder (R10): se espera a que esté y se ve en Mis pagos.
  await esperarQue(() => psql(`SELECT coalesce(url_recibo, '') FROM pagos WHERE id = ${pago.id}`) !== '', 20);
  const estados = await estadosEnMisPagos(pg);
  const recibo = await pg.getAttribute('.area-pago-fila:first-child a:has-text("Ver recibo")', 'href').catch(() => null);
  await ctx.close();
  if (estados[0] !== 'Pagado' || !recibo?.startsWith('https://pay.stripe.com/receipts/')) fallo(`Stripe · Mis pagos tras el alta: ${estados.join(', ')}, recibo ${recibo}`);
  else ok('Stripe · Mis pagos: el pago «Pagado» con «Ver recibo» a la página del recibo de Stripe (pay.stripe.com)');
  return pago;
}

async function stripeAvisoRepetido(pago, ana) {
  const evento = psql(`SELECT stripe_event_id FROM eventos_stripe WHERE pago_id = ${pago.id} AND tipo = 'checkout.session.completed'`);
  const antes = estadoCobro(pago.id);
  const entregasAntes = entregas(evento);
  for (let i = 0; i < 3; i++) {
    stripeCli(['events', 'resend', evento, '--confirm']);
    await esperarQue(() => entregas(evento) >= entregasAntes + i + 1, 30);
  }
  await new Promise((res) => setTimeout(res, 6000));
  const correos = await mensajesEnMailpit(ana.correo, ALTA, 1);
  const despues = estadoCobro(pago.id);
  const registrados = psql(`SELECT count(*) FROM eventos_stripe WHERE stripe_event_id = ${literal(evento)}`);
  if (!evento || entregas(evento) < entregasAntes + 3 || despues !== antes || registrados !== '1' || correos !== 1)
    fallo(`Stripe · aviso repetido: evento ${evento ? 'registrado' : 'sin registrar'}, ${entregas(evento) - entregasAntes} entregas nuevas con 200, estado ${antes} → ${despues}, ${registrados} registros, ${correos} correos`);
  else ok(`Stripe · aviso repetido: \`stripe events resend\` tres veces, la API responde 200 a las ${entregas(evento) - entregasAntes} entregas y no cambia nada (un pago, una anualidad, un correo y el aviso registrado una vez)`);
}

async function stripeRenovacion(ana, alta) {
  const finVigente = `(SELECT fin FROM anualidades WHERE pago_id = ${alta.id})`;
  const numero = numeroDe(ana.id);
  const ctx = await contextoConSesion(ana.correo, { viewport: { width: 1440, height: 900 } });
  const pg = await abrirMembresia(ctx);
  await pg.click('label[for="modalidad-base"]');
  await pg.waitForSelector('.area-pago-resumen');
  const empieza = await textoDe(pg, '.area-pago-resumen dt:text-is("Empieza") + dd');
  const concepto = await textoDe(pg, '.area-pago-resumen dt:text-is("Concepto") + dd');
  const esperado = `El ${fechaMadrid(finVigente)}, cuando termina tu anualidad vigente.`;
  await Promise.all([pg.waitForURL(PAGINA_STRIPE, { timeout: 60000 }), pg.click('button[type="submit"]:has-text("Continuar al pago")')]);
  const pago = ultimoPago(ana.id);
  await pagarConTarjeta(pg, ana, { segundoPago: true });
  const r = await esperarConfirmado(pg);
  const [visto, vigencia] = [await datoResultado(pg, 'N.º de socio'), await datoResultado(pg, 'Vigente hasta')];
  const nueva = psql(`SELECT (a.inicio = ${finVigente})::text || '|' || to_char(a.fin AT TIME ZONE 'Europe/Madrid', 'DD/MM/YYYY, HH24:MI') || '|' || (SELECT count(*) FROM socios WHERE cuenta_id = ${ana.id}) FROM anualidades a WHERE a.pago_id = ${pago.id}`);
  const plantilla = confirmacionDe(pago.id);
  const correos = await mensajesEnMailpit(ana.correo, RENOVADA);
  const [encadenada, finNueva, socios] = nueva.split('|');
  if (concepto !== 'Cuota anual de socio · Base · Renovación' || empieza !== esperado || r.final !== 'Pago confirmado' || visto !== numero || encadenada !== 'true' || vigencia !== finNueva || socios !== '1' || plantilla !== 'cuota_renovacion' || correos !== 1)
    fallo(`Stripe · renovación: «${concepto}», «${empieza}» (esperado «${esperado}»), «${r.final}», n.º ${visto} (era ${numero}), encadenada ${encadenada}, vigente hasta «${vigencia}» (${finNueva}), ${socios} socios, correo ${plantilla}, ${correos} en Mailpit`);
  else ok(`Stripe · renovación anticipada pagada: «${empieza}»; «Pago confirmado» con el mismo n.º ${numero} y vigente hasta ${vigencia}; la anualidad nueva empieza en el fin exacto de la anterior y llega «${RENOVADA}» (US4, SC-005)`);

  // Un tercer intento: Mi membresía no ofrece pagar y el servidor lo rechaza con la fecha.
  await pg.goto(`${base}/area-penasagra/membresia`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-mi-membresia', { timeout: 15000 });
  const bloque = await textoDe(pg, '.area-mi-membresia');
  const controles = await pg.locator('.area-mi-membresia input[type="radio"], .area-mi-membresia button:has-text("Continuar al pago")').count();
  const csrf = (await ctx.cookies()).find((c) => c.name === 'penasagra_socio_csrf')?.value ?? '';
  const directo = await ctx.request.post(`${base}/api/area/yo/checkout`, { headers: { Origin: origen, 'X-CSRF-Token': csrf }, data: { plan: 'base', renovacion: 'manual' } });
  const error = (await directo.json().catch(() => ({}))).error ?? '';
  const pagos = psql(`SELECT count(*) FROM pagos WHERE cuenta_id = ${ana.id}`);
  await ctx.close();
  if (!bloque.includes('Ya tienes pagada la cuota hasta el ') || controles || directo.status() !== 409 || !error.startsWith('Ya tienes pagada la cuota hasta el ') || pagos !== '2')
    fallo(`Stripe · tercer intento: bloque «${bloque.slice(0, 80)}», ${controles} controles de pago, API ${directo.status()} «${error}», ${pagos} pagos`);
  else ok(`Stripe · un tercer intento no se ofrece en Mi membresía y el servidor lo rechaza: ${directo.status()} «${error}»; siguen siendo 2 pagos`);
}

async function stripeAnulacion(bea) {
  const ctx = await contextoConSesion(bea.correo, { viewport: { width: 1440, height: 900 } });
  const pg = await abrirMembresia(ctx);
  await irAStripe(pg, 'base');
  const pago = ultimoPago(bea.id);
  // «Atrás» en la página de Stripe (ya cargada): la vuelta de cancelación de la web.
  await marcoTarjeta(pg);
  await Promise.all([pg.waitForURL(esResultado, { timeout: 60000 }), pg.click('a[data-testid="business-link"]')]);
  const vuelta = new URL(pg.url());
  await pg.waitForSelector(RESULTADO, { timeout: 30000 });
  await pg.waitForSelector('.area-resultado .area-pago-acciones button', { timeout: 15000 });
  const titulo = await textoDe(pg, RESULTADO);
  const acciones = (await pg.locator('.area-resultado .area-pago-acciones button').allTextContents()).map((t) => t.trim());
  if (`${vuelta.pathname}${vuelta.search}` !== rutaResultado(pago.id, true) || titulo !== 'Pago no completado' || acciones.join('|') !== 'Continuar el pago|Anularlo' || ultimoPago(bea.id).estado !== 'pendiente')
    fallo(`Stripe · «Atrás» en Stripe: vuelta a ${vuelta.pathname}${vuelta.search}, «${titulo}», acciones ${acciones.join('|')}, pago ${ultimoPago(bea.id).estado}`);
  else ok('Stripe · «Atrás» en la página de Stripe vuelve a «Pago no completado» con «Continuar el pago» y «Anularlo»; el pago sigue abierto (US6, FR-032)');

  // «Continuar el pago» vuelve a la misma página de Stripe, sin otro pago.
  await Promise.all([pg.waitForURL(PAGINA_STRIPE, { timeout: 60000 }), pg.click('.area-resultado .area-pago-acciones button:has-text("Continuar el pago")')]);
  const misma = pg.url().includes(pago.sesion);
  const pagos = psql(`SELECT count(*) FROM pagos WHERE cuenta_id = ${bea.id}`);
  if (!misma || pagos !== '1') fallo(`Stripe · «Continuar el pago»: misma sesión ${misma}, ${pagos} pagos`);
  else ok('Stripe · «Continuar el pago» abre la misma página de Stripe del pago, sin crear otro (FR-033)');

  // «Anularlo» en Mi membresía: el pago queda anulado y la sesión, cerrada en Stripe (P26).
  await pg.goto(`${base}/area-penasagra/membresia`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('#pago-sin-terminar', { timeout: 15000 });
  await pg.click(`.area-pago-acciones button:has-text("${ANULAR}")`);
  await pg.click(`.area-dialogo button:has-text("${CONFIRMAR}")`);
  await pg.waitForSelector('.area-aviso-anulacion .success-message', { timeout: 60000 });
  const anunciado = await textoDe(pg, '.area-aviso-anulacion .success-message');
  const enStripe = stripeCli(['checkout', 'sessions', 'retrieve', pago.sesion]).status;
  // Stripe avisa de la caducidad de la sesión: la API lo registra y el pago sigue «cancelado».
  await esperarQue(() => psql(`SELECT count(*) FROM eventos_stripe WHERE objeto_id = ${literal(pago.sesion)} AND tipo = 'checkout.session.expired'`) === '1', 30);
  const aviso = psql(`SELECT estado FROM eventos_stripe WHERE objeto_id = ${literal(pago.sesion)} AND tipo = 'checkout.session.expired'`);
  const final = ultimoPago(bea.id).estado;
  const incidencias = psql(`SELECT count(*) FROM incidencias_pago WHERE cuenta_id = ${bea.id}`);
  const estados = await estadosEnMisPagos(pg);
  await ctx.close();
  if (anunciado !== 'Pago anulado. Ya puedes empezar otro.' || enStripe !== 'expired' || !aviso || final !== 'cancelado' || incidencias !== '0' || estados[0] !== 'Anulado')
    fallo(`Stripe · anular: «${anunciado}», sesión en Stripe ${enStripe}, aviso ${aviso || 'sin llegar'}, pago ${final}, ${incidencias} incidencias, Mis pagos ${estados.join(', ')}`);
  else ok(`Stripe · «Anularlo»: «${anunciado}», la sesión queda «expired» en Stripe, su aviso llega (${aviso}) y el pago sigue «Anulado» en Mis pagos, sin incidencias (P26)`);
}

async function stripeCaducidad(bea) {
  const ctx = await contextoConSesion(bea.correo, { viewport: { width: 1440, height: 900 } });
  const pg = await abrirMembresia(ctx);
  const resumen = await irAStripe(pg, 'colaborador');
  const pago = ultimoPago(bea.id);
  const enStripe = await textoDeStripe(pg, APODOS.colaborador);
  stripeCli(['checkout', 'sessions', 'expire', pago.sesion]);
  await esperarQue(() => ultimoPago(bea.id).estado === 'expirado', 30);
  const final = ultimoPago(bea.id).estado;
  const socios = psql(`SELECT count(*) FROM socios WHERE cuenta_id = ${bea.id}`);
  const estados = await estadosEnMisPagos(pg);
  await ctx.close();
  if (!resumen.includes('Cuota anual de socio · Colaborador · Alta') || !resumen.includes('12,00 €') || !enStripe.includes(APODOS.colaborador) || final !== 'expirado' || socios !== '0' || estados.join('|') !== 'Caducado|Anulado')
    fallo(`Stripe · caducidad: resumen «${resumen.slice(0, 80)}», página de Stripe con el precio ${enStripe.includes(APODOS.colaborador)}, pago ${final}, ${socios} socios, Mis pagos ${estados.join('|')}`);
  else ok('Stripe · Colaborador 12,00 € hasta la página de Stripe; `stripe checkout sessions expire` deja el pago «Caducado» por su aviso, sin conceder nada (US6.6)');
}

async function stripeRevision(ciro) {
  // Sin escucha, Stripe no puede avisar; y la vuelta a la web se intercepta para que la consulta
  // del resultado no lo confirme: solo queda la revisión de pendientes (US6.8, R12).
  pararEscucha();
  const ctx = await contextoConSesion(ciro.correo, { viewport: { width: 1440, height: 900 } });
  const pg = await abrirMembresia(ctx);
  await irAStripe(pg, 'base');
  const pago = ultimoPago(ciro.id);
  await pg.route(`${base}/area-penasagra/pagos/resultado**`, (r) => r.fulfill({ contentType: 'text/html; charset=utf-8', body: '<!doctype html><html lang="es"><title>Vuelta interceptada</title><p>Vuelta interceptada</p></html>' }));
  await pagarConTarjeta(pg, ciro);
  await ctx.close();
  const cobrada = await esperarQue(() => stripeCli(['checkout', 'sessions', 'retrieve', pago.sesion]).payment_status === 'paid', 30);
  const antes = `${ultimoPago(ciro.id).estado}|${psql(`SELECT count(*) FROM anualidades WHERE pago_id = ${pago.id}`)}`;
  const primera = revisarPagos();
  const tras1 = estadoCobro(pago.id);
  const recibo = psql(`SELECT coalesce(url_recibo, '') FROM pagos WHERE id = ${pago.id}`);
  const segunda = revisarPagos();
  const tras2 = estadoCobro(pago.id);
  const correos = await mensajesEnMailpit(ciro.correo, ALTA);
  if (!cobrada || antes !== 'pendiente|0' || !primera.includes('Confirmados: 1.') || !/^pagado\|1\|1\|1\|/.test(tras1) || !recibo.startsWith('https://pay.stripe.com/receipts/'))
    fallo(`Stripe · revisión de pendientes: cobrada ${cobrada}, antes ${antes}, «${primera}», estado ${tras1}, recibo ${recibo ? 'sí' : 'no'}`);
  else ok(`Stripe · aviso perdido: cobrado en Stripe y aún «pendiente» aquí; \`revisar-pagos --horas 0\` lo confirma («${primera}») con su anualidad, socio, correo y recibo (US6.8)`);
  if (!segunda.includes('Pagos revisados: 0.') || tras2 !== tras1 || correos !== 1) fallo(`Stripe · segunda revisión: «${segunda}», estado ${tras1} → ${tras2}, ${correos} correos`);
  else ok(`Stripe · la segunda revisión no cambia nada («${segunda}»); un solo correo de alta`);
}

function stripePrivacidad(cuentas) {
  const filas = psql(
    `SELECT p.id || '|' || p.stripe_checkout_id || '|' || c.id || '|' || c.correo || '|' || c.nombre || '|' || coalesce(c.stripe_customer_id, '-') FROM pagos p JOIN cuentas c ON c.id = p.cuenta_id WHERE c.correo LIKE ${patron} AND p.stripe_checkout_id IS NOT NULL ORDER BY p.id`,
  )
    .split('\n')
    .filter(Boolean)
    .map((l) => l.split('|'));
  const problemas = [];
  const clientes = new Map();
  const mismos = (a, b) => JSON.stringify(Object.entries(a ?? {}).sort()) === JSON.stringify(Object.entries(b ?? {}).sort());
  const personales = (texto, correo, nombre) => texto.includes('@') || texto.includes(correo) || texto.toLowerCase().includes(nombre.toLowerCase());
  for (const [pagoId, sesionId, cuentaId, correo, nombre, cliente] of filas) {
    const sesion = stripeCli(['checkout', 'sessions', 'retrieve', sesionId, '--expand', 'payment_intent']);
    const claves = Object.keys(sesion.metadata ?? {}).sort().join(',');
    if (claves !== 'cuenta_id,finalidad,pago_id,plan' || sesion.metadata.pago_id !== pagoId || sesion.metadata.cuenta_id !== cuentaId) problemas.push(`sesión del pago ${pagoId}: metadatos ${claves}`);
    if (personales(JSON.stringify(sesion.metadata), correo, nombre)) problemas.push(`sesión del pago ${pagoId}: datos personales en los metadatos`);
    if (sesion.client_reference_id !== pagoId) problemas.push(`sesión del pago ${pagoId}: client_reference_id ${sesion.client_reference_id}`);
    if (sesion.customer !== cliente) problemas.push(`sesión del pago ${pagoId}: otro cliente`);
    const intento = sesion.payment_intent;
    if (intento && typeof intento === 'object' && !mismos(intento.metadata, sesion.metadata)) problemas.push(`cobro del pago ${pagoId}: metadatos distintos de los de la sesión`);
    clientes.set(cliente, { correo, nombre, cuentaId });
  }
  const correosEnCliente = [];
  for (const [cliente, { correo, nombre, cuentaId }] of clientes) {
    const c = stripeCli(['customers', 'retrieve', cliente]);
    if (!mismos(c.metadata, { cuenta_id: cuentaId })) problemas.push(`cliente de la cuenta ${cuentaId}: metadatos ${JSON.stringify(Object.keys(c.metadata ?? {}))}`);
    if (c.name || c.phone || c.address || c.description) problemas.push(`cliente de la cuenta ${cuentaId}: nombre, teléfono, dirección o descripción`);
    if (personales(JSON.stringify(c.metadata ?? {}), correo, nombre)) problemas.push(`cliente de la cuenta ${cuentaId}: datos personales en los metadatos`);
    // El correo lo escribe la persona en la página de Stripe y Stripe lo guarda en el cliente.
    correosEnCliente.push(c.email === correo ? 'el que escribió en Stripe' : c.email ? 'otro' : 'ninguno');
  }
  if (!filas.length || problemas.length) fallo(`Stripe · privacidad: ${filas.length} sesiones; ${problemas.join(' | ')}`);
  else
    ok(
      `Stripe · privacidad en ${filas.length} sesiones y ${clientes.size} clientes: metadatos solo con pago_id, cuenta_id, finalidad y plan (iguales en el cobro), client_reference_id el pago, y el cliente creado sin nombre, teléfono ni dirección y con solo cuenta_id; correo en el cliente: ${[...new Set(correosEnCliente)].join(', ')} (FR-014)`,
    );
}

function stripeVersiones(pago) {
  const [sdk, fijada] = docker(['compose', 'exec', '-T', 'api', 'python', '-c', 'import stripe; from app.pagos.stripe import VERSION_API; print(stripe.VERSION, VERSION_API)']).split(' ');
  // La versión con la que `stripe listen --latest` da formato a los avisos que reenvía (la anuncia
  // al arrancar). El evento guardado en Stripe conserva la versión por defecto de la cuenta.
  const reenviados = lineasEscucha.map((l) => l.match(/API Version \[([^\]]+)\]/)?.[1]).find(Boolean);
  const evento = psql(`SELECT stripe_event_id FROM eventos_stripe WHERE pago_id = ${pago.id} AND tipo = 'checkout.session.completed'`);
  const deCuenta = evento ? stripeCli(['events', 'retrieve', evento]).api_version : '?';
  const cli = execFileSync('stripe', ['version'], { stdio: ['ignore', 'pipe', 'ignore'] })
    .toString()
    .match(/\d+\.\d+\.\d+/)?.[0];
  if (reenviados !== fijada) fallo(`Stripe · versiones: los avisos se reenvían con la API ${reenviados} y la web fija ${fijada}`);
  else ok(`Stripe · versiones (R1): SDK stripe ${sdk}; API ${fijada}, aceptada por Stripe en todas las llamadas y la de los avisos reenviados (la cuenta de pruebas tiene por defecto ${deCuenta}); Stripe CLI ${cli}`);
}

async function nivelStripe() {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) throw Error('faltan ADMIN_USUARIO y ADMIN_PASSWORD (el administrador de la verificación)');
  comprobarArchivoStripe();
  const precios = preciosDePruebas();
  await recrearApiStripe();
  await iniciarEscucha();
  ok(`${ARCHIVO_STRIPE} con permisos 600 e ignorado por Git (sin leerlo); la API en «activos_pruebas»; \`stripe listen --latest\` reenvía ${EVENTOS.replace(',', ' y ')}`);
  psql("UPDATE planes_socio SET visible = true, renovacion_manual = true WHERE codigo IN ('base', 'colaborador')");
  const cuentas = { ana: await crearCuenta('ana'), bea: await crearCuenta('bea'), ciro: await crearCuenta('ciro') };
  await stripePrecios(precios);
  const alta = await stripeAlta(cuentas.ana);
  await stripeAvisoRepetido(alta, cuentas.ana);
  await stripeRenovacion(cuentas.ana, alta);
  await stripeAnulacion(cuentas.bea);
  await stripeCaducidad(cuentas.bea);
  await stripeRevision(cuentas.ciro);
  stripePrivacidad(cuentas);
  stripeVersiones(alta);
}

/** Lo que solo deja el nivel 2: avisos sin pago, la auditoría de los planes y la revisión. */
function limpiarStripe() {
  psql(
    [
      'BEGIN',
      `DELETE FROM eventos_stripe WHERE pago_id IS NULL AND recibido_en >= ${literal(inicioPasada)}::timestamp AT TIME ZONE 'UTC'`,
      `DELETE FROM auditoria WHERE entidad = 'plan' AND actor_tipo = 'administrador' AND actor_id = (SELECT id FROM administradores WHERE usuario = ${literal(ADMIN)}) AND creado_en >= ${literal(inicioPasada)}::timestamp AT TIME ZONE 'UTC'`,
      ...(procesosPrevios.has('revisar-pagos') ? [] : ["DELETE FROM procesos WHERE nombre = 'revisar-pagos'"]),
      'COMMIT',
    ].join('; '),
  );
}

// ── Recorrido ────────────────────────────────────────────────────────────────────────────────

/** Nivel 1: todo local, con credenciales ficticias o sin ellas. */
async function nivelSimulado() {
  psql(`UPDATE planes_socio SET importe_centimos = 2000, stripe_price_unico = ${literal(PRECIO)}, visible = true, renovacion_manual = true WHERE codigo = 'base'`);
  const cuentas = {
    pablo: await crearCuenta('pablo'),
    sara: await crearCuenta('sara', { verificada: false }),
    olga: await crearCuenta('olga'),
    fede: await crearCuenta('fede'),
    lucia: await crearCuenta('lucia'),
    marta: await crearCuenta('marta'),
    nora: await crearCuenta('nora'),
    rita: await crearCuenta('rita'),
    sofia: await crearCuenta('sofia'),
    teo: await crearCuenta('teo'),
    uma: await crearCuenta('uma'),
    vera: await crearCuenta('vera'),
    xavi: await crearCuenta('xavi'),
    yago: await crearCuenta('yago'),
  };
  hacerSocio(cuentas.olga.id, { suspendido: true });
  hacerSocio(cuentas.fede.id, { futura: true });
  await us1SinCredenciales(cuentas.pablo);
  await us1ConCredenciales(cuentas);
  await us2Avisos(cuentas.lucia);
  await us3Resultado(cuentas);
  await us4Renovacion(cuentas.sofia);
  await us5MisPagos(cuentas);
  await us6PagoAbierto(cuentas);
  await us7Panel(cuentas);
  await us8Revision(cuentas.yago);
  await us9Configuracion();
}

let limitesBorrados = 0;
try {
  if (STRIPE) await nivelStripe();
  else await nivelSimulado();
  if (erroresJs.length) fallo(`errores de JavaScript: ${[...new Set(erroresJs)].join(' | ')}`);
  else ok('sin errores de JavaScript en las páginas');
  // En el nivel 2 el navegador va a la página de Stripe y carga lo suyo: solo se informa.
  if (STRIPE) ok(`orígenes externos visitados (la página de Stripe): ${[...externas].sort().join(', ') || 'ninguno'}`);
  else if (externas.size) fallo(`peticiones a otros orígenes: ${[...externas].join(', ')}`);
  else ok('ninguna petición del navegador a otro origen');
} catch (e) {
  fallo(`recorrido interrumpido: ${e.stack ?? e}`);
} finally {
  pararEscucha();
  await browser.close();
  try {
    await recrearApi();
    ok(`la API vuelve a su configuración anterior${STRIPE ? `, sin ${ARCHIVO_STRIPE}` : ''}`);
  } catch (e) {
    fallo(`no se pudo restaurar la API: ${e.message}`);
  }
  try {
    if (STRIPE) limpiarStripe();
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
