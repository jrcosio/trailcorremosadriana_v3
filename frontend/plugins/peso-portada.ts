/**
 * Plugin de Vite (feature 025 · US9; FR-006, SC-009; research R17): lo que descarga la portada.
 *
 * Suma, comprimido, el JavaScript y el CSS de `index.html` con todo lo que importa de forma estática. La
 * construcción falla si pasa del límite o si entra código del Área Peñasagra o del panel, que van en sus
 * propios fragmentos y se piden solo al abrirlos.
 */
import { gzipSync } from 'node:zlib';
import type { Plugin } from 'vite';

/** Lo que pesaba el 2026-12-24 la versión anterior al área (`6c9512e`), medido igual que aquí. */
export const PESO_SIN_AREA = 101_850;
export const PESO_MAXIMO = Math.floor(PESO_SIN_AREA * 1.02);

/** El acceso de la cabecera y del menú y el enlace al Pasaporte: lo único del área que ve cualquiera. */
export const DEL_AREA_EN_LA_PORTADA = ['inicio', 'modulos', 'rotulos', 'sesion'].map((m) => `src/area/lib/${m}.ts`);

export type Pieza = { nombre: string; contenido: string | Uint8Array; importa: string[]; css: string[]; modulos: string[] };

/** La pieza de entrada y las que importa de forma estática, sin repetir. */
export function descargadas(entrada: string, piezas: Map<string, Pieza>): Pieza[] {
  const vistas = new Map<string, Pieza>();
  const pendientes = [entrada];
  while (pendientes.length) {
    const nombre = pendientes.pop() as string;
    const pieza = piezas.get(nombre);
    if (!pieza || vistas.has(nombre)) continue;
    vistas.set(nombre, pieza);
    pendientes.push(...pieza.importa, ...pieza.css);
  }
  return [...vistas.values()];
}

/** El peso y, si algo no vale, por qué. */
export function comprobarPortada(piezas: Pieza[], maximo = PESO_MAXIMO): { peso: number; problemas: string[] } {
  const peso = piezas.reduce((suma, p) => suma + gzipSync(p.contenido, { level: 9 }).length, 0);
  const ajenos = piezas
    .flatMap((p) => p.modulos)
    .map((m) => m.replace(/\\/g, '/').replace(/^.*?\/(?=src\/)/, '').replace(/\?.*$/, ''))
    .filter((m) => /^src\/(area|components\/admin)\//.test(m) && !DEL_AREA_EN_LA_PORTADA.includes(m));
  const problemas = ajenos.map((m) => `la portada descarga ${m}, que no es suyo: cárgalo con «lazy»`);
  if (peso > maximo) problemas.push(`la portada pesa ${peso} B comprimida y el máximo es ${maximo} B`);
  return { peso, problemas };
}

export function pesoPortada(): Plugin {
  return {
    name: 'peso-portada',
    apply: 'build',
    enforce: 'post',
    writeBundle(_, bundle) {
      const piezas = new Map<string, Pieza>();
      let entrada = '';
      for (const [nombre, p] of Object.entries(bundle)) {
        if (p.type === 'asset') piezas.set(nombre, { nombre, contenido: p.source, importa: [], css: [], modulos: [] });
        else {
          piezas.set(nombre, { nombre, contenido: p.code, importa: p.imports, css: [...(p.viteMetadata?.importedCss ?? [])], modulos: Object.keys(p.modules) });
          if (p.isEntry) entrada = nombre;
        }
      }
      const portada = descargadas(entrada, piezas);
      if (portada.length < 2) this.error('No se ha podido medir la portada: faltan su JavaScript o su CSS.');
      const { peso, problemas } = comprobarPortada(portada);
      if (problemas.length) this.error(problemas.join('\n'));
      this.info(`portada: ${peso} B comprimidos de ${PESO_MAXIMO} (${portada.map((p) => p.nombre).join(', ')})`);
    },
  };
}
