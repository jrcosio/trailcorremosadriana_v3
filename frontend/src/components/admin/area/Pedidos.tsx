/**
 * «Pedidos» del panel (feature 022 · US8; FR-029 y FR-032): los de todas las campañas, con filtros que
 * se suman y viven en la dirección, y el siguiente paso de cada uno en su fila para la entrega.
 */
import { useEffect, useState } from 'react';
import { ClipboardList, Search, X } from 'lucide-react';
import { numeroSocio } from '@/area/lib/formato';
import { consulta, POR_PAGINA } from './lib/api';
import {
  API_CAMPANAS,
  API_PEDIDOS,
  clasePedido,
  darPaso,
  FILTRO_PEDIDOS,
  filtrosPedidosDeUrl,
  hayFiltrosPedidos,
  parametrosPedidos,
  precioPanel,
  rutaPedido,
  urlDePedidos,
  type CampanaPanel,
  type FiltrosPedidos,
  type PaginaCampanas,
  type PaginaPedidosPanel,
  type PasoSiguiente,
  type PedidoFila,
} from './lib/articulos';
import { fechaHora } from './lib/formato';
import { BUSQUEDA_MAX } from './lib/quedadas';
import { AvisoGuardar, avisoSinGuardar, ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel, type AvisoGuardado } from './comun';

const ESPERA_BUSQUEDA = 300;
const BUSQUEDA = 'Nombre, correo, n.º de socio o de pedido';
const CAMPANAS_MAX = 100;

export const nombreDe = (p: Pick<PedidoFila, 'persona'>) => p.persona?.nombre ?? 'Cuenta dada de baja';

export function TablaPedidos({ filas, ocupado = null, onPaso }: { filas: PedidoFila[]; ocupado?: number | null; onPaso?: (p: PedidoFila, paso: PasoSiguiente) => void }) {
  return (
    <div className="admin-table-wrap" role="region" aria-label="Pedidos" tabIndex={0}>
      <table className="admin-table area-admin-vinculaciones area-admin-pedidos">
        <thead>
          <tr>
            <th scope="col">Pedido</th>
            <th scope="col">Persona</th>
            <th scope="col">Artículo</th>
            <th scope="col">Precio</th>
            <th scope="col">Estado</th>
            <th scope="col">Siguiente paso</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((p) => {
            // Deshacer una entrega pide un motivo: solo desde su ficha.
            const pasos = p.siguientes.filter((s) => !s.exige_motivo);
            return (
              <tr key={p.id}>
                <td>
                  <a className="area-admin-nombre" href={rutaPedido(p.id)}>
                    <strong>Pedido n.º {p.id}</strong>
                  </a>
                  <small>{fechaHora(p.creado_en)}</small>
                </td>
                <td>
                  {nombreDe(p)}
                  {p.persona && p.persona.numero_socio !== null && <small>Socio n.º {numeroSocio(p.persona.numero_socio)}</small>}
                </td>
                <td>
                  <strong>{p.articulo}</strong>
                  <small>{[p.variante, p.campana].filter(Boolean).join(' · ')}</small>
                </td>
                <td>{precioPanel(p)}</td>
                <td>
                  <span className={`status-pill ${clasePedido(p.estado)}`}>{p.estado_texto}</span>
                  {p.entregado_en && <small>El {fechaHora(p.entregado_en)}</small>}
                </td>
                <td>
                  {pasos.length
                    ? pasos.map((s) => (
                        <button key={s.estado} type="button" className="area-admin-copiar" disabled={ocupado !== null} aria-label={`Marcar el pedido n.º ${p.id} de ${nombreDe(p)} como «${s.texto}»`} onClick={() => onPaso?.(p, s)}>
                          {ocupado === p.id ? 'Guardando…' : s.texto}
                        </button>
                      ))
                    : '—'}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function SinPedidos({ filtrando }: { filtrando: boolean }) {
  return (
    <div className="admin-empty">
      <ClipboardList size={30} aria-hidden="true" />
      <h3>{filtrando ? 'No hay pedidos que coincidan.' : 'Todavía no hay pedidos.'}</h3>
      <p>{filtrando ? 'Cambia la búsqueda o los filtros.' : 'Aparecen aquí cuando un socio pide un artículo de una campaña abierta.'}</p>
    </div>
  );
}

type Opciones = readonly (readonly [string, string])[];

function Desplegable({ etiqueta, valor, opciones, onCambiar }: { etiqueta: string; valor: string; opciones: Opciones; onCambiar: (valor: string) => void }) {
  return (
    <label>
      {etiqueta}
      <select value={valor} onChange={(e) => onCambiar(e.target.value)}>
        {opciones.map(([v, t]) => (
          <option key={v} value={v}>
            {t}
          </option>
        ))}
        {/* El filtro de la dirección se conserva aunque su opción aún no haya cargado. */}
        {valor && !opciones.some(([v]) => v === valor) && <option value={valor}>N.º {valor}</option>}
      </select>
    </label>
  );
}

/** Los artículos de la campaña elegida. Solo se piden si hay una. */
function FiltroArticulo({ campana, valor, onCambiar, onSinSesion }: { campana: string; valor: string; onCambiar: (valor: string) => void; onSinSesion: () => void }) {
  const { estado } = useDatosPanel<CampanaPanel>(`${API_CAMPANAS}/${campana}`, onSinSesion);
  // Al cambiar de campaña, los de la anterior no se ofrecen mientras llegan los suyos.
  const articulos = estado.tipo === 'ok' && String(estado.datos.id) === campana ? estado.datos.articulos : [];
  return <Desplegable etiqueta="Artículo" valor={valor} opciones={[['', 'Todos'], ...articulos.map((a) => [String(a.id), a.nombre] as const)]} onCambiar={onCambiar} />;
}

type PropsFiltros = { filtros: FiltrosPedidos; campanas: Opciones; onCambiar: (cambios: Partial<FiltrosPedidos>) => void; onSinSesion: () => void };

export function FiltrosListaPedidos({ filtros: f, campanas, onCambiar, onSinSesion }: PropsFiltros) {
  return (
    <form className="area-admin-filtros-socios" role="search" aria-label="Buscar y filtrar pedidos" onSubmit={(e) => e.preventDefault()}>
      <div className="admin-search area-admin-busqueda-socios">
        <Search size={18} aria-hidden="true" />
        <input type="search" aria-label="Buscar pedidos" placeholder={BUSQUEDA} maxLength={BUSQUEDA_MAX} value={f.q} onChange={(e) => onCambiar({ q: e.target.value })} />
      </div>
      <Desplegable etiqueta="Campaña" valor={f.campana} opciones={[['', 'Todas'], ...campanas]} onCambiar={(campana) => onCambiar({ campana, articulo: '' })} />
      {f.campana && <FiltroArticulo campana={f.campana} valor={f.articulo} onCambiar={(articulo) => onCambiar({ articulo })} onSinSesion={onSinSesion} />}
      <Desplegable etiqueta="Estado" valor={f.estado} opciones={FILTRO_PEDIDOS} onCambiar={(estado) => onCambiar({ estado })} />
    </form>
  );
}

export default function Pedidos({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosPedidos>(() => filtrosPedidosDeUrl(parametrosIniciales()));
  const [aplicados, setAplicados] = useState(filtros);
  const [ocupado, setOcupado] = useState<number | null>(null);
  const [aviso, setAviso] = useState<AvisoGuardado | null>(null);
  const { estado, cargar } = useDatosPanel<PaginaPedidosPanel>(API_PEDIDOS + consulta({ ...parametrosPedidos(aplicados), limite: POR_PAGINA }), onSinSesion);
  const campanas = useDatosPanel<PaginaCampanas>(`${API_CAMPANAS}?limite=${CAMPANAS_MAX}`, onSinSesion).estado;

  // La búsqueda espera a que se deje de escribir; los demás filtros se aplican al momento.
  useEffect(() => {
    if (urlDePedidos(filtros) === urlDePedidos(aplicados)) return;
    const t = setTimeout(() => setAplicados(filtros), filtros.q !== aplicados.q ? ESPERA_BUSQUEDA : 0);
    return () => clearTimeout(t);
  }, [filtros, aplicados]);

  // La dirección refleja lo aplicado (sin añadir entradas al historial).
  useEffect(() => {
    const destino = urlDePedidos(aplicados);
    if (window.location.pathname + window.location.search !== destino) window.history.replaceState(window.history.state, '', destino);
  }, [aplicados]);

  const cambiar = (cambios: Partial<FiltrosPedidos>) => {
    setAviso(null);
    setFiltros((f) => ({ ...f, ...cambios, desplazamiento: 0 }));
  };

  async function pasar(p: PedidoFila, paso: PasoSiguiente) {
    if (ocupado !== null) return;
    setOcupado(p.id);
    setAviso(null);
    const r = await darPaso(p, paso.estado);
    if (r.tipo === 'ok') await cargar();
    setOcupado(null);
    if (r.tipo === 'sin_sesion') onSinSesion();
    else if (r.tipo === 'ok') setAviso({ tipo: 'ok', texto: `Pedido n.º ${p.id} de ${nombreDe(p)}: ${r.datos.estado_texto.toLowerCase()}.` });
    else setAviso(avisoSinGuardar(r));
  }

  const filtrando = hayFiltrosPedidos(aplicados);
  return (
    <section className="admin-card" aria-busy={estado.tipo === 'carga'}>
      <div className="admin-card-head">
        <h3>Pedidos</h3>
      </div>
      {aplicados.cuenta && (
        <p className="area-admin-filtro-fijo">
          <span>
            Solo los pedidos de la <a href={`/admin/area-penasagra/cuentas/${aplicados.cuenta}`}>cuenta n.º {aplicados.cuenta}</a>.
          </span>
          <button type="button" className="button secondary" onClick={() => cambiar({ cuenta: '' })}>
            <X size={15} aria-hidden="true" /> Ver todos los pedidos
          </button>
        </p>
      )}
      <FiltrosListaPedidos filtros={filtros} campanas={campanas.tipo === 'ok' ? campanas.datos.campanas.map((c) => [String(c.id), c.titulo] as const) : []} onCambiar={cambiar} onSinSesion={onSinSesion} />
      <AvisoGuardar
        aviso={aviso}
        onRecargar={() => {
          setAviso(null);
          void cargar();
        }}
      />
      {estado.tipo === 'carga' && (
        <p className="area-admin-cargando" role="status">
          Cargando pedidos…
        </p>
      )}
      {estado.tipo === 'error' && <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />}
      {estado.tipo === 'ok' && (
        <>
          {estado.datos.pedidos.length ? <TablaPedidos filas={estado.datos.pedidos} ocupado={ocupado} onPaso={(p, s) => void pasar(p, s)} /> : <SinPedidos filtrando={filtrando} />}
          <Paginacion
            total={estado.datos.total}
            limite={POR_PAGINA}
            desplazamiento={aplicados.desplazamiento}
            mostrados={estado.datos.pedidos.length}
            onCambiar={(desplazamiento) => {
              const f = { ...aplicados, desplazamiento };
              setAviso(null);
              setFiltros(f);
              setAplicados(f);
            }}
          />
        </>
      )}
    </section>
  );
}
