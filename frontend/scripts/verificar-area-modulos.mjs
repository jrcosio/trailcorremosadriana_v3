// Feature 025 · US6 y US7: abrir, pausar y cerrar cada módulo, y descargar los datos propios, a través
// de Caddy (specs/025-cierre-area/quickstart.md).
// Uso (desde frontend/, con el Compose de desarrollo en marcha y la migración 0023 aplicada):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-modulos.mjs [url-base]
//   Con CAPTURAS=<carpeta> guarda además cada vista a 360 y 1440 px, para revisarlas a ojo.
//
// Todo es local y ficticio: cuatro cuentas inventadas, dos quedadas y un pedido «ficticios». Lo que se
// decide en el servidor con un pago empezado está en `backend/tests/test_modulos_cuota.py`.
//
// Cambia los ajustes del área para todo el mundo: se ejecuta SOLO, sin otro verificador del área a la
// vez. Deja los datos como estaban: ajustes (con su versión), cuentas, quedadas, campañas, pedidos,
// auditoría, correos y sesiones.
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { mkdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ANCHOS, fallo, navegador, ok } from './comun.mjs';

const base = process.argv[2] ?? 'http://localhost:8080';
const MAILPIT = process.env.MAILPIT_URL ?? 'http://127.0.0.1:8025';
const origen = new URL(base).origin;
const raiz = fileURLToPath(new URL('../..', import.meta.url));
const sufijo = Date.now().toString(36);
const PASSWORD = 'una frase de prueba larga';
const ETIQUETAS_AXE = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const ADMIN = process.env.ADMIN_USUARIO ?? '';
const CAPTURAS = process.env.CAPTURAS ?? '';
if (CAPTURAS) mkdirSync(CAPTURAS, { recursive: true });
const comienzo = Date.now();

const AREA = '/area-penasagra';
const PANEL = '/admin/area-penasagra';
const API_AJUSTES = '/api/admin/area/ajustes';
const APELLIDOS = 'Prueba Peñasagra';
const PROXIMAMENTE = 'Disponible próximamente';
const correoDe = (n) => `${n.toLowerCase()}-${sufijo}@example.test`;
const literal = (texto) => `'${String(texto).replaceAll("'", "''")}'`;
const patronCorreo = literal(`%-${sufijo}@example.test`);
const patronTitulo = literal(`%${sufijo}%`);

// ── Docker ───────────────────────────────────────────────────────────────────────────────────

const docker = (args) => execFileSync('docker', args, { cwd: raiz, stdio: ['ignore', 'pipe', 'pipe'] }).toString().trim();
const psql = (sql) => docker(['compose', 'exec', '-T', 'db', 'psql', '-U', 'trail', '-At', '-v', 'ON_ERROR_STOP=1', '-c', sql]);
const lista = (sql) => psql(sql).split('\n').filter(Boolean);
const numero = (sql) => Number(psql(sql).split('\n')[0]);

// ── Estado previo y limpieza ─────────────────────────────────────────────────────────────────

const TABLAS = ['cuentas', 'socios', 'anualidades', 'carnets', 'designaciones_organizador', 'quedadas', 'inscripciones_quedada', 'campanas', 'articulos', 'pedidos', 'auditoria', 'correos', 'avisos', 'sesiones', 'sesiones_cuenta', 'tokens_cuenta'];
const RECUENTO = `SELECT concat_ws(' ', ${TABLAS.map((t) => `(SELECT count(*) FROM ${t})`).join(', ')}, (SELECT valor FROM contadores WHERE nombre = 'socios'), (SELECT row_to_json(a) FROM ajustes_area a))`;
const ESTADOS = ['registro_estado', 'cuota_estado', 'ventajas_estado', 'pasaporte_acceso', 'pasaporte_en_pausa', 'entrenamientos_estado', 'articulos_estado', 'asociacion_estado'];
const recuentoPrevio = psql(RECUENTO);
const ajustesPrevios = psql('SELECT row_to_json(a) FROM ajustes_area a');
const clavesPrevias = new Set(lista('SELECT clave FROM limites_login'));
const [auditoriaPrevia, sesionPrevia, contadorPrevio] = psql("SELECT (SELECT coalesce(max(id), 0) FROM auditoria), (SELECT coalesce(max(id), 0) FROM sesiones), (SELECT valor FROM contadores WHERE nombre = 'socios')").split('|').map(Number);
const restaurarAjustes = `UPDATE ajustes_area a SET ${[...ESTADOS, 'version', 'actualizado_en'].map((c) => `${c} = x.${c}`).join(', ')} FROM json_populate_record(NULL::ajustes_area, ${literal(ajustesPrevios)}) x`;

/** Los ajustes, directamente en la base: lo que se prueba aquí es lo que se ve con ellos. */
const poner = (cambios) => psql(`UPDATE ajustes_area SET ${Object.entries(cambios).map(([c, v]) => `${c} = ${literal(v)}`).join(', ')}`);
/** Como recién instalada (P46). */
const RECIEN_INSTALADA = { registro_estado: 'abierto', cuota_estado: 'abierto', ventajas_estado: 'abierto', pasaporte_acceso: 'cerrado', pasaporte_en_pausa: 'false', entrenamientos_estado: 'cerrado', articulos_estado: 'cerrado', asociacion_estado: 'cerrado' };

function borrarLimites() {
  const nuevas = lista('SELECT clave FROM limites_login').filter((c) => !clavesPrevias.has(c));
  if (nuevas.length) psql(`DELETE FROM limites_login WHERE clave IN (${nuevas.map(literal).join(',')})`);
  return nuevas.length;
}

function limpiar() {
  const NUESTRO_ADMIN = `(SELECT id FROM administradores WHERE usuario = ${literal(ADMIN)})`;
  psql(
    [
      'BEGIN',
      restaurarAjustes,
      `CREATE TEMP TABLE c025 AS SELECT id FROM cuentas WHERE correo LIKE ${patronCorreo}`,
      `CREATE TEMP TABLE q025 AS SELECT id FROM quedadas WHERE titulo LIKE ${patronTitulo}`,
      `CREATE TEMP TABLE k025 AS SELECT id FROM campanas WHERE titulo LIKE ${patronTitulo}`,
      'CREATE TEMP TABLE s025 AS SELECT id FROM socios WHERE cuenta_id IN (SELECT id FROM c025)',
      `DELETE FROM auditoria WHERE id > ${auditoriaPrevia} AND ((actor_tipo = 'administrador' AND actor_id = ${NUESTRO_ADMIN}) OR (actor_tipo = 'cuenta' AND actor_id IN (SELECT id FROM c025)) OR (entidad = 'cuenta' AND entidad_id IN (SELECT id::text FROM c025)) OR (entidad = 'socio' AND entidad_id IN (SELECT id::text FROM s025)) OR (entidad = 'quedada' AND entidad_id IN (SELECT id::text FROM q025)))`,
      'DELETE FROM pedidos WHERE cuenta_id IN (SELECT id FROM c025)',
      'DELETE FROM articulos WHERE campana_id IN (SELECT id FROM k025)',
      'DELETE FROM campanas WHERE id IN (SELECT id FROM k025)',
      'DELETE FROM inscripciones_quedada WHERE quedada_id IN (SELECT id FROM q025)',
      'DELETE FROM quedadas WHERE id IN (SELECT id FROM q025)',
      'DELETE FROM designaciones_organizador WHERE cuenta_id IN (SELECT id FROM c025)',
      'DELETE FROM avisos WHERE cuenta_id IN (SELECT id FROM c025)',
      'DELETE FROM carnets WHERE socio_id IN (SELECT id FROM s025)',
      'DELETE FROM anualidades WHERE socio_id IN (SELECT id FROM s025)',
      'DELETE FROM socios WHERE id IN (SELECT id FROM s025)',
      `DELETE FROM correos WHERE cuenta_id IN (SELECT id FROM c025) OR destinatario LIKE ${patronCorreo}`,
      'DELETE FROM sesiones_cuenta WHERE cuenta_id IN (SELECT id FROM c025)',
      'DELETE FROM tokens_cuenta WHERE cuenta_id IN (SELECT id FROM c025)',
      'DELETE FROM cuentas WHERE id IN (SELECT id FROM c025)',
      `DELETE FROM sesiones WHERE id > ${sesionPrevia} AND administrador_id = ${NUESTRO_ADMIN}`,
      `UPDATE contadores SET valor = ${contadorPrevio} WHERE nombre = 'socios'`,
      'COMMIT',
    ].join('; '),
  );
  return borrarLimites();
}

// ── Navegador ────────────────────────────────────────────────────────────────────────────────

const browser = await navegador();
const externas = new Set();
const erroresJs = [];

async function nuevoContexto(ancho = 1440) {
  const ctx = await browser.newContext({ viewport: { width: ancho, height: 900 } });
  ctx.on('request', (r) => {
    const u = new URL(r.url());
    if (u.origin !== origen && !['data:', 'blob:'].includes(u.protocol)) externas.add(u.origin);
  });
  ctx.on('page', (pg) => pg.on('pageerror', (e) => erroresJs.push(e.message)));
  return ctx;
}

async function contextoPanel() {
  const ctx = await nuevoContexto();
  const r = await ctx.request.post(`${base}/api/login`, { headers: { Origin: origen }, data: { username: ADMIN, password: process.env.ADMIN_PASSWORD } });
  if (r.status() !== 200) throw Error(`el panel no deja entrar (${r.status()})`);
  return ctx;
}

async function contextoArea(cuenta, ancho) {
  const ctx = await nuevoContexto(ancho);
  const r = await ctx.request.post(`${base}/api/area/sesion`, { headers: { Origin: origen }, data: { correo: cuenta.correo, password: PASSWORD } });
  if (r.status() !== 200) throw Error(`${cuenta.nombre} no puede entrar (${r.status()})`);
  return ctx;
}

async function ir(pg, ruta, selector) {
  await pg.goto(`${base}${ruta}`, { waitUntil: 'networkidle' });
  await pg.waitForSelector(selector, { timeout: 15000 });
  return pg;
}
const abrir = async (ctx, ruta, selector) => ir(await ctx.newPage(), ruta, selector);

const limpio = (t) => (t ?? '').replace(/\s+/g, ' ').trim();
const textoDe = async (pg, selector) => limpio(await pg.textContent(selector, { timeout: 15000 }));
const boton = (pg, nombre) => pg.locator(`button:has-text("${nombre}")`);

const accesibilidad = [];
let vistas = 0;
/** 11: axe y desbordamiento de lo que se ve en ese momento, a los cuatro anchos. */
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

async function crearCuenta(nombre) {
  const correo = correoDe(nombre);
  const registrar = () =>
    fetch(`${base}/api/area/cuentas`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origen }, body: JSON.stringify({ nombre, apellidos: APELLIDOS, correo, password: PASSWORD, acepta_condiciones: true }) });
  let r = await registrar();
  // El límite de registros por IP (10 por hora, feature 013) se libera si lo abrió esta pasada.
  if (r.status === 429 && borrarLimites()) r = await registrar();
  if (r.status !== 201) throw Error(`no se pudo crear ${correo}: ${r.status}`);
  return { id: numero(`UPDATE cuentas SET correo_verificado_en = now() WHERE correo = ${literal(correo)} RETURNING id`), correo, nombre };
}

/** Una cuota de cortesía desde el panel, como la registra la asociación. */
const hacerSocio = (panel, cuenta) => exigir(panel, 'POST', `/api/admin/area/cuentas/${cuenta.id}/anualidades`, { plan: 'base', origen: 'cortesia', importe_centimos: 0, motivo: 'Verificación 025', inicio_previsto: null });

const sembrarQuedada = (titulo, organizador) =>
  numero(
    `INSERT INTO quedadas (organizador_id, responsable, titulo, inicio, punto_encuentro, recorrido, distancia_km, desnivel_m, dificultad, ritmo, audiencia) VALUES (${organizador.id}, 'Olga Ficticia', ${literal(`${titulo} ${sufijo}`)}, now() + interval '9 days', 'Plaza inventada', 'De un sitio a otro y vuelta.', 12.5, 640, 'media', 'Tranquilo', 'socios') RETURNING id`,
  );

/** Una campaña abierta con dos regalos; el primero ya lo ha pedido esa cuenta. */
function sembrarPedido(cuenta) {
  const campana = numero(
    `INSERT INTO campanas (titulo, descripcion, inicio, fin, recogida, recogida_fechas, condiciones, estado) VALUES (${literal(`Campaña ficticia ${sufijo}`)}, 'Texto inventado', now() - interval '1 day', now() + interval '20 days', 'Local inventado', 'Fechas inventadas', 'Condiciones inventadas', 'abierta') RETURNING id`,
  );
  const [pedido, libre] = ['Pañuelo ficticio', 'Gorro ficticio'].map((nombre, i) =>
    numero(`INSERT INTO articulos (campana_id, nombre, foto, descripcion, modalidad, orden) VALUES (${campana}, ${literal(nombre)}, '/media/ficticia.jpg', 'Descripción inventada', 'gratis', ${i}) RETURNING id`),
  );
  psql(
    `INSERT INTO pedidos (cuenta_id, articulo_id, articulo_nombre, modalidad, precio_centimos, condiciones, estado_economico, estado_logistico, confirmado_en) VALUES (${cuenta.id}, ${pedido}, 'Pañuelo ficticio', 'gratis', 0, 'Condiciones inventadas', 'confirmado', 'reservado', now())`,
  );
  return { pedido, libre };
}

const contenidoPublico = async () => JSON.stringify((await (await fetch(`${base}/api/content`)).json()).data);

// ── Recorridos ───────────────────────────────────────────────────────────────────────────────

const DE_MODULO = ['pasaporte', 'pasaporte/vincular', 'entrenamientos', 'entrenamientos/nueva', 'entrenamientos/7', 'entrenamientos/rutas', 'entrenamientos/rutas/5', 'articulos-exclusivos', 'articulos-exclusivos/3', 'asociacion', 'asociacion/9'];
const CERRADAS = ['pasaporte/opciones', 'quedadas', 'quedadas/7', 'rutas', 'rutas/5', 'campanas', 'articulos/3', 'asociacion', 'asociacion/9'];

/** 1: el inicio de una persona socia y cada dirección, con sesión y sin ella (US6.1, FR-020). */
async function recienInstalada(ana) {
  const c = comprobador('1 recién instalada');
  const pg = await abrir(ana, AREA, '.area-destinos');
  await pg.waitForSelector('.area-carnet');
  c.que((await pg.locator('.area-destino').count()) === 5, 'no están los cinco destinos');
  c.que((await pg.locator('.area-destinos a').count()) === 1, 'algún destino cerrado es un enlace');
  c.que((await pg.locator(`.area-destinos >> text=${PROXIMAMENTE}`).count()) === 4, 'no hay cuatro secciones «próximamente»');
  await revisar(pg, 'inicio recién instalada');
  await pg.close();
  const visita = await nuevoContexto();
  await Promise.all(
    [ana, visita].map(async (ctx) => {
      const p = await ctx.newPage();
      const quien = ctx === ana ? 'con sesión' : 'sin sesión';
      for (const ruta of DE_MODULO) {
        await ir(p, `${AREA}/${ruta}`, 'main h1');
        const visto = await p.waitForSelector(`main >> text=${PROXIMAMENTE}`, { timeout: 5000 }).then(() => true, () => false);
        c.que(visto && new URL(p.url()).pathname === `${AREA}/${ruta}`, `${quien}, ${ruta}: no lo explica`);
      }
      if (ctx === ana) for (const ruta of ['pasaporte', 'articulos-exclusivos']) await revisar(await ir(p, `${AREA}/${ruta}`, `text=${PROXIMAMENTE}`), `${ruta} cerrado`);
      await p.close();
    }),
  );
  for (const ruta of CERRADAS) {
    const r = await pedir(ana, 'GET', `/api/area/${ruta}`);
    c.que(r.estado === 403 && /disponibles? próximamente/.test(r.datos.error), `la API entrega ${ruta}: ${r.estado}`);
  }
  // Responde para que la pantalla explique por qué, pero sin historial (019).
  const mio = (await pedir(ana, 'GET', '/api/area/yo/pasaporte')).datos;
  c.que(mio.disponible === false && !('participaciones' in mio), 'la API entrega el Pasaporte');
  await visita.close();
  c.fin('su carnet y su perfil; el resto se anuncia, y el servidor no entrega nada');
}

async function guardarAjustes(pg) {
  await boton(pg, 'Guardar cambios').click();
}
const guardados = (pg) => pg.waitForSelector('.area-admin-aviso-accion .success-message', { timeout: 15000 });
const elegir = (pg, modulo, estado) => pg.check(`input[name="ajustes-${modulo}"][value="${estado}"]`);
const enBase = (columna) => psql(`SELECT ${columna} FROM ajustes_area`);

/** 2: la sección avisa, se abre en los ajustes y el siguiente que entra la ve (US6.2, US6.5). */
async function abre(panel, ana) {
  const c = comprobador('2 abrir un módulo');
  const pg = await abrir(panel, `${PANEL}/quedadas`, '.area-admin-aviso-modulo');
  c.que((await textoDe(pg, '.area-admin-aviso-modulo')).includes('está cerrado'), 'Quedadas no dice que está cerrado');
  await revisar(pg, 'quedadas del panel con el módulo cerrado');
  for (const [seccion, aviso] of [['rutas', true], ['organizadores', true], ['campanas', true], ['pedidos', true], ['publicaciones', true], ['vinculaciones', true], ['planes', false], ['ventajas', false], ['cuentas', false], ['socios', false]]) {
    await ir(pg, `${PANEL}/${seccion}`, 'main .admin-card, main .admin-table-wrap, main .empty-state');
    c.que((await pg.locator('.area-admin-aviso-modulo').count()) === Number(aviso), `${seccion}: ${aviso ? 'falta' : 'sobra'} el aviso`);
  }
  await ir(pg, `${PANEL}/quedadas`, '.area-admin-aviso-modulo a');
  await pg.click('.area-admin-aviso-modulo a');
  await pg.waitForSelector('#ajustes-entrenamientos');
  await revisar(pg, 'ajustes con los módulos');
  await elegir(pg, 'entrenamientos', 'abierto');
  await guardarAjustes(pg);
  await guardados(pg);
  c.que((await pg.locator('.area-dialogo').count()) === 0, 'abrir pide confirmación');
  await pg.close();
  const suya = await abrir(ana, AREA, `.area-destinos a[href="${AREA}/entrenamientos"]`);
  await suya.click(`.area-destinos a[href="${AREA}/entrenamientos"]`);
  await suya.waitForSelector('.area-pestanas');
  await suya.close();
  c.fin('desde el aviso de su sección, sin reiniciar nada');
}

/** 3: la pausa, también con las páginas ya abiertas (US6.3, FR-021 y FR-026). */
async function pausa(panel, ana, olga) {
  const c = comprobador('3 poner en pausa');
  const [suya, otra] = ['Con plaza ficticia', 'Sin plaza ficticia'].map((t) => sembrarQuedada(t, olga.cuenta));
  await exigir(ana.ctx, 'PUT', `/api/area/quedadas/${suya}/yo`);
  const antes = await abrir(ana.ctx, `${AREA}/entrenamientos/${otra}`, 'button:has-text("Me apunto")');
  const pg = await abrir(panel, `${PANEL}/ajustes`, '#ajustes-entrenamientos');
  await elegir(pg, 'entrenamientos', 'pausa');
  await elegir(pg, 'cuota', 'cerrado');
  await guardarAjustes(pg);
  await pg.waitForSelector('.area-dialogo');
  const dialogo = await textoDe(pg, '.area-dialogo');
  for (const t of ['Entrenamientos: pasa a «En pausa».', 'Contratación de la cuota: pasa a «Cerrado».', 'Los pagos empezados y las renovaciones contratadas siguen adelante.']) c.que(dialogo.includes(t), `el diálogo no dice «${t}»`);
  await revisar(pg, 'diálogo de los módulos');
  await pg.locator('.area-dialogo button:has-text("Cancelar")').click();
  c.que(enBase('entrenamientos_estado') === 'abierto', 'cancelar guarda');
  c.que(await pg.isChecked('input[name="ajustes-entrenamientos"][value="pausa"]'), 'cancelar pierde lo elegido');
  await guardarAjustes(pg);
  await pg.locator('.area-dialogo button:has-text("Aplicar los cambios")').click();
  await guardados(pg);
  c.que((await pg.locator('.area-dialogo').count()) === 0, 'el diálogo sigue abierto');
  c.que(enBase('entrenamientos_estado || cuota_estado') === 'pausacerrado', 'no se ha guardado');
  await ir(pg, `${PANEL}/quedadas`, '.area-admin-aviso-modulo');
  c.que((await textoDe(pg, '.area-admin-aviso-modulo')).includes('está en pausa'), 'Quedadas no dice que está en pausa');
  await ir(pg, `${PANEL}/auditoria`, '.admin-table');
  c.que((await textoDe(pg, '.admin-table tbody')).includes('Ajustes del área modificados'), 'la auditoría no lo dice');
  await pg.close();

  await boton(antes, 'Me apunto').click();
  await antes.waitForSelector('main >> text=Los entrenamientos están en pausa', { timeout: 5000 }).catch(() => c.que(false, 'con la página abierta, no explica por qué no puede apuntarse'));
  await ir(antes, `${AREA}/entrenamientos/${otra}`, '.area-aviso');
  c.que((await boton(antes, 'Me apunto').count()) === 0, 'en pausa ofrece apuntarse');
  await revisar(antes, 'quedada en pausa');
  await ir(antes, `${AREA}/entrenamientos/${suya}`, 'button:has-text("Cancelar mi plaza")');
  await boton(antes, 'Cancelar mi plaza').first().click();
  await antes.waitForSelector('.area-dialogo');
  await antes.locator('.area-dialogo-botones .button:not(.secondary)').click();
  await antes.waitForSelector('.area-dialogo', { state: 'detached' });
  c.que(numero(`SELECT count(*) FROM inscripciones_quedada WHERE quedada_id = ${suya} AND cancelada_en IS NULL`) === 0, 'no puede cancelar su plaza');
  await antes.close();

  const suyas = await abrir(olga.ctx, `${AREA}/entrenamientos`, '.area-aviso');
  c.que((await suyas.locator(`a[href="${AREA}/entrenamientos/nueva"]`).count()) === 0, 'en pausa ofrece organizar');
  await revisar(suyas, 'agenda en pausa');
  for (const ruta of ['nueva', `${suya}/editar`, 'rutas/nueva']) {
    await ir(suyas, `${AREA}/entrenamientos/${ruta}`, 'main >> text=Volver a Entrenamientos');
    c.que((await suyas.locator('form').count()) === 0, `${ruta} enseña el formulario`);
  }
  await revisar(suyas, 'crear en pausa');
  await suyas.close();
  const r = await pedir(olga.ctx, 'POST', '/api/area/quedadas', {});
  c.que(r.estado === 403 && r.datos.error.includes('en pausa'), `la API deja crear: ${r.estado}`);
  c.que((await pedir(olga.ctx, 'POST', `/api/area/quedadas/${otra}/cancelar`, { motivo: 'Motivo inventado', version: 1 })).estado === 200, 'quien organiza no puede cancelar su quedada');
  c.fin('se confirma, avisa antes de rellenar nada y deja salir');
}

/** 4: la contratación, cerrada desde el panel en el paso anterior (US6.4). */
async function sinContratar(bea) {
  const c = comprobador('4 contratación cerrada');
  const r = await pedir(bea, 'POST', '/api/area/yo/checkout', { plan: 'base', renovacion: false, condiciones_version: '', intento: crypto.randomUUID() });
  c.que(r.estado === 409 || r.estado === 400, `la API responde ${r.estado}`);
  c.que(!psql(`SELECT 1 FROM pagos WHERE cuenta_id = (SELECT id FROM cuentas WHERE correo = ${literal(correoDe('Bea'))})`), 'queda un pago');
  const pg = await abrir(bea, `${AREA}/membresia`, 'main h1');
  await pg.waitForLoadState('networkidle');
  c.que((await boton(pg, 'Pagar').count()) === 0, 'ofrece pagar');
  await revisar(pg, 'membresía con la contratación cerrada');
  await pg.close();
  c.fin('ni se ofrece ni se crea ningún pago');
}

/** 5: sin altas de cuentas (FR-023). */
async function sinRegistro(bea) {
  const c = comprobador('5 cuentas nuevas cerradas');
  poner({ registro_estado: 'cerrado' });
  const visita = await nuevoContexto();
  const pg = await abrir(visita, `${AREA}/registro`, 'text=Ahora mismo no se pueden crear cuentas nuevas');
  c.que((await pg.locator('form').count()) === 0, 'enseña el formulario');
  await revisar(pg, 'registro cerrado');
  for (const ruta of ['', '/acceso']) {
    await ir(pg, `${AREA}${ruta}`, 'main h1');
    c.que((await pg.locator(`main a[href="${AREA}/registro"]`).count()) === 0, `«${ruta || 'inicio'}» ofrece crear una cuenta`);
  }
  const cabeceras = { 'Content-Type': 'application/json', Origin: origen };
  const r = await fetch(`${base}/api/area/cuentas`, { method: 'POST', headers: cabeceras, body: JSON.stringify({ nombre: 'Eva', apellidos: APELLIDOS, correo: correoDe('Eva'), password: PASSWORD, acepta_condiciones: true }) });
  c.que(r.status === 403 && !numero(`SELECT count(*) FROM cuentas WHERE correo = ${literal(correoDe('Eva'))}`), `la API crea cuentas (${r.status})`);
  await (await contextoArea(bea.cuenta)).close();
  const recuperar = await fetch(`${base}/api/area/password/solicitar`, { method: 'POST', headers: cabeceras, body: JSON.stringify({ correo: bea.cuenta.correo }) });
  c.que(recuperar.ok, `no deja recuperar la contraseña (${recuperar.status})`);
  await visita.close();
  poner({ registro_estado: 'abierto' });
  c.fin('se explica, y quien tiene cuenta entra y recupera su contraseña');
}

/** 6: lo pedido, con el catálogo cerrado y en pausa (FR-024). */
async function pedidos(ana) {
  const c = comprobador('6 artículos cerrados y en pausa');
  const { libre } = sembrarPedido(ana.cuenta);
  const pg = await abrir(ana.ctx, AREA, `a[href="${AREA}/pedidos"]`);
  await revisar(pg, 'inicio con pedidos y los artículos cerrados');
  await pg.click(`a[href="${AREA}/pedidos"]`);
  await pg.waitForSelector('main >> text=Pañuelo ficticio');
  c.que((await pg.locator('.area-pestanas').count()) === 0, 'enseña la pestaña del catálogo');
  await revisar(pg, 'mis pedidos con los artículos cerrados');
  poner({ articulos_estado: 'pausa' });
  await ir(pg, `${AREA}/articulos-exclusivos`, 'main >> text=Gorro ficticio');
  await revisar(pg, 'catálogo en pausa');
  await ir(pg, `${AREA}/articulos-exclusivos/${libre}`, '.area-aviso');
  c.que((await pg.locator('main form').count()) === 0, 'en pausa deja pedir');
  await revisar(pg, 'artículo en pausa');
  const r = await pedir(ana.ctx, 'POST', '/api/area/yo/pedidos', { articulo_id: libre, variante: null, condiciones_version: 1, version: 1 });
  c.que(r.estado === 403 && r.datos.error.includes('en pausa'), `la API deja pedir: ${r.estado}`);
  await ir(pg, `${AREA}/pedidos`, 'button:has-text("Anular")');
  await pg.close();
  c.fin('lo pedido se consulta siempre; en pausa se ve el catálogo y no se pide');
}

/** 7: dos personas con los ajustes abiertos (US6.6). */
async function conflicto(panel) {
  const c = comprobador('7 dos pestañas');
  const [una, otra] = await Promise.all([1, 2].map(() => abrir(panel, `${PANEL}/ajustes`, '#ajustes-asociacion')));
  await elegir(una, 'asociacion', 'abierto');
  await guardarAjustes(una);
  await guardados(una);
  await elegir(otra, 'ventajas', 'cerrado');
  await guardarAjustes(otra);
  await otra.locator('.area-dialogo button:has-text("Aplicar los cambios")').click();
  await otra.waitForSelector('text=Otra persona ha guardado estos ajustes');
  c.que((await otra.locator('.area-dialogo').count()) === 0, 'el diálogo tapa el aviso');
  c.que(enBase('ventajas_estado || asociacion_estado') === 'abiertoabierto', 'se ha sobrescrito');
  await boton(otra, 'Recargar los ajustes').click();
  await otra.waitForSelector('input[name="ajustes-asociacion"][value="abierto"]:checked');
  // El Pasaporte en pausa: se consulta y no se solicita.
  await elegir(otra, 'pasaporte', 'cuentas');
  await otra.check('#ajustes-pasaporte-pausa');
  await guardarAjustes(otra);
  await otra.locator('.area-dialogo button:has-text("Aplicar los cambios")').click();
  await guardados(otra);
  c.que(enBase("pasaporte_acceso || ' ' || pasaporte_en_pausa") === 'cuentas true', 'el Pasaporte no queda en pausa');
  await Promise.all([una.close(), otra.close()]);
  c.fin('se avisa y no se sobrescribe; el Pasaporte se abre en pausa');
}

async function pasaporteEnPausa(ana) {
  const c = comprobador('8 el Pasaporte en pausa');
  const pg = await abrir(ana, `${AREA}/pasaporte`, '.area-aviso');
  await pg.waitForSelector('main >> text=Aún no tienes participaciones');
  c.que((await pg.locator(`a[href="${AREA}/pasaporte/vincular"]`).count()) === 0, 'ofrece solicitar');
  await revisar(pg, 'pasaporte en pausa');
  await ir(pg, `${AREA}/pasaporte/vincular`, 'main >> text=Volver al Pasaporte');
  const r = await pedir(ana, 'POST', '/api/area/yo/vinculos', { clasificacion: 'no-existe', dorsal: '1' });
  c.que(r.estado === 403 && r.datos.error.includes('en pausa'), `la API deja solicitar: ${r.estado}`);
  await ir(pg, '/clasificaciones', 'main h1');
  c.que((await pg.locator(`main a[href="${AREA}/pasaporte"]`).count()) === 0, 'las clasificaciones enlazan al Pasaporte');
  await pg.close();
  c.fin('se consulta y no se solicita, ni lo anuncian las clasificaciones');
}

/** 9: lo que se guarda de cada persona, en un archivo para ella (US7.1 y US7.2, SC-008). */
async function misDatos(ana, olga) {
  const c = comprobador('9 mis datos');
  const dora = await crearCuenta('Dora');
  psql(`UPDATE cuentas SET correo_verificado_en = NULL WHERE id = ${dora.id}`);
  const personas = [ana, { cuenta: dora, ctx: await contextoArea(dora, 360) }];
  await Promise.all(
    personas.map(async ({ cuenta, ctx }) => {
      const pg = await abrir(ctx, `${AREA}/perfil`, '#copia-datos');
      const inicio = Date.now();
      const [descarga] = await Promise.all([pg.waitForEvent('download', { timeout: 15000 }), boton(pg, 'Descargar mis datos').click()]);
      const segundos = (Date.now() - inicio) / 1000;
      c.que(segundos < 5, `${cuenta.nombre}: tarda ${segundos} s`);
      c.que(descarga.suggestedFilename() === 'mis-datos-penasagra.json', `se llama ${descarga.suggestedFilename()}`);
      const texto = readFileSync(await descarga.path(), 'utf8');
      const datos = JSON.parse(texto);
      c.que(datos.cuenta.correo === cuenta.correo && datos.cuenta.nombre === cuenta.nombre, `${cuenta.nombre}: no son sus datos`);
      c.que(![olga.cuenta, ...personas.map((p) => p.cuenta)].some((x) => x !== cuenta && texto.includes(x.correo)), `${cuenta.nombre}: lleva el correo de otra persona`);
      if (cuenta === ana.cuenta) {
        c.que(datos.membresia.numero > 0 && datos.membresia.anualidades.length === 1, 'falta su cuota');
        c.que(datos.pedidos.some((p) => p.articulo === 'Pañuelo ficticio'), 'falta su pedido');
        c.que(datos.quedadas.inscripciones.some((q) => q.quedada === `Con plaza ficticia ${sufijo}`), 'falta su plaza');
        c.que(!texto.includes('Verificación 025'), 'lleva el motivo que anotó la administración');
      } else c.que(datos.cuenta.correo_confirmado_en === null, 'Dora figura como confirmada');
      await pg.waitForSelector('#copia-datos [role="status"]:text("Tus datos se han descargado.")', { state: 'attached' });
      await revisar(pg, `perfil de ${cuenta.nombre} con sus datos`);
      await pg.close();
    }),
  );
  c.fin('en una pulsación, también sin confirmar el correo, y solo lo suyo');
}

try {
  if (!ADMIN || !process.env.ADMIN_PASSWORD) throw Error('faltan ADMIN_USUARIO y ADMIN_PASSWORD');
  const publicoAntes = await contenidoPublico();
  poner(RECIEN_INSTALADA);
  const [cuentas, panel] = await Promise.all([Promise.all(['Ana', 'Olga', 'Bea'].map(crearCuenta)), contextoPanel()]);
  const [ana, olga, bea] = await Promise.all(cuentas.map(async (cuenta) => ({ cuenta, ctx: await contextoArea(cuenta) })));
  await hacerSocio(panel, ana.cuenta);
  await exigir(panel, 'POST', '/api/admin/area/organizadores', { cuenta_id: olga.cuenta.id });

  await recienInstalada(ana.ctx);
  await abre(panel, ana.ctx);
  await pausa(panel, ana, olga);
  await Promise.all([sinContratar(bea.ctx), sinRegistro(bea), pedidos(ana)]);
  await conflicto(panel);
  await pasaporteEnPausa(ana.ctx);
  await misDatos(ana, olga);
  if ((await contenidoPublico()) !== publicoAntes) fallo('10 /api/content cambia con los módulos');
  else ok('10 /api/content, idéntico antes y después');
  if (accesibilidad.length) fallo(`11 accesibilidad y desbordamiento:\n  ${[...new Set(accesibilidad)].join('\n  ')}`);
  else ok(`11 axe 0 y sin desbordamiento en ${vistas} vistas`);
  if (externas.size) fallo(`peticiones a otros orígenes: ${[...externas].join(', ')}`);
  if (erroresJs.length) fallo(`errores de JavaScript: ${erroresJs.join(' | ')}`);
} catch (e) {
  fallo(`recorrido interrumpido: ${e.stack ?? e}`);
} finally {
  await browser.close();
  try {
    limpiar();
    await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(sufijo)}`, { method: 'DELETE' }).catch(() => null);
    const recuento = psql(RECUENTO);
    if (recuento !== recuentoPrevio) fallo(`limpieza: queda «${recuento}» y había «${recuentoPrevio}»`);
    else ok('datos como estaban: ajustes, cuentas, quedadas, campañas, pedidos, auditoría, correos, sesiones, contador y límites');
  } catch (e) {
    fallo(`limpieza: ${e.message}`);
  }
  console.log(`Tiempo: ${Math.round((Date.now() - comienzo) / 1000)} s.`);
}
