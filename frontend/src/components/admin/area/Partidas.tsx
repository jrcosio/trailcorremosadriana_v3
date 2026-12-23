/**
 * Los conceptos de un resumen económico (feature 023 · US6; FR-028): añadirlos, ordenarlos y
 * quitarlos, con el total al momento. El foco sigue a lo que se acaba de tocar.
 */
import { ArrowDown, ArrowUp, Plus, Trash2 } from 'lucide-react';
import Campo from '@/area/componentes/Campo';
import { importe } from '@/area/lib/asociacion';
import { erroresPartidas, filaNueva, LIMITES, mover, totalDe, type FilaPartida } from './lib/publicaciones';

export const ID_PARTIDAS = 'publicacion-partidas';
const ID_ANADIR = `${ID_PARTIDAS}-anadir`;

/** Lo primero que está mal; si no es de una fila, el botón de añadir. */
export const primeraMala = () => document.querySelector(`#${ID_PARTIDAS} [aria-invalid]`)?.id ?? ID_ANADIR;

type Props = { filas: FilaPartida[]; error?: string; onCambio: (filas: FilaPartida[]) => void };

export default function Partidas({ filas, error, onCambio }: Props) {
  // Los de cada fila salen al enviar y se van según se corrigen.
  const errores = error ? erroresPartidas(filas) : {};
  const enfocar = (id: string) => requestAnimationFrame(() => document.getElementById(id)?.focus());
  const cambiar = (clave: number, cambio: Partial<FilaPartida>) => onCambio(filas.map((f) => (f.clave === clave ? { ...f, ...cambio } : f)));

  function anadir() {
    const nueva = filaNueva(filas);
    onCambio([...filas, nueva]);
    enfocar(`partida-${nueva.clave}-concepto`);
  }
  function quitar(i: number) {
    const quedan = filas.filter((_, j) => j !== i);
    onCambio(quedan);
    const siguiente = quedan[Math.min(i, quedan.length - 1)];
    enfocar(siguiente ? `partida-${siguiente.clave}-quitar` : ID_ANADIR);
  }
  function llevar(i: number, a: number) {
    const f = filas[i];
    onCambio(mover(filas, i, a));
    // En el extremo ese botón se apaga: el foco pasa al contrario.
    const sube = a < i;
    const boton = sube ? (a === 0 ? 'bajar' : 'subir') : a === filas.length - 1 ? 'subir' : 'bajar';
    enfocar(`partida-${f.clave}-${boton}`);
  }

  return (
    <fieldset id={ID_PARTIDAS} className="area-partidas" aria-describedby={error ? `${ID_PARTIDAS}-error` : undefined}>
      <legend>Conceptos</legend>
      <p className="form-help">En qué se ha gastado, tal como lo ha aprobado la asociación. Saldrán en este orden.</p>
      <ol>
        {filas.map((f, i) => {
          const nombre = f.concepto.trim() ? `«${f.concepto.trim()}»` : `el concepto ${i + 1}`;
          const e = errores[f.clave];
          return (
            <li key={f.clave}>
              <Campo id={`partida-${f.clave}-concepto`} etiqueta={`Concepto ${i + 1}`} maxLength={LIMITES.concepto} value={f.concepto} error={e?.concepto} onChange={(ev) => cambiar(f.clave, { concepto: ev.target.value })} />
              <Campo id={`partida-${f.clave}-importe`} etiqueta={`Importe ${i + 1} (€)`} inputMode="decimal" autoComplete="off" value={f.importe} error={e?.importe} onChange={(ev) => cambiar(f.clave, { importe: ev.target.value })} />
              <div className="area-partidas-orden">
                <button id={`partida-${f.clave}-subir`} type="button" disabled={i === 0} aria-label={`Subir ${nombre}`} onClick={() => llevar(i, i - 1)}>
                  <ArrowUp size={17} aria-hidden="true" />
                </button>
                <button id={`partida-${f.clave}-bajar`} type="button" disabled={i === filas.length - 1} aria-label={`Bajar ${nombre}`} onClick={() => llevar(i, i + 1)}>
                  <ArrowDown size={17} aria-hidden="true" />
                </button>
                <button id={`partida-${f.clave}-quitar`} type="button" aria-label={`Quitar ${nombre}`} onClick={() => quitar(i)}>
                  <Trash2 size={17} aria-hidden="true" />
                </button>
              </div>
            </li>
          );
        })}
      </ol>
      {error && (
        <p id={`${ID_PARTIDAS}-error`} className="area-error-campo">
          {error}
        </p>
      )}
      <div className="area-partidas-pie">
        <button id={ID_ANADIR} type="button" className="button secondary" disabled={filas.length >= LIMITES.partidas} onClick={anadir}>
          <Plus size={17} aria-hidden="true" /> Añadir un concepto
        </button>
        <p aria-live="polite">
          Total: <strong>{importe(totalDe(filas))}</strong>
        </p>
      </div>
      {filas.length >= LIMITES.partidas && <p className="form-help">Son {LIMITES.partidas} conceptos como máximo.</p>}
    </fieldset>
  );
}
