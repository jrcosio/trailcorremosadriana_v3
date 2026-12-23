/**
 * Alta y ficha de una campaña (feature 022 · US1, US6 y US8): sus datos, sus artículos, cuántas
 * unidades hay pedidas, y abrirla, cerrarla, exportar el encargo o avanzar sus pedidos a la vez.
 *
 * Cerrar comprueba antes en Stripe los pagos a medias: puede tardar unos segundos y, si Stripe no
 * responde, la campaña sigue abierta (FR-025). El encargo no lleva datos de nadie (FR-027).
 */
import { useState } from 'react';
import { ChevronLeft, CircleAlert, DoorOpen, Download, ListChecks, Lock, PackagePlus, Pencil, Trash2 } from 'lucide-react';
import { Selector } from '@/area/componentes/Campo';
import Dialogo from '@/area/componentes/Dialogo';
import { guardarArchivo } from '@/area/lib/pasaporte';
import { fechaLarga } from '@/area/lib/quedadas';
import type { Resultado } from './lib/api';
import {
  API_CAMPANAS,
  avanzarPedidos,
  borrarArticulo,
  borrarCampana,
  CAMPANA_VACIA,
  cambiarCampana,
  cambiosDeCampana,
  claseCampana,
  crearCampana,
  cuantos,
  datosDeCampana,
  editarCampana,
  guardarArticulo,
  pedirEncargo,
  precioPanel,
  RUTA_CAMPANAS,
  rutaCampana,
  urlDePedidos,
  type ArticuloPanel,
  type CampanaPanel,
  type CuerpoArticulo,
  type CuerpoCampana,
} from './lib/articulos';
import { fechaHora } from './lib/formato';
import { AvisoGuardar, avisoSinGuardar, Cargando, ErrorCarga, useDatosPanel, type AvisoGuardado } from './comun';
import EditorArticulo from './EditorArticulo';
import FormularioCampana from './FormularioCampana';

const SIN_GUARDAR = 'Tienes cambios sin guardar en el formulario. Guárdalos antes, o recarga la página para descartarlos.';

function Volver() {
  return (
    <a href={RUTA_CAMPANAS} className="back-link">
      <ChevronLeft size={17} aria-hidden="true" /> Volver a las campañas
    </a>
  );
}

export function NuevaCampana({ onSinSesion }: { onSinSesion: () => void }) {
  async function guardar(cuerpo: CuerpoCampana) {
    const r = await crearCampana(cuerpo);
    // Sustituye al formulario en el historial: con «Atrás» no se vuelve a una ya creada.
    if (r.tipo === 'ok') window.location.replace(rutaCampana(r.datos.id));
    if (r.tipo === 'sin_sesion') onSinSesion();
    return r;
  }
  return (
    <>
      <Volver />
      <h2 className="area-admin-titulo-ficha">Campaña nueva</h2>
      <p className="area-admin-nota-lista">Se guarda como borrador: los socios no la ven hasta que la abras. Después podrás añadir sus artículos.</p>
      <div className="area-admin-ficha">
        <FormularioCampana inicial={CAMPANA_VACIA} nueva onGuardar={guardar} />
      </div>
    </>
  );
}

// ── Artículos ────────────────────────────────────────────────────────────────────────────────

type PropsArticulos = { c: CampanaPanel; onNuevo?: () => void; onEditar?: (a: ArticuloPanel) => void; onBorrar?: (a: ArticuloPanel) => void };

export function ArticulosDeCampana({ c, onNuevo, onEditar, onBorrar }: PropsArticulos) {
  const editable = c.situacion !== 'cerrada';
  return (
    <section className="admin-card" aria-labelledby="campana-articulos">
      <div className="admin-card-head">
        <h3 id="campana-articulos">Artículos</h3>
        {editable && (
          <button type="button" className="button secondary" onClick={onNuevo}>
            <PackagePlus size={17} aria-hidden="true" /> Añadir un artículo
          </button>
        )}
      </div>
      {c.articulos.length ? (
        <ul className="area-admin-articulos">
          {c.articulos.map((a) => (
            <li key={a.id}>
              <img src={a.foto} alt="" loading="lazy" />
              <div>
                <strong>{a.nombre}</strong>
                <p>
                  {precioPanel(a)}
                  {a.variantes.length > 0 && ` · ${a.variantes.join(', ')}`}
                </p>
                <p>
                  {a.pedidos ? `Pedidos, contando los anulados: ${a.pedidos}` : 'Sin pedidos'}
                  {!a.se_ofrece && ' · No se ofrece'}
                </p>
              </div>
              {editable && (
                <div className="area-admin-articulo-acciones">
                  <button type="button" className="area-admin-copiar" aria-label={`Editar «${a.nombre}»`} onClick={() => onEditar?.(a)}>
                    <Pencil size={15} aria-hidden="true" /> Editar
                  </button>
                  {a.pedidos === 0 && (
                    <button type="button" className="area-admin-copiar" aria-label={`Borrar «${a.nombre}»`} onClick={() => onBorrar?.(a)}>
                      <Trash2 size={15} aria-hidden="true" /> Borrar
                    </button>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p>Todavía no tiene artículos.</p>
      )}
    </section>
  );
}

// ── Unidades ─────────────────────────────────────────────────────────────────────────────────

/** Lo confirmado por artículo y variante; con la campaña cerrada, lo encargado y lo que cambió después. */
export function UnidadesDeCampana({ c }: { c: CampanaPanel }) {
  const filas = c.tabla_unidades;
  const cerrada = c.situacion === 'cerrada';
  return (
    <section className="admin-card" aria-labelledby="campana-unidades">
      <div className="admin-card-head">
        <h3 id="campana-unidades">Unidades pedidas</h3>
        <a className="text-link" href={urlDePedidos({ campana: String(c.id) })}>
          Ver los pedidos
        </a>
      </div>
      <p>
        {cerrada ? '«Encargadas» son las del momento de cerrar. Lo admitido o anulado después va aparte.' : 'Solo cuentan los pedidos confirmados: los gratuitos y los ya pagados.'}
        {!cerrada && c.pendientes_pago > 0 && ` Hay ${cuantos(c.pendientes_pago, 'pago sin terminar, que no cuenta', 'pagos sin terminar, que no cuentan')}.`}
      </p>
      {filas.length ? (
        <div className="admin-table-wrap" role="region" aria-label="Unidades pedidas" tabIndex={0}>
          <table className="admin-table area-admin-unidades">
            <thead>
              <tr>
                <th scope="col">Artículo</th>
                <th scope="col">Variante</th>
                {cerrada && <th scope="col">Encargadas</th>}
                {cerrada && <th scope="col">Cambios</th>}
                <th scope="col">Unidades</th>
                <th scope="col">Reservadas</th>
                {c.fabricacion && <th scope="col">En producción</th>}
                <th scope="col">Disponibles</th>
                <th scope="col">Entregadas</th>
              </tr>
            </thead>
            <tbody>
              {filas.map((u) => (
                <tr key={`${u.articulo_id}-${u.variante ?? ''}`}>
                  <td>
                    <strong>{u.articulo}</strong>
                  </td>
                  <td>{u.variante ?? '—'}</td>
                  {cerrada && <td>{u.corte ?? 0}</td>}
                  {cerrada && <td>{u.ajustes ? (u.ajustes > 0 ? `+${u.ajustes}` : `−${-u.ajustes}`) : '—'}</td>}
                  <td>
                    <strong>{u.unidades}</strong>
                  </td>
                  <td>{u.por_estado.reservado}</td>
                  {c.fabricacion && <td>{u.por_estado.en_produccion}</td>}
                  <td>{u.por_estado.disponible}</td>
                  <td>{u.por_estado.entregado}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>Todavía no hay ningún pedido confirmado.</p>
      )}
    </section>
  );
}

// ── Avance de los pedidos ────────────────────────────────────────────────────────────────────

type PasoBloque = 'en_produccion' | 'disponible';
const PASOS: Record<PasoBloque, string> = { en_produccion: 'En producción', disponible: 'Disponible para recogida' };
export type Avance = { estado: PasoBloque; articulo: number | null };

/** Cuántos pedidos cambiarían, con lo último que se ha cargado; el servidor dice los que cambiaron. */
export function afectados(c: CampanaPanel, a: Avance): number {
  return c.tabla_unidades.filter((u) => a.articulo === null || u.articulo_id === a.articulo).reduce((suma, u) => suma + u.por_estado.reservado + (a.estado === 'disponible' ? u.por_estado.en_produccion : 0), 0);
}

export function AvanzarPedidos({ c, onAvanzar }: { c: CampanaPanel; onAvanzar?: (a: Avance) => void }) {
  const [estado, setEstado] = useState<PasoBloque>(c.fabricacion ? 'en_produccion' : 'disponible');
  const [articulo, setArticulo] = useState('');
  const conUnidades = c.articulos.filter((a) => c.tabla_unidades.some((u) => u.articulo_id === a.id));
  const avance: Avance = { estado: c.fabricacion ? estado : 'disponible', articulo: articulo ? Number(articulo) : null };
  const total = afectados(c, avance);
  return (
    <section className="admin-card area-admin-formulario" aria-labelledby="campana-avanzar">
      <h3 id="campana-avanzar">Avanzar varios pedidos</h3>
      <p>La entrega se marca en cada pedido, cuando la persona lo recoge.</p>
      <div className="area-pareja">
        <Selector id="avanzar-articulo" etiqueta="Pedidos de" value={articulo} onChange={(e) => setArticulo(e.target.value)}>
          <option value="">Todos los artículos</option>
          {conUnidades.map((a) => (
            <option key={a.id} value={a.id}>
              {a.nombre}
            </option>
          ))}
        </Selector>
        {c.fabricacion && (
          <Selector id="avanzar-estado" etiqueta="Marcar como" value={estado} onChange={(e) => setEstado(e.target.value as PasoBloque)}>
            <option value="en_produccion">{PASOS.en_produccion}</option>
            <option value="disponible">{PASOS.disponible}</option>
          </Selector>
        )}
      </div>
      <p aria-live="polite">{total ? `${total === 1 ? 'Cambiará' : 'Cambiarán'} ${cuantos(total, 'pedido', 'pedidos')}.` : 'Ningún pedido está pendiente de ese paso.'}</p>
      <button type="button" className="button secondary" disabled={!total} onClick={() => onAvanzar?.(avance)}>
        <ListChecks size={17} aria-hidden="true" /> Marcar como «{PASOS[avance.estado]}»
      </button>
    </section>
  );
}

// ── Estado y acciones ────────────────────────────────────────────────────────────────────────

const SITUACION: Record<CampanaPanel['situacion'], string> = {
  borrador: 'Los socios no la ven.',
  programada: 'Los socios la verán cuando empiece el plazo.',
  abierta: 'Los socios la ven y pueden pedir.',
  terminada: 'El plazo ha terminado: ya no se puede pedir. Ciérrala para saber lo que hay que encargar.',
  cerrada: 'Ya no admite pedidos.',
};

type PropsEstado = { c: CampanaPanel; ocupado?: boolean; onAbrir?: () => void; onCerrar?: () => void; onBorrar?: () => void; onExportar?: () => void };

export function EstadoCampanaPanel({ c, ocupado = false, onAbrir, onCerrar, onBorrar, onExportar }: PropsEstado) {
  const borrador = c.situacion === 'borrador';
  const sinPagos = !c.pagos_disponibles && c.situacion !== 'cerrada' && c.articulos.some((a) => a.modalidad === 'de_pago' && a.se_ofrece);
  return (
    <aside className="admin-card publish-card area-admin-estado area-admin-estado-quedada">
      <h3>Estado</h3>
      <span className={`status-pill ${claseCampana(c.situacion)}`}>{c.situacion_texto}</span>
      <p>{SITUACION[c.situacion]}</p>
      {c.inicio && <p>Empieza el {fechaLarga(c.inicio)}.</p>}
      {c.fin && <p>Termina el {fechaLarga(c.fin)}.</p>}
      {c.cerrada_en && (
        <p>
          La cerró {c.cerrada_por ?? 'un usuario borrado'} el {fechaHora(c.cerrada_en)}.
        </p>
      )}
      {sinPagos && (
        <p className="area-admin-alerta-bloque" role="note">
          <CircleAlert size={16} aria-hidden="true" /> Los pagos en línea no están disponibles: los artículos de pago se verán, pero no se podrán comprar.
        </p>
      )}
      {borrador && c.falta.length > 0 && (
        <>
          <p>Para abrirla falta:</p>
          <ul className="area-admin-falta">
            {c.falta.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
        </>
      )}
      {borrador && c.falta.length === 0 && (
        <button type="button" className="button" disabled={ocupado} onClick={onAbrir}>
          <DoorOpen size={17} aria-hidden="true" /> Abrir la campaña
        </button>
      )}
      {borrador && (
        <button type="button" className="button secondary" disabled={ocupado} onClick={onBorrar}>
          <Trash2 size={17} aria-hidden="true" /> Borrar el borrador
        </button>
      )}
      {!borrador && c.situacion !== 'cerrada' && (
        <button type="button" className="button secondary" disabled={ocupado} onClick={onCerrar}>
          <Lock size={17} aria-hidden="true" /> Cerrar la campaña
        </button>
      )}
      {c.situacion === 'cerrada' && (
        <>
          <button type="button" className="button" disabled={ocupado} onClick={onExportar}>
            <Download size={17} aria-hidden="true" /> Descargar el encargo
          </button>
          <p>Un CSV con las unidades de cada artículo y variante, sin datos de nadie. La descarga queda en la auditoría.</p>
        </>
      )}
    </aside>
  );
}

// ── Confirmaciones ───────────────────────────────────────────────────────────────────────────

export type Confirmacion = { tipo: 'abrir' | 'cerrar' | 'borrar' } | { tipo: 'borrar_articulo'; articulo: ArticuloPanel } | { tipo: 'avanzar'; avance: Avance };

type Dialogos = { titulo: string; textos: string[]; boton: string; enviando: string };

/** Lo que va a pasar, dicho antes de hacerlo. */
export function textosDe(c: CampanaPanel, conf: Confirmacion): Dialogos {
  switch (conf.tipo) {
    case 'abrir':
      return { titulo: '¿Abrir la campaña?', textos: [c.inicio && new Date(c.inicio) > new Date() ? `Los socios podrán pedir sus artículos desde el ${fechaLarga(c.inicio)}.` : 'Los socios podrán pedir sus artículos desde este momento.', 'Una campaña abierta no se puede borrar ni volver a borrador.'], boton: 'Abrir la campaña', enviando: 'Abriendo…' };
    case 'cerrar':
      return {
        titulo: '¿Cerrar la campaña?',
        textos: [
          'Nadie podrá pedir más y quedarán fijadas las unidades que hay que encargar. No se puede volver a abrir.',
          ...(c.pendientes_pago ? [`Hay ${cuantos(c.pendientes_pago, 'pago sin terminar', 'pagos sin terminar')}. Antes de cerrar se comprueban en Stripe: los ya cobrados cuentan y los demás se anulan.`] : []),
        ],
        boton: 'Cerrar la campaña',
        enviando: c.pendientes_pago ? 'Comprobando los pagos…' : 'Cerrando…',
      };
    case 'borrar':
      return { titulo: '¿Borrar el borrador?', textos: ['Se borrará con todos sus artículos. No se puede deshacer.'], boton: 'Borrar el borrador', enviando: 'Borrando…' };
    case 'borrar_articulo':
      return { titulo: `¿Borrar «${conf.articulo.nombre}»?`, textos: ['Dejará de estar en la campaña. No se puede deshacer.'], boton: 'Borrar el artículo', enviando: 'Borrando…' };
    default: {
      const total = afectados(c, conf.avance);
      const disponible = conf.avance.estado === 'disponible';
      return {
        titulo: `¿Marcar ${cuantos(total, 'pedido', 'pedidos')} como «${PASOS[conf.avance.estado]}»?`,
        textos: disponible ? ['Cada persona recibirá un correo con el lugar y las fechas de recogida. Compruébalos antes:', `${c.recogida} ${c.recogida_fechas}`] : ['Las personas lo verán en «Mis pedidos». No se envía ningún correo.'],
        boton: 'Marcar los pedidos',
        enviando: 'Marcando…',
      };
    }
  }
}

type PropsConfirmar = { c: CampanaPanel; conf: Confirmacion; enviando: boolean; onConfirmar?: () => void; onCerrar?: () => void };

export function ConfirmarCampana({ c, conf, enviando, onConfirmar, onCerrar }: PropsConfirmar) {
  const t = textosDe(c, conf);
  // Con un cobro por revisar no se puede cerrar: se dice antes de intentarlo (FR-025).
  const bloqueada = conf.tipo === 'cerrar' && c.cobros_en_revision > 0;
  return (
    <Dialogo abierto titulo={bloqueada ? 'Hay cobros por revisar' : t.titulo} onCerrar={() => !enviando && onCerrar?.()}>
      {bloqueada ? (
        <p>
          La campaña tiene {cuantos(c.cobros_en_revision, 'pedido cobrado y en revisión', 'pedidos cobrados y en revisión')}. Admite cada uno o devuelve el dinero antes de cerrarla.{' '}
          <a className="area-admin-enlace" href={urlDePedidos({ campana: String(c.id), estado: 'en_revision' })}>
            Ver los pedidos en revisión
          </a>
        </p>
      ) : (
        t.textos.map((texto) => <p key={texto}>{texto}</p>)
      )}
      <div className="area-dialogo-botones">
        <button type="button" className="button secondary" onClick={onCerrar} disabled={enviando}>
          Volver
        </button>
        {!bloqueada && (
          <button type="button" className="button" onClick={onConfirmar} disabled={enviando}>
            {enviando ? t.enviando : t.boton}
          </button>
        )}
      </div>
    </Dialogo>
  );
}

// ── Ficha ────────────────────────────────────────────────────────────────────────────────────

export default function FichaCampana({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const { estado, setEstado, cargar } = useDatosPanel<CampanaPanel>(`${API_CAMPANAS}/${id}`, onSinSesion);
  const [conf, setConf] = useState<Confirmacion | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState<AvisoGuardado | null>(null);
  const [editor, setEditor] = useState<ArticuloPanel | 'nuevo' | null>(null);
  const [vez, setVez] = useState(0);
  /** El formulario tiene algo sin guardar. */
  const [tocado, setTocado] = useState(false);

  if (estado.tipo === 'carga') return <Cargando texto="Cargando la campaña…" />;
  if (estado.tipo === 'error')
    return estado.noExiste ? (
      <section className="admin-card">
        <h2>Esta campaña no existe.</h2>
        <a href={RUTA_CAMPANAS}>Volver a las campañas</a>
      </section>
    ) : (
      <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
    );
  const c = estado.datos;

  const recargar = () => {
    setAviso(null);
    setEditor(null);
    setTocado(false);
    setVez((v) => v + 1);
    void cargar();
  };
  const mostrar = (datos: CampanaPanel, texto: string) => {
    setEstado({ tipo: 'ok', datos });
    setAviso({ tipo: 'ok', texto });
  };
  /** Abrirla, cerrarla o borrarla no puede dejar atrás lo escrito en el formulario. */
  const siGuardado = (siguiente: Confirmacion) => (tocado ? setAviso({ tipo: 'error', texto: SIN_GUARDAR }) : setConf(siguiente));

  async function guardar(cuerpo: CuerpoCampana): Promise<Resultado<unknown>> {
    setAviso(null);
    const cambios = cambiosDeCampana(c, cuerpo);
    if (!Object.keys(cambios).length) {
      setTocado(false);
      setAviso({ tipo: 'ok', texto: 'No había cambios que guardar.' });
      return { tipo: 'ok', datos: c };
    }
    const r = await editarCampana(c, cambios);
    if (r.tipo === 'ok') {
      setTocado(false);
      mostrar(r.datos, 'Campaña guardada.');
    }
    if (r.tipo === 'sin_sesion') onSinSesion();
    return r;
  }

  async function guardarSuArticulo(cuerpo: CuerpoArticulo): Promise<Resultado<unknown>> {
    setAviso(null);
    const r = await guardarArticulo(c.id, editor === 'nuevo' ? null : editor, cuerpo);
    if (r.tipo === 'ok') {
      await cargar();
      setEditor(null);
      setAviso({ tipo: 'ok', texto: `Artículo «${r.datos.nombre}» guardado.` });
    }
    if (r.tipo === 'sin_sesion') onSinSesion();
    return r;
  }

  async function exportar() {
    setEnviando(true);
    setAviso(null);
    const r = await pedirEncargo(c.id);
    setEnviando(false);
    if (r.tipo === 'ok') guardarArchivo(r.datos, `encargo-campana-${c.id}.csv`);
    else if (r.tipo === 'sin_sesion') onSinSesion();
    else setAviso(avisoSinGuardar(r));
  }

  /** Lo confirmado en el diálogo; devuelve la respuesta y qué hacer si ha ido bien. */
  async function ejecutar(conf: Confirmacion): Promise<Resultado<unknown>> {
    if (conf.tipo === 'borrar') {
      const r = await borrarCampana(c);
      if (r.tipo === 'ok') window.location.replace(RUTA_CAMPANAS);
      return r;
    }
    if (conf.tipo === 'borrar_articulo') {
      const r = await borrarArticulo(conf.articulo);
      if (r.tipo === 'ok') {
        await cargar();
        setAviso({ tipo: 'ok', texto: `Artículo «${conf.articulo.nombre}» borrado.` });
      }
      return r;
    }
    if (conf.tipo === 'avanzar') {
      const r = await avanzarPedidos(c.id, conf.avance.estado, conf.avance.articulo);
      if (r.tipo === 'ok') {
        await cargar();
        const { cambiados } = r.datos;
        setAviso({ tipo: 'ok', texto: cambiados ? `${cuantos(cambiados, 'pedido marcado', 'pedidos marcados')} como «${PASOS[conf.avance.estado]}».` : 'Ningún pedido estaba pendiente de ese paso.' });
      }
      return r;
    }
    const r = await cambiarCampana(c, conf.tipo);
    if (r.tipo === 'ok') {
      setEditor(null);
      setVez((v) => v + 1);
      mostrar(r.datos, conf.tipo === 'abrir' ? 'Campaña abierta.' : 'Campaña cerrada. Ya puedes descargar el encargo.');
    }
    return r;
  }

  async function confirmar() {
    if (!conf || enviando) return;
    setEnviando(true);
    setAviso(null);
    const r = await ejecutar(conf);
    // Borrado el borrador, la página se va: el botón no vuelve.
    if (r.tipo === 'ok' && conf.tipo === 'borrar') return;
    setEnviando(false);
    setConf(null);
    if (r.tipo === 'ok') return;
    if (r.tipo === 'sin_sesion') return onSinSesion();
    setAviso(avisoSinGuardar(r));
    // Un cierre a medias ya ha podido resolver algún pago en Stripe.
    if (conf.tipo === 'cerrar' && !tocado) void cargar();
  }

  const cerrada = c.situacion === 'cerrada';
  return (
    <>
      <Volver />
      <h2 className="area-admin-titulo-ficha">{c.titulo}</h2>
      <AvisoGuardar aviso={aviso} onRecargar={recargar} />
      <div className="admin-editor area-admin-ficha">
        <div className="area-admin-columna area-admin-quedada">
          {editor ? (
            <EditorArticulo key={editor === 'nuevo' ? 'nuevo' : editor.id} articulo={editor === 'nuevo' ? null : editor} onGuardar={guardarSuArticulo} onCerrar={() => setEditor(null)} onRecargar={recargar} onSinSesion={onSinSesion} />
          ) : (
            <ArticulosDeCampana
              c={c}
              onNuevo={() => {
                setAviso(null);
                setEditor('nuevo');
              }}
              onEditar={(a) => {
                setAviso(null);
                setEditor(a);
              }}
              onBorrar={(articulo) => setConf({ tipo: 'borrar_articulo', articulo })}
            />
          )}
          {c.situacion !== 'borrador' && <UnidadesDeCampana c={c} />}
          {c.unidades > 0 && <AvanzarPedidos c={c} onAvanzar={(avance) => setConf({ tipo: 'avanzar', avance })} />}
          <FormularioCampana key={`${c.version}-${vez}`} inicial={datosDeCampana(c)} nueva={false} completa={c.situacion !== 'borrador'} cerrada={cerrada} onGuardar={guardar} onRecargar={recargar} onCambio={() => setTocado(true)} />
        </div>
        <EstadoCampanaPanel c={c} ocupado={enviando} onAbrir={() => siGuardado({ tipo: 'abrir' })} onCerrar={() => siGuardado({ tipo: 'cerrar' })} onBorrar={() => setConf({ tipo: 'borrar' })} onExportar={() => void exportar()} />
      </div>
      {conf && <ConfirmarCampana c={c} conf={conf} enviando={enviando} onConfirmar={() => void confirmar()} onCerrar={() => setConf(null)} />}
    </>
  );
}
