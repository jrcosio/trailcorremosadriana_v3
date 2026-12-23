/**
 * Las pestañas de Entrenamientos: las quedadas próximas y pasadas (feature 020) y la biblioteca de
 * rutas (feature 021), esta solo para quien puede consultarla (FR-001).
 */
import { RUTA_PASADAS, RUTA_QUEDADAS, TEXTOS_QUEDADAS as T } from '../lib/quedadas';
import { RUTA_BIBLIOTECA, TEXTOS_RUTAS } from '../lib/rutas';

export type Pestana = 'proximas' | 'pasadas' | 'rutas';

export default function PestanasEntrenamientos({ actual, rutas }: { actual: Pestana; rutas: boolean }) {
  const enlace = (pestana: Pestana, href: string, texto: string) => (
    <a href={href} aria-current={actual === pestana ? 'page' : undefined}>
      {texto}
    </a>
  );
  return (
    <nav className="area-pestanas" aria-label={rutas ? TEXTOS_RUTAS.quedadasYRutas : T.verQuedadas}>
      {enlace('proximas', RUTA_QUEDADAS, T.proximas)}
      {enlace('pasadas', RUTA_PASADAS, T.pasadas)}
      {rutas && enlace('rutas', RUTA_BIBLIOTECA, TEXTOS_RUTAS.rutas)}
    </nav>
  );
}
