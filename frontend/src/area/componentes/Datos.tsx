/** Los datos de una ficha, rótulo y valor; los vacíos no salen (features 020 y 021). */
import type { ReactNode } from 'react';

export function Datos({ filas }: { filas: [string, ReactNode][] }) {
  return (
    <dl className="area-resultado-datos">
      {filas
        .filter(([, valor]) => valor !== '' && valor !== null)
        .map(([rotulo, valor]) => (
          <div key={rotulo} className="area-dato">
            <dt>{rotulo}</dt>
            <dd>{valor}</dd>
          </div>
        ))}
    </dl>
  );
}
