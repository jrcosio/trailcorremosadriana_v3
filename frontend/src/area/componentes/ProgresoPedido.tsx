/**
 * En qué punto está un pedido (feature 022, FR-029 y FR-038): sus pasos en orden, con la fecha de los
 * que la tienen. Cada uno dice en palabras si ya se ha hecho: no depende solo del color ni del icono.
 */
import { Check } from 'lucide-react';
import { TEXTOS_ARTICULOS as T, type PasoPedido } from '../lib/articulos';
import { fechaPeninsular } from '../lib/formato';

export default function ProgresoPedido({ pasos }: { pasos: PasoPedido[] }) {
  return (
    <ol className="area-progreso" aria-label={T.progreso}>
      {pasos.map((p) => (
        <li key={p.texto} className={p.hecho ? 'area-progreso-hecho' : undefined} aria-current={p.actual ? 'step' : undefined}>
          <span className="area-progreso-marca" aria-hidden="true">
            {p.hecho && <Check size={14} />}
          </span>
          <span>
            <strong>{p.texto}</strong> <span className="area-oculto">{p.hecho ? T.pasoHecho : T.pasoPendiente}</span>
            {p.en && <time dateTime={p.en}>{fechaPeninsular(p.en)}</time>}
          </span>
        </li>
      ))}
    </ol>
  );
}
