#!/usr/bin/env node
/**
 * Feature 013 · US10 — El correo sale una sola vez y se recupera tras un reinicio (T099, SC-006).
 *
 * Detrás de Compose con `compose.dev.yaml` (Mailpit y el área encendida):
 *  1. `worker` parado → alta → el correo espera en la cola y no llega nada; `worker` en marcha →
 *     un solo mensaje y `procesos` con el último éxito (escenario 1).
 *  2. Servidor de correo sin responder → reintento con espera de 1 min; al volver, el correo sale
 *     una sola vez (escenario 2). La caída se simula con `pause` de Mailpit: no tiene volumen y
 *     `stop` vaciaría el buzón entero. Para el `worker` el efecto es el mismo (error temporal).
 *     Las esperas crecientes siguientes las cubre `test_correo.py`.
 *  3. La cola no conserva datos (enlaces) de los correos ya cerrados (escenario 3, FR-042).
 *  4. `correo-prueba`, en la cola y con `--ya`, llega al buzón una sola vez (escenario 4, FR-044).
 *
 * Deja los datos como estaban: cuentas, correos, auditoría, claves de límite y mensajes de Mailpit;
 * el `worker` y Mailpit vuelven a quedar en marcha aunque algo falle a mitad.
 *
 * Uso (desde frontend/, con Compose en marcha): node scripts/verificar-area-worker.mjs [url]
 */
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { fallo, ok } from './comun.mjs';

const base = process.argv.slice(2).find((a) => !a.startsWith('--')) ?? 'http://localhost:8080';
const origen = new URL(base).origin;
const MAILPIT = process.env.MAILPIT ?? 'http://127.0.0.1:8025';
const raiz = fileURLToPath(new URL('../..', import.meta.url));
const sufijo = `w${Date.now().toString(36)}`;
const correoDe = (nombre) => `${nombre}-${sufijo}@example.test`;
const ASUNTO_PRUEBA = 'Correo de prueba del Trail Peñasagra';

// ── Compose, base de datos y Mailpit ────────────────────────────────────────────────────────

function dc(...args) {
  return execFileSync('docker', ['compose', '-f', 'compose.yaml', '-f', 'compose.dev.yaml', ...args], {
    cwd: raiz,
    stdio: ['ignore', 'pipe', 'pipe'],
  })
    .toString()
    .trim();
}

const psql = (sql) => dc('exec', '-T', 'db', 'psql', '-U', 'trail', '-At', '-v', 'ON_ERROR_STOP=1', '-c', sql);
const literal = (texto) => `'${String(texto).replaceAll("'", "''")}'`;
const espera = (ms) => new Promise((r) => setTimeout(r, ms));

/** Repite `condicion` hasta que devuelva algo verdadero o pasen `segundos`; devuelve ese valor o null. */
async function hasta(condicion, segundos, pausa = 1000) {
  const limite = Date.now() + segundos * 1000;
  while (Date.now() < limite) {
    const valor = await condicion();
    if (valor) return valor;
    await espera(pausa);
  }
  return null;
}

async function mensajesPara(destinatario) {
  const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:"${destinatario}"`)}&limit=50`);
  if (!r.ok) throw Error(`Mailpit respondió ${r.status}`);
  const { messages } = await r.json();
  return messages.filter((m) => m.To.some((t) => t.Address === destinatario));
}

/** Filas de la cola para un destinatario: estado, intentos, datos, error y segundos hasta el reintento. */
function filasCorreo(destinatario) {
  const texto = psql(
    `SELECT estado, intentos, datos::text, coalesce(ultimo_error, ''), extract(epoch FROM disponible_en - now())::int FROM correos WHERE destinatario = ${literal(destinatario)} ORDER BY id`,
  );
  return texto
    ? texto.split('\n').map((l) => {
        const [estado, intentos, datos, error, faltan] = l.split('|');
        return { estado, intentos: Number(intentos), datos, error, faltan: Number(faltan) };
      })
    : [];
}

async function registrar(correo) {
  const r = await fetch(`${base}/api/area/cuentas`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Origin: origen },
    body: JSON.stringify({ nombre: 'Lucía', apellidos: 'Prueba del worker', correo, password: 'una frase de prueba larga', acepta_condiciones: true }),
  });
  if (r.status !== 201) throw Error(`el alta respondió ${r.status}`);
}

const clavesPrevias = new Set(psql('SELECT clave FROM limites_login').split('\n').filter(Boolean));

async function limpiar() {
  const patron = literal(`%-${sufijo}@example.test`);
  const ids = psql(`SELECT id FROM cuentas WHERE correo LIKE ${patron}`).split('\n').filter(Boolean).join(',') || 'NULL';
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
  const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(sufijo)}`, { method: 'DELETE' });
  const quedan = psql(`SELECT (SELECT count(*) FROM cuentas WHERE correo LIKE ${patron}) + (SELECT count(*) FROM correos WHERE destinatario LIKE ${patron})`);
  const { messages_count: buzon } = await (await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(sufijo)}`)).json();
  return { claves: nuevas.length, mailpit: r.ok, quedan: Number(quedan) + buzon };
}

// ── Escenario 1 · worker parado y arrancado ──────────────────────────────────────────────────

async function parado() {
  const ana = correoDe('ana');
  const t0 = psql('SELECT now()');
  dc('stop', 'worker');
  await registrar(ana);
  await espera(7000); // más que el intervalo del worker (5 s): con él parado, nadie lo envía
  const enCola = filasCorreo(ana);
  const antes = (await mensajesPara(ana)).length;
  dc('start', 'worker');
  const llega = await hasta(async () => (await mensajesPara(ana)).length > 0, 60);
  await espera(12000); // dos vueltas más del worker: el correo no se repite
  const despues = (await mensajesPara(ana)).length;
  const [fila] = filasCorreo(ana);
  const proceso = psql(`SELECT ultimo_exito_en > ${literal(t0)}::timestamptz, detalle->>'ultimo_envio_en' IS NOT NULL FROM procesos WHERE nombre = 'correos'`);
  if (enCola.length !== 1 || enCola[0].estado !== 'pendiente' || enCola[0].intentos !== 0 || antes !== 0) fallo(`US10 worker parado: cola ${JSON.stringify(enCola)}, ${antes} en Mailpit`);
  else if (!llega || despues !== 1) fallo(`US10 worker arrancado: ${despues} mensajes (se esperaba 1)`);
  else if (fila.estado !== 'enviado' || fila.datos !== '{}') fallo(`US10 fila tras el envío: ${JSON.stringify(fila)}`);
  else if (proceso !== 't|t') fallo(`US10 procesos sin el último éxito (${proceso})`);
  else ok('US10 worker parado: el correo espera en la cola; al arrancarlo sale una sola vez y «procesos» registra el último éxito');
}

// ── Escenario 2 · servidor de correo sin responder ──────────────────────────────────────────

async function caida() {
  const bea = correoDe('bea');
  let reintento = null;
  dc('pause', 'mailpit');
  try {
    await registrar(bea);
    // El transporte espera el saludo SMTP hasta 20 s y el worker reprograma el correo.
    reintento = await hasta(() => {
      const [f] = filasCorreo(bea);
      return f && f.estado === 'pendiente' && f.intentos === 1 && f.error.startsWith('Error temporal') ? f : null;
    }, 60);
  } finally {
    dc('unpause', 'mailpit');
  }
  const errorProceso = psql("SELECT coalesce(ultimo_error, '') FROM procesos WHERE nombre = 'correos'");
  const llega = await hasta(async () => (await mensajesPara(bea)).length > 0, 120, 2000);
  await espera(7000);
  const n = (await mensajesPara(bea)).length;
  const [fila] = filasCorreo(bea);
  if (!reintento) fallo(`US10 caída del servidor: sin reintento programado (${JSON.stringify(filasCorreo(bea))})`);
  else if (reintento.faltan < 30 || reintento.faltan > 60) fallo(`US10 espera del primer reintento: ${reintento.faltan} s (se esperaba 1 min)`);
  else if (errorProceso.includes('@')) fallo(`US10 «procesos» guarda una dirección: «${errorProceso}»`);
  else if (!llega || n !== 1) fallo(`US10 al volver el servidor: ${n} mensajes (se esperaba 1)`);
  else if (fila.estado !== 'enviado' || fila.intentos !== 2 || fila.datos !== '{}') fallo(`US10 fila tras el reintento: ${JSON.stringify(fila)}`);
  else ok(`US10 servidor sin responder: «${reintento.error}», reintento a ${reintento.faltan} s; al volver sale una sola vez (2 intentos)`);
}

// ── Escenario 4 · correo de prueba ───────────────────────────────────────────────────────────

async function prueba() {
  const enCola = correoDe('prueba');
  const ya = correoDe('prueba-ya');
  const salidaCola = dc('run', '--rm', '-T', 'api', 'python', '-m', 'app.cli', 'correo-prueba', enCola);
  const salidaYa = dc('run', '--rm', '-T', 'api', 'python', '-m', 'app.cli', 'correo-prueba', ya, '--ya');
  const llegan = await hasta(async () => (await mensajesPara(enCola)).length && (await mensajesPara(ya)).length, 60);
  await espera(7000);
  const mensajes = [...(await mensajesPara(enCola)), ...(await mensajesPara(ya))];
  const asuntos = mensajes.map((m) => m.Subject);
  const finalYa = salidaYa.split('\n').at(-1);
  if (!salidaCola.includes('el servicio worker lo enviará') || !['Correo de prueba enviado.', 'El servicio worker lo está enviando.'].includes(finalYa)) fallo(`US10 salida de correo-prueba: «${salidaCola}» / «${salidaYa}»`);
  else if (`${salidaCola}${salidaYa}`.includes('@')) fallo('US10 la salida de correo-prueba repite la dirección');
  else if (!llegan || asuntos.length !== 2 || asuntos.some((a) => a !== ASUNTO_PRUEBA)) fallo(`US10 correo de prueba en Mailpit: ${JSON.stringify(asuntos)}`);
  else ok(`US10 correo-prueba: en la cola lo envía el worker y con --ya sale al momento («${finalYa}»); uno de cada en el buzón`);
}

// ── Escenario 3 · la cola no conserva enlaces ────────────────────────────────────────────────

function sinDatos() {
  const patron = literal(`%-${sufijo}@example.test`);
  const propias = psql(`SELECT count(*), count(*) FILTER (WHERE estado = 'enviado' AND datos = '{}'::jsonb) FROM correos WHERE destinatario LIKE ${patron}`);
  const cerradasConDatos = psql("SELECT count(*) FROM correos WHERE estado IN ('enviado', 'fallido', 'cancelado') AND datos <> '{}'::jsonb");
  if (propias !== '4|4') fallo(`US10 correos de esta pasada: ${propias} (total|enviados sin datos)`);
  else if (cerradasConDatos !== '0') fallo(`US10 ${cerradasConDatos} correos cerrados conservan sus datos`);
  else ok('US10 la cola no conserva datos ni enlaces de ningún correo enviado, fallido o cancelado');
}

// ── Ejecución ───────────────────────────────────────────────────────────────────────────────

if ((await fetch(`${base}/api/area/sesion`)).status !== 200) {
  fallo('el área no está encendida (AREA_ACTIVA=si y compose.dev.yaml)');
  process.exit(1);
}
await fetch(`${MAILPIT}/api/v1/messages?limit=1`).catch(() => {
  fallo(`Mailpit no responde en ${MAILPIT}`);
  process.exit(1);
});
try {
  await parado();
  await caida();
  await prueba();
  sinDatos();
} catch (e) {
  fallo(`US10 se interrumpió: ${e.message}`);
} finally {
  // Pase lo que pase, el worker y Mailpit vuelven a quedar en marcha.
  try {
    dc('unpause', 'mailpit');
  } catch {
    /* ya estaba en marcha */
  }
  dc('start', 'worker');
  const { claves, mailpit, quedan } = await limpiar();
  if (!mailpit || quedan) fallo(`Limpieza incompleta: ${quedan} restos, Mailpit ${mailpit ? 'limpio' : 'sin limpiar'}`);
  else ok(`Datos como estaban: cuentas, correos, auditoría, ${claves} claves de límite y mensajes de Mailpit retirados; worker y Mailpit en marcha`);
}
