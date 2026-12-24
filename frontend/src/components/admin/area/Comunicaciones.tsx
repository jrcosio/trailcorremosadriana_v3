/**
 * «Comunicaciones» del panel (feature 024; FR-033): los envíos, en cualquier estado, con sus cifras.
 * Los filtros viven en la dirección, como en «Publicaciones».
 */
import { useEffect, useState } from 'react';
import { MailPlus, Search, Send } from 'lucide-react';
import { consulta, POR_PAGINA } from './lib/api';
import { API_ENVIOS, CATEGORIAS, claseEstado, conCifras, ESTADOS, filtrosDeUrl, hayFiltros, parametros, RUTA_ENVIO_NUEVO, rutaEnvio, textoAudiencia, textoCuando, textoEnviados, textoSinSalir, urlDeEnvios, type EnvioFila, type FiltrosEnvios, type PaginaEnvios } from './lib/envios';
import { BUSQUEDA_MAX } from './lib/quedadas';
import { ErrorCarga, ListaFiltro, Paginacion, parametrosIniciales, useDatosPanel } from './comun';

const ESPERA_BUSQUEDA = 300;
const BUSQUEDA = 'Buscar por asunto';

export function TablaEnvios({ filas, ahora }: { filas: EnvioFila[]; ahora?: Date }) {
  return (
    <div className="admin-table-wrap" role="region" aria-label="Envíos" tabIndex={0}>
      <table className="admin-table area-admin-vinculaciones">
        <thead>
          <tr>
            <th scope="col">Asunto</th>
            <th scope="col">Tipo</th>
            <th scope="col">Destinatarios</th>
            <th scope="col">Cuándo</th>
            <th scope="col">Enviados</th>
            <th scope="col">Estado</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((e) => (
            <tr key={e.id}>
              <td>
                <a className="area-admin-nombre" href={rutaEnvio(e.id)}>
                  <strong>{e.asunto}</strong>
                </a>
              </td>
              <td>{CATEGORIAS[e.categoria]}</td>
              <td>{textoAudiencia(e)}</td>
              <td>{textoCuando(e, ahora)}</td>
              <td>
                {conCifras(e) ? textoEnviados(e.cifras) : '—'}
                {conCifras(e) && textoSinSalir(e.cifras) && <small>{textoSinSalir(e.cifras)}</small>}
              </td>
              <td>
                <span className={`status-pill ${claseEstado(e.estado)}`}>{ESTADOS[e.estado]}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SinEnvios({ f }: { f: FiltrosEnvios }) {
  const filtrada = hayFiltros(f);
  return (
    <div className="admin-empty">
      <Send size={30} aria-hidden="true" />
      <h3>{filtrada ? 'No hay envíos que coincidan.' : 'Todavía no hay ningún envío.'}</h3>
      <p>{filtrada ? 'Cambia la búsqueda o los filtros.' : 'Crea el primero: se guarda como borrador y no lo recibe nadie hasta que lo envíes.'}</p>
    </div>
  );
}

export default function Comunicaciones({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosEnvios>(() => filtrosDeUrl(parametrosIniciales()));
  const [aplicados, setAplicados] = useState(filtros);
  const { estado, cargar } = useDatosPanel<PaginaEnvios>(API_ENVIOS + consulta({ ...parametros(aplicados), limite: POR_PAGINA }), onSinSesion);

  // La búsqueda espera a que se deje de escribir; los demás filtros se aplican al momento.
  useEffect(() => {
    if (urlDeEnvios(filtros) === urlDeEnvios(aplicados)) return;
    const t = setTimeout(() => setAplicados(filtros), filtros.q !== aplicados.q ? ESPERA_BUSQUEDA : 0);
    return () => clearTimeout(t);
  }, [filtros, aplicados]);

  // La dirección refleja lo aplicado (sin añadir entradas al historial).
  useEffect(() => {
    const destino = urlDeEnvios(aplicados);
    if (window.location.pathname + window.location.search !== destino) window.history.replaceState(window.history.state, '', destino);
  }, [aplicados]);

  const cambiar = (cambios: Partial<FiltrosEnvios>) => setFiltros((f) => ({ ...f, ...cambios, desplazamiento: 0 }));
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Envíos</h3>
        <a className="button" href={RUTA_ENVIO_NUEVO}>
          <MailPlus size={17} aria-hidden="true" /> Crear envío
        </a>
      </div>
      <form className="admin-list-filters area-admin-filtros area-admin-filtros-rutas" role="search" aria-label="Buscar y filtrar envíos" onSubmit={(e) => e.preventDefault()}>
        <div className="admin-search">
          <Search size={18} aria-hidden="true" />
          <input type="search" aria-label={BUSQUEDA} placeholder={BUSQUEDA} maxLength={BUSQUEDA_MAX} value={filtros.q} onChange={(e) => cambiar({ q: e.target.value })} />
        </div>
        <ListaFiltro nombre="Estado" valor={filtros.estado} opciones={[['', 'Cualquier estado'], ...Object.entries(ESTADOS)]} onCambiar={(v) => cambiar({ estado: v })} />
        <ListaFiltro nombre="Tipo" valor={filtros.categoria} opciones={[['', 'Cualquier tipo'], ...Object.entries(CATEGORIAS)]} onCambiar={(categoria) => cambiar({ categoria })} />
      </form>
      {estado.tipo === 'carga' && (
        <p className="area-admin-cargando" role="status">
          Cargando envíos…
        </p>
      )}
      {estado.tipo === 'error' && <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />}
      {estado.tipo === 'ok' && (
        <>
          {estado.datos.envios.length ? <TablaEnvios filas={estado.datos.envios} /> : <SinEnvios f={aplicados} />}
          <Paginacion
            total={estado.datos.total}
            limite={POR_PAGINA}
            desplazamiento={aplicados.desplazamiento}
            mostrados={estado.datos.envios.length}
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
