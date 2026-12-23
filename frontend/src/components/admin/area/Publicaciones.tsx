/**
 * «Publicaciones» del panel (feature 023; FR-032): el boletín, los documentos y los resúmenes, en
 * cualquier estado. Los filtros viven en la dirección, como en «Rutas».
 */
import { useEffect, useState } from 'react';
import { FilePlus2, Megaphone, Search } from 'lucide-react';
import { TIPOS } from '@/area/lib/asociacion';
import { consulta, POR_PAGINA } from './lib/api';
import { BUSQUEDA_MAX } from './lib/quedadas';
import { API_PUBLICACIONES, AUDIENCIAS, claseEstado, ESTADOS, fechaDia, filtrosDeUrl, hayFiltros, parametros, RUTA_PUBLICACION_NUEVA, rutaPublicacion, textoTipo, urlDePublicaciones, type FiltrosPublicaciones, type PaginaPanel, type PublicacionFila } from './lib/publicaciones';
import { ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel } from './comun';

const ESPERA_BUSQUEDA = 300;
const BUSQUEDA = 'Buscar por título';

export function TablaPublicaciones({ filas }: { filas: PublicacionFila[] }) {
  return (
    <div className="admin-table-wrap" role="region" aria-label="Publicaciones" tabIndex={0}>
      <table className="admin-table area-admin-vinculaciones">
        <thead>
          <tr>
            <th scope="col">Título</th>
            <th scope="col">Tipo</th>
            <th scope="col">Fecha</th>
            <th scope="col">Ejercicio</th>
            <th scope="col">Quién la ve</th>
            <th scope="col">Estado</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((p) => (
            <tr key={p.id}>
              <td>
                <a className="area-admin-nombre" href={rutaPublicacion(p.id)}>
                  <strong>{p.titulo}</strong>
                </a>
              </td>
              <td>{textoTipo(p)}</td>
              <td>{fechaDia(p.fecha)}</td>
              <td>{p.ejercicio ?? '—'}</td>
              <td>{AUDIENCIAS[p.audiencia]}</td>
              <td>
                <span className={`status-pill ${claseEstado(p.estado)}`}>{ESTADOS[p.estado]}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SinPublicaciones({ f }: { f: FiltrosPublicaciones }) {
  const filtrada = hayFiltros(f);
  return (
    <div className="admin-empty">
      <Megaphone size={30} aria-hidden="true" />
      <h3>{filtrada ? 'No hay publicaciones que coincidan.' : 'Todavía no hay ninguna publicación.'}</h3>
      <p>{filtrada ? 'Cambia la búsqueda o los filtros.' : 'Crea la primera: se guarda como borrador y nadie la ve hasta que la publiques.'}</p>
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

/** Los que hay, más el elegido: puede venir en la dirección sin que quede ninguna publicación suya. */
export function opcionesEjercicio(ejercicios: number[], elegido: string): [string, string][] {
  const todos = new Set(ejercicios);
  if (elegido) todos.add(Number(elegido));
  return [['', 'Cualquier ejercicio'], ...[...todos].sort((a, b) => b - a).map((a): [string, string] => [String(a), String(a)])];
}

export default function Publicaciones({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosPublicaciones>(() => filtrosDeUrl(parametrosIniciales()));
  const [aplicados, setAplicados] = useState(filtros);
  const { estado, cargar } = useDatosPanel<PaginaPanel>(API_PUBLICACIONES + consulta({ ...parametros(aplicados), limite: POR_PAGINA }), onSinSesion);

  // La búsqueda espera a que se deje de escribir; los demás filtros se aplican al momento.
  useEffect(() => {
    if (urlDePublicaciones(filtros) === urlDePublicaciones(aplicados)) return;
    const t = setTimeout(() => setAplicados(filtros), filtros.q !== aplicados.q ? ESPERA_BUSQUEDA : 0);
    return () => clearTimeout(t);
  }, [filtros, aplicados]);

  // La dirección refleja lo aplicado (sin añadir entradas al historial).
  useEffect(() => {
    const destino = urlDePublicaciones(aplicados);
    if (window.location.pathname + window.location.search !== destino) window.history.replaceState(window.history.state, '', destino);
  }, [aplicados]);

  const cambiar = (cambios: Partial<FiltrosPublicaciones>) => setFiltros((f) => ({ ...f, ...cambios, desplazamiento: 0 }));
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Publicaciones</h3>
        <a className="button" href={RUTA_PUBLICACION_NUEVA}>
          <FilePlus2 size={17} aria-hidden="true" /> Crear publicación
        </a>
      </div>
      <form className="admin-list-filters area-admin-filtros area-admin-filtros-rutas" role="search" aria-label="Buscar y filtrar publicaciones" onSubmit={(e) => e.preventDefault()}>
        <div className="admin-search">
          <Search size={18} aria-hidden="true" />
          <input type="search" aria-label={BUSQUEDA} placeholder={BUSQUEDA} maxLength={BUSQUEDA_MAX} value={filtros.q} onChange={(e) => cambiar({ q: e.target.value })} />
        </div>
        <Lista nombre="Tipo" valor={filtros.tipo} opciones={[['', 'Cualquier tipo'], ...Object.entries(TIPOS)]} onCambiar={(tipo) => cambiar({ tipo })} />
        <Lista nombre="Estado" valor={filtros.estado} opciones={[['', 'Cualquier estado'], ...Object.entries(ESTADOS)]} onCambiar={(v) => cambiar({ estado: v })} />
        <Lista nombre="Ejercicio" valor={filtros.ejercicio} opciones={opcionesEjercicio(estado.tipo === 'ok' ? estado.datos.ejercicios : [], filtros.ejercicio)} onCambiar={(ejercicio) => cambiar({ ejercicio })} />
      </form>
      {estado.tipo === 'carga' && (
        <p className="area-admin-cargando" role="status">
          Cargando publicaciones…
        </p>
      )}
      {estado.tipo === 'error' && <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />}
      {estado.tipo === 'ok' && (
        <>
          {estado.datos.publicaciones.length ? <TablaPublicaciones filas={estado.datos.publicaciones} /> : <SinPublicaciones f={aplicados} />}
          <Paginacion
            total={estado.datos.total}
            limite={POR_PAGINA}
            desplazamiento={aplicados.desplazamiento}
            mostrados={estado.datos.publicaciones.length}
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
