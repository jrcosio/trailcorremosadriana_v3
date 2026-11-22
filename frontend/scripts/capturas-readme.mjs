// Capturas del README: genera las imágenes de `docs/img/readme/` a partir de la web local.
// 1. Captura la web y el panel con Playwright en `capturas/readme/` (carpeta ignorada por Git).
// 2. Monta cada captura en un marco de navegador o de móvil sobre el verde de la paleta y guarda
//    el resultado en JPEG.
// Protección de datos: los nombres y clubes de las clasificaciones salen difuminados, porque son
// datos personales y no se publican en el repositorio. En el panel, ninguna escritura llega al
// servidor.
// Uso (desde frontend/, con Docker Compose en marcha y la base con los datos aprobados):
//   ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/capturas-readme.mjs [url-base]
import { mkdirSync, writeFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { cargarTodo, navegador } from './comun.mjs';

const base = process.argv[2] ?? 'http://localhost:8080';
const usuario = process.env.ADMIN_USUARIO;
const password = process.env.ADMIN_PASSWORD;
if (!usuario || !password) {
  console.error('Define ADMIN_USUARIO y ADMIN_PASSWORD (las capturas del panel necesitan sesión).');
  process.exit(2);
}
const CRUDAS = fileURLToPath(new URL('../capturas/readme/', import.meta.url));
const SALIDA = fileURLToPath(new URL('../../docs/img/readme/', import.meta.url));
mkdirSync(CRUDAS, { recursive: true });
mkdirSync(SALIDA, { recursive: true });

const ESCRITORIO = { width: 1440, height: 900, deviceScaleFactor: 2 };
const MOVIL = { width: 390, height: 844, deviceScaleFactor: 3 };

/**
 * Oculta las columnas «Participante» y «Club» de todas las tablas de clasificación: cada letra se
 * sustituye por otra al azar y después se difumina, así que la imagen no contiene ningún nombre
 * real aunque se intente enfocar.
 */
const difuminarPersonas = () => {
  const letras = 'abcdefghijlmnoprstuvz';
  const azar = (c) => (/\p{L}/u.test(c) ? letras[Math.floor(Math.random() * letras.length)] : c);
  for (const tabla of document.querySelectorAll('table')) {
    const cabeceras = [...tabla.querySelectorAll('thead th')].map((th) => th.textContent.trim());
    const columnas = ['Participante', 'Club'].map((n) => cabeceras.indexOf(n)).filter((i) => i >= 0);
    for (const fila of tabla.querySelectorAll('tbody tr')) {
      for (const i of columnas) {
        const celda = fila.children[i];
        const objetivo = celda.querySelector('strong') ?? celda;
        const textos = document.createTreeWalker(objetivo, NodeFilter.SHOW_TEXT);
        while (textos.nextNode()) textos.currentNode.data = [...textos.currentNode.data].map(azar).join('');
        objetivo.style.filter = 'blur(5px)';
      }
    }
  }
};

const browser = await navegador();

async function capturar(nombre, ruta, ventana, { difuminar = false } = {}) {
  const { width, height, deviceScaleFactor } = ventana;
  const contexto = await browser.newContext({ viewport: { width, height }, deviceScaleFactor });
  const page = await contexto.newPage();
  await page.goto(base + ruta, { waitUntil: 'networkidle' });
  await cargarTodo(page);
  await page.evaluate(() => document.fonts.ready);
  if (difuminar) await page.evaluate(difuminarPersonas);
  await page.screenshot({ path: `${CRUDAS}${nombre}.png`, fullPage: true });
  await contexto.close();
}

await capturar('inicio', '/', ESCRITORIO);
await capturar('carrera', '/carreras/trail-27k', ESCRITORIO);
await capturar('clasificaciones', '/clasificaciones/2026', ESCRITORIO, { difuminar: true });
await capturar('galeria', '/galeria', ESCRITORIO);
await capturar('solidaridad', '/solidaridad', ESCRITORIO);
await capturar('m-inicio', '/', MOVIL);
await capturar('m-clasificaciones', '/clasificaciones/2026', MOVIL, { difuminar: true });
await capturar('m-carrera', '/carreras/trail-27k', MOVIL);

// Panel: solo lecturas, inicio y cierre de sesión llegan al servidor.
{
  const contexto = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const page = await contexto.newPage();
  await page.route('**/api/**', (ruta) => {
    const peticion = ruta.request();
    const sesion = /\/api\/(login|logout)$/.test(new URL(peticion.url()).pathname);
    return peticion.method() === 'GET' || sesion ? ruta.continue() : ruta.abort();
  });
  await page.goto(base + '/admin', { waitUntil: 'networkidle' });
  await page.fill('input[name="username"]', usuario);
  await page.fill('input[name="password"]', password);
  await page.click('button[type="submit"]');
  await page.waitForSelector('.admin-sidebar nav a');
  await page.waitForLoadState('networkidle');
  await page.screenshot({ path: `${CRUDAS}panel.png` });
  await page.goto(base + '/admin/clasificaciones', { waitUntil: 'networkidle' });
  await page.screenshot({ path: `${CRUDAS}panel-clasificaciones.png` });
  await contexto.close();
}

// --- Composición ---------------------------------------------------------------------------

const ESTILO = `
  * { box-sizing: border-box; margin: 0; }
  body { background: #10241e; }
  .lienzo { position: relative; overflow: hidden;
    background:
      radial-gradient(circle at 88% 8%, rgba(220, 101, 55, .38), transparent 42%),
      radial-gradient(circle at 6% 100%, rgba(237, 131, 78, .16), transparent 38%),
      linear-gradient(140deg, #10241e 0%, #172e28 55%, #1e3b33 100%); }
  .ventana { position: absolute; border-radius: 12px; overflow: hidden; background: #fff;
    box-shadow: 0 40px 90px rgba(0, 0, 0, .5), 0 0 0 1px rgba(255, 255, 255, .08); }
  .barra { height: 40px; background: #e8edea; display: flex; align-items: center; gap: 8px;
    padding: 0 16px; border-bottom: 1px solid #d5ddd8; }
  .punto { width: 12px; height: 12px; border-radius: 50%; }
  .url { margin-left: 18px; width: 440px; height: 26px; border-radius: 13px; background: #fff;
    display: flex; align-items: center; gap: 7px; padding: 0 14px; color: #44524b;
    font: 500 13px -apple-system, 'Helvetica Neue', Arial, sans-serif; }
  .pantalla { background-repeat: no-repeat; background-size: 100% auto; }
  .movil { position: absolute; border-radius: 48px; padding: 11px; background: #0b100e;
    box-shadow: 0 40px 80px rgba(0, 0, 0, .55), inset 0 0 0 2px #2c3631, 0 0 0 1px rgba(255, 255, 255, .06); }
  .vidrio { border-radius: 38px; overflow: hidden; background: #fff; }
  .estado { height: 44px; display: flex; align-items: center; justify-content: space-between;
    padding: 4px 26px 0 30px; color: #172e28; font: 600 14px -apple-system, 'Helvetica Neue', Arial, sans-serif; }
  .isla { position: absolute; top: 22px; left: 50%; width: 92px; height: 26px; margin-left: -46px;
    border-radius: 14px; background: #0b100e; }
`;
const CANDADO = '<svg width="11" height="12" viewBox="0 0 11 12"><rect x="1" y="5" width="9" height="7" rx="1.5" fill="#5d6b64"/><path d="M3 5V3.6a2.5 2.5 0 0 1 5 0V5" fill="none" stroke="#5d6b64" stroke-width="1.4"/></svg>';

/** Ventana de navegador con `alto` px CSS de la captura `img` (1440 px de ancho) desde `desde`. */
function ventana({ img, ruta, x, y, ancho, alto = 860, desde = 0 }) {
  const escala = ancho / 1440;
  return `<div class="ventana" style="left:${x}px;top:${y}px;width:${ancho}px">
    <div class="barra"><span class="punto" style="background:#ff5f57"></span><span class="punto" style="background:#febc2e"></span><span class="punto" style="background:#28c840"></span>
      <span class="url">${CANDADO}trailpeñasagra.com${ruta}</span></div>
    <div class="pantalla" style="height:${Math.round(alto * escala)}px;background-image:url(${img}.png);background-position:0 ${-Math.round(desde * escala)}px"></div>
  </div>`;
}

const ICONOS = '<svg width="62" height="12" viewBox="0 0 62 12" fill="#172e28"><rect x="0" y="8" width="3" height="4" rx="1"/><rect x="5" y="5.5" width="3" height="6.5" rx="1"/><rect x="10" y="3" width="3" height="9" rx="1"/><rect x="15" y="0.5" width="3" height="11.5" rx="1"/><path d="M30 3.2a9 9 0 0 1 11.6 0l-1.4 1.5a7 7 0 0 0-8.8 0zm2.6 2.8a5.2 5.2 0 0 1 6.4 0l-1.5 1.6a3 3 0 0 0-3.4 0zm3.2 2.8 1.6 1.7-1.6 1.6-1.6-1.6z"/><rect x="45.5" y="1" width="14" height="10" rx="2.6" fill="none" stroke="#172e28" opacity=".45"/><rect x="47" y="2.5" width="11" height="7" rx="1.4"/><rect x="60.3" y="4" width="1.5" height="4" rx=".7" opacity=".45"/></svg>';

/** Móvil con barra de estado y la captura `img` (390 px de ancho) desde `desde`. */
function movil({ img, x, y, ancho = 300, desde = 0 }) {
  const interior = ancho - 22;
  const escala = interior / 390;
  return `<div class="movil" style="left:${x}px;top:${y}px;width:${ancho}px">
    <div class="vidrio"><div class="estado"><span>9:41</span>${ICONOS}</div>
    <div class="pantalla" style="height:${Math.round(844 * escala) - 44}px;background-image:url(${img}.png);background-position:0 ${-Math.round(desde * escala)}px"></div></div>
    <span class="isla"></span>
  </div>`;
}

async function componer(nombre, ancho, alto, contenido) {
  const html = `${CRUDAS}${nombre}.html`;
  writeFileSync(html, `<!doctype html><meta charset="utf-8"><style>${ESTILO}</style><div class="lienzo" style="width:${ancho}px;height:${alto}px">${contenido}</div>`);
  const contexto = await browser.newContext({ viewport: { width: ancho, height: alto }, deviceScaleFactor: 1.25 });
  const page = await contexto.newPage();
  await page.goto(pathToFileURL(html).href, { waitUntil: 'load' });
  await page.locator('.lienzo').screenshot({ path: `${SALIDA}${nombre}.jpg`, type: 'jpeg', quality: 84 });
  await contexto.close();
  console.log(`docs/img/readme/${nombre}.jpg`);
}

// Portada: el inicio en escritorio con el móvil delante.
await componer('portada', 1600, 862, ventana({ img: 'inicio', ruta: '', x: 56, y: 56, ancho: 1250, alto: 817 }) + movil({ img: 'm-inicio', x: 1236, y: 204, ancho: 290 }));

// Una ventana por pantalla, con el mismo encuadre para la tabla del README.
const PANTALLAS = [
  ['carrera', '/carreras/trail-27k', 0],
  ['clasificaciones', '/clasificaciones/2026', 580],
  ['galeria', '/galeria', 0],
  ['solidaridad', '/solidaridad', 0],
  ['panel', '/admin', 0],
  ['panel-clasificaciones', '/admin/clasificaciones', 0],
];
for (const [img, ruta, desde] of PANTALLAS) {
  await componer(img, 1600, 1040, ventana({ img, ruta, x: 56, y: 56, ancho: 1488, alto: 860, desde }));
}

// Tres móviles: inicio, clasificación con el podio y ficha de una prueba.
await componer('moviles', 1600, 900, [
  movil({ img: 'm-inicio', x: 260, y: 150 }),
  movil({ img: 'm-clasificaciones', x: 650, y: 110, desde: 545 }),
  movil({ img: 'm-carrera', x: 1040, y: 150 }),
].join(''));

await browser.close();
