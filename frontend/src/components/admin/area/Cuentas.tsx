/**
 * Cuentas de corredor en el panel (feature 013, US8, FR-034): búsqueda por nombre, apellidos o
 * correo, filtros de estado y verificación y paginación en la API (nunca se cargan todas).
 */
import { useEffect, useState } from 'react';
import { Search, Users } from 'lucide-react';
import { consulta, POR_PAGINA, type CuentaPanel, type EstadoCuenta, type Pagina } from './lib/api';
import { claseEstado, ESTADOS_CUENTA, fechaHora } from './lib/formato';
import { ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel } from './comun';

export type FiltrosCuentas = {
  q: string;
  estado: '' | EstadoCuenta;
  verificada: '' | 'true' | 'false';
};

const ESPERA_BUSQUEDA = 300;

export function filtrosDe(p: URLSearchParams): FiltrosCuentas {
  const estado = p.get('estado');
  const verificada = p.get('verificada');
  return {
    q: (p.get('q') ?? '').slice(0, 100),
    estado: estado === 'activa' || estado === 'suspendida' || estado === 'baja' ? estado : '',
    verificada: verificada === 'true' || verificada === 'false' ? verificada : '',
  };
}

export function FiltrosLista({ filtros, onCambiar }: { filtros: FiltrosCuentas; onCambiar: (f: FiltrosCuentas) => void }) {
  return (
    <form className="admin-list-filters area-admin-filtros" role="search" onSubmit={(e) => e.preventDefault()}>
      <div className="admin-search">
        <Search size={18} aria-hidden="true" />
        <input type="search" aria-label="Buscar cuentas" placeholder="Nombre, apellidos o correo" maxLength={100} value={filtros.q} onChange={(e) => onCambiar({ ...filtros, q: e.target.value })} />
      </div>
      <select
        aria-label="Filtrar por estado"
        value={filtros.estado}
        onChange={(e) =>
          onCambiar({
            ...filtros,
            estado: e.target.value as FiltrosCuentas['estado'],
          })
        }
      >
        <option value="">Todos los estados</option>
        <option value="activa">Activas</option>
        <option value="suspendida">Suspendidas</option>
        <option value="baja">Dadas de baja</option>
      </select>
      <select
        aria-label="Filtrar por verificación"
        value={filtros.verificada}
        onChange={(e) =>
          onCambiar({
            ...filtros,
            verificada: e.target.value as FiltrosCuentas['verificada'],
          })
        }
      >
        <option value="">Verificadas y sin verificar</option>
        <option value="true">Correo verificado</option>
        <option value="false">Sin verificar</option>
      </select>
    </form>
  );
}

export function TablaCuentas({ pagina, filtrando, onPagina }: { pagina: Pagina<CuentaPanel>; filtrando: boolean; onPagina: (desplazamiento: number) => void }) {
  return (
    <>
      <div className="admin-table-wrap">
        {pagina.elementos.length > 0 && (
          <table className="admin-table">
            <thead>
              <tr>
                <th scope="col">Cuenta</th>
                <th scope="col">Estado</th>
                <th scope="col">Alta</th>
                <th scope="col">Último acceso</th>
              </tr>
            </thead>
            <tbody>
              {pagina.elementos.map((c) => (
                <tr key={c.id}>
                  <td>
                    <a className="area-admin-nombre" href={`/admin/area-penasagra/cuentas/${c.id}`}>
                      <strong>
                        {c.nombre} {c.apellidos}
                      </strong>
                    </a>
                    <small className="area-admin-correo-fila">{c.correo}</small>
                  </td>
                  <td>
                    <span className={`status-pill ${claseEstado(c.estado)}`}>{ESTADOS_CUENTA[c.estado]}</span>
                    <small>{c.verificada ? 'Correo verificado' : 'Sin verificar'}</small>
                  </td>
                  <td>{fechaHora(c.creado_en)}</td>
                  <td>{fechaHora(c.ultimo_acceso_en)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {!pagina.elementos.length && (
          <div className="admin-empty">
            <Users size={30} aria-hidden="true" />
            <h3>{filtrando ? 'No hay cuentas que coincidan.' : 'Todavía no hay cuentas.'}</h3>
            <p>{filtrando ? 'Cambia la búsqueda o los filtros.' : 'Las cuentas aparecerán aquí cuando alguien se registre en el Área Peñasagra.'}</p>
          </div>
        )}
      </div>
      <Paginacion total={pagina.total} limite={pagina.limite} desplazamiento={pagina.desplazamiento} mostrados={pagina.elementos.length} onCambiar={onPagina} />
    </>
  );
}

export default function Cuentas({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosCuentas>(() => filtrosDe(parametrosIniciales()));
  const [busqueda, setBusqueda] = useState(filtros.q);
  const [desplazamiento, setDesplazamiento] = useState(0);

  // La búsqueda espera a que se deje de escribir; los desplegables se aplican al momento. Un
  // cambio de búsqueda o de filtro vuelve a la primera página.
  useEffect(() => {
    const t = setTimeout(() => {
      const q = filtros.q.trim();
      if (q === busqueda) return;
      setBusqueda(q);
      setDesplazamiento(0);
    }, ESPERA_BUSQUEDA);
    return () => clearTimeout(t);
  }, [filtros.q, busqueda]);
  const cambiarFiltros = (f: FiltrosCuentas) => {
    if (f.estado !== filtros.estado || f.verificada !== filtros.verificada) setDesplazamiento(0);
    setFiltros(f);
  };

  const url =
    '/api/admin/area/cuentas' +
    consulta({
      q: busqueda,
      estado: filtros.estado,
      verificada: filtros.verificada,
      limite: POR_PAGINA,
      desplazamiento,
    });
  const { estado, cargar } = useDatosPanel<Pagina<CuentaPanel>>(url, onSinSesion);
  const filtrando = Boolean(busqueda || filtros.estado || filtros.verificada);

  return (
    <section className="admin-card" aria-busy={estado.tipo === 'carga'}>
      <FiltrosLista filtros={filtros} onCambiar={cambiarFiltros} />
      {estado.tipo === 'carga' ? (
        <p className="area-admin-cargando" role="status">
          Cargando cuentas…
        </p>
      ) : estado.tipo === 'error' ? (
        <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
      ) : (
        <TablaCuentas pagina={estado.datos} filtrando={filtrando} onPagina={setDesplazamiento} />
      )}
    </section>
  );
}
