/**
 * Feature 025: los documentos del área dicen lo mismo que el código.
 * - US10 (FR-033): `DATOS_PERSONALES.md` explica las mismas tablas que `services/inventario.py`.
 * - US7 (FR-028): el archivo de datos propios se llama igual en la pantalla y en el servidor, y cada
 *   acción de la auditoría tiene un nombre que se entiende en el panel.
 * - FR-007: `TRAZABILIDAD.md` tiene cada caso de aceptación, y las pruebas que cita existen.
 * - US3 (FR-015): ningún archivo versionado lleva una clave ni una contraseña de verdad.
 */
import { execFileSync } from 'node:child_process';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { ARCHIVO_DATOS } from '@/area/pantallas/Perfil';
import { nombreAccion } from '@/components/admin/area/lib/formato';

const leer = (ruta: string) => readFileSync(resolve(__dirname, '../..', ruta), 'utf8');

/** Las claves de un diccionario de Python escrito con una entrada por línea. */
function claves(python: string, nombre: string): string[] {
  const cuerpo = python.split(`${nombre}: dict`)[1].split('\n}')[0];
  return [...cuerpo.matchAll(/^ {4}"(\w+)": /gm)].map((m) => m[1]).sort();
}

describe('Inventario de datos personales', () => {
  const python = leer('backend/app/services/inventario.py');
  const documento = leer('docs/socios/DATOS_PERSONALES.md');

  it('explica cada tabla con datos de personas, con sus cinco columnas', () => {
    const filas = [...documento.matchAll(/^\| `(\w+)` \|(.+)\|$/gm)];
    expect(filas.map((f) => f[1]).sort()).toEqual(claves(python, 'CON_DATOS'));
    for (const [, tabla, resto] of filas) {
      const celdas = resto.split(' | ').map((c) => c.trim());
      expect(celdas, tabla).toHaveLength(4);
      expect(celdas.every((c) => c.endsWith('.')), tabla).toBe(true);
    }
  });

  it('nombra las que no los tienen', () => {
    const lista = [...documento.matchAll(/^- `(\w+)`: /gm)].map((m) => m[1]);
    expect(lista.sort()).toEqual(claves(python, 'SIN_DATOS'));
  });

  it('dice los mismos textos y los mismos plazos que el código', () => {
    const plano = python.replace(/"\n\s+"/g, '');
    for (const [, resto] of documento.matchAll(/^\| `\w+` \| (.+) \|$/gm)) {
      for (const celda of resto.split(' | ')) expect(plano).toContain(`"${celda}"`);
    }
    expect(plano).toContain('RASTRO = timedelta(days=30)');
    expect(plano).toContain('REGISTRO_MESES = 13');
    expect(documento).toContain('30 días después de caducar');
    expect(documento).toContain('A los 13 meses');
  });
});

describe('Los nombres que comparten el servidor y las pantallas', () => {
  it('el archivo de datos propios', () => {
    expect(leer('backend/app/services/mis_datos.py')).toContain(`NOMBRE_ARCHIVO = "${ARCHIVO_DATOS.nombre}"`);
  });

  it('cada acción que se registra con su nombre entero', () => {
    const servicios = resolve(__dirname, '../../backend/app/services');
    const acciones = new Set(
      readdirSync(servicios)
        .filter((f) => f.endsWith('.py'))
        .flatMap((f) => [...leer(`backend/app/services/${f}`).matchAll(/"((?:cuenta|socio|anualidad|carnet|pago|incidencia|renovacion|vinculo|vinculos|organizador|quedada|aviso|ajustes|plan)s?\.[a-z_]+)"/g)].map((m) => m[1])),
    );
    const sinNombre = [...acciones].filter((a) => !a.endsWith('.id') && nombreAccion(a) === a);
    expect(acciones.size).toBeGreaterThan(40);
    expect(sinNombre).toEqual([]);
  });
});

describe('Trazabilidad de los casos de aceptación', () => {
  const documento = leer('docs/socios/TRAZABILIDAD.md');
  const filas = [...documento.matchAll(/^\| (?!Caso \|)([^|]+) \| ([^|]+) \| (.+) \|$/gm)];

  it('tiene cada caso del roadmap §4.3, una vez y sin ninguno de más', () => {
    const tabla = leer('docs/socios/ROADMAP.md').split('### 4.3.')[1].split('### 4.4.')[0];
    const casos = [...tabla.matchAll(/^\| (?!Caso \|)([^|]+) \| .+ \|$/gm)].map((m) => m[1]);
    expect(casos.length).toBeGreaterThan(30);
    expect(filas.map((f) => f[1]).sort()).toEqual(casos.sort());
  });

  it('cita solo pruebas que existen', () => {
    const inexistentes: string[] = [];
    for (const [, caso, , pruebas] of filas) {
      const citas = [...pruebas.matchAll(/`([^`]+)`/g)].map((m) => m[1]);
      expect(citas.length, caso).toBeGreaterThan(0);
      for (const cita of citas) {
        const [archivo, nombre] = cita.split('::');
        const ruta = nombre ? `backend/tests/${archivo}` : `frontend/scripts/${archivo}`;
        const existe = existsSync(resolve(__dirname, '../..', ruta));
        if (!existe || (nombre && !new RegExp(`^(async )?def test_${nombre}\\(`, 'm').test(leer(ruta)))) inexistentes.push(`${caso}: ${cita}`);
      }
    }
    expect(inexistentes).toEqual([]);
  });
});

describe('Secretos', () => {
  const raiz = resolve(__dirname, '../..');
  const git = (...args: string[]) => execFileSync('git', args, { cwd: raiz, maxBuffer: 64 * 1024 * 1024 }).toString();

  it('ningún archivo versionado lleva una clave con la forma de las de verdad', () => {
    const FORMAS = [
      /\b[sr]k_live_[A-Za-z0-9]{20,}/, // Stripe, cobros reales; las inventadas de las pruebas son más cortas
      /\b[sr]k_test_[A-Za-z0-9]{40,}/,
      /\bwhsec_[A-Za-z0-9]{32,}/,
      /-----BEGIN [A-Z ]*PRIVATE KEY-----/,
      /\bAKIA[0-9A-Z]{16}\b/,
    ];
    const conClave = git('ls-files', '-z', '--', ':!*.webp', ':!*.png', ':!*.jpg', ':!*.pdf', ':!*.woff2')
      .split('\0')
      .filter((f) => f && existsSync(resolve(raiz, f)))
      .filter((f) => FORMAS.some((forma) => forma.test(readFileSync(resolve(raiz, f), 'utf8'))));
    expect(conClave).toEqual([]);
  });

  it('los archivos de entorno con valores no se versionan', () => {
    const entornos = git('ls-files').split('\n').filter((f) => /(^|\/)\.env/.test(f));
    expect(entornos).toEqual(['.env.example']);
    for (const f of ['.env', '.env.produccion', '.env.stripe-pruebas']) expect(git('check-ignore', f).trim()).toBe(f);
  });
});
