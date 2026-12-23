/**
 * «Campañas» del panel (feature 022 · US1 y US6): todas, con su plazo, sus artículos y lo que hay
 * pedido. El filtro vive en la dirección, como en las demás secciones.
 */
import { useEffect, useState } from 'react';
import { PackagePlus, ShoppingBag } from 'lucide-react';
import { fechaCorta } from '@/area/lib/quedadas';
import { consulta, POR_PAGINA } from './lib/api';
import { API_CAMPANAS, claseCampana, FILTRO_CAMPANAS, filtrosCampanasDeUrl, parametrosCampanas, RUTA_CAMPANA_NUEVA, rutaCampana, urlDeCampanas, type CampanaFila, type FiltrosCampanas, type PaginaCampanas } from './lib/articulos';
import { ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel } from './comun';

const fecha = (iso: string | null) => (iso ? fechaCorta(iso) : 'Sin fijar');

export function TablaCampanas({ filas }: { filas: CampanaFila[] }) {
  return (
    <div className="admin-table-wrap" role="region" aria-label="Campañas" tabIndex={0}>
      <table className="admin-table area-admin-vinculaciones">
        <thead>
          <tr>
            <th scope="col">Campaña</th>
            <th scope="col">Empieza</th>
            <th scope="col">Termina</th>
            <th scope="col">Artículos</th>
            <th scope="col">Unidades pedidas</th>
            <th scope="col">Situación</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((c) => (
            <tr key={c.id}>
              <td>
                <a className="area-admin-nombre" href={rutaCampana(c.id)}>
                  <strong>{c.titulo}</strong>
                </a>
              </td>
              <td>{fecha(c.inicio)}</td>
              <td>{fecha(c.fin)}</td>
              <td>{c.articulos}</td>
              <td>{c.unidades}</td>
              <td>
                <span className={`status-pill ${claseCampana(c.situacion)}`}>{c.situacion_texto}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SinCampanas({ f }: { f: FiltrosCampanas }) {
  return (
    <div className="admin-empty">
      <ShoppingBag size={30} aria-hidden="true" />
      <h3>{f.estado ? 'No hay campañas en esa situación.' : 'Todavía no hay ninguna campaña.'}</h3>
      <p>{f.estado ? 'Elige otra en el filtro.' : 'Crea la primera: se guarda como borrador y los socios no la ven hasta que la abras.'}</p>
    </div>
  );
}

export default function Campanas({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosCampanas>(() => filtrosCampanasDeUrl(parametrosIniciales()));
  const { estado, cargar } = useDatosPanel<PaginaCampanas>(API_CAMPANAS + consulta({ ...parametrosCampanas(filtros), limite: POR_PAGINA }), onSinSesion);
  useEffect(() => {
    const destino = urlDeCampanas(filtros);
    if (window.location.pathname + window.location.search !== destino) window.history.replaceState(window.history.state, '', destino);
  }, [filtros]);
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Campañas</h3>
        <a className="button" href={RUTA_CAMPANA_NUEVA}>
          <PackagePlus size={17} aria-hidden="true" /> Crear campaña
        </a>
      </div>
      <form className="admin-list-filters area-admin-filtros area-admin-filtros-rutas" role="search" aria-label="Filtrar campañas" onSubmit={(e) => e.preventDefault()}>
        <select aria-label="Situación" value={filtros.estado} onChange={(e) => setFiltros({ estado: e.target.value, desplazamiento: 0 })}>
          {FILTRO_CAMPANAS.map(([v, t]) => (
            <option key={v} value={v}>
              {t}
            </option>
          ))}
        </select>
      </form>
      {estado.tipo === 'carga' && (
        <p className="area-admin-cargando" role="status">
          Cargando campañas…
        </p>
      )}
      {estado.tipo === 'error' && <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />}
      {estado.tipo === 'ok' && (
        <>
          {estado.datos.campanas.length ? <TablaCampanas filas={estado.datos.campanas} /> : <SinCampanas f={filtros} />}
          <Paginacion total={estado.datos.total} limite={POR_PAGINA} desplazamiento={filtros.desplazamiento} mostrados={estado.datos.campanas.length} onCambiar={(desplazamiento) => setFiltros({ ...filtros, desplazamiento })} />
        </>
      )}
    </section>
  );
}
