/**
 * Feature 025 · US6 (T012): los módulos en el panel. Qué opciones tiene cada uno, qué se confirma al
 * cerrar o pausar y qué se dice en cada sección. El uso real, en `scripts/verificar-area-modulos.mjs`.
 */
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup as pintar } from 'react-dom/server';
import { VistaAvisoModulo } from '@/components/admin/area/AvisoModulo';
import BloqueModulos, { ConfirmarModulos } from '@/components/admin/area/BloqueModulos';
import { formularioDeAjustes, VistaAjustes } from '@/components/admin/area/Ajustes';
import type { AjustesPanel } from '@/components/admin/area/lib/api';
import { avisoDeModulo, conEstado, estadoDe, estadosDe, MODULO_DE_SECCION, MODULOS_PANEL, retiradas, type EstadosModulos } from '@/components/admin/area/lib/modulos';
import { SECCIONES_AREA } from '@/components/admin/area/secciones';
import { TODO_ABIERTO_PANEL as ABIERTO } from './ajustes';

const nada = () => {};
const AJUSTES: AjustesPanel = { ...ABIERTO, dias_aviso: [7], aviso_caducidad: false, horas_alerta: 3, informacion_a_socios: false, horario: { desde: '9:00', hasta: '21:00' }, version: 1, actualizado_en: '2026-12-22T10:00:00Z' };
const bloque = (cambios: Partial<EstadosModulos> = {}) => pintar(<BloqueModulos estados={{ ...ABIERTO, ...cambios }} onCambio={nada} />);
const claves = (cambios: Partial<EstadosModulos>, antes: EstadosModulos = ABIERTO) => retiradas(antes, { ...antes, ...cambios }).map((r) => [r.clave, r.estado]);

describe('el bloque «Módulos» (FR-018)', () => {
  it('es el primero de los ajustes', () => {
    const html = pintar(<VistaAjustes a={AJUSTES} f={formularioDeAjustes(AJUSTES)} />);
    expect(html.match(/<h3[^>]*>([^<]+)/)?.[1]).toBe('Módulos');
  });

  it('cada módulo tiene solo sus estados, explicados', () => {
    const valores = Object.fromEntries(MODULOS_PANEL.map((m) => [m.clave, [...bloque().matchAll(new RegExp(`name="ajustes-${m.clave}"[^>]*value="([a-z]+)"`, 'g'))].map((x) => x[1])]));
    const dos = ['abierto', 'cerrado'];
    const tres = ['abierto', 'pausa', 'cerrado'];
    expect(valores).toEqual({ registro: dos, cuota: dos, ventajas: dos, pasaporte: ['cuentas', 'socios', 'cerrado'], entrenamientos: tres, articulos: tres, asociacion: dos });
    for (const m of MODULOS_PANEL) for (const [, texto] of m.opciones) expect(bloque()).toContain(texto);
  });

  it('marca el estado de cada uno y no pausa un Pasaporte cerrado', () => {
    const html = bloque({ entrenamientos_estado: 'pausa', asociacion_estado: 'cerrado', pasaporte_acceso: 'socios', pasaporte_en_pausa: true });
    const marcados = [...html.matchAll(/type="radio" name="ajustes-([a-z]+)"[^>]*checked="" value="([a-z]+)"/g)].map((m) => m.slice(1).join(':'));
    expect(marcados).toEqual(['registro:abierto', 'cuota:abierto', 'ventajas:abierto', 'pasaporte:socios', 'entrenamientos:pausa', 'articulos:abierto', 'asociacion:cerrado']);
    expect(html).toMatch(/id="ajustes-pasaporte-pausa" checked=""/);
    expect(html).not.toContain('disabled');
    expect(bloque({ pasaporte_acceso: 'cerrado' })).toMatch(/id="ajustes-pasaporte-pausa" disabled=""/);
  });

  it('del servidor solo se toman los estados, y todos', () => {
    expect(estadosDe(AJUSTES)).toEqual(ABIERTO);
    expect(conEstado(ABIERTO, 'cuota', 'cerrado')).toEqual({ ...ABIERTO, cuota_estado: 'cerrado' });
    for (const m of MODULOS_PANEL) expect(estadoDe(ABIERTO, m.clave)).toBe('abierto');
  });
});

describe('qué se confirma antes de guardar (FR-026)', () => {
  it('lo que se cierra o se pone en pausa, y nada más', () => {
    expect(claves({})).toEqual([]);
    expect(claves({ registro_estado: 'cerrado', entrenamientos_estado: 'pausa' })).toEqual([['registro', 'cerrado'], ['entrenamientos', 'pausa']]);
    const cerrado = { ...ABIERTO, entrenamientos_estado: 'cerrado', articulos_estado: 'pausa' } as const;
    expect(claves({ entrenamientos_estado: 'abierto', articulos_estado: 'abierto' }, cerrado)).toEqual([]);
    expect(claves({ articulos_estado: 'cerrado' }, cerrado)).toEqual([['articulos', 'cerrado']]);
  });

  it('el Pasaporte: cerrarlo, pausarlo y lo que no cambia nada', () => {
    expect(claves({ pasaporte_acceso: 'cerrado' })).toEqual([['pasaporte', 'cerrado']]);
    expect(claves({ pasaporte_en_pausa: true })).toEqual([['pasaporte', 'pausa']]);
    expect(claves({ pasaporte_acceso: 'socios' })).toEqual([]);
    expect(claves({ pasaporte_en_pausa: true }, { ...ABIERTO, pasaporte_acceso: 'cerrado' })).toEqual([]);
  });

  it('el diálogo dice a qué afecta cada cambio', () => {
    const cambios = retiradas(ABIERTO, { ...ABIERTO, cuota_estado: 'cerrado', entrenamientos_estado: 'cerrado', articulos_estado: 'pausa' });
    const html = pintar(<ConfirmarModulos cambios={cambios} enviando={false} onConfirmar={nada} onCerrar={nada} />);
    expect(html).toContain('Los pagos empezados y las renovaciones contratadas siguen adelante.');
    expect(html).toContain('Quien ya participa dejará de ver lo suyo. Si es por una incidencia, usa «En pausa».');
    expect(html).toContain('Artículos exclusivos: pasa a «En pausa».');
    expect(html).toMatch(/Cancelar<\/button>.*Aplicar los cambios<\/button>/);
    expect(pintar(<ConfirmarModulos cambios={cambios} enviando onConfirmar={nada} onCerrar={nada} />)).toContain('Guardando…');
    // Cada cierre y cada pausa posibles tienen su explicación.
    const todo = retiradas(ABIERTO, { registro_estado: 'cerrado', cuota_estado: 'cerrado', ventajas_estado: 'cerrado', pasaporte_acceso: 'cuentas', pasaporte_en_pausa: true, entrenamientos_estado: 'pausa', articulos_estado: 'pausa', asociacion_estado: 'cerrado' });
    expect(todo).toHaveLength(MODULOS_PANEL.length);
    expect(todo.every((r) => r.texto.length > 20)).toBe(true);
  });
});

describe('el aviso en cada sección (FR-025)', () => {
  it('las secciones con módulo existen, y ningún módulo se queda sin la suya', () => {
    const rutas = SECCIONES_AREA.map((s) => s.ruta);
    expect(Object.keys(MODULO_DE_SECCION).filter((r) => !(rutas as string[]).includes(r))).toEqual([]);
    expect([...new Set(Object.values(MODULO_DE_SECCION))].sort()).toEqual(MODULOS_PANEL.map((m) => m.clave).sort());
  });

  it('abierto no dice nada; cerrado o en pausa, sí, con el enlace a los ajustes', () => {
    for (const m of MODULOS_PANEL) {
      expect(avisoDeModulo(ABIERTO, m.clave)).toBeNull();
      const cerrado: EstadosModulos = m.clave === 'pasaporte' ? { ...ABIERTO, pasaporte_acceso: 'cerrado' } : conEstado(ABIERTO, m.clave, 'cerrado');
      const html = pintar(<VistaAvisoModulo estados={cerrado} clave={m.clave} />);
      expect(html).toContain(m.aviso.cerrado);
      expect(html).toContain('href="/admin/area-penasagra/ajustes#modulos"');
      expect(Boolean(m.aviso.pausa)).toBe(m.clave === 'pasaporte' || m.opciones.some(([e]) => e === 'pausa'));
    }
    expect(pintar(<VistaAvisoModulo estados={{ ...ABIERTO, pasaporte_en_pausa: true }} clave="pasaporte" />)).toContain('en pausa');
    expect(pintar(<VistaAvisoModulo estados={ABIERTO} clave="cuota" />)).toBe('');
  });
});
