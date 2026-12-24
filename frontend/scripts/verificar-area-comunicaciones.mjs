// Feature 024 · Envíos masivos de correo: recorridos a través de Caddy (specs/024-comunicaciones/quickstart.md).
// Uso (desde frontend/, con el Compose de desarrollo en marcha y la migración 0022 aplicada):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-comunicaciones.mjs [url-base]
//   Con CAPTURAS=<carpeta> guarda además cada vista a 360 y 1440 px, para revisarlas a ojo.
//
// Todo es local y ficticio: trece cuentas en `example.test` y envíos que se llaman «ficticios». Los
// correos van a Mailpit. Funciona a cualquier hora: el `worker` está parado mientras dura y la cola se
// procesa en el contenedor de la API, con el mismo código y un reloj fijo dentro del horario.
//
// Comprueba los quince puntos del quickstart y, además, los estados de FR-040, dos ediciones a la vez y
// el área apagada. Mide SC-001 y SC-002. Deja como estaban los datos, los ajustes y el buzón.
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { delimiter, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ANCHOS, abrirModulos, fallo, navegador, ok } from './comun.mjs';

const base = process.argv[2] ?? 'http://localhost:8080';
const origen = new URL(base).origin;
const MAILPIT = process.env.MAILPIT_URL ?? 'http://127.0.0.1:8025';
const raiz = fileURLToPath(new URL('../..', import.meta.url));
const sufijo = Date.now().toString(36);
const PASSWORD = 'una frase de prueba larga';
const ETIQUETAS_AXE = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const ADMIN = process.env.ADMIN_USUARIO ?? '';
const CAPTURAS = process.env.CAPTURAS ?? '';
if (CAPTURAS) mkdirSync(CAPTURAS, { recursive: true });
const comienzo = Date.now();

const PANEL = '/admin/area-penasagra/comunicaciones';
const AJUSTES = '/admin/area-penasagra/ajustes';
const PAGINA_BAJA = '/area-penasagra/comunicaciones/baja';
const API_BAJA = '/api/area/comunicaciones/baja';
const API_PANEL = '/api/admin/area';
const ENVIOS = `${API_PANEL}/envios`;
const HORARIO = 'Los envíos salen de 9:00 a 21:00, hora peninsular.';
const correoDe = (n) => `${n.toLowerCase()}-${sufijo}@example.test`;
const PRUEBAS = `buzon-${sufijo}@example.test`;
const asunto = (nombre) => `${nombre} ficticio ${sufijo}`;
const literal = (texto) => `'${String(texto).replaceAll("'", "''")}'`;
const patronCorreo = literal(`%-${sufijo}@example.test`);
const personas = (n) => `${n} ${n === 1 ? 'persona' : 'personas'}`;
/** Una hora de Madrid, dentro de `n` días. */
const dentroDe = (n, hora) => `${new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Madrid' }).format(new Date(comienzo + n * 86_400_000))}T${hora}`;

// ── Docker ───────────────────────────────────────────────────────────────────────────────────

const docker = (args, env = process.env) => execFileSync('docker', args, { cwd: raiz, env, stdio: ['ignore', 'pipe', 'pipe'], maxBuffer: 1 << 26 }).toString().trim();
const psql = (sql) => docker(['compose', 'exec', '-T', 'db', 'psql', '-U', 'trail', '-At', '-v', 'ON_ERROR_STOP=1', '-c', sql]);
const lista = (sql) => psql(sql).split('\n').filter(Boolean);
const numero = (sql) => Number(psql(sql).split('\n')[0]);
const enApi = (orden, ...args) => docker(['compose', 'exec', '-T', 'api', 'python', '-c', orden, ...args]);

// Los archivos de Compose con los que se arrancó `web`: `api` se recrea con los mismos.
const archivosCompose = docker(['inspect', '--format', '{{index .Config.Labels "com.docker.compose.project.config_files"}}', docker(['compose', 'ps', '-q', 'web'])])
  .split(',')
  .join(delimiter);
let apiCambiada = false;
async function recrearApi(variables = {}) {
  apiCambiada = Object.keys(variables).length > 0;
  docker(['compose', 'up', '-d', '--no-deps', 'api'], { ...process.env, COMPOSE_FILE: archivosCompose, ...variables });
  for (let i = 0; i < 240; i++) {
    if ((await fetch(`${base}/api/ready`).catch(() => null))?.ok) return;
    await new Promise((r) => setTimeout(r, 250));
  }
  throw Error('la API no vuelve a estar disponible');
}

/**
 * Lo que hace el `worker`, a la hora que se le diga: `momento`, una hora de Madrid. `muere`, el proceso
 * se corta justo antes de entregar ese correo, sin avisar a nadie; `fallan`, direcciones que el servidor
 * rechaza; `vueltas` y `limite`, para quedarse a medias. Imprime lo que ha salido, en orden.
 */
const COLA = `
import json, os, sys, time
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy.orm import sessionmaker
from app.core.config import get_settings
from app.core.db import get_engine
from app.correo.transporte import ErrorPermanente, crear_transporte
from app.services import correo
p = json.loads(sys.argv[1])
s = get_settings().model_copy(update={'correo_max_por_minuto': 600})
inicio = datetime.fromisoformat(p['momento']).replace(tzinfo=ZoneInfo('Europe/Madrid')).astimezone(UTC)
cero = time.monotonic()
reloj = lambda: inicio + timedelta(seconds=time.monotonic() - cero)
real, salidos = crear_transporte(s), []
class Vigilado:
    activo = True
    def enviar(self, m):
        if p.get('muere') == len(salidos):
            print(json.dumps(salidos), flush=True)
            os._exit(9)
        if m.destinatario in p.get('fallan', []):
            raise ErrorPermanente('SMTPRecipientsRefused (550)')
        real.enviar(m)
        salidos.append([m.destinatario, m.asunto])
for _ in range(p.get('vueltas', 50)):
    if not correo.procesar_lote(sessionmaker(get_engine()), Vigilado(), limite=p.get('limite', 20), reloj=reloj, ajustes=s).quedan:
        break
print(json.dumps(salidos))
`;
function cola(momento, opciones = {}) {
  try {
    return JSON.parse(enApi(COLA, JSON.stringify({ momento, ...opciones })));
  } catch (e) {
    if (opciones.muere !== undefined && e.status === 9) return JSON.parse(e.stdout.toString());
    throw Error(`la cola: ${e.stderr ?? e}`);
  }
}

// ── Estado previo y limpieza ─────────────────────────────────────────────────────────────────

abrirModulos('asociacion'); // 025: al instalar nace cerrado
const TABLAS = ['cuentas', 'socios', 'anualidades', 'carnets', 'envios', 'publicaciones', 'archivos_privados', 'auditoria', 'correos', 'avisos', 'sesiones', 'sesiones_cuenta', 'tokens_cuenta', 'limites_login'];
const RECUENTO = `SELECT concat_ws(' ', ${TABLAS.map((t) => `(SELECT count(*) FROM ${t})`).join(', ')}, (SELECT valor FROM contadores WHERE nombre = 'socios'), (SELECT row_to_json(a) FROM ajustes_area a))`;
const enMailpit = async () => (await (await fetch(`${MAILPIT}/api/v1/messages?limit=1`)).json()).total;
const recuentoPrevio = psql(RECUENTO);
const buzonPrevio = await enMailpit();
const ajustesPrevios = psql('SELECT row_to_json(a) FROM ajustes_area a');
const procesoPrevio = psql("SELECT row_to_json(p) FROM procesos p WHERE nombre = 'correos'");
const clavesPrevias = new Set(lista('SELECT clave FROM limites_login'));
const [auditoriaPrevia, sesionPrevia, envioPrevio, contadorPrevio] = psql(
  "SELECT (SELECT coalesce(max(id), 0) FROM auditoria), (SELECT coalesce(max(id), 0) FROM sesiones), (SELECT coalesce(max(id), 0) FROM envios), (SELECT valor FROM contadores WHERE nombre = 'socios')",
)
  .split('|')
  .map(Number);
const sinEnvios = psql('SELECT count(*) FROM envios') === '0';
const NUESTRO_ADMIN = `(SELECT id FROM administradores WHERE usuario = ${literal(ADMIN)})`;
const workerEnMarcha = docker(['compose', 'ps', '--status', 'running', '--services']).split('\n').includes('worker');

function borrarLimites() {
  const nuevas = lista('SELECT clave FROM limites_login').filter((c) => !clavesPrevias.has(c));
  if (nuevas.length) psql(`DELETE FROM limites_login WHERE clave IN (${nuevas.map(literal).join(',')})`);
  return nuevas.length;
}

const restaurar = (tabla, clave, fila) => {
  if (!fila) return `DELETE FROM ${tabla}`;
  const columnas = Object.keys(JSON.parse(fila)).join(', ');
  return `UPDATE ${tabla} t SET (${columnas}) = (SELECT ${columnas} FROM json_populate_record(NULL::${tabla}, ${literal(fila)})) WHERE ${clave}`;
};

function limpiar() {
  psql(
    [
      'BEGIN',
      `CREATE TEMP TABLE c024 AS SELECT id FROM cuentas WHERE correo LIKE ${patronCorreo}`,
      `CREATE TEMP TABLE e024 AS SELECT id FROM envios WHERE id > ${envioPrevio} AND autor_id = ${NUESTRO_ADMIN}`,
      'CREATE TEMP TABLE s024 AS SELECT id FROM socios WHERE cuenta_id IN (SELECT id FROM c024)',
      `DELETE FROM auditoria WHERE id > ${auditoriaPrevia} AND ((actor_tipo = 'administrador' AND actor_id = ${NUESTRO_ADMIN}) OR (actor_tipo = 'cuenta' AND actor_id IN (SELECT id FROM c024)) OR (entidad = 'cuenta' AND entidad_id IN (SELECT id::text FROM c024)) OR (entidad = 'envio' AND entidad_id::int > ${envioPrevio}))`,
      `DELETE FROM correos WHERE envio_id IN (SELECT id FROM e024) OR cuenta_id IN (SELECT id FROM c024) OR destinatario LIKE ${patronCorreo}`,
      'DELETE FROM envios WHERE id IN (SELECT id FROM e024)',
      `DELETE FROM publicaciones WHERE titulo LIKE ${literal(`%${sufijo}%`)}`,
      'DELETE FROM avisos WHERE cuenta_id IN (SELECT id FROM c024)',
      'DELETE FROM carnets WHERE socio_id IN (SELECT id FROM s024)',
      'DELETE FROM anualidades WHERE socio_id IN (SELECT id FROM s024)',
      'DELETE FROM socios WHERE id IN (SELECT id FROM s024)',
      'DELETE FROM sesiones_cuenta WHERE cuenta_id IN (SELECT id FROM c024)',
      'DELETE FROM tokens_cuenta WHERE cuenta_id IN (SELECT id FROM c024)',
      'DELETE FROM cuentas WHERE id IN (SELECT id FROM c024)',
      `DELETE FROM sesiones WHERE id > ${sesionPrevia} AND administrador_id = ${NUESTRO_ADMIN}`,
      `UPDATE contadores SET valor = ${contadorPrevio} WHERE nombre = 'socios'`,
      restaurar('ajustes_area', 't.id = 1', ajustesPrevios),
      restaurar('procesos', "t.nombre = 'correos'", procesoPrevio),
      'COMMIT',
    ].join('; '),
  );
  return borrarLimites();
}

// ── Mailpit ──────────────────────────────────────────────────────────────────────────────────

const buscar = (consulta, opciones) => fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(consulta)}&limit=200`, opciones);
const limpiarMailpit = () => Promise.all([buscar(sufijo, { method: 'DELETE' }), buscar(`to:"${sufijo}"`, { method: 'DELETE' })]).catch(() => null);
/** Los mensajes de la pasada con ese asunto, con su contenido y su original. */
async function mensajes(titulo) {
  const { messages } = await (await buscar(`subject:"${sufijo}"`)).json();
  return Promise.all(
    messages
      .filter((m) => m.Subject === titulo)
      .map(async (m) => {
        const [entero, original] = await Promise.all([fetch(`${MAILPIT}/api/v1/message/${m.ID}`).then((r) => r.json()), fetch(`${MAILPIT}/api/v1/message/${m.ID}/raw`).then((r) => r.text())]);
        return { ...entero, para: [...entero.To, ...(entero.Cc ?? []), ...(entero.Bcc ?? [])].map((x) => x.Address), original };
      }),
  );
}
const enlaceDeBaja = (m) => /https?:\/\/\S+\/comunicaciones\/baja\?token=[\w.-]+/.exec(m.Text)?.[0] ?? '';

// ── Navegador ────────────────────────────────────────────────────────────────────────────────

const browser = await navegador();
const externas = new Set();
const erroresJs = [];

async function nuevoContexto(ancho = 1440) {
  const ctx = await browser.newContext({ viewport: { width: ancho, height: 900 }, timezoneId: 'Europe/Madrid' });
  ctx.on('request', (r) => {
    const u = new URL(r.url());
    if (u.origin !== origen && u.protocol !== 'data:') externas.add(u.origin);
  });
  ctx.on('page', (pg) => {
    pg.on('pageerror', (e) => erroresJs.push(e.message));
    pg.on('console', (m) => /Content Security Policy/i.test(m.text()) && erroresJs.push(m.text()));
  });
  return ctx;
}
async function contextoPanel() {
  const ctx = await nuevoContexto();
  const r = await ctx.request.post(`${base}/api/login`, { headers: { Origin: origen }, data: { username: ADMIN, password: process.env.ADMIN_PASSWORD } });
  if (r.status() !== 200) throw Error(`el panel no deja entrar (${r.status()})`);
  return ctx;
}
async function contextoArea(cuenta) {
  const ctx = await nuevoContexto();
  const r = await ctx.request.post(`${base}/api/area/sesion`, { headers: { Origin: origen }, data: { correo: cuenta.correo, password: PASSWORD } });
  if (r.status() !== 200) throw Error(`${cuenta.nombre} no puede entrar (${r.status()})`);
  return ctx;
}

async function ir(pg, ruta, selector) {
  await pg.goto(ruta.startsWith('http') ? ruta : `${base}${ruta}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector(selector, { timeout: 15000 });
  return pg;
}
const abrir = async (ctx, ruta, selector) => ir(await ctx.newPage(), ruta, selector);
const abrirFicha = (ctx, id) => abrir(ctx, `${PANEL}/${id}`, '.area-admin-estado');

const limpio = (t) => (t ?? '').replace(/\s+/g, ' ').trim();
const textoDe = async (pg, selector) => limpio(await pg.textContent(selector, { timeout: 15000 }));
const boton = (pg, nombre) => pg.locator(`button:has-text("${nombre}")`);
const accion = (pg, nombre) => pg.locator('.area-admin-estado').getByRole('button', { name: nombre, exact: true });
const enDialogo = (pg) => pg.locator('.area-dialogo-botones .button:not(.secondary)');
const aviso = (pg, texto) => pg.waitForSelector(`.area-admin-aviso-accion:has-text("${texto}")`, { timeout: 15000 });
/** El foco se mueve en el fotograma siguiente: se le da un momento, y si no llega es un fallo. */
const seCumple = (pg, condicion, dato) => pg.waitForFunction(condicion, dato, { timeout: 3000 }).then(
  () => true,
  () => false,
);
const conFoco = (pg, id) => seCumple(pg, (x) => document.activeElement?.id === x, id);
/** Con el teclado, hasta el control que empieza por ese texto. */
async function tabular(pg, texto) {
  for (let i = 0; i < 90; i++) {
    await pg.keyboard.press('Tab');
    if (await pg.evaluate((t) => (document.activeElement?.textContent ?? '').trim().startsWith(t) || document.activeElement?.id === t, texto)) return;
  }
  throw Error(`con el teclado no se llega a «${texto}»`);
}

const accesibilidad = [];
let vistas = 0;
/** 15: axe y desbordamiento de lo que se ve en ese momento, a los cuatro anchos. */
async function revisar(pg, nombre) {
  const { width } = pg.viewportSize();
  for (const ancho of ANCHOS) {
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

// ── Peticiones y siembra ─────────────────────────────────────────────────────────────────────

async function pedir(ctx, metodo, ruta, datos) {
  const galleta = ruta.startsWith('/api/admin') ? 'penasagra_csrf' : 'penasagra_socio_csrf';
  const csrf = (await ctx.cookies()).find((c) => c.name === galleta)?.value ?? '';
  const r = await ctx.request.fetch(`${base}${ruta}`, { method: metodo, headers: { Origin: origen, 'X-CSRF-Token': csrf }, data: datos });
  return { estado: r.status(), datos: await r.json().catch(() => ({})) };
}
async function exigir(ctx, metodo, ruta, datos) {
  const r = await pedir(ctx, metodo, ruta, datos);
  if (r.estado >= 300) throw Error(`${metodo} ${ruta}: ${r.estado} ${JSON.stringify(r.datos)}`);
  return r.datos;
}
const enPanel = (panel, id) => exigir(panel, 'GET', `${ENVIOS}/${id}`);
const crear = (panel, nombre, datos = {}) => exigir(panel, 'POST', ENVIOS, { asunto: asunto(nombre), cuerpo: 'Texto ficticio del envío.', ...datos });
const idDe = (pg) => Number(new URL(pg.url()).pathname.split('/').pop());
const contenidoPublico = async () => JSON.stringify((await (await fetch(`${base}/api/content`)).json()).data);

/** Con contraseña: puede entrar. Las demás se escriben en la base, que no entran. */
async function registrarAna() {
  const registrar = () =>
    fetch(`${base}/api/area/cuentas`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origen }, body: JSON.stringify({ nombre: 'Ana', apellidos: 'Prueba Peñasagra', correo: correoDe('Ana'), password: PASSWORD, acepta_condiciones: true }) });
  let r = await registrar();
  // El límite de registros por IP (10 por hora, feature 013) se libera si lo abrió esta pasada.
  if (r.status === 429 && borrarLimites()) r = await registrar();
  if (r.status !== 201) throw Error(`no se pudo crear la cuenta de Ana: ${r.status}`);
  psql(`UPDATE cuentas SET correo_verificado_en = now(), acepta_comunicaciones = true, acepta_comunicaciones_en = now() WHERE correo = ${literal(correoDe('Ana'))}`);
}

/** Nombre: [modalidad o nulo, si la cuota está al día, y lo que se aparta de una cuenta que recibe novedades]. */
const GENTE = {
  Ana: ['base', true],
  Leo: ['colaborador', true],
  Sara: ['base', true],
  Toni: ['base', true],
  Vera: ['base', true],
  Unai: ['base', true],
  Rita: ['base', true],
  Zoe: ['base', true],
  Berta: ['base', true, { acepta_comunicaciones: 'false', acepta_comunicaciones_en: 'NULL' }],
  Iris: ['base', true, { correo_verificado_en: 'NULL' }],
  Hugo: ['base', true, { estado: "'suspendida'", suspendida_en: 'now()' }],
  Nora: ['base', false],
  Olga: [null, false],
};
function sembrar() {
  const ordenes = ['BEGIN'];
  for (const [nombre, [plan, alDia, otros = {}]] of Object.entries(GENTE)) {
    const correo = literal(correoDe(nombre));
    if (nombre !== 'Ana') {
      const fila = { correo, nombre: literal(nombre), apellidos: "'Prueba Peñasagra'", hash_password: "'sin-acceso'", condiciones_version: "'verificacion'", correo_verificado_en: 'now()', acepta_comunicaciones: 'true', acepta_comunicaciones_en: 'now()', ...otros };
      ordenes.push(`INSERT INTO cuentas (${Object.keys(fila).join(', ')}) VALUES (${Object.values(fila).join(', ')})`);
    }
    if (!plan) continue;
    const [inicio, fin] = alDia ? ["now() - interval '1 month'", "now() + interval '11 months'"] : ["now() - interval '2 years'", "now() - interval '1 year'"];
    ordenes.push(
      `WITH n AS (UPDATE contadores SET valor = valor + 1 WHERE nombre = 'socios' RETURNING valor), s AS (INSERT INTO socios (cuenta_id, numero, plan_id) SELECT c.id, n.valor, p.id FROM n, cuentas c, planes_socio p WHERE c.correo = ${correo} AND p.codigo = ${literal(plan)} RETURNING id, plan_id) INSERT INTO anualidades (socio_id, plan_id, inicio, fin, origen, importe_centimos, motivo) SELECT id, plan_id, ${inicio}, ${fin}, 'cortesia', 0, 'Verificación 024' FROM s`,
    );
  }
  psql([...ordenes, 'COMMIT'].join('; '));
  return Object.fromEntries(psql(`SELECT nombre, id FROM cuentas WHERE correo LIKE ${patronCorreo}`).split('\n').map((l) => l.split('|')).map(([nombre, id]) => [nombre, { nombre, id: Number(id), correo: correoDe(nombre) }]));
}
const acepta = (cuenta) => psql(`SELECT acepta_comunicaciones FROM cuentas WHERE id = ${cuenta.id}`) === 't';

// Si en la base local ya había cuentas, los recuentos se suman a los suyos.
const COMBINACIONES = { socios: ['novedades', 'socios'], modalidad: ['novedades', 'modalidad'], antiguos: ['novedades', 'antiguos'], cuentas: ['novedades', 'cuentas'], informados: ['informacion', 'socios'] };
let planColaborador;
const previas = {};
async function contarPrevias(panel) {
  planColaborador = numero("SELECT id FROM planes_socio WHERE codigo = 'colaborador'");
  await Promise.all(
    Object.entries(COMBINACIONES).map(async ([nombre, [categoria, audiencia]]) => {
      previas[nombre] = await exigir(panel, 'GET', `${ENVIOS}/audiencia?categoria=${categoria}&audiencia=${audiencia}${audiencia === 'modalidad' ? `&plan_id=${planColaborador}` : ''}`);
    }),
  );
}
const son = (combinacion, nuestras) => nuestras + previas[combinacion].destinatarios;
const FUERA = { cuenta_no_activa: ['tiene la cuenta suspendida o dada de baja', 'tienen la cuenta suspendida o dada de baja'], sin_verificar: ['no ha confirmado su correo', 'no han confirmado su correo'], sin_consentimiento: ['no ha aceptado recibir novedades', 'no han aceptado recibir novedades'] };
function recuentoEsperado(combinacion, nuestras, motivos) {
  const n = son(combinacion, nuestras);
  const fuera = Object.keys(FUERA)
    .map((m) => [m, (motivos.includes(m) ? 1 : 0) + (previas[combinacion].excluidos.find((x) => x.motivo === m)?.cuantos ?? 0)])
    .filter(([, k]) => k);
  const frases = fuera.map(([m, k]) => `${personas(k)} ${FUERA[m][k === 1 ? 0 : 1]}.`);
  return `Ahora lo ${n === 1 ? 'recibiría' : 'recibirían'} ${personas(n)}.${frases.length ? `Quedan fuera:${frases.join('')}` : ''}`;
}

/** Pulsa «Enviar ahora» y lo confirma con ese número. */
async function enviarA(pg, n) {
  await accion(pg, 'Enviar ahora').click();
  await pg.click(`[role=dialog] button:has-text("Enviar a ${personas(n)}")`);
  await aviso(pg, 'Confirmado.');
}
const cifras = async (panel, id) => (await enPanel(panel, id)).cifras;
/** A quién le ha salido ese envío, entre las cuentas de la pasada. */
const quienes = (salidos, titulo) => salidos.filter(([a, t]) => t === titulo && a.endsWith(`-${sufijo}@example.test`)).map(([a]) => a.slice(0, a.indexOf('-')));
const iguales = (a, b) => JSON.stringify([...a].sort()) === JSON.stringify([...b].sort());

/** A la vez. Si uno falla, los demás terminan antes de limpiar. */
async function juntos(...recorridos) {
  const malo = (await Promise.allSettled(recorridos)).find((r) => r.status === 'rejected');
  if (malo) throw malo.reason;
}

// ── Recorridos ───────────────────────────────────────────────────────────────────────────────

const PRIMERO = asunto('Primer envío');
const CUERPO = 'Primer párrafo ficticio.\nEn la línea siguiente.\n\nMás datos en https://example.test/ficticia, con <b>marcas</b>.';

/** 1 y 2: un borrador, sus errores, cómo llegará y su prueba. */
async function redacta(panel) {
  const c = comprobador('1 y 2 borrador, vista previa y prueba');
  const pg = await abrir(panel, PANEL, 'a:has-text("Crear envío")');
  if (sinEnvios) {
    c.que((await textoDe(pg, '.admin-main')).includes('Todavía no hay ningún envío.'), 'vacío, no lo dice');
    await revisar(pg, 'panel: sin envíos');
  }
  await pg.click('a:has-text("Crear envío")');
  await pg.waitForSelector('#envio-asunto');
  await pg.fill('#envio-cuerpo', 'Lo escrito no se pierde');
  await boton(pg, 'Guardar borrador').click();
  c.que((await conFoco(pg, 'envio-asunto')) && (await textoDe(pg, '#envio-asunto-error')) === 'Escribe el asunto.', 'sin asunto no lo dice en su campo');
  c.que((await pg.inputValue('#envio-cuerpo')) === 'Lo escrito no se pierde', 'se pierde lo escrito');
  await revisar(pg, 'panel: envío nuevo con error');
  await pg.fill('#envio-asunto', PRIMERO);
  await pg.fill('#envio-cuerpo', '');
  await boton(pg, 'Guardar borrador').click();
  await pg.waitForURL(/comunicaciones\/\d+$/);
  await pg.waitForSelector('#envio-ver-vista');
  const id = idDe(pg);
  const estado = await textoDe(pg, '.area-admin-estado');
  c.que(estado.includes('Borrador') && estado.includes('No lo ha recibido nadie.') && estado.includes('Escribe el texto.'), `estado: ${estado}`);
  c.que((await accion(pg, 'Enviar ahora').count()) === 0 && (await accion(pg, 'Programar').count()) === 0, 'sin texto deja enviar');
  await accion(pg, 'Enviar una prueba').click();
  await aviso(pg, 'Escribe el texto y guárdalo antes de mandar una prueba.');
  await revisar(pg, 'panel: borrador sin texto');

  await pg.fill('#envio-cuerpo', CUERPO);
  await accion(pg, 'Enviar una prueba').click();
  await aviso(pg, 'Tienes cambios sin guardar');
  await boton(pg, 'Guardar los cambios').click();
  await aviso(pg, 'Cambios guardados.');
  await pg.click('#envio-ver-vista');
  await pg.waitForSelector('.area-admin-vista .area-admin-asunto');
  c.que(await conFoco(pg, 'envio-vista'), 'la vista previa no recibe el foco');
  const vista = await textoDe(pg, '.area-admin-vista');
  for (const t of [`Asunto: ${PRIMERO}`, 'Hola,', 'Primer párrafo ficticio.', 'con <b>marcas</b>.', 'aceptado recibir las novedades', 'Dejar de recibir las novedades']) c.que(vista.includes(t), `a la vista previa le falta «${t}»`);
  c.que((await pg.getAttribute('.area-admin-vista a[href^="https://example.test"]', 'href')) === 'https://example.test/ficticia', 'el enlace del texto se lleva la coma');
  await revisar(pg, 'panel: borrador con vista previa');
  await boton(pg, 'Cerrar la vista previa').click();
  c.que(await conFoco(pg, 'envio-ver-vista'), 'al cerrarla, el foco no vuelve a su botón');

  // La prueba, con el teclado: Esc cierra y devuelve el foco, y se envía con Intro.
  await accion(pg, 'Enviar una prueba').focus();
  await pg.keyboard.press('Enter');
  c.que(await conFoco(pg, 'envio-prueba'), 'el diálogo no recibe el foco');
  await revisar(pg, 'panel: enviar una prueba');
  await pg.keyboard.press('Escape');
  c.que(await seCumple(pg, () => document.activeElement?.textContent?.trim() === 'Enviar una prueba'), 'al cerrar el diálogo, el foco no vuelve');
  await pg.keyboard.press('Enter');
  await pg.keyboard.type('sin arroba');
  await pg.keyboard.press('Enter');
  await pg.waitForSelector('#envio-prueba-error');
  await pg.fill('#envio-prueba', PRUEBAS);
  await pg.keyboard.press('Enter');
  await aviso(pg, `Prueba en camino a ${PRUEBAS}.`);
  const salidos = cola(dentroDe(1, '10:00')).filter(([, t]) => t.includes(sufijo));
  c.que(JSON.stringify(salidos) === JSON.stringify([[PRUEBAS, `[Prueba] ${PRIMERO}`]]), `con un borrador y una prueba sale ${JSON.stringify(salidos)}`);
  const [prueba] = await mensajes(`[Prueba] ${PRIMERO}`);
  c.que(prueba.Text.includes('https://example.test/ficticia') && prueba.HTML.includes('&lt;b&gt;marcas&lt;/b&gt;'), 'el texto del correo no es el escrito');
  c.que(!/^List-Unsubscribe:/im.test(prueba.original), 'la prueba lleva la baja en un clic');
  const b = await abrir(await nuevoContexto(), enlaceDeBaja(prueba), 'text=Este enlace es de una prueba');
  await revisar(b, 'baja: enlace de una prueba');
  await b.context().close();
  c.fin('los errores van en su campo, no sale nada y la prueba llega solo a la dirección escrita');
  return { pg, id };
}

/** 3: a cuántos llega cada audiencia, y quién queda fuera y por qué. */
async function cuenta({ pg }) {
  const c = comprobador('3 recuento por audiencia');
  const TODOS = ['cuenta_no_activa', 'sin_verificar', 'sin_consentimiento'];
  const elegir = async (combinacion, nuestras, motivos) => {
    const [categoria, audiencia] = COMBINACIONES[combinacion];
    await pg.check(`#envio-categoria-${categoria}`);
    await pg.selectOption('#envio-audiencia', audiencia);
    if (audiencia === 'modalidad') await pg.selectOption('#envio-plan_id', String(planColaborador));
    const texto = recuentoEsperado(combinacion, nuestras, motivos);
    const bien = await seCumple(pg, (t) => document.querySelector('.area-admin-recuento')?.textContent.replace(/\s+/g, ' ').trim() === t, texto);
    c.que(bien, `${combinacion}: dice «${await textoDe(pg, '.area-admin-recuento')}» y tenía que decir «${texto}»`);
  };
  await elegir('cuentas', 10, TODOS);
  await elegir('modalidad', 1, []);
  await revisar(pg, 'panel: borrador para una modalidad');
  await elegir('antiguos', 1, []);
  await elegir('informados', 9, ['cuenta_no_activa', 'sin_verificar']);
  c.que((await pg.locator('#envio-audiencia option').count()) === 2, 'la información a los socios admite otras audiencias');
  await elegir('socios', 8, TODOS);
  const pagina = await textoDe(pg, '.admin-main');
  c.que(!Object.keys(GENTE).some((n) => pagina.includes(correoDe(n)) || pagina.includes(`${n} Prueba`)), 'el recuento nombra a alguien');
  c.fin('cinco combinaciones, con los motivos y sin nombres');
}

/** 4, 6 y 7: confirmar con el número, el corte a medias y lo que le llega a cada persona. */
async function envia(panel, { pg, id }, gente) {
  const c = comprobador('4, 6 y 7 enviar y salir con un corte a medias');
  // Lo que se ha elegido para contar no se ha guardado: sigue siendo para los socios.
  await pg.reload({ waitUntil: 'networkidle' });
  await accion(pg, 'Enviar ahora').click();
  await pg.waitForSelector(`[role=dialog] button:has-text("Enviar a ${personas(son('socios', 8))}")`);
  const dialogo = await textoDe(pg, '[role=dialog]');
  const { espera } = await exigir(panel, 'GET', `${ENVIOS}/audiencia?categoria=novedades&audiencia=socios`);
  for (const t of [PRIMERO, 'Novedades · Socios vigentes', 'Un correo enviado no se puede recoger.', espera ? HORARIO : 'Empezará a salir en unos momentos.']) c.que(dialogo.includes(t), `la confirmación no dice «${t}»`);
  await revisar(pg, 'panel: confirmar el envío');
  psql(`UPDATE cuentas SET acepta_comunicaciones = false, acepta_comunicaciones_en = now() WHERE id = ${gente.Zoe.id}`);
  await enDialogo(pg).click();
  await pg.waitForSelector(`[role=dialog] [role=alert]:has-text("El número ha cambiado: ahora lo recibirían ${personas(son('socios', 7))}.")`);
  await pg.waitForSelector(`[role=dialog] button:has-text("Enviar a ${personas(son('socios', 7))}")`);
  c.que((await enPanel(panel, id)).estado === 'borrador', 'al cambiar el número, lo envía igual');
  await revisar(pg, 'panel: el número ha cambiado');
  await enDialogo(pg).click();
  await aviso(pg, 'Confirmado.');
  await revisar(pg, 'panel: envío confirmado');

  // Otra pestaña lo sigue sin recargar: su reloj se adelanta para no esperar.
  const seg = await panel.newPage();
  await seg.clock.install();
  await ir(seg, `${PANEL}/${id}`, '.area-admin-estado');
  const antesDelCorte = quienes(cola(dentroDe(1, '10:05'), { muere: 3 }), PRIMERO);
  c.que(antesDelCorte.length === 3, `antes del corte salen ${antesDelCorte.length}`);
  await seg.clock.fastForward(61_000);
  await seg.waitForSelector('.area-admin-progreso');
  const progreso = await textoDe(seg, '.area-admin-progreso');
  c.que(/Cómo va.*Enviados ?3 ?Pendientes/.test(progreso), `progreso: ${progreso}`);
  await revisar(seg, 'panel: enviando');
  const esta = (u) => u.pathname === `${ENVIOS}/${id}`;
  await seg.route(esta, (r) => r.abort());
  await seg.clock.fastForward(61_000);
  c.que(await seCumple(seg, () => document.body.textContent.includes('No se han podido actualizar las cifras.')), 'sin conexión no lo dice');
  await seg.unroute(esta);

  // Una recuperación pedida ahora se adelanta a lo que falta.
  const r = await fetch(`${base}/api/area/password/solicitar`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origen }, body: JSON.stringify({ correo: gente.Ana.correo }) });
  c.que(r.status === 200, `pedir la contraseña responde ${r.status}`);
  const despues = cola(dentroDe(1, '10:11'));
  c.que(despues[0]?.[0] === gente.Ana.correo && despues[0][1].startsWith('Restablece tu contraseña'), `lo primero que sale es ${JSON.stringify(despues[0])}`);
  const recibido = [...antesDelCorte, ...quienes(despues, PRIMERO)];
  const ESPERADOS = ['Ana', 'Leo', 'Sara', 'Toni', 'Vera', 'Unai', 'Rita'];
  c.que(iguales(recibido, ESPERADOS.map((n) => n.toLowerCase())), `lo reciben ${recibido}`);
  await seg.clock.fastForward(61_000);
  c.que(await seCumple(seg, () => /Resultado/.test(document.querySelector('.area-admin-progreso')?.textContent) && !document.body.textContent.includes('No se han podido actualizar')), 'la página no dice que ha terminado');
  await revisar(seg, 'panel: enviado');
  await seg.close();

  const correos = await mensajes(PRIMERO);
  const deBaja = {};
  for (const n of ESPERADOS) {
    const suyos = correos.filter((m) => m.para.includes(correoDe(n)));
    c.que(suyos.length === 1, `a ${n} le llegan ${suyos.length}`);
    const [m] = suyos;
    if (!m) continue;
    deBaja[n] = m;
    c.que(m.para.length === 1 && m.Text.includes(`Hola, ${n}:`), `el de ${n} no es solo suyo`);
    c.que(!Object.keys(GENTE).some((x) => x !== n && (m.original.includes(correoDe(x)) || m.Text.includes(`Hola, ${x}`))), `el de ${n} deja ver a otra persona`);
    const cabecera = /^List-Unsubscribe: <(\S+)>\r?$/m.exec(m.original)?.[1] ?? '';
    c.que(cabecera === enlaceDeBaja(m).replace(PAGINA_BAJA, `${API_BAJA}/un-clic`) && /^List-Unsubscribe-Post: List-Unsubscribe=One-Click\r?$/m.test(m.original), `cabecera de baja: «${cabecera}»`);
    m.unClic = cabecera;
  }
  const total = son('socios', 7);
  c.que(JSON.stringify(await cifras(panel, id)) === JSON.stringify({ destinatarios: total, enviados: total, pendientes: 0, fallidos: 0, omitidos: 0 }), `cifras: ${JSON.stringify(await cifras(panel, id))}`);
  await pg.close();
  c.fin('avisa si cambia el número; uno por persona, con su nombre y su baja, sin repetir ni faltar tras el corte, y la contraseña primero');
  return deBaja;
}

/** 8: la baja sin sesión, en dos toques; y en un clic, como la hace el programa de correo. */
async function daDeBaja(ana, gente, correos) {
  const c = comprobador('8 dejar de recibir novedades');
  const ctx = await nuevoContexto(360);
  const enlace = enlaceDeBaja(correos.Ana);
  const reloj = Date.now();
  const pg = await abrir(ctx, enlace, 'button:has-text("Dejar de recibirlas")');
  const leido = Date.now() - reloj;
  c.que(acepta(gente.Ana), 'abrir el enlace ya la da de baja');
  const texto = await textoDe(pg, 'main');
  c.que(texto.includes('a***@e***.test') && !texto.includes(gente.Ana.correo), 'la dirección no sale enmascarada');
  c.que(!pg.url().includes('token'), 'el código se queda en la dirección');
  await revisar(pg, 'baja: confirmar');
  const falla = (r) => (r.request().method() === 'POST' ? r.abort() : r.continue());
  await pg.route(`**${API_BAJA}?**`, falla);
  await boton(pg, 'Dejar de recibirlas').click();
  await pg.waitForSelector('.area-error-formulario');
  c.que(acepta(gente.Ana), 'con un fallo de red dice una cosa y hace otra');
  await revisar(pg, 'baja: sin conexión');
  await pg.unroute(`**${API_BAJA}?**`, falla);
  const toque = Date.now();
  await boton(pg, 'Dejar de recibirlas').click();
  await pg.waitForSelector('text=Ya no recibirás las novedades');
  const sc002 = leido + Date.now() - toque;
  c.que(await seCumple(pg, () => document.activeElement?.textContent === 'Ya no recibirás las novedades'), 'el foco no va a lo que ha pasado');
  c.que(!acepta(gente.Ana), 'la confirma y sigue recibiéndolas');
  await revisar(pg, 'baja: hecha');
  await ir(pg, enlace, 'text=Ya no recibirás las novedades');

  // Un enlace alterado, y uno sin código.
  await ir(pg, `${enlace.slice(0, -1)}${enlace.endsWith('A') ? 'B' : 'A'}`, 'text=Este enlace no sirve');
  await revisar(pg, 'baja: enlace que no sirve');
  await ir(pg, enlaceDeBaja(correos.Leo).replace(`token=${gente.Leo.id}.`, `token=${gente.Sara.id}.`), 'text=Este enlace no sirve');
  c.que(acepta(gente.Sara) && acepta(gente.Leo), 'un enlace alterado da de baja a alguien');
  await ir(pg, PAGINA_BAJA, 'text=Este enlace no sirve');
  await pg.route(`**${API_BAJA}?**`, (r) => r.abort());
  await ir(pg, enlaceDeBaja(correos.Leo), 'button:has-text("Reintentar")');
  await revisar(pg, 'baja: error al abrirla');
  await pg.unroute(`**${API_BAJA}?**`);
  await boton(pg, 'Reintentar').click();
  await pg.waitForSelector('button:has-text("Dejar de recibirlas")');
  await ctx.close();

  // El botón del programa de correo: sin sesión, sin Origin y sin leer nada.
  const { unClic } = correos.Leo;
  const abierto = await fetch(unClic, { redirect: 'manual' });
  c.que(abierto.status === 303 && abierto.headers.get('location') === enlaceDeBaja(correos.Leo) && acepta(gente.Leo), `abrir la dirección del botón responde ${abierto.status}`);
  const pulsado = await fetch(unClic, { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: 'List-Unsubscribe=One-Click' });
  c.que(pulsado.status === 200 && !acepta(gente.Leo), `la baja en un clic responde ${pulsado.status}`);

  const perfil = await abrir(ana, '/area-penasagra/perfil', '#perfil-comunicaciones');
  c.que(!(await perfil.isChecked('#perfil-comunicaciones')), 'el perfil sigue marcado');
  await revisar(perfil, 'perfil con la casilla explicada');
  await perfil.close();
  const registros = docker(['compose', 'logs', '--no-log-prefix', '--since', new Date(comienzo).toISOString(), 'web', 'api']);
  c.que(registros.includes('/comunicaciones/baja') || registros.length > 0, 'no hay registros que mirar');
  c.que(![enlace, enlaceDeBaja(correos.Leo)].some((x) => registros.includes(x.split('token=')[1])), 'el código queda en los registros');
  c.que(sc002 < 15_000, 'SC-002 no se cumple');
  c.fin(`abrir no cambia nada y confirmar sí; en un clic, igual; y el perfil lo refleja. SC-002: ${(sc002 / 1000).toFixed(1)} s y dos toques`);
}

const SEGUNDO = asunto('Segundo envío');
const QUEDAN = ['Sara', 'Toni', 'Vera', 'Unai', 'Rita'];

/** 10 y 15: un envío entero con el teclado (SC-001), y detenerlo a medias. */
async function detiene(panel) {
  const c = comprobador('10 detener a medias, y el recorrido con el teclado');
  const total = son('socios', QUEDAN.length);
  const pg = await abrir(panel, PANEL, '.admin-table tbody tr');
  const reloj = Date.now();
  await tabular(pg, 'Crear envío');
  await pg.keyboard.press('Enter');
  await pg.waitForSelector('#envio-asunto');
  await tabular(pg, 'envio-asunto');
  await pg.keyboard.type(SEGUNDO);
  await pg.keyboard.press('Tab');
  await pg.keyboard.type('Texto ficticio escrito con el teclado.');
  await tabular(pg, 'Guardar borrador');
  await pg.keyboard.press('Enter');
  await pg.waitForSelector('#envio-ver-vista');
  await tabular(pg, 'Enviar una prueba');
  await pg.keyboard.press('Enter');
  await pg.waitForSelector('#envio-prueba');
  await pg.keyboard.type(PRUEBAS);
  await pg.keyboard.press('Enter');
  await aviso(pg, 'Prueba en camino');
  await tabular(pg, 'Enviar ahora');
  await pg.keyboard.press('Enter');
  await pg.waitForSelector(`[role=dialog] button:has-text("Enviar a ${personas(total)}")`);
  await tabular(pg, `Enviar a ${personas(total)}`);
  await pg.keyboard.press('Enter');
  await aviso(pg, 'Confirmado.');
  const sc001 = Date.now() - reloj;
  const id = idDe(pg);

  const primeros = cola(dentroDe(1, '10:20'), { limite: 2, vueltas: 2 }).filter(([, t]) => t === SEGUNDO);
  c.que(primeros.length > 0 && primeros.length < total, `a medias salen ${primeros.length}`);
  await ir(pg, `${PANEL}/${id}`, '.area-admin-progreso');
  await accion(pg, 'Detener').click();
  const dialogo = await textoDe(pg, '[role=dialog]');
  c.que(dialogo.includes('no se pueden recoger') && dialogo.includes('No se puede reanudar.'), `al detener dice: ${dialogo}`);
  await revisar(pg, 'panel: detener');
  // Uno se está entregando en ese momento: cuando acaba, la ficha lo dice sin recargar (FR-033).
  psql(`UPDATE correos SET estado = 'enviando', reclamado_hasta = now() + interval '5 minutes' WHERE id = (SELECT min(id) FROM correos WHERE envio_id = ${id} AND estado = 'pendiente')`);
  await enDialogo(pg).click();
  await aviso(pg, 'Detenido. No sale ninguno más.');
  const enCurso = await textoDe(pg, '.area-admin-progreso');
  c.que(enCurso.replace(/\s+/g, '').includes('Pendientes1'), `no cuenta el que se está entregando: ${enCurso}`);
  c.que(quienes(cola(dentroDe(1, '10:22')), SEGUNDO).length === 0, 'detenido, siguen saliendo');
  const alDia = await pg.waitForFunction(() => document.querySelector('.area-admin-progreso')?.textContent.replace(/\s+/g, '').includes('Pendientes0'), null, { timeout: 10_000 }).catch(() => null);
  c.que(alDia, 'detenido, las cifras se quedan como estaban');
  const e = await enPanel(panel, id);
  c.que(e.estado === 'detenido' && JSON.stringify(e.cifras) === JSON.stringify({ destinatarios: total, enviados: primeros.length, pendientes: 0, fallidos: 0, omitidos: total - primeros.length }), `cifras: ${JSON.stringify(e.cifras)}`);
  await ir(pg, `${PANEL}/${id}`, '.area-admin-progreso');
  c.que((await textoDe(pg, '.area-admin-progreso')).includes('al detenerse el envío.'), 'no dice por qué se quedaron sin él');
  await revisar(pg, 'panel: detenido');
  const recibidos = (await mensajes(SEGUNDO)).flatMap((m) => m.para);
  c.que(recibidos.length === primeros.length && ![correoDe('Ana'), correoDe('Leo')].some((x) => recibidos.includes(x)), `lo reciben ${recibidos}`);
  c.que(sc001 < 180_000, 'SC-001 no se cumple');
  await pg.close();
  c.fin(`no sale ninguno más y las cifras cuadran; quien se dio de baja no lo recibe. SC-001: ${(sc001 / 1000).toFixed(1)} s, sin contar lo que se tarda en escribir`);
}

/** 11: dos direcciones que el servidor rechaza, y el reintento. */
async function reintenta(panel) {
  const c = comprobador('11 fallidos y reintento');
  const titulo = asunto('Tercer envío');
  const total = son('socios', QUEDAN.length);
  const { id } = await crear(panel, 'Tercer envío');
  const pg = await abrirFicha(panel, id);
  await enviarA(pg, total);
  cola(dentroDe(1, '10:30'), { fallan: [correoDe('Sara'), correoDe('Toni')] });
  await ir(pg, `${PANEL}/${id}`, '[aria-label="Correos fallidos"] tbody tr');
  const tabla = await textoDe(pg, '[aria-label="Correos fallidos"]');
  c.que((await pg.locator('[aria-label="Correos fallidos"] tbody tr').count()) === 2 && tabla.includes('Sara') && tabla.includes('Toni'), `fallidos: ${tabla}`);
  c.que(!(await pg.content()).includes(`${sufijo}@example.test`), 'la ficha enseña una dirección');
  await revisar(pg, 'panel: con fallidos');
  await accion(pg, 'Reintentar los fallidos').click();
  c.que((await textoDe(pg, '[role=dialog]')).includes('Se volverá a enviar 2 correos'), `al reintentar dice: ${await textoDe(pg, '[role=dialog]')}`);
  await revisar(pg, 'panel: reintentar');
  await enDialogo(pg).click();
  await aviso(pg, 'Se está volviendo a enviar');
  const otraVez = quienes(cola(dentroDe(1, '10:35')), titulo);
  c.que(iguales(otraVez, ['sara', 'toni']), `al reintentar sale a ${otraVez}`);
  const recibidos = (await mensajes(titulo)).flatMap((m) => m.para);
  c.que(QUEDAN.every((n) => recibidos.filter((x) => x === correoDe(n)).length === 1), `en total lo reciben ${recibidos}`);
  c.que((await cifras(panel, id)).enviados === total, 'las cifras no cuadran');
  await pg.close();
  c.fin('se ven con su nombre y sin dirección, y solo salen esos dos');
  return id;
}

/** 5 y 9: programar, editar, cancelar, duplicar, y el horario. Lo que sale, cuando le toque a la cola. */
async function programa(panel, turno) {
  const c = comprobador('5 y 9 programar y horario');
  const titulo = asunto('Cuarto envío');
  const total = son('antiguos', 1);
  const { id } = await crear(panel, 'Cuarto envío', { audiencia: 'antiguos' });
  const pg = await abrirFicha(panel, id);
  const programar = async (cuando, revisarlo) => {
    await accion(pg, 'Programar').click();
    if (revisarlo) {
      await enDialogo(pg).click();
      await pg.waitForSelector('#envio-cuando-error');
      c.que((await textoDe(pg, '#envio-cuando-error')) === 'Elige el día y la hora.', 'sin fecha no lo dice');
      await pg.fill('#envio-cuando', dentroDe(-1, '12:00'));
      await pg.waitForSelector(`[role=dialog] button:has-text("Programar para ${personas(total)}")`);
      await enDialogo(pg).click();
      c.que(await seCumple(pg, () => document.querySelector('#envio-cuando-error')?.textContent === 'Tiene que ser posterior a este momento.'), 'deja elegir una hora pasada');
      await revisar(pg, 'panel: programar con error');
    }
    await pg.fill('#envio-cuando', cuando);
    await pg.waitForSelector('[role=dialog] p:has-text("Este empezará el")');
    const dicho = await textoDe(pg, '[role=dialog]');
    c.que(dicho.includes(HORARIO) && /Este empezará el .*, a las 9:00\./.test(dicho), `a las 23:00 dice: ${dicho}`);
    if (revisarlo) await revisar(pg, 'panel: programar fuera de horario');
    await pg.click(`[role=dialog] button:has-text("Programar para ${personas(total)}")`);
    await aviso(pg, 'Programado.');
  };
  await programar(dentroDe(1, '23:00'), true);
  c.que((await textoDe(pg, '.area-admin-estado')).includes(`${HORARIO} Este empezará el`), 'la ficha no dice cuándo saldrá');
  await revisar(pg, 'panel: programado');
  await accion(pg, 'Editar').click();
  await aviso(pg, 'Vuelve a ser un borrador.');
  c.que((await enPanel(panel, id)).programado_para === null, 'al editarlo sigue programado');
  await programar(dentroDe(1, '23:00'));
  await accion(pg, 'Cancelar el envío').click();
  await revisar(pg, 'panel: cancelar');
  await enDialogo(pg).click();
  await aviso(pg, 'Cancelado. No saldrá.');
  await revisar(pg, 'panel: cancelado');
  await accion(pg, 'Duplicar').click();
  await pg.waitForURL((u) => !u.pathname.endsWith(`/${id}`));
  await pg.waitForSelector('#envio-asunto');
  const copia = idDe(pg);
  c.que((await pg.inputValue('#envio-asunto')) === titulo && (await pg.inputValue('#envio-audiencia')) === 'antiguos' && (await enPanel(panel, copia)).estado === 'borrador', 'la copia no es igual');
  await programar(dentroDe(1, '23:00'));
  await pg.close();
  await turno;
  const [noche, madrugada, manana] = [dentroDe(1, '23:00:30'), dentroDe(2, '08:59'), dentroDe(2, '09:00')].map((m) => quienes(cola(m), titulo));
  c.que(noche.length === 0 && madrugada.length === 0, 'sale fuera del horario');
  c.que(iguales(manana, ['nora']), `a las 9:00 sale a ${manana}`);
  c.que((await enPanel(panel, id)).estado === 'cancelado', 'el cancelado cambia');
  c.fin('dice cuándo saldrá, espera a las 9:00, editarlo lo devuelve a borrador y el cancelado no sale');
}

/** 12: información a los socios, con el ajuste apagado y encendido. */
async function informa(panel, turno) {
  const c = comprobador('12 información a los socios');
  const titulo = asunto('Quinto envío');
  const { id } = await crear(panel, 'Quinto envío', { categoria: 'informacion' });
  const pg = await abrirFicha(panel, id);
  c.que((await textoDe(pg, '.area-admin-estado')).includes('La información a los socios está desactivada.') && (await accion(pg, 'Enviar ahora').count()) === 0, 'apagada, deja enviar');
  await revisar(pg, 'panel: información desactivada');
  const e = await enPanel(panel, id);
  const forzado = await pedir(panel, 'POST', `${ENVIOS}/${id}/enviar`, { version: e.version, destinatarios: son('informados', 9) });
  c.que(forzado.estado === 409, `la API responde ${forzado.estado}`);

  await ir(pg, AJUSTES, '.area-admin-informacion input[role=switch]');
  c.que(!(await pg.isChecked('.area-admin-informacion input[role=switch]')), 'nace encendida');
  await pg.check('.area-admin-informacion input[role=switch]');
  await revisar(pg, 'panel: ajustes con la información a los socios');
  await boton(pg, 'Guardar cambios').click();
  await pg.waitForSelector('.success-message');
  await ir(pg, `${PANEL}/${id}`, '.area-admin-estado');
  // Sale en cuanto haya una vuelta de la cola: hasta que no le toca, no se confirma.
  await turno;
  await enviarA(pg, son('informados', 9));
  await pg.close();
  const reciben = quienes(cola(dentroDe(2, '09:10')), titulo);
  c.que(iguales(reciben, ['ana', 'leo', 'berta', 'zoe', ...QUEDAN.map((n) => n.toLowerCase())]), `lo reciben ${reciben}`);
  const m = (await mensajes(titulo)).find((x) => x.para.includes(correoDe('Berta')));
  c.que(m?.Text.includes('porque tu cuota está vigente') && !/^List-Unsubscribe/im.test(m.original), 'dice que es una novedad, o lleva su cabecera de baja');
  c.fin('apagada no se envía; encendida, llega también a quien no quiere novedades');
}

/** 13: una publicación enlazada, y retirada antes de la hora. */
async function enlaza(panel, turno) {
  const c = comprobador('13 publicación enlazada');
  const PUBLICACION = asunto('Boletín');
  const p = await exigir(panel, 'POST', `${API_PANEL}/publicaciones`, { tipo: 'boletin', titulo: PUBLICACION, cuerpo: 'Texto reservado de la publicación.', ejercicio: new Date(comienzo).getFullYear(), audiencia: 'socios' });
  const publicada = await exigir(panel, 'POST', `${API_PANEL}/publicaciones/${p.id}/publicar`, { version: p.version, confirma_audiencia: false });
  const { id } = await crear(panel, 'Sexto envío');
  const pg = await abrirFicha(panel, id);
  await pg.waitForSelector(`#envio-publicacion_id option[value="${p.id}"]`, { state: 'attached' });
  await pg.selectOption('#envio-publicacion_id', String(p.id));
  await pg.selectOption('#envio-audiencia', 'cuentas');
  c.que((await textoDe(pg, '#envio-publicacion_id-error')).startsWith('Es solo para socios'), 'deja enlazar algo reservado a quien no lo abriría');
  await revisar(pg, 'panel: publicación solo para socios');
  await pg.selectOption('#envio-audiencia', 'socios');
  await boton(pg, 'Guardar los cambios').click();
  await aviso(pg, 'Cambios guardados.');
  await pg.click('#envio-ver-vista');
  await pg.waitForSelector(`.area-admin-vista a:has-text("${PUBLICACION}")`);
  c.que((await pg.getAttribute(`.area-admin-vista a:has-text("${PUBLICACION}")`, 'href')).endsWith(`/area-penasagra/asociacion/${p.id}`) && !(await textoDe(pg, '.area-admin-vista')).includes('Texto reservado'), 'la vista previa no lleva solo el título y el enlace');
  await accion(pg, 'Enviar una prueba').click();
  await pg.fill('#envio-prueba', PRUEBAS);
  await boton(pg, 'Enviar la prueba').click();
  await aviso(pg, 'Prueba en camino');
  let e = await enPanel(panel, id);
  e = await exigir(panel, 'POST', `${ENVIOS}/${id}/programar`, { version: e.version, destinatarios: son('socios', QUEDAN.length), cuando: dentroDe(2, '09:15') });
  await exigir(panel, 'POST', `${API_PANEL}/publicaciones/${p.id}/retirar`, { version: publicada.version, motivo: 'Motivo ficticio' });
  await turno;
  const salidos = cola(dentroDe(2, '09:20'));
  c.que(quienes(salidos, asunto('Sexto envío')).length === 0, 'sale con la publicación retirada');
  const [prueba] = await mensajes(`[Prueba] ${asunto('Sexto envío')}`);
  c.que(prueba?.Text.includes(PUBLICACION) && prueba.Text.includes(`/area-penasagra/asociacion/${p.id}`) && !prueba.Text.includes('Texto reservado'), 'el correo no lleva solo el título y el enlace');
  await ir(pg, `${PANEL}/${id}`, '.area-admin-alerta-bloque');
  c.que((await textoDe(pg, '.admin-main')).includes('No se ha enviado: la publicación que enlazaba ya no está disponible.') && (await enPanel(panel, id)).estado === 'borrador', 'no vuelve a borrador diciendo por qué');
  await revisar(pg, 'panel: devuelto a borrador');
  await pg.close();
  c.fin('solo su título y su enlace; si se retira, no sale y vuelve a borrador');
}

/** La lista con sus filtros, borrar y la auditoría. */
async function listado(panel) {
  const c = comprobador('lista, borrar y auditoría');
  const { id } = await crear(panel, 'Envío para borrar');
  const pg = await abrirFicha(panel, id);
  await accion(pg, 'Borrar').click();
  await revisar(pg, 'panel: borrar');
  await enDialogo(pg).click();
  await pg.waitForURL(`**${PANEL}`);
  await pg.waitForSelector('.admin-table tbody tr');
  c.que((await pedir(panel, 'GET', `${ENVIOS}/${id}`)).estado === 404, 'sigue existiendo');
  await revisar(pg, 'panel: comunicaciones');
  await pg.fill('input[type=search]', sufijo);
  await pg.selectOption('select[aria-label="Estado"]', 'enviado');
  await pg.waitForURL(/estado=enviado/);
  await pg.waitForFunction(() => [...document.querySelectorAll('.admin-table tbody tr')].every((f) => f.textContent.includes('Terminó el')));
  const fila = limpio(await pg.locator('.admin-table tbody tr', { hasText: PRIMERO }).textContent());
  c.que(fila.includes(`${son('socios', 7)} de ${son('socios', 7)}`), `la fila dice: ${fila}`);
  await pg.reload({ waitUntil: 'networkidle' });
  c.que((await pg.inputValue('select[aria-label="Estado"]')) === 'enviado' && (await pg.inputValue('input[type=search]')) === sufijo, 'los filtros no quedan en la dirección');
  await pg.selectOption('select[aria-label="Tipo"]', 'informacion');
  await pg.waitForFunction(() => document.querySelectorAll('.admin-table tbody tr').length === 1);
  await pg.selectOption('select[aria-label="Estado"]', 'enviando');
  await pg.waitForSelector('text=No hay envíos que coincidan.');
  await ir(pg, '/admin/area-penasagra/auditoria', '.admin-table');
  const auditoria = await textoDe(pg, '.admin-main');
  for (const t of ['Envío creado', 'Envío confirmado', 'Envío devuelto a borrador', 'Borrador de envío borrado']) c.que(auditoria.includes(t), `la auditoría no dice «${t}»`);
  c.que(!auditoria.includes(PRUEBAS) && !auditoria.includes('Texto ficticio'), 'la auditoría lleva una dirección o un texto');
  await ir(pg, `${PANEL}/999999999`, 'text=Este envío no existe.');
  await pg.close();
  c.fin('los filtros quedan en la dirección, y la auditoría no lleva direcciones ni textos');
}

/** FR-040: carga, error con Reintentar, sesión caducada y dos ediciones a la vez. */
async function errores(panel) {
  const c = comprobador('estados de error y de sesión');
  const { id } = await crear(panel, 'Envío con errores');
  const cortar = async (pg, patron, selector, abrirlo) => {
    await pg.route(patron, (r) => r.abort());
    await abrirlo();
    await pg.waitForSelector(selector);
    await pg.unroute(patron);
    await pg.click(selector);
  };
  await Promise.all([
    (async () => {
      const pg = await panel.newPage();
      const deLista = (u) => u.pathname === ENVIOS && u.search !== '';
      const reintentar = 'button:has-text("Reintentar")';
      await cortar(pg, deLista, reintentar, async () => {
        await ir(pg, PANEL, reintentar);
        await revisar(pg, 'panel: lista con error');
      });
      await pg.waitForSelector('.admin-table tbody tr');
      await cortar(pg, (u) => u.pathname === `${ENVIOS}/${id}`, reintentar, () => ir(pg, `${PANEL}/${id}`, reintentar));
      await pg.waitForSelector('.area-admin-estado');
      await cortar(pg, (u) => u.pathname === `${API_PANEL}/planes`, reintentar, () => ir(pg, `${PANEL}/nueva`, reintentar));
      await pg.waitForSelector('#envio-asunto');
      await pg.waitForSelector('.area-admin-recuento strong');
      const volver = 'button:has-text("Volver a contar")';
      await cortar(pg, (u) => u.pathname === `${ENVIOS}/audiencia`, volver, async () => {
        await pg.selectOption('#envio-audiencia', 'cuentas');
        await pg.waitForSelector(volver);
        await revisar(pg, 'panel: recuento con error');
      });
      await pg.waitForSelector('.area-admin-recuento strong');
      await ir(pg, `${PANEL}/${id}`, '#envio-ver-vista');
      await cortar(pg, (u) => u.pathname === `${ENVIOS}/${id}/vista-previa`, reintentar, () => pg.click('#envio-ver-vista'));
      await pg.waitForSelector('.area-admin-vista .area-admin-asunto');
      // P44: si no caben todos antes de las 21:00, se dice antes de confirmar.
      const deRecuento = (u) => u.pathname === `${ENVIOS}/audiencia`;
      await pg.route(deRecuento, async (r) => {
        const real = await (await r.fetch()).json();
        await r.fulfill({ json: { ...real, sigue_en: '2027-06-18T07:00:00.000Z' } });
      });
      await accion(pg, 'Enviar ahora').click();
      await pg.waitForSelector('[role=dialog] p:has-text("No dará tiempo a que salgan todos antes de las 21:00")');
      await revisar(pg, 'panel: no caben todos ese día');
      await pg.unroute(deRecuento);
      await boton(pg, 'Volver').last().click();
      await pg.route(deLista, async (r) => {
        await new Promise((t) => setTimeout(t, 600));
        await r.continue();
      });
      await pg.goto(`${base}${PANEL}`);
      await pg.waitForSelector('text=Cargando envíos…');
      await pg.waitForSelector('.admin-table tbody tr');
      await pg.unroute(deLista);
      await pg.route(deLista, (r) => r.fulfill({ status: 401, json: { error: 'Sesión no válida.' } }));
      await ir(pg, PANEL, 'input[type=password]');
      await pg.close();
    })(),
    (async () => {
      const [uno, dos] = await Promise.all([abrirFicha(panel, id), abrirFicha(panel, id)]);
      await uno.fill('#envio-cuerpo', 'Lo escrito con la sesión caducada');
      // La vista previa está al lado del formulario: no puede llevárselo por delante.
      const previa = (u) => u.pathname === `${ENVIOS}/${id}/vista-previa`;
      await uno.route(previa, (r) => r.fulfill({ status: 401, json: { error: 'Sesión no válida.' } }));
      await uno.click('#envio-ver-vista');
      await uno.waitForSelector('.area-admin-vista .error-message:has-text("Tu sesión ha caducado.")');
      c.que((await uno.inputValue('#envio-cuerpo')) === 'Lo escrito con la sesión caducada', 'la vista previa borra lo escrito');
      await revisar(uno, 'panel: sesión caducada en la vista previa');
      await uno.unroute(previa);
      await boton(uno, 'Reintentar').click();
      await uno.waitForSelector('.area-admin-vista .area-admin-asunto');
      const esta = (u) => u.pathname === `${ENVIOS}/${id}`;
      await uno.route(esta, (r) => (r.request().method() === 'PATCH' ? r.fulfill({ status: 401, json: { error: 'Sesión no válida.' } }) : r.continue()));
      await boton(uno, 'Guardar los cambios').click();
      await uno.waitForSelector('#envio-volver-a-entrar');
      c.que((await uno.inputValue('#envio-cuerpo')) === 'Lo escrito con la sesión caducada', 'la sesión caducada borra lo escrito');
      await revisar(uno, 'panel: sesión caducada al escribir');
      await uno.unroute(esta);
      // Mientras se guarda no se puede escribir algo que luego desaparecería.
      await uno.route(esta, async (r) => {
        if (r.request().method() === 'PATCH') await new Promise((t) => setTimeout(t, 800));
        await r.continue();
      });
      await boton(uno, 'Guardar los cambios').click();
      await uno.waitForSelector('button:has-text("Guardando…")');
      await uno.focus('#envio-cuerpo');
      await uno.keyboard.type('Tarde');
      c.que((await uno.inputValue('#envio-cuerpo')) === 'Lo escrito con la sesión caducada', 'mientras guarda admite cambios que se perderán');
      await aviso(uno, 'Cambios guardados.');
      await uno.unroute(esta);
      await dos.fill('#envio-cuerpo', 'La segunda edición');
      await boton(dos, 'Guardar los cambios').click();
      await dos.waitForSelector('.area-admin-formulario .error-message');
      c.que((await dos.inputValue('#envio-cuerpo')) === 'La segunda edición' && (await enPanel(panel, id)).cuerpo === 'Lo escrito con la sesión caducada', 'la segunda edición pisa la primera, o se pierde');
      await revisar(dos, 'panel: conflicto');
      await dos.locator('.area-admin-formulario').getByRole('button', { name: 'Recargar' }).click();
      c.que(await seCumple(dos, () => document.querySelector('#envio-cuerpo')?.value === 'Lo escrito con la sesión caducada'), 'al recargar no llega lo guardado');
      await Promise.all([uno.close(), dos.close()]);
    })(),
  ]);
  c.fin('el reintento en cada sitio, lo escrito que no se pierde y la segunda edición que no pisa la primera');
}

/** 14: ni la web pública ni el resumen del área notan los envíos. */
async function publico(panel, antes) {
  const c = comprobador('14 la web pública y el resumen');
  c.que((await contenidoPublico()) === antes, '/api/content cambia');
  const { correos } = await exigir(panel, 'GET', `${API_PANEL}/resumen`);
  const [pendientes, fallidos, masivos] = psql("SELECT count(*) FILTER (WHERE envio_id IS NULL AND estado IN ('pendiente', 'enviando')), count(*) FILTER (WHERE envio_id IS NULL AND estado = 'fallido'), count(*) FILTER (WHERE envio_id IS NOT NULL AND estado = 'pendiente') FROM correos").split('|').map(Number);
  c.que(masivos > 0, 'no hay ninguno de un envío por salir con el que compararlo');
  c.que(correos.pendientes === pendientes && correos.fallidos === fallidos, `el resumen dice ${JSON.stringify(correos)} y sin los envíos hay ${pendientes} y ${fallidos}`);
  const sinSesion = await Promise.all([ENVIOS, `${ENVIOS}/audiencia?categoria=novedades&audiencia=socios`].map(async (r) => (await fetch(base + r)).status));
  c.que(sinSesion.join() === '401,401', `sin sesión, el panel responde ${sinSesion}`);
  c.fin('/api/content idéntico, y el resumen no cuenta los correos de un envío a medias');
}

/** Con el área apagada no existe nada de esto ni sale ningún envío. */
async function apagada(id, correos) {
  const c = comprobador('área apagada');
  await recrearApi({ AREA_ACTIVA: 'no' });
  const panel = await contextoPanel();
  for (const ruta of [ENVIOS, `${ENVIOS}/${id}`, `${ENVIOS}/audiencia?categoria=novedades&audiencia=socios`]) c.que((await pedir(panel, 'GET', ruta)).estado === 404, `${ruta} no da 404`);
  await panel.close();
  const { pathname, search } = new URL(correos.Sara.unClic);
  c.que((await fetch(base + pathname + search, { method: 'POST' })).status === 404, 'la baja no da 404');
  c.que(quienes(cola(dentroDe(2, '09:40')), asunto('Séptimo envío')).length === 0, 'con el área apagada sale un envío');
  await recrearApi();
  c.fin('404 en el panel y en la baja, y el envío a medias espera');
}

// ── Pasada ───────────────────────────────────────────────────────────────────────────────────

try {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) throw Error('faltan ADMIN_USUARIO y ADMIN_PASSWORD');
  docker(['compose', 'stop', 'worker']);
  const publicoAntes = await contenidoPublico();
  const panel = await contextoPanel();
  await contarPrevias(panel);
  await registrarAna();
  const gente = sembrar();
  const ana = await contextoArea(gente.Ana);
  const primero = await redacta(panel);
  await cuenta(primero);
  const correos = await envia(panel, primero, gente);
  await daDeBaja(ana, gente, correos);
  // Lo que se hace en el panel, a la vez. La cola es una sola y su reloj solo avanza: cada recorrido
  // espera a que termine el anterior para hacer que salga lo suyo.
  const inmediatos = detiene(panel).then(() => reintenta(panel));
  const programados = programa(panel, inmediatos);
  const informados = informa(panel, programados);
  await juntos(inmediatos, programados, informados, enlaza(panel, informados), errores(panel));
  // Uno a medias, para el resumen y para el área apagada.
  const septimo = await crear(panel, 'Séptimo envío');
  await exigir(panel, 'POST', `${ENVIOS}/${septimo.id}/enviar`, { version: septimo.version, destinatarios: son('socios', QUEDAN.length) });
  cola(dentroDe(2, '09:30'), { limite: 1, vueltas: 1 });
  await juntos(listado(panel), publico(panel, publicoAntes));
  await apagada(septimo.id, correos);
  if (accesibilidad.length) fallo(`15 accesibilidad y desbordamiento:\n  ${[...new Set(accesibilidad)].join('\n  ')}`);
  else ok(`15 axe 0 y sin desbordamiento en ${vistas} vistas`);
  if (externas.size) fallo(`peticiones a otros orígenes: ${[...externas].join(', ')}`);
  if (erroresJs.length) fallo(`errores de JavaScript: ${erroresJs.join(' | ')}`);
} catch (e) {
  fallo(`recorrido interrumpido: ${e.stack ?? e}`);
} finally {
  try {
    if (apiCambiada) await recrearApi();
    limpiar();
    await browser.close();
    await limpiarMailpit();
    const recuento = psql(RECUENTO);
    const buzon = await enMailpit();
    if (recuento !== recuentoPrevio) fallo(`limpieza: queda «${recuento}» y había «${recuentoPrevio}»`);
    else if (buzon !== buzonPrevio) fallo(`limpieza: en el buzón quedan ${buzon} mensajes y había ${buzonPrevio}`);
    else ok('datos como estaban: cuentas, envíos, correos, publicaciones, ajustes, auditoría, sesiones, límites y buzón');
  } catch (e) {
    fallo(`limpieza: ${e.message}`);
  } finally {
    // Con la cola ya limpia: no puede salir nada de esta pasada.
    if (workerEnMarcha) docker(['compose', 'start', 'worker']);
  }
  console.log(`Tiempo: ${Math.round((Date.now() - comienzo) / 1000)} s.`);
}
