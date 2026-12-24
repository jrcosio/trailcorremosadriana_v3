/**
 * Feature 025: los documentos del área dicen lo mismo que el código.
 * - US10 (FR-033): `DATOS_PERSONALES.md` explica las mismas tablas que `services/inventario.py`.
 */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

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
