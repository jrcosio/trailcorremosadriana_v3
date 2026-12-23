/**
 * Cuotas y pagos del panel (feature 015 · US7, FR-041–FR-044, research R16, R18 y R22): todos los
 * pagos, del más reciente al más antiguo y paginados en la API, con la persona, la modalidad, el
 * concepto, los importes, las fechas, el estado en palabras, lo reembolsado y una alerta si hay
 * una incidencia abierta. Los filtros viven en la dirección, como en Socios: los enlaces del
 * resumen y de la ficha de la cuenta abren el listado ya filtrado. «Exportar CSV» descarga el
 * filtro tras confirmarlo. No existe ninguna acción que cree, cobre o cambie un pago (US7.7).
 */
import { useEffect, useState } from 'react';
import { CircleAlert, CreditCard, Download, Search, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import Dialogo from '@/area/componentes/Dialogo';
import { euros, fechaHoraPeninsular, numeroSocio } from '@/area/lib/formato';
import { consulta, POR_PAGINA, type CodigoPlan, type EstadoFiltroPago, type PagoFila, type PaginaPagosPanel, type Renovacion } from './lib/api';
import { clasePago, ESTADOS_FILTRO_PAGO } from './lib/formato';
import { ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel } from './comun';

export type FinalidadFiltro = 'cuota' | 'cuota_alta' | 'cuota_renovacion' | 'pedido_articulo';

export type FiltrosPagos = {
  q: string;
  estado: '' | EstadoFiltroPago;
  finalidad: '' | FinalidadFiltro;
  plan: '' | CodigoPlan;
  /** Feature 016 (FR-046). */
  renovacion: '' | Renovacion;
  con_incidencia: '' | 'true' | 'false';
  desde: string;
  hasta: string;
  pagado_desde: string;
  pagado_hasta: string;
  /** Solo desde la dirección («Ver pagos» de la ficha de la cuenta); se quita con un botón. */
  cuenta: string;
  desplazamiento: number;
};

export const SIN_FILTROS_PAGOS: FiltrosPagos = {
  q: '',
  estado: '',
  finalidad: '',
  plan: '',
  renovacion: '',
  con_incidencia: '',
  desde: '',
  hasta: '',
  pagado_desde: '',
  pagado_hasta: '',
  cuenta: '',
  desplazamiento: 0,
};

export const RUTA_PAGOS = '/admin/area-penasagra/pagos';
const ESPERA_BUSQUEDA = 300;
const BUSQUEDA_MAX = 100;
const FECHA = /^\d{4}-\d{2}-\d{2}$/;

/** Concepto en el filtro y en la tabla («alta o renovación», US7.1). */
export const FINALIDADES: Record<FinalidadFiltro, string> = {
  cuota: 'Cuotas (alta y renovación)',
  cuota_alta: 'Alta',
  cuota_renovacion: 'Renovación',
  // Feature 022 (FR-040).
  pedido_articulo: 'Artículos exclusivos',
};

/** Cómo se renueva la cuota de un pago (feature 016, FR-046). */
export const RENOVACIONES = { manual: 'Manual', automatica: 'Automática' } as const;

function uno<T extends string>(valor: string | null, permitidos: readonly T[]): T | '' {
  return permitidos.includes(valor as T) ? (valor as T) : '';
}

function fecha(valor: string | null): string {
  if (!valor || !FECHA.test(valor)) return '';
  const d = new Date(`${valor}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().startsWith(valor) ? valor : '';
}

/** Filtros a partir de los parámetros de la dirección, sin valores desconocidos (R16). */
export function filtrosPagosDeUrl(busqueda: string | URLSearchParams): FiltrosPagos {
  const p = typeof busqueda === 'string' ? new URLSearchParams(busqueda) : busqueda;
  const desde = Number(p.get('desplazamiento') ?? '0');
  const cuenta = p.get('cuenta') ?? '';
  return {
    q: (p.get('q') ?? '').slice(0, BUSQUEDA_MAX),
    estado: uno(p.get('estado'), Object.keys(ESTADOS_FILTRO_PAGO) as EstadoFiltroPago[]),
    finalidad: uno(p.get('finalidad'), Object.keys(FINALIDADES) as FinalidadFiltro[]),
    plan: uno(p.get('plan'), ['base', 'colaborador'] as const),
    renovacion: uno(p.get('renovacion'), ['manual', 'automatica'] as const),
    con_incidencia: uno(p.get('con_incidencia'), ['true', 'false'] as const),
    desde: fecha(p.get('desde')),
    hasta: fecha(p.get('hasta')),
    pagado_desde: fecha(p.get('pagado_desde')),
    pagado_hasta: fecha(p.get('pagado_hasta')),
    cuenta: /^[1-9][0-9]{0,17}$/.test(cuenta) ? cuenta : '',
    desplazamiento: Number.isInteger(desde) && desde > 0 ? desde : 0,
  };
}

/** Parámetros de la API y de la dirección: solo los filtros con valor, la búsqueda recortada. */
export function parametrosDePagos(f: FiltrosPagos): Record<string, string | number> {
  const { desplazamiento, ...resto } = f;
  const p: Record<string, string | number> = {};
  for (const [clave, valor] of Object.entries(resto)) {
    const v = clave === 'q' ? valor.trim() : valor;
    if (v) p[clave] = v;
  }
  if (desplazamiento > 0) p.desplazamiento = desplazamiento;
  return p;
}

export function urlDePagos(f: FiltrosPagos): string {
  return RUTA_PAGOS + consulta(parametrosDePagos(f));
}

export type ErrorFiltrosPagos = { grupo: 'creado' | 'cobrado'; mensaje: string };

/** «hasta» antes que «desde» no se pide: se avisa junto a los dos campos del intervalo. */
export function errorFiltrosPagos(f: FiltrosPagos): ErrorFiltrosPagos | null {
  if (f.desde && f.hasta && f.desde > f.hasta) return { grupo: 'creado', mensaje: 'La fecha final de creación no puede ser anterior a la inicial.' };
  if (f.pagado_desde && f.pagado_hasta && f.pagado_desde > f.pagado_hasta) return { grupo: 'cobrado', mensaje: 'La fecha final del cobro no puede ser anterior a la inicial.' };
  return null;
}

export function hayFiltrosPagos(f: FiltrosPagos): boolean {
  return Object.keys(parametrosDePagos({ ...f, desplazamiento: 0 })).length > 0;
}

type Opcion = [string, string];
const OPCIONES: Record<'estado' | 'finalidad' | 'plan' | 'renovacion' | 'con_incidencia', { etiqueta: string; todas: string; opciones: Opcion[] }> = {
  estado: { etiqueta: 'Estado', todas: 'Todos', opciones: Object.entries(ESTADOS_FILTRO_PAGO) },
  finalidad: { etiqueta: 'Concepto', todas: 'Todos', opciones: Object.entries(FINALIDADES) },
  plan: {
    etiqueta: 'Modalidad',
    todas: 'Todas',
    opciones: [
      ['base', 'Base'],
      ['colaborador', 'Colaborador'],
    ],
  },
  renovacion: { etiqueta: 'Renovación', todas: 'Todas', opciones: Object.entries(RENOVACIONES) },
  con_incidencia: {
    etiqueta: 'Incidencias',
    todas: 'Todas',
    opciones: [
      ['true', 'Con incidencia abierta'],
      ['false', 'Sin incidencia abierta'],
    ],
  },
};

const FECHAS: [keyof FiltrosPagos, string, ErrorFiltrosPagos['grupo']][] = [
  ['desde', 'Creado desde', 'creado'],
  ['hasta', 'Creado hasta', 'creado'],
  ['pagado_desde', 'Cobrado desde', 'cobrado'],
  ['pagado_hasta', 'Cobrado hasta', 'cobrado'],
];

export function FiltrosListaPagos({ filtros, error, onCambiar }: { filtros: FiltrosPagos; error: ErrorFiltrosPagos | null; onCambiar: (f: FiltrosPagos) => void }) {
  const cambiar = (clave: keyof FiltrosPagos, valor: string) => onCambiar({ ...filtros, [clave]: valor, desplazamiento: 0 });
  return (
    <form className="area-admin-filtros-socios" role="search" aria-label="Buscar y filtrar pagos" onSubmit={(e) => e.preventDefault()}>
      <div className="admin-search area-admin-busqueda-socios">
        <Search size={18} aria-hidden="true" />
        <input type="search" aria-label="Buscar pagos" placeholder="Nombre, apellidos, correo, n.º de pago o de socio" maxLength={BUSQUEDA_MAX} value={filtros.q} onChange={(e) => cambiar('q', e.target.value)} />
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
      {FECHAS.map(([clave, etiqueta, grupo]) => {
        const conError = error?.grupo === grupo ? true : undefined;
        return (
          <label key={clave}>
            {etiqueta}
            <input type="date" value={filtros[clave] as string} aria-invalid={conError} aria-describedby={conError ? 'pagos-fechas-error' : undefined} onChange={(e) => cambiar(clave, e.target.value)} />
          </label>
        );
      })}
      {error && (
        <p id="pagos-fechas-error" className="area-error-campo" role="alert">
          {error.mensaje}
        </p>
      )}
    </form>
  );
}

/** Concepto de la fila: «Alta», «Renovación» (la modalidad va en su columna) o el artículo. */
function conceptoCorto(p: PagoFila): string {
  return p.finalidad === 'cuota_alta' || p.finalidad === 'cuota_renovacion' ? FINALIDADES[p.finalidad] : p.concepto;
}

/** El importe cobrado solo se muestra si difiere del esperado (US7.1). */
export function cobradoDistinto(p: Pick<PagoFila, 'importe_centimos' | 'cobrado_centimos'>): boolean {
  return p.cobrado_centimos !== null && p.cobrado_centimos !== p.importe_centimos;
}

export function TablaPagos({ datos, desplazamiento, filtrando, onPagina }: { datos: PaginaPagosPanel; desplazamiento: number; filtrando: boolean; onPagina: (desplazamiento: number) => void }) {
  return (
    <>
      {datos.pagos.length > 0 ? (
        // La tabla se desplaza en horizontal en pantallas estrechas: la zona es enfocable (WCAG 2.1.1).
        <div className="admin-table-wrap" role="region" aria-label="Pagos" tabIndex={0}>
          <table className="admin-table area-admin-pagos">
            <thead>
              <tr>
                <th scope="col">Pago</th>
                <th scope="col">Persona</th>
                <th scope="col">Modalidad</th>
                <th scope="col">Concepto</th>
                <th scope="col">Renovación</th>
                <th scope="col">Importe</th>
                <th scope="col">Cobrado el</th>
                <th scope="col">Estado</th>
                <th scope="col">Reembolsado</th>
              </tr>
            </thead>
            <tbody>
              {datos.pagos.map((p) => (
                <tr key={p.id}>
                  <td>
                    <a className="area-admin-nombre" href={`${RUTA_PAGOS}/${p.id}`}>
                      <strong>Pago n.º {p.id}</strong>
                    </a>
                    <small>Creado el {fechaHoraPeninsular(p.creado_en)}</small>
                  </td>
                  <td>
                    {p.persona.estado_cuenta === 'baja' ? (
                      <strong>{p.persona.nombre}</strong>
                    ) : (
                      <a className="area-admin-nombre" href={`/admin/area-penasagra/cuentas/${p.persona.cuenta_id}`}>
                        <strong>{p.persona.nombre}</strong>
                      </a>
                    )}
                    {p.persona.numero_socio !== null && <small>Socio n.º {numeroSocio(p.persona.numero_socio)}</small>}
                  </td>
                  <td>{p.plan?.nombre ?? '—'}</td>
                  <td>{conceptoCorto(p)}</td>
                  <td>{p.renovacion ? RENOVACIONES[p.renovacion] : '—'}</td>
                  <td>
                    <strong>{euros(p.importe_centimos)}</strong>
                    {cobradoDistinto(p) && <small>Cobrado: {euros(p.cobrado_centimos ?? 0)}</small>}
                  </td>
                  <td>{p.pagado_en ? fechaHoraPeninsular(p.pagado_en) : '—'}</td>
                  <td>
                    <span className={`status-pill ${clasePago(p.estado, p.en_revision)}`}>{p.estado_texto}</span>
                    {p.incidencia_abierta && (
                      <small className="area-admin-alerta">
                        <CircleAlert size={14} aria-hidden="true" /> Incidencia abierta
                      </small>
                    )}
                  </td>
                  <td>{p.reembolsado_centimos > 0 ? euros(p.reembolsado_centimos) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="admin-empty">
          <CreditCard size={30} aria-hidden="true" />
          <h3>{filtrando ? 'No hay pagos que coincidan.' : 'Todavía no hay pagos.'}</h3>
          <p>{filtrando ? 'Cambia la búsqueda o los filtros.' : 'Un pago aparece aquí cuando una persona empieza a pagar en línea su cuota o un artículo.'}</p>
        </div>
      )}
      <Paginacion total={datos.total} limite={POR_PAGINA} desplazamiento={desplazamiento} mostrados={datos.pagos.length} onCambiar={onPagina} />
    </>
  );
}

/** Texto del diálogo de exportación: cuántas filas lleva el archivo y que queda registrado. */
export function textoExportarPagos(total: number, filtrando: boolean): string {
  const filas = total === 1 ? '1 pago' : `${total} pagos`;
  return `El archivo llevará ${filas}${filtrando ? ' con los filtros actuales' : ''}: fechas, persona, número de socio, modalidad, concepto, importes, estado, incidencia y referencia de la operación. La exportación queda registrada en la auditoría.`;
}

/** Nombre del archivo de `Content-Disposition` («pagos-2026-12-21.csv»), o uno de respaldo. */
export function nombreArchivoPagos(disposicion: string | null): string {
  return /filename="([^"]+)"/.exec(disposicion ?? '')?.[1] ?? 'pagos.csv';
}

type PropsExportar = { abierto: boolean; total: number; filtrando: boolean; enviando: boolean; error: string | null; onConfirmar: () => void; onCerrar: () => void };

export function DialogoExportarPagos({ abierto, total, filtrando, enviando, error, onConfirmar, onCerrar }: PropsExportar) {
  return (
    <Dialogo abierto={abierto} titulo="Exportar los pagos a CSV" onCerrar={onCerrar}>
      <p>{textoExportarPagos(total, filtrando)}</p>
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

/** Aviso del filtro por cuenta, que no tiene campo propio: dice cuál es y permite quitarlo. */
export function FiltroCuenta({ cuenta, onQuitar }: { cuenta: string; onQuitar: () => void }) {
  return (
    <p className="area-admin-filtro-fijo">
      <span>
        Solo los pagos de la <a href={`/admin/area-penasagra/cuentas/${cuenta}`}>cuenta n.º {cuenta}</a>.
      </span>
      <button type="button" className="button secondary" onClick={onQuitar}>
        <X size={15} aria-hidden="true" /> Ver todos los pagos
      </button>
    </p>
  );
}

export default function Pagos({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosPagos>(() => filtrosPagosDeUrl(parametrosIniciales()));
  const [aplicados, setAplicados] = useState(filtros);
  const [exportar, setExportar] = useState<{ enviando: boolean; error: string | null } | null>(null);
  const error = errorFiltrosPagos(filtros);

  // La búsqueda espera a que se deje de escribir; los demás filtros se aplican al momento. Unas
  // fechas al revés no se piden.
  useEffect(() => {
    if (errorFiltrosPagos(filtros) || urlDePagos(filtros) === urlDePagos(aplicados)) return;
    const t = setTimeout(() => setAplicados(filtros), filtros.q !== aplicados.q ? ESPERA_BUSQUEDA : 0);
    return () => clearTimeout(t);
  }, [filtros, aplicados]);

  // La dirección refleja lo aplicado (sin añadir entradas al historial).
  useEffect(() => {
    const destino = urlDePagos(aplicados);
    if (window.location.pathname + window.location.search !== destino) window.history.replaceState(window.history.state, '', destino);
  }, [aplicados]);

  const url = '/api/admin/area/pagos' + consulta({ ...parametrosDePagos(aplicados), limite: POR_PAGINA });
  const { estado, cargar } = useDatosPanel<PaginaPagosPanel>(url, onSinSesion);
  const filtrando = hayFiltrosPagos(aplicados);
  const total = estado.tipo === 'ok' ? estado.datos.total : 0;

  const aplicar = (f: FiltrosPagos) => {
    setFiltros(f);
    setAplicados(f);
  };

  const descargar = async () => {
    setExportar({ enviando: true, error: null });
    try {
      // Los mismos filtros que el listado, sin paginar (R22).
      const r = await apiFetch('/api/admin/area/pagos/exportar' + consulta(parametrosDePagos({ ...aplicados, desplazamiento: 0 })));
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
      enlace.download = nombreArchivoPagos(r.headers.get('Content-Disposition'));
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
        <h3>Cuotas y pagos</h3>
        <button type="button" className="button secondary" disabled={estado.tipo !== 'ok'} onClick={() => setExportar({ enviando: false, error: null })}>
          <Download size={16} aria-hidden="true" /> Exportar CSV
        </button>
      </div>
      <p className="area-admin-nota-lista">Los pagos los crea y los confirma Stripe: aquí se consultan, pero no se pueden crear, cobrar ni cambiar sus importes.</p>
      {aplicados.cuenta && <FiltroCuenta cuenta={aplicados.cuenta} onQuitar={() => aplicar({ ...filtros, cuenta: '', desplazamiento: 0 })} />}
      <FiltrosListaPagos filtros={filtros} error={error} onCambiar={setFiltros} />
      {estado.tipo === 'carga' ? (
        <p className="area-admin-cargando" role="status">
          Cargando pagos…
        </p>
      ) : estado.tipo === 'error' ? (
        <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
      ) : (
        <TablaPagos datos={estado.datos} desplazamiento={aplicados.desplazamiento} filtrando={filtrando} onPagina={(d) => aplicar({ ...aplicados, desplazamiento: d })} />
      )}
      <DialogoExportarPagos abierto={exportar !== null} total={total} filtrando={filtrando} enviando={exportar?.enviando ?? false} error={exportar?.error ?? null} onConfirmar={() => void descargar()} onCerrar={() => setExportar(null)} />
    </section>
  );
}
