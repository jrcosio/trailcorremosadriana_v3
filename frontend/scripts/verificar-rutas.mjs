// Verifica todas las rutas de FR-001: estado HTTP y pantalla esperada al abrir y al recargar.
// Desde la feature 011 las rutas inexistentes responden 404 real (DISCREPANCIAS U4).
// Feature 013 (T103): rutas del Área Peñasagra según AREA_ACTIVA (contracts/rutas-web.md): las
// admitidas, 200 con noindex y Referrer-Policy no-referrer; cualquier otra, 404 con las cabeceras
// de seguridad. Con el área apagada, todas 404.
// Uso: node scripts/verificar-rutas.mjs [url-base]
import { fallo, navegador, ok } from './comun.mjs';

const base = process.argv[2] ?? 'http://localhost:8080';
// /pantallas solo existe con PANTALLAS=si (revisión local, decisión P5); si no, 404 real.
const pantallasActivas = (await fetch(base + '/pantallas')).status === 200;
const areaActiva = (await fetch(base + '/api/area/sesion')).status === 200;
const NO_ENCONTRADA = 'Este sendero no está en el mapa.';
const ADMIN = ['/area-penasagra', '/area-penasagra/cuentas', '/area-penasagra/auditoria', '', '/noticias', '/noticias/nuevo', '/noticias/proxima-edicion', '/clasificaciones', '/clasificaciones/nuevo', '/galeria', '/galeria/nuevo', '/galeria/edicion-2026', '/recorridos', '/recorridos/nuevo', '/recorridos/trail-27k', '/patrocinadores', '/patrocinadores/nuevo', '/colaboradores', '/colaboradores/nuevo', '/inscripciones', '/evento', '/reglamento', '/ajustes'];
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
  ['/noticias', 'Peñasagra 2027'],
  ['/noticias/proxima-edicion', 'Peñasagra 2027 ya está en el horizonte'],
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
];
const AREA_404 = ['/area-penasagra/xyz', '/area-penasagra/index.html', '/area-penasagra/acceso/otra'];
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
for (const ruta of ['/api/area/sesion', '/api/admin/area/resumen']) {
  const estado = (await fetch(base + ruta)).status;
  const esperado = areaActiva ? (ruta.includes('/admin/') ? 401 : 200) : 404;
  if (estado !== esperado) fallo(`${ruta}: HTTP ${estado} (esperado ${esperado})`);
  else ok(`${ruta} → ${estado}`);
  comprobadas++;
}
await browser.close();
console.log(`\n${comprobadas} rutas comprobadas (/pantallas ${pantallasActivas ? 'activas' : 'retiradas'}; área ${areaActiva ? 'encendida' : 'apagada'})`);
