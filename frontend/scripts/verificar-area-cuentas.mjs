// Feature 013 · Área Peñasagra: recorridos de las cuentas de corredor a través de Caddy (US1–US10).
// Uso: node scripts/verificar-area-cuentas.mjs [url-base]
//   Necesita el Compose de desarrollo en marcha (compose.dev.yaml): `AREA_ACTIVA=si`, el `worker`
//   y Mailpit con su buzón en 127.0.0.1:8025 (MAILPIT_URL para otro).
//   Deja los datos como estaban: borra las cuentas de esta pasada (direcciones
//   `*-<sufijo>@example.test`), sus correos y su auditoría, las claves nuevas de `limites_login` y
//   sus mensajes de Mailpit.
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { fallo, navegador, ok } from './comun.mjs';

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
const contexto = await browser.newContext();
const page = await contexto.newPage();
const externas = new Set();
contexto.on('request', (r) => {
  const u = new URL(r.url());
  if (u.origin !== origen && !u.protocol.startsWith('data')) externas.add(u.origin);
});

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
  const enfocado = await page.evaluate(() => document.activeElement?.id);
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
  if (!verificacion?.HTML?.includes('Lucía') || !verificacion?.Text?.includes('Hola, Lucía:')) fallo('US1 el correo no saluda por el nombre');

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
  return { correo };
}

// ── Ejecución ───────────────────────────────────────────────────────────────────────────────

try {
  await us1();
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
