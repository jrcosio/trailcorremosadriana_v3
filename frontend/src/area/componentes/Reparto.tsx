/**
 * El destino de las aportaciones de un ejercicio (feature 023, US5; FR-026, R14): la tabla lo dice
 * todo y es la leyenda del anillo, que solo la acompaña. Cada concepto se reconoce por su número, no
 * solo por el color.
 */
import { importe, repartir, TEXTOS_ASOCIACION as T, type Partida, type TramoReparto } from '../lib/asociacion';

const CENTRO = 100;
const FUERA = 98;
const DENTRO = 56;

const punto = (vuelta: number, radio: number) => {
  const angulo = vuelta * 2 * Math.PI;
  return `${(CENTRO + radio * Math.sin(angulo)).toFixed(2)} ${(CENTRO - radio * Math.cos(angulo)).toFixed(2)}`;
};

/** Un trozo de anillo, desde las doce y como las agujas del reloj. */
export function arco({ desde, hasta }: Pick<TramoReparto, 'desde' | 'hasta'>): string {
  const largo = hasta - desde > 0.5 ? 1 : 0;
  return `M${punto(desde, FUERA)}A${FUERA} ${FUERA} 0 ${largo} 1 ${punto(hasta, FUERA)}L${punto(hasta, DENTRO)}A${DENTRO} ${DENTRO} 0 ${largo} 0 ${punto(desde, DENTRO)}Z`;
}

function Anillo({ tramos }: { tramos: TramoReparto[] }) {
  return (
    <svg className="area-reparto-anillo" viewBox="0 0 200 200" aria-hidden="true" focusable="false">
      {tramos.map((t) => (
        <path key={t.grupo} className={`area-reparto-${t.grupo}`} d={arco(t)} />
      ))}
      {tramos
        .filter((t) => t.conNumero)
        .map((t) => {
          const [x, y] = punto((t.desde + t.hasta) / 2, (FUERA + DENTRO) / 2).split(' ');
          return (
            <text key={t.grupo} x={x} y={y} textAnchor="middle" dominantBaseline="central">
              {t.grupo}
            </text>
          );
        })}
    </svg>
  );
}

export default function Reparto({ partidas, titulo }: { partidas: Partida[]; titulo: string }) {
  const { filas, tramos, total, aproximado, agrupado } = repartir(partidas);
  const conAnillo = tramos.length > 0;
  return (
    <div className={`area-reparto${conAnillo ? '' : ' area-reparto-sin-anillo'}`}>
      {conAnillo && <Anillo tramos={tramos} />}
      <div className="area-reparto-datos">
        <table>
          <caption className="area-oculto">{titulo}</caption>
          <thead>
            <tr>
              <th scope="col">{T.concepto}</th>
              <th scope="col">{T.importe}</th>
              <th scope="col">{T.porcentaje}</th>
            </tr>
          </thead>
          <tbody>
            {filas.map((f) => (
              <tr key={f.concepto}>
                <th scope="row">
                  <span className="area-reparto-concepto">
                    {conAnillo && (
                      <span className={`area-reparto-marca${f.grupo ? ` area-reparto-${f.grupo}` : ''}`} aria-hidden="true">
                        {f.grupo}
                      </span>
                    )}
                    <span>{f.concepto}</span>
                  </span>
                </th>
                <td>{importe(f.importe_centimos)}</td>
                <td>{f.porcentaje}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">{T.total}</th>
              <td>{importe(total)}</td>
              <td>{total ? '100 %' : ''}</td>
            </tr>
          </tfoot>
        </table>
        {agrupado && <p className="form-help">{T.agrupados}</p>}
        {aproximado && <p className="form-help">{T.aproximados}</p>}
      </div>
    </div>
  );
}
