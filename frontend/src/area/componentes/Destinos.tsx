/**
 * Los cinco destinos estables del área, en su orden (feature 013, FR-028, BASE_COMUN §4). Los que
 * están cerrados dicen «Disponible próximamente» y no son enlaces (feature 025, FR-020).
 */
import { ChevronRight } from 'lucide-react';
import { DESTINOS, TEXTOS, type Destino } from '../lib/textos';

export default function Destinos({ destinos = DESTINOS }: { destinos?: readonly Destino[] }) {
  return (
    <nav aria-label="Secciones del Área Peñasagra" className="area-destinos">
      <ul>
        {destinos.map((d) => (
          <li key={d.titulo}>
            {d.href ? (
              <a href={d.href} className="area-destino">
                <span>
                  <strong>{d.titulo}</strong>
                  <small>{d.descripcion}</small>
                </span>
                <ChevronRight size={18} aria-hidden="true" />
              </a>
            ) : (
              <div className="area-destino area-destino-pendiente">
                <span>
                  <strong>{d.titulo}</strong>
                  <small>{d.descripcion}</small>
                </span>
                <span className="area-proximamente">{TEXTOS.disponibleProximamente}</span>
              </div>
            )}
          </li>
        ))}
      </ul>
    </nav>
  );
}
