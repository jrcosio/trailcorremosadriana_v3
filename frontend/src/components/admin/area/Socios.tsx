/**
 * Socios en el panel (feature 014, US5, FR-031–FR-033, research R15 y R22): búsqueda por nombre,
 * apellidos, correo o número; filtros por estado, modalidad, renovación, origen y fechas; tabla
 * paginada en la API (nunca se cargan todos) y exportación CSV del filtro, con confirmación.
 * Los filtros viven en la dirección: los enlaces del resumen abren el listado ya filtrado.
 *
 * Feature 015 · US7.8 (FR-046): `admin_desde` y `admin_hasta` (socios con alguna anualidad
 * registrada por administración en el periodo) llegan solo desde el resumen. No tienen campo
 * propio: se avisan encima de los filtros y se pueden quitar.
 */
import { useEffect, useState } from 'react';
import { Download, Search, Users, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import Dialogo from '@/area/componentes/Dialogo';
import { fechaPeninsular, numeroSocio } from '@/area/lib/formato';
import { consulta, POR_PAGINA, type CodigoPlan, type EstadoCuenta, type EstadoMembresia, type OrigenAnualidad, type Pagina, type Renovacion, type SocioFila } from './lib/api';
import { claseMembresia, ESTADOS_CUENTA, ESTADOS_MEMBRESIA, ORIGENES } from './lib/formato';
import { ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel } from './comun';
import { nombreSocio } from './FichaSocio';

export type FiltrosSocios = {
  q: string;
  estado: '' | EstadoMembresia;
  estado_cuenta: '' | EstadoCuenta;
  plan: '' | CodigoPlan;
  renovacion: '' | Renovacion;
  origen_alta: '' | OrigenAnualidad;
  alta_desde: string;
  alta_hasta: string;
  vence_desde: string;
  vence_hasta: string;
  caducan_en_dias: string;
  /** Feature 015 · US7.8: anualidades `manual` o `cortesia` registradas en el periodo (R16). */
  admin_desde: string;
  admin_hasta: string;
  desplazamiento: number;
};

export const SIN_FILTROS: FiltrosSocios = {
  q: '',
  estado: '',
  estado_cuenta: '',
  plan: '',
  renovacion: '',
  origen_alta: '',
  alta_desde: '',
  alta_hasta: '',
  vence_desde: '',
  vence_hasta: '',
  caducan_en_dias: '',
  admin_desde: '',
  admin_hasta: '',
  desplazamiento: 0,
};

export const RUTA_SOCIOS = '/admin/area-penasagra/socios';
const ESPERA_BUSQUEDA = 300;
const BUSQUEDA_MAX = 100;
const FECHA = /^\d{4}-\d{2}-\d{2}$/;

const RENOVACIONES: Record<Renovacion, string> = { manual: 'Manual', automatica: 'Automática' };

/** Un valor si está en la lista; si no, vacío (un filtro desconocido en la URL se descarta). */
function uno<T extends string>(valor: string | null, permitidos: readonly T[]): T | '' {
  return permitidos.includes(valor as T) ? (valor as T) : '';
}

/** Una fecha `aaaa-mm-dd` que existe; cualquier otra cosa, vacío. */
function fecha(valor: string | null): string {
  if (!valor || !FECHA.test(valor)) return '';
  const d = new Date(`${valor}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().startsWith(valor) ? valor : '';
}

/** Filtros a partir de los parámetros de la dirección, sin valores desconocidos (R15). */
export function filtrosDeUrl(busqueda: string | URLSearchParams): FiltrosSocios {
  const p = typeof busqueda === 'string' ? new URLSearchParams(busqueda) : busqueda;
  const dias = p.get('caducan_en_dias') ?? '';
  const desde = Number(p.get('desplazamiento') ?? '0');
  return {
    q: (p.get('q') ?? '').slice(0, BUSQUEDA_MAX),
    estado: uno(p.get('estado'), Object.keys(ESTADOS_MEMBRESIA) as EstadoMembresia[]),
    estado_cuenta: uno(p.get('estado_cuenta'), Object.keys(ESTADOS_CUENTA) as EstadoCuenta[]),
    plan: uno(p.get('plan'), ['base', 'colaborador'] as const),
    renovacion: uno(p.get('renovacion'), Object.keys(RENOVACIONES) as Renovacion[]),
    origen_alta: uno(p.get('origen_alta'), Object.keys(ORIGENES) as OrigenAnualidad[]),
    alta_desde: fecha(p.get('alta_desde')),
    alta_hasta: fecha(p.get('alta_hasta')),
    vence_desde: fecha(p.get('vence_desde')),
    vence_hasta: fecha(p.get('vence_hasta')),
    caducan_en_dias: /^[1-9][0-9]{0,2}$/.test(dias) && Number(dias) <= 366 ? dias : '',
    admin_desde: fecha(p.get('admin_desde')),
    admin_hasta: fecha(p.get('admin_hasta')),
    desplazamiento: Number.isInteger(desde) && desde > 0 ? desde : 0,
  };
}

/** Parámetros de la API y de la dirección: solo los filtros con valor, la búsqueda recortada. */
export function parametrosDeFiltros(f: FiltrosSocios): Record<string, string | number> {
  const { desplazamiento, ...resto } = f;
  const p: Record<string, string | number> = {};
  for (const [clave, valor] of Object.entries(resto)) {
    const v = clave === 'q' ? valor.trim() : valor;
    if (v) p[clave] = v;
  }
  if (desplazamiento > 0) p.desplazamiento = desplazamiento;
  return p;
}

/** Dirección del listado con estos filtros (enlazable desde el resumen y desde la ficha). */
export function urlDeFiltros(f: FiltrosSocios): string {
  return RUTA_SOCIOS + consulta(parametrosDeFiltros(f));
}

export type ErrorFiltros = { grupo: 'alta' | 'vence' | 'admin'; mensaje: string };

/** «hasta» antes que «desde» no se pide: se avisa junto a los dos campos del intervalo. */
export function errorFiltros(f: FiltrosSocios): ErrorFiltros | null {
  if (f.alta_desde && f.alta_hasta && f.alta_desde > f.alta_hasta) return { grupo: 'alta', mensaje: 'La fecha final del alta no puede ser anterior a la inicial.' };
  if (f.vence_desde && f.vence_hasta && f.vence_desde > f.vence_hasta) return { grupo: 'vence', mensaje: 'La fecha final del vencimiento no puede ser anterior a la inicial.' };
  if (f.admin_desde && f.admin_hasta && f.admin_desde > f.admin_hasta) return { grupo: 'admin', mensaje: 'La fecha final del registro por administración no puede ser anterior a la inicial.' };
  return null;
}

export function hayFiltros(f: FiltrosSocios): boolean {
  return Object.keys(parametrosDeFiltros({ ...f, desplazamiento: 0 })).length > 0;
}

type Opcion = [string, string];
const OPCIONES: Record<'estado' | 'estado_cuenta' | 'plan' | 'renovacion' | 'origen_alta', { etiqueta: string; todas: string; opciones: Opcion[] }> = {
  estado: { etiqueta: 'Membresía', todas: 'Todas', opciones: Object.entries(ESTADOS_MEMBRESIA) },
  estado_cuenta: { etiqueta: 'Cuenta', todas: 'Todas', opciones: Object.entries(ESTADOS_CUENTA) },
  plan: {
    etiqueta: 'Modalidad',
    todas: 'Todas',
    opciones: [
      ['base', 'Base'],
      ['colaborador', 'Colaborador'],
    ],
  },
  renovacion: { etiqueta: 'Renovación', todas: 'Todas', opciones: Object.entries(RENOVACIONES) },
  origen_alta: { etiqueta: 'Origen del alta', todas: 'Todos', opciones: Object.entries(ORIGENES) },
};

const FECHAS: [keyof FiltrosSocios, string][] = [
  ['alta_desde', 'Alta desde'],
  ['alta_hasta', 'Alta hasta'],
  ['vence_desde', 'Vence desde'],
  ['vence_hasta', 'Vence hasta'],
];

export function FiltrosListaSocios({ filtros, error, onCambiar }: { filtros: FiltrosSocios; error: ErrorFiltros | null; onCambiar: (f: FiltrosSocios) => void }) {
  const cambiar = (clave: keyof FiltrosSocios, valor: string) => onCambiar({ ...filtros, [clave]: valor, desplazamiento: 0 });
  const conError = (clave: string) => (error && clave.startsWith(error.grupo) ? true : undefined);
  return (
    <form className="area-admin-filtros-socios" role="search" aria-label="Buscar y filtrar socios" onSubmit={(e) => e.preventDefault()}>
      <div className="admin-search area-admin-busqueda-socios">
        <Search size={18} aria-hidden="true" />
        <input type="search" aria-label="Buscar socios" placeholder="Nombre, apellidos, correo o número" maxLength={BUSQUEDA_MAX} value={filtros.q} onChange={(e) => cambiar('q', e.target.value)} />
      </div>
      {(Object.keys(OPCIONES) as (keyof typeof OPCIONES)[]).map((clave) => (
        <label key={clave}>
          {OPCIONES[clave].etiqueta}
          <select value={filtros[clave]} onChange={(e) => cambiar(clave, e.target.value)}>
            <option value="">{OPCIONES[clave].todas}</option>
            {OPCIONES[clave].opciones.map(([v, t]) => (
              <option key={v} value={v}>
                {t}
              </option>
            ))}
          </select>
        </label>
      ))}
      {FECHAS.map(([clave, etiqueta]) => (
        <label key={clave}>
          {etiqueta}
          <input type="date" value={filtros[clave] as string} aria-invalid={conError(clave)} aria-describedby={conError(clave) ? 'socios-fechas-error' : undefined} onChange={(e) => cambiar(clave, e.target.value)} />
        </label>
      ))}
      <label>
        Caducan en (días)
        <input type="number" inputMode="numeric" min={1} max={366} value={filtros.caducan_en_dias} onChange={(e) => cambiar('caducan_en_dias', e.target.value.replace(/\D/g, '').slice(0, 3))} />
      </label>
      {error && (
        <p id="socios-fechas-error" className="area-error-campo" role="alert">
          {error.mensaje}
        </p>
      )}
    </form>
  );
}

/** «del 21/11/2026 al 21/12/2026», «desde el …» o «hasta el …» (los días de la dirección). */
function intervalo(desde: string, hasta: string): string {
  const dia = (d: string) => d.split('-').reverse().join('/');
  if (desde && hasta) return `del ${dia(desde)} al ${dia(hasta)}`;
  return desde ? `desde el ${dia(desde)}` : `hasta el ${dia(hasta)}`;
}

/** Aviso del filtro que llega del resumen (US7.8): dice cuál es y permite quitarlo. */
export function FiltroAdministracion({ desde, hasta, onQuitar }: { desde: string; hasta: string; onQuitar: () => void }) {
  return (
    <p className="area-admin-filtro-fijo">
      <span>Solo socios con anualidades registradas por administración {intervalo(desde, hasta)}.</span>
      <button type="button" className="button secondary" onClick={onQuitar}>
        <X size={15} aria-hidden="true" /> Quitar este filtro
      </button>
    </p>
  );
}

export function TablaSocios({ pagina, filtrando, onPagina }: { pagina: Pagina<SocioFila>; filtrando: boolean; onPagina: (desplazamiento: number) => void }) {
  return (
    <>
      {pagina.elementos.length > 0 ? (
        // La tabla se desplaza en horizontal en pantallas estrechas: la zona es enfocable (WCAG 2.1.1).
        <div className="admin-table-wrap" role="region" aria-label="Socios" tabIndex={0}>
          <table className="admin-table area-admin-socios">
            <thead>
              <tr>
                <th scope="col">N.º</th>
                <th scope="col">Socio</th>
                <th scope="col">Modalidad</th>
                <th scope="col">Membresía</th>
                <th scope="col">Alta inicial</th>
                <th scope="col">Vencimiento</th>
                <th scope="col">Renovación</th>
                <th scope="col">Origen del alta</th>
              </tr>
            </thead>
            <tbody>
              {pagina.elementos.map((s) => (
                <tr key={s.id}>
                  <td>
                    <strong>{numeroSocio(s.numero)}</strong>
                  </td>
                  <td>
                    <a className="area-admin-nombre" href={`${RUTA_SOCIOS}/${s.id}`}>
                      <strong>{nombreSocio(s)}</strong>
                    </a>
                    <small className="area-admin-correo-fila">{s.correo}</small>
                  </td>
                  <td>{s.plan.nombre}</td>
                  <td>
                    <span className={`status-pill ${claseMembresia(s.estado)}`}>{ESTADOS_MEMBRESIA[s.estado]}</span>
                    {s.estado_cuenta !== 'activa' && <small>Cuenta {ESTADOS_CUENTA[s.estado_cuenta].toLowerCase()}</small>}
                  </td>
                  <td>{fechaPeninsular(s.alta)}</td>
                  <td>{s.vencimiento ? fechaPeninsular(s.vencimiento) : '—'}</td>
                  <td>{RENOVACIONES[s.renovacion]}</td>
                  <td>{ORIGENES[s.origen_alta]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="admin-empty">
          <Users size={30} aria-hidden="true" />
          <h3>{filtrando ? 'No hay socios que coincidan.' : 'Todavía no hay socios.'}</h3>
          <p>{filtrando ? 'Cambia la búsqueda o los filtros.' : 'Un socio aparece aquí al registrar su primera anualidad desde la ficha de su cuenta.'}</p>
        </div>
      )}
      <Paginacion total={pagina.total} limite={pagina.limite} desplazamiento={pagina.desplazamiento} mostrados={pagina.elementos.length} onCambiar={onPagina} />
    </>
  );
}

/** Texto del diálogo de exportación: cuántas filas lleva el archivo y que queda registrado. */
export function textoExportar(total: number, filtrando: boolean): string {
  const filas = total === 1 ? '1 socio' : `${total} socios`;
  return `El archivo llevará ${filas}${filtrando ? ' con los filtros actuales' : ''}: número, nombre, apellidos, correo, modalidad, estados, fechas, renovación y origen del alta. La exportación queda registrada en la auditoría.`;
}

/** Nombre del archivo de `Content-Disposition`, o uno de respaldo. */
export function nombreArchivo(disposicion: string | null): string {
  return /filename="([^"]+)"/.exec(disposicion ?? '')?.[1] ?? 'socios.csv';
}

type PropsExportar = { abierto: boolean; total: number; filtrando: boolean; enviando: boolean; error: string | null; onConfirmar: () => void; onCerrar: () => void };

export function DialogoExportar({ abierto, total, filtrando, enviando, error, onConfirmar, onCerrar }: PropsExportar) {
  return (
    <Dialogo abierto={abierto} titulo="Exportar los socios a CSV" onCerrar={onCerrar}>
      <p>{textoExportar(total, filtrando)}</p>
      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}
      <div className="area-dialogo-botones">
        <button type="button" className="button secondary" onClick={onCerrar}>
          Cancelar
        </button>
        <button type="button" className="button" disabled={enviando} onClick={onConfirmar}>
          <Download size={16} aria-hidden="true" /> {enviando ? 'Exportando…' : 'Exportar'}
        </button>
      </div>
    </Dialogo>
  );
}

export default function Socios({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosSocios>(() => filtrosDeUrl(parametrosIniciales()));
  const [aplicados, setAplicados] = useState(filtros);
  const [exportar, setExportar] = useState<{ enviando: boolean; error: string | null } | null>(null);
  const error = errorFiltros(filtros);

  // La búsqueda espera a que se deje de escribir; los demás filtros se aplican al momento. Unas
  // fechas al revés no se piden.
  useEffect(() => {
    if (errorFiltros(filtros) || urlDeFiltros(filtros) === urlDeFiltros(aplicados)) return;
    const t = setTimeout(() => setAplicados(filtros), filtros.q !== aplicados.q ? ESPERA_BUSQUEDA : 0);
    return () => clearTimeout(t);
  }, [filtros, aplicados]);

  // La dirección refleja lo aplicado (sin añadir entradas al historial).
  useEffect(() => {
    const destino = urlDeFiltros(aplicados);
    if (window.location.pathname + window.location.search !== destino) window.history.replaceState(window.history.state, '', destino);
  }, [aplicados]);

  const url = '/api/admin/area/socios' + consulta({ ...parametrosDeFiltros(aplicados), limite: POR_PAGINA });
  const { estado, cargar } = useDatosPanel<Pagina<SocioFila>>(url, onSinSesion);
  const filtrando = hayFiltros(aplicados);
  const total = estado.tipo === 'ok' ? estado.datos.total : 0;

  const irAPagina = (d: number) => {
    const f = { ...aplicados, desplazamiento: d };
    setFiltros(f);
    setAplicados(f);
  };

  const descargar = async () => {
    setExportar({ enviando: true, error: null });
    try {
      // Los mismos filtros que el listado, sin paginar (R22).
      const r = await apiFetch('/api/admin/area/socios/exportar' + consulta(parametrosDeFiltros({ ...aplicados, desplazamiento: 0 })));
      if (r.status === 401) {
        setExportar(null);
        onSinSesion();
        return;
      }
      if (!r.ok) {
        const cuerpo = (await r.json().catch(() => null)) as { error?: string } | null;
        setExportar({ enviando: false, error: cuerpo?.error ?? 'No se ha podido exportar. Inténtalo de nuevo.' });
        return;
      }
      const enlace = document.createElement('a');
      enlace.href = URL.createObjectURL(await r.blob());
      enlace.download = nombreArchivo(r.headers.get('Content-Disposition'));
      document.body.append(enlace);
      enlace.click();
      enlace.remove();
      setTimeout(() => URL.revokeObjectURL(enlace.href), 1000);
      setExportar(null);
    } catch {
      setExportar({ enviando: false, error: 'No se ha podido conectar con el servidor. Inténtalo de nuevo.' });
    }
  };

  return (
    <section className="admin-card" aria-busy={estado.tipo === 'carga'}>
      <div className="admin-card-head area-admin-cabecera-lista">
        <h3>Socios</h3>
        <button type="button" className="button secondary" disabled={estado.tipo !== 'ok'} onClick={() => setExportar({ enviando: false, error: null })}>
          <Download size={16} aria-hidden="true" /> Exportar CSV
        </button>
      </div>
      {(aplicados.admin_desde || aplicados.admin_hasta) && (
        <FiltroAdministracion
          desde={aplicados.admin_desde}
          hasta={aplicados.admin_hasta}
          onQuitar={() => {
            const f = { ...filtros, admin_desde: '', admin_hasta: '', desplazamiento: 0 };
            setFiltros(f);
            setAplicados(f);
          }}
        />
      )}
      {error?.grupo === 'admin' && (
        <p className="area-error-campo" role="alert">
          {error.mensaje}
        </p>
      )}
      <FiltrosListaSocios filtros={filtros} error={error?.grupo === 'admin' ? null : error} onCambiar={setFiltros} />
      {estado.tipo === 'carga' ? (
        <p className="area-admin-cargando" role="status">
          Cargando socios…
        </p>
      ) : estado.tipo === 'error' ? (
        <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
      ) : (
        <TablaSocios pagina={estado.datos} filtrando={filtrando} onPagina={irAPagina} />
      )}
      <DialogoExportar abierto={exportar !== null} total={total} filtrando={filtrando} enviando={exportar?.enviando ?? false} error={exportar?.error ?? null} onConfirmar={() => void descargar()} onCerrar={() => setExportar(null)} />
    </section>
  );
}
