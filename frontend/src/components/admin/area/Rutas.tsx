/**
 * «Rutas» del panel (feature 021 · US5, FR-030): toda la biblioteca, con su autor. Los filtros viven
 * en la dirección, como en «Quedadas».
 */
import { useEffect, useState } from 'react';
import { MapPinned, MapPlus, Search } from 'lucide-react';
import { DIFICULTADES, type Dificultad } from '@/area/lib/quedadas';
import { textoMedidas, TRAMOS, type Tramo } from '@/area/lib/rutas';
import { consulta, POR_PAGINA, type Pagina } from './lib/api';
import { BUSQUEDA_MAX, textoOrganizador } from './lib/quedadas';
import { API_RUTAS, claseEstadoRuta, ESTADOS_RUTA, FILTRO_ESTADO, filtrosRutasDeUrl, parametrosRutas, RUTA_CREAR, rutaDeRuta, urlDeRutas, type FiltrosPanel, type RutaFilaPanel } from './lib/rutas';
import { ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel } from './comun';

const ESPERA_BUSQUEDA = 300;
const BUSQUEDA = 'Buscar por título o punto de salida';

export function TablaRutas({ filas }: { filas: RutaFilaPanel[] }) {
  return (
    <div className="admin-table-wrap" role="region" aria-label="Rutas" tabIndex={0}>
      <table className="admin-table area-admin-vinculaciones">
        <thead>
          <tr>
            <th scope="col">Ruta</th>
            <th scope="col">Distancia y desnivel</th>
            <th scope="col">Dificultad</th>
            <th scope="col">Track</th>
            <th scope="col">Quién la creó</th>
            <th scope="col">Estado</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((r) => (
            <tr key={r.id}>
              <td>
                <a className="area-admin-nombre" href={rutaDeRuta(r.id)}>
                  <strong>{r.titulo}</strong>
                </a>
                <small>{r.punto_salida}</small>
              </td>
              <td>{textoMedidas(r)}</td>
              <td>{DIFICULTADES[r.dificultad]}</td>
              <td>{r.tiene_track ? 'Sí' : 'No'}</td>
              <td>{textoOrganizador(r.autor)}</td>
              <td>
                <span className={`status-pill ${claseEstadoRuta(r.estado)}`}>{ESTADOS_RUTA[r.estado]}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SinRutas({ f }: { f: FiltrosPanel }) {
  const inicial = !f.q.trim() && !f.estado && !f.dificultad && !f.distancia;
  return (
    <div className="admin-empty">
      <MapPinned size={30} aria-hidden="true" />
      <h3>{inicial ? 'No hay ninguna ruta publicada.' : 'No hay rutas que coincidan.'}</h3>
      <p>{inicial ? 'Crea la primera desde aquí o designa a quien pueda hacerlo en «Organizadores».' : 'Cambia la búsqueda o los filtros.'}</p>
    </div>
  );
}

function Lista({ nombre, valor, opciones, onCambiar }: { nombre: string; valor: string; opciones: readonly (readonly [string, string])[]; onCambiar: (valor: string) => void }) {
  return (
    <select aria-label={nombre} value={valor} onChange={(e) => onCambiar(e.target.value)}>
      {opciones.map(([v, t]) => (
        <option key={v} value={v}>
          {t}
        </option>
      ))}
    </select>
  );
}

export default function Rutas({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosPanel>(() => filtrosRutasDeUrl(parametrosIniciales()));
  const [aplicados, setAplicados] = useState(filtros);
  const { estado, cargar } = useDatosPanel<Pagina<RutaFilaPanel>>(API_RUTAS + consulta({ ...parametrosRutas(aplicados), limite: POR_PAGINA }), onSinSesion);

  // La búsqueda espera a que se deje de escribir; los demás filtros se aplican al momento.
  useEffect(() => {
    if (urlDeRutas(filtros) === urlDeRutas(aplicados)) return;
    const t = setTimeout(() => setAplicados(filtros), filtros.q !== aplicados.q ? ESPERA_BUSQUEDA : 0);
    return () => clearTimeout(t);
  }, [filtros, aplicados]);

  // La dirección refleja lo aplicado (sin añadir entradas al historial).
  useEffect(() => {
    const destino = urlDeRutas(aplicados);
    if (window.location.pathname + window.location.search !== destino) window.history.replaceState(window.history.state, '', destino);
  }, [aplicados]);

  const cambiar = (cambios: Partial<FiltrosPanel>) => setFiltros((f) => ({ ...f, ...cambios, desplazamiento: 0 }));
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Rutas</h3>
        <a className="button" href={RUTA_CREAR}>
          <MapPlus size={17} aria-hidden="true" /> Crear ruta
        </a>
      </div>
      <form className="admin-list-filters area-admin-filtros area-admin-filtros-rutas" role="search" aria-label="Buscar y filtrar rutas" onSubmit={(e) => e.preventDefault()}>
        <div className="admin-search">
          <Search size={18} aria-hidden="true" />
          <input type="search" aria-label={BUSQUEDA} placeholder={BUSQUEDA} maxLength={BUSQUEDA_MAX} value={filtros.q} onChange={(e) => cambiar({ q: e.target.value })} />
        </div>
        <Lista nombre="Estado" valor={filtros.estado} opciones={FILTRO_ESTADO} onCambiar={(v) => cambiar({ estado: v })} />
        <Lista nombre="Dificultad" valor={filtros.dificultad} opciones={[['', 'Cualquier dificultad'], ...Object.entries(DIFICULTADES)]} onCambiar={(v) => cambiar({ dificultad: v as Dificultad | '' })} />
        <Lista nombre="Distancia" valor={filtros.distancia} opciones={[['', 'Cualquier distancia'], ...Object.entries(TRAMOS)]} onCambiar={(v) => cambiar({ distancia: v as Tramo | '' })} />
      </form>
      {estado.tipo === 'carga' && (
        <p className="area-admin-cargando" role="status">
          Cargando rutas…
        </p>
      )}
      {estado.tipo === 'error' && <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />}
      {estado.tipo === 'ok' && (
        <>
          {estado.datos.elementos.length ? <TablaRutas filas={estado.datos.elementos} /> : <SinRutas f={aplicados} />}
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
