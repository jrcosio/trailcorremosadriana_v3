/**
 * Perfil de altitud de una ruta (feature 021, US6; R14). Un dibujo propio, sin mapa ni servicios de
 * fuera. Las altitudes y la distancia van escritas alrededor y en el resumen: el dibujo no es la
 * única forma de saberlas (FR-026). No lleva coordenadas: son kilómetros y metros (FR-027).
 */
import { textoDesnivel } from '../lib/pasaporte';
import { largoPerfil, TEXTOS_RUTAS as T, textoPerfil, type Perfil } from '../lib/rutas';

const ANCHO = 600;
const ALTO = 160;
/** Aire para que la línea no se corte ni en la cima ni en el valle. */
const MARGEN = 8;

/** La línea y el relleno hasta abajo. Uno llano va a media altura: no hay desnivel que repartir. */
export function trazos(p: Perfil): { linea: string; relleno: string } {
  const largo = p.puntos[p.puntos.length - 1][0] || 1;
  const salto = p.maxima - p.minima;
  const y = (m: number) => (salto ? ALTO - MARGEN - ((m - p.minima) / salto) * (ALTO - 2 * MARGEN) : ALTO / 2);
  const x = (km: number) => ((km / largo) * ANCHO).toFixed(1);
  const linea = p.puntos.map(([km, m], i) => `${i ? 'L' : 'M'}${x(km)} ${y(m).toFixed(1)}`).join('');
  // El primer punto con altitud puede no estar en el kilómetro cero.
  return { linea, relleno: `${linea}V${ALTO}H${x(p.puntos[0][0])}Z` };
}

export default function PerfilAltitud({ perfil: p }: { perfil: Perfil }) {
  const { linea, relleno } = trazos(p);
  const resumen = textoPerfil(p);
  return (
    <figure className="area-altitud">
      <div className="area-altitud-alturas" aria-hidden="true">
        <span>{textoDesnivel(p.maxima)}</span>
        {p.minima !== p.maxima && <span>{textoDesnivel(p.minima)}</span>}
      </div>
      <svg viewBox={`0 0 ${ANCHO} ${ALTO}`} preserveAspectRatio="none" role="img" aria-label={`${T.perfil}: ${resumen}`}>
        <path className="area-altitud-relleno" d={relleno} />
        <path className="area-altitud-linea" d={linea} vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="area-altitud-distancias" aria-hidden="true">
        <span>0 km</span>
        <span>{largoPerfil(p)}</span>
      </div>
      <figcaption>{resumen}</figcaption>
    </figure>
  );
}
