/** Las dos pestañas de Artículos exclusivos (feature 022, R20): el catálogo y mis pedidos. */
import { RUTA_ARTICULOS, RUTA_PEDIDOS, TEXTOS_ARTICULOS as T } from '../lib/articulos';

export default function PestanasArticulos({ actual }: { actual: 'catalogo' | 'pedidos' }) {
  return (
    <div className="area-agenda-cabecera">
      <nav className="area-pestanas" aria-label={T.pestanas}>
        <a href={RUTA_ARTICULOS} aria-current={actual === 'catalogo' ? 'page' : undefined}>
          {T.catalogo}
        </a>
        <a href={RUTA_PEDIDOS} aria-current={actual === 'pedidos' ? 'page' : undefined}>
          {T.misPedidos}
        </a>
      </nav>
    </div>
  );
}
