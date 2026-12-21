/**
 * Incidencias del panel (feature 015 · US7.6, FR-044, research R18): primero las abiertas, con el
 * tipo, el pago, la persona, el detalle y la fecha, y filtros de estado y tipo en la dirección.
 * «Resolver» abre un diálogo con una nota obligatoria (3–500 caracteres) que queda en la
 * incidencia con el administrador; la auditoría registra la resolución sin la nota (research R20,
 * convergencia T110). Resolverla no cambia el pago ni concede nada. Si otra persona la
 * resolvió antes, el servidor responde 409 y la lista se recarga sin pisar nada.
 */
import { useEffect, useRef, useState } from 'react';
import { CircleCheck, ShieldCheck } from 'lucide-react';
import Dialogo from '@/area/componentes/Dialogo';
import { Ayuda, descritoPor } from '@/area/componentes/Campo';
import { fechaHoraPeninsular, numeroSocio } from '@/area/lib/formato';
import { consulta, enviarPanel, POR_PAGINA, type IncidenciaPago, type PaginaIncidencias, type TipoIncidencia } from './lib/api';
import { esperadoRecibido, TIPOS_INCIDENCIA } from './lib/formato';
import { ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel } from './comun';
import { RUTA_PAGOS } from './Pagos';

export const RUTA_INCIDENCIAS = '/admin/area-penasagra/incidencias';
export const NOTA_MIN = 3;
export const NOTA_MAX = 500;

export type FiltrosIncidencias = { estado: '' | 'abierta' | 'resuelta'; tipo: '' | TipoIncidencia; desplazamiento: number };

/** Filtros a partir de la dirección (el resumen enlaza con `?estado=abierta`). */
export function filtrosIncidenciasDeUrl(busqueda: string | URLSearchParams): FiltrosIncidencias {
  const p = typeof busqueda === 'string' ? new URLSearchParams(busqueda) : busqueda;
  const estado = p.get('estado');
  const tipo = p.get('tipo') ?? '';
  const desde = Number(p.get('desplazamiento') ?? '0');
  return {
    estado: estado === 'abierta' || estado === 'resuelta' ? estado : '',
    tipo: tipo in TIPOS_INCIDENCIA ? (tipo as TipoIncidencia) : '',
    desplazamiento: Number.isInteger(desde) && desde > 0 ? desde : 0,
  };
}

export function parametrosDeIncidencias(f: FiltrosIncidencias): Record<string, string | number> {
  const p: Record<string, string | number> = {};
  if (f.estado) p.estado = f.estado;
  if (f.tipo) p.tipo = f.tipo;
  if (f.desplazamiento > 0) p.desplazamiento = f.desplazamiento;
  return p;
}

/** Error de la nota antes de enviarla, con los mismos límites que la API. */
export function errorNota(nota: string): string | null {
  const n = nota.trim().length;
  if (n < NOTA_MIN) return `Escribe la nota (al menos ${NOTA_MIN} caracteres).`;
  if (n > NOTA_MAX) return `La nota no puede pasar de ${NOTA_MAX} caracteres.`;
  return null;
}

/**
 * Aviso tras un 409 o un 404 al resolver. El de versión del servidor pide recargar, pero la lista
 * ya se recarga sola: se dice eso en su lugar.
 */
export function textoConflicto(mensaje: string | null): string {
  const motivo = mensaje === null ? 'La incidencia no existe.' : mensaje.startsWith('Otra persona') ? 'Otra persona ha cambiado esta incidencia.' : mensaje;
  return `${motivo} La lista se ha recargado con los datos actuales.`;
}

/** Quién está detrás: su nombre (con su número de socio) o que no se sabe (pago desconocido). */
function personaTexto(i: IncidenciaPago): string {
  if (!i.persona) return 'Sin identificar';
  return i.persona.numero_socio !== null ? `${i.persona.nombre} · socio n.º ${numeroSocio(i.persona.numero_socio)}` : i.persona.nombre;
}

export function TablaIncidencias({ datos, desplazamiento, filtrando, onResolver, onPagina }: { datos: PaginaIncidencias; desplazamiento: number; filtrando: boolean; onResolver?: (i: IncidenciaPago) => void; onPagina: (d: number) => void }) {
  return (
    <>
      {datos.incidencias.length > 0 ? (
        <div className="admin-table-wrap" role="region" aria-label="Incidencias" tabIndex={0}>
          <table className="admin-table area-admin-incidencias">
            <thead>
              <tr>
                <th scope="col">Abierta el</th>
                <th scope="col">Tipo</th>
                <th scope="col">Pago</th>
                <th scope="col">Persona</th>
                <th scope="col">Detalle</th>
                <th scope="col">Estado</th>
              </tr>
            </thead>
            <tbody>
              {datos.incidencias.map((i) => (
                <tr key={i.id}>
                  <td>{fechaHoraPeninsular(i.creado_en)}</td>
                  <td>
                    <strong>{i.tipo_texto}</strong>
                  </td>
                  <td>{i.pago_id !== null ? <a href={`${RUTA_PAGOS}/${i.pago_id}`}>Pago n.º {i.pago_id}</a> : 'Sin pago en la web'}</td>
                  <td>{personaTexto(i)}</td>
                  <td>
                    {i.detalle}
                    {esperadoRecibido(i) && <small>{esperadoRecibido(i)}</small>}
                  </td>
                  <td>
                    <span className={`status-pill ${i.estado === 'abierta' ? 'draft' : 'published'}`}>{i.estado === 'abierta' ? 'Abierta' : 'Resuelta'}</span>
                    {i.estado === 'resuelta' ? (
                      <small>
                        El {fechaHoraPeninsular(i.resuelta_en)} por {i.resuelta_por ?? 'un usuario borrado'}: «{i.nota_resolucion}»
                      </small>
                    ) : (
                      onResolver && (
                        <button type="button" className="area-admin-resolver" aria-label={`Resolver la incidencia «${i.tipo_texto}» del ${fechaHoraPeninsular(i.creado_en)}`} onClick={() => onResolver(i)}>
                          <CircleCheck size={15} aria-hidden="true" /> Resolver
                        </button>
                      )
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="admin-empty">
          <ShieldCheck size={30} aria-hidden="true" />
          <h3>{filtrando ? 'No hay incidencias que coincidan.' : 'No hay incidencias.'}</h3>
          <p>{filtrando ? 'Cambia los filtros.' : 'Aparece una cuando un cobro de Stripe necesita que la asociación lo revise.'}</p>
        </div>
      )}
      <Paginacion total={datos.total} limite={POR_PAGINA} desplazamiento={desplazamiento} mostrados={datos.incidencias.length} onCambiar={onPagina} />
    </>
  );
}

type PropsDialogo = { incidencia: IncidenciaPago | null; nota: string; error: string | null; enviando: boolean; onNota: (n: string) => void; onConfirmar: () => void; onCerrar: () => void };

export function DialogoResolver({ incidencia, nota, error, enviando, onNota, onConfirmar, onCerrar }: PropsDialogo) {
  return (
    <Dialogo abierto={incidencia !== null} titulo="¿Resolver esta incidencia?" onCerrar={onCerrar}>
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          onConfirmar();
        }}
      >
        {incidencia && (
          <p>
            {incidencia.tipo_texto}
            {incidencia.pago_id !== null && <> · pago n.º {incidencia.pago_id}</>}. {incidencia.detalle} Resolverla no cambia el pago ni concede nada: si hace falta una anualidad, regístrala desde la ficha de la cuenta.
          </p>
        )}
        <div className="area-campo">
          <label htmlFor="nota-incidencia">Nota de resolución</label>
          <textarea
            id="nota-incidencia"
            rows={3}
            maxLength={NOTA_MAX}
            required
            value={nota}
            aria-invalid={error ? true : undefined}
            aria-describedby={descritoPor('nota-incidencia', true, Boolean(error))}
            onChange={(e) => onNota(e.target.value)}
          />
          <Ayuda id="nota-incidencia" ayuda="Qué se ha comprobado o hecho. Queda en la incidencia junto a tu usuario; la auditoría registra quién la resolvió." error={error} />
        </div>
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={onCerrar}>
            Cancelar
          </button>
          <button type="submit" className="button" disabled={enviando}>
            {enviando ? 'Guardando…' : 'Marcar como resuelta'}
          </button>
        </div>
      </form>
    </Dialogo>
  );
}

type Aviso = { tipo: 'ok' | 'error'; texto: string };

export default function Incidencias({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosIncidencias>(() => filtrosIncidenciasDeUrl(parametrosIniciales()));
  const [abierta, setAbierta] = useState<IncidenciaPago | null>(null);
  const [nota, setNota] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState<Aviso | null>(null);
  const refAviso = useRef<HTMLDivElement>(null);

  // La dirección refleja los filtros (sin añadir entradas al historial).
  useEffect(() => {
    const destino = RUTA_INCIDENCIAS + consulta(parametrosDeIncidencias(filtros));
    if (window.location.pathname + window.location.search !== destino) window.history.replaceState(window.history.state, '', destino);
  }, [filtros]);

  // Tras resolver, la fila cambia y el botón desaparece: el foco va al aviso.
  useEffect(() => {
    if (aviso) refAviso.current?.focus();
  }, [aviso]);

  const url = '/api/admin/area/incidencias' + consulta({ ...parametrosDeIncidencias(filtros), limite: POR_PAGINA });
  const { estado, cargar } = useDatosPanel<PaginaIncidencias>(url, onSinSesion);
  const filtrando = Boolean(filtros.estado || filtros.tipo);

  const abrir = (i: IncidenciaPago) => {
    setAbierta(i);
    setNota('');
    setError(null);
    setAviso(null);
  };

  async function confirmar() {
    if (!abierta) return;
    const e = errorNota(nota);
    setError(e);
    if (e) {
      document.getElementById('nota-incidencia')?.focus();
      return;
    }
    setEnviando(true);
    const r = await enviarPanel<IncidenciaPago>(`/api/admin/area/incidencias/${abierta.id}/resolver`, { nota: nota.trim(), version: abierta.version });
    setEnviando(false);
    if (r.tipo === 'ok') {
      setAbierta(null);
      setAviso({ tipo: 'ok', texto: 'Incidencia resuelta. El pago no ha cambiado.' });
      void cargar();
    } else if (r.tipo === 'sin_sesion') {
      onSinSesion();
    } else if (r.tipo === 'conflicto' || r.tipo === 'no_disponible') {
      // Otra persona la resolvió o la cambió: no se pisa nada y la lista se recarga.
      setAbierta(null);
      setAviso({ tipo: 'error', texto: textoConflicto(r.tipo === 'conflicto' ? r.mensaje : null) });
      void cargar();
    } else {
      setError(r.mensaje);
    }
  }

  const cambiar = (clave: 'estado' | 'tipo', valor: string) => setFiltros({ ...filtros, [clave]: valor, desplazamiento: 0 });

  return (
    <section className="admin-card" aria-busy={estado.tipo === 'carga'}>
      <div className="admin-card-head area-admin-cabecera-lista">
        <h3>Incidencias</h3>
      </div>
      <p className="area-admin-nota-lista">Cobros de Stripe que la asociación debe revisar: no coinciden con lo esperado, llegan para una cuenta no activa o un pago cerrado, o se repiten. Resolver una no cambia el pago ni concede nada.</p>
      <div ref={refAviso} tabIndex={-1} className="area-admin-aviso-accion">
        {aviso?.tipo === 'ok' && (
          <p className="success-message" role="status">
            <ShieldCheck size={16} aria-hidden="true" /> {aviso.texto}
          </p>
        )}
        {aviso?.tipo === 'error' && (
          <p className="error-message area-admin-error" role="alert">
            {aviso.texto}
          </p>
        )}
      </div>
      <form className="area-admin-filtros-socios" aria-label="Filtrar incidencias" onSubmit={(e) => e.preventDefault()}>
        <label>
          Estado
          <select value={filtros.estado} onChange={(e) => cambiar('estado', e.target.value)}>
            <option value="">Todas (primero las abiertas)</option>
            <option value="abierta">Abiertas</option>
            <option value="resuelta">Resueltas</option>
          </select>
        </label>
        <label>
          Tipo
          <select value={filtros.tipo} onChange={(e) => cambiar('tipo', e.target.value)}>
            <option value="">Todos</option>
            {Object.entries(TIPOS_INCIDENCIA).map(([v, t]) => (
              <option key={v} value={v}>
                {t}
              </option>
            ))}
          </select>
        </label>
      </form>
      {estado.tipo === 'carga' ? (
        <p className="area-admin-cargando" role="status">
          Cargando incidencias…
        </p>
      ) : estado.tipo === 'error' ? (
        <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
      ) : (
        <TablaIncidencias datos={estado.datos} desplazamiento={filtros.desplazamiento} filtrando={filtrando} onResolver={abrir} onPagina={(d) => setFiltros({ ...filtros, desplazamiento: d })} />
      )}
      <DialogoResolver
        incidencia={abierta}
        nota={nota}
        error={error}
        enviando={enviando}
        onNota={setNota}
        onConfirmar={() => void confirmar()}
        onCerrar={() => {
          if (!enviando) setAbierta(null);
        }}
      />
    </section>
  );
}
