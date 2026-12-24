// Feature 013 · Área Peñasagra: recorridos de las cuentas de corredor a través de Caddy (US1–US10).
// Uso: ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-cuentas.mjs [url-base]
//   El administrador sirve para comprobar que su sesión y la del corredor conviven (US3).
//   Necesita el Compose de desarrollo en marcha (compose.dev.yaml): `AREA_ACTIVA=si`, el `worker`
//   y Mailpit con su buzón en 127.0.0.1:8025 (MAILPIT_URL para otro).
//   Deja los datos como estaban: borra las cuentas de esta pasada (direcciones
//   `*-<sufijo>@example.test`), sus correos y su auditoría, las claves nuevas de `limites_login` y
//   sus mensajes de Mailpit.
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { ANCHOS, cargarTodo, fallo, navegador, ok } from './comun.mjs';

const args = process.argv.slice(2);
const base = args.find((a) => !a.startsWith('--')) ?? 'http://localhost:8080';
const origen = new URL(base).origin;
const MAILPIT = process.env.MAILPIT_URL ?? 'http://127.0.0.1:8025';
const raiz = fileURLToPath(new URL('../..', import.meta.url));
const sufijo = Date.now().toString(36);
const PASSWORD = 'una frase de prueba larga';

export const correoDe = (nombre) => `${nombre}-${sufijo}@example.test`;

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
const idsCreados = new Set();

function cuentaDe(correo) {
  const fila = psql(`SELECT id, correo_verificado_en IS NOT NULL, estado FROM cuentas WHERE correo = ${literal(correo)}`);
  if (!fila) return null;
  const [id, verificada, estado] = fila.split('|');
  idsCreados.add(Number(id));
  return { id: Number(id), verificada: verificada === 't', estado };
}

const clavesPrevias = new Set(psql('SELECT clave FROM limites_login').split('\n').filter(Boolean));

function limpiar() {
  const patron = literal(`%-${sufijo}@example.test`);
  for (const id of psql(`SELECT id FROM cuentas WHERE correo LIKE ${patron}`).split('\n').filter(Boolean)) idsCreados.add(Number(id));
  const ids = [...idsCreados].join(',') || 'NULL';
  psql(
    [
      `DELETE FROM auditoria WHERE (entidad = 'cuenta' AND entidad_id IN (SELECT id::text FROM cuentas WHERE id IN (${ids}))) OR (actor_tipo = 'cuenta' AND actor_id IN (${ids}))`,
      `DELETE FROM correos WHERE cuenta_id IN (${ids}) OR destinatario LIKE ${patron}`,
      `DELETE FROM cuentas WHERE id IN (${ids})`,
    ].join('; '),
  );
  const nuevas = psql('SELECT clave FROM limites_login')
    .split('\n')
    .filter((c) => c && !clavesPrevias.has(c));
  if (nuevas.length) psql(`DELETE FROM limites_login WHERE clave IN (${nuevas.map(literal).join(',')})`);
  return nuevas.length;
}

// ── Mailpit ─────────────────────────────────────────────────────────────────────────────────

async function mensajesPara(destinatario) {
  const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:"${destinatario}"`)}&limit=50`);
  if (!r.ok) throw Error(`Mailpit respondió ${r.status}`);
  const { messages } = await r.json();
  return messages.filter((m) => m.To.some((t) => t.Address === destinatario));
}

/** Espera un correo con ese asunto para esa dirección (hasta `segundos`); devuelve el mensaje completo. */
export async function esperarCorreo(destinatario, asunto, { segundos = 60, excluir = new Set() } = {}) {
  const limite = Date.now() + segundos * 1000;
  while (Date.now() < limite) {
    const m = (await mensajesPara(destinatario)).find((x) => x.Subject === asunto && !excluir.has(x.ID));
    if (m) return (await fetch(`${MAILPIT}/api/v1/message/${m.ID}`)).json();
    await new Promise((r) => setTimeout(r, 500));
  }
  return null;
}

export function enlaceDe(mensaje, pantalla) {
  const patron = new RegExp(`https?://[^\\s"<>]+/area-penasagra/${pantalla}\\?token=[A-Za-z0-9_-]+`);
  return mensaje?.Text.match(patron)?.[0] ?? null;
}

async function limpiarMailpit() {
  const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(sufijo)}`, { method: 'DELETE' });
  return r.ok;
}

// ── Navegador ───────────────────────────────────────────────────────────────────────────────

const browser = await navegador();
const externas = new Set();

/** Contexto nuevo que anota cualquier petición a otro origen (FR-029). */
async function nuevoContexto(opciones = {}) {
  const ctx = await browser.newContext(opciones);
  ctx.on('request', (r) => {
    const u = new URL(r.url());
    if (u.origin !== origen && !u.protocol.startsWith('data')) externas.add(u.origin);
  });
  return ctx;
}

const contexto = await nuevoContexto();
const page = await contexto.newPage();

async function ir(ruta) {
  await page.goto(base + ruta, { waitUntil: 'networkidle' });
}

async function rellenarRegistro({ nombre = 'Lucía', apellidos = 'Prueba Peñasagra', correo, password = PASSWORD, aceptar = true }) {
  await ir('/area-penasagra/registro');
  await page.fill('#registro-nombre', nombre);
  await page.fill('#registro-apellidos', apellidos);
  await page.fill('#registro-correo', correo);
  await page.fill('#registro-password', password);
  if (aceptar) await page.check('#registro-acepta');
  await page.click('form.area-formulario button[type="submit"]');
}

async function textoEnviado() {
  await page.waitForSelector('.area-enviado h2', { timeout: 10000 });
  return (await page.textContent('.area-enviado'))?.trim();
}

// ── US1 · Crear una cuenta gratuita ─────────────────────────────────────────────────────────

async function us1() {
  // Validación en el navegador: errores por campo y foco en el primero.
  await ir('/area-penasagra/registro');
  await page.click('form.area-formulario button[type="submit"]');
  await page.waitForSelector('#registro-nombre[aria-invalid="true"]');
  // El foco llega tras pintar los errores: se espera a él (con carga, leerlo en el acto falla).
  const enfocado = await page
    .waitForFunction(() => document.activeElement?.id === 'registro-nombre', null, { timeout: 5000 })
    .then(
      () => 'registro-nombre',
      () => page.evaluate(() => document.activeElement?.id),
    );
  const errores = await page.locator('.area-error-campo').count();
  if (enfocado !== 'registro-nombre' || errores !== 5) fallo(`US1 validación: foco en «${enfocado}», ${errores} errores`);
  else ok('US1 validación: 5 errores junto a su campo y foco en el primero');

  // Mostrar y ocultar la contraseña.
  await page.fill('#registro-password', 'secreta-de-prueba');
  await page.click('button[aria-label="Mostrar contraseña"]');
  const tipo = await page.getAttribute('#registro-password', 'type');
  await page.click('button[aria-label="Ocultar contraseña"]');
  if (tipo !== 'text' || (await page.getAttribute('#registro-password', 'type')) !== 'password') fallo('US1 «Mostrar/Ocultar» no cambia el campo');
  else ok('US1 «Mostrar/Ocultar» de la contraseña');

  // Alta: «Revisa tu correo», cuenta sin verificar y un único correo en menos de 60 s (SC-001).
  const correo = correoDe('lucia');
  const inicio = Date.now();
  await rellenarRegistro({ correo });
  const primero = await textoEnviado();
  const verificacion = await esperarCorreo(correo, 'Confirma tu correo del Área Peñasagra');
  const segundos = (Date.now() - inicio) / 1000;
  const cuenta = cuentaDe(correo);
  if (!verificacion) fallo('US1 el correo de verificación no llega en 60 s');
  else if (!enlaceDe(verificacion, 'verificacion')) fallo('US1 el correo no lleva el enlace de verificación');
  else if (!cuenta || cuenta.verificada) fallo(`US1 cuenta inesperada: ${JSON.stringify(cuenta)}`);
  else ok(`US1 alta: «Revisa tu correo», cuenta sin verificar y correo con enlace en ${segundos.toFixed(1)} s`);
  // Feature 025 (research R12): hasta confirmar la dirección no se sabe de quién es, y el nombre lo escribe quien se registra.
  if (!verificacion?.Text?.includes('Hola:') || /Lucía/.test(`${verificacion?.HTML}${verificacion?.Text}`)) fallo('US1 el correo a una dirección sin confirmar lleva el nombre escrito en el registro');

  // Alta repetida: la misma respuesta, ninguna cuenta nueva y aviso «Ya tienes una cuenta».
  await rellenarRegistro({ correo: correo.toUpperCase(), nombre: 'Otra', password: 'otra frase distinta y larga' });
  const segundo = await textoEnviado();
  const aviso = await esperarCorreo(correo, 'Ya tienes una cuenta en el Área Peñasagra');
  const total = psql(`SELECT count(*) FROM cuentas WHERE correo = ${literal(correo)}`);
  if (segundo !== primero) fallo('US1 el alta repetida responde distinto');
  else if (!aviso) fallo('US1 no llega el aviso «Ya tienes una cuenta»');
  else if (total !== '1') fallo(`US1 hay ${total} cuentas con el mismo correo`);
  else ok('US1 alta repetida: misma respuesta, sin cuenta nueva y aviso «Ya tienes una cuenta»');

  // Cada correo llega una sola vez (FR-041).
  await new Promise((r) => setTimeout(r, 6000));
  const recibidos = (await mensajesPara(correo)).map((m) => m.Subject).sort();
  if (recibidos.length !== 2) fallo(`US1 mensajes recibidos: ${JSON.stringify(recibidos)}`);
  else ok('US1 cada correo llega una sola vez');
  return { correo, enlace: enlaceDe(verificacion, 'verificacion') };
}

// ── US2 · Confirmar el correo o reenviar el enlace ──────────────────────────────────────────

async function tituloResultado() {
  await page.waitForSelector('.area-enviado h2, .area-estado-error h2', { timeout: 10000 });
  return (await page.textContent('.area-enviado h2, .area-estado-error h2'))?.trim();
}

async function us2({ correo, enlace }) {
  // El enlace verifica una vez y desaparece de la barra de direcciones (FR-029).
  await page.goto(enlace, { waitUntil: 'networkidle' });
  const titulo = await tituloResultado();
  const url = page.url();
  if (titulo !== 'Correo confirmado') fallo(`US2 resultado inesperado: «${titulo}»`);
  else if (url.includes('token')) fallo(`US2 el token sigue en la URL: ${url}`);
  else if (!cuentaDe(correo)?.verificada) fallo('US2 la cuenta no queda verificada');
  else ok('US2 el enlace verifica la cuenta y se retira de la barra de direcciones');

  // Abierto de nuevo: «ya se ha usado» y la opción de pedir otro.
  await page.goto(enlace, { waitUntil: 'networkidle' });
  await tituloResultado();
  const aviso = (await page.textContent('.area-estado-error'))?.trim() ?? '';
  if (!aviso.includes('Este enlace ya se ha usado.') || !(await page.isVisible('form.area-reenvio'))) fallo(`US2 segundo uso: «${aviso}»`);
  else ok('US2 segundo uso: «Este enlace ya se ha usado.» con el formulario de reenvío');

  // Reenvío sin sesión: el enlace anterior deja de servir y el nuevo verifica.
  const otro = correoDe('mario');
  await rellenarRegistro({ correo: otro, nombre: 'Mario' });
  await textoEnviado();
  const asunto = 'Confirma tu correo del Área Peñasagra';
  const primero = await esperarCorreo(otro, asunto);
  await ir('/area-penasagra/verificacion');
  const sinToken = (await page.textContent('main'))?.includes('Te hemos enviado un enlace') && (await page.isVisible('a[href="/area-penasagra/registro"]'));
  await page.fill('#reenvio-correo', otro);
  await page.click('form.area-reenvio button[type="submit"]');
  await page.waitForSelector('form.area-reenvio .success-message[role="status"]');
  const segundo = await esperarCorreo(otro, asunto, { excluir: new Set([primero?.ID]) });
  if (!sinToken) fallo('US2 sin token no se ofrece «Te hemos enviado un enlace» y «Usar otro correo»');
  if (!primero || !segundo) fallo('US2 no llegan los dos enlaces');
  else {
    await page.goto(enlaceDe(primero, 'verificacion'), { waitUntil: 'networkidle' });
    await tituloResultado();
    const anterior = (await page.textContent('.area-estado-error'))?.trim() ?? '';
    await page.goto(enlaceDe(segundo, 'verificacion'), { waitUntil: 'networkidle' });
    const nuevo = await tituloResultado();
    if (!anterior.includes('El enlace no es válido. Pide uno nuevo.')) fallo(`US2 el enlace anterior: «${anterior}»`);
    else if (nuevo !== 'Correo confirmado') fallo(`US2 el enlace nuevo: «${nuevo}»`);
    else ok('US2 reenvío: el enlace anterior ya no sirve y el nuevo verifica');
  }
  return { correo: otro };
}

// ── US3 · Entrar, ver el inicio y salir ─────────────────────────────────────────────────────

const ETIQUETAS_AXE = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const GENERICO = 'Correo o contraseña incorrectos.';

async function entrarPorPantalla(pagina, correo, password = PASSWORD) {
  await pagina.fill('#acceso-correo', correo);
  await pagina.fill('#acceso-password', password);
  await pagina.click('form.area-formulario button[type="submit"]');
}

/** Contexto con la sesión de corredor ya abierta por la API (una sesión propia por contexto). */
async function contextoConSesion(correo, opciones = {}, password = PASSWORD) {
  const ctx = await nuevoContexto(opciones);
  const r = await ctx.request.post(`${base}/api/area/sesion`, { headers: { Origin: origen }, data: { correo, password } });
  if (r.status() !== 200) throw Error(`no se pudo entrar como ${correo}: ${r.status()}`);
  return ctx;
}

async function estadoApi(ctx, ruta) {
  return (await ctx.request.get(base + ruta)).status();
}

async function us3({ verificada }) {
  // Página privada sin sesión → acceso con el destino → de vuelta al perfil (escenario 5).
  const anonimo = await nuevoContexto();
  const p = await anonimo.newPage();
  await p.goto(`${base}/area-penasagra/perfil`);
  await p.waitForURL(/\/area-penasagra\/acceso\?destino=%2Farea-penasagra%2Fperfil$/, { timeout: 10000 }).catch(() => {});
  const aviso = await p.waitForSelector('text=Al entrar volverás a la página que querías abrir.', { timeout: 10000 }).then(() => true, () => false);
  if (!p.url().endsWith('/area-penasagra/acceso?destino=%2Farea-penasagra%2Fperfil') || !aviso) fallo(`US3 sin sesión, el perfil lleva a ${p.url()}`);
  else ok('US3 una página privada sin sesión lleva al acceso con su destino');

  // Mensaje genérico: correo inexistente y contraseña incorrecta (escenario 2), y foco en la contraseña.
  await entrarPorPantalla(p, correoDe('nadie'), 'una contraseña cualquiera');
  await p.waitForSelector('.area-error-formulario');
  const m1 = (await p.textContent('.area-error-formulario'))?.trim();
  const foco = await p.evaluate(() => document.activeElement?.id);
  await entrarPorPantalla(p, verificada, 'otra contraseña cualquiera');
  await p.waitForFunction(() => document.querySelector('#acceso-password')?.value === '');
  const m2 = (await p.textContent('.area-error-formulario'))?.trim();
  if (m1 !== GENERICO || m2 !== GENERICO) fallo(`US3 mensajes de error: «${m1}» / «${m2}»`);
  else if (foco !== 'acceso-password') fallo(`US3 tras el error el foco queda en «${foco}»`);
  else ok('US3 el mismo mensaje genérico con correo inexistente y con contraseña incorrecta; foco en la contraseña');

  // Acceso correcto: vuelve al perfil (escenario 5) y el inicio saluda (escenario 1).
  await entrarPorPantalla(p, verificada);
  await p.waitForURL(`${base}/area-penasagra/perfil`, { timeout: 10000 }).catch(() => {});
  if (!p.url().endsWith('/area-penasagra/perfil')) fallo(`US3 tras entrar se llega a ${p.url()}`);
  else ok('US3 tras entrar se vuelve a la página que se quería abrir');
  await p.waitForSelector('#perfil-nombre');
  await p.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
  await p.waitForSelector('.area-barra-sesion');
  const h1 = (await p.textContent('h1'))?.trim();
  const destinos = await p.locator('.area-destino').count();
  // Feature 014 (US2): «Hazte socio» carga las modalidades visibles, sin importes inventados.
  const socio = await p.isVisible('#hazte-socio');
  const modalidades = await p.waitForSelector('.area-modalidad', { timeout: 10000 }).then(() => p.locator('.area-modalidad').count(), () => 0);
  const sinAviso = !(await p.isVisible('#aviso-verificacion'));
  if (h1 !== 'Hola, Lucía' || destinos !== 5 || !socio || modalidades !== 2 || !sinAviso) fallo(`US3 inicio: «${h1}», ${destinos} destinos, socio ${socio}, ${modalidades} modalidades, sin aviso ${sinAviso}`);
  else ok('US3 inicio con sesión: saludo, resumen, «Hazte socio» con sus dos modalidades y los cinco destinos');

  // Destinos que no son del área → inicio del área (escenario 6).
  const malos = ['//otra-web.example', '/admin', 'https://otra-web.example/area-penasagra', '/area-penasagra/../admin', 'javascript:alert(1)', '/area-penasagra/acceso'];
  const hrefs = [];
  for (const destino of malos) {
    await p.goto(`${base}/area-penasagra/acceso?destino=${encodeURIComponent(destino)}`, { waitUntil: 'networkidle' });
    await p.waitForSelector('.area-enviado a.button');
    hrefs.push(await p.getAttribute('.area-enviado a.button', 'href'));
  }
  const limpio = await nuevoContexto();
  const q = await limpio.newPage();
  await q.goto(`${base}/area-penasagra/acceso?destino=${encodeURIComponent('//otra-web.example')}`, { waitUntil: 'networkidle' });
  await entrarPorPantalla(q, verificada);
  await q.waitForURL(`${base}/area-penasagra`, { timeout: 10000 }).catch(() => {});
  if (hrefs.some((h) => h !== '/area-penasagra') || q.url() !== `${base}/area-penasagra`) fallo(`US3 destinos maliciosos: ${JSON.stringify(hrefs)}, ${q.url()}`);
  else ok(`US3 ${malos.length} destinos ajenos al área llevan al inicio del área`);
  await limpio.close();

  // Sesión caducada (FR-030): sin la cookie, la página privada lo dice y devuelve a ella al entrar.
  await anonimo.clearCookies({ name: 'penasagra_socio' });
  await p.goto(`${base}/area-penasagra/perfil`, { waitUntil: 'networkidle' });
  const caducada = await p.isVisible('.area-estado-sesion_caducada');
  const volver = await p.getAttribute('.area-estado-sesion_caducada a.button', 'href').catch(() => null);
  if (!caducada || volver !== '/area-penasagra/acceso?destino=%2Farea-penasagra%2Fperfil') fallo(`US3 sesión caducada: ${caducada}, ${volver}`);
  else {
    await p.click('.area-estado-sesion_caducada a.button');
    await p.waitForSelector('#acceso-correo');
    await entrarPorPantalla(p, verificada);
    await p.waitForURL(`${base}/area-penasagra/perfil`, { timeout: 10000 }).catch(() => {});
    if (!p.url().endsWith('/area-penasagra/perfil')) fallo(`US3 tras la sesión caducada se llega a ${p.url()}`);
    else ok('US3 sesión caducada: «Volver a entrar» y regreso a la misma página');
  }

  // Error recuperable con «Reintentar» (FR-030): la API falla una vez y luego responde.
  let fallos = 1;
  await p.route('**/api/area/yo', (ruta) => (fallos-- > 0 ? ruta.fulfill({ status: 503, contentType: 'application/json', body: '{"error":"No disponible."}' }) : ruta.continue()));
  await p.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
  const conError = await p.isVisible('.area-estado-error button');
  if (conError) await p.click('.area-estado-error button');
  const recuperado = await p.waitForSelector('.area-barra-sesion', { timeout: 10000 }).then(() => true, () => false);
  await p.unroute('**/api/area/yo');
  if (!conError || !recuperado) fallo(`US3 error recuperable: error ${conError}, recuperado ${recuperado}`);
  else ok('US3 error recuperable: «Reintentar» vuelve a cargar el inicio');

  // Carga (FR-030): mientras la API tarda, estado de carga anunciado.
  await p.route('**/api/area/yo', async (ruta) => {
    await new Promise((r) => setTimeout(r, 1500));
    await ruta.continue();
  });
  await p.goto(`${base}/area-penasagra`);
  const cargando = await p.waitForSelector('.area-estado-carga[aria-busy="true"]', { timeout: 3000 }).then(() => true, () => false);
  await p.waitForSelector('.area-barra-sesion');
  await p.unroute('**/api/area/yo');
  if (!cargando) fallo('US3 no se ve el estado de carga');
  else ok('US3 estado de carga mientras responde la API');

  // Cuenta sin verificar: entra, ve el aviso y el resto del área le pide confirmar (escenario 3).
  const nora = correoDe('nora');
  await rellenarRegistro({ correo: nora, nombre: 'Nora' });
  await textoEnviado();
  const sinVerificar = await contextoConSesion(nora);
  const n = await sinVerificar.newPage();
  await n.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
  await n.waitForSelector('.area-barra-sesion');
  const avisoNora = await n.isVisible('#aviso-verificacion');
  const reenviar = await n.isVisible('.area-verificacion button:has-text("Reenviar el enlace")');
  const otroCorreo = await n.getAttribute('.area-verificacion a.text-link', 'href');
  await n.goto(`${base}/area-penasagra/perfil`, { waitUntil: 'networkidle' });
  const denegado = await n.isVisible('.area-estado-denegado[role="alert"]');
  if (!avisoNora || !reenviar || otroCorreo !== '/area-penasagra/perfil#correo' || !denegado) fallo(`US3 sin verificar: aviso ${avisoNora}, reenviar ${reenviar}, ${otroCorreo}, denegado ${denegado}`);
  else ok('US3 cuenta sin verificar: aviso con «Reenviar» y «Usar otro correo»; el perfil le pide confirmar');

  // Sesiones de corredor y de panel en el mismo navegador (escenario 7).
  const usuario = process.env.ADMIN_USUARIO;
  const clave = process.env.ADMIN_PASSWORD;
  if (!usuario || !clave) fallo('US3 convivencia: faltan ADMIN_USUARIO y ADMIN_PASSWORD');
  else {
    const ambos = await contextoConSesion(verificada);
    const login = await ambos.request.post(`${base}/api/login`, { headers: { Origin: origen }, data: { username: usuario, password: clave } });
    const a = await ambos.newPage();
    await a.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
    await a.click('.area-barra-sesion button');
    await a.waitForSelector('a[href="/area-penasagra/registro"].button');
    const trasCorredor = [await estadoApi(ambos, '/api/area/yo'), await estadoApi(ambos, '/api/admin/evento')];
    await ambos.request.post(`${base}/api/area/sesion`, { headers: { Origin: origen }, data: { correo: verificada, password: PASSWORD } });
    const csrf = (await ambos.cookies(base)).find((c) => c.name === 'penasagra_csrf')?.value ?? '';
    await ambos.request.post(`${base}/api/logout`, { headers: { Origin: origen, 'X-CSRF-Token': csrf } });
    const trasPanel = [await estadoApi(ambos, '/api/area/yo'), await estadoApi(ambos, '/api/admin/evento')];
    if (login.status() !== 200) fallo(`US3 convivencia: el panel no deja entrar (${login.status()})`);
    else if (trasCorredor.join() !== '401,200' || trasPanel.join() !== '200,401') fallo(`US3 convivencia: ${trasCorredor} / ${trasPanel}`);
    else ok('US3 corredor y panel conviven: cerrar una sesión conserva la otra');
    await ambos.close();
  }

  // Teclado y foco en Acceso y Registro.
  const teclado = await nuevoContexto();
  const t = await teclado.newPage();
  const recorrido = async (ruta, primero, pasos) => {
    await t.goto(base + ruta, { waitUntil: 'networkidle' });
    await t.focus(primero);
    const ids = [];
    for (let i = 0; i < pasos; i++) {
      await t.keyboard.press('Tab');
      ids.push(await t.evaluate(() => document.activeElement?.id || document.activeElement?.getAttribute('aria-label') || document.activeElement?.textContent?.trim()));
    }
    return ids;
  };
  const enAcceso = await recorrido('/area-penasagra/acceso', '#acceso-correo', 3);
  const enRegistro = await recorrido('/area-penasagra/registro', '#registro-nombre', 6);
  const esperadoAcceso = ['acceso-password', 'Mostrar contraseña', 'Acceder'];
  const esperadoRegistro = ['registro-apellidos', 'registro-correo', 'registro-password', 'Mostrar contraseña', 'registro-acepta', 'Crear cuenta'];
  await t.goto(`${base}/area-penasagra/acceso`, { waitUntil: 'networkidle' });
  await t.focus('#acceso-correo');
  await t.keyboard.press('Enter');
  await t.waitForSelector('#acceso-correo[aria-invalid="true"]');
  const focoError = await t.evaluate(() => document.activeElement?.id);
  if (JSON.stringify(enAcceso) !== JSON.stringify(esperadoAcceso)) fallo(`US3 orden de foco en Acceso: ${JSON.stringify(enAcceso)}`);
  else if (JSON.stringify(enRegistro) !== JSON.stringify(esperadoRegistro)) fallo(`US1 orden de foco en Registro: ${JSON.stringify(enRegistro)}`);
  else if (focoError !== 'acceso-correo') fallo(`US3 Intro sin datos deja el foco en «${focoError}»`);
  else ok('US3 teclado: orden de foco en Acceso y Registro, e Intro envía con el foco en el primer error');
  await teclado.close();

  // axe WCAG 2.1 A/AA y desbordamiento a 360, 768, 1024 y 1440 px.
  const incidencias = [];
  for (const ancho of ANCHOS) {
    const viewport = { width: ancho, height: 900 };
    const grupos = [
      [await nuevoContexto({ viewport }), ['/area-penasagra', '/area-penasagra/acceso', '/area-penasagra/registro', '/area-penasagra/verificacion']],
      [await contextoConSesion(verificada, { viewport }), ['/area-penasagra']],
      [await contextoConSesion(nora, { viewport }), ['/area-penasagra', '/area-penasagra/perfil']],
    ];
    for (const [ctx, rutas] of grupos) {
      const pg = await ctx.newPage();
      for (const ruta of rutas) {
        await pg.goto(base + ruta, { waitUntil: 'networkidle' });
        await pg.waitForSelector('main h1, main .area-estado', { timeout: 10000 });
        await cargarTodo(pg);
        const { violations } = await new AxeBuilder({ page: pg }).withTags(ETIQUETAS_AXE).analyze();
        for (const v of violations) incidencias.push(`${ancho}px ${ruta}: ${v.id} ${v.nodes.map((x) => x.target.join(' ')).slice(0, 3).join(' · ')}`);
        const anchoDoc = await pg.evaluate(() => document.documentElement.scrollWidth);
        if (anchoDoc > ancho) incidencias.push(`${ancho}px ${ruta}: desborda (${anchoDoc} px)`);
      }
      await ctx.close();
    }
  }
  if (incidencias.length) fallo(`US3 axe/desbordamiento:\n  ${incidencias.join('\n  ')}`);
  else ok(`US3 axe 0 incumplimientos y sin desbordamiento en 7 vistas del área a ${ANCHOS.join('/')} px`);
  await sinVerificar.close();
  await anonimo.close();
}

// ── US4 · Recuperar la contraseña ───────────────────────────────────────────────────────────

const NUEVA = 'otra frase nueva bastante larga';

async function us4({ verificada }) {
  // Una sesión abierta antes en otro navegador: al cambiar la contraseña pasa a «caducada».
  const antes = await contextoConSesion(verificada);
  const a = await antes.newPage();
  await a.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
  await a.waitForSelector('.area-barra-sesion');

  // Paso 1: pedir el enlace. La respuesta es la misma que con un correo sin cuenta.
  const anonimo = await nuevoContexto();
  const p = await anonimo.newPage();
  const pedir = async (correo) => {
    await p.goto(`${base}/area-penasagra/recuperar`, { waitUntil: 'networkidle' });
    await p.fill('#recuperar-correo', correo);
    await p.click('form.area-formulario button[type="submit"]');
    await p.waitForSelector('.area-enviado[role="status"]');
    return (await p.textContent('.area-enviado'))?.trim();
  };
  const sinCuenta = await pedir(correoDe('nadie'));
  const conCuenta = await pedir(verificada);
  const mensaje = await esperarCorreo(verificada, 'Restablece tu contraseña del Área Peñasagra');
  const enlace = enlaceDe(mensaje, 'recuperar');
  if (sinCuenta !== conCuenta) fallo('US4 la petición responde distinto con y sin cuenta');
  else if (!enlace) fallo('US4 no llega el enlace de recuperación');
  else ok('US4 petición uniforme y enlace de recuperación en Mailpit');
  if (!enlace) return;

  // Paso 2: el token sale de la URL; si no coinciden, se avisa antes de enviar.
  await p.goto(enlace, { waitUntil: 'networkidle' });
  await p.waitForSelector('#recuperar-password');
  const urlLimpia = !p.url().includes('token');
  await p.fill('#recuperar-password', NUEVA);
  await p.fill('#recuperar-confirmacion', NUEVA + 'x');
  await p.click('form.area-formulario button[type="submit"]');
  await p.waitForSelector('#recuperar-confirmacion[aria-invalid="true"]');
  // El foco llega en el fotograma siguiente (`requestAnimationFrame`).
  await p.waitForFunction(() => document.activeElement?.id === 'recuperar-confirmacion', null, { timeout: 3000 }).catch(() => {});
  const foco = await p.evaluate(() => document.activeElement?.id);
  const aviso = (await p.textContent('#recuperar-confirmacion-error'))?.trim();
  await p.fill('#recuperar-confirmacion', NUEVA);
  await p.click('form.area-formulario button[type="submit"]');
  await p.waitForSelector('.area-enviado h2');
  const titulo = (await p.textContent('.area-enviado h2'))?.trim();
  const avisoCambio = await esperarCorreo(verificada, 'Tu contraseña del Área Peñasagra ha cambiado');
  if (!urlLimpia) fallo('US4 el token sigue en la URL');
  else if (aviso !== 'Las contraseñas no coinciden.' || foco !== 'recuperar-confirmacion') fallo(`US4 confirmación: «${aviso}», foco en ${foco}`);
  else if (titulo !== 'Contraseña cambiada' || !avisoCambio) fallo(`US4 resultado: «${titulo}», aviso ${Boolean(avisoCambio)}`);
  else ok('US4 contraseña nueva: token fuera de la URL, aviso si no coinciden, «Contraseña cambiada» y aviso por correo');

  // La sesión anterior caduca; se entra con la nueva y se vuelve a la misma página.
  await a.goto(`${base}/area-penasagra/perfil`, { waitUntil: 'networkidle' });
  const caducada = await a.isVisible('.area-estado-sesion_caducada');
  if (caducada) {
    await a.click('.area-estado-sesion_caducada a.button');
    await a.waitForSelector('#acceso-correo');
    await entrarPorPantalla(a, verificada, PASSWORD);
    await a.waitForSelector('.area-error-formulario');
    await entrarPorPantalla(a, verificada, NUEVA);
    await a.waitForURL(`${base}/area-penasagra/perfil`, { timeout: 10000 }).catch(() => {});
  }
  if (!caducada || !a.url().endsWith('/area-penasagra/perfil')) fallo(`US4 sesión anterior: caducada ${caducada}, ${a.url()}`);
  else ok('US4 la sesión abierta antes pasa a «Tu sesión ha caducado»; la antigua no entra y la nueva sí');

  // El enlace ya usado: se explica y se ofrece pedir otro.
  await p.goto(enlace, { waitUntil: 'networkidle' });
  await p.fill('#recuperar-password', 'una tercera frase larga');
  await p.fill('#recuperar-confirmacion', 'una tercera frase larga');
  await p.click('form.area-formulario button[type="submit"]');
  await p.waitForSelector('.area-estado-error');
  const usado = (await p.textContent('.area-estado-error'))?.trim() ?? '';
  const otro = await p.getAttribute('.area-estado-error a.button', 'href');
  if (!usado.includes('Este enlace ya se ha usado.') || otro !== '/area-penasagra/recuperar') fallo(`US4 enlace usado: «${usado}», ${otro}`);
  else ok('US4 enlace usado: «Este enlace ya se ha usado.» con «Pedir otro enlace»');
  await antes.close();
  await anonimo.close();

  // axe y desbordamiento de los dos pasos a 360, 768, 1024 y 1440 px.
  const incidencias = [];
  for (const ancho of ANCHOS) {
    const ctx = await nuevoContexto({ viewport: { width: ancho, height: 900 } });
    const pg = await ctx.newPage();
    for (const ruta of ['/area-penasagra/recuperar', '/area-penasagra/recuperar?token=prueba-de-marcado']) {
      await pg.goto(base + ruta, { waitUntil: 'networkidle' });
      await pg.waitForSelector('form.area-formulario');
      const { violations } = await new AxeBuilder({ page: pg }).withTags(ETIQUETAS_AXE).analyze();
      for (const v of violations) incidencias.push(`${ancho}px ${ruta}: ${v.id} ${v.nodes.map((x) => x.target.join(' ')).slice(0, 3).join(' · ')}`);
      const anchoDoc = await pg.evaluate(() => document.documentElement.scrollWidth);
      if (anchoDoc > ancho) incidencias.push(`${ancho}px ${ruta}: desborda (${anchoDoc} px)`);
    }
    await ctx.close();
  }
  if (incidencias.length) fallo(`US4 axe/desbordamiento:\n  ${incidencias.join('\n  ')}`);
  else ok(`US4 axe 0 incumplimientos y sin desbordamiento en los dos pasos a ${ANCHOS.join('/')} px`);
}

// ── US5 · Mantener el perfil ────────────────────────────────────────────────────────────────

async function us5({ verificada, password }) {
  const ctx = await contextoConSesion(verificada, {}, password);
  const p = await ctx.newPage();
  const abrir = async (pagina) => {
    await pagina.goto(`${base}/area-penasagra/perfil`, { waitUntil: 'networkidle' });
    await pagina.waitForSelector('#perfil-nombre');
  };
  const guardar = async (pagina) => {
    await pagina.click('#datos button[type="submit"]');
    await pagina.waitForSelector('#datos .success-message, #datos [role="alert"], #datos [aria-invalid="true"]');
  };

  // Casillas desactivadas de partida; guardar y recargar (escenarios 1 y 2).
  await abrir(p);
  const dePartida = !(await p.isChecked('#perfil-comunicaciones')) && !(await p.isChecked('#perfil-listados'));
  await p.fill('#perfil-telefono', '600 11 22 33');
  await p.selectOption('#perfil-talla_camiseta', 'M');
  await p.selectOption('#perfil-talla_sudadera', 'XL');
  await p.check('#perfil-comunicaciones');
  await guardar(p);
  const guardado = (await p.textContent('#datos .success-message').catch(() => ''))?.trim();
  await abrir(p);
  const tras = [
    await p.inputValue('#perfil-telefono'),
    await p.inputValue('#perfil-talla_camiseta'),
    await p.inputValue('#perfil-talla_sudadera'),
    await p.isChecked('#perfil-comunicaciones'),
    await p.isChecked('#perfil-listados'),
  ];
  const fecha = psql(`SELECT acepta_comunicaciones_en IS NOT NULL AND visible_en_listados_en IS NULL FROM cuentas WHERE correo = ${literal(verificada)}`);
  if (!dePartida) fallo('US5 las casillas no parten desactivadas');
  else if (guardado !== 'Cambios guardados.' || JSON.stringify(tras) !== JSON.stringify(['600 11 22 33', 'M', 'XL', true, false])) fallo(`US5 guardar y recargar: «${guardado}», ${JSON.stringify(tras)}`);
  else if (fecha !== 't') fallo('US5 el consentimiento no guarda su fecha');
  else ok('US5 casillas desactivadas de partida; «Cambios guardados» y los datos siguen al recargar; el consentimiento guarda su fecha');

  // Dos pestañas: la segunda en guardar recibe el conflicto y «Recargar» trae lo nuevo (escenario 3).
  const q = await ctx.newPage();
  await abrir(q);
  await p.fill('#perfil-nombre', 'Lucía Pestaña');
  await guardar(p);
  await q.fill('#perfil-telefono', '699 00 00 00');
  await guardar(q);
  const conflicto = (await q.textContent('#datos .area-conflicto').catch(() => ''))?.trim() ?? '';
  const telefonoAntes = psql(`SELECT telefono FROM cuentas WHERE correo = ${literal(verificada)}`);
  if (conflicto.includes('Otra persona ha modificado estos datos')) {
    await q.click('#datos .area-conflicto button');
    await q.waitForFunction(() => document.querySelector('#perfil-nombre')?.value === 'Lucía Pestaña');
  }
  const recargado = await q.inputValue('#perfil-nombre');
  await q.fill('#perfil-telefono', '699 00 00 00');
  await guardar(q);
  const despues = psql(`SELECT nombre || '|' || telefono FROM cuentas WHERE correo = ${literal(verificada)}`);
  if (!conflicto.includes('Otra persona ha modificado estos datos') || telefonoAntes !== '600 11 22 33') fallo(`US5 dos pestañas: «${conflicto}», teléfono ${telefonoAntes}`);
  else if (recargado !== 'Lucía Pestaña' || despues !== 'Lucía Pestaña|699 00 00 00') fallo(`US5 «Recargar»: ${recargado}, ${despues}`);
  else ok('US5 dos pestañas: conflicto sin sobrescribir; «Recargar» trae los datos nuevos y guarda');
  await q.close();

  // Teléfono no válido: el error nombra el campo y el foco va a él (escenario 4).
  await abrir(p);
  await p.fill('#perfil-telefono', 'seis-cifras');
  await p.click('#datos button[type="submit"]');
  await p.waitForSelector('#perfil-telefono[aria-invalid="true"]');
  await p.waitForFunction(() => document.activeElement?.id === 'perfil-telefono', null, { timeout: 3000 }).catch(() => {});
  const errorTelefono = (await p.textContent('#perfil-telefono-error'))?.trim();
  const focoTelefono = await p.evaluate(() => document.activeElement?.id);
  if (errorTelefono !== 'Revisa el campo «teléfono».' || focoTelefono !== 'perfil-telefono') fallo(`US5 teléfono: «${errorTelefono}», foco ${focoTelefono}`);
  else ok('US5 teléfono no válido: error junto al campo y foco en él');
  await ctx.close();

  // axe y desbordamiento del perfil con sesión a 360, 768, 1024 y 1440 px.
  const incidencias = [];
  for (const ancho of ANCHOS) {
    const c = await contextoConSesion(verificada, { viewport: { width: ancho, height: 900 } }, password);
    const pg = await c.newPage();
    await abrir(pg);
    await cargarTodo(pg);
    const { violations } = await new AxeBuilder({ page: pg }).withTags(ETIQUETAS_AXE).analyze();
    for (const v of violations) incidencias.push(`${ancho}px: ${v.id} ${v.nodes.map((x) => x.target.join(' ')).slice(0, 3).join(' · ')}`);
    const anchoDoc = await pg.evaluate(() => document.documentElement.scrollWidth);
    if (anchoDoc > ancho) incidencias.push(`${ancho}px: desborda (${anchoDoc} px)`);
    await c.close();
  }
  if (incidencias.length) fallo(`US5 axe/desbordamiento del perfil:\n  ${incidencias.join('\n  ')}`);
  else ok(`US5 axe 0 incumplimientos y sin desbordamiento en el perfil a ${ANCHOS.join('/')} px`);
}

// ── US6 · Cambiar el correo o la contraseña ─────────────────────────────────────────────────

const TERCERA = 'una tercera frase bastante larga';
const ASUNTO_CAMBIO = 'Confirma tu nuevo correo del Área Peñasagra';
const ASUNTO_AVISO = 'Se ha pedido cambiar el correo de tu cuenta';

const correosA = (destinatario, plantilla) => psql(`SELECT count(*) FROM correos WHERE destinatario = ${literal(destinatario)} AND plantilla = ${literal(plantilla)}`);

async function us6({ verificada, password }) {
  const id = cuentaDe(verificada).id;
  const nuevo = correoDe('lucia-nueva');
  const perfil = `${base}/area-penasagra/perfil`;
  const ctx = await contextoConSesion(verificada, {}, password);
  const p = await ctx.newPage();
  await p.goto(perfil, { waitUntil: 'networkidle' });
  await p.waitForSelector('#correo-nuevo');

  // Contraseña incorrecta: error junto al campo, que se vacía y recibe el foco; no sale nada (escenario 4).
  await p.fill('#correo-nuevo', nuevo);
  await p.fill('#correo-password', 'otra contraseña larga');
  await p.click('#correo button[type="submit"]');
  await p.waitForSelector('#correo-password[aria-invalid="true"]');
  await p.waitForFunction(() => document.activeElement?.id === 'correo-password', null, { timeout: 3000 }).catch(() => {});
  const errorClave = (await p.textContent('#correo-password-error'))?.trim();
  const focoClave = await p.evaluate(() => document.activeElement?.id);
  const vacia = (await p.inputValue('#correo-password')) === '';
  const nadaEncolado = correosA(nuevo, 'cambiar_correo') === '0';
  if (errorClave !== 'La contraseña no es correcta.' || focoClave !== 'correo-password' || !vacia || !nadaEncolado) fallo(`US6 contraseña incorrecta: «${errorClave}», foco ${focoClave}, vacía ${vacia}, sin envío ${nadaEncolado}`);
  else ok('US6 contraseña incorrecta: error junto al campo, campo vacío con el foco y ningún correo');

  // Con la contraseña: enlace a la nueva, aviso a la antigua y el correo sin cambiar (escenario 1).
  await p.fill('#correo-password', password);
  await p.click('#correo button[type="submit"]');
  await p.waitForSelector('#correo .success-message');
  const enviado = (await p.textContent('#correo .success-message'))?.trim() ?? '';
  const enlace = enlaceDe(await esperarCorreo(nuevo, ASUNTO_CAMBIO), 'verificacion');
  const aviso = await esperarCorreo(verificada, ASUNTO_AVISO);
  const sinCambiar = psql(`SELECT correo FROM cuentas WHERE id = ${id}`);
  if (!enviado.includes('El correo de tu cuenta no cambia hasta que lo abras.') || !enlace) fallo(`US6 petición: «${enviado}», enlace ${Boolean(enlace)}`);
  else if (!aviso || !aviso.Text.includes(nuevo)) fallo('US6 la dirección antigua no recibe el aviso con la nueva');
  else if (sinCambiar !== verificada) fallo(`US6 el correo cambió antes de confirmar: ${sinCambiar}`);
  else ok('US6 petición: enlace a la dirección nueva, aviso a la antigua y el correo sin cambiar hasta confirmar');
  if (!enlace) return { correo: verificada, password };

  // El enlace: «Correo cambiado»; se entra con la nueva y no con la antigua (escenario 2).
  await p.goto(enlace, { waitUntil: 'networkidle' });
  await p.waitForSelector('.area-enviado h2, .area-estado-error h2', { timeout: 10000 });
  const titulo = (await p.textContent('.area-enviado h2, .area-estado-error h2'))?.trim();
  const urlLimpia = !p.url().includes('token');
  const anonimo = await nuevoContexto();
  const entrar = async (correo) => (await anonimo.request.post(`${base}/api/area/sesion`, { headers: { Origin: origen }, data: { correo, password } })).status();
  const [conAntigua, conNueva] = [await entrar(verificada), await entrar(nuevo)];
  await anonimo.close();
  const cuenta = cuentaDe(nuevo);
  if (titulo !== 'Correo cambiado' || !urlLimpia) fallo(`US6 confirmación: «${titulo}», token fuera ${urlLimpia}`);
  else if (cuenta?.id !== id || !cuenta.verificada || conAntigua !== 401 || conNueva !== 200) fallo(`US6 tras confirmar: ${JSON.stringify(cuenta)}, antigua ${conAntigua}, nueva ${conNueva}`);
  else ok('US6 enlace abierto: «Correo cambiado», la cuenta usa la nueva ya confirmada; la antigua no entra');

  // Contraseña con dos navegadores: este sigue dentro y el otro pasa a «sesión caducada» (escenario 6).
  const otro = await contextoConSesion(nuevo, {}, password);
  const o = await otro.newPage();
  await o.goto(perfil, { waitUntil: 'networkidle' });
  await o.waitForSelector('#perfil-nombre');
  await p.goto(perfil, { waitUntil: 'networkidle' });
  await p.waitForSelector('#password-actual');
  await p.fill('#password-actual', password);
  await p.fill('#password-nueva', TERCERA);
  await p.fill('#password-confirmacion', `${TERCERA}x`);
  await p.click('#contrasena button[type="submit"]');
  await p.waitForSelector('#password-confirmacion[aria-invalid="true"]');
  const noCoinciden = (await p.textContent('#password-confirmacion-error'))?.trim();
  await p.fill('#password-confirmacion', TERCERA);
  await p.click('#contrasena button[type="submit"]');
  await p.waitForSelector('#contrasena .success-message, #contrasena [aria-invalid="true"], #contrasena .area-error-formulario');
  const cambiada = (await p.textContent('#contrasena .success-message').catch(() => ''))?.trim();
  const avisoClave = await esperarCorreo(nuevo, 'Tu contraseña del Área Peñasagra ha cambiado');
  await p.reload({ waitUntil: 'networkidle' });
  const sigueDentro = await p.waitForSelector('#perfil-nombre', { timeout: 5000 }).then(() => true, () => false);
  await o.click('#datos button[type="submit"]');
  const otroCaduca = await o.waitForSelector('.area-estado-sesion_caducada', { timeout: 5000 }).then(() => true, () => false);
  await otro.close();
  if (noCoinciden !== 'Las contraseñas no coinciden.') fallo(`US6 repetición: «${noCoinciden}»`);
  else if (cambiada !== 'Contraseña cambiada. Hemos cerrado tus otras sesiones abiertas.' || !avisoClave) fallo(`US6 cambio de contraseña: «${cambiada}», aviso ${Boolean(avisoClave)}`);
  else if (!sigueDentro || !otroCaduca) fallo(`US6 sesiones: esta sigue ${sigueDentro}, la otra caduca ${otroCaduca}`);
  else ok('US6 contraseña cambiada: aviso por correo; esta sesión sigue y la del otro navegador pasa a «Tu sesión ha caducado»');
  await ctx.close();

  // Cuenta sin verificar (escenario 7). Primero, axe y desbordamiento de su perfil, con la
  // columna «Correo» sola, a 360, 768, 1024 y 1440 px.
  const olga = correoDe('olga');
  await rellenarRegistro({ correo: olga, nombre: 'Olga' });
  await textoEnviado();
  const incidencias = [];
  for (const ancho of ANCHOS) {
    const c = await contextoConSesion(olga, { viewport: { width: ancho, height: 900 } });
    const pg = await c.newPage();
    await pg.goto(perfil, { waitUntil: 'networkidle' });
    await pg.waitForSelector('#correo-nuevo');
    await cargarTodo(pg);
    const { violations } = await new AxeBuilder({ page: pg }).withTags(ETIQUETAS_AXE).analyze();
    for (const v of violations) incidencias.push(`${ancho}px: ${v.id} ${v.nodes.map((x) => x.target.join(' ')).slice(0, 3).join(' · ')}`);
    const anchoDoc = await pg.evaluate(() => document.documentElement.scrollWidth);
    if (anchoDoc > ancho) incidencias.push(`${ancho}px: desborda (${anchoDoc} px)`);
    await c.close();
  }
  if (incidencias.length) fallo(`US6 axe/desbordamiento del perfil sin verificar:\n  ${incidencias.join('\n  ')}`);
  else ok(`US6 axe 0 incumplimientos y sin desbordamiento en el perfil sin verificar a ${ANCHOS.join('/')} px`);

  // «Usar otro correo» lleva a «Correo», con el foco en la dirección nueva.
  const sv = await contextoConSesion(olga);
  const s = await sv.newPage();
  await s.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
  await s.waitForSelector('.area-verificacion');
  await s.click('.area-verificacion a:has-text("Usar otro correo")');
  await s.waitForSelector('#correo-nuevo');
  const urlOtro = s.url();
  await s.waitForFunction(() => document.activeElement?.id === 'correo-nuevo', null, { timeout: 3000 }).catch(() => {});
  const focoOlga = await s.evaluate(() => document.activeElement?.id);
  const sinContrasena = (await s.locator('#contrasena').count()) === 0;
  const olgaBien = correoDe('olga-bien');
  await s.fill('#correo-nuevo', olgaBien);
  await s.fill('#correo-password', PASSWORD);
  await s.click('#correo button[type="submit"]');
  await s.waitForSelector('#correo .success-message');
  const enlaceOlga = enlaceDe(await esperarCorreo(olgaBien, ASUNTO_CAMBIO), 'verificacion');
  const sinAviso = correosA(olga, 'aviso_cambio_correo') === '0';
  let tituloOlga = null;
  if (enlaceOlga) {
    await s.goto(enlaceOlga, { waitUntil: 'networkidle' });
    await s.waitForSelector('.area-enviado h2');
    tituloOlga = (await s.textContent('.area-enviado h2'))?.trim();
  }
  await s.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
  await s.waitForSelector('.area-barra-sesion');
  const sinAvisoVerificacion = (await s.locator('.area-verificacion').count()) === 0;
  const olgaCuenta = cuentaDe(olgaBien);
  if (!urlOtro.endsWith('/area-penasagra/perfil#correo') || focoOlga !== 'correo-nuevo' || !sinContrasena) fallo(`US6 «Usar otro correo»: ${urlOtro}, foco ${focoOlga}, sin «Contraseña» ${sinContrasena}`);
  else if (!enlaceOlga || !sinAviso || tituloOlga !== 'Correo cambiado') fallo(`US6 sin verificar: enlace ${Boolean(enlaceOlga)}, sin aviso a la mal escrita ${sinAviso}, «${tituloOlga}»`);
  else if (!olgaCuenta?.verificada || !sinAvisoVerificacion) fallo(`US6 sin verificar: queda verificada ${olgaCuenta?.verificada}, aviso fuera ${sinAvisoVerificacion}`);
  else ok('US6 sin verificar: «Usar otro correo» lleva a «Correo» con el foco; la dirección nueva queda confirmada y la mal escrita no recibe nada');
  await sv.close();

  return { correo: nuevo, password: TERCERA };
}

// ── US7 · Acceso «Área Peñasagra» en la cabecera ────────────────────────────────────────────
// La geometría de la cabecera (0 px, huecos y forma compacta en 90 vistas) está en
// `verificar-logo.mjs --area`; aquí, los rótulos con y sin sesión y su cambio sin recargar.

async function us7({ correo, password }) {
  const rotulo = (pg) => pg.getAttribute('.nav-area', 'aria-label');

  // Sin sesión: «Área Peñasagra» lleva al inicio del área; INSCRIPCIONES conserva su destino (escenario 1).
  const anonimo = await nuevoContexto({ viewport: { width: 1440, height: 900 } });
  const a = await anonimo.newPage();
  await a.goto(`${base}/carreras`, { waitUntil: 'networkidle' });
  await a.waitForSelector('.nav-area');
  const sinSesion = [await rotulo(a), (await a.textContent('.nav-area span'))?.trim(), await a.getAttribute('.nav-cta', 'href')];
  await a.click('.nav-area');
  await a.waitForURL(`${base}/area-penasagra`, { timeout: 10000 }).catch(() => {});
  const destino = a.url();
  await anonimo.close();
  if (JSON.stringify(sinSesion) !== JSON.stringify(['Área Peñasagra', 'Área Peñasagra', '/inscripciones']) || !destino.endsWith('/area-penasagra')) fallo(`US7 sin sesión: ${JSON.stringify(sinSesion)}, ${destino}`);
  else ok('US7 sin sesión: «Área Peñasagra» lleva al inicio del área e INSCRIPCIONES conserva su destino');

  // Con sesión: «Mi área» con texto a 1440, compacta a 1024 y en el desplegable a 360 (escenarios 2 y 3).
  const ctx = await contextoConSesion(correo, { viewport: { width: 1440, height: 900 } }, password);
  const p = await ctx.newPage();
  await p.goto(`${base}/carreras`, { waitUntil: 'networkidle' });
  await p.waitForSelector('.nav-area');
  const ancho1440 = [await rotulo(p), (await p.textContent('.nav-area span'))?.trim()];
  await p.setViewportSize({ width: 1024, height: 900 });
  const compacta = await p.evaluate(() => {
    const a = document.querySelector('.nav-area');
    return [a.getAttribute('aria-label'), a.getAttribute('title'), getComputedStyle(a.querySelector('span')).display, getComputedStyle(a.querySelector('svg')).display];
  });
  await p.setViewportSize({ width: 360, height: 900 });
  const botonOculto = !(await p.isVisible('.nav-area'));
  await p.click('.menu-toggle');
  await p.waitForSelector('.header nav.open .nav-area-movil');
  const movil = (await p.textContent('.nav-area-movil'))?.trim();
  if (JSON.stringify(ancho1440) !== JSON.stringify(['Mi área', 'Mi área'])) fallo(`US7 con sesión a 1440 px: ${JSON.stringify(ancho1440)}`);
  else if (JSON.stringify(compacta) !== JSON.stringify(['Mi área', 'Mi área', 'none', 'block'])) fallo(`US7 forma compacta a 1024 px: ${JSON.stringify(compacta)}`);
  else if (!botonOculto || movil !== 'Mi área') fallo(`US7 a 360 px: botón oculto ${botonOculto}, desplegable «${movil}»`);
  else ok('US7 con sesión: «Mi área» con texto a 1440 px, compacta con su nombre accesible a 1024 px y en el desplegable a 360 px');

  // Se cierra la sesión en otra pestaña: esta cambia el rótulo sin recargar.
  await p.setViewportSize({ width: 1440, height: 900 });
  await p.reload({ waitUntil: 'networkidle' });
  await p.waitForSelector('.nav-area[aria-label="Mi área"]');
  const q = await ctx.newPage();
  await q.goto(`${base}/area-penasagra`, { waitUntil: 'networkidle' });
  await q.click('.area-barra-sesion button');
  await q.waitForSelector('a[href="/area-penasagra/registro"].button');
  const cambia = await p.waitForFunction(() => document.querySelector('.nav-area')?.getAttribute('aria-label') === 'Área Peñasagra', null, { timeout: 5000 }).then(() => true, () => false);
  const trasCerrar = await rotulo(q);
  await ctx.close();
  if (!cambia || trasCerrar !== 'Área Peñasagra') fallo(`US7 al cerrar la sesión: la otra pestaña cambia ${cambia}, esta «${trasCerrar}»`);
  else ok('US7 al cerrar la sesión vuelve «Área Peñasagra», también en otra pestaña abierta sin recargarla');
}

// ── US8 · Gestionar cuentas desde el panel ──────────────────────────────────────────────────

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

const FICHA_LISTA = '.area-admin-ficha, .area-admin-error, .admin-card h2';

async function abrirFicha(pg, id) {
  await pg.goto(`${base}/admin/area-penasagra/cuentas/${id}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector(FICHA_LISTA, { timeout: 15000 });
}

const textoDe = async (pg, selector) => ((await pg.textContent(selector)) ?? '').replace(/\s+/g, ' ').trim();
/** Estado del acceso del corredor desde un contexto limpio (403 si está suspendida). */
async function accesoCorredor(correo, password) {
  const ctx = await nuevoContexto();
  const r = await ctx.request.post(`${base}/api/area/sesion`, { headers: { Origin: origen }, data: { correo, password } });
  await ctx.close();
  return r.status();
}

async function us8({ correo, password }) {
  const cuenta = cuentaDe(correo);
  const nora = correoDe('nora');
  const sinVerificar = cuentaDe(nora);
  const { ctx: panel, usuario } = await contextoPanel({ viewport: { width: 1440, height: 900 } });
  const p = await panel.newPage();

  // Barra lateral con el grupo «ÁREA PEÑASAGRA» (escenario 1).
  await p.goto(`${base}/admin`, { waitUntil: 'networkidle' });
  await p.waitForSelector('.admin-sidebar nav[aria-label="Área Peñasagra"]', { timeout: 15000 });
  const grupo = await p.$$eval('.admin-sidebar nav[aria-label="Área Peñasagra"] a', (as) => as.map((a) => [a.getAttribute('href'), a.textContent.trim()]));
  const rotuloGrupo = await textoDe(p, '.sidebar-label-area');
  // Feature 014 añade Socios y Planes al grupo (research R20).
  // Feature 015 (research R18): «Cuotas y pagos» e «Incidencias» van entre Cuentas y Planes.
  // Feature 017 (US6 y US7): «Avisos» y «Ajustes del área» van al final.
  // Feature 018 (US1): «Empresas y ventajas», después de Planes.
  // Feature 019 (US2): «Vinculaciones», después de Empresas y ventajas.
  // Feature 020 (US1 y US10): «Quedadas» y «Organizadores», después de Vinculaciones.
  // Feature 021 (US5): «Rutas», entre las dos.
  // Feature 022 (US1 y US8): «Campañas» y «Pedidos», después de Empresas y ventajas.
  // Feature 023 (US1): «Publicaciones», después de Pedidos.
  // Feature 024 (US1): «Comunicaciones», entre Auditoría y Avisos.
  const esperado = [
    ['/admin/area-penasagra', 'Resumen'],
    ['/admin/area-penasagra/socios', 'Socios'],
    ['/admin/area-penasagra/cuentas', 'Cuentas'],
    ['/admin/area-penasagra/pagos', 'Cuotas y pagos'],
    ['/admin/area-penasagra/incidencias', 'Incidencias'],
    ['/admin/area-penasagra/planes', 'Planes'],
    ['/admin/area-penasagra/ventajas', 'Empresas y ventajas'],
    ['/admin/area-penasagra/campanas', 'Campañas'],
    ['/admin/area-penasagra/pedidos', 'Pedidos'],
    ['/admin/area-penasagra/publicaciones', 'Publicaciones'],
    ['/admin/area-penasagra/vinculaciones', 'Vinculaciones'],
    ['/admin/area-penasagra/quedadas', 'Quedadas'],
    ['/admin/area-penasagra/rutas', 'Rutas'],
    ['/admin/area-penasagra/organizadores', 'Organizadores'],
    ['/admin/area-penasagra/auditoria', 'Auditoría'],
    ['/admin/area-penasagra/comunicaciones', 'Comunicaciones'],
    ['/admin/area-penasagra/avisos', 'Avisos'],
    ['/admin/area-penasagra/ajustes', 'Ajustes del área'],
  ];
  if (rotuloGrupo !== 'ÁREA PEÑASAGRA' || JSON.stringify(grupo) !== JSON.stringify(esperado)) fallo(`US8 barra lateral: «${rotuloGrupo}» ${JSON.stringify(grupo)}`);
  else ok('US8 barra lateral: grupo «ÁREA PEÑASAGRA» con Resumen, Socios, Cuentas, Cuotas y pagos, Incidencias, Planes, Empresas y ventajas, Campañas, Pedidos, Publicaciones, Vinculaciones, Quedadas, Rutas, Organizadores, Auditoría, Avisos y Ajustes del área');

  // Búsqueda, filtros y paginación en la API (escenario 2).
  await p.click('.admin-sidebar a[href="/admin/area-penasagra/cuentas"]');
  await p.waitForSelector('.admin-table, .admin-empty', { timeout: 15000 });
  await p.fill('input[aria-label="Buscar cuentas"]', correo.toUpperCase());
  await p.waitForFunction((c) => [...document.querySelectorAll('.admin-table tbody tr')].length === 1 && document.querySelector('.admin-table tbody')?.textContent.includes(c), correo, { timeout: 10000 });
  const rango = await textoDe(p, '.area-admin-paginacion .table-total');
  await p.fill('input[aria-label="Buscar cuentas"]', sufijo);
  await p.waitForFunction(() => document.querySelectorAll('.admin-table tbody tr').length > 1, null, { timeout: 10000 });
  const deEstaPasada = Number(psql(`SELECT count(*) FROM cuentas WHERE correo LIKE ${literal(`%-${sufijo}@example.test`)}`));
  const filas = await p.locator('.admin-table tbody tr').count();
  await p.selectOption('select[aria-label="Filtrar por verificación"]', 'false');
  // Espera a que la tabla se repinte con el filtro: todas las filas sin verificar y Nora entre ellas.
  const soloSinVerificar = await p
    .waitForFunction(
      (c) => {
        const trs = [...document.querySelectorAll('.admin-table tbody tr')];
        return trs.length > 0 && trs.every((tr) => tr.textContent.includes('Sin verificar')) && trs.some((tr) => tr.textContent.includes(c));
      },
      nora,
      { timeout: 10000 },
    )
    .then(() => true, () => false);
  await p.selectOption('select[aria-label="Filtrar por estado"]', 'suspendida');
  await p.waitForSelector('.admin-empty h3', { timeout: 10000 });
  const vacia = await textoDe(p, '.admin-empty h3');
  if (rango !== 'Del 1 al 1 de 1') fallo(`US8 búsqueda por correo en mayúsculas: «${rango}»`);
  else if (filas !== Math.min(deEstaPasada, 25)) fallo(`US8 búsqueda por el sufijo: ${filas} filas de ${deEstaPasada}`);
  else if (!soloSinVerificar || vacia !== 'No hay cuentas que coincidan.') fallo(`US8 filtros: sin verificar ${soloSinVerificar}, vacía «${vacia}»`);
  else ok(`US8 lista: búsqueda sin distinguir mayúsculas (${deEstaPasada} cuentas de esta pasada), filtros de verificación y estado`);

  // Ficha sin secretos y con las sesiones abiertas (escenario 3).
  const corredor = await contextoConSesion(correo, {}, password);
  await abrirFicha(p, cuenta.id);
  const ficha = await textoDe(p, 'main');
  const sesiones = await textoDe(p, '.area-admin-datos div:has(dt:text-is("Sesiones")) dd');
  const html = (await p.content()).toLowerCase();
  if (!/sesi(ón|ones) abiertas?$/.test(sesiones) || sesiones.startsWith('Ninguna')) fallo(`US8 ficha: sesiones «${sesiones}»`);
  else if (/argon|\$argon2|token=|hash_password/.test(html) || !ficha.includes(correo)) fallo('US8 ficha: muestra datos que no debe o le falta el correo');
  else ok(`US8 ficha: datos, estado y «${sesiones}», sin contraseña ni enlaces`);

  // Dos pestañas sobre la misma ficha: la segunda queda con la versión vieja (escenario 7).
  const p2 = await panel.newPage();
  await abrirFicha(p2, cuenta.id);

  // Suspender con motivo y confirmación: corta la sesión abierta (escenario 4).
  await p.click('button:has-text("Suspender cuenta")');
  await p.waitForSelector('[role="dialog"] #motivo-accion');
  const focoInicial = await p.evaluate(() => document.activeElement?.id);
  const ordenFoco = [];
  for (let i = 0; i < 3; i++) {
    await p.keyboard.press('Tab');
    ordenFoco.push(await p.evaluate(() => document.activeElement?.id || document.activeElement?.textContent?.trim()));
  }
  await p.click('[role="dialog"] button[type="submit"]');
  await p.waitForSelector('#motivo-accion[aria-invalid="true"]');
  const errorVacio = await textoDe(p, '#motivo-accion-error');
  const motivo = 'Prueba de verificación de la US8';
  await p.fill('#motivo-accion', motivo);
  await p.click('[role="dialog"] button[type="submit"]');
  await p.waitForSelector('.success-message', { timeout: 10000 });
  const hecho = await textoDe(p, '.success-message');
  const estadoTras = await textoDe(p, '.area-admin-estado .status-pill');
  const focoAviso = await p.evaluate(() => document.activeElement?.classList.contains('area-admin-aviso-accion'));
  const trasSuspender = [await estadoApi(corredor, '/api/area/yo'), await accesoCorredor(correo, password)];
  if (focoInicial !== 'motivo-accion' || JSON.stringify(ordenFoco) !== JSON.stringify(['Cancelar', 'Suspender cuenta', 'motivo-accion'])) fallo(`US8 diálogo: foco ${focoInicial}, orden ${JSON.stringify(ordenFoco)}`);
  else if (!errorVacio.startsWith('Escribe el motivo')) fallo(`US8 motivo vacío: «${errorVacio}»`);
  else if (!hecho.startsWith('Cuenta suspendida') || estadoTras !== 'Suspendida' || !focoAviso) fallo(`US8 suspender: «${hecho}», «${estadoTras}», foco en el aviso ${focoAviso}`);
  else if (trasSuspender.join() !== '401,403') fallo(`US8 tras suspender, el corredor obtiene ${trasSuspender}`);
  else ok('US8 suspender: diálogo con el foco atrapado, motivo obligatorio y la sesión del corredor deja de valer (401; acceso 403)');
  await corredor.close();

  // La pestaña vieja intenta suspender: 409, no pisa nada y ofrece recargar (escenario 7).
  await p2.click('button:has-text("Suspender cuenta")');
  await p2.fill('#motivo-accion', 'Intento con la ficha vieja');
  await p2.click('[role="dialog"] button[type="submit"]');
  await p2.waitForSelector('.area-admin-aviso-accion .error-message', { timeout: 10000 });
  const conflicto = await textoDe(p2, '.area-admin-aviso-accion .error-message span');
  const motivoGuardado = psql(`SELECT motivo_suspension FROM cuentas WHERE id = ${cuenta.id}`);
  await p2.click('button:has-text("Recargar la ficha")');
  await p2.waitForSelector('button:has-text("Reactivar cuenta")', { timeout: 10000 });
  if (!conflicto.startsWith('Otra persona ha modificado estos datos') || motivoGuardado !== motivo) fallo(`US8 conflicto: «${conflicto}», motivo guardado «${motivoGuardado}»`);
  else ok('US8 conflicto con dos pestañas: 409 anunciado, sin pisar el motivo, y «Recargar la ficha» trae el estado nuevo');

  // Esc cierra el diálogo y devuelve el foco al botón.
  await p2.click('button:has-text("Reactivar cuenta")');
  await p2.waitForSelector('[role="dialog"]');
  await p2.keyboard.press('Escape');
  await p2.waitForSelector('[role="dialog"]', { state: 'detached' });
  const focoTrasEsc = await p2.evaluate(() => document.activeElement?.textContent?.trim());

  // Reactivar con motivo: puede volver a entrar (escenario 5).
  await p2.click('button:has-text("Reactivar cuenta")');
  await p2.fill('#motivo-accion', 'Aclarado con la persona');
  await p2.click('[role="dialog"] button[type="submit"]');
  await p2.waitForSelector('.success-message', { timeout: 10000 });
  const reactivada = [await textoDe(p2, '.area-admin-estado .status-pill'), await accesoCorredor(correo, password)];
  if (focoTrasEsc !== 'Reactivar cuenta') fallo(`US8 Esc deja el foco en «${focoTrasEsc}»`);
  else if (reactivada.join() !== 'Activa,200') fallo(`US8 reactivar: ${reactivada}`);
  else ok('US8 reactivar: Esc cierra el diálogo y devuelve el foco; con motivo, la cuenta vuelve a entrar');

  // Reenviar la verificación desde la ficha de una cuenta sin verificar (escenario 6).
  const previos = new Set((await mensajesPara(nora)).map((m) => m.ID));
  if (!sinVerificar || sinVerificar.verificada || sinVerificar.estado !== 'activa') fallo(`US8 reenviar: la cuenta de Nora no sirve (${JSON.stringify(sinVerificar)})`);
  else {
    await abrirFicha(p, sinVerificar.id);
    await p.click('button:has-text("Reenviar verificación")');
    await p.waitForSelector('[role="dialog"]');
    const texto = await textoDe(p, '[role="dialog"] p');
    await p.click('[role="dialog"] button[type="submit"]');
    await p.waitForSelector('.success-message', { timeout: 10000 });
    const nuevo = await esperarCorreo(nora, 'Confirma tu correo del Área Peñasagra', { excluir: previos });
    await p.waitForFunction(() => document.querySelector('.area-admin-auditoria tbody')?.textContent.includes('Verificación reenviada'), null, { timeout: 10000 });
    if (!texto.includes(nora)) fallo(`US8 reenviar: el diálogo dice «${texto}»`);
    else if (!enlaceDe(nuevo, 'verificacion')) fallo('US8 reenviar: no llega el enlace nuevo');
    else ok('US8 reenviar la verificación: enlace nuevo en Mailpit y la acción en las últimas de la ficha');
  }

  // Auditoría con filtros (escenario 9).
  await p.goto(`${base}/admin/area-penasagra/auditoria?entidad=cuenta&entidad_id=${cuenta.id}`, { waitUntil: 'networkidle' });
  await p.waitForSelector('.area-admin-auditoria tbody tr', { timeout: 15000 });
  const registros = await p.$$eval('.area-admin-auditoria tbody tr', (trs) => trs.map((tr) => [...tr.cells].map((td) => td.textContent.trim())));
  const suspension = registros.find((r) => r[1] === 'Cuenta suspendida');
  const reactivacion = registros.find((r) => r[1] === 'Cuenta reactivada');
  const soloEsta = registros.every((r) => r[2] === `Cuenta n.º ${cuenta.id}`);
  await p.fill('input[type="date"] >> nth=0', '2026-12-31');
  await p.fill('input[type="date"] >> nth=1', '2026-12-01');
  const errorFechas = await p.waitForSelector('#auditoria-fechas-error', { timeout: 5000 }).then((e) => e.textContent());
  if (!suspension || suspension[3] !== usuario || suspension[4] !== motivo || reactivacion?.[4] !== 'Aclarado con la persona' || !soloEsta) fallo(`US8 auditoría: ${JSON.stringify(registros)}`);
  else if (errorFechas !== 'La fecha «desde» no puede ser posterior a «hasta».') fallo(`US8 auditoría con fechas al revés: «${errorFechas}»`);
  else ok(`US8 auditoría: ${registros.length} acciones de la cuenta, con quién y motivo; fechas al revés avisadas sin pedir nada`);

  // Resumen con los totales de la base y el último envío (escenario 8).
  await p.goto(`${base}/admin/area-penasagra`, { waitUntil: 'networkidle' });
  await p.waitForSelector('.admin-stat-grid', { timeout: 15000 });
  const tarjetas = await p.$$eval('.admin-stat-grid a', (as) => as.map((a) => [a.querySelector('span').textContent, a.querySelector('strong').textContent]));
  const [total, verificadas] = psql("SELECT count(*), count(*) FILTER (WHERE correo_verificado_en IS NOT NULL AND estado <> 'baja') FROM cuentas").split('|');
  const ultimoEnvio = await textoDe(p, '.area-admin-correo dl div:first-child dd');
  // Feature 014 · US8: el bloque de socios va delante; las tarjetas de cuentas se buscan por su título.
  const deCuentas = (titulo) => tarjetas.find(([t]) => t === titulo)?.[1];
  if (deCuentas('Cuentas registradas') !== total || deCuentas('Con el correo verificado') !== verificadas) fallo(`US8 resumen: ${JSON.stringify(tarjetas)} frente a ${total}/${verificadas}`);
  else if (!/\d{4}, \d{2}:\d{2}$/.test(ultimoEnvio)) fallo(`US8 resumen: último envío «${ultimoEnvio}»`);
  else ok(`US8 resumen: ${total} cuentas, ${verificadas} verificadas y último envío correcto ${ultimoEnvio}`);

  // Una sesión de corredor no abre el panel ni sus datos (escenario 10).
  const soloCorredor = await contextoConSesion(correo, {}, password);
  const denegado = [await estadoApi(soloCorredor, '/api/admin/area/cuentas'), await estadoApi(soloCorredor, '/api/admin/area/resumen')];
  const pc = await soloCorredor.newPage();
  await pc.goto(`${base}/admin/area-penasagra/cuentas`, { waitUntil: 'networkidle' });
  const pideAcceso = await pc.isVisible('.login-page');
  await soloCorredor.close();
  if (denegado.join() !== '401,401' || !pideAcceso) fallo(`US8 corredor en el panel: ${denegado}, acceso ${pideAcceso}`);
  else ok('US8 una sesión de corredor no abre el panel (401 y pantalla de acceso)');

  // axe WCAG 2.1 A/AA y desbordamiento en las cuatro vistas y el diálogo.
  const incidencias = [];
  for (const ancho of ANCHOS) {
    const pg = await panel.newPage();
    await pg.setViewportSize({ width: ancho, height: 900 });
    for (const ruta of ['', '/cuentas', `/cuentas/${cuenta.id}`, '/auditoria', `/cuentas/${cuenta.id}#dialogo`]) {
      await pg.goto(`${base}/admin/area-penasagra${ruta.replace('#dialogo', '')}`, { waitUntil: 'networkidle' });
      await pg.waitForSelector('.admin-stat-grid, .admin-table, .area-admin-ficha', { timeout: 15000 });
      if (ruta.endsWith('#dialogo')) {
        await pg.click('button:has-text("Suspender cuenta")');
        await pg.waitForSelector('[role="dialog"]');
      } else await cargarTodo(pg);
      const { violations } = await new AxeBuilder({ page: pg }).withTags(ETIQUETAS_AXE).analyze();
      for (const v of violations) incidencias.push(`${ancho}px ${ruta || '/'}: ${v.id} ${v.nodes.map((x) => x.target.join(' ')).slice(0, 3).join(' · ')}`);
      const anchoDoc = await pg.evaluate(() => document.documentElement.scrollWidth);
      if (anchoDoc > ancho) incidencias.push(`${ancho}px ${ruta || '/'}: desborda (${anchoDoc} px)`);
    }
    await pg.close();
  }
  if (incidencias.length) fallo(`US8 axe/desbordamiento:\n  ${incidencias.join('\n  ')}`);
  else ok(`US8 axe 0 incumplimientos y sin desbordamiento en 4 vistas y el diálogo a ${ANCHOS.join('/')} px`);
  await panel.close();
}

// ── US9 · Darse de baja ─────────────────────────────────────────────────────────────────────

async function us9({ correo, password }) {
  const antes = cuentaDe(correo); // anota el id: tras la baja, el correo ya no lo encuentra
  const otro = await contextoConSesion(correo, {}, password);
  const ctx = await contextoConSesion(correo, { viewport: { width: 1440, height: 900 } }, password);
  const p = await ctx.newPage();
  await p.goto(`${base}/area-penasagra/perfil`, { waitUntil: 'networkidle' });
  await p.waitForSelector('#baja');
  const abrir = () => p.click('#baja > button');

  // Teclado: el foco entra en la contraseña, da la vuelta dentro del diálogo y Esc lo devuelve.
  await abrir();
  await p.waitForSelector('[role="dialog"] #baja-password');
  const focoInicial = await p.evaluate(() => document.activeElement?.id);
  const orden = [];
  for (let i = 0; i < 5; i++) {
    await p.keyboard.press('Tab');
    orden.push(await p.evaluate(() => document.activeElement?.id || document.activeElement?.getAttribute('aria-label') || document.activeElement?.textContent?.trim()));
  }
  await p.keyboard.press('Escape');
  await p.waitForSelector('[role="dialog"]', { state: 'detached' });
  const focoTrasEsc = await p.evaluate(() => document.activeElement?.closest('#baja') !== null && document.activeElement?.tagName);
  const esperado = ['Mostrar contraseña', 'baja-motivo', 'Cancelar', 'Darme de baja', 'baja-password'];
  if (focoInicial !== 'baja-password' || JSON.stringify(orden) !== JSON.stringify(esperado)) fallo(`US9 diálogo: foco ${focoInicial}, orden ${JSON.stringify(orden)}`);
  else if (focoTrasEsc !== 'BUTTON') fallo(`US9 Esc no devuelve el foco al botón (${focoTrasEsc})`);
  else ok('US9 diálogo: foco en la contraseña, atrapado dentro y Esc lo devuelve a «Darme de baja»');

  // axe y desbordamiento con el diálogo abierto.
  const incidencias = [];
  for (const ancho of ANCHOS) {
    await p.setViewportSize({ width: ancho, height: 900 });
    await abrir();
    await p.waitForSelector('[role="dialog"]');
    const { violations } = await new AxeBuilder({ page: p }).withTags(ETIQUETAS_AXE).analyze();
    for (const v of violations) incidencias.push(`${ancho}px: ${v.id} ${v.nodes.map((x) => x.target.join(' ')).slice(0, 3).join(' · ')}`);
    const anchoDoc = await p.evaluate(() => document.documentElement.scrollWidth);
    if (anchoDoc > ancho) incidencias.push(`${ancho}px: desborda (${anchoDoc} px)`);
    await p.keyboard.press('Escape');
    await p.waitForSelector('[role="dialog"]', { state: 'detached' });
  }
  if (incidencias.length) fallo(`US9 axe/desbordamiento con el diálogo abierto:\n  ${incidencias.join('\n  ')}`);
  else ok(`US9 axe 0 incumplimientos y sin desbordamiento con el diálogo abierto a ${ANCHOS.join('/')} px`);

  // Sin contraseña y con una incorrecta no se hace nada (escenario 3).
  await p.setViewportSize({ width: 1440, height: 900 });
  await abrir();
  await p.click('[role="dialog"] button[type="submit"]');
  await p.waitForSelector('#baja-password[aria-invalid="true"]');
  // El campo recibe el foco en el fotograma siguiente (enfocarId); se espera, con un plazo corto.
  await p.waitForFunction(() => document.activeElement?.id === 'baja-password', null, { timeout: 3000 }).catch(() => {});
  const vacia = [await textoDe(p, '#baja-password-error'), await p.evaluate(() => document.activeElement?.id)];
  await p.fill('#baja-password', 'no es mi contraseña');
  await p.click('[role="dialog"] button[type="submit"]');
  await p.waitForFunction(() => document.querySelector('#baja-password-error')?.textContent === 'La contraseña no es correcta.', null, { timeout: 10000 });
  const sigue = cuentaDe(correo);
  if (vacia.join() !== 'Escribe tu contraseña.,baja-password') fallo(`US9 sin contraseña: ${vacia}`);
  else if (!sigue || sigue.estado !== 'activa' || (await estadoApi(otro, '/api/area/yo')) !== 200) fallo(`US9 contraseña incorrecta: la cuenta cambia (${JSON.stringify(sigue)})`);
  else ok('US9 sin contraseña o con una incorrecta: error junto al campo, foco en él y la cuenta sigue igual');

  // Baja: vuelta a la web, la otra sesión deja de valer y no se puede entrar (escenario 1).
  await p.fill('#baja-password', password);
  await p.fill('#baja-motivo', 'Prueba de verificación de la US9');
  await p.click('[role="dialog"] button[type="submit"]');
  await p.waitForURL(`${base}/`, { timeout: 15000 }).catch(() => {});
  const destino = new URL(p.url()).pathname;
  await p.waitForSelector('.nav-area');
  const rotulo = await p.getAttribute('.nav-area', 'aria-label');
  const trasBaja = [await estadoApi(otro, '/api/area/yo'), await accesoCorredor(correo, password)];
  await otro.close();
  await ctx.close();
  if (destino !== '/' || rotulo !== 'Área Peñasagra') fallo(`US9 tras la baja: ${destino}, rótulo «${rotulo}»`);
  else if (trasBaja.join() !== '401,401') fallo(`US9 tras la baja, la otra sesión y el acceso dan ${trasBaja}`);
  else ok('US9 baja: vuelta a la web con «Área Peñasagra», la otra sesión deja de valer y el acceso da 401');

  // Panel: fila anonimizada, sin acciones, y la baja en la auditoría (escenario 2).
  const fila = psql(`SELECT estado, nombre, apellidos, coalesce(telefono, ''), correo, hash_password FROM cuentas WHERE id = ${antes.id}`).split('|');
  const { ctx: panel } = await contextoPanel({ viewport: { width: 1440, height: 900 } });
  const a = await panel.newPage();
  await abrirFicha(a, antes.id);
  const titulo = await textoDe(a, '.area-admin-titulo-ficha');
  const estado = await textoDe(a, '.area-admin-estado');
  const correoFicha = await textoDe(a, '.area-admin-datos div:has(dt:text-is("Correo")) dd');
  const ultima = await textoDe(a, '.area-admin-auditoria tbody tr:first-child');
  const sinBotones = (await a.locator('.area-admin-estado button').count()) === 0;
  const errores = [];
  for (const ruta of [`/cuentas/${antes.id}`, `/cuentas?estado=baja`]) {
    for (const ancho of [360, 1440]) {
      await a.setViewportSize({ width: ancho, height: 900 });
      await a.goto(`${base}/admin/area-penasagra${ruta}`, { waitUntil: 'networkidle' });
      await a.waitForSelector('.area-admin-ficha, .admin-table', { timeout: 15000 });
      const { violations } = await new AxeBuilder({ page: a }).withTags(ETIQUETAS_AXE).analyze();
      for (const v of violations) errores.push(`${ancho}px ${ruta}: ${v.id}`);
    }
  }
  await panel.close();
  const anonimizada = fila[0] === 'baja' && fila[1] === '' && fila[2] === '' && fila[3] === '' && /^baja-\d+-[0-9a-f]{16}@baja\.invalid$/.test(fila[4]) && fila[5] === '!';
  if (!anonimizada) fallo(`US9 fila en la base: ${JSON.stringify(fila)}`);
  else if (titulo !== `Cuenta n.º ${antes.id}` || !estado.includes('Dada de baja') || !sinBotones || correoFicha !== fila[4]) fallo(`US9 ficha: «${titulo}», «${estado}», botones ${!sinBotones}, correo «${correoFicha}»`);
  else if (!ultima.includes('Baja de la cuenta') || !ultima.includes('Prueba de verificación de la US9')) fallo(`US9 auditoría: «${ultima}»`);
  else if (errores.length) fallo(`US9 axe en el panel: ${errores.join(', ')}`);
  else ok('US9 panel: fila conservada y anonimizada («Cuenta n.º …», correo .invalid, sin acciones), la baja con su motivo en la auditoría y axe 0');

  // El mismo correo crea una cuenta nueva e independiente (escenario 4).
  await rellenarRegistro({ correo, nombre: 'Lucía' });
  await textoEnviado();
  const nueva = cuentaDe(correo);
  if (!nueva || nueva.id === antes.id || nueva.verificada || nueva.estado !== 'activa') fallo(`US9 alta con el mismo correo: ${JSON.stringify(nueva)}`);
  else ok('US9 el mismo correo crea una cuenta nueva, sin verificar y con otro número');
}

// ── Ejecución ───────────────────────────────────────────────────────────────────────────────

try {
  const alta = await us1();
  await us2(alta);
  await us3({ verificada: alta.correo });
  await us4({ verificada: alta.correo });
  await us5({ verificada: alta.correo, password: NUEVA });
  const tras6 = await us6({ verificada: alta.correo, password: NUEVA });
  await us7(tras6);
  await us8(tras6);
  await us9(tras6);
  if (externas.size) fallo(`Peticiones a otros orígenes: ${[...externas].join(', ')}`);
  else ok('Ninguna petición a otros orígenes (FR-029)');
} catch (e) {
  fallo(`Error inesperado: ${e.stack ?? e}`);
} finally {
  await browser.close();
  const claves = limpiar();
  const buzon = await limpiarMailpit().catch(() => false);
  const restos = psql(`SELECT count(*) FROM cuentas WHERE correo LIKE ${literal(`%-${sufijo}@example.test`)}`);
  if (restos !== '0' || !buzon) fallo(`Limpieza incompleta: ${restos} cuentas, Mailpit ${buzon ? 'limpio' : 'sin limpiar'}`);
  else ok(`Datos como estaban: cuentas, correos, auditoría, ${claves} claves de límite y mensajes de Mailpit retirados`);
}
