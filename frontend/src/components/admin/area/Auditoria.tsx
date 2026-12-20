/**
 * Registro de acciones sensibles del área en el panel (feature 013, US8, FR-039): filtros por
 * entidad, identificador, actor y fechas (días peninsulares, ambos incluidos) y paginación.
 */
import { useEffect, useState } from 'react';
import { History } from 'lucide-react';
import { consulta, POR_PAGINA, type Pagina, type RegistroAuditoria } from './lib/api';
import { ACTORES } from './lib/formato';
import { ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel } from './comun';
import { TablaAuditoria } from './FichaCuenta';

export type FiltrosAuditoria = {
  entidad: string;
  entidad_id: string;
  actor_tipo: '' | keyof typeof ACTORES;
  desde: string;
  hasta: string;
};

const FECHA = /^\d{4}-\d{2}-\d{2}$/;

export function filtrosAuditoriaDe(p: URLSearchParams): FiltrosAuditoria {
  const actor = p.get('actor_tipo');
  const fecha = (v: string | null) => (v && FECHA.test(v) ? v : '');
  return {
    entidad: p.get('entidad') === 'cuenta' ? 'cuenta' : '',
    entidad_id: (p.get('entidad_id') ?? '').replace(/\D/g, '').slice(0, 10),
    actor_tipo: actor === 'administrador' || actor === 'cuenta' || actor === 'sistema' ? actor : '',
    desde: fecha(p.get('desde')),
    hasta: fecha(p.get('hasta')),
  };
}

/** Error de las fechas antes de pedir nada: «desde» no puede ser posterior a «hasta». */
export function errorFechas(f: Pick<FiltrosAuditoria, 'desde' | 'hasta'>): string | null {
  return f.desde && f.hasta && f.desde > f.hasta ? 'La fecha «desde» no puede ser posterior a «hasta».' : null;
}

export function FiltrosRegistro({ filtros, onCambiar, error }: { filtros: FiltrosAuditoria; onCambiar: (f: FiltrosAuditoria) => void; error: string | null }) {
  const cambiar = (clave: keyof FiltrosAuditoria, valor: string) => onCambiar({ ...filtros, [clave]: valor });
  return (
    <form className="area-admin-filtros-auditoria" role="search" aria-label="Filtrar la auditoría" onSubmit={(e) => e.preventDefault()}>
      <label>
        Sobre
        <select value={filtros.entidad} onChange={(e) => cambiar('entidad', e.target.value)}>
          <option value="">Todo</option>
          <option value="cuenta">Cuentas</option>
        </select>
      </label>
      <label>
        N.º de cuenta
        <input inputMode="numeric" pattern="[0-9]*" maxLength={10} value={filtros.entidad_id} onChange={(e) => cambiar('entidad_id', e.target.value.replace(/\D/g, ''))} />
      </label>
      <label>
        Quién
        <select value={filtros.actor_tipo} onChange={(e) => cambiar('actor_tipo', e.target.value)}>
          <option value="">Cualquiera</option>
          {Object.entries(ACTORES).map(([v, t]) => (
            <option key={v} value={v}>
              {t}
            </option>
          ))}
        </select>
      </label>
      <label>
        Desde
        <input
          type="date"
          value={filtros.desde}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? 'auditoria-fechas-error' : undefined}
          onChange={(e) => cambiar('desde', e.target.value)}
        />
      </label>
      <label>
        Hasta
        <input
          type="date"
          value={filtros.hasta}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? 'auditoria-fechas-error' : undefined}
          onChange={(e) => cambiar('hasta', e.target.value)}
        />
      </label>
      {error && (
        <p id="auditoria-fechas-error" className="area-error-campo" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}

export function ListaAuditoria({ pagina, filtrando, onPagina }: { pagina: Pagina<RegistroAuditoria>; filtrando: boolean; onPagina: (d: number) => void }) {
  return (
    <>
      {pagina.elementos.length ? (
        <TablaAuditoria filas={pagina.elementos} etiqueta="Acciones registradas" conEntidad />
      ) : (
        <div className="admin-empty">
          <History size={30} aria-hidden="true" />
          <h3>{filtrando ? 'No hay acciones que coincidan.' : 'Todavía no hay acciones registradas.'}</h3>
          <p>{filtrando ? 'Cambia los filtros.' : 'Aquí quedarán las altas, los cambios de correo y contraseña y las acciones del panel.'}</p>
        </div>
      )}
      <Paginacion total={pagina.total} limite={pagina.limite} desplazamiento={pagina.desplazamiento} mostrados={pagina.elementos.length} onCambiar={onPagina} />
    </>
  );
}

export default function Auditoria({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosAuditoria>(() => filtrosAuditoriaDe(parametrosIniciales()));
  const [aplicados, setAplicados] = useState(filtros);
  const [desplazamiento, setDesplazamiento] = useState(0);
  const error = errorFechas(filtros);

  // El número de cuenta espera a que se deje de escribir; unas fechas al revés no se piden.
  useEffect(() => {
    if (errorFechas(filtros)) return;
    const t = setTimeout(() => {
      setAplicados(filtros);
      setDesplazamiento(0);
    }, 300);
    return () => clearTimeout(t);
  }, [filtros]);

  const url = '/api/admin/area/auditoria' + consulta({ ...aplicados, limite: POR_PAGINA, desplazamiento });
  const { estado, cargar } = useDatosPanel<Pagina<RegistroAuditoria>>(url, onSinSesion);
  const filtrando = Object.values(aplicados).some(Boolean);

  return (
    <section className="admin-card" aria-busy={estado.tipo === 'carga'}>
      <FiltrosRegistro filtros={filtros} onCambiar={setFiltros} error={error} />
      {estado.tipo === 'carga' ? (
        <p className="area-admin-cargando" role="status">
          Cargando la auditoría…
        </p>
      ) : estado.tipo === 'error' ? (
        <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
      ) : (
        <ListaAuditoria pagina={estado.datos} filtrando={filtrando} onPagina={setDesplazamiento} />
      )}
    </section>
  );
}
