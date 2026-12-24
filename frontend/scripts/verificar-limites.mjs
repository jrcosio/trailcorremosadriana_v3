// Feature 025 · US3: tamaño máximo de lo que se envía a la API, a través de Caddy (revisión de seguridad,
// specs/025-cierre-area/research.md R12).
// Uso (desde frontend/, con Compose en marcha): node scripts/verificar-limites.mjs [url-base]
//
// No necesita cuenta ni guarda nada: lo que cabe llega a la API, que lo rechaza por falta de sesión o de
// firma (o con un 503 si los pagos no están configurados); lo que no cabe es un 413 en JSON y en español, con y sin tamaño declarado (`Content-Length`).
import http from 'node:http';
import https from 'node:https';
import { fallo, ok } from './comun.mjs';

const base = new URL(process.argv[2] ?? 'http://localhost:8080');
const KB = 1000;
const MB = 1000 * KB;
const TROZO = Buffer.alloc(64 * 1024, 'a');
const ARCHIVO = 'Máximo 10 MB por archivo.';
const GENERAL = 'Lo que envías ocupa demasiado. Acórtalo e inténtalo de nuevo.';

/** Envía `total` bytes. Si el servidor responde antes de terminar, deja de escribir y se queda con eso. */
function enviar(ruta, total, { declarado, tipo = 'application/json' }) {
  return new Promise((resolver) => {
    const cliente = base.protocol === 'https:' ? https : http;
    const headers = { 'Content-Type': tipo, Origin: base.origin, ...(declarado ? { 'Content-Length': total } : { 'Transfer-Encoding': 'chunked' }) };
    let respondida = false;
    const p = cliente.request(new URL(ruta, base), { method: 'POST', headers, rejectUnauthorized: false, agent: false }, (r) => {
      respondida = true;
      const partes = [];
      const fin = () => resolver({ estado: r.statusCode, tipo: r.headers['content-type'] ?? '', cache: r.headers['cache-control'] ?? '', nosniff: r.headers['x-content-type-options'] ?? '', cuerpo: Buffer.concat(partes).toString() });
      r.on('data', (d) => partes.push(d)).on('end', fin).on('error', fin);
    });
    p.on('error', (e) => respondida || resolver({ estado: 0, tipo: '', cache: '', nosniff: '', cuerpo: String(e.code ?? e) }));
    let faltan = total;
    const escribir = () => {
      while (faltan > 0 && !respondida && !p.destroyed) {
        const n = Math.min(faltan, TROZO.length);
        faltan -= n;
        if (!p.write(n === TROZO.length ? TROZO : TROZO.subarray(0, n))) return p.once('drain', escribir);
      }
      p.end();
    };
    escribir();
  });
}

// `cabe` y `sobra` quedan a los dos lados del máximo de cada grupo.
const GRUPOS = [
  { nombre: 'formularios del área (512 KB)', rutas: ['/api/area/cuentas', '/api/area/sesion', '/api/area/quedadas', '/api/login'], cabe: 500 * KB, sobra: 530 * KB, mensaje: GENERAL },
  { nombre: 'avisos de Stripe (la API corta en 256 KiB)', rutas: ['/api/stripe/webhook'], cabe: 200 * KB, sobra: 530 * KB, mensaje: null },
  { nombre: 'panel (5 MB)', rutas: ['/api/admin/clasificaciones/vista-previa', '/api/admin/area/ventajas'], cabe: 4.9 * MB, sobra: 5.2 * MB, mensaje: GENERAL },
  { nombre: 'subidas (11 MB)', rutas: ['/api/upload', '/api/area/archivos', '/api/admin/area/archivos'], cabe: 9 * MB, sobra: 12 * MB, mensaje: ARCHIVO, tipo: 'multipart/form-data; boundary=x' },
];

for (const g of GRUPOS) {
  const mal = [];
  const estados = new Set();
  const casos = g.rutas.flatMap((ruta) => [true, false].map((declarado) => ({ ruta, declarado })));
  await Promise.all(
    casos.map(async ({ ruta, declarado }) => {
      const que = `${ruta}${declarado ? '' : ' sin tamaño declarado'}`;
      const dentro = await enviar(ruta, g.cabe, { declarado, tipo: g.tipo });
      estados.add(dentro.estado);
      // 502 y 504 los pondría Caddy si la API se cayera; 404 y 405 dirían que la ruta ya no es esa.
      if (![400, 401, 403, 503].includes(dentro.estado) || (dentro.estado === 503 && !dentro.cuerpo.includes('Los pagos'))) mal.push(`${que}: lo que cabe da ${dentro.estado} ${dentro.cuerpo.slice(0, 80)}`);
      const fuera = await enviar(ruta, g.sobra, { declarado, tipo: g.tipo });
      let error = '';
      try {
        error = JSON.parse(fuera.cuerpo).error;
      } catch {
        error = `(sin JSON) ${fuera.cuerpo.slice(0, 80)}`;
      }
      // Sin sesión, la API puede contestar antes de leerlo entero: también vale, no lo ha guardado en memoria.
      const antes = [401, 403].includes(fuera.estado) && g.mensaje === ARCHIVO;
      if (!antes && (fuera.estado !== 413 || (g.mensaje && error !== g.mensaje))) mal.push(`${que}: lo que sobra da ${fuera.estado} «${error}»`);
      if (!fuera.tipo.includes('json') || fuera.nosniff !== 'nosniff') mal.push(`${que}: respuesta ${fuera.tipo || 'sin tipo'}, nosniff «${fuera.nosniff}»`);
    }),
  );
  if (mal.length) fallo(`${g.nombre}: ${mal.join(' | ')}`);
  else ok(`${g.nombre}: lo que cabe llega a la API (${[...estados].join(', ')}) y lo que sobra se rechaza en español, en ${casos.length} casos`);
}

// Después de tanto envío, la API sigue atendiendo.
const vivo = await fetch(new URL('/api/ready', base)).then((r) => r.status, (e) => String(e));
if (vivo !== 200) fallo(`la API no responde después: ${vivo}`);
else ok('la API sigue atendiendo después');
