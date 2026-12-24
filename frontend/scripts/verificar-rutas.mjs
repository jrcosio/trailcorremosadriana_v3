// Verifica todas las rutas de FR-001: estado HTTP y pantalla esperada al abrir y al recargar.
// Desde la feature 011 las rutas inexistentes responden 404 real (DISCREPANCIAS U4).
// Feature 013 (T103): rutas del Área Peñasagra según AREA_ACTIVA (contracts/rutas-web.md): las
// admitidas, 200 con noindex y Referrer-Policy no-referrer; cualquier otra, 404 con las cabeceras
// de seguridad. Con el área apagada, todas 404.
// Feature 014 (T094): la invitación, el verificador `/verificar/<43 caracteres>` (200 con
// noindex, no-referrer y no-store; cualquier otra `/verificar*`, 404) y las rutas nuevas de la API.
// El verificador cuenta cada «no activo» en `limites_login`: al terminar se borran las claves que
// haya abierto la pasada.
// Feature 015 (T021): Mi membresía, Mis pagos y el resultado del pago, también con `?pago=…` y
// `&cancelado=1` (privadas: sin sesión piden acceso); cualquier otra ruta bajo ellas, 404 real.
// Uso: node scripts/verificar-rutas.mjs [url-base]
import { fallo, limpiezaDeLimites, navegador, ok } from './comun.mjs';

const base = process.argv[2] ?? 'http://localhost:8080';
// /pantallas solo existe con PANTALLAS=si (revisión local, decisión P5); si no, 404 real.
const pantallasActivas = (await fetch(base + '/pantallas')).status === 200;
const areaActiva = (await fetch(base + '/api/area/sesion')).status === 200;
// Las noticias publicadas las decide el panel: lo esperado sale de la API, no de un título fijo (012, T067).
const noticias = (await (await fetch(base + '/api/content')).json()).data.news;
const proxima = noticias.find((n) => n.id === 'proxima-edicion');
const NO_ENCONTRADA = 'Este sendero no está en el mapa.';
const ADMIN = ['/area-penasagra', '/area-penasagra/socios', '/area-penasagra/cuentas', '/area-penasagra/pagos', '/area-penasagra/incidencias', '/area-penasagra/planes', '/area-penasagra/ventajas', '/area-penasagra/ventajas/nueva', '/area-penasagra/campanas', '/area-penasagra/campanas/nueva', '/area-penasagra/pedidos', '/area-penasagra/publicaciones', '/area-penasagra/publicaciones/nueva', '/area-penasagra/vinculaciones', '/area-penasagra/quedadas', '/area-penasagra/quedadas/nueva', '/area-penasagra/rutas', '/area-penasagra/rutas/nueva', '/area-penasagra/organizadores', '/area-penasagra/auditoria', '/area-penasagra/comunicaciones', '/area-penasagra/comunicaciones/nueva', '/area-penasagra/avisos', '/area-penasagra/ajustes', '/area-penasagra/ajustes/vencimiento', '', '/noticias', '/noticias/nuevo', '/noticias/proxima-edicion', '/clasificaciones', '/clasificaciones/nuevo', '/galeria', '/galeria/nuevo', '/galeria/edicion-2026', '/recorridos', '/recorridos/nuevo', '/recorridos/trail-27k', '/patrocinadores', '/patrocinadores/nuevo', '/colaboradores', '/colaboradores/nuevo', '/inscripciones', '/evento', '/reglamento', '/ajustes'];
// [ruta, texto que debe aparecer]
const RUTAS = [
  ['/', 'PEÑASAGRA'],
  ['/carreras', 'Trail Peñasagra'],
  ['/carreras/trail-27k', 'Trail Peñasagra'],
  ['/carreras/speed-14k', 'Speed Trail'],
  ['/carreras/familiar-7k', 'Familiar'],
  ['/recorridos', 'Speed Trail'],
  ['/recorridos/speed-14k', 'Speed Trail'],
  ['/inscripciones', 'Inscripciones'],
  ['/noticias', noticias[0]?.title ?? 'Pronto tendremos novedades.'],
  ...noticias.slice(0, 1).map((n) => ['/noticias/' + n.id, n.title]),
  // Con la noticia retirada desde el panel, su dirección da 404.
  ...(proxima === noticias[0] && proxima ? [] : [['/noticias/proxima-edicion', proxima?.title ?? NO_ENCONTRADA]]),
  ['/galeria', 'Volver a sentir la montaña'],
  ['/galeria/edicion-2026', 'Volver a sentir la montaña'],
  ['/clasificaciones', 'Clasificaciones'],
  ['/reglamento', 'Reglamento'],
  ['/solidaridad', 'Nuestra razón para correr.'],
  ['/patrocinadores', 'Patrocinadores'],
  ['/contacto', 'asociacionpenasagra@gmail.com'],
  ['/pantallas', 'Todo Peñasagra, pantalla a pantalla.'],
  ['/admin', 'Hola, equipo.'],
  ['/carreras/no-existe', 'Este sendero no está en el mapa.'],
  ['/noticias/no-existe', 'Este sendero no está en el mapa.'],
  ['/no-existe', 'Este sendero no está en el mapa.'],
  ...ADMIN.map((s) => ['/pantallas/admin' + s, 'Vista de diseño']),
];

const limpiarLimites = limpiezaDeLimites();
const browser = await navegador();
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
let comprobadas = 0;
for (const [ruta, previsto] of RUTAS) {
  const esperado = !pantallasActivas && ruta.startsWith('/pantallas') ? NO_ENCONTRADA : previsto;
  const respuesta = await page.goto(base + ruta, { waitUntil: 'networkidle' });
  const estado = respuesta?.status();
  const texto1 = await page.evaluate(() => document.body.innerText);
  await page.reload({ waitUntil: 'networkidle' });
  const texto2 = await page.evaluate(() => document.body.innerText);
  const estadoEsperado = esperado === NO_ENCONTRADA ? 404 : 200;
  if (estado !== estadoEsperado) fallo(`${ruta}: HTTP ${estado} (esperado ${estadoEsperado})`);
  else if (!texto1.includes(esperado)) fallo(`${ruta}: no aparece «${esperado}» al abrir`);
  else if (!texto2.includes(esperado)) fallo(`${ruta}: no aparece «${esperado}» al recargar`);
  else ok(`${ruta} → «${esperado}»`);
  comprobadas++;
}

// Área Peñasagra: [ruta, título (h1) sin sesión]. «perfil» es privada: sin sesión pide acceso.
// Sin `?token=`: la página lo enviaría a la API y contaría en sus límites (este script no escribe).
const AREA = [
  ['/area-penasagra', 'Área Peñasagra'],
  ['/area-penasagra/', 'Área Peñasagra'],
  ['/area-penasagra/acceso', 'Acceder'],
  ['/area-penasagra/registro', 'Crear cuenta'],
  ['/area-penasagra/verificacion', 'Confirma tu correo'],
  ['/area-penasagra/recuperar', 'Recuperar la contraseña'],
  ['/area-penasagra/perfil', 'Acceder'],
  ['/area-penasagra/invitacion', 'Activa tu cuenta'],
  ['/area-penasagra/membresia', 'Acceder'],
  ['/area-penasagra/pagos', 'Acceder'],
  ['/area-penasagra/pagos/resultado', 'Acceder'],
  ['/area-penasagra/pagos/resultado?pago=1&cancelado=1', 'Acceder'],
  ['/area-penasagra/pasaporte', 'Acceder'],
  ['/area-penasagra/pasaporte/vincular', 'Acceder'],
  // Feature 020: la ruta lleva un número; que exista esa quedada lo dice la API, con la sesión.
  ['/area-penasagra/entrenamientos', 'Acceder'],
  ['/area-penasagra/entrenamientos?ver=pasadas', 'Acceder'],
  ['/area-penasagra/entrenamientos/nueva', 'Acceder'],
  ['/area-penasagra/entrenamientos/7', 'Acceder'],
  ['/area-penasagra/entrenamientos/7/editar', 'Acceder'],
  ['/area-penasagra/entrenamientos/rutas', 'Acceder'],
  ['/area-penasagra/entrenamientos/rutas?dificultad=alta&distancia=10-20', 'Acceder'],
  ['/area-penasagra/entrenamientos/rutas/nueva', 'Acceder'],
  ['/area-penasagra/entrenamientos/rutas/7', 'Acceder'],
  ['/area-penasagra/entrenamientos/rutas/7/editar', 'Acceder'],
  // Feature 022.
  ['/area-penasagra/articulos-exclusivos', 'Acceder'],
  ['/area-penasagra/articulos-exclusivos/7', 'Acceder'],
  ['/area-penasagra/pedidos', 'Acceder'],
  ['/area-penasagra/pedidos?desplazamiento=20', 'Acceder'],
  // Feature 023 (contracts/rutas-web.md).
  ['/area-penasagra/comunicaciones/baja', 'Novedades por correo'],
  ['/area-penasagra/comunicaciones/baja?token=prueba', 'Novedades por correo'],
  ['/area-penasagra/asociacion', 'Acceder'],
  ['/area-penasagra/asociacion?ejercicio=2025', 'Acceder'],
  ['/area-penasagra/asociacion/7', 'Acceder'],
];
const AREA_404 = ['/area-penasagra/xyz', '/area-penasagra/index.html', '/area-penasagra/acceso/otra', '/area-penasagra/pagos/otra-cosa', '/area-penasagra/membresia/algo', '/area-penasagra/pagos/resultado/otra', '/area-penasagra/pasaporte/otra-cosa', '/area-penasagra/pasaporte/vincular/otra', '/area-penasagra/entrenamientos/0', '/area-penasagra/entrenamientos/07', '/area-penasagra/entrenamientos/otra-cosa', '/area-penasagra/entrenamientos/7/otra', '/area-penasagra/entrenamientos/nueva/editar', '/area-penasagra/entrenamientos/rutas/0', '/area-penasagra/entrenamientos/rutas/07', '/area-penasagra/entrenamientos/rutas/otra-cosa', '/area-penasagra/entrenamientos/rutas/7/otra', '/area-penasagra/entrenamientos/rutas/nueva/editar', '/area-penasagra/articulos-exclusivos/0', '/area-penasagra/articulos-exclusivos/07', '/area-penasagra/articulos-exclusivos/otra-cosa', '/area-penasagra/articulos-exclusivos/7/otra', '/area-penasagra/articulos-exclusivos/12345678901', '/area-penasagra/pedidos/7', '/area-penasagra/asociacion/0', '/area-penasagra/asociacion/07', '/area-penasagra/asociacion/otra-cosa', '/area-penasagra/asociacion/7/otra', '/area-penasagra/asociacion/12345678901', '/area-penasagra/comunicaciones', '/area-penasagra/comunicaciones/baja/otra'];
const SEGURIDAD = ['content-security-policy', 'strict-transport-security', 'x-content-type-options', 'x-frame-options'];
const titulo = () => page.evaluate(() => document.querySelector('main h1')?.textContent?.trim() ?? '');
for (const [ruta, previsto] of [...AREA, ...AREA_404.map((r) => [r, null])]) {
  const admitida = areaActiva && previsto !== null;
  const respuesta = await page.goto(base + ruta, { waitUntil: 'networkidle' });
  const cabeceras = respuesta?.headers() ?? {};
  const problemas = [];
  if (respuesta?.status() !== (admitida ? 200 : 404)) problemas.push(`HTTP ${respuesta?.status()} (esperado ${admitida ? 200 : 404})`);
  if (cabeceras['referrer-policy'] !== 'no-referrer') problemas.push(`Referrer-Policy «${cabeceras['referrer-policy']}»`);
  const faltan = SEGURIDAD.filter((c) => !cabeceras[c]);
  if (faltan.length) problemas.push(`faltan ${faltan.join(', ')}`);
  if (!(await page.getAttribute('meta[name="robots"]', 'content'))?.includes('noindex')) problemas.push('sin noindex');
  if (admitida) {
    await page.waitForFunction((t) => document.querySelector('main h1')?.textContent?.trim() === t, previsto, { timeout: 10000 }).catch(() => {});
    const t1 = await titulo();
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForFunction((t) => document.querySelector('main h1')?.textContent?.trim() === t, previsto, { timeout: 10000 }).catch(() => {});
    const t2 = await titulo();
    if (t1 !== previsto || t2 !== previsto) problemas.push(`título «${t1}» / «${t2}» (esperado «${previsto}»)`);
  } else if (!(await page.evaluate(() => document.body.innerText)).includes(NO_ENCONTRADA)) problemas.push(`no aparece «${NO_ENCONTRADA}»`);
  if (problemas.length) fallo(`${ruta}: ${problemas.join('; ')}`);
  else ok(`${ruta} → ${admitida ? `«${previsto}», noindex y no-referrer` : '404 «no encontrada» con cabeceras de seguridad y no-referrer'}`);
  comprobadas++;
}
// Verificador (feature 014): un código bien formado pero desconocido abre la página, sin cabecera ni
// pie, con «Membresía no activa»; cualquier otra `/verificar*` da 404 real.
const DESCONOCIDO = 'desconocido'.padEnd(43, 'x');
const CABECERAS_VERIFICADOR = { 'x-robots-tag': 'noindex', 'referrer-policy': 'no-referrer', 'cache-control': 'no-store' };
const VERIFICAR_404 = ['/verificar', '/verificar/', '/verificar/abc', '/verificar/index.html', `/verificar/${DESCONOCIDO}x`, `/verificar/${DESCONOCIDO}/otra`];
for (const ruta of [`/verificar/${DESCONOCIDO}`, ...VERIFICAR_404]) {
  const admitida = areaActiva && !VERIFICAR_404.includes(ruta);
  const respuesta = await page.goto(base + ruta, { waitUntil: 'networkidle' });
  const cabeceras = respuesta?.headers() ?? {};
  const problemas = [];
  if (respuesta?.status() !== (admitida ? 200 : 404)) problemas.push(`HTTP ${respuesta?.status()} (esperado ${admitida ? 200 : 404})`);
  if (cabeceras['referrer-policy'] !== 'no-referrer') problemas.push(`Referrer-Policy «${cabeceras['referrer-policy']}»`);
  const faltan = SEGURIDAD.filter((c) => !cabeceras[c]);
  if (faltan.length) problemas.push(`faltan ${faltan.join(', ')}`);
  if (admitida) {
    const distintas = Object.entries(CABECERAS_VERIFICADOR).filter(([c, v]) => !(cabeceras[c] ?? '').includes(v)).map(([c]) => c);
    if (distintas.length) problemas.push(`sin ${distintas.join(', ')}`);
    await page.waitForFunction(() => document.querySelector('#verificador-titulo')?.textContent === 'Membresía no activa', null, { timeout: 10000 }).catch(() => {});
    const t = await page.evaluate(() => document.querySelector('main h1')?.textContent?.trim() ?? '');
    if (t !== 'Membresía no activa') problemas.push(`título «${t}»`);
    if (await page.$('header.header, footer')) problemas.push('lleva la cabecera o el pie de la web');
  } else if (!(await page.evaluate(() => document.body.innerText)).includes(NO_ENCONTRADA)) problemas.push(`no aparece «${NO_ENCONTRADA}»`);
  if (problemas.length) fallo(`${ruta}: ${problemas.join('; ')}`);
  else ok(`${ruta.replace(DESCONOCIDO, '<43>')} → ${admitida ? '«Membresía no activa», noindex, no-referrer y no-store, sin cabecera ni pie' : '404 «no encontrada» con cabeceras de seguridad y no-referrer'}`);
  comprobadas++;
}
// Feature 012 · T066: un `HEAD` dice lo mismo que su `GET`, sin cuerpo. Daba 200 en las que no existen.
const METODOS = [...RUTAS, ...AREA].map(([ruta]) => ruta).concat(AREA_404, `/verificar/${DESCONOCIDO}`, VERIFICAR_404, '/assets/inexistente.js', '/noticias/no-existe/extra');
const distintas = [];
for (const ruta of METODOS) {
  const [get, head] = await Promise.all(['GET', 'HEAD'].map((method) => fetch(base + ruta, { method, redirect: 'manual' })));
  await get.arrayBuffer();
  if (get.status !== head.status || (await head.arrayBuffer()).byteLength) distintas.push(`${ruta} (GET ${get.status}, HEAD ${head.status})`);
}
if (distintas.length) fallo(`HEAD distinto de GET: ${distintas.join('; ')}`);
else ok(`HEAD responde como GET, sin cuerpo, en ${METODOS.length} rutas`);
comprobadas++;
const escrituras = await Promise.all(['/', '/noticias', '/no-existe', '/admin'].map(async (ruta) => [ruta, (await fetch(base + ruta, { method: 'POST' })).status]));
if (escrituras.some(([, estado]) => estado !== 405)) fallo(`POST a una página: ${escrituras.map((e) => e.join(' ')).join(', ')} (esperado 405)`);
else ok('POST a una página → 405');
comprobadas++;

// Feature 015 · T056 (punto de control del MVP): Mi membresía, el resultado de un pago, el
// inicio del pago (sin Origin ni CSRF, 403) y el aviso de Stripe sin firma: 503 sin
// configuración o 400 con ella, nunca 2xx. Con el área apagada, todas en 404.
// US6: anular un pago sin Origin ni CSRF también da 403, antes de mirar la sesión.
const API_AREA = {
  '/api/area/sesion': 200,
  '/api/admin/area/resumen': 401,
  '/api/area/planes': 401,
  [`/api/area/verificar/${DESCONOCIDO}`]: 200,
  '/api/admin/area/socios': 401,
  '/api/admin/area/planes': 401,
  '/api/area/yo/membresia': 401,
  '/api/area/yo/pagos': 401,
  '/api/area/yo/pagos/1': 401,
  'POST /api/area/yo/checkout': 403,
  'POST /api/area/yo/pagos/1/anular': 403,
  'POST /api/stripe/webhook': [400, 503],
  // Feature 015 · US7: el panel de pagos e incidencias pide la sesión del panel (y Origin al escribir).
  '/api/admin/area/pagos': 401,
  '/api/admin/area/pagos/1': 401,
  '/api/admin/area/pagos/exportar': 401,
  '/api/admin/area/incidencias': 401,
  'POST /api/admin/area/incidencias/1/resolver': 403,
  // Feature 017 · US6 y US7: avisos, ajustes y plantillas, con las mismas condiciones.
  '/api/admin/area/avisos': 401,
  '/api/admin/area/ajustes': 401,
  '/api/admin/area/plantillas': 401,
  '/api/admin/area/plantillas/vencimiento': 401,
  'POST /api/admin/area/avisos/1/reintentar': 403,
  'POST /api/admin/area/socios/1/avisos': 403,
  // Feature 018 · US1 a US3: las ventajas del socio, y las empresas y ventajas del panel.
  '/api/area/yo/ventajas': 401,
  '/api/admin/area/empresas': 401,
  '/api/admin/area/empresas/disponibles': 401,
  '/api/admin/area/ventajas': 401,
  'POST /api/admin/area/empresas': 403,
  'POST /api/admin/area/ventajas': 403,
};
for (const [clave, encendida] of Object.entries(API_AREA)) {
  const [metodo, ruta] = clave.includes(' ') ? clave.split(' ') : ['GET', clave];
  const opciones = metodo === 'POST' ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' } : {};
  const estado = (await fetch(base + ruta, opciones)).status;
  const esperados = areaActiva ? [encendida].flat() : [404];
  if (!esperados.includes(estado)) fallo(`${clave}: HTTP ${estado} (esperado ${esperados.join(' o ')})`);
  else ok(`${clave.replace(DESCONOCIDO, '<43>')} → ${estado}`);
  comprobadas++;
}
await browser.close();
const claves = limpiarLimites();
if (claves) ok(`${claves} claves de límite nuevas borradas`);
console.log(`\n${comprobadas} rutas comprobadas (/pantallas ${pantallasActivas ? 'activas' : 'retiradas'}; área ${areaActiva ? 'encendida' : 'apagada'})`);
