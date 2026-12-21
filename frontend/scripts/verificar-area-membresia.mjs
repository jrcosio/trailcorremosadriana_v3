// Feature 014 · Membresía, carnet y verificador: recorridos a través de Caddy (US1–US10).
// Uso: ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-membresia.mjs [url-base]
//   Necesita el Compose de desarrollo en marcha (compose.dev.yaml): `AREA_ACTIVA=si`, el `worker`
//   y Mailpit con su buzón en 127.0.0.1:8025 (MAILPIT_URL para otro).
//   Deja los datos como estaban: borra los carnets, anualidades y socios de las cuentas de esta
//   pasada (direcciones `*-<sufijo>@example.test`), las cuentas, su auditoría y sus correos, las
//   claves nuevas de `limites_login`, devuelve el contador de socios a su valor anterior y retira
//   sus mensajes de Mailpit.
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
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
const contadorPrevio = Number(psql("SELECT valor FROM contadores WHERE nombre = 'socios'"));

function limpiar() {
  const cuentas = `SELECT id FROM cuentas WHERE correo LIKE ${patron} OR id IN (SELECT entidad_id::int FROM auditoria WHERE accion = 'cuenta.invitada' AND datos->>'correo' LIKE ${patron})`;
  psql(
    [
      'BEGIN',
      `CREATE TEMP TABLE c014 AS ${cuentas}`,
      `CREATE TEMP TABLE s014 AS SELECT id FROM socios WHERE cuenta_id IN (SELECT id FROM c014)`,
      'DELETE FROM carnets WHERE socio_id IN (SELECT id FROM s014)',
      'DELETE FROM anualidades WHERE socio_id IN (SELECT id FROM s014)',
      'DELETE FROM socios WHERE id IN (SELECT id FROM s014)',
      "DELETE FROM auditoria WHERE (entidad = 'socio' AND entidad_id IN (SELECT id::text FROM s014)) OR (entidad = 'cuenta' AND entidad_id IN (SELECT id::text FROM c014)) OR (actor_tipo = 'cuenta' AND actor_id IN (SELECT id FROM c014))",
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
  return nuevas.length;
}

// ── Mailpit ─────────────────────────────────────────────────────────────────────────────────

async function limpiarMailpit() {
  const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(sufijo)}`, { method: 'DELETE' });
  return r.ok;
}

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
async function crearCuenta(nombre, apellidos = 'Prueba Peñasagra') {
  const correo = correoDe(nombre.toLowerCase().normalize('NFD').replace(/[^a-z]/g, ''));
  const ctx = await nuevoContexto();
  const r = await ctx.request.post(`${base}/api/area/cuentas`, { headers: { Origin: origen }, data: { nombre, apellidos, correo, password: PASSWORD, acepta_condiciones: true } });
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

// ── Ejecución ───────────────────────────────────────────────────────────────────────────────

try {
  await us1();
  if (externas.size) fallo(`Peticiones a otros orígenes: ${[...externas].join(', ')}`);
  else ok('Ninguna petición a otros orígenes');
} catch (e) {
  fallo(`Error inesperado: ${e.stack ?? e}`);
} finally {
  await browser.close();
  const claves = limpiar();
  const buzon = await limpiarMailpit().catch(() => false);
  const restos = psql(`SELECT (SELECT count(*) FROM cuentas WHERE correo LIKE ${patron}) + (SELECT count(*) FROM socios s JOIN cuentas c ON c.id = s.cuenta_id WHERE c.correo LIKE ${patron})`);
  const contador = Number(psql("SELECT valor FROM contadores WHERE nombre = 'socios'"));
  if (restos !== '0' || !buzon || contador !== contadorPrevio) fallo(`Limpieza incompleta: ${restos} filas, contador ${contador} (antes ${contadorPrevio}), Mailpit ${buzon ? 'limpio' : 'sin limpiar'}`);
  else ok(`Datos como estaban: socios, anualidades, carnets, cuentas, auditoría, correos, ${claves} claves de límite, contador (${contadorPrevio}) y Mailpit`);
}
