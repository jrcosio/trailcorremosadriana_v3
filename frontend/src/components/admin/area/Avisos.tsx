/**
 * Avisos del panel (feature 017 · US6, FR-025–FR-027, research R17): los correos sobre la cuota,
 * con una pestaña por resultado y su total, y filtros por tipo, socio y fechas en la dirección. Cada
 * fila dice a quién, qué, cuándo tocaba y qué pasó; nunca la dirección ni el contenido del correo
 * (FR-026). «Reintentar» devuelve un fallido a la cola con los datos de hoy o lo deja omitido si ya
 * no procede. Desde aquí no se redacta ni se envía nada a varias personas (FR-031).
 */
import { useEffect, useRef, useState, type MouseEvent, type ReactNode } from 'react';
import { BellRing, CircleAlert, RotateCw, Search, ShieldCheck, X } from 'lucide-react';
import { fechaHoraPeninsular, numeroSocio } from '@/area/lib/formato';
import { consulta, enviarPanel, POR_PAGINA, type AvisoPanel, type AvisoReintentado, type EstadoAviso, type PaginaAvisos, type TipoAviso } from './lib/api';
import { ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel } from './comun';

export const RUTA_AVISOS = '/admin/area-penasagra/avisos';
const ESPERA_BUSQUEDA = 300;
const BUSQUEDA_MAX = 100;
const FECHA = /^\d{4}-\d{2}-\d{2}$/;

/** Las pestañas, en este orden, y lo que dice cada una cuando está vacía. */
export const PESTANAS: Record<EstadoAviso, { titulo: string; vacia: string; explicacion: string }> = {
  pendiente: { titulo: 'En cola', vacia: 'No hay avisos en cola.', explicacion: 'Cuando toca avisar a alguien, el aviso espera aquí hasta que sale.' },
  fallido: { titulo: 'Fallidos', vacia: 'No hay avisos fallidos.', explicacion: 'Aquí quedan los que el servidor de correo no ha aceptado, para reintentarlos.' },
  enviado: { titulo: 'Enviados', vacia: 'Todavía no se ha enviado ningún aviso.', explicacion: 'Aquí queda cada aviso que sale, con su fecha.' },
  omitido: { titulo: 'Omitidos', vacia: 'No hay avisos omitidos.', explicacion: 'Aquí quedan los que no se enviaron porque ya no procedían, con el motivo.' },
};
const ESTADOS = Object.keys(PESTANAS) as EstadoAviso[];

export const TIPOS_AVISO: Record<TipoAviso, string> = {
  vencimiento: 'Fin de la cuota',
  proximo_cargo: 'Próximo cargo',
  caducada: 'Membresía caducada',
  alta: 'Confirmación de alta',
  renovacion: 'Confirmación de renovación',
  cobro_fallido: 'Cobro fallido',
  renovacion_activada: 'Renovación automática activada',
  renovacion_desactivada: 'Renovación automática desactivada',
  cuota_cambiada: 'Cambio de cuota',
};

export type FiltrosAvisos = {
  estado: EstadoAviso;
  tipo: '' | TipoAviso;
  q: string;
  desde: string;
  hasta: string;
  /** Solo desde la dirección («Ver todos» de la ficha del socio); se quita con un botón. */
  socio: string;
  desplazamiento: number;
};

export const SIN_FILTROS_AVISOS: FiltrosAvisos = { estado: 'pendiente', tipo: '', q: '', desde: '', hasta: '', socio: '', desplazamiento: 0 };

function fecha(valor: string | null): string {
  if (!valor || !FECHA.test(valor)) return '';
  const d = new Date(`${valor}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().startsWith(valor) ? valor : '';
}

/** Filtros a partir de la dirección, sin valores desconocidos. Sin `estado` se abre «En cola». */
export function filtrosAvisosDeUrl(busqueda: string | URLSearchParams): FiltrosAvisos {
  const p = typeof busqueda === 'string' ? new URLSearchParams(busqueda) : busqueda;
  const estado = p.get('estado') as EstadoAviso;
  const tipo = p.get('tipo') ?? '';
  const socio = p.get('socio') ?? '';
  const desplazamiento = Number(p.get('desplazamiento') ?? '0');
  return {
    estado: ESTADOS.includes(estado) ? estado : 'pendiente',
    tipo: Object.hasOwn(TIPOS_AVISO, tipo) ? (tipo as TipoAviso) : '',
    q: (p.get('q') ?? '').slice(0, BUSQUEDA_MAX),
    desde: fecha(p.get('desde')),
    hasta: fecha(p.get('hasta')),
    socio: /^[1-9][0-9]{0,17}$/.test(socio) ? socio : '',
    desplazamiento: Number.isInteger(desplazamiento) && desplazamiento > 0 ? desplazamiento : 0,
  };
}

/** Parámetros de la API y de la dirección: el estado siempre y los demás solo con valor. */
export function parametrosDeAvisos(f: FiltrosAvisos): Record<string, string | number> {
  const p: Record<string, string | number> = { estado: f.estado };
  for (const clave of ['tipo', 'q', 'desde', 'hasta', 'socio'] as const) {
    const valor = f[clave].trim();
    if (valor) p[clave] = valor;
  }
  if (f.desplazamiento > 0) p.desplazamiento = f.desplazamiento;
  return p;
}

export function urlDeAvisos(f: FiltrosAvisos): string {
  return RUTA_AVISOS + consulta(parametrosDeAvisos(f));
}

/** «hasta» antes que «desde» no se pide: se avisa junto a los dos campos. */
export function errorFiltrosAvisos(f: FiltrosAvisos): string | null {
  return f.desde && f.hasta && f.desde > f.hasta ? 'La fecha final no puede ser anterior a la inicial.' : null;
}

/** Si algún filtro, además de la pestaña, recorta el listado. */
export function hayFiltrosAvisos(f: FiltrosAvisos): boolean {
  return Object.keys(parametrosDeAvisos({ ...f, desplazamiento: 0 })).length > 1;
}

// ── La fila de un aviso (también en la ficha del socio) ─────────────────────────────────────

const CLASES: Record<EstadoAviso, string> = { pendiente: 'draft', fallido: 'area-admin-fallido', enviado: 'published', omitido: 'area-estado-baja' };

/** «30 días antes»: el día de aviso de un recordatorio. */
export function diasTexto(dias: number | null): string | null {
  if (dias === null) return null;
  return dias === 1 ? '1 día antes' : `${dias} días antes`;
}

function intentosTexto(n: number): string {
  return n === 1 ? '1 intento' : `${n} intentos`;
}

/** Qué pasó con el aviso, en una o dos frases según su resultado (FR-026). */
export function detalleAviso(a: AvisoPanel, ahora: Date): string[] {
  const cuando = fechaHoraPeninsular(a.resuelto_en);
  if (a.estado === 'enviado') return [`El ${cuando}${a.intentos > 1 ? `, tras ${intentosTexto(a.intentos)}` : ''}.`];
  if (a.estado === 'omitido') return [`${a.motivo_texto ?? 'Ya no procedía'}.`, `El ${cuando}.`];
  const lineas = [];
  if (a.estado === 'fallido') lineas.push(`El ${cuando}, tras ${intentosTexto(a.intentos)}.`);
  else if (a.proximo_intento_en && new Date(a.proximo_intento_en) > ahora) {
    const proximo = fechaHoraPeninsular(a.proximo_intento_en);
    lineas.push(a.intentos ? `${intentosTexto(a.intentos)} sin éxito. El próximo, a partir del ${proximo}.` : `Saldrá a partir del ${proximo}.`);
  } else lineas.push('Saldrá en unos momentos.');
  if (a.error) lineas.push(a.error);
  return lineas;
}

export function CeldaTipo({ a }: { a: AvisoPanel }) {
  const dias = diasTexto(a.dias);
  return (
    <td>
      <strong>{a.tipo_texto}</strong>
      {dias && <small>{dias}</small>}
      {a.reenvio && <small>Reenvío</small>}
    </td>
  );
}

export function CeldaResultado({ a, ahora, children }: { a: AvisoPanel; ahora: Date; children?: ReactNode }) {
  return (
    <td>
      <span className={`status-pill ${CLASES[a.estado]}`}>{a.estado_texto}</span>
      {detalleAviso(a, ahora).map((linea) => (
        <small key={linea}>{linea}</small>
      ))}
      {children}
    </td>
  );
}

function Persona({ p }: { p: AvisoPanel['persona'] }) {
  const href = p.socio_id !== null ? `/admin/area-penasagra/socios/${p.socio_id}` : `/admin/area-penasagra/cuentas/${p.cuenta_id}`;
  return (
    <>
      <a href={href} className="area-admin-nombre">
        <strong>{p.nombre}</strong>
      </a>
      {p.numero_socio !== null && <small>Socio n.º {numeroSocio(p.numero_socio)}</small>}
    </>
  );
}

type PropsTabla = { datos: PaginaAvisos; estado: EstadoAviso; desplazamiento: number; filtrando: boolean; ahora: Date; enviando?: number | null; onReintentar?: (a: AvisoPanel) => void; onPagina: (d: number) => void };

export function TablaAvisos({ datos, estado, desplazamiento, filtrando, ahora, enviando = null, onReintentar, onPagina }: PropsTabla) {
  const { titulo, vacia, explicacion } = PESTANAS[estado];
  return (
    <>
      {datos.elementos.length > 0 ? (
        <div className="admin-table-wrap" role="region" aria-label={`Avisos: ${titulo.toLowerCase()}`} tabIndex={0}>
          <table className="admin-table area-admin-tabla-avisos">
            <thead>
              <tr>
                <th scope="col">Persona</th>
                <th scope="col">Aviso</th>
                <th scope="col">Tocaba el</th>
                <th scope="col">Resultado</th>
              </tr>
            </thead>
            <tbody>
              {datos.elementos.map((a) => (
                <tr key={a.id}>
                  <td>
                    <Persona p={a.persona} />
                  </td>
                  <CeldaTipo a={a} />
                  <td>{fechaHoraPeninsular(a.debido_en)}</td>
                  <CeldaResultado a={a} ahora={ahora}>
                    {a.estado === 'fallido' && onReintentar && (
                      <button type="button" className="area-admin-resolver" disabled={enviando !== null} aria-label={`Reintentar el aviso «${a.tipo_texto}» de ${a.persona.nombre}`} onClick={() => onReintentar(a)}>
                        <RotateCw size={15} aria-hidden="true" /> {enviando === a.id ? 'Reintentando…' : 'Reintentar'}
                      </button>
                    )}
                  </CeldaResultado>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="admin-empty">
          <BellRing size={30} aria-hidden="true" />
          <h3>{filtrando ? 'Ningún aviso coincide.' : vacia}</h3>
          <p>{filtrando ? 'Cambia los filtros o mira en otra pestaña.' : explicacion}</p>
        </div>
      )}
      <Paginacion total={datos.total} limite={POR_PAGINA} desplazamiento={desplazamiento} mostrados={datos.elementos.length} onCambiar={onPagina} />
    </>
  );
}

/** Enlaces reales (se pueden abrir aparte) que cambian de pestaña sin recargar la página. */
export function Pestanas({ filtros, totales, onAbrir }: { filtros: FiltrosAvisos; totales: PaginaAvisos['totales'] | null; onAbrir: (e: EstadoAviso) => void }) {
  const abrir = (e: MouseEvent, estado: EstadoAviso) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    onAbrir(estado);
  };
  return (
    <nav className="area-admin-pestanas" aria-label="Avisos por resultado">
      {ESTADOS.map((e) => (
        <a key={e} href={urlDeAvisos({ ...filtros, estado: e, desplazamiento: 0 })} aria-current={e === filtros.estado ? 'page' : undefined} onClick={(ev) => abrir(ev, e)}>
          {PESTANAS[e].titulo}
          {totales && <span>{totales[e]}</span>}
        </a>
      ))}
    </nav>
  );
}

export function FiltrosListaAvisos({ filtros, error, onCambiar }: { filtros: FiltrosAvisos; error: string | null; onCambiar: (f: FiltrosAvisos) => void }) {
  const cambiar = (clave: keyof FiltrosAvisos, valor: string) => onCambiar({ ...filtros, [clave]: valor, desplazamiento: 0 });
  return (
    <form className="area-admin-filtros-socios" role="search" aria-label="Buscar y filtrar avisos" onSubmit={(e) => e.preventDefault()}>
      <div className="admin-search">
        <Search size={18} aria-hidden="true" />
        <input type="search" aria-label="Buscar avisos" placeholder="Nombre, apellidos, correo o n.º de socio" maxLength={BUSQUEDA_MAX} value={filtros.q} onChange={(e) => cambiar('q', e.target.value)} />
      </div>
      <label>
        Tipo
        <select value={filtros.tipo} onChange={(e) => cambiar('tipo', e.target.value)}>
          <option value="">Todos</option>
          {Object.entries(TIPOS_AVISO).map(([v, t]) => (
            <option key={v} value={v}>
              {t}
            </option>
          ))}
        </select>
      </label>
      {(
        [
          ['desde', 'Tocaba desde'],
          ['hasta', 'Tocaba hasta'],
        ] as const
      ).map(([clave, etiqueta]) => (
        <label key={clave}>
          {etiqueta}
          <input type="date" value={filtros[clave]} aria-invalid={error ? true : undefined} aria-describedby={error ? 'avisos-fechas-error' : undefined} onChange={(e) => cambiar(clave, e.target.value)} />
        </label>
      ))}
      {error && (
        <p id="avisos-fechas-error" className="area-error-campo" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}

/** Aviso del filtro por socio, que no tiene campo propio: dice cuál es y permite quitarlo. */
export function FiltroSocio({ socio, onQuitar }: { socio: string; onQuitar: () => void }) {
  return (
    <p className="area-admin-filtro-fijo">
      <span>
        Solo los avisos de <a href={`/admin/area-penasagra/socios/${socio}`}>este socio</a>.
      </span>
      <button type="button" className="button secondary" onClick={onQuitar}>
        <X size={15} aria-hidden="true" /> Ver todos los avisos
      </button>
    </p>
  );
}

export type AvisoAccion = { tipo: 'ok' | 'omitido' | 'error'; texto: string };

/** Lo que ha pasado al reintentar o reenviar, encima de la lista; recibe el foco. */
export function MensajeAccion({ aviso }: { aviso: AvisoAccion | null }) {
  if (!aviso) return null;
  if (aviso.tipo === 'error')
    return (
      <p className="error-message area-admin-error" role="alert">
        {aviso.texto}
      </p>
    );
  if (aviso.tipo === 'omitido')
    return (
      <p className="area-admin-alerta-bloque" role="status">
        <CircleAlert size={16} aria-hidden="true" /> {aviso.texto}
      </p>
    );
  return (
    <p className="success-message" role="status">
      <ShieldCheck size={16} aria-hidden="true" /> {aviso.texto}
    </p>
  );
}

export default function Avisos({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosAvisos>(() => filtrosAvisosDeUrl(parametrosIniciales()));
  const [aplicados, setAplicados] = useState(filtros);
  const [enviando, setEnviando] = useState<number | null>(null);
  const [aviso, setAviso] = useState<AvisoAccion | null>(null);
  const refAviso = useRef<HTMLDivElement>(null);
  const error = errorFiltrosAvisos(filtros);

  // La búsqueda espera a que se deje de escribir; los demás filtros se aplican al momento.
  useEffect(() => {
    if (errorFiltrosAvisos(filtros) || urlDeAvisos(filtros) === urlDeAvisos(aplicados)) return;
    const t = setTimeout(() => setAplicados(filtros), filtros.q !== aplicados.q ? ESPERA_BUSQUEDA : 0);
    return () => clearTimeout(t);
  }, [filtros, aplicados]);

  // La dirección refleja lo aplicado (sin añadir entradas al historial).
  useEffect(() => {
    const destino = urlDeAvisos(aplicados);
    if (window.location.pathname + window.location.search !== destino) window.history.replaceState(window.history.state, '', destino);
  }, [aplicados]);

  // Tras reintentar, la fila cambia de pestaña y el botón desaparece: el foco va al mensaje.
  useEffect(() => {
    if (aviso) refAviso.current?.focus();
  }, [aviso]);

  const url = '/api/admin/area/avisos' + consulta({ ...parametrosDeAvisos(aplicados), limite: POR_PAGINA });
  const { estado, cargar } = useDatosPanel<PaginaAvisos>(url, onSinSesion);

  const aplicar = (f: FiltrosAvisos) => {
    setAviso(null);
    setFiltros(f);
    setAplicados(f);
  };

  async function reintentar(a: AvisoPanel) {
    if (enviando !== null) return;
    setAviso(null);
    setEnviando(a.id);
    const r = await enviarPanel<AvisoReintentado>(`/api/admin/area/avisos/${a.id}/reintentar`);
    setEnviando(null);
    if (r.tipo === 'sin_sesion') {
      onSinSesion();
      return;
    }
    if (r.tipo === 'ok') setAviso({ tipo: r.datos.aviso.estado === 'omitido' ? 'omitido' : 'ok', texto: r.datos.mensaje });
    // Otra persona lo reintentó antes: se dice y la lista se pone al día.
    else if (r.tipo === 'conflicto' || r.tipo === 'no_disponible') setAviso({ tipo: 'error', texto: `${r.tipo === 'conflicto' ? r.mensaje : 'Este aviso ya no existe.'} La lista se ha recargado con los datos actuales.` });
    else setAviso({ tipo: 'error', texto: r.mensaje });
    if (r.tipo === 'ok' || r.tipo === 'conflicto' || r.tipo === 'no_disponible') void cargar();
  }

  return (
    <section className="admin-card" aria-busy={estado.tipo === 'carga'}>
      <div className="admin-card-head area-admin-cabecera-lista">
        <h3>Avisos</h3>
      </div>
      <p className="area-admin-nota-lista">Los correos sobre la cuota, que salen solos. Antes de enviar cada uno se comprueba que sigue procediendo. Para reenviar uno, abre la ficha del socio.</p>
      <div ref={refAviso} tabIndex={-1} className="area-admin-aviso-accion">
        <MensajeAccion aviso={aviso} />
      </div>
      <Pestanas filtros={filtros} totales={estado.tipo === 'ok' ? estado.datos.totales : null} onAbrir={(e) => aplicar({ ...filtros, estado: e, desplazamiento: 0 })} />
      {aplicados.socio && <FiltroSocio socio={aplicados.socio} onQuitar={() => aplicar({ ...filtros, socio: '', desplazamiento: 0 })} />}
      <FiltrosListaAvisos filtros={filtros} error={error} onCambiar={setFiltros} />
      {estado.tipo === 'carga' ? (
        <p className="area-admin-cargando" role="status">
          Cargando avisos…
        </p>
      ) : estado.tipo === 'error' ? (
        <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
      ) : (
        <TablaAvisos datos={estado.datos} estado={aplicados.estado} desplazamiento={aplicados.desplazamiento} filtrando={hayFiltrosAvisos(aplicados)} ahora={new Date()} enviando={enviando} onReintentar={(a) => void reintentar(a)} onPagina={(d) => aplicar({ ...aplicados, desplazamiento: d })} />
      )}
    </section>
  );
}
