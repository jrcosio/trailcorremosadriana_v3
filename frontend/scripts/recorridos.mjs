// Feature 025 · US1: lo común de los cinco recorridos completos (research R18).
//
// Cada `verificar-recorrido-*.mjs` cuenta una historia entera como la viviría una persona: entra, rellena y
// pulsa en la pantalla. La base solo se toca para el punto de partida (cuentas que ya existían, una prueba
// con su clasificación), para adelantar el calendario y para comprobar lo que ha quedado.
//
// Todo es ficticio y lleva un sufijo propio. Al terminar, también si falla, se retira, y se compara el
// contenido de TODAS las tablas y los archivos con los de antes (SC-001): por eso van de uno en uno, sin
// otro verificador a la vez.
import { execFile, execFileSync, spawn } from 'node:child_process';
import { existsSync, statSync } from 'node:fs';
import { delimiter, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { abrirModulos, fallo, limpiezaDeSubidas, navegador, ok } from './comun.mjs';

export const base = process.argv.slice(2).find((a) => !a.startsWith('--')) ?? 'http://localhost:8080';
export const origen = new URL(base).origin;
export const MAILPIT = process.env.MAILPIT_URL ?? 'http://127.0.0.1:8025';
export const raiz = fileURLToPath(new URL('../..', import.meta.url));
export const sufijo = Date.now().toString(36);
export const PASSWORD = 'una frase de prueba larga';
export const APELLIDOS = 'Prueba Peñasagra';
export const ADMIN = process.env.ADMIN_USUARIO ?? '';
export const AREA = '/area-penasagra';
export const PANEL = '/admin/area-penasagra';
/** Una imagen de verdad, de 40 × 40. */
export const FOTO = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAACgAAAAoCAIAAAADnC86AAAAMUlEQVR42u3NQQkAAAgEsGtkFQvYv4YlBD+D/ZeafhGxWCwWi8VisVgsFovFYrH4zgJKYF9M0BWvqQAAAABJRU5ErkJggg==', 'base64');

export const correoDe = (n) => `${n.toLowerCase()}-${sufijo}@example.test`;
export const literal = (texto) => `'${String(texto).replaceAll("'", "''")}'`;
const patronCorreo = literal(`%-${sufijo}@example.test`);
const patronTexto = literal(`%${sufijo}%`);

// ── Docker ───────────────────────────────────────────────────────────────────────────────────

export const docker = (args, env = process.env) => execFileSync('docker', args, { cwd: raiz, env, stdio: ['ignore', 'pipe', 'pipe'], maxBuffer: 1 << 26 }).toString().trim();
export const psql = (sql) => docker(['compose', 'exec', '-T', 'db', 'psql', '-U', 'trail', '-At', '-v', 'ON_ERROR_STOP=1', '-c', sql]);
export const lista = (sql) => psql(sql).split('\n').filter(Boolean);
export const numero = (sql) => Number(psql(sql).split('\n')[0]);
export const enApi = (orden, ...args) => docker(['compose', 'exec', '-T', 'api', 'python', '-c', orden, ...args]);
/** Una orden con datos por la entrada. */
export const dockerCon = (args, entrada) =>
  new Promise((bien, mal) => {
    const hijo = execFile('docker', args, { cwd: raiz, encoding: 'utf8' }, (error, salida, errores) => (error ? mal(Error(errores || error.message)) : bien(salida)));
    hijo.stdin.end(entrada);
  });

export async function hasta(condicion, segundos = 30) {
  const limite = Date.now() + segundos * 1000;
  do {
    if (await condicion()) return true;
    await new Promise((r) => setTimeout(r, 300));
  } while (Date.now() < limite);
  return false;
}

// ── Estado previo y limpieza ─────────────────────────────────────────────────────────────────

// `procesos` lo mueve el `worker` cada minuto, haya o no un recorrido.
const SIN_MIRAR = ['procesos'];
const DISCO = "import pathlib; r = pathlib.Path('/data/media'); print(*sorted(str(p.relative_to(r)) for p in r.rglob('*') if p.is_file()), sep='\\n')";
/** Se vuelve a escribir lo que un recorrido cambia sin ser suyo: importes de los planes y límites. */
const CON_VUELTA = { planes_socio: 'id', limites_login: 'clave', contadores: 'nombre' };

function foto() {
  const tablas = lista(`SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename NOT IN (${SIN_MIRAR.map(literal)}) ORDER BY 1`);
  const consulta = tablas.map((t) => `SELECT ${literal(t)} || '|' || count(*) || '|' || coalesce(md5(string_agg(x::text, E'\\n' ORDER BY x::text)), '-') FROM ${t} x`).join(' UNION ALL ');
  return new Map(lista(consulta).map((l) => [l.split('|')[0], l]));
}

function anotarPrevio() {
  const [auditoria, sesiones, archivos, eventos] = psql(`SELECT ${['auditoria', 'sesiones', 'archivos_privados', 'eventos_stripe'].map((t) => `(SELECT coalesce(max(id), 0) FROM ${t})`).join(', ')}`).split('|').map(Number);
  const filas = Object.fromEntries(Object.keys(CON_VUELTA).map((t) => [t, psql(`SELECT coalesce(json_agg(x), '[]') FROM ${t} x`)]));
  const acceso = psql(`SELECT coalesce(ultimo_acceso_en::text, ''), actualizado_en FROM administradores WHERE usuario = ${literal(ADMIN)}`).split('|');
  return { auditoria, sesiones, archivos, eventos, filas, acceso, tablas: foto(), disco: enApi(DISCO), ediciones: new Set(lista('SELECT anio FROM ediciones')), procesos: new Set(lista('SELECT nombre FROM procesos')) };
}

/** Deja esas filas como estaban: quita las nuevas y reescribe solo las que han cambiado. */
function devolver(tabla, clave, filas) {
  const columnas = lista(`SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = ${literal(tabla)} AND column_name <> ${literal(clave)}`);
  const previas = `json_populate_recordset(NULL::${tabla}, ${literal(filas)}::json)`;
  return [
    `DELETE FROM ${tabla} WHERE ${clave} NOT IN (SELECT ${clave} FROM ${previas})`,
    `UPDATE ${tabla} t SET ${columnas.map((c) => `${c} = p.${c}`).join(', ')} FROM ${previas} p WHERE p.${clave} = t.${clave} AND p::text <> t::text`,
  ];
}

function limpiar(previo) {
  const NUESTRO_ADMIN = `(SELECT id FROM administradores WHERE usuario = ${literal(ADMIN)})`;
  const de = (t) => `(SELECT id FROM ${t})`;
  const ARCHIVOS = `id > ${previo.archivos} AND (subido_por_admin = ${NUESTRO_ADMIN} OR subido_por_cuenta IN ${de('r_cuentas')})`;
  const objetos = lista(`WITH r_cuentas AS (SELECT id FROM cuentas WHERE correo LIKE ${patronCorreo}) SELECT clave FROM archivos_privados WHERE ${ARCHIVOS}`);
  const nuestras = (t, donde) => `CREATE TEMP TABLE r_${t} AS SELECT id FROM ${t} WHERE ${donde}`;
  psql(
    [
      'BEGIN',
      nuestras('cuentas', `correo LIKE ${patronCorreo}`),
      nuestras('socios', `cuenta_id IN ${de('r_cuentas')}`),
      nuestras('pagos', `cuenta_id IN ${de('r_cuentas')}`),
      nuestras('suscripciones', `cuenta_id IN ${de('r_cuentas')}`),
      nuestras('campanas', `titulo LIKE ${patronTexto}`),
      nuestras('quedadas', `titulo LIKE ${patronTexto}`),
      nuestras('publicaciones', `titulo LIKE ${patronTexto}`),
      nuestras('solicitudes_vinculo', `cuenta_id IN ${de('r_cuentas')}`),
      nuestras('carreras', `slug LIKE ${patronTexto}`),
      nuestras('carreras_edicion', `carrera_id IN ${de('r_carreras')}`),
      nuestras('clasificaciones', `carrera_edicion_id IN ${de('r_carreras_edicion')}`),
      nuestras('entidades', `tipo = 'colaborador' AND nombre LIKE ${patronTexto}`),
      nuestras('fichas_colaborador', `entidad_id IN ${de('r_entidades')}`),
      // Lo que ha hecho nuestra cuenta del panel, nuestras cuentas o el sistema sobre ellas.
      `DELETE FROM auditoria WHERE id > ${previo.auditoria} AND ((actor_tipo = 'administrador' AND actor_id = ${NUESTRO_ADMIN}) OR (actor_tipo = 'cuenta' AND actor_id IN ${de('r_cuentas')}) OR (entidad, entidad_id) IN (SELECT 'cuenta', id::text FROM r_cuentas UNION SELECT 'socio', id::text FROM r_socios UNION SELECT 'pago', id::text FROM r_pagos UNION SELECT 'pedido', id::text FROM pedidos WHERE cuenta_id IN ${de('r_cuentas')} UNION SELECT 'solicitud_vinculo', id::text FROM r_solicitudes_vinculo UNION SELECT 'clasificacion', id::text FROM r_clasificaciones))`,
      `DELETE FROM incidencias_pago WHERE cuenta_id IN ${de('r_cuentas')} OR pago_id IN ${de('r_pagos')}`,
      `DELETE FROM eventos_stripe WHERE pago_id IN ${de('r_pagos')} OR (pago_id IS NULL AND id > ${previo.eventos})`,
      `DELETE FROM pedidos WHERE cuenta_id IN ${de('r_cuentas')}`,
      `DELETE FROM articulos WHERE campana_id IN ${de('r_campanas')}`,
      `DELETE FROM campanas WHERE id IN ${de('r_campanas')}`,
      `DELETE FROM inscripciones_quedada WHERE quedada_id IN ${de('r_quedadas')}`,
      `DELETE FROM quedadas WHERE id IN ${de('r_quedadas')}`,
      `DELETE FROM rutas WHERE titulo LIKE ${patronTexto}`,
      `DELETE FROM designaciones_organizador WHERE cuenta_id IN ${de('r_cuentas')}`,
      `DELETE FROM publicaciones WHERE id IN ${de('r_publicaciones')}`,
      `DELETE FROM archivos_privados WHERE ${ARCHIVOS}`,
      `DELETE FROM vinculos_resultado WHERE cuenta_id IN ${de('r_cuentas')}`,
      `DELETE FROM aclaraciones_vinculo WHERE solicitud_id IN ${de('r_solicitudes_vinculo')}`,
      `DELETE FROM solicitudes_vinculo WHERE id IN ${de('r_solicitudes_vinculo')}`,
      `DELETE FROM importaciones_csv WHERE sesion_id > ${previo.sesiones}`,
      `DELETE FROM resultados WHERE clasificacion_id IN ${de('r_clasificaciones')}`,
      `DELETE FROM clasificaciones WHERE id IN ${de('r_clasificaciones')}`,
      `DELETE FROM carreras_edicion WHERE id IN ${de('r_carreras_edicion')}`,
      `DELETE FROM carreras WHERE id IN ${de('r_carreras')}`,
      ...[...edicionesNuestras].filter((a) => !previo.ediciones.has(String(a))).map((a) => `DELETE FROM ediciones WHERE anio = ${a}`),
      `DELETE FROM ventajas WHERE ficha_id IN ${de('r_fichas_colaborador')}`,
      `DELETE FROM fichas_colaborador WHERE id IN ${de('r_fichas_colaborador')}`,
      `DELETE FROM entidades WHERE id IN ${de('r_entidades')}`,
      `DELETE FROM avisos WHERE cuenta_id IN ${de('r_cuentas')}`,
      `DELETE FROM carnets WHERE socio_id IN ${de('r_socios')}`,
      `DELETE FROM anualidades WHERE socio_id IN ${de('r_socios')}`,
      `DELETE FROM pagos WHERE id IN ${de('r_pagos')}`,
      `DELETE FROM aceptaciones_renovacion WHERE cuenta_id IN ${de('r_cuentas')}`,
      `DELETE FROM suscripciones WHERE id IN ${de('r_suscripciones')}`,
      `DELETE FROM socios WHERE id IN ${de('r_socios')}`,
      `DELETE FROM correos WHERE cuenta_id IN ${de('r_cuentas')} OR destinatario LIKE ${patronCorreo}`,
      `DELETE FROM envios WHERE asunto LIKE ${patronTexto}`,
      `DELETE FROM sesiones_cuenta WHERE cuenta_id IN ${de('r_cuentas')}`,
      `DELETE FROM tokens_cuenta WHERE cuenta_id IN ${de('r_cuentas')}`,
      `DELETE FROM cuentas WHERE id IN ${de('r_cuentas')}`,
      `DELETE FROM sesiones WHERE id > ${previo.sesiones} AND administrador_id = ${NUESTRO_ADMIN}`,
      // Entrar en el panel anota la hora en la cuenta con la que se comprueba.
      `UPDATE administradores SET ultimo_acceso_en = ${previo.acceso[0] ? literal(previo.acceso[0]) : 'NULL'}, actualizado_en = ${literal(previo.acceso[1])} WHERE usuario = ${literal(ADMIN)}`,
      ...Object.entries(CON_VUELTA).flatMap(([t, clave]) => devolver(t, clave, previo.filas[t])),
      'COMMIT',
    ].join('; '),
  );
  // Solo los que ha subido esta pasada, por su clave.
  if (objetos.length) enApi('import sys; from app.core.config import get_settings; from app.storage import crear_almacenamiento; a = crear_almacenamiento(get_settings()); [a.borrar(c) for c in sys.argv[1:]]', ...objetos);
}

const edicionesNuestras = new Set();
/** El punto de partida del Pasaporte: una prueba en esas ediciones, sin inventar nada de las reales. */
export function sembrarPrueba(slug, nombre, anios) {
  anios.forEach((a) => edicionesNuestras.add(a));
  psql(
    [
      `INSERT INTO ediciones (anio) VALUES ${anios.map((a) => `(${a})`)} ON CONFLICT DO NOTHING`,
      `INSERT INTO carreras (slug, nombre) VALUES (${literal(slug)}, ${literal(nombre)})`,
      `INSERT INTO carreras_edicion (carrera_id, edicion_id, km, desnivel, precio, imagen) SELECT c.id, e.id, 27, 1700, '0 €', '/reused/logos/logo1.webp' FROM carreras c, ediciones e WHERE c.slug = ${literal(slug)} AND e.anio IN (${anios})`,
    ].join('; '),
  );
}

// ── Correo ───────────────────────────────────────────────────────────────────────────────────

/** El correo con ese asunto para esa dirección, cuando lo entrega el `worker`; nulo si no llega. */
export async function esperarCorreo(destinatario, asunto, segundos = 60) {
  let mensaje = null;
  await hasta(async () => {
    const r = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:"${destinatario}"`)}&limit=50`);
    const { messages } = await r.json();
    const uno = messages.find((m) => m.Subject.includes(asunto) && m.To.some((t) => t.Address === destinatario));
    if (uno) mensaje = await (await fetch(`${MAILPIT}/api/v1/message/${uno.ID}`)).json();
    return Boolean(uno);
  }, segundos);
  return mensaje;
}
const limpiarMailpit = () => fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(sufijo)}`, { method: 'DELETE' }).catch(() => null);

// ── Navegador ────────────────────────────────────────────────────────────────────────────────

let browser;
const externas = new Set();
const erroresJs = [];
const retiradas = [];
const STRIPE = /^https:\/\/([a-z0-9-]+\.)*(stripe\.com|stripe\.network|stripecdn\.com|hcaptcha\.com|link\.com|link\.co)$/;

export async function nuevoContexto(ancho = 1440) {
  const ctx = await browser.newContext({ viewport: { width: ancho, height: ancho < 700 ? 740 : 900 }, acceptDownloads: true });
  ctx.setDefaultTimeout(15000);
  ctx.on('request', (r) => {
    // Lo que pide la página de Stripe, o un marco que ella abre (Google Pay), es asunto suyo; lo que cuenta es lo
    // que piden las nuestras.
    const a = new URL(r.url());
    if (a.origin === origen || ['data:', 'blob:'].includes(a.protocol) || (r.isNavigationRequest() && STRIPE.test(a.origin))) return;
    const marcos = [];
    try {
      for (let m = r.frame(); m; m = m.parentFrame()) marcos.push(m.url());
    } catch {
      // Marco que ya no existe: se cuenta como nuestro.
    }
    if (!marcos.some((u) => URL.canParse(u) && STRIPE.test(new URL(u).origin))) externas.add(`${a.origin} (desde ${marcos.at(-1) ?? 'un marco cerrado'})`);
  });
  ctx.on('page', (pg) => pg.on('pageerror', (e) => pg.url().startsWith(origen) && erroresJs.push(e.message)));
  return ctx;
}

export async function ir(pg, ruta, selector) {
  await pg.goto(`${base}${ruta}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector(selector, { timeout: 15000 });
  return pg;
}
export const abrir = async (ctx, ruta, selector) => ir(await ctx.newPage(), ruta, selector);
export const limpio = (t) => (t ?? '').replace(/\s+/g, ' ').trim();
export const textoDe = async (pg, selector) => limpio(await pg.textContent(selector, { timeout: 15000 }));
export const boton = (pg, nombre) => pg.locator(`button:has-text("${nombre}")`);
export const idDe = (pg) => Number(new URL(pg.url()).pathname.split('/').pop());
export const estadoDe = async (ctx, ruta) => (await ctx.request.get(`${base}${ruta}`)).status();

export function comprobador(nombre) {
  const mal = [];
  return {
    que: (condicion, detalle) => condicion || mal.push(detalle),
    fin: (mensaje) => (mal.length ? fallo(`${nombre}:\n  ${mal.join('\n  ')}`) : ok(`${nombre}: ${mensaje}`)),
  };
}

// ── Personas ─────────────────────────────────────────────────────────────────────────────────

/** Una cuenta que ya existía, confirmada. El registro por pantalla es el recorrido 1. */
export async function crearCuenta(nombre) {
  const correo = correoDe(nombre);
  const r = await fetch(`${base}/api/area/cuentas`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origen }, body: JSON.stringify({ nombre, apellidos: APELLIDOS, correo, password: PASSWORD, acepta_condiciones: true }) });
  if (r.status !== 201) throw Error(`no se pudo crear ${correo}: ${r.status} (en local, los registros por hora se desbloquean borrando limites_login)`);
  return { id: numero(`UPDATE cuentas SET correo_verificado_en = now() WHERE correo = ${literal(correo)} RETURNING id`), correo, nombre };
}

/** Rellena la página de acceso que se esté viendo. */
export async function escribirAcceso(pg, cuenta) {
  await pg.fill('main input[type="email"]', cuenta.correo);
  await pg.fill('main input[autocomplete="current-password"]', PASSWORD);
  await pg.locator('main form button[type="submit"]').click();
}

/** Entra en el área por su página de acceso. */
export async function entrar(cuenta, ancho) {
  const ctx = await nuevoContexto(ancho);
  const pg = await abrir(ctx, `${AREA}/acceso`, 'main input[type="email"]');
  await escribirAcceso(pg, cuenta);
  await pg.waitForURL(`${base}${AREA}`);
  await pg.close();
  return ctx;
}

async function escribirPanel(pg) {
  await pg.fill('input[name="username"]', ADMIN);
  await pg.fill('input[name="password"]', process.env.ADMIN_PASSWORD);
  await pg.click('.login-content button[type="submit"]');
}

/** Entra en el panel por su página de acceso. */
export async function entrarEnPanel() {
  const ctx = await nuevoContexto();
  const pg = await abrir(ctx, '/admin', 'input[name="username"]');
  await escribirPanel(pg);
  await pg.waitForSelector('.admin-sidebar');
  await pg.close();
  retiradas.push(limpiezaDeSubidas(ctx));
  return ctx;
}

/** Una escritura con la sesión de ese navegador, para preparar el punto de partida. */
export async function exigir(ctx, ruta, cuerpo) {
  const galleta = ruta.startsWith('/api/admin') ? 'penasagra_csrf' : 'penasagra_socio_csrf';
  const csrf = (await ctx.cookies()).find((c) => c.name === galleta)?.value ?? '';
  const r = await ctx.request.post(`${base}${ruta}`, { headers: { Origin: origen, 'X-CSRF-Token': csrf }, ...cuerpo });
  if (!r.ok()) throw Error(`${ruta}: ${r.status()} ${(await r.text()).slice(0, 300)}`);
  return r.json();
}

/** Una cuota de cortesía, como la registra la asociación en la ficha de la cuenta. */
export const hacerSocio = (panel, cuenta) =>
  exigir(panel, `/api/admin/area/cuentas/${cuenta.id}/anualidades`, { data: { plan: 'base', origen: 'cortesia', importe_centimos: 0, motivo: 'Recorrido 025', inicio_previsto: null } });

// ── Los estados de cada pantalla (US1.7, FR-002) ─────────────────────────────────────────────

const AVISO_403 = 'Permiso retirado durante la prueba.';
/** La misma respuesta, sin ningún elemento. */
const vaciar = (v) => (Array.isArray(v) ? [] : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, k === 'total' ? 0 : vaciar(x)])) : v);

/**
 * Lleva cada pantalla a sus estados interceptando lo que pide, con la sesión real:
 *   - `lista`: selector que solo se ve con los datos cargados;
 *   - `vacio`: lo que dice sin ningún elemento (con la misma respuesta, vaciada);
 *   - `inexistente`: [ruta, texto] de una ficha que no existe.
 * Con sesión caducada, el área lleva al acceso con vuelta a la misma pantalla, y el panel pide entrar.
 */
export async function estados(ctx, pantallas) {
  const c = comprobador('estados de cada pantalla');
  let vistos = 0;
  await Promise.all(
    pantallas.map(async ({ ruta, lista: conDatos, vacio, inexistente }) => {
      const pg = await ctx.newPage();
      const enPanel = ruta.startsWith('/admin');
      const pide = (u) => (enPanel ? u.pathname.startsWith('/api/admin/area/') : u.pathname.startsWith('/api/area/') && u.pathname !== '/api/area/sesion');
      const responder = async (como) => {
        await pg.unrouteAll({ behavior: 'ignoreErrors' });
        await pg.route(pide, (r) => (r.request().method() === 'GET' ? como(r) : r.continue()));
      };
      const con = (status, error) => (r) => r.fulfill({ status, json: { error } });
      const se = async (que, selector) => {
        vistos += 1;
        const visto = await pg.locator(selector).first().waitFor({ state: 'visible', timeout: 15000 }).then(
          () => true,
          () => false,
        );
        c.que(visto, `${ruta} · ${que}: no se ve ${selector}`);
        return visto;
      };
      const cargar = () => pg.goto(`${base}${ruta}`, { waitUntil: 'load' });

      let soltar;
      const espera = new Promise((r) => (soltar = r));
      await responder(async (r) => {
        await espera;
        await r.continue().catch(() => null);
      });
      await cargar();
      await se('carga', 'main [aria-busy="true"], main .area-admin-cargando, main [role="status"]:has-text("Cargando")');
      soltar();
      await se('con datos', conDatos);

      await responder(con(503, 'Fallo simulado del servidor.'));
      await cargar();
      if (await se('error', 'main button:has-text("Reintentar")')) {
        c.que(await pg.locator('main [role="alert"]').first().isVisible(), `${ruta} · error: no se anuncia`);
        await pg.unrouteAll({ behavior: 'ignoreErrors' });
        const reintentar = boton(pg, 'Reintentar');
        for (let i = 0; i < 6 && (await reintentar.count()); i++) {
          await reintentar.first().click().catch(() => null);
          await pg.waitForLoadState('networkidle');
        }
        await se('reintento', conDatos);
      }

      await responder(con(401, 'Tu sesión ha caducado.'));
      await cargar();
      if (enPanel) await se('sesión caducada', 'input[name="password"]');
      else if (await se('sesión caducada', `main a[href^="${AREA}/acceso"]`)) {
        const destino = new URL(await pg.locator(`main a[href^="${AREA}/acceso"]`).first().getAttribute('href'), base).searchParams.get('destino') ?? AREA;
        c.que(destino === ruta, `${ruta} · sesión caducada: vuelve a ${destino}`);
      }

      await responder(con(403, AVISO_403));
      await cargar();
      if (await se('acceso denegado', 'main [role="alert"]')) c.que(!(await pg.locator(conDatos).count()), `${ruta} · acceso denegado: sigue enseñando los datos`);

      if (vacio) {
        await responder(async (r) => {
          const respuesta = await r.fetch();
          await r.fulfill({ response: respuesta, json: vaciar(await respuesta.json()) });
        });
        await cargar();
        await se('vacío', `main :text("${vacio}")`);
      }
      if (inexistente) {
        await pg.unrouteAll({ behavior: 'ignoreErrors' });
        await pg.goto(`${base}${inexistente[0]}`, { waitUntil: 'load' });
        await se('no existe', `main :text("${inexistente[1]}")`);
      }
      await pg.close();
    }),
  );
  c.fin(`${pantallas.length} pantallas y ${vistos} situaciones: vacío, carga, error con «Reintentar», sesión caducada y acceso denegado`);
}

/** La sesión caduca de verdad con la pantalla abierta: se vuelve a entrar y a la misma pantalla. */
export async function caduca(ctx, cuenta, ruta, conDatos) {
  const c = comprobador('la sesión caduca a mitad');
  const pg = await abrir(ctx, ruta, conDatos);
  psql(`DELETE FROM sesiones_cuenta WHERE cuenta_id = ${cuenta.id}`);
  await pg.reload({ waitUntil: 'networkidle' });
  const salida = pg.locator(`main a[href*="/acceso?destino="]`).first();
  await salida.waitFor();
  c.que((await textoDe(pg, 'main')).includes('sesión ha caducado'), 'no explica que ha caducado');
  await salida.click();
  await pg.waitForSelector('main input[type="email"]');
  await escribirAcceso(pg, cuenta);
  await pg.waitForURL(`${base}${ruta}`);
  await pg.waitForSelector(conDatos);
  await pg.close();
  c.fin('lo dice, se vuelve a entrar y se sigue en la misma pantalla');
}

// ── Stripe en modo de pruebas ────────────────────────────────────────────────────────────────

const ARCHIVO_STRIPE = '.env.stripe-pruebas';
const EVENTOS = 'checkout.session.completed,checkout.session.expired';
const VARIABLES = ['PAGOS_ACTIVOS', 'STRIPE_SECRET_KEY', 'STRIPE_WEBHOOK_SECRET'];
const ocultar = (texto) => String(texto).replace(/whsec_\w+/g, 'whsec_[oculto]').replace(/\b(sk|rk)_(test|live)_\w+/g, '[oculto]');
export const PAGINA_STRIPE = /^https:\/\/checkout\.stripe\.com\//;
let escucha = null;
let apiCambiada = false;

async function levantarApi(entorno = []) {
  // Con los mismos archivos de Compose con los que se arrancó `web`.
  const archivos = docker(['inspect', '--format', '{{index .Config.Labels "com.docker.compose.project.config_files"}}', docker(['compose', 'ps', '-q', 'web'])]);
  const env = { ...process.env, COMPOSE_FILE: archivos.split(',').join(delimiter) };
  for (const v of VARIABLES) delete env[v];
  docker(['compose', ...entorno, 'up', '-d', '--no-deps', 'api'], env);
  if (!(await hasta(async () => (await fetch(`${base}/api/ready`).catch(() => null))?.ok, 90))) throw Error('la API no vuelve a estar disponible');
}

/**
 * `api` con las claves de pruebas del propietario y los avisos de Stripe. El archivo no se lee: Compose lo
 * pasa a `api`, y es la API quien dice en qué modo está. Si no es el de pruebas no se sigue: nunca un cargo real.
 */
export async function conStripe() {
  const ruta = join(raiz, ARCHIVO_STRIPE);
  if (!existsSync(ruta)) throw Error(`falta ${ARCHIVO_STRIPE} en la raíz del repositorio: este recorrido paga con Stripe en modo de pruebas (docs/socios/COBROS_REALES.md)`);
  if ((statSync(ruta).mode & 0o777) !== 0o600) throw Error(`${ARCHIVO_STRIPE} debe tener permisos 600`);
  execFileSync('git', ['check-ignore', '-q', ARCHIVO_STRIPE], { cwd: raiz });
  apiCambiada = true;
  await levantarApi([...(existsSync(join(raiz, '.env')) ? ['--env-file', '.env'] : []), '--env-file', ARCHIVO_STRIPE]);
  const modo = enApi('from app.core.config import get_settings as g; print(g().estado_pagos)');
  if (modo !== 'activos_pruebas') throw Error(`la API no está en modo de pruebas («${modo}»): no se sigue`);
  escucha = spawn('stripe', ['listen', '--latest', '--events', EVENTOS, '--forward-to', `${base}/api/stripe/webhook`], { stdio: ['ignore', 'pipe', 'pipe'] });
  await new Promise((listo, rechazar) => {
    const limite = setTimeout(() => rechazar(Error('stripe listen no está listo en 60 s')), 60000);
    const leer = (trozo) => {
      if (!String(trozo).includes('Ready!')) return;
      clearTimeout(limite);
      listo();
    };
    escucha.stdout.on('data', leer);
    escucha.stderr.on('data', leer);
    escucha.once('error', rechazar);
    escucha.once('exit', (codigo) => rechazar(Error(`stripe listen terminó (${codigo})`)));
  });
  await new Promise((r) => setTimeout(r, 2000));
}

/** El precio de pruebas con ese apodo, consultado con Stripe CLI. */
export function precioDePruebas(apodo) {
  let salida;
  try {
    salida = execFileSync('stripe', ['prices', 'list', '--active=true', '--type=one_time', '--currency=eur', '--limit=100'], { stdio: ['ignore', 'pipe', 'pipe'] }).toString();
  } catch (e) {
    throw Error(`stripe prices list: ${ocultar(e.stderr ?? e.message).slice(0, 300)}`);
  }
  const precio = JSON.parse(salida.slice(salida.indexOf('{'))).data.find((p) => p.nickname === apodo && !p.livemode);
  if (!precio) throw Error(`falta en el modo de pruebas de Stripe el precio «${apodo}»`);
  return precio;
}

/** Paga en la página de Stripe con la tarjeta de pruebas 4242 y espera a volver a la web. */
export async function pagarConTarjeta(pg, cuenta) {
  let marco = null;
  await hasta(async () => {
    for (const f of pg.frames()) if (await f.$('#payment-numberInput').catch(() => null)) marco = f;
    return marco;
  }, 60);
  if (!marco) throw Error('no aparece el formulario de la tarjeta en la página de Stripe');
  const escribir = async (selector, texto) => {
    await marco.click(selector);
    await marco.locator(selector).pressSequentially(texto, { delay: 15 });
  };
  await escribir('#linkAuthentication-emailInput', cuenta.correo);
  await escribir('#payment-numberInput', '4242424242424242');
  await escribir('#payment-expiryInput', '1234');
  await escribir('#payment-cvcInput', '123');
  await escribir('#payment-nameInput', `${cuenta.nombre} Prueba`);
  if (await marco.$('#payment-countryInput')) await marco.selectOption('#payment-countryInput', 'ES');
  await Promise.all([pg.waitForURL((u) => u.href.startsWith(`${origen}${AREA}/pagos/resultado`), { timeout: 120000 }), marco.click('[data-testid="payment-form-submit-button"]')]);
}

// ── Pasada ───────────────────────────────────────────────────────────────────────────────────

/** Ejecuta un recorrido con esos módulos abiertos y deja la base y los archivos como estaban. */
export async function recorrer(titulo, { modulos = [] }, pasos) {
  const comienzo = Date.now();
  console.log(titulo);
  if (!ADMIN || !process.env.ADMIN_PASSWORD) {
    fallo('faltan ADMIN_USUARIO y ADMIN_PASSWORD');
    return;
  }
  abrirModulos('registro', 'cuota', 'ventajas', ...modulos);
  const previo = anotarPrevio();
  try {
    browser = await navegador();
    await pasos();
    if (externas.size) fallo(`nuestras páginas piden algo a otros orígenes: ${[...externas].join(', ')}`);
    if (erroresJs.length) fallo(`errores de JavaScript: ${[...new Set(erroresJs)].join(' | ')}`);
  } catch (e) {
    fallo(`recorrido interrumpido: ${ocultar(e.stack ?? e)}`);
  } finally {
    escucha?.kill('SIGTERM');
    try {
      await browser?.close();
      if (apiCambiada) await levantarApi();
      limpiar(previo);
      for (const retirar of retiradas) await retirar();
      await limpiarMailpit();
      const ahora = foto();
      const distintas = [...previo.tablas].filter(([t, l]) => ahora.get(t) !== l).map(([t, l]) => `${t} (había ${l.split('|')[1]} filas y hay ${ahora.get(t)?.split('|')[1]})`);
      if (distintas.length) fallo(`la base no queda como estaba: ${distintas.join(', ')}`);
      else if (enApi(DISCO) !== previo.disco) fallo('los archivos no quedan como estaban');
      else ok(`todo como estaba: ${previo.tablas.size} tablas con el mismo contenido y los mismos archivos`);
    } catch (e) {
      fallo(`limpieza: ${ocultar(e.message)}`);
    }
    console.log(`${process.exitCode ? 'CON FALLOS' : 'COMPLETO'} en ${Math.round((Date.now() - comienzo) / 1000)} s.`);
  }
}
