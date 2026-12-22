/**
 * «Empresas y ventajas» (feature 018 · US7, FR-026–FR-028): el listado de empresas y el de todas
 * las ventajas, con búsqueda, estado y páginas. Los filtros viven en la dirección: los enlaces del
 * resumen abren el listado que reproduce su número.
 */
import { useEffect, useState, type MouseEvent } from 'react';
import { Plus, Search, Store, TicketPercent } from 'lucide-react';
import { textoVigencia } from '@/area/lib/ventajas';
import { consulta, POR_PAGINA, type Pagina } from './lib/api';
import {
  API_EMPRESAS,
  API_VENTAJAS,
  BUSQUEDA_MAX,
  claseEmpresa,
  claseVentaja,
  cuantasVentajas,
  FILTRO_ESTADO,
  filtrosVentajasDeUrl,
  hayFiltrosVentajas,
  paraQuien,
  parametrosVentajas,
  RUTA_VENTAJAS,
  rutaEmpresa,
  rutaVentaja,
  urlDeVentajas,
  type EmpresaFila,
  type FiltrosVentajas,
  type VentajaFila,
  type Vista,
} from './lib/ventajas';
import { ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel } from './comun';

const ESPERA_BUSQUEDA = 300;

const VISTAS: Record<Vista, { titulo: string; busqueda: string; cargando: string }> = {
  empresas: { titulo: 'Empresas', busqueda: 'Buscar empresas por su nombre', cargando: 'Cargando empresas…' },
  ventajas: { titulo: 'Todas las ventajas', busqueda: 'Buscar por ventaja o empresa', cargando: 'Cargando ventajas…' },
};

export function PestanasVentajas({ vista, onAbrir }: { vista: Vista; onAbrir: (v: Vista) => void }) {
  const abrir = (e: MouseEvent, v: Vista) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    onAbrir(v);
  };
  return (
    <nav className="area-admin-pestanas" aria-label="Empresas o ventajas">
      {(Object.keys(VISTAS) as Vista[]).map((v) => (
        <a key={v} href={urlDeVentajas({ vista: v, q: '', estado: '', desplazamiento: 0 })} aria-current={v === vista ? 'page' : undefined} onClick={(e) => abrir(e, v)}>
          {VISTAS[v].titulo}
        </a>
      ))}
    </nav>
  );
}

export function FiltrosListaVentajas({ filtros, onCambiar }: { filtros: FiltrosVentajas; onCambiar: (f: FiltrosVentajas) => void }) {
  const { busqueda, titulo } = VISTAS[filtros.vista];
  const estados = FILTRO_ESTADO[filtros.vista];
  const cambiar = (cambios: Partial<FiltrosVentajas>) => onCambiar({ ...filtros, ...cambios, desplazamiento: 0 });
  return (
    <form className="admin-list-filters area-admin-filtros" role="search" aria-label={`Buscar y filtrar: ${titulo.toLowerCase()}`} onSubmit={(e) => e.preventDefault()}>
      <div className="admin-search">
        <Search size={18} aria-hidden="true" />
        <input type="search" aria-label={busqueda} placeholder={busqueda} maxLength={BUSQUEDA_MAX} value={filtros.q} onChange={(e) => cambiar({ q: e.target.value })} />
      </div>
      <select aria-label="Estado" value={filtros.estado} onChange={(e) => cambiar({ estado: e.target.value })}>
        <option value="">{estados.sinFiltro}</option>
        {estados.opciones.map(([v, t]) => (
          <option key={v} value={v}>
            {t}
          </option>
        ))}
      </select>
    </form>
  );
}

function SinResultados({ vista, filtrando }: { vista: Vista; filtrando: boolean }) {
  const Icono = vista === 'empresas' ? Store : TicketPercent;
  const nada = vista === 'empresas' ? 'Todavía no hay empresas en el área.' : 'Todavía no hay ventajas.';
  const ayuda = vista === 'empresas' ? 'Añade la primera con «Añadir empresa».' : 'Se crean desde la ficha de cada empresa.';
  return (
    <div className="admin-empty">
      <Icono size={30} aria-hidden="true" />
      <h3>{filtrando ? `No hay ${vista} que coincidan.` : nada}</h3>
      <p>{filtrando ? 'Cambia la búsqueda o el estado.' : ayuda}</p>
    </div>
  );
}

export function TablaEmpresas({ filas }: { filas: EmpresaFila[] }) {
  return (
    // La tabla se desplaza en horizontal en pantallas estrechas: la zona es enfocable (WCAG 2.1.1).
    <div className="admin-table-wrap" role="region" aria-label="Empresas" tabIndex={0}>
      <table className="admin-table area-admin-tabla-ventajas">
        <thead>
          <tr>
            <th scope="col">Empresa</th>
            <th scope="col">En el área</th>
            <th scope="col">Logotipo en la web</th>
            <th scope="col">Ventajas</th>
            <th scope="col">Orden</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((e) => (
            <tr key={e.id}>
              <td>
                <a className="area-admin-nombre area-admin-empresa" href={rutaEmpresa(e.id)}>
                  <img src={e.logo} alt="" loading="lazy" />
                  <strong>{e.nombre}</strong>
                </a>
              </td>
              <td>
                <span className={`status-pill ${claseEmpresa(e.estado)}`}>{e.estado_texto}</span>
              </td>
              <td>{e.publicada_web ? 'Se ve' : 'No se ve'}</td>
              <td>{cuantasVentajas(e)}</td>
              <td>{e.orden}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** También la lista de la ficha de una empresa, que no repite su nombre en cada fila. */
export function TablaVentajas({ filas, conEmpresa = true }: { filas: VentajaFila[]; conEmpresa?: boolean }) {
  return (
    <div className="admin-table-wrap" role="region" aria-label="Ventajas" tabIndex={0}>
      <table className="admin-table area-admin-tabla-ventajas">
        <thead>
          <tr>
            <th scope="col">Ventaja</th>
            {conEmpresa && <th scope="col">Empresa</th>}
            <th scope="col">Beneficio</th>
            <th scope="col">Para</th>
            <th scope="col">Vigencia</th>
            <th scope="col">Estado</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((v) => (
            <tr key={v.id}>
              <td>
                <a className="area-admin-nombre" href={rutaVentaja(v)}>
                  <strong>{v.titulo}</strong>
                </a>
                {v.con_codigo && <small>Con código</small>}
              </td>
              {conEmpresa && (
                <td>
                  <a href={rutaEmpresa(v.empresa.id)}>{v.empresa.nombre}</a>
                </td>
              )}
              <td>
                {v.valor}
                <small>{v.tipo_texto}</small>
              </td>
              <td>{paraQuien(v.modalidad)}</td>
              <td>{textoVigencia(v.desde, v.hasta)}</td>
              <td>
                <span className={`status-pill ${claseVentaja(v.estado)}`}>{v.estado_texto}</span>
                {v.motivo && <small>{v.motivo}</small>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

type PropsListado = { filtros: FiltrosVentajas; onPagina: (desplazamiento: number) => void; onSinSesion: () => void };

/** Un listado; cada vista monta el suyo, porque sus filas no tienen la misma forma. */
function Listado({ filtros, onPagina, onSinSesion }: PropsListado) {
  const { vista } = filtros;
  const ruta = vista === 'empresas' ? API_EMPRESAS : API_VENTAJAS;
  const { estado, cargar } = useDatosPanel<Pagina<EmpresaFila | VentajaFila>>(ruta + consulta({ ...parametrosVentajas(filtros), limite: POR_PAGINA }), onSinSesion);
  if (estado.tipo === 'carga')
    return (
      <p className="area-admin-cargando" role="status">
        {VISTAS[vista].cargando}
      </p>
    );
  if (estado.tipo === 'error') return <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />;
  const { elementos, ...pagina } = estado.datos;
  return (
    <>
      {!elementos.length ? <SinResultados vista={vista} filtrando={hayFiltrosVentajas(filtros)} /> : vista === 'empresas' ? <TablaEmpresas filas={elementos as EmpresaFila[]} /> : <TablaVentajas filas={elementos as VentajaFila[]} />}
      <Paginacion {...pagina} mostrados={elementos.length} onCambiar={onPagina} />
    </>
  );
}

export default function EmpresasVentajas({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosVentajas>(() => filtrosVentajasDeUrl(parametrosIniciales()));
  const [aplicados, setAplicados] = useState(filtros);

  // La búsqueda espera a que se deje de escribir; el estado se aplica al momento.
  useEffect(() => {
    if (urlDeVentajas(filtros) === urlDeVentajas(aplicados)) return;
    const t = setTimeout(() => setAplicados(filtros), filtros.q !== aplicados.q ? ESPERA_BUSQUEDA : 0);
    return () => clearTimeout(t);
  }, [filtros, aplicados]);

  // La dirección refleja lo aplicado (sin añadir entradas al historial).
  useEffect(() => {
    const destino = urlDeVentajas(aplicados);
    if (window.location.pathname + window.location.search !== destino) window.history.replaceState(window.history.state, '', destino);
  }, [aplicados]);

  const aplicar = (f: FiltrosVentajas) => {
    setFiltros(f);
    setAplicados(f);
  };

  return (
    <section className="admin-card">
      <div className="admin-card-head area-admin-cabecera-lista">
        <h3>Empresas y ventajas</h3>
        <a className="button" href={`${RUTA_VENTAJAS}/nueva`}>
          <Plus size={16} aria-hidden="true" /> Añadir empresa
        </a>
      </div>
      <PestanasVentajas vista={aplicados.vista} onAbrir={(vista) => aplicar({ vista, q: '', estado: '', desplazamiento: 0 })} />
      <FiltrosListaVentajas filtros={filtros} onCambiar={setFiltros} />
      <Listado key={aplicados.vista} filtros={aplicados} onPagina={(desplazamiento) => aplicar({ ...aplicados, desplazamiento })} onSinSesion={onSinSesion} />
    </section>
  );
}
