// Utilidades compartidas por los scripts de verificación con Playwright.
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

export const ANCHOS = [360, 768, 1024, 1440];

export async function navegador() {
  return chromium.launch();
}

/**
 * Desplaza la página hasta el final para forzar la carga de imágenes `loading="lazy"`. El
 * desplazamiento es instantáneo: con `scroll-behavior: smooth` no llegaría al pie.
 */
export async function cargarTodo(page) {
  await page.evaluate(async () => {
    for (let y = 0; y < document.body.scrollHeight; y += 600) {
      window.scrollTo({ top: y, behavior: 'instant' });
      await new Promise((r) => setTimeout(r, 60));
    }
    window.scrollTo({ top: document.body.scrollHeight, behavior: 'instant' });
    await new Promise((r) => setTimeout(r, 60));
    window.scrollTo({ top: 0, behavior: 'instant' });
  });
  await page.waitForLoadState('networkidle').catch(() => {});
}

export function fallo(mensaje) {
  console.error('FALLO ' + mensaje);
  process.exitCode = 1;
}

export function ok(mensaje) {
  console.log('OK    ' + mensaje);
}

const RAIZ = fileURLToPath(new URL('../..', import.meta.url));
const psqlLocal = (sql) =>
  execFileSync('docker', ['compose', 'exec', '-T', 'db', 'psql', '-U', 'trail', '-At', '-v', 'ON_ERROR_STOP=1', '-c', sql], { cwd: RAIZ, stdio: ['ignore', 'pipe', 'pipe'] })
    .toString()
    .trim();

/**
 * Feature 014 (T094): el verificador del carnet cuenta en `limites_login` cada «Membresía no
 * activa». Anota las claves que hay ahora y devuelve una función que borra las que haya abierto
 * la pasada, y solo esas, en el Docker local. Sin él (otra máquina u otro proyecto de Compose),
 * no borra nada y lo dice.
 */
export function limpiezaDeLimites() {
  let previas = null;
  try {
    previas = new Set(psqlLocal('SELECT clave FROM limites_login').split('\n').filter(Boolean));
  } catch {
    console.log('AVISO sin acceso a la base local: las claves de límite nuevas no se borrarán');
  }
  return () => {
    if (!previas) return 0;
    const nuevas = psqlLocal('SELECT clave FROM limites_login')
      .split('\n')
      .filter((c) => c && !previas.has(c));
    if (nuevas.length) psqlLocal(`DELETE FROM limites_login WHERE clave IN (${nuevas.map((c) => `'${c}'`).join(',')})`);
    return nuevas.length;
  };
}
