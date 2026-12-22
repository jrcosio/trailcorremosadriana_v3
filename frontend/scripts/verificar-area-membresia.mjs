// Feature 014 · Membresía, carnet y verificador: recorridos a través de Caddy (US1–US10).
// Uso: ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-membresia.mjs [url-base]
//   Necesita el Compose de desarrollo en marcha (compose.dev.yaml): `AREA_ACTIVA=si`, el `worker`
//   y Mailpit con su buzón en 127.0.0.1:8025 (MAILPIT_URL para otro).
//   Deja los datos como estaban: borra los carnets, anualidades y socios de las cuentas de esta
//   pasada (direcciones `*-<sufijo>@example.test` y, por su id, las que se dan de baja), las
//   cuentas, su auditoría y sus correos, las claves nuevas de `limites_login`, devuelve el
//   contador de socios a su valor anterior y retira sus mensajes de Mailpit.
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { ANCHOS, fallo, navegador, ok } from './comun.mjs';

const args = process.argv.slice(2);
const base = args.find((a) => !a.startsWith('--')) ?? 'http://localhost:8080';
const origen = new URL(base).origin;
const MAILPIT = process.env.MAILPIT_URL ?? 'http://127.0.0.1:8025';
const raiz = fileURLToPath(new URL('../..', import.meta.url));
const sufijo = Date.now().toString(36);
const PASSWORD = 'una frase de prueba larga';
const ETIQUETAS_AXE = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

const correoDe = (nombre) => `${nombre}-${sufijo}@example.test`;

// ── Base de datos (solo para preparar, comprobar y limpiar) ────────────────────────────────

function psql(sql) {
  return execFileSync('docker', ['compose', 'exec', '-T', 'db', 'psql', '-U', 'trail', '-At', '-v', 'ON_ERROR_STOP=1', '-c', sql], {
    cwd: raiz,
    stdio: ['ignore', 'pipe', 'pipe'],
  })
    .toString()
    .trim();
}

const literal = (texto) => `'${String(texto).replaceAll("'", "''")}'`;
const patron = literal(`%-${sufijo}@example.test`);

const clavesPrevias = new Set(psql('SELECT clave FROM limites_login').split('\n').filter(Boolean));
// Las exportaciones de esta pasada (US5) se auditan con el administrador de la verificación.
const inicioPasada = psql("SELECT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS.US')");
const contadorPrevio = Number(psql("SELECT valor FROM contadores WHERE nombre = 'socios'"));
// Los planes tal como estaban, con su versión (US7 los edita y se restauran al terminar).
const planesPrevios = psql('SELECT json_agg(p ORDER BY id) FROM planes_socio p');

function restaurarPlanes() {
  psql(
    `UPDATE planes_socio p SET nombre = x.nombre, descripcion = x.descripcion, importe_centimos = x.importe_centimos, visible = x.visible, renovacion_manual = x.renovacion_manual, version = x.version, actualizado_en = x.actualizado_en FROM json_populate_recordset(NULL::planes_socio, ${literal(planesPrevios)}::json) x WHERE p.id = x.id`,
  );
}

/** Cuentas dadas de baja en esta pasada: su correo ya no lleva el sufijo y se limpian por id. */
const cuentasDeBaja = [];
const deBaja = () => (cuentasDeBaja.length ? cuentasDeBaja.join(',') : 'NULL');

function limpiar() {
  const cuentas = `SELECT id FROM cuentas WHERE correo LIKE ${patron} OR id IN (${deBaja()}) OR id IN (SELECT entidad_id::int FROM auditoria WHERE accion = 'cuenta.invitada' AND datos->>'correo' LIKE ${patron})`;
  psql(
    [
      'BEGIN',
      `CREATE TEMP TABLE c014 AS ${cuentas}`,
      `CREATE TEMP TABLE s014 AS SELECT id FROM socios WHERE cuenta_id IN (SELECT id FROM c014)`,
      // Feature 017: cada cuota deja su aviso, que apunta a la anualidad, al pago y a la suscripción.
      'DELETE FROM avisos WHERE cuenta_id IN (SELECT id FROM c014)',
      'DELETE FROM carnets WHERE socio_id IN (SELECT id FROM s014)',
      'DELETE FROM anualidades WHERE socio_id IN (SELECT id FROM s014)',
      'DELETE FROM socios WHERE id IN (SELECT id FROM s014)',
      "DELETE FROM auditoria WHERE (entidad = 'socio' AND entidad_id IN (SELECT id::text FROM s014)) OR (entidad = 'cuenta' AND entidad_id IN (SELECT id::text FROM c014)) OR (actor_tipo = 'cuenta' AND actor_id IN (SELECT id FROM c014))",
      `DELETE FROM auditoria WHERE accion IN ('socios.exportados', 'plan.actualizado') AND actor_tipo = 'administrador' AND actor_id = (SELECT id FROM administradores WHERE usuario = ${literal(process.env.ADMIN_USUARIO ?? '')}) AND creado_en >= ${literal(inicioPasada)}::timestamp AT TIME ZONE 'UTC'`,
      `DELETE FROM correos WHERE cuenta_id IN (SELECT id FROM c014) OR destinatario LIKE ${patron}`,
      'DELETE FROM cuentas WHERE id IN (SELECT id FROM c014)',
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

// ── Mailpit ─────────────────────────────────────────────────────────────────────────────────

async function limpiarMailpit() {
  const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(sufijo)}`, { method: 'DELETE' });
  return r.ok;
}

/** Mensajes de Mailpit para esa dirección exacta. */
async function mensajesPara(destinatario) {
  const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:"${destinatario}"`)}&limit=50`);
  if (!r.ok) throw Error(`Mailpit respondió ${r.status}`);
  const { messages } = await r.json();
  return messages.filter((m) => m.To.some((x) => x.Address === destinatario));
}

/** Espera un correo con ese asunto (hasta `segundos`), salvo los ya vistos; devuelve el mensaje. */
async function esperarCorreo(destinatario, asunto, { segundos = 60, excluir = new Set() } = {}) {
  const limite = Date.now() + segundos * 1000;
  while (Date.now() < limite) {
    const m = (await mensajesPara(destinatario)).find((x) => x.Subject === asunto && !excluir.has(x.ID));
    if (m) return (await fetch(`${MAILPIT}/api/v1/message/${m.ID}`)).json();
    await new Promise((r) => setTimeout(r, 500));
  }
  return null;
}

const enlaceDe = (mensaje, pantalla) => mensaje?.Text.match(new RegExp(`https?://[^\\s"<>]+/area-penasagra/${pantalla}\\?token=[A-Za-z0-9_-]+`))?.[0] ?? null;

// ── Navegador ───────────────────────────────────────────────────────────────────────────────

const browser = await navegador();
const externas = new Set();

/** Contexto nuevo que anota cualquier petición a otro origen. */
async function nuevoContexto(opciones = {}) {
  const ctx = await browser.newContext(opciones);
  ctx.on('request', (r) => {
    const u = new URL(r.url());
    if (u.origin !== origen && !u.protocol.startsWith('data')) externas.add(u.origin);
  });
  return ctx;
}

/** Crea una cuenta de corredor por la API (como el registro) y la deja verificada por SQL. */
/**
 * Clave del límite de registros por IP (feature 013: 10 por hora). Las historias crean más cuentas
 * que ese máximo: al agotarse se borra esa clave, y solo esa, si la abrió esta pasada (al terminar
 * se borraría igualmente con las demás claves nuevas).
 */
let claveRegistro = null;
const intentosLimite = () => new Map(psql('SELECT clave, intentos FROM limites_login').split('\n').filter(Boolean).map((l) => l.split('|')));

async function crearCuenta(nombre, apellidos = 'Prueba Peñasagra') {
  const correo = correoDe(nombre.toLowerCase().normalize('NFD').replace(/[^a-z]/g, ''));
  const ctx = await nuevoContexto();
  const registrar = () => ctx.request.post(`${base}/api/area/cuentas`, { headers: { Origin: origen }, data: { nombre, apellidos, correo, password: PASSWORD, acepta_condiciones: true } });
  const previos = claveRegistro ? null : intentosLimite();
  let r = await registrar();
  if (previos) claveRegistro = [...intentosLimite()].find(([clave, n]) => Number(n) > Number(previos.get(clave) ?? 0))?.[0] ?? null;
  if (r.status() === 429 && claveRegistro && !clavesPrevias.has(claveRegistro)) {
    psql(`DELETE FROM limites_login WHERE clave = ${literal(claveRegistro)}`);
    r = await registrar();
  }
  await ctx.close();
  if (r.status() !== 201) throw Error(`no se pudo crear ${correo}: ${r.status()}`);
  psql(`UPDATE cuentas SET correo_verificado_en = now() WHERE correo = ${literal(correo)}`);
  const id = Number(psql(`SELECT id FROM cuentas WHERE correo = ${literal(correo)}`));
  return { id, correo, nombre, apellidos };
}

/** Contexto con la sesión de corredor ya abierta por la API. */
async function contextoConSesion(correo, opciones = {}, password = PASSWORD) {
  const ctx = await nuevoContexto(opciones);
  const r = await ctx.request.post(`${base}/api/area/sesion`, { headers: { Origin: origen }, data: { correo, password } });
  if (r.status() !== 200) throw Error(`no se pudo entrar como ${correo}: ${r.status()}`);
  return ctx;
}

/** Contexto con la sesión del panel abierta por la API. */
async function contextoPanel(opciones = {}) {
  const usuario = process.env.ADMIN_USUARIO;
  const clave = process.env.ADMIN_PASSWORD;
  if (!usuario || !clave) throw Error('faltan ADMIN_USUARIO y ADMIN_PASSWORD');
  const ctx = await nuevoContexto(opciones);
  const r = await ctx.request.post(`${base}/api/login`, { headers: { Origin: origen }, data: { username: usuario, password: clave } });
  if (r.status() !== 200) throw Error(`el panel no deja entrar (${r.status()})`);
  return { ctx, usuario };
}

const textoDe = async (pg, selector) => ((await pg.textContent(selector)) ?? '').replace(/\s+/g, ' ').trim();
const numeroSocio = (n) => String(n).padStart(4, '0');
const FECHA_HORA = new Intl.DateTimeFormat('es-ES', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Europe/Madrid' });
const fechaHoraPeninsular = (iso) => FECHA_HORA.format(new Date(iso));

/** axe A/AA y desbordamiento horizontal de la página en su estado actual. */
async function revisar(pg, ancho, nombre, incidencias) {
  const { violations } = await new AxeBuilder({ page: pg }).withTags(ETIQUETAS_AXE).analyze();
  for (const v of violations) incidencias.push(`${ancho}px ${nombre}: ${v.id} (${v.nodes.length})`);
  const anchoDoc = await pg.evaluate(() => document.documentElement.scrollWidth);
  if (anchoDoc > ancho) incidencias.push(`${ancho}px ${nombre}: desborda (${anchoDoc} px)`);
}

async function abrirFichaCuenta(pg, id) {
  await pg.goto(`${base}/admin/area-penasagra/cuentas/${id}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-membresia', { timeout: 15000 });
}

/** Rellena y envía el diálogo de alta (ya abierto). */
async function rellenarAlta(pg, { origen: o = 'manual', medio = 'efectivo', importe = '20', motivo, cobrado = '' }) {
  await pg.check(`#alta-origen-${o}`);
  if (o === 'manual') {
    await pg.selectOption('#alta-medio', medio);
    await pg.fill('#alta-importe', importe);
    if (cobrado) await pg.fill('#alta-cobrado', cobrado);
  }
  await pg.fill('#alta-motivo', motivo);
}

// ── US1 · Alta manual o de cortesía ─────────────────────────────────────────────────────────

async function us1() {
  const lucia = await crearCuenta('Lucía');
  const { ctx: panel } = await contextoPanel({ viewport: { width: 1440, height: 900 } });
  const pg = await panel.newPage();

  // Validación en el navegador: errores por campo y foco en el primero.
  const inicioCronometro = Date.now();
  await abrirFichaCuenta(pg, lucia.id);
  const sinMembresia = await textoDe(pg, '.area-admin-membresia');
  await pg.click('.area-admin-membresia button:has-text("Registrar anualidad")');
  await pg.waitForSelector('.area-dialogo');
  await pg.click('.area-dialogo button[type="submit"]');
  await pg.waitForSelector('#alta-medio[aria-invalid="true"]');
  await pg.waitForFunction(() => document.activeElement?.id === 'alta-medio', null, { timeout: 3000 }).catch(() => {});
  const foco = await pg.evaluate(() => document.activeElement?.id);
  if (!sinMembresia.includes('Sin membresía') || foco !== 'alta-medio') fallo(`US1 validación: «${sinMembresia}», foco en ${foco}`);
  else ok('US1 cuenta sin membresía; el alta vacía marca el medio, el importe y el motivo y enfoca el medio');

  // Primera alta: «Empezará ahora», número siguiente y carnet (escenarios 1 y 2).
  const confirmacion = await textoDe(pg, '.area-alta-inicio');
  await rellenarAlta(pg, { motivo: 'Cuota cobrada en la asamblea', cobrado: '2026-12-01' });
  await pg.click('.area-dialogo button[type="submit"]');
  await pg.waitForSelector('.area-admin-aviso-accion .success-message', { timeout: 15000 });
  const segundos = (Date.now() - inicioCronometro) / 1000;
  const aviso = await textoDe(pg, '.area-admin-aviso-accion');
  const numero = contadorPrevio + 1;
  await pg.waitForSelector(`.area-admin-membresia a:has-text("Ver socio n.º ${numeroSocio(numero)}")`, { timeout: 15000 });
  const [socioId, carnets, inicio, fin] = psql(
    `SELECT s.id, (SELECT count(*) FROM carnets c WHERE c.socio_id = s.id AND c.revocado_en IS NULL), (SELECT min(inicio) FROM anualidades a WHERE a.socio_id = s.id), (SELECT to_char(max(fin) AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') FROM anualidades a WHERE a.socio_id = s.id) FROM socios s WHERE s.cuenta_id = ${lucia.id}`,
  ).split('|');
  if (confirmacion !== 'Empezará ahora y durará doce meses.') fallo(`US1 confirmación: «${confirmacion}»`);
  else if (!aviso.includes(`socio n.º ${numeroSocio(numero)}`) || carnets !== '1' || !inicio) fallo(`US1 alta: «${aviso}», carnets ${carnets}`);
  else ok(`US1 alta manual: «Empezará ahora», socio n.º ${numeroSocio(numero)} con su carnet`);
  if (segundos >= 60) fallo(`US1 el alta tardó ${segundos.toFixed(1)} s (SC-008: menos de 1 minuto)`);
  else ok(`US1 alta desde la ficha de la cuenta hasta la confirmación en ${segundos.toFixed(1)} s (SC-008 < 60 s)`);

  // Segunda alta: empieza cuando termina la primera (escenario 3). Un 409 por otra alta
  // simultánea recarga la ficha y obliga a confirmar el inicio nuevo.
  await pg.click('.area-admin-membresia button:has-text("Registrar anualidad")');
  await pg.waitForSelector('.area-dialogo');
  const segunda = await textoDe(pg, '.area-alta-inicio');
  const esperado = `Empezará el ${fechaHoraPeninsular(fin)}, cuando termine la que está registrada, y durará doce meses.`;
  const otra = await panel.newPage();
  const csrf = (await panel.cookies()).find((c) => c.name === 'penasagra_csrf')?.value ?? '';
  const r = await otra.request.post(`${base}/api/admin/area/cuentas/${lucia.id}/anualidades`, {
    headers: { Origin: origen, 'X-CSRF-Token': csrf },
    data: { plan: 'base', origen: 'cortesia', importe_centimos: 0, motivo: 'Alta simultánea de la prueba', inicio_previsto: fin },
  });
  await otra.close();
  await rellenarAlta(pg, { origen: 'cortesia', motivo: 'Voluntaria de la organización' });
  await pg.click('.area-dialogo button[type="submit"]');
  await pg.waitForSelector('.area-dialogo .error-message', { timeout: 15000 });
  const conflicto = await textoDe(pg, '.area-dialogo .error-message');
  await pg.waitForFunction((texto) => !document.querySelector('.area-alta-inicio')?.textContent?.includes(texto), fechaHoraPeninsular(fin));
  const recalculado = await textoDe(pg, '.area-alta-inicio');
  await pg.click('.area-dialogo button[type="submit"]');
  await pg.waitForSelector('.area-admin-aviso-accion .success-message', { timeout: 15000 });
  const filas = psql(`SELECT origen, to_char(inicio AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') FROM anualidades WHERE socio_id = ${socioId} ORDER BY inicio`).split('\n');
  const encadenadas = filas.length === 3 && filas[1].endsWith(fin);
  if (segunda !== esperado) fallo(`US1 segunda confirmación: «${segunda}» (esperado «${esperado}»)`);
  else if (r.status() !== 201 || !conflicto.startsWith('La membresía ha cambiado') || recalculado === segunda) fallo(`US1 conflicto: ${r.status()}, «${conflicto}», «${recalculado}»`);
  else if (!encadenadas) fallo(`US1 anualidades: ${filas.join(' / ')}`);
  else ok('US1 renovación: «Empezará el …» al terminar la vigente; con otra alta entretanto, 409, ficha recargada y nueva confirmación; tres anualidades encadenadas');

  // Ficha del socio: anualidades con el origen en palabras (P15), nunca «Pago en línea».
  await pg.goto(`${base}/admin/area-penasagra/socios/${socioId}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-anualidades');
  const titulo = await textoDe(pg, '.area-admin-titulo-ficha');
  const tabla = await textoDe(pg, '.area-admin-anualidades');
  if (titulo !== `Socio n.º ${numeroSocio(numero)} · Lucía Prueba Peñasagra`) fallo(`US1 ficha del socio: «${titulo}»`);
  else if (!tabla.includes('Registrada por administración · Efectivo') || !tabla.includes('Cortesía') || tabla.includes('Pago en línea') || !tabla.includes('Cobrada el 01/12/2026')) fallo(`US1 anualidades: «${tabla}»`);
  else ok('US1 ficha del socio: número, nombre y anualidades «Registrada por administración · Efectivo» y «Cortesía»');

  // axe y desbordamiento a 360, 768, 1024 y 1440 px: ficha de la cuenta, diálogo y ficha del socio.
  const incidencias = [];
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    await abrirFichaCuenta(pg, lucia.id);
    await revisar(pg, ancho, 'ficha de la cuenta', incidencias);
    await pg.click('.area-admin-membresia button:has-text("Registrar anualidad")');
    await pg.waitForSelector('.area-dialogo');
    await revisar(pg, ancho, 'diálogo de alta (manual)', incidencias);
    await pg.check('#alta-origen-cortesia');
    await revisar(pg, ancho, 'diálogo de alta (cortesía)', incidencias);
    await pg.keyboard.press('Escape');
    await pg.goto(`${base}/admin/area-penasagra/socios/${socioId}`, { waitUntil: 'networkidle' });
    await pg.waitForSelector('.area-admin-anualidades');
    await revisar(pg, ancho, 'ficha del socio', incidencias);
  }
  await panel.close();
  if (incidencias.length) fallo(`US1 axe/desbordamiento:\n  ${incidencias.join('\n  ')}`);
  else ok(`US1 axe 0 incumplimientos y sin desbordamiento en 4 vistas a ${ANCHOS.join('/')} px`);
  return { lucia, socioId: Number(socioId), numero };
}

// ── US2 · El carnet en el inicio del área ───────────────────────────────────────────────────

/**
 * Concede una anualidad de cortesía por la API del panel (como el diálogo de alta). Una renovación
 * confirma el inicio que mostraría el diálogo (`inicioPrevisto`, el fin de la registrada).
 */
async function concederPorApi(panel, cuentaId, motivo = 'Anualidad de la verificación 014', inicioPrevisto = null) {
  const csrf = (await panel.cookies()).find((c) => c.name === 'penasagra_csrf')?.value ?? '';
  const r = await panel.request.post(`${base}/api/admin/area/cuentas/${cuentaId}/anualidades`, {
    headers: { Origin: origen, 'X-CSRF-Token': csrf },
    data: { plan: 'base', origen: 'cortesia', importe_centimos: 0, motivo, inicio_previsto: inicioPrevisto },
  });
  if (r.status() !== 201) throw Error(`no se pudo conceder la anualidad a ${cuentaId}: ${r.status()}`);
  return (await r.json()).id;
}

/** Abre el inicio del área y espera al bloque de membresía indicado. */
async function abrirInicio(pg, selector) {
  await pg.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
  await pg.waitForSelector(selector, { timeout: 15000 });
}

/** Lo que se sale del carnet o de la ventana (el carnet se lee entero, FR-018). */
async function recortes(pg, ancho) {
  return pg.evaluate((ancho) => {
    const carnet = document.querySelector('.area-carnet')?.getBoundingClientRect();
    if (!carnet) return ['sin carnet'];
    const fuera = [];
    if (carnet.left < 0 || carnet.right > ancho) fuera.push(`carnet ${Math.round(carnet.left)}–${Math.round(carnet.right)}`);
    for (const sel of ['.area-carnet-logo', '.area-carnet-numero', '.area-carnet-nombre', '.area-carnet-etiquetas', '.area-carnet-vigencia', '.area-carnet-qr', '.area-carnet-ampliar', '.area-carnet-lema']) {
      const r = document.querySelector(sel)?.getBoundingClientRect();
      if (!r) fuera.push(`${sel} no está`);
      else if (r.left < carnet.left - 0.5 || r.right > carnet.right + 0.5 || r.width === 0) fuera.push(`${sel} ${Math.round(r.left)}–${Math.round(r.right)}`);
    }
    return fuera;
  }, ancho);
}

async function us2({ lucia, numero }) {
  const { ctx: panel } = await contextoPanel();
  const finCadena = psql(`SELECT to_char(max(a.fin) AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') FROM anualidades a JOIN socios s ON s.id = a.socio_id WHERE s.cuenta_id = ${lucia.id}`);

  // Escenario 1: el carnet con todos sus datos, legible entero a cada ancho (escenario 7).
  const socia = await contextoConSesion(lucia.correo);
  const pg = await socia.newPage();
  const incidencias = [];
  const esperados = [`N.º de socio ${numeroSocio(numero)}`, 'Lucía Prueba Peñasagra', 'Base', 'Activa', `Válida hasta ${fechaHoraPeninsular(finCadena)}`, 'Ampliar QR', 'Corremos por Adriana'];
  let trazado = '';
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    await abrirInicio(pg, '.area-carnet');
    const carnet = await textoDe(pg, '.area-carnet');
    const faltan = esperados.filter((t) => !carnet.includes(t));
    if (faltan.length) incidencias.push(`${ancho}px carnet sin ${faltan.join(', ')}`);
    // Feature 018: las ventajas se piden aparte y llegan después que el carnet.
    await pg.waitForFunction(() => !document.querySelector('.area-ventajas')?.textContent.includes('Cargando'));
    const ventajas = await textoDe(pg, '.area-ventajas');
    if (!ventajas.includes('Aún no hay ventajas publicadas.')) incidencias.push(`${ancho}px ventajas: «${ventajas}»`);
    for (const r of await recortes(pg, ancho)) incidencias.push(`${ancho}px recortado: ${r}`);
    await revisar(pg, ancho, 'inicio con carnet', incidencias);
    trazado ||= (await pg.getAttribute('.area-carnet-qr path', 'd')) ?? '';
  }
  if (incidencias.length) fallo(`US2 carnet:\n  ${incidencias.join('\n  ')}`);
  else ok(`US2 carnet con número, nombre, modalidad, «Activa», «Válida hasta ${fechaHoraPeninsular(finCadena)}», QR y «Corremos por Adriana»; legible entero, axe 0 y sin desbordamiento a ${ANCHOS.join('/')} px`);

  // Escenario 2: «Ampliar QR» con el teclado; el foco queda dentro, Esc cierra y vuelve al botón.
  await pg.setViewportSize({ width: 360, height: 740 });
  await abrirInicio(pg, '.area-carnet');
  await pg.focus('.area-carnet-ampliar');
  await pg.keyboard.press('Enter');
  await pg.waitForSelector('.area-dialogo .area-carnet-qr-grande');
  const dialogo = [];
  await revisar(pg, 360, 'QR ampliado', dialogo);
  const dentro = [];
  for (let i = 0; i < 4; i++) {
    await pg.keyboard.press(i % 2 ? 'Shift+Tab' : 'Tab');
    dentro.push(await pg.evaluate(() => Boolean(document.activeElement?.closest('.area-dialogo'))));
  }
  const grande = await pg.evaluate(() => document.querySelector('.area-carnet-qr-grande')?.getBoundingClientRect().width ?? 0);
  const mismoTrazado = (await pg.getAttribute('.area-carnet-qr-grande path', 'd')) === trazado;
  await pg.keyboard.press('Escape');
  await pg.waitForSelector('.area-dialogo', { state: 'detached' });
  const vuelta = await pg.evaluate(() => document.activeElement?.classList.contains('area-carnet-ampliar'));
  if (dentro.includes(false) || !vuelta || grande < 250 || !mismoTrazado || dialogo.length) fallo(`US2 «Ampliar QR»: foco dentro ${dentro}, vuelta ${vuelta}, ${Math.round(grande)} px, mismo trazado ${mismoTrazado} ${dialogo.join(' ')}`);
  else ok(`US2 «Ampliar QR» con el teclado: QR de ${Math.round(grande)} px, el foco no sale del diálogo, Esc cierra y el foco vuelve al botón; axe 0`);

  // Escenario 3: el mismo QR en otro dispositivo (otra sesión).
  const otro = await contextoConSesion(lucia.correo, { viewport: { width: 1024, height: 900 } });
  const pg2 = await otro.newPage();
  await abrirInicio(pg2, '.area-carnet');
  const trazado2 = await pg2.getAttribute('.area-carnet-qr path', 'd');
  await otro.close();
  if (!trazado || trazado2 !== trazado) fallo('US2 el QR cambia entre dispositivos');
  else ok(`US2 el mismo QR en dos dispositivos (${trazado.length} caracteres de trazado)`);
  await socia.close();

  // Escenarios 4–6: sin membresía, caducada y suspendida, a cada ancho.
  const marta = await crearCuenta('Marta');
  const nuria = await crearCuenta('Nuria');
  const olga = await crearCuenta('Olga');
  const socioNuria = await concederPorApi(panel, nuria.id);
  const socioOlga = await concederPorApi(panel, olga.id);
  // Nuria: la anualidad se desplaza 13 meses atrás (caducada). Olga: suspendida por SQL.
  psql(`UPDATE anualidades SET inicio = inicio - interval '13 months', fin = fin - interval '13 months' WHERE socio_id = ${socioNuria}`);
  psql(`UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Verificación 014' WHERE id = ${socioOlga}`);
  const caducoNuria = psql(`SELECT to_char(fin AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') FROM anualidades WHERE socio_id = ${socioNuria}`);
  const numeroNuria = Number(psql(`SELECT numero FROM socios WHERE id = ${socioNuria}`));
  const casos = [
    { persona: marta, selector: '#hazte-socio', nombre: '«Hazte socio»', textos: ['Hazte socio', 'Base', 'Colaborador', 'Importe pendiente de aprobación', 'la asociación puede registrar tu cuota a mano', 'Contactar con la asociación'] },
    { persona: nuria, selector: '#renovar', nombre: '«Renovar»', textos: ['Renovar', `Caducó el ${fechaHoraPeninsular(caducoNuria)}.`, 'Tu carnet ya no es válido.', `número de socio, ${numeroSocio(numeroNuria)}`, 'Contactar con la asociación'] },
    { persona: olga, selector: '#suspendida', nombre: 'aviso de suspensión', textos: ['Membresía suspendida', 'tu carnet no es válido'] },
  ];
  const fallos = [];
  for (const caso of casos) {
    const ctx = await contextoConSesion(caso.persona.correo);
    const p = await ctx.newPage();
    for (const ancho of ANCHOS) {
      await p.setViewportSize({ width: ancho, height: 900 });
      await abrirInicio(p, caso.selector);
      if (caso.selector === '#hazte-socio') await p.waitForSelector('.area-modalidad', { timeout: 15000 });
      const region = `section[aria-labelledby="${caso.selector.slice(1)}"]`;
      const bloque = await textoDe(p, region);
      const faltan = caso.textos.filter((t) => !bloque.includes(t));
      if (faltan.length) fallos.push(`${ancho}px ${caso.nombre} sin ${faltan.join(', ')}`);
      if (/\d+,\d\d\s?€/.test(bloque)) fallos.push(`${ancho}px ${caso.nombre} con un importe`);
      if (await p.$('.area-carnet')) fallos.push(`${ancho}px ${caso.nombre} con carnet`);
      const enlace = await p.getAttribute(`${region} a.text-link`, 'href');
      if (enlace !== '/contacto') fallos.push(`${ancho}px ${caso.nombre}: enlace ${enlace}`);
      await revisar(p, ancho, caso.nombre, fallos);
    }
    await ctx.close();
  }
  await panel.close();
  if (fallos.length) fallo(`US2 inicio según la membresía:\n  ${fallos.join('\n  ')}`);
  else ok(`US2 «Hazte socio» (modalidades con «Importe pendiente de aprobación»), «Renovar» con «Caducó el …» y aviso de suspensión, sin carnet ni importes; axe 0 y sin desbordamiento a ${ANCHOS.join('/')} px`);
}

// ── US3 · Verificador público ───────────────────────────────────────────────────────────────

/**
 * Token del carnet vigente, derivado dentro del contenedor de la API con la clave que usa
 * (`CARNET_SECRETO` o la de desarrollo), sin copiarla aquí (research R8).
 */
function tokenDe(socioId) {
  const carnet = psql(`SELECT id FROM carnets WHERE socio_id = ${socioId} AND revocado_en IS NULL`);
  const codigo = `from app.core.config import get_settings; from app.services.carnets import derivar_token; print(derivar_token(get_settings().secreto_carnet, ${Number(carnet)}))`;
  return execFileSync('docker', ['compose', 'exec', '-T', 'api', 'python', '-c', codigo], { cwd: raiz, stdio: ['ignore', 'pipe', 'pipe'] })
    .toString()
    .trim();
}

const CABECERAS_VERIFICADOR = { 'referrer-policy': 'no-referrer', 'x-robots-tag': 'noindex', 'cache-control': 'no-store' };

function faltanCabeceras(cabeceras) {
  return Object.entries(CABECERAS_VERIFICADOR)
    .filter(([k, v]) => !(cabeceras[k] ?? '').includes(v))
    .map(([k]) => k);
}

async function us3({ lucia, socioId }) {
  const desde = new Date().toISOString();
  const token = tokenDe(socioId);
  const vigencia = psql(`SELECT to_char(max(fin) AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') FROM anualidades WHERE socio_id = ${socioId}`);
  const titular = `${lucia.nombre} ${lucia.apellidos[0]}.`;
  const comercio = await nuevoContexto();
  const pg = await comercio.newPage();
  const peticiones = [];
  pg.on('request', (r) => peticiones.push(new URL(r.url())));

  // Escenario 1 y SC-002: «Socio activo», titular y vigencia en menos de 2 s, a cada ancho.
  const incidencias = [];
  let peor = 0;
  let cabecerasPagina = {};
  let cabecerasApi = {};
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 800 });
    const api = pg.waitForResponse((r) => r.url().includes('/api/area/verificar/'));
    const inicio = Date.now();
    const documento = await pg.goto(`${base}/verificar/${token}`);
    await pg.waitForSelector('.area-verificador-activo', { timeout: 10000 });
    peor = Math.max(peor, Date.now() - inicio);
    cabecerasPagina = documento.headers();
    cabecerasApi = (await api).headers();
    const tarjeta = await textoDe(pg, '.area-verificador-tarjeta');
    for (const t of ['Socio activo', 'Asociación Peñasagra', `Titular${titular}`, `Válida hasta${fechaHoraPeninsular(vigencia)}`]) if (!tarjeta.replace(/\s/g, '').includes(t.replace(/\s/g, ''))) incidencias.push(`${ancho}px sin «${t}»: «${tarjeta}»`);
    if (tarjeta.includes(lucia.apellidos) || tarjeta.includes(lucia.correo)) incidencias.push(`${ancho}px muestra datos de más`);
    if ((await pg.$('header.header')) || (await pg.$('footer'))) incidencias.push(`${ancho}px con la cabecera o el pie de la web`);
    if ((await pg.getAttribute('.area-verificador-web', 'href')) !== '/') incidencias.push(`${ancho}px sin el enlace a la web`);
    await revisar(pg, ancho, 'verificador activo', incidencias);
  }
  const ajenas = peticiones.filter((u) => u.origin !== origen).map((u) => u.href);
  const contenido = peticiones.filter((u) => u.pathname === '/api/content').length;
  if (incidencias.length) fallo(`US3 verificador activo:\n  ${incidencias.join('\n  ')}`);
  else ok(`US3 «Socio activo — Asociación Peñasagra», «${titular}» y «Válida hasta ${fechaHoraPeninsular(vigencia)}», sin cabecera ni pie; axe 0 y sin desbordamiento a ${ANCHOS.join('/')} px`);
  if (peor >= 2000) fallo(`US3 el resultado tardó ${peor} ms (SC-002: menos de 2 s)`);
  else ok(`US3 resultado en ${peor} ms como máximo desde la navegación (SC-002 < 2 s)`);
  if (ajenas.length || contenido) fallo(`US3 peticiones: ${ajenas.join(', ')} y ${contenido} a /api/content`);
  else ok('US3 todas las peticiones al mismo origen y ninguna a /api/content');
  const faltanPagina = faltanCabeceras(cabecerasPagina);
  const faltanApi = faltanCabeceras(cabecerasApi);
  if (faltanPagina.length || faltanApi.length) fallo(`US3 cabeceras: página sin ${faltanPagina.join(', ')}; API sin ${faltanApi.join(', ')}`);
  else ok('US3 página y API con Referrer-Policy no-referrer, X-Robots-Tag noindex y Cache-Control no-store');

  // Escenario 2: un código alterado da «Membresía no activa», sin datos; uno mal formado, 404.
  await pg.setViewportSize({ width: 360, height: 800 });
  const alterado = token.slice(0, -1) + (token.endsWith('A') ? 'B' : 'A');
  await pg.goto(`${base}/verificar/${alterado}`);
  await pg.waitForSelector('.area-verificador-no_activo', { timeout: 10000 });
  const noActivo = await textoDe(pg, '.area-verificador-tarjeta');
  const sinDatos = [];
  await revisar(pg, 360, 'verificador no activo', sinDatos);
  const malFormado = await pg.goto(`${base}/verificar/abc`);
  if (!noActivo.includes('Membresía no activa') || noActivo.includes('Titular') || noActivo.includes(lucia.nombre) || sinDatos.length) fallo(`US3 no activo: «${noActivo}» ${sinDatos.join(' ')}`);
  else if (malFormado.status() !== 404) fallo(`US3 /verificar/abc da ${malFormado.status()}`);
  else ok('US3 código alterado: «Membresía no activa» sin ningún dato (axe 0); /verificar/abc da 404');

  // Escenario 4: la API falla → «No se ha podido verificar»; «Reintentar» lo resuelve.
  await pg.route('**/api/area/verificar/**', (ruta) => ruta.fulfill({ status: 500, contentType: 'application/json', body: '{"error":"Fallo de prueba."}' }));
  await pg.goto(`${base}/verificar/${token}`);
  await pg.waitForSelector('.area-verificador-error', { timeout: 10000 });
  const error = await textoDe(pg, '.area-verificador-tarjeta');
  const conError = [];
  await revisar(pg, 360, 'verificador con error', conError);
  await pg.unroute('**/api/area/verificar/**');
  await pg.click('.area-verificador-reintentar');
  const resuelto = await pg.waitForSelector('.area-verificador-activo', { timeout: 10000 }).then(() => true, () => false);
  await comercio.close();
  if (!error.includes('No se ha podido verificar') || !resuelto || conError.length) fallo(`US3 error: «${error}», resuelto ${resuelto} ${conError.join(' ')}`);
  else ok('US3 con la API caída: «No se ha podido verificar» (axe 0); «Reintentar» muestra «Socio activo»');

  // R10: el token no llega al registro de la API, que escribe la ruta con «…».
  const registro = execFileSync('docker', ['compose', 'logs', '--no-color', '--since', desde, 'api'], { cwd: raiz, stdio: ['ignore', 'pipe', 'pipe'] }).toString();
  const conToken = registro.split('\n').filter((l) => l.includes(token) || l.includes(alterado)).length;
  const lineas = registro.split('\n').filter((l) => l.includes('/api/area/verificar/')).length;
  if (conToken || !lineas || !registro.includes('/api/area/verificar/…')) fallo(`US3 registro: ${conToken} líneas con el token, ${lineas} del verificador`);
  else ok(`US3 el registro de la API escribe /api/area/verificar/… (${lineas} líneas) y nunca el token`);
}

// ── US4 · Vencimiento exacto y baja que revoca el carnet ────────────────────────────────────

const ISO = `'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'`;
const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

/** Resultado del verificador para un token, pedido como lo pide la página. */
async function resultadoDe(ctx, token) {
  const r = await ctx.request.get(`${base}/api/area/verificar/${token}`);
  return (await r.json()).resultado;
}

async function us4() {
  const { ctx: panel } = await contextoPanel();
  const paula = await crearCuenta('Paula');
  const rosa = await crearCuenta('Rosa');
  const socioPaula = await concederPorApi(panel, paula.id, 'Anualidad del vencimiento 014');
  const socioRosa = await concederPorApi(panel, rosa.id, 'Anualidad de la baja 014');
  await panel.close();
  const comercio = await nuevoContexto({ viewport: { width: 360, height: 800 } });
  const verificador = await comercio.newPage();
  const socia = await contextoConSesion(paula.correo, { viewport: { width: 360, height: 900 } });
  const inicio = await socia.newPage();

  // Escenario 1 (SC-003): el fin a 15 s por SQL; antes, activo; al pasar el fin, no activo, sin
  // ningún proceso de por medio.
  const token = tokenDe(socioPaula);
  psql(`UPDATE anualidades SET fin = now() + interval '15 seconds' WHERE socio_id = ${socioPaula}`);
  const fin = new Date(psql(`SELECT to_char(fin AT TIME ZONE 'UTC', ${ISO}) FROM anualidades WHERE socio_id = ${socioPaula}`));
  await verificador.goto(`${base}/verificar/${token}`);
  const antesVerificador = await verificador.waitForSelector('.area-verificador-activo', { timeout: 10000 }).then(() => true, () => false);
  await abrirInicio(inicio, '.area-carnet');
  const antesCarnet = await textoDe(inicio, '.area-carnet');
  const quedaba = fin.getTime() - Date.now();
  if (!antesVerificador || !antesCarnet.includes('Activa') || quedaba <= 0) fallo(`US4 antes del fin: verificador activo ${antesVerificador}, carnet «${antesCarnet}», quedaban ${quedaba} ms`);
  else ok(`US4 antes del fin (${Math.round(quedaba / 1000)} s): «Socio activo» en el verificador y el carnet «Activa» en el inicio`);

  await esperar(Math.max(0, fin.getTime() - Date.now()) + 1000);
  await verificador.reload();
  const despuesVerificador = await verificador.waitForSelector('.area-verificador-no_activo', { timeout: 10000 }).then(() => true, () => false);
  const tarjeta = despuesVerificador ? await textoDe(verificador, '.area-verificador-tarjeta') : '';
  await abrirInicio(inicio, '#renovar');
  const renovar = await textoDe(inicio, 'section[aria-labelledby="renovar"]');
  const carnetApi = (await socia.request.get(`${base}/api/area/yo/carnet`)).status();
  const caducada = `Caducó el ${fechaHoraPeninsular(fin.toISOString())}.`;
  if (!tarjeta.includes('Membresía no activa') || tarjeta.includes(paula.nombre) || !renovar.includes(caducada) || (await inicio.$('.area-carnet')) || carnetApi !== 403) fallo(`US4 después del fin: «${tarjeta}», «${renovar}», carnet ${carnetApi}`);
  else ok(`US4 al pasar el fin: «Membresía no activa» sin datos, «Renovar» con «${caducada}» y el carnet en 403, sin ningún proceso`);
  await socia.close();

  // Escenario 3: la baja revoca el carnet en la misma operación; número y anualidades quedan.
  const tokenRosa = tokenDe(socioRosa);
  const numeroRosa = psql(`SELECT numero FROM socios WHERE id = ${socioRosa}`);
  const antesBaja = await resultadoDe(comercio, tokenRosa);
  const sesionRosa = await contextoConSesion(rosa.correo);
  const csrf = (await sesionRosa.cookies()).find((c) => c.name === 'penasagra_socio_csrf')?.value ?? '';
  cuentasDeBaja.push(rosa.id);
  const baja = await sesionRosa.request.post(`${base}/api/area/yo/baja`, { headers: { Origin: origen, 'X-CSRF-Token': csrf }, data: { password: PASSWORD } });
  await sesionRosa.close();
  const despuesBaja = await resultadoDe(comercio, tokenRosa);
  const revocado = psql(`SELECT c.revocado_en = u.baja_en FROM carnets c JOIN socios s ON s.id = c.socio_id JOIN cuentas u ON u.id = s.cuenta_id WHERE s.id = ${socioRosa}`);
  const conserva = psql(`SELECT (SELECT numero FROM socios WHERE id = ${socioRosa}) || '/' || (SELECT count(*) FROM anualidades WHERE socio_id = ${socioRosa} AND revocada_en IS NULL)`);
  const auditoria = psql(`SELECT actor_tipo || ' ' || (datos->>'causa') FROM auditoria WHERE accion = 'carnet.revocado' AND entidad = 'socio' AND entidad_id = '${socioRosa}'`);
  if (antesBaja !== 'activo' || baja.status() !== 200 || despuesBaja !== 'no_activo' || revocado !== 't' || conserva !== `${numeroRosa}/1` || auditoria !== 'cuenta baja') fallo(`US4 baja: ${antesBaja} → ${baja.status()} → ${despuesBaja}; revocado ${revocado}; conserva ${conserva}; auditoría «${auditoria}»`);
  else ok(`US4 la baja revoca el carnet en la misma operación (auditado «carnet.revocado», causa baja): el verificador pasa a «no activo»; el número ${numeroSocio(numeroRosa)} y la anualidad se conservan`);
  await comercio.close();
}

// ── US5 · Buscar socios, ver su ficha y exportar ────────────────────────────────────────────

/** Filas visibles de la tabla de socios: número y nombre. */
async function filasSocios(pg) {
  return pg.$$eval('.area-admin-socios tbody tr', (trs) => trs.map((tr) => ({ numero: tr.cells[0].textContent.trim(), nombre: tr.cells[1].querySelector('strong')?.textContent.trim() ?? '' })));
}

/** Total de la API para unos filtros (lo que debe enseñar la tabla). */
async function totalApi(panel, filtros) {
  const r = await panel.request.get(`${base}/api/admin/area/socios?${new URLSearchParams({ ...filtros, limite: '100' })}`);
  return (await r.json()).total;
}

/** Espera a que la tabla (o el vacío) enseñe el total de la última respuesta del listado. */
async function esperarLista(pg, accion) {
  const respuesta = pg.waitForResponse((r) => r.url().includes('/api/admin/area/socios?') && r.request().method() === 'GET');
  await accion();
  const { total } = await (await respuesta).json();
  const esperado = total ? `de ${total}` : 'Sin resultados';
  await pg.waitForFunction((t) => (document.querySelector('.area-admin-paginacion .table-total')?.textContent ?? '').trim().endsWith(t), esperado, { timeout: 10000 });
}

async function us5({ lucia, numero }) {
  const { ctx: panel } = await contextoPanel({ viewport: { width: 1024, height: 900 }, acceptDownloads: true });
  // Una socia con un nombre que una hoja de cálculo tomaría por fórmula (FR-033, SC-007).
  const valeria = await crearCuenta('Valeria', 'Fórmula');
  psql(`UPDATE cuentas SET nombre = '=HIPERVINCULO("x")' WHERE id = ${valeria.id}`);
  const socioValeria = await concederPorApi(panel, valeria.id, 'Anualidad de la exportación 014');
  const pg = await panel.newPage();
  const incidencias = [];

  // Escenario 1: búsqueda por número y por nombre.
  await pg.goto(`${base}/admin/area-penasagra/socios`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-socios, .admin-empty', { timeout: 15000 });
  await esperarLista(pg, () => pg.fill('input[aria-label="Buscar socios"]', numeroSocio(numero)));
  const porNumero = await filasSocios(pg);
  if (!porNumero.some((f) => f.numero === numeroSocio(numero) && f.nombre.startsWith('Lucía'))) incidencias.push(`por número ${numeroSocio(numero)}: ${JSON.stringify(porNumero)}`);
  await esperarLista(pg, () => pg.fill('input[aria-label="Buscar socios"]', `lucia-${sufijo}`));
  const porNombre = await filasSocios(pg);
  if (porNombre.length !== 1 || porNombre[0].nombre !== `${lucia.nombre} ${lucia.apellidos}`) incidencias.push(`por correo: ${JSON.stringify(porNombre)}`);
  if (incidencias.length) fallo(`US5 búsqueda:\n  ${incidencias.join('\n  ')}`);
  else ok(`US5 búsqueda por número (${numeroSocio(numero)}) y por correo: la fila de ${lucia.nombre}`);

  // Escenario 2: filtros por estado con el total de la API, y la dirección que los conserva.
  await esperarLista(pg, () => pg.fill('input[aria-label="Buscar socios"]', sufijo));
  const totales = [];
  for (const [estado, nombres] of [['activa', ['Lucía', '=HIPERVINCULO']], ['caducada', ['Nuria', 'Paula']], ['suspendida', ['Olga']]]) {
    await esperarLista(pg, () => pg.selectOption('label:has-text("Membresía") select', estado));
    const filas = await filasSocios(pg);
    const esperado = await totalApi(panel, { q: sufijo, estado });
    const rango = await textoDe(pg, '.area-admin-paginacion .table-total');
    const faltan = nombres.filter((n) => !filas.some((f) => f.nombre.startsWith(n)));
    if (filas.length !== esperado || faltan.length || !rango.endsWith(`de ${esperado}`)) incidencias.push(`${estado}: ${filas.length} filas, API ${esperado}, «${rango}», faltan ${faltan.join(', ')}`);
    totales.push(`${estado} ${esperado}`);
  }
  const direccion = new URL(pg.url());
  await pg.reload({ waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-socios', { timeout: 10000 });
  const tras = { q: await pg.inputValue('input[aria-label="Buscar socios"]'), estado: await pg.inputValue('label:has-text("Membresía") select'), filas: (await filasSocios(pg)).length };
  if (direccion.searchParams.get('q') !== sufijo || direccion.searchParams.get('estado') !== 'suspendida' || tras.q !== sufijo || tras.estado !== 'suspendida' || tras.filas !== 1) incidencias.push(`dirección ${direccion.search} → ${JSON.stringify(tras)}`);
  if (incidencias.length) fallo(`US5 filtros:\n  ${incidencias.join('\n  ')}`);
  else ok(`US5 filtros por estado con el total de la API (${totales.join(', ')}); la dirección ${direccion.search} los conserva al recargar`);

  // Escenario 4: exportación con confirmación, descargada y leída.
  await esperarLista(pg, () => pg.selectOption('label:has-text("Membresía") select', ''));
  const totalExportar = await totalApi(panel, { q: sufijo });
  await pg.click('button:has-text("Exportar CSV")');
  await pg.waitForSelector('.area-dialogo');
  const aviso = await textoDe(pg, '.area-dialogo');
  const dialogo = [];
  await pg.setViewportSize({ width: 360, height: 800 });
  await revisar(pg, 360, 'diálogo de exportación', dialogo);
  await pg.setViewportSize({ width: 1024, height: 900 });
  const [descarga] = await Promise.all([pg.waitForEvent('download'), pg.click('.area-dialogo button:has-text("Exportar")')]);
  await pg.waitForSelector('.area-dialogo', { state: 'detached' });
  const bytes = readFileSync(await descarga.path());
  const textoCsv = bytes.toString('utf8');
  const lineas = textoCsv.replace(/^\uFEFF/, '').split('\r\n').filter(Boolean);
  const cabecera = 'Número;Nombre;Apellidos;Correo;Modalidad;Estado de la membresía;Estado de la cuenta;Alta inicial;Vencimiento;Renovación;Origen del alta';
  const filaValeria = lineas.find((l) => l.includes(valeria.correo)) ?? '';
  const auditoria = psql(`SELECT datos::text FROM auditoria WHERE accion = 'socios.exportados' AND creado_en >= ${literal(inicioPasada)}::timestamp AT TIME ZONE 'UTC' ORDER BY id DESC LIMIT 1`);
  const exportaciones = Number(psql(`SELECT count(*) FROM auditoria WHERE accion = 'socios.exportados' AND creado_en >= ${literal(inicioPasada)}::timestamp AT TIME ZONE 'UTC'`));
  const problemas = [];
  if (!aviso.includes(`El archivo llevará ${totalExportar} socios con los filtros actuales`) || dialogo.length) problemas.push(`diálogo «${aviso}» ${dialogo.join(' ')}`);
  if (!/^socios-\d{4}-\d{2}-\d{2}\.csv$/.test(descarga.suggestedFilename())) problemas.push(`nombre ${descarga.suggestedFilename()}`);
  if (bytes[0] !== 0xef || bytes[1] !== 0xbb || bytes[2] !== 0xbf) problemas.push('sin BOM');
  if (lineas[0] !== cabecera || lineas.length !== totalExportar + 1) problemas.push(`cabecera «${lineas[0]}», ${lineas.length - 1} filas de ${totalExportar}`);
  if (!filaValeria.includes(`;"'=HIPERVINCULO(""x"")";`) && !filaValeria.includes(`;'=HIPERVINCULO("x");`)) problemas.push(`fila de la fórmula: «${filaValeria}»`);
  if (exportaciones !== 1 || !auditoria.includes('"busqueda": true') || !auditoria.includes(`"filas": ${totalExportar}`) || auditoria.includes(sufijo)) problemas.push(`auditoría ${exportaciones}: ${auditoria}`);
  if (problemas.length) fallo(`US5 exportación:\n  ${problemas.join('\n  ')}`);
  else ok(`US5 exportación tras confirmar (axe 0 en el diálogo): ${descarga.suggestedFilename()} con BOM, cabecera y ${totalExportar} filas; la celda «=HIPERVINCULO…» lleva el apóstrofo; un único «socios.exportados» con busqueda: true y sin el texto buscado`);

  // Escenario 3 y vistas: la lista y la ficha a 4 anchos con axe 0.
  const vistas = [];
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    await pg.goto(`${base}/admin/area-penasagra/socios?q=${sufijo}`, { waitUntil: 'networkidle' });
    await pg.waitForSelector('.area-admin-socios', { timeout: 10000 });
    await revisar(pg, ancho, 'lista de socios', vistas);
    await pg.goto(`${base}/admin/area-penasagra/socios/${socioValeria}`, { waitUntil: 'networkidle' });
    await pg.waitForSelector('.area-admin-anualidades', { timeout: 10000 });
    const ficha = await textoDe(pg, '.admin-main');
    for (const t of ['Datos del socio', 'Anualidades', 'Cortesía', 'Últimas acciones', 'Anualidad registrada', 'Emitido el']) if (!ficha.includes(t)) vistas.push(`${ancho}px ficha sin «${t}»`);
    await revisar(pg, ancho, 'ficha del socio', vistas);
  }
  await panel.close();
  if (vistas.length) fallo(`US5 vistas:\n  ${vistas.join('\n  ')}`);
  else ok(`US5 lista y ficha (datos, anualidades con su origen, carnet y últimas acciones): axe 0 y sin desbordamiento a ${ANCHOS.join('/')} px`);
}

// ── US6 · Suspender, reactivar y regenerar el carnet ────────────────────────────────────────

async function abrirFichaSocio(pg, id) {
  await pg.goto(`${base}/admin/area-penasagra/socios/${id}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-anualidades', { timeout: 15000 });
}

/** Abre el diálogo de una acción de la ficha y lo revisa a los cuatro anchos (constitución I). */
async function abrirDialogo(pg, boton, incidencias) {
  await pg.click(`.area-admin-estado button:has-text("${boton}")`);
  await pg.waitForSelector('.area-dialogo');
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    await revisar(pg, ancho, `diálogo «${boton}»`, incidencias);
  }
  await pg.setViewportSize({ width: 1440, height: 900 });
}

/** Escribe el motivo, confirma y devuelve el aviso de la ficha (que recibe el foco). */
async function confirmarDialogo(pg, motivo) {
  await pg.fill('#motivo-socio', motivo);
  await pg.click('.area-dialogo button[type="submit"]');
  await pg.waitForSelector('.area-dialogo', { state: 'detached', timeout: 10000 });
  await pg.waitForSelector('.area-admin-aviso-accion > *', { timeout: 10000 });
  const foco = await pg.evaluate(() => document.activeElement?.classList.contains('area-admin-aviso-accion') ?? false);
  return { aviso: await textoDe(pg, '.area-admin-aviso-accion'), foco };
}

/** Lo que dice el verificador de un token, en la página que abre el comercio. */
async function verificadorDice(pg, token) {
  await pg.goto(`${base}/verificar/${token}`);
  await pg.waitForSelector('.area-verificador-activo, .area-verificador-no_activo', { timeout: 10000 });
  return textoDe(pg, '.area-verificador-tarjeta');
}

async function us6() {
  const { ctx: panel } = await contextoPanel({ viewport: { width: 1440, height: 900 } });
  const irene = await crearCuenta('Irene');
  const socioId = await concederPorApi(panel, irene.id, 'Anualidad de las acciones 014');
  const anualidades = () => psql(`SELECT count(*) || ' ' || coalesce(to_char(max(fin) AT TIME ZONE 'UTC', ${ISO}), '') FROM anualidades WHERE socio_id = ${socioId} AND revocada_en IS NULL`);
  const anualidadesAntes = anualidades();
  const token = tokenDe(socioId);
  const comercio = await nuevoContexto({ viewport: { width: 360, height: 800 } });
  const verificador = await comercio.newPage();
  const socia = await contextoConSesion(irene.correo, { viewport: { width: 360, height: 900 } });
  const inicio = await socia.newPage();
  const pg = await panel.newPage();
  const otra = await panel.newPage();
  await abrirFichaSocio(pg, socioId);
  await abrirFichaSocio(otra, socioId);
  const dialogos = [];

  // Escenario 1: suspender con motivo; la siguiente lectura ya dice «Membresía no activa».
  await abrirDialogo(pg, 'Suspender membresía', dialogos);
  const efecto = await textoDe(pg, '.area-dialogo');
  await pg.click('.area-dialogo button[type="submit"]');
  const sinMotivo = await pg.waitForSelector('#motivo-socio-error', { timeout: 5000 }).then(() => textoDe(pg, '#motivo-socio-error'), () => '');
  const motivoSuspension = 'Uso indebido del carnet (verificación 014)';
  const suspendida = await confirmarDialogo(pg, motivoSuspension);
  const lateral = await textoDe(pg, '.area-admin-estado');
  const tarjeta = await verificadorDice(verificador, token);
  await abrirInicio(inicio, '#suspendida');
  const aviso = await textoDe(inicio, 'section[aria-labelledby="suspendida"]');
  const carnetApi = (await socia.request.get(`${base}/api/area/yo/carnet`)).status();
  const auditada = psql(`SELECT count(*) FROM auditoria WHERE accion = 'socio.suspendido' AND entidad_id = '${socioId}' AND motivo = ${literal(motivoSuspension)}`);
  const problemas = [];
  if (!efecto.includes('El carnet dejará de valer al instante')) problemas.push(`diálogo «${efecto}»`);
  if (!sinMotivo.startsWith('Escribe el motivo')) problemas.push(`sin motivo: «${sinMotivo}»`);
  if (!suspendida.aviso.includes('Membresía suspendida. El carnet ya no es válido.') || !suspendida.foco) problemas.push(`aviso «${suspendida.aviso}», foco ${suspendida.foco}`);
  if (!lateral.includes('Suspendida') || !lateral.includes('Reactivar membresía') || lateral.includes('Suspender membresía')) problemas.push(`lateral «${lateral}»`);
  if (!tarjeta.includes('Membresía no activa') || tarjeta.includes(irene.nombre)) problemas.push(`verificador «${tarjeta}»`);
  if (!aviso.includes('Membresía suspendida') || (await inicio.$('.area-carnet')) || carnetApi !== 403) problemas.push(`inicio «${aviso}», carnet ${carnetApi}`);
  if (anualidades() !== anualidadesAntes || auditada !== '1') problemas.push(`anualidades ${anualidades()} (antes ${anualidadesAntes}), auditoría ${auditada}`);
  if (problemas.length) fallo(`US6 suspender:\n  ${problemas.join('\n  ')}`);
  else ok('US6 suspender: el motivo es obligatorio; aviso con el foco; el verificador dice «Membresía no activa» sin datos, el inicio muestra el aviso y el carnet da 403; anualidades intactas y «socio.suspendido» auditado');

  // Escenario 3: la segunda pestaña, con la ficha anterior, recibe el conflicto y no pisa nada.
  await otra.click('.area-admin-estado button:has-text("Suspender membresía")');
  await otra.waitForSelector('.area-dialogo');
  const conflicto = await confirmarDialogo(otra, 'Segundo intento desde otra pestaña');
  await otra.waitForSelector('.area-admin-estado button:has-text("Reactivar membresía")', { timeout: 10000 });
  const guardado = psql(`SELECT motivo_suspension || ' / ' || (SELECT count(*) FROM auditoria WHERE accion = 'socio.suspendido' AND entidad_id = '${socioId}') FROM socios WHERE id = ${socioId}`);
  if (!conflicto.aviso.includes('Otra persona ha cambiado esta ficha') || !conflicto.aviso.includes('Se ha recargado con los datos actuales') || guardado !== `${motivoSuspension} / 1`) fallo(`US6 conflicto: «${conflicto.aviso}»; guardado «${guardado}»`);
  else ok('US6 conflicto con dos pestañas: la segunda avisa «Otra persona ha cambiado esta ficha…», recarga la ficha (ya suspendida) y no sobrescribe el motivo ni audita otra suspensión');

  // Escenario 2: reactivar con motivo vuelve a «Socio activo» sin crear anualidades.
  await abrirDialogo(pg, 'Reactivar membresía', dialogos);
  const efectoReactivar = await textoDe(pg, '.area-dialogo');
  const reactivada = await confirmarDialogo(pg, 'Aclarado con la socia (verificación 014)');
  const activa = await verificadorDice(verificador, token);
  if (!efectoReactivar.includes('No se crea ninguna anualidad ni equivale a un pago') || !reactivada.aviso.includes('Membresía reactivada.') || !activa.includes('Socio activo') || anualidades() !== anualidadesAntes || !(await textoDe(pg, '.area-admin-estado')).includes('Suspender membresía')) fallo(`US6 reactivar: «${reactivada.aviso}», verificador «${activa}», anualidades ${anualidades()}`);
  else ok('US6 reactivar: «Membresía reactivada.», el verificador vuelve a «Socio activo» y no se crea ninguna anualidad');

  // Escenario 4: regenerar; el QR anterior deja de valer al instante y el nuevo vale.
  const qrAntes = (await (await socia.request.get(`${base}/api/area/yo/carnet`)).json()).qr.trazado;
  await abrirDialogo(pg, 'Regenerar carnet', dialogos);
  const regenerado = await confirmarDialogo(pg, 'Móvil perdido (verificación 014)');
  const nuevo = tokenDe(socioId);
  const anterior = await verificadorDice(verificador, token);
  const actual = await verificadorDice(verificador, nuevo);
  const qrDespues = (await (await socia.request.get(`${base}/api/area/yo/carnet`)).json()).qr.trazado;
  const regeneracion = psql(`SELECT count(*) FROM auditoria WHERE accion = 'carnet.regenerado' AND entidad_id = '${socioId}' AND actor_tipo = 'administrador' AND datos->>'causa' = 'panel' AND motivo = 'Móvil perdido (verificación 014)'`);
  if (!regenerado.aviso.includes('Carnet regenerado') || nuevo === token || !anterior.includes('Membresía no activa') || !actual.includes('Socio activo') || qrAntes === qrDespues || regeneracion !== '1') fallo(`US6 regenerar: «${regenerado.aviso}»; anterior «${anterior}», nuevo «${actual}», QR cambiado ${qrAntes !== qrDespues}, auditoría ${regeneracion}`);
  else ok('US6 regenerar: el QR anterior dice «Membresía no activa» al instante, el nuevo «Socio activo», el carnet del área cambia de QR y «carnet.regenerado» queda auditado con causa panel');

  if (dialogos.length) fallo(`US6 diálogos:\n  ${dialogos.join('\n  ')}`);
  else ok(`US6 los tres diálogos (suspender, reactivar, regenerar): axe 0 y sin desbordamiento a ${ANCHOS.join('/')} px`);
  await comercio.close();
  await socia.close();
  await panel.close();
}

// ── US7 · Configurar los planes ─────────────────────────────────────────────────────────────

const planDe = (id) => psql(`SELECT coalesce(importe_centimos::text, 'nulo') || ' | ' || descripcion || ' | ' || version FROM planes_socio WHERE id = ${id}`);

async function abrirEditorPlan(pg, id) {
  await pg.goto(`${base}/admin/area-penasagra/planes/${id}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('#plan-nombre', { timeout: 15000 });
}

/** Pulsa «Guardar cambios» y espera al aviso del editor (lo hecho o el error). */
async function guardarPlan(pg) {
  await pg.click('.area-admin-editor-plan button[type="submit"]');
  await pg.waitForSelector('.area-admin-aviso-accion > *', { timeout: 10000 });
  return textoDe(pg, '.area-admin-aviso-accion');
}

async function us7() {
  const { ctx: panel } = await contextoPanel({ viewport: { width: 1440, height: 900 } });
  const elena = await crearCuenta('Elena');
  const baseId = Number(psql("SELECT id FROM planes_socio WHERE codigo = 'base'"));
  const nombres = psql("SELECT string_agg(nombre, ',' ORDER BY codigo) FROM planes_socio");
  const anualidades = () => psql(`SELECT count(*) || ' / ' || coalesce(sum(importe_centimos), 0) FROM anualidades`);
  const anualidadesAntes = anualidades();
  const pg = await panel.newPage();

  // Escenario 1: exactamente dos planes, sin «Nuevo plan»; lista y editor a cuatro anchos.
  const vistas = [];
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    await pg.goto(`${base}/admin/area-penasagra/planes`, { waitUntil: 'networkidle' });
    await pg.waitForSelector('.area-admin-planes', { timeout: 15000 });
    await revisar(pg, ancho, 'lista de planes', vistas);
    await abrirEditorPlan(pg, baseId);
    await revisar(pg, ancho, 'editor del plan', vistas);
  }
  await pg.setViewportSize({ width: 1440, height: 900 });
  await pg.goto(`${base}/admin/area-penasagra/planes`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-planes', { timeout: 15000 });
  const tarjetas = await pg.$$eval('.area-admin-plan h3', (hs) => hs.map((h) => h.textContent.trim()).join(','));
  const lista = await textoDe(pg, '.admin-main');
  if (tarjetas !== nombres || lista.includes('Nuevo plan') || vistas.length) fallo(`US7 lista: «${tarjetas}» (base: ${nombres}) ${vistas.join(' ')}`);
  else ok(`US7 «Planes»: exactamente ${nombres.replace(',', ' y ')}, sin «Nuevo plan»; lista y editor con axe 0 y sin desbordamiento a ${ANCHOS.join('/')} px`);

  // Escenario 3: precios y renovación automática, editables desde las features 015 (US9) y 016
  // (US10). Sus recorridos están en `verificar-area-pagos.mjs` y `verificar-area-renovacion.mjs`.
  await pg.click(`a[href="/admin/area-penasagra/planes/${baseId}"]`);
  await pg.waitForSelector('#plan-nombre', { timeout: 15000 });
  const desactivados = await pg.$$eval('#plan-precio-unico, #plan-precio-recurrente, .area-admin-pago-en-linea input[type="checkbox"]', (els) => els.map((e) => e.disabled));
  if (JSON.stringify(desactivados) !== '[false,false,false]') fallo(`US7 campos del pago en línea: ${JSON.stringify(desactivados)}`);
  else ok('US7 precio único, precio recurrente y renovación automática, editables (015 y 016)');

  // Un importe no válido se avisa junto al campo, con el foco en él, y no se guarda nada.
  const antes = planDe(baseId);
  await pg.fill('#plan-importe', '12,345');
  await pg.click('.area-admin-editor-plan button[type="submit"]');
  const errorImporte = await pg.waitForSelector('#plan-importe-error', { timeout: 5000 }).then(() => textoDe(pg, '#plan-importe-error'), () => '');
  const foco = await pg.evaluate(() => document.activeElement?.id);
  if (!errorImporte.startsWith('Escribe el importe en euros') || foco !== 'plan-importe' || planDe(baseId) !== antes) fallo(`US7 importe no válido: «${errorImporte}», foco ${foco}, plan ${planDe(baseId)}`);
  else ok('US7 «12,345» se avisa junto al importe, con el foco en el campo, sin guardar nada');

  // Escenario 2: importe y descripción de Base; «Hazte socio» lo muestra sin dejar contratar y
  // las anualidades ya registradas no cambian.
  const descripcion = `Cuota de prueba de la verificación ${sufijo}.`;
  await pg.fill('#plan-importe', '20');
  await pg.fill('#plan-descripcion', descripcion);
  const guardado = await guardarPlan(pg);
  const tras = planDe(baseId);
  const versionAntes = Number(antes.split(' | ').at(-1));
  const auditado = psql(`SELECT count(*) FROM auditoria WHERE accion = 'plan.actualizado' AND entidad_id = '${baseId}' AND creado_en >= ${literal(inicioPasada)}::timestamp AT TIME ZONE 'UTC'`);
  const socia = await contextoConSesion(elena.correo, { viewport: { width: 360, height: 900 } });
  const inicio = await socia.newPage();
  await abrirInicio(inicio, '#hazte-socio');
  await inicio.waitForSelector('.area-modalidad', { timeout: 15000 });
  const modalidad = (await inicio.$$eval('.area-modalidad', (ls) => ls.map((l) => l.textContent.replace(/\s+/g, ' ').trim()))).find((t) => t.includes(descripcion)) ?? '';
  const contratar = await inicio.$$eval('section[aria-labelledby="hazte-socio"] button, section[aria-labelledby="hazte-socio"] a', (els) => els.map((e) => e.textContent.trim()).filter((t) => /contratar|pagar|hazte socio ahora/i.test(t)));
  const zonaArea = [];
  await revisar(inicio, 360, '«Hazte socio» con importe', zonaArea);
  await socia.close();
  if (guardado !== 'Plan guardado.' || tras !== `2000 | ${descripcion} | ${versionAntes + 1}` || auditado !== '1') fallo(`US7 guardar: «${guardado}», plan ${tras}, auditoría ${auditado}`);
  else ok(`US7 importe «20» y descripción guardados (2000 céntimos, versión ${versionAntes + 1}, «plan.actualizado» auditado)`);
  if (!modalidad.includes('20,00 €') || !modalidad.includes('El alta en línea está temporalmente indisponible.') || contratar.length || zonaArea.length || anualidades() !== anualidadesAntes) fallo(`US7 área: «${modalidad}», botones ${contratar.join(', ')}, ${zonaArea.join(' ')}, anualidades ${anualidades()} (antes ${anualidadesAntes})`);
  else ok('US7 «Hazte socio» de una cuenta sin membresía muestra «20,00 €» y la descripción, sin opción de contratar (axe 0 a 360 px); las anualidades registradas no cambian');

  // Escenario 5: dos pestañas; la segunda recibe el conflicto, no pisa nada y recarga el plan.
  const primera = await panel.newPage();
  const segunda = await panel.newPage();
  await abrirEditorPlan(primera, baseId);
  await abrirEditorPlan(segunda, baseId);
  const otraDescripcion = `Cambio de la primera pestaña ${sufijo}.`;
  await primera.fill('#plan-descripcion', otraDescripcion);
  const primeraGuarda = await guardarPlan(primera);
  await segunda.fill('#plan-importe', '25');
  const conflicto = await guardarPlan(segunda);
  const conflictoAxe = [];
  await revisar(segunda, 1440, 'editor con conflicto', conflictoAxe);
  const trasConflicto = planDe(baseId);
  await segunda.click('button:has-text("Recargar el plan")');
  const recargado = await segunda
    .waitForFunction((d) => document.querySelector('#plan-descripcion')?.value === d, otraDescripcion, { timeout: 10000 })
    .then(() => segunda.inputValue('#plan-importe'), () => '');
  if (primeraGuarda !== 'Plan guardado.' || !conflicto.includes('Otra persona ha guardado este plan') || !conflicto.includes('Recargar el plan') || trasConflicto !== `2000 | ${otraDescripcion} | ${versionAntes + 2}` || recargado !== '20,00' || conflictoAxe.length)
    fallo(`US7 conflicto: «${conflicto}», plan ${trasConflicto}, recargado «${recargado}» ${conflictoAxe.join(' ')}`);
  else ok('US7 conflicto con dos pestañas: la segunda avisa «Otra persona ha guardado este plan…» sin sobrescribir (axe 0) y «Recargar el plan» trae los datos actuales');

  await panel.close();
  restaurarPlanes();
  const restaurado = psql('SELECT json_agg(p ORDER BY id) FROM planes_socio p') === planesPrevios;
  if (!restaurado) fallo('US7 los planes no quedan como estaban');
  else ok('US7 los planes quedan como estaban (importe, descripción y versión)');
}

// ── US10 · Crear cuenta e invitar (decisión P22) ─────────────────────────────────────────────

const ASUNTO_INVITACION = 'Activa tu cuenta del Área Peñasagra';

/** El enlace de la invitación en la base: en el origen de la verificación, no en el configurado. */
const enOrigen = (enlace) => `${base}${new URL(enlace).pathname}${new URL(enlace).search}`;

/** Id del elemento con el foco, esperando a que lo mueva el `requestAnimationFrame` de la vista. */
async function focoEn(pg, id) {
  return pg.waitForFunction((i) => document.activeElement?.id === i, id, { timeout: 3000 }).then(
    () => id,
    () => pg.evaluate(() => document.activeElement?.id ?? ''),
  );
}

async function abrirDialogoInvitar(pg) {
  await pg.click('button:has-text("Crear cuenta e invitar")');
  await pg.waitForSelector('.area-dialogo #invitar-nombre', { timeout: 10000 });
}

async function us10() {
  const { ctx: panel } = await contextoPanel({ viewport: { width: 1440, height: 900 } });
  const pg = await panel.newPage();
  const rosa = { nombre: 'Rosa', apellidos: 'Invitada Peñasagra', correo: correoDe('rosa') };

  // Escenario 1: el diálogo a cuatro anchos; vacío avisa junto a cada campo con el foco en el primero.
  const vistas = [];
  await pg.goto(`${base}/admin/area-penasagra/cuentas`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-cabecera-lista', { timeout: 15000 });
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    await abrirDialogoInvitar(pg);
    await revisar(pg, ancho, 'diálogo «Crear cuenta e invitar»', vistas);
    await pg.keyboard.press('Escape');
    await pg.waitForSelector('.area-dialogo', { state: 'detached', timeout: 5000 });
  }
  await pg.setViewportSize({ width: 1440, height: 900 });
  await abrirDialogoInvitar(pg);
  await pg.click('.area-dialogo button[type="submit"]');
  await pg.waitForSelector('#invitar-correo-error', { timeout: 5000 });
  const errores = await pg.$$eval('.area-dialogo .area-error-campo', (es) => es.length);
  const focoVacio = await focoEn(pg, 'invitar-nombre');
  await pg.fill('#invitar-nombre', rosa.nombre);
  await pg.fill('#invitar-apellidos', rosa.apellidos);
  await pg.fill('#invitar-correo', `  ${rosa.correo.toUpperCase()} `);
  await pg.click('.area-dialogo button[type="submit"]');
  await pg.waitForSelector('#invitar-ficha', { timeout: 15000 });
  const hecho = await textoDe(pg, '.area-dialogo');
  const focoHecho = await focoEn(pg, 'invitar-ficha');
  await revisar(pg, 1440, 'cuenta creada e invitada', vistas);
  const fila = psql(`SELECT id || ' | ' || hash_password || ' | ' || coalesce(condiciones_version, 'nula') || ' | ' || (invitada_por IS NOT NULL) || ' | ' || (correo_verificado_en IS NULL) FROM cuentas WHERE correo = ${literal(rosa.correo)}`);
  rosa.id = Number(fila.split(' | ')[0]);
  const auditada = psql(`SELECT count(*) FROM auditoria WHERE accion = 'cuenta.invitada' AND entidad_id = '${rosa.id}'`);
  if (errores !== 3 || focoVacio !== 'invitar-nombre' || !hecho.includes(`Hemos enviado la invitación a ${rosa.correo}`) || focoHecho !== 'invitar-ficha' || fila !== `${rosa.id} | ! | nula | true | true` || auditada !== '1' || vistas.length)
    fallo(`US10 crear e invitar: ${errores} errores, foco ${focoVacio}/${focoHecho}, «${hecho}», cuenta ${fila}, auditoría ${auditada} ${vistas.join(' ')}`);
  else ok(`US10 «Crear cuenta e invitar»: avisa los 3 campos vacíos (foco en el nombre); crea la cuenta pendiente (sin contraseña ni condiciones), normaliza el correo, audita y lleva el foco a «Abrir la ficha»; axe 0 a ${ANCHOS.join('/')} px`);

  // Escenario 2: el mismo correo otra vez → lo dice y enlaza a la ficha existente, sin crear otra.
  await pg.click('.area-dialogo button:has-text("Cerrar")');
  await pg.waitForSelector('.area-dialogo', { state: 'detached', timeout: 5000 });
  await abrirDialogoInvitar(pg);
  await pg.fill('#invitar-nombre', 'Otra');
  await pg.fill('#invitar-apellidos', 'Persona');
  await pg.fill('#invitar-correo', rosa.correo);
  await pg.click('.area-dialogo button[type="submit"]');
  await pg.waitForSelector('.area-dialogo .error-message a', { timeout: 10000 });
  const existe = await textoDe(pg, '.area-dialogo .error-message');
  const enlaceFicha = await pg.getAttribute('.area-dialogo .error-message a', 'href');
  const cuantas = psql(`SELECT count(*) FROM cuentas WHERE correo = ${literal(rosa.correo)}`);
  if (!existe.includes('Ya existe una cuenta con ese correo.') || enlaceFicha !== `/admin/area-penasagra/cuentas/${rosa.id}` || cuantas !== '1') fallo(`US10 correo repetido: «${existe}» → ${enlaceFicha}, ${cuantas} cuentas`);
  else ok('US10 un correo con cuenta: «Ya existe una cuenta con ese correo.» con «Abrir la ficha de esa cuenta», sin crear otra');
  await pg.keyboard.press('Escape');

  // FR-044: antes de aceptar no se entra con ninguna contraseña.
  const anonimo = await nuevoContexto();
  const acceso = await anonimo.request.post(`${base}/api/area/sesion`, { headers: { Origin: origen }, data: { correo: rosa.correo, password: PASSWORD } });
  const accesoCuerpo = await acceso.json();
  await anonimo.close();
  if (acceso.status() !== 401 || accesoCuerpo.error !== 'Correo o contraseña incorrectos.') fallo(`US10 acceso antes de aceptar: ${acceso.status()} ${JSON.stringify(accesoCuerpo)}`);
  else ok('US10 antes de aceptar, el acceso falla con el 401 genérico');

  // Escenario 7: la anualidad se registra sin esperar a que la active.
  await concederPorApi(panel, rosa.id, 'Cuota pagada en mano por una persona invitada');
  const numero = Number(psql(`SELECT numero FROM socios WHERE cuenta_id = ${rosa.id}`));

  // Escenario 6: la ficha muestra la invitación pendiente; «Reenviar invitación» invalida el enlace anterior.
  const primero = await esperarCorreo(rosa.correo, ASUNTO_INVITACION);
  const enlaceViejo = enlaceDe(primero, 'invitacion');
  const fichaVistas = [];
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    await abrirFichaCuenta(pg, rosa.id);
    await revisar(pg, ancho, 'ficha de la cuenta invitada', fichaVistas);
  }
  await pg.setViewportSize({ width: 1440, height: 900 });
  const estado = await textoDe(pg, '.area-admin-estado');
  await pg.click('.area-admin-estado button:has-text("Reenviar invitación")');
  await pg.waitForSelector('.area-dialogo', { timeout: 5000 });
  await revisar(pg, 1440, 'diálogo «Reenviar invitación»', fichaVistas);
  await pg.click('.area-dialogo button[type="submit"]');
  await pg.waitForSelector('.area-admin-aviso-accion .success-message', { timeout: 10000 });
  const aviso = await textoDe(pg, '.area-admin-aviso-accion');
  const segundo = await esperarCorreo(rosa.correo, ASUNTO_INVITACION, { excluir: new Set([primero?.ID]) });
  const enlace = enlaceDe(segundo, 'invitacion');
  if (!enlaceViejo || !enlace || enlace === enlaceViejo || !estado.includes('Invitación pendiente') || estado.includes('Reenviar verificación') || !aviso.includes('Se ha enviado una invitación nueva.') || fichaVistas.length)
    fallo(`US10 reenviar: estado «${estado}», aviso «${aviso}», enlaces ${Boolean(enlaceViejo)}/${Boolean(enlace)} ${fichaVistas.join(' ')}`);
  else ok(`US10 ficha con «Invitación pendiente» y «Reenviar invitación» (sin «Reenviar verificación»): llega un enlace nuevo a Mailpit; axe 0 a ${ANCHOS.join('/')} px`);

  // Escenario 3 (SC-012): se abre el enlace del correo, el token sale de la URL, se fija la
  // contraseña aceptando las condiciones y se ve el carnet, en menos de 3 minutos.
  const persona = await nuevoContexto();
  const pp = await persona.newPage();
  const formVistas = [];
  const crono = Date.now();
  for (const ancho of ANCHOS) {
    await pp.setViewportSize({ width: ancho, height: 900 });
    await pp.goto(enOrigen(enlace), { waitUntil: 'networkidle' });
    await pp.waitForSelector('#invitacion-password', { timeout: 15000 });
    await revisar(pp, ancho, 'activar la cuenta', formVistas);
  }
  const sinToken = !new URL(pp.url()).search.includes('token');
  // La activación y el carnet, en un móvil de 360 px.
  await pp.setViewportSize({ width: 360, height: 900 });
  await pp.click('button:has-text("Activar mi cuenta")');
  await pp.waitForSelector('#invitacion-password-error', { timeout: 5000 });
  const focoClave = await focoEn(pp, 'invitacion-password');
  await pp.fill('#invitacion-password', PASSWORD);
  await pp.check('#invitacion-acepta');
  await pp.click('button:has-text("Activar mi cuenta")');
  await pp.waitForURL(`${base}/area-penasagra`, { timeout: 15000 });
  await pp.waitForSelector('.area-carnet', { timeout: 15000 });
  const segundos = (Date.now() - crono) / 1000;
  const carnet = await textoDe(pp, '.area-carnet');
  await revisar(pp, 360, 'inicio con el carnet tras activar', formVistas);
  const cuenta = psql(`SELECT (condiciones_aceptadas_en IS NOT NULL) || ' | ' || (correo_verificado_en IS NOT NULL) || ' | ' || (hash_password LIKE '$argon2id$%') FROM cuentas WHERE id = ${rosa.id}`);
  const aceptada = psql(`SELECT count(*) FROM auditoria WHERE accion = 'cuenta.invitacion_aceptada' AND actor_id = ${rosa.id}`);
  if (!sinToken || focoClave !== 'invitacion-password' || !carnet.includes(numeroSocio(numero)) || !carnet.includes('Rosa') || segundos >= 180 || cuenta !== 'true | true | true' || aceptada !== '1' || formVistas.length)
    fallo(`US10 activar: token fuera ${sinToken}, foco ${focoClave}, carnet «${carnet}», ${segundos} s, cuenta ${cuenta}, auditoría ${aceptada} ${formVistas.join(' ')}`);
  else ok(`US10 enlace de Mailpit: el token sale de la URL, la contraseña vacía se avisa con el foco en ella y, al activar, la sesión queda abierta y se ve el carnet n.º ${numeroSocio(numero)} en ${segundos.toFixed(1)} s (SC-012 < 180 s); axe 0 a ${ANCHOS.join('/')} px`);

  // Escenario 4: el enlace usado y el sustituido ya no valen; se explica cómo pedir otro.
  const otra = await nuevoContexto({ viewport: { width: 360, height: 900 } });
  const po = await otra.newPage();
  const usado = [];
  for (const [url, esperado] of [
    [enOrigen(enlace), 'Este enlace ya se ha usado.'],
    [enOrigen(enlaceViejo), 'El enlace no es válido. Pide uno nuevo.'],
  ]) {
    await po.goto(url, { waitUntil: 'networkidle' });
    await po.fill('#invitacion-password', 'otra frase de prueba larga');
    await po.check('#invitacion-acepta');
    await po.click('button:has-text("Activar mi cuenta")');
    await po.waitForSelector('.area-estado-error', { timeout: 10000 });
    const texto = await textoDe(po, '.area-estado-error');
    const pedir = await po.getAttribute('.area-estado-error a.button', 'href');
    if (!texto.includes('Este enlace no sirve') || !texto.includes(esperado) || pedir !== '/area-penasagra/recuperar') usado.push(`«${texto}» → ${pedir}`);
    await revisar(po, 360, `enlace que no sirve (${esperado})`, usado);
  }
  await otra.close();
  await persona.close();
  if (usado.length) fallo(`US10 enlaces que no sirven: ${usado.join(' ')}`);
  else ok('US10 el enlace ya usado dice «Este enlace ya se ha usado.» y el sustituido «El enlace no es válido…», con «Pedir otro enlace» (axe 0 a 360 px)');

  await panel.close();
}

// ── US8 · Resumen del área con el bloque de socios ──────────────────────────────────────────

const INDICADORES_RESUMEN = [
  ['Socios vigentes', (s) => s.vigentes],
  ['Caducan en 7 días', (s) => s.caducan_7],
  ['Caducan en 30 días', (s) => s.caducan_30],
  ['Socios caducados', (s) => s.caducados],
  ['Socios suspendidos', (s) => s.suspendidos],
  ['Pago en línea', (s) => s.altas.stripe],
  ['Registradas por administración', (s) => s.altas.manual],
  ['Cortesía', (s) => s.altas.cortesia],
];

const DIA_MADRID = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Madrid' });
const diaMadrid = (fecha) => DIA_MADRID.format(fecha);
const fechaDia = (dia) => dia.split('-').reverse().join('/');

/** Altas de un periodo por el origen de la primera anualidad, contadas directamente en la base. */
function altasPorSql(desde, hasta) {
  const fila = psql(`SELECT string_agg(o || '=' || n, ' ' ORDER BY o) FROM (SELECT o, count(s.id) AS n FROM unnest(ARRAY['cortesia','manual','stripe']) AS o LEFT JOIN socios s ON (SELECT a.origen FROM anualidades a WHERE a.socio_id = s.id ORDER BY a.id LIMIT 1) = o AND (s.creado_en AT TIME ZONE 'Europe/Madrid')::date BETWEEN ${literal(desde)} AND ${literal(hasta)} GROUP BY o) t`);
  return Object.fromEntries(fila.split(' ').map((par) => par.split('=')).map(([o, n]) => [o, Number(n)]));
}

async function abrirResumen(pg) {
  await pg.goto(`${base}/admin/area-penasagra`, { waitUntil: 'networkidle' });
  await pg.waitForSelector('.area-admin-indicadores', { timeout: 15000 });
}

/** Número, título y destino de cada tarjeta del resumen. */
async function tarjetasResumen(pg) {
  return pg.$$eval('.admin-stat-grid > a', (as) => as.map((a) => ({ titulo: a.querySelector('span')?.textContent ?? '', numero: Number(a.querySelector('strong')?.textContent), href: a.getAttribute('href') })));
}

/** Total que enseña el listado de socios: «Del 1 al 3 de 3» o «Sin resultados». */
async function totalListado(pg) {
  await pg.waitForSelector('.area-admin-paginacion .table-total', { timeout: 15000 });
  const texto = await textoDe(pg, '.area-admin-paginacion .table-total');
  return texto === 'Sin resultados' ? 0 : Number(texto.match(/de (\d+)$/)?.[1] ?? Number.NaN);
}

/** Pulsa la tarjeta del resumen y devuelve el total del listado que abre. */
async function abrirIndicador(pg, titulo) {
  const tarjeta = pg.locator('.admin-stat-grid > a').filter({ has: pg.locator('span', { hasText: new RegExp(`^${titulo}$`) }) });
  await Promise.all([pg.waitForURL(/\/admin\/area-penasagra\/socios\?/, { timeout: 15000 }), tarjeta.click()]);
  await pg.waitForLoadState('networkidle');
  return totalListado(pg);
}

async function us8() {
  const { ctx: panel } = await contextoPanel({ viewport: { width: 1440, height: 900 } });
  // Una socia que caduca dentro de 3 días, para que «Caducan en 7 días» no sea cero.
  const rita = await crearCuenta('Rita', 'Caduca Pronto');
  await concederPorApi(panel, rita.id, 'Anualidad del resumen 014');
  psql(`UPDATE anualidades SET fin = now() + interval '3 days' WHERE socio_id = (SELECT id FROM socios WHERE cuenta_id = ${rita.id})`);
  const pg = await panel.newPage();
  const incidencias = [];
  const hoy = diaMadrid(new Date());
  const ayer = diaMadrid(new Date(Date.now() - 86_400_000));
  const hace29 = diaMadrid(new Date(Date.now() - 29 * 86_400_000));

  // Escenarios 1 y 3: cada número es el de la API y su tarjeta abre un listado con el mismo total.
  const api = (await (await panel.request.get(`${base}/api/admin/area/resumen`)).json()).socios;
  await abrirResumen(pg);
  const tarjetas = await tarjetasResumen(pg);
  const totales = [];
  for (const [titulo, de] of INDICADORES_RESUMEN) {
    const indicador = de(api);
    const tarjeta = tarjetas.find((x) => x.titulo === titulo);
    const destino = `/admin/area-penasagra/socios?${new URLSearchParams(Object.entries(indicador.filtro).map(([k, v]) => [k, String(v)]))}`;
    if (!tarjeta || tarjeta.numero !== indicador.total || tarjeta.href !== destino) {
      incidencias.push(`«${titulo}»: ${JSON.stringify(tarjeta)} frente a ${indicador.total} ${destino}`);
      continue;
    }
    await abrirResumen(pg);
    const enListado = await abrirIndicador(pg, titulo);
    if (enListado !== indicador.total) incidencias.push(`«${titulo}»: resumen ${indicador.total}, listado ${enListado}`);
    totales.push(`${titulo} ${indicador.total}`);
  }
  const directas = altasPorSql(hace29, hoy);
  if (api.periodo.desde !== hace29 || api.periodo.hasta !== hoy) incidencias.push(`periodo por defecto ${JSON.stringify(api.periodo)}`);
  for (const o of ['stripe', 'manual', 'cortesia']) if (api.altas[o].total !== directas[o]) incidencias.push(`altas ${o}: ${api.altas[o].total}, en la base ${directas[o]}`);
  if (api.caducan_7.total < 1 || api.vigentes.total < 1 || api.altas.cortesia.total < 1) incidencias.push(`sin datos de esta pasada: ${JSON.stringify(api)}`);
  if (incidencias.length) fallo(`US8 indicadores:\n  ${incidencias.join('\n  ')}`);
  else ok(`US8 cada indicador coincide con la API, las altas con un recuento en la base y su tarjeta abre un listado con el mismo total (${totales.join(', ')})`);

  // Escenario 2: el periodo. Un intervalo al revés se avisa sin pedir nada; otro se recalcula.
  const periodo = [];
  let pedidas = 0;
  pg.on('request', (r) => {
    if (r.url().includes('/api/admin/area/resumen?')) pedidas += 1;
  });
  await abrirResumen(pg);
  await pg.fill('#periodo-desde', hoy);
  await pg.fill('#periodo-hasta', ayer);
  await pg.click('button:has-text("Ver el periodo")');
  const foco = await focoEn(pg, 'periodo-hasta');
  const aviso = await textoDe(pg, '#periodo-hasta-error').catch(() => '');
  const invalido = await pg.getAttribute('#periodo-hasta', 'aria-invalid');
  const describe = await pg.getAttribute('#periodo-hasta', 'aria-describedby');
  if (foco !== 'periodo-hasta' || aviso !== 'La fecha final no puede ser anterior a la inicial.' || invalido !== 'true' || describe !== 'periodo-hasta-error' || pedidas) periodo.push(`al revés: foco ${foco}, «${aviso}», aria-invalid ${invalido}, ${pedidas} peticiones`);
  await pg.fill('#periodo-desde', '2020-01-01');
  const respuesta = pg.waitForResponse((r) => r.url().includes(`/api/admin/area/resumen?desde=2020-01-01&hasta=${ayer}`));
  await pg.click('button:has-text("Ver el periodo")');
  const otro = (await (await respuesta).json()).socios;
  const frase = `del 01/01/2020 al ${fechaDia(ayer)}`;
  await pg.waitForFunction((t) => (document.querySelector('.area-admin-altas > p')?.textContent ?? '').includes(t), frase, { timeout: 10000 }).catch(() => periodo.push(`el texto del periodo no dice «${frase}»`));
  const tras = await tarjetasResumen(pg);
  const directasOtro = altasPorSql('2020-01-01', ayer);
  for (const [titulo, o] of [['Pago en línea', 'stripe'], ['Registradas por administración', 'manual'], ['Cortesía', 'cortesia']]) {
    const tarjeta = tras.find((x) => x.titulo === titulo);
    if (tarjeta?.numero !== otro.altas[o].total || otro.altas[o].total !== directasOtro[o] || !tarjeta.href.includes('alta_desde=2020-01-01') || !tarjeta.href.includes(`alta_hasta=${ayer}`)) periodo.push(`${titulo}: ${JSON.stringify(tarjeta)}, API ${otro.altas[o].total}, base ${directasOtro[o]}`);
  }
  // Las altas de esta pasada son de hoy: el nuevo periodo las deja fuera; lo demás no cambia.
  if (otro.altas.cortesia.total >= api.altas.cortesia.total) periodo.push(`cortesía ${api.altas.cortesia.total} → ${otro.altas.cortesia.total}`);
  if (otro.vigentes.total !== api.vigentes.total || tras.find((x) => x.titulo === 'Socios vigentes')?.numero !== api.vigentes.total) periodo.push('los vigentes cambian con el periodo');
  if ((await pg.getAttribute('#periodo-hasta', 'aria-invalid')) !== null || (await pg.$('#periodo-hasta-error'))) periodo.push('el aviso sigue tras corregir');
  const enListado = await abrirIndicador(pg, 'Cortesía');
  if (enListado !== otro.altas.cortesia.total) periodo.push(`listado de cortesía del periodo: ${enListado}, resumen ${otro.altas.cortesia.total}`);
  if (periodo.length) fallo(`US8 periodo:\n  ${periodo.join('\n  ')}`);
  else ok(`US8 periodo: «desde» posterior a «hasta» se avisa junto al campo con el foco y sin pedir nada; del 01/01/2020 a ayer, altas recalculadas (cortesía ${api.altas.cortesia.total} → ${otro.altas.cortesia.total}) iguales a la base y a su listado; los vigentes no cambian`);

  // Vistas: el resumen a 4 anchos con axe 0 y sin desbordamiento, también con el aviso del periodo.
  const vistas = [];
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    await abrirResumen(pg);
    await revisar(pg, ancho, 'resumen', vistas);
    await pg.fill('#periodo-desde', '');
    await pg.click('button:has-text("Ver el periodo")');
    await pg.waitForSelector('#periodo-desde-error', { timeout: 5000 });
    await revisar(pg, ancho, 'resumen con el aviso del periodo', vistas);
    const fuera = await pg.$$eval('.area-admin-indicadores > a, .area-admin-altas-grid > a, .area-admin-periodo > *', (els) => els.filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => e.textContent.trim().slice(0, 30)));
    if (fuera.length) vistas.push(`${ancho}px: contenido recortado en ${fuera.join(', ')}`);
  }
  await panel.close();
  if (vistas.length) fallo(`US8 vistas:\n  ${vistas.join('\n  ')}`);
  else ok(`US8 resumen con el bloque de socios, también con el aviso del periodo: axe 0, sin desbordamiento ni recortes a ${ANCHOS.join('/')} px`);
}

// ── Ejecución ───────────────────────────────────────────────────────────────────────────────

// ── US9 · Revocar una anualidad ─────────────────────────────────────────────────────────────

async function us9() {
  const { ctx: panel, usuario } = await contextoPanel({ viewport: { width: 1440, height: 900 } });
  const sara = await crearCuenta('Sara');
  const socioId = await concederPorApi(panel, sara.id, 'Anualidad de la revocación 014');
  const finPrimera = psql(`SELECT to_char(max(fin) AT TIME ZONE 'UTC', ${ISO}) FROM anualidades WHERE socio_id = ${socioId}`);
  await concederPorApi(panel, sara.id, 'Renovación de la revocación 014', finPrimera);
  const [vigente, siguiente] = psql(`SELECT id || ' ' || to_char(inicio AT TIME ZONE 'UTC', ${ISO}) FROM anualidades WHERE socio_id = ${socioId} ORDER BY inicio`)
    .split('\n')
    .map((l) => ({ id: Number(l.split(' ')[0]), inicio: l.split(' ')[1] }));
  const numero = numeroSocio(psql(`SELECT numero FROM socios WHERE id = ${socioId}`));
  const token = tokenDe(socioId);
  const comercio = await nuevoContexto({ viewport: { width: 360, height: 800 } });
  const verificador = await comercio.newPage();
  const socia = await contextoConSesion(sara.correo, { viewport: { width: 360, height: 900 } });
  const inicio = await socia.newPage();
  const estadoArea = async () => (await (await socia.request.get(`${base}/api/area/yo`)).json()).membresia.estado;
  const pg = await panel.newPage();
  const otra = await panel.newPage();
  await abrirFichaSocio(pg, socioId);
  await abrirFichaSocio(otra, socioId);
  const botonDe = (a) => `.area-admin-revocar[aria-label="Revocar la anualidad del ${fechaHoraPeninsular(a.inicio)}"]`;
  const etiquetas = (pagina) => pagina.$$eval('.area-admin-revocar', (bs) => bs.map((b) => b.getAttribute('aria-label')));
  const auditadas = () => psql(`SELECT count(*) FROM auditoria WHERE accion = 'anualidad.revocada' AND entidad = 'socio' AND entidad_id = '${socioId}' AND actor_tipo = 'administrador'`);
  const revocacion = (a) => psql(`SELECT a.motivo_revocacion || ' | ' || ad.usuario FROM anualidades a JOIN administradores ad ON ad.id = a.revocada_por WHERE a.id = ${a.id} AND a.revocada_en IS NOT NULL`);
  const total = () => psql(`SELECT count(*) FROM anualidades WHERE socio_id = ${socioId}`);
  const antes = await etiquetas(pg);
  const activo = await verificadorDice(verificador, token);
  const revisiones = [];
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    await revisar(pg, ancho, 'ficha con «Revocar»', revisiones);
  }

  // Escenario 1: revocar la vigente con motivo; deja de contar, sigue en el historial y se audita.
  await pg.setViewportSize({ width: 1440, height: 900 });
  await pg.click(botonDe(vigente));
  await pg.waitForSelector('.area-dialogo');
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: 900 });
    await revisar(pg, ancho, 'diálogo «Revocar anualidad»', revisiones);
  }
  await pg.setViewportSize({ width: 1440, height: 900 });
  const efecto = await textoDe(pg, '.area-dialogo');
  await pg.click('.area-dialogo button[type="submit"]');
  const sinMotivo = await pg.waitForSelector('#motivo-socio-error', { timeout: 5000 }).then(() => textoDe(pg, '#motivo-socio-error'), () => '');
  const motivo = 'Registrada dos veces por error (verificación 014)';
  const revocada = await confirmarDialogo(pg, motivo);
  const filaRevocada = '.area-admin-anualidades tbody tr:has-text("Revocada el")';
  const fila = await textoDe(pg, filaRevocada);
  const botonEnFila = await pg.$(`${filaRevocada} .area-admin-revocar`);
  const despues = await etiquetas(pg);
  const lateral = await textoDe(pg, '.area-admin-estado');
  const tarjeta = await verificadorDice(verificador, token);
  await abrirInicio(inicio, '#renovar');
  const renovar = await textoDe(inicio, 'section[aria-labelledby="renovar"]');
  const problemas = [];
  if (antes.length !== 2 || !antes.includes(`Revocar la anualidad del ${fechaHoraPeninsular(vigente.inicio)}`) || !activo.includes('Socio activo')) problemas.push(`antes: botones ${JSON.stringify(antes)}, verificador «${activo}»`);
  if (!efecto.includes('¿Revocar esta anualidad?') || !efecto.includes(`Socio n.º ${numero}`) || !efecto.includes('seguirá en el historial marcada como revocada') || !efecto.includes('Es la anualidad en vigor')) problemas.push(`diálogo «${efecto}»`);
  if (!sinMotivo.startsWith('Escribe el motivo')) problemas.push(`sin motivo: «${sinMotivo}»`);
  if (!revocada.aviso.includes('Anualidad revocada. Ya no cuenta para la membresía.') || !revocada.foco) problemas.push(`aviso «${revocada.aviso}», foco ${revocada.foco}`);
  if (!fila.includes(`Por ${usuario}`) || !fila.includes(`Motivo: «${motivo}»`) || botonEnFila) problemas.push(`historial «${fila}», botón en la fila ${Boolean(botonEnFila)}`);
  if (despues.length !== 1 || despues[0] !== `Revocar la anualidad del ${fechaHoraPeninsular(siguiente.inicio)}`) problemas.push(`botones después ${JSON.stringify(despues)}`);
  if (!lateral.includes('Caducada') || !lateral.includes(`Sin anualidad en vigor: la siguiente empieza el ${fechaHoraPeninsular(siguiente.inicio)}.`) || lateral.includes('Caducó el')) problemas.push(`lateral «${lateral}»`);
  if (!tarjeta.includes('Membresía no activa') || tarjeta.includes(sara.nombre)) problemas.push(`verificador «${tarjeta}»`);
  if ((await estadoArea()) !== 'caducada' || renovar.includes('Caducó el') || !renovar.includes('Tu carnet ya no es válido.') || (await inicio.$('.area-carnet'))) problemas.push(`área «${renovar}»`);
  if (revocacion(vigente) !== `${motivo} | ${usuario}` || auditadas() !== '1' || total() !== '2') problemas.push(`guardado «${revocacion(vigente)}», auditoría ${auditadas()}, anualidades ${total()}`);
  if (problemas.length) fallo(`US9 revocar la vigente:\n  ${problemas.join('\n  ')}`);
  else ok(`US9 revocar la vigente: motivo obligatorio; aviso con el foco; la fila queda «Revocada el … Por ${usuario} Motivo: «…»» sin botón; el socio pasa a «Caducada» y la ficha dice cuándo empieza la siguiente; el verificador dice «Membresía no activa» sin datos y el área muestra «Renovar» sin fecha vacía; las 2 anualidades se conservan y «anualidad.revocada» queda auditada`);

  // Escenario 2: la segunda pestaña, con la ficha anterior, recibe el conflicto y no cambia nada.
  await otra.click(botonDe(vigente));
  await otra.waitForSelector('.area-dialogo');
  const conflicto = await confirmarDialogo(otra, 'Segundo intento desde otra pestaña');
  await otra.waitForFunction(() => document.querySelectorAll('.area-admin-revocar').length === 1, null, { timeout: 10000 });
  if (!conflicto.aviso.includes('La anualidad ya está revocada. La ficha se ha recargado con los datos actuales.') || revocacion(vigente) !== `${motivo} | ${usuario}` || auditadas() !== '1') fallo(`US9 conflicto: «${conflicto.aviso}»; guardado «${revocacion(vigente)}», auditoría ${auditadas()}`);
  else ok('US9 revocar otra vez desde otra pestaña: «La anualidad ya está revocada.», la ficha se recarga y no cambia el motivo ni audita otra revocación');

  // Escenario 3: revocadas todas, el socio queda sin membresía y conserva su número.
  await pg.click(botonDe(siguiente));
  await pg.waitForSelector('.area-dialogo');
  const efectoSiguiente = await textoDe(pg, '.area-dialogo');
  const todas = await confirmarDialogo(pg, 'Renovación registrada por error (verificación 014)');
  const lateralFinal = await textoDe(pg, '.area-admin-estado');
  const titulo = await textoDe(pg, '.area-admin-titulo-ficha');
  const quedan = (await etiquetas(pg)).length;
  const final = await verificadorDice(verificador, token);
  if (efectoSiguiente.includes('Es la anualidad en vigor') || !todas.aviso.includes('Anualidad revocada.') || !lateralFinal.includes('Sin membresía') || !lateralFinal.includes('conserva su número') || !titulo.includes(`Socio n.º ${numero}`) || quedan !== 0 || numeroSocio(psql(`SELECT numero FROM socios WHERE id = ${socioId}`)) !== numero || (await estadoArea()) !== 'sin_membresia' || !final.includes('Membresía no activa') || auditadas() !== '2' || total() !== '2') fallo(`US9 todas revocadas: lateral «${lateralFinal}», título «${titulo}», botones ${quedan}, verificador «${final}», auditoría ${auditadas()}`);
  else ok(`US9 todas revocadas: «Sin membresía», conserva el n.º ${numero}, ya no queda nada que revocar, el verificador sigue «no activo» y el historial conserva las 2 anualidades`);

  if (revisiones.length) fallo(`US9 ficha y diálogo:\n  ${revisiones.join('\n  ')}`);
  else ok(`US9 ficha con «Revocar» y su diálogo: axe 0 y sin desbordamiento a ${ANCHOS.join('/')} px`);
  await comercio.close();
  await socia.close();
  await panel.close();
}

try {
  const datos = await us1();
  await us2(datos);
  await us3(datos);
  await us4();
  await us5(datos);
  await us6();
  await us7();
  await us10();
  await us8();
  await us9();
  if (externas.size) fallo(`Peticiones a otros orígenes: ${[...externas].join(', ')}`);
  else ok('Ninguna petición a otros orígenes');
} catch (e) {
  fallo(`Error inesperado: ${e.stack ?? e}`);
} finally {
  await browser.close();
  const claves = limpiar();
  const buzon = await limpiarMailpit().catch(() => false);
  const restos = psql(`SELECT (SELECT count(*) FROM cuentas WHERE correo LIKE ${patron} OR id IN (${deBaja()})) + (SELECT count(*) FROM socios s JOIN cuentas c ON c.id = s.cuenta_id WHERE c.correo LIKE ${patron} OR c.id IN (${deBaja()}))`);
  const contador = Number(psql("SELECT valor FROM contadores WHERE nombre = 'socios'"));
  if (restos !== '0' || !buzon || contador !== contadorPrevio) fallo(`Limpieza incompleta: ${restos} filas, contador ${contador} (antes ${contadorPrevio}), Mailpit ${buzon ? 'limpio' : 'sin limpiar'}`);
  else ok(`Datos como estaban: socios, anualidades, carnets, cuentas, auditoría, correos, ${claves} claves de límite, contador (${contadorPrevio}) y Mailpit`);
}
