/** Los dos filtros de la biblioteca (feature 021, FR-004): en la pantalla y en el selector. */
import type { ReactNode } from 'react';
import { DIFICULTADES, type Dificultad } from '../lib/quedadas';
import { hayFiltro, TEXTOS_RUTAS as T, TRAMOS, type FiltrosRutas as Filtros, type Tramo } from '../lib/rutas';
import { Selector } from './Campo';

type Props = { id: string; filtros: Filtros; onCambiar?: (f: Filtros) => void; children?: ReactNode };

export default function FiltrosRutas({ id, filtros, onCambiar, children }: Props) {
  return (
    <div className="area-rutas-filtros" role="group" aria-label={T.filtrar}>
      <Selector id={`${id}-dificultad`} etiqueta={T.dificultad} value={filtros.dificultad} onChange={(e) => onCambiar?.({ ...filtros, dificultad: e.target.value as Dificultad | '' })}>
        <option value="">{T.cualquierDificultad}</option>
        {Object.entries(DIFICULTADES).map(([valor, nombre]) => (
          <option key={valor} value={valor}>
            {nombre}
          </option>
        ))}
      </Selector>
      <Selector id={`${id}-distancia`} etiqueta={T.distancia} value={filtros.distancia} onChange={(e) => onCambiar?.({ ...filtros, distancia: e.target.value as Tramo | '' })}>
        <option value="">{T.cualquierDistancia}</option>
        {Object.entries(TRAMOS).map(([valor, nombre]) => (
          <option key={valor} value={valor}>
            {nombre}
          </option>
        ))}
      </Selector>
      {children}
      {hayFiltro(filtros) && (
        <button
          type="button"
          className="text-link"
          onClick={() => {
            onCambiar?.({ ...filtros, dificultad: '', distancia: '' });
            // El botón desaparece: el foco pasa al primer filtro.
            document.getElementById(`${id}-dificultad`)?.focus();
          }}
        >
          {T.quitarFiltros}
        </button>
      )}
    </div>
  );
}
