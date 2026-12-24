/** Feature 025 · US9 (FR-006, SC-009): la portada no descarga el área ni el panel y no engorda. */
import { randomBytes } from 'node:crypto';
import { describe, expect, it } from 'vitest';
import { comprobarPortada, descargadas, PESO_MAXIMO, type Pieza } from '../plugins/peso-portada';

const pieza = (nombre: string, resto: Partial<Pieza> = {}): [string, Pieza] => [nombre, { nombre, contenido: '', importa: [], css: [], modulos: [], ...resto }];
const APP = '/app/frontend/src';

describe('Peso de la portada', () => {
  it('cuenta la entrada, lo que importa y sus estilos, una sola vez; lo diferido, no', () => {
    const piezas = new Map([
      pieza('entrada.js', { importa: ['comun.js', 'react.js'], css: ['web.css'] }),
      pieza('comun.js', { importa: ['react.js', 'entrada.js'] }),
      pieza('react.js'),
      pieza('web.css'),
      pieza('Area.js'), // solo se importa con «lazy»
    ]);
    expect(descargadas('entrada.js', piezas).map((p) => p.nombre).sort()).toEqual(['comun.js', 'entrada.js', 'react.js', 'web.css']);
  });

  it('admite el acceso de la cabecera y rechaza el resto del área y el panel', () => {
    const con = (...modulos: string[]) => comprobarPortada([pieza('e.js', { modulos: modulos.map((m) => `${APP}/${m}`) })[1]]).problemas;
    expect(con('components/Site.tsx', 'area/lib/sesion.ts', 'area/lib/rotulos.ts')).toEqual([]);
    expect(con('area/Area.tsx')).toHaveLength(1);
    expect(con('components/admin/Admin.tsx', 'area/lib/pagos.ts?x')).toHaveLength(2);
    expect(con('area/pantallas/Perfil.tsx')[0]).toContain('src/area/pantallas/Perfil.tsx');
  });

  it('falla si pasa del máximo', () => {
    const de = (bytes: number) => comprobarPortada([pieza('e.js', { contenido: randomBytes(bytes) })[1]]);
    expect(de(PESO_MAXIMO - 1000).problemas).toEqual([]);
    expect(de(PESO_MAXIMO + 1000).problemas[0]).toContain(`el máximo es ${PESO_MAXIMO} B`);
  });
});
