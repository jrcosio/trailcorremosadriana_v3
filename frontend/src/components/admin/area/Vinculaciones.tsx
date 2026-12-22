/**
 * «Vinculaciones» del panel (feature 019 · US2, FR-014): las solicitudes para reunir resultados en
 * el Pasaporte. Sin filtro, lo que espera a la administración, lo más antiguo primero. Los filtros
 * viven en la dirección: el resumen y Clasificaciones enlazan aquí.
 */
import { useEffect, useState } from 'react';
import { BookUser, Search } from 'lucide-react';
import { consulta, POR_PAGINA, type Pagina } from './lib/api';
import { fechaHora } from './lib/formato';
import { API_VINCULOS, BUSQUEDA_MAX, claseSituacion, FILTRO_SITUACION, filtrosVinculosDeUrl, parametrosVinculos, rutaVinculo, SITUACIONES, urlDeVinculos, type FiltrosVinculos, type VinculoFila } from './lib/vinculaciones';
import { ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel } from './comun';

const ESPERA_BUSQUEDA = 300;
const BUSQUEDA = 'Buscar por nombre, correo o dorsal';

export function TablaVinculaciones({ filas }: { filas: VinculoFila[] }) {
  return (
    // La tabla se desplaza en horizontal en pantallas estrechas: la zona es enfocable (WCAG 2.1.1).
    <div className="admin-table-wrap" role="region" aria-label="Vinculaciones" tabIndex={0}>
      <table className="admin-table area-admin-vinculaciones">
        <thead>
          <tr>
            <th scope="col">Quién lo pide</th>
            <th scope="col">Prueba</th>
            <th scope="col">Dorsal</th>
            <th scope="col">Enviada</th>
            <th scope="col">Estado</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((v) => (
            <tr key={v.id}>
              <td>
                <a className="area-admin-nombre" href={rutaVinculo(v.id)}>
                  <strong>{v.cuenta.nombre}</strong>
                </a>
                <small>{v.cuenta.correo}</small>
              </td>
              <td>
                {v.prueba}
                <small>{v.anio}</small>
              </td>
              <td>{v.dorsal}</td>
              <td>{fechaHora(v.creado_en)}</td>
              <td>
                <span className={`status-pill ${claseSituacion(v.situacion)}`}>{SITUACIONES[v.situacion]}</span>
                {v.respondida && <small>Ha respondido</small>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SinVinculaciones({ f }: { f: FiltrosVinculos }) {
  const porAtender = !f.q.trim() && !f.situacion;
  return (
    <div className="admin-empty">
      <BookUser size={30} aria-hidden="true" />
      <h3>{porAtender ? 'No hay nada por atender.' : 'No hay vinculaciones que coincidan.'}</h3>
      <p>{porAtender ? 'Aquí aparecen las solicitudes de los corredores y las vinculaciones que hay que volver a comprobar.' : 'Cambia la búsqueda o el estado.'}</p>
    </div>
  );
}

export default function Vinculaciones({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosVinculos>(() => filtrosVinculosDeUrl(parametrosIniciales()));
  const [aplicados, setAplicados] = useState(filtros);
  const { estado, cargar } = useDatosPanel<Pagina<VinculoFila>>(API_VINCULOS + consulta({ ...parametrosVinculos(aplicados), limite: POR_PAGINA }), onSinSesion);

  // La búsqueda espera a que se deje de escribir; el estado se aplica al momento.
  useEffect(() => {
    if (urlDeVinculos(filtros) === urlDeVinculos(aplicados)) return;
    const t = setTimeout(() => setAplicados(filtros), filtros.q !== aplicados.q ? ESPERA_BUSQUEDA : 0);
    return () => clearTimeout(t);
  }, [filtros, aplicados]);

  // La dirección refleja lo aplicado (sin añadir entradas al historial).
  useEffect(() => {
    const destino = urlDeVinculos(aplicados);
    if (window.location.pathname + window.location.search !== destino) window.history.replaceState(window.history.state, '', destino);
  }, [aplicados]);

  const cambiar = (cambios: Partial<FiltrosVinculos>) => setFiltros((f) => ({ ...f, ...cambios, desplazamiento: 0 }));
  return (
    <section className="admin-card">
      <h3>Vinculaciones</h3>
      <p className="area-admin-nota-lista">Un corredor pide que un resultado conste en su Pasaporte, y la organización comprueba que es suyo.</p>
      <form className="admin-list-filters area-admin-filtros" role="search" aria-label="Buscar y filtrar vinculaciones" onSubmit={(e) => e.preventDefault()}>
        <div className="admin-search">
          <Search size={18} aria-hidden="true" />
          <input type="search" aria-label={BUSQUEDA} placeholder={BUSQUEDA} maxLength={BUSQUEDA_MAX} value={filtros.q} onChange={(e) => cambiar({ q: e.target.value })} />
        </div>
        <select aria-label="Estado" value={filtros.situacion} onChange={(e) => cambiar({ situacion: e.target.value })}>
          {FILTRO_SITUACION.map(([v, t]) => (
            <option key={v} value={v}>
              {t}
            </option>
          ))}
        </select>
      </form>
      {estado.tipo === 'carga' && (
        <p className="area-admin-cargando" role="status">
          Cargando vinculaciones…
        </p>
      )}
      {estado.tipo === 'error' && <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />}
      {estado.tipo === 'ok' && (
        <>
          {estado.datos.elementos.length ? <TablaVinculaciones filas={estado.datos.elementos} /> : <SinVinculaciones f={aplicados} />}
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
