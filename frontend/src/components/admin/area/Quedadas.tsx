/**
 * «Quedadas» del panel (feature 020 · US10, FR-035): todas, con su situación, sus plazas y quién la
 * gestiona. Los filtros viven en la dirección: el resumen enlaza aquí con el mismo total.
 */
import { useEffect, useState } from 'react';
import { CalendarPlus, Footprints, Search } from 'lucide-react';
import { claseSituacionQuedada, fechaCorta, SITUACIONES_QUEDADA } from '@/area/lib/quedadas';
import { consulta, POR_PAGINA, type Pagina } from './lib/api';
import { API_QUEDADAS, BUSQUEDA_MAX, FILTRO_SITUACION, filtrosQuedadasDeUrl, parametrosQuedadas, RUTA_NUEVA, rutaQuedada, textoOrganizador, urlDeQuedadas, type FiltrosQuedadas, type QuedadaFila } from './lib/quedadas';
import { ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel } from './comun';

const ESPERA_BUSQUEDA = 300;
const BUSQUEDA = 'Buscar por título, lugar o responsable';

export function TablaQuedadas({ filas }: { filas: QuedadaFila[] }) {
  return (
    <div className="admin-table-wrap" role="region" aria-label="Quedadas" tabIndex={0}>
      <table className="admin-table area-admin-vinculaciones">
        <thead>
          <tr>
            <th scope="col">Quedada</th>
            <th scope="col">Salida</th>
            <th scope="col">Plazas</th>
            <th scope="col">La gestiona</th>
            <th scope="col">Situación</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((q) => (
            <tr key={q.id}>
              <td>
                <a className="area-admin-nombre" href={rutaQuedada(q.id)}>
                  <strong>{q.titulo}</strong>
                </a>
                <small>{q.punto_encuentro}</small>
              </td>
              <td>{fechaCorta(q.inicio)}</td>
              <td>{q.aforo === null ? `${q.inscritos}, sin límite` : `${q.inscritos} de ${q.aforo}`}</td>
              <td>{textoOrganizador(q.organizador)}</td>
              <td>
                <span className={`status-pill ${claseSituacionQuedada(q.situacion)}`}>{SITUACIONES_QUEDADA[q.situacion]}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SinQuedadas({ f }: { f: FiltrosQuedadas }) {
  const inicial = !f.q.trim() && !f.situacion;
  return (
    <div className="admin-empty">
      <Footprints size={30} aria-hidden="true" />
      <h3>{inicial ? 'No hay ninguna quedada próxima.' : 'No hay quedadas que coincidan.'}</h3>
      <p>{inicial ? 'Convoca una desde aquí o designa a quien pueda hacerlo en «Organizadores».' : 'Cambia la búsqueda o la situación.'}</p>
    </div>
  );
}

export default function Quedadas({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosQuedadas>(() => filtrosQuedadasDeUrl(parametrosIniciales()));
  const [aplicados, setAplicados] = useState(filtros);
  const { estado, cargar } = useDatosPanel<Pagina<QuedadaFila>>(API_QUEDADAS + consulta({ ...parametrosQuedadas(aplicados), limite: POR_PAGINA }), onSinSesion);

  // La búsqueda espera a que se deje de escribir; la situación se aplica al momento.
  useEffect(() => {
    if (urlDeQuedadas(filtros) === urlDeQuedadas(aplicados)) return;
    const t = setTimeout(() => setAplicados(filtros), filtros.q !== aplicados.q ? ESPERA_BUSQUEDA : 0);
    return () => clearTimeout(t);
  }, [filtros, aplicados]);

  // La dirección refleja lo aplicado (sin añadir entradas al historial).
  useEffect(() => {
    const destino = urlDeQuedadas(aplicados);
    if (window.location.pathname + window.location.search !== destino) window.history.replaceState(window.history.state, '', destino);
  }, [aplicados]);

  const cambiar = (cambios: Partial<FiltrosQuedadas>) => setFiltros((f) => ({ ...f, ...cambios, desplazamiento: 0 }));
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Quedadas</h3>
        <a className="button" href={RUTA_NUEVA}>
          <CalendarPlus size={17} aria-hidden="true" /> Organizar quedada
        </a>
      </div>
      <form className="admin-list-filters area-admin-filtros area-admin-filtros-quedadas" role="search" aria-label="Buscar y filtrar quedadas" onSubmit={(e) => e.preventDefault()}>
        <div className="admin-search">
          <Search size={18} aria-hidden="true" />
          <input type="search" aria-label={BUSQUEDA} placeholder={BUSQUEDA} maxLength={BUSQUEDA_MAX} value={filtros.q} onChange={(e) => cambiar({ q: e.target.value })} />
        </div>
        <select aria-label="Situación" value={filtros.situacion} onChange={(e) => cambiar({ situacion: e.target.value })}>
          {FILTRO_SITUACION.map(([v, t]) => (
            <option key={v} value={v}>
              {t}
            </option>
          ))}
        </select>
      </form>
      {estado.tipo === 'carga' && (
        <p className="area-admin-cargando" role="status">
          Cargando quedadas…
        </p>
      )}
      {estado.tipo === 'error' && <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />}
      {estado.tipo === 'ok' && (
        <>
          {estado.datos.elementos.length ? <TablaQuedadas filas={estado.datos.elementos} /> : <SinQuedadas f={aplicados} />}
          <Paginacion
            {...estado.datos}
            mostrados={estado.datos.elementos.length}
            onCambiar={(desplazamiento) => {
              const f = { ...aplicados, desplazamiento };
              setFiltros(f);
              setAplicados(f);
            }}
          />
        </>
      )}
    </section>
  );
}
