/**
 * A cuántas personas llegaría un envío ahora mismo, y cuántas quedan fuera y por qué (feature 024 ·
 * US2, FR-012). Lo usan el formulario, mientras se elige, y la confirmación.
 */
import { useEffect, useState } from 'react';
import { RotateCw } from 'lucide-react';
import { pedirPanel, type Resultado } from './lib/api';
import { textoMotivo, textoRecuento, type Prevision } from './lib/envios';

type Leido = { url: string; vez: number; r: Resultado<Prevision> };

/**
 * `r` es nulo mientras se cuenta: nunca se enseña el número de otra elección. Si la sesión ha
 * caducado lo dice aquí, sin sacar a nadie de un formulario a medio escribir.
 */
export function usePrevision(url: string | null) {
  const [leido, setLeido] = useState<Leido | null>(null);
  const [vez, setVez] = useState(0);
  useEffect(() => {
    if (!url) return;
    let vigente = true;
    void pedirPanel<Prevision>(url).then((r) => {
      if (vigente) setLeido({ url, vez, r });
    });
    return () => {
      vigente = false;
    };
  }, [url, vez]);
  return { r: leido && leido.url === url && leido.vez === vez ? leido.r : null, repetir: () => setVez((v) => v + 1) };
}

export default function Recuento({ r, onReintentar }: { r: Resultado<Prevision> | null; onReintentar?: () => void }) {
  return (
    <div className="area-admin-recuento" aria-live="polite">
      {r === null ? (
        <p>Contando a quién le llegaría…</p>
      ) : r.tipo !== 'ok' ? (
        <>
          <p className="area-error-campo">{'mensaje' in r ? r.mensaje : 'No se ha podido contar a quién le llegaría.'}</p>
          <button type="button" className="button secondary" onClick={onReintentar}>
            <RotateCw size={16} aria-hidden="true" /> Volver a contar
          </button>
        </>
      ) : (
        <>
          <p>
            <strong>{textoRecuento(r.datos.destinatarios)}</strong>
          </p>
          {r.datos.excluidos.length > 0 && (
            <>
              <p>Quedan fuera:</p>
              <ul className="area-admin-falta">
                {r.datos.excluidos.map((x) => (
                  <li key={x.motivo}>{textoMotivo(x)}.</li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </div>
  );
}
