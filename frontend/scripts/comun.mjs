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

// Borra, dentro de `api`, las claves que recibe si nada las usa; escribe las que conserva.
const BORRAR_SUBIDAS = `
import sys
from sqlalchemy import delete
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.db import get_engine
from app.models import Archivo
from app.services.archivos import claves_referenciadas
from app.storage import crear_almacenamiento
almacen = crear_almacenamiento(get_settings())
with Session(get_engine()) as db:
    usadas = claves_referenciadas(db)
    libres = [c for c in sys.argv[1:] if c not in usadas]
    db.execute(delete(Archivo).where(Archivo.clave.in_(libres)))
    db.commit()
for clave in libres:
    almacen.borrar(clave)
print(*[c for c in sys.argv[1:] if c in usadas])
`;

/**
 * Feature 012 (T068): anota lo que se sube en ese contexto del navegador y devuelve una función que lo
 * retira de la base y del almacenamiento. Solo toca las subidas de la propia pasada y conserva, con
 * un fallo, las que algo use todavía: serían datos sin restaurar.
 */
export function limpiezaDeSubidas(contexto) {
  const respuestas = [];
  contexto.on('response', (r) => {
    if (r.request().method() === 'POST' && new URL(r.url()).pathname === '/api/upload' && r.ok()) respuestas.push(r.json().catch(() => null));
  });
  return async () => {
    const claves = (await Promise.all(respuestas.splice(0))).map((j) => String(j?.url ?? '').replace('/media/', '')).filter((c) => /^[0-9a-f]{32}\.\w+$/.test(c));
    if (!claves.length) return;
    let usadas;
    try {
      usadas = execFileSync('docker', ['compose', 'exec', '-T', 'api', 'python', '-c', BORRAR_SUBIDAS, ...claves], { cwd: RAIZ, stdio: ['ignore', 'pipe', 'pipe'] }).toString().trim();
    } catch {
      return fallo(`no se han podido retirar los archivos subidos: ${claves.join(', ')}`);
    }
    if (usadas) fallo(`archivos subidos que siguen en uso: ${usadas}`);
    else ok(`archivos subidos retirados: ${claves.length}`);
  };
}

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

/**
 * Feature 025 (P46): al instalar, varios módulos del área nacen cerrados. Abre los que necesita el
 * verificador y, al terminar el proceso, también si falla, deja cada uno como estaba. Solo toca los que
 * no están abiertos, y ni la versión ni la fecha de los ajustes. Se llama antes de anotar el estado
 * previo. Con varios verificadores a la vez hay que abrirlos antes: el primero en acabar los cerraría.
 */
export function abrirModulos(...claves) {
  // El Pasaporte guarda a quién se abre y, aparte, si está en pausa.
  const abiertos = claves.flatMap((c) => (c === 'pasaporte' ? [['pasaporte_acceso', 'cuentas'], ['pasaporte_en_pausa', 'false']] : [[`${c}_estado`, 'abierto']]));
  const estados = psqlLocal(`SELECT ${abiertos.map(([c]) => `${c}::text`).join(', ')} FROM ajustes_area`).split('|');
  const cerrados = abiertos.map(([c, abierto], i) => [c, abierto, estados[i]]).filter(([, abierto, estado]) => estado !== abierto);
  if (!cerrados.length) return;
  const poner = (cual) => psqlLocal(`UPDATE ajustes_area SET ${cerrados.map((c) => `${c[0]} = '${c[cual]}'`).join(', ')}`);
  poner(1);
  process.on('exit', () => poner(2));
  for (const aviso of ['SIGINT', 'SIGTERM']) process.on(aviso, () => process.exit(1));
}
