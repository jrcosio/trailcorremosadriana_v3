/**
 * Alta y ficha de un envío (feature 024 · US1, US3 y US6 a US9; FR-004 a FR-006, FR-013, FR-016 a
 * FR-020, FR-026, FR-027, FR-033 y FR-034): escribirlo, verlo como llegará, probarlo, confirmarlo y
 * seguir cómo sale.
 */
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Ban, CalendarClock, ChevronLeft, CircleAlert, CopyPlus, Eye, MailCheck, OctagonX, Pencil, RotateCw, Send, Trash2, X } from 'lucide-react';
import { textoEspera } from '@/area/lib/api';
import { fechaLarga } from '@/area/lib/quedadas';
import { pedirPanel, POR_PAGINA, consulta, type Resultado } from './lib/api';
import {
  aBorrador,
  API_ENVIOS,
  borrar,
  cambiaElNumero,
  cambiosDe,
  cancelar,
  CATEGORIAS,
  claseEstado,
  conCifras,
  confirmar,
  crear,
  datosDe,
  detener,
  duplicar,
  editar,
  envioVacio,
  esperaDeFicha,
  ESTADOS,
  HORARIO,
  probar,
  reintentar,
  RUTA_COMUNICACIONES,
  rutaEnvio,
  textoAudiencia,
  textoCuando,
  textoMotivo,
  type CorreoVisto,
  type CuerpoEnvio,
  type EnvioPanel,
  type PaginaFallidos,
} from './lib/envios';
import { nombreCuenta } from './lib/formato';
import { rutaPublicacion } from './lib/publicaciones';
import { AvisoGuardar, avisoSinGuardar, Cargando, ErrorCarga, Paginacion, useDatosPanel, type AvisoGuardado } from './comun';
import ConfirmarEnvio, { Confirmacion, DialogoPrueba } from './ConfirmarEnvio';
import CorreoCompuesto from './CorreoCompuesto';
import FormularioEnvio, { ConListas, opcionesPublicacion } from './FormularioEnvio';

const SIN_GUARDAR = 'Tienes cambios sin guardar en el formulario. Guárdalos antes, o recarga la página para descartarlos.';
const SIN_TEXTO = 'Escribe el texto y guárdalo antes de mandar una prueba.';

function Volver() {
  return (
    <a href={RUTA_COMUNICACIONES} className="back-link">
      <ChevronLeft size={17} aria-hidden="true" /> Volver a las comunicaciones
    </a>
  );
}

export function NuevoEnvio({ onSinSesion }: { onSinSesion: () => void }) {
  async function guardar(cuerpo: CuerpoEnvio) {
    const r = await crear(cuerpo);
    // Sustituye al formulario en el historial: con «Atrás» no se vuelve a uno ya creado.
    if (r.tipo === 'ok') window.location.replace(rutaEnvio(r.datos.id));
    return r;
  }
  return (
    <>
      <Volver />
      <h2 className="area-admin-titulo-ficha">Envío nuevo</h2>
      <p className="area-admin-nota-lista">Se guarda como borrador: no lo recibe nadie hasta que lo envíes. Basta el asunto para guardarlo.</p>
      <div className="area-admin-ficha">
        <ConListas onSinSesion={onSinSesion}>{(l) => <FormularioEnvio inicial={envioVacio} nueva modalidades={l.modalidades} publicaciones={opcionesPublicacion(l.publicaciones)} onGuardar={guardar} />}</ConListas>
      </div>
    </>
  );
}

// ── Cómo llegará (FR-004) ────────────────────────────────────────────────────────────────────

export function CorreoDelEnvio({ correo }: { correo: CorreoVisto }) {
  return (
    <>
      <p className="area-admin-asunto">
        Asunto: <strong>{correo.asunto}</strong>
      </p>
      <CorreoCompuesto etiqueta="Texto del correo" bloques={correo.bloques} pie={correo.pie} conEnlaces />
    </>
  );
}

function VistaPrevia({ id, onSinSesion }: { id: number; onSinSesion: (() => void) | null }) {
  const { estado, cargar } = useDatosPanel<CorreoVisto>(`${API_ENVIOS}/${id}/vista-previa`, onSinSesion);
  if (estado.tipo === 'carga')
    return (
      <p className="area-admin-cargando" role="status">
        Cargando el correo…
      </p>
    );
  if (estado.tipo === 'error') return <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />;
  return <CorreoDelEnvio correo={estado.datos} />;
}

function PanelVistaPrevia({ e, tocado, onCerrar }: { e: EnvioPanel; tocado: boolean; onCerrar: () => void }) {
  const titulo = useRef<HTMLHeadingElement>(null);
  // Sale lejos del botón: el foco va a ella.
  useEffect(() => titulo.current?.focus(), []);
  return (
    <section className="admin-card area-admin-vista" aria-labelledby="envio-vista">
      <div className="admin-card-head">
        <h3 id="envio-vista" ref={titulo} tabIndex={-1}>
          Vista previa
        </h3>
        <button type="button" className="button secondary" onClick={onCerrar}>
          <X size={17} aria-hidden="true" /> Cerrar la vista previa
        </button>
      </div>
      <p className="info-bar area-aviso">
        El nombre es de ejemplo: cada persona verá el suyo.
        {tocado && ' Lo que no has guardado no sale.'}
      </p>
      {/* El formulario está al lado, quizá a medio escribir: si la sesión caduca, se dice aquí. */}
      <VistaPrevia key={e.version} id={e.id} onSinSesion={null} />
    </section>
  );
}

/** Lo que ya no se puede editar: a quién y qué. */
function Contenido({ e, onSinSesion }: { e: EnvioPanel; onSinSesion: () => void }) {
  return (
    <section className="admin-card area-admin-vista" aria-labelledby="envio-contenido">
      <h3 id="envio-contenido">Contenido</h3>
      {e.publicacion && (
        <p className="area-admin-asunto">
          Publicación enlazada: <a href={rutaPublicacion(e.publicacion.id)}>{e.publicacion.titulo}</a>
        </p>
      )}
      <VistaPrevia id={e.id} onSinSesion={onSinSesion} />
    </section>
  );
}

// ── Cómo va (FR-033 y FR-034) ────────────────────────────────────────────────────────────────

export function Progreso({ e, sinConexion = false }: { e: Pick<EnvioPanel, 'estado' | 'cifras' | 'omitidos'>; sinConexion?: boolean }) {
  const { destinatarios, enviados, pendientes, fallidos, omitidos } = e.cifras;
  return (
    <section className="admin-card area-admin-progreso" aria-labelledby="envio-progreso">
      <h3 id="envio-progreso">{e.estado === 'enviando' ? 'Cómo va' : 'Resultado'}</h3>
      <progress max={destinatarios || 1} value={destinatarios - pendientes} aria-label="Correos que ya no esperan" />
      <dl className="area-admin-datos">
        <div>
          <dt>Destinatarios</dt>
          <dd>{destinatarios}</dd>
        </div>
        <div>
          <dt>Enviados</dt>
          <dd>{enviados}</dd>
        </div>
        <div>
          <dt>Pendientes</dt>
          <dd>{pendientes}</dd>
        </div>
        <div>
          <dt>Fallidos</dt>
          <dd>{fallidos}</dd>
        </div>
        <div>
          <dt>Omitidos</dt>
          <dd>
            {omitidos}
            {e.omitidos.length > 0 && (
              <ul className="area-admin-falta">
                {e.omitidos.map((o) => (
                  <li key={o.motivo}>{textoMotivo(o)}.</li>
                ))}
              </ul>
            )}
          </dd>
        </div>
      </dl>
      {sinConexion && (
        <p className="area-admin-nota" role="status">
          No se han podido actualizar las cifras. Se vuelve a intentar en unos segundos.
        </p>
      )}
    </section>
  );
}

export function TablaFallidos({ fallidos }: { fallidos: PaginaFallidos['fallidos'] }) {
  return (
    <div className="admin-table-wrap" role="region" aria-label="Correos fallidos" tabIndex={0}>
      <table className="admin-table area-admin-tabla-avisos">
        <thead>
          <tr>
            <th scope="col">A quién</th>
            <th scope="col">Por qué</th>
          </tr>
        </thead>
        <tbody>
          {fallidos.map((f, i) => (
            <tr key={f.cuenta_id ?? `sin-cuenta-${i}`}>
              <td>
                {f.cuenta_id === null ? (
                  'Una cuenta borrada'
                ) : (
                  <a className="area-admin-nombre" href={`/admin/area-penasagra/cuentas/${f.cuenta_id}`}>
                    <strong>{nombreCuenta({ id: f.cuenta_id, nombre: f.nombre, apellidos: '' })}</strong>
                  </a>
                )}
              </td>
              <td>{f.error || 'Sin detalle'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Fallidos({ id, onSinSesion }: { id: number; onSinSesion: () => void }) {
  const [desplazamiento, setDesplazamiento] = useState(0);
  const { estado, cargar } = useDatosPanel<PaginaFallidos>(`${API_ENVIOS}/${id}/fallidos` + consulta({ limite: POR_PAGINA, desplazamiento: desplazamiento || '' }), onSinSesion);
  return (
    <section className="admin-card area-admin-fallidos" aria-labelledby="envio-fallidos">
      <h3 id="envio-fallidos">No les ha llegado</h3>
      {estado.tipo === 'carga' && (
        <p className="area-admin-cargando" role="status">
          Cargando…
        </p>
      )}
      {estado.tipo === 'error' && <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />}
      {estado.tipo === 'ok' && (
        <>
          <TablaFallidos fallidos={estado.datos.fallidos} />
          <Paginacion total={estado.datos.total} limite={POR_PAGINA} desplazamiento={desplazamiento} mostrados={estado.datos.fallidos.length} onCambiar={setDesplazamiento} />
        </>
      )}
    </section>
  );
}

// ── Estado y acciones ────────────────────────────────────────────────────────────────────────

export const ID_VISTA = 'envio-ver-vista';

export type Accion = 'enviar' | 'programar' | 'prueba' | 'editar' | 'cancelar' | 'detener' | 'reintentar' | 'duplicar' | 'borrar';

/** Lo que se puede hacer en cada estado (data-model.md «Transiciones»). */
export function accionesDe(e: Pick<EnvioPanel, 'estado' | 'falta' | 'cifras'>): Accion[] {
  switch (e.estado) {
    case 'borrador':
      return [...(e.falta.length ? [] : (['enviar', 'programar'] as const)), 'prueba', 'duplicar', 'borrar'];
    case 'programado':
      return ['editar', 'cancelar', 'prueba', 'duplicar'];
    case 'enviando':
      return ['detener', 'duplicar'];
    case 'enviado':
      return [...(e.cifras.fallidos ? (['reintentar'] as const) : []), 'duplicar'];
    default:
      return ['duplicar'];
  }
}

const BOTONES: Record<Accion, { texto: string; icono: ReactNode; principal?: boolean }> = {
  enviar: { texto: 'Enviar ahora', icono: <Send size={17} aria-hidden="true" />, principal: true },
  programar: { texto: 'Programar', icono: <CalendarClock size={17} aria-hidden="true" /> },
  prueba: { texto: 'Enviar una prueba', icono: <MailCheck size={17} aria-hidden="true" /> },
  editar: { texto: 'Editar', icono: <Pencil size={17} aria-hidden="true" /> },
  cancelar: { texto: 'Cancelar el envío', icono: <Ban size={17} aria-hidden="true" /> },
  detener: { texto: 'Detener', icono: <OctagonX size={17} aria-hidden="true" />, principal: true },
  reintentar: { texto: 'Reintentar los fallidos', icono: <RotateCw size={17} aria-hidden="true" />, principal: true },
  duplicar: { texto: 'Duplicar', icono: <CopyPlus size={17} aria-hidden="true" /> },
  borrar: { texto: 'Borrar', icono: <Trash2 size={17} aria-hidden="true" /> },
};

/** Qué pasa ahora con él, en una o dos frases. */
export function textoEstado(e: Pick<EnvioPanel, 'estado' | 'programado_para' | 'sale_en' | 'iniciado_en' | 'terminado_en'>, ahora = new Date()): string {
  if (e.estado === 'borrador') return 'No lo ha recibido nadie.';
  if (e.estado === 'enviando') return e.sale_en ? `${HORARIO} Lo que falta seguirá el ${fechaLarga(e.sale_en)}.` : 'Está saliendo. Las cifras se actualizan solas.';
  if (e.estado !== 'programado') return `${textoCuando(e)}.`;
  if (!e.sale_en || new Date(e.sale_en) <= ahora) return 'Empezará a salir en unos momentos.';
  const espera = e.programado_para !== e.sale_en;
  return `${espera ? `${HORARIO} Este empezará` : 'Empezará a salir'} el ${fechaLarga(e.sale_en)}.`;
}

type PropsEstado = { e: EnvioPanel; ocupado?: boolean; conVista?: boolean; onVista?: () => void; onAccion?: (a: Accion) => void };

export function EstadoEnvioPanel({ e, ocupado = false, conVista = false, onVista, onAccion }: PropsEstado) {
  return (
    <aside className="admin-card publish-card area-admin-estado area-admin-estado-quedada">
      <h3>Estado</h3>
      <span role="status" className={`status-pill ${claseEstado(e.estado)}`}>
        {ESTADOS[e.estado]}
      </span>
      <p>{textoEstado(e)}</p>
      <p>Lo creó {e.autor ?? 'un usuario borrado'}.</p>
      {e.falta.length > 0 && (
        <>
          <p>Para enviarlo falta:</p>
          <ul className="area-admin-falta">
            {e.falta.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
        </>
      )}
      {e.estado === 'borrador' && (
        <button id={ID_VISTA} type="button" className="button secondary" aria-pressed={conVista} onClick={onVista}>
          <Eye size={17} aria-hidden="true" /> Vista previa
        </button>
      )}
      {accionesDe(e).map((a) => (
        <button key={a} type="button" className={BOTONES[a].principal ? 'button' : 'button secondary'} disabled={ocupado} onClick={() => onAccion?.(a)}>
          {BOTONES[a].icono} {BOTONES[a].texto}
        </button>
      ))}
      {e.estado === 'programado' && <p>Para editarlo vuelve a ser un borrador: no saldrá hasta que lo confirmes otra vez.</p>}
    </aside>
  );
}

// ── Ficha ────────────────────────────────────────────────────────────────────────────────────

/** Mientras sale, se pide sola. Sin conexión conserva lo último y lo dice (FR-033). */
function useSeguimiento(e: EnvioPanel | null, poner: (e: EnvioPanel) => void, onSinSesion: () => void): boolean {
  const [sinConexion, setSinConexion] = useState(false);
  const [vuelta, setVuelta] = useState(0);
  const id = e?.id;
  const espera = e && esperaDeFicha(e);
  useEffect(() => {
    if (!espera) return setSinConexion(false);
    let vigente = true;
    const t = setTimeout(async () => {
      // En una pestaña que nadie mira no se pide nada.
      const r = document.hidden ? null : await pedirPanel<EnvioPanel>(`${API_ENVIOS}/${id}`);
      if (!vigente) return;
      if (r?.tipo === 'sin_sesion') return onSinSesion();
      if (r) setSinConexion(r.tipo !== 'ok');
      if (r?.tipo === 'ok') poner(r.datos);
      setVuelta((v) => v + 1);
    }, espera);
    return () => {
      vigente = false;
      clearTimeout(t);
    };
    // Sin `poner` ni `onSinSesion`: son otras funciones en cada render y reiniciarían la espera.
  }, [id, espera, vuelta]);
  return sinConexion;
}

export const HECHO: Record<Exclude<Accion, 'prueba' | 'duplicar' | 'borrar'>, string> = {
  enviar: 'Confirmado.',
  programar: 'Programado.',
  editar: 'Vuelve a ser un borrador. No saldrá hasta que lo envíes o lo programes otra vez.',
  cancelar: 'Cancelado. No saldrá.',
  detener: 'Detenido. No sale ninguno más.',
  reintentar: 'Se está volviendo a enviar a quienes no les llegó.',
};

const cuantos = (n: number) => (n === 1 ? '1 correo' : `${n} correos`);

export default function FichaEnvio({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const { estado, setEstado, cargar } = useDatosPanel<EnvioPanel>(`${API_ENVIOS}/${id}`, onSinSesion);
  const [accion, setAccion] = useState<Accion | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState<AvisoGuardado | null>(null);
  const [fallo, setFallo] = useState('');
  const [conVista, setConVista] = useState(false);
  const [vez, setVez] = useState(0);
  /** El formulario tiene algo sin guardar. */
  const [tocado, setTocado] = useState(false);
  const poner = (datos: EnvioPanel) => setEstado({ tipo: 'ok', datos });
  const sinConexion = useSeguimiento(estado.tipo === 'ok' ? estado.datos : null, poner, onSinSesion);

  if (estado.tipo === 'carga') return <Cargando texto="Cargando el envío…" />;
  if (estado.tipo === 'error')
    return estado.noExiste ? (
      <section className="admin-card">
        <h2>Este envío no existe.</h2>
        <a href={RUTA_COMUNICACIONES}>Volver a las comunicaciones</a>
      </section>
    ) : (
      <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
    );
  const e = estado.datos;

  const recargar = () => {
    setAviso(null);
    setTocado(false);
    setVez((v) => v + 1);
    void cargar();
  };
  const mostrar = (datos: EnvioPanel, texto: string) => {
    poner(datos);
    setAviso({ tipo: 'ok', texto });
  };

  async function guardar(cuerpo: CuerpoEnvio): Promise<Resultado<unknown>> {
    setAviso(null);
    const cambios = cambiosDe(e, cuerpo);
    if (!Object.keys(cambios).length) {
      setTocado(false);
      setAviso({ tipo: 'ok', texto: 'No había cambios que guardar.' });
      return { tipo: 'ok', datos: e };
    }
    const r = await editar(e, cambios);
    if (r.tipo === 'ok') {
      setTocado(false);
      mostrar(r.datos, 'Cambios guardados.');
    }
    // Con la sesión caducada, el formulario lo dice y conserva lo escrito.
    return r;
  }

  /** Lo que devuelve la petición, si ha ido bien; lo demás ya queda dicho. */
  async function pedir<T>(peticion: () => Promise<Resultado<T>>, enElDialogo: (r: Exclude<Resultado<T>, { tipo: 'ok' }>) => boolean = () => false): Promise<{ datos: T } | { queda: string }> {
    if (enviando) return { queda: '' };
    setEnviando(true);
    setAviso(null);
    setFallo('');
    const r = await peticion();
    setEnviando(false);
    if (r.tipo === 'ok') return { datos: r.datos };
    if (r.tipo === 'sin_sesion') {
      onSinSesion();
      return { queda: '' };
    }
    const dicho = avisoSinGuardar(r);
    if (enElDialogo(r)) return { queda: r.tipo === 'limite' ? `${dicho.texto} ${textoEspera(r.segundos)}` : dicho.texto };
    setAccion(null);
    setAviso(dicho);
    return { queda: '' };
  }

  async function hacer(a: keyof typeof HECHO, peticion: () => Promise<Resultado<EnvioPanel>>): Promise<string> {
    const r = await pedir(peticion, cambiaElNumero);
    if (!('datos' in r)) return r.queda;
    setAccion(null);
    setConVista(false);
    setVez((v) => v + 1);
    mostrar(r.datos, a === 'enviar' || a === 'programar' ? `${HECHO[a]} ${textoEstado(r.datos)}` : HECHO[a]);
    return '';
  }

  async function mandarPrueba(correo: string) {
    // El diálogo sigue abierto con lo escrito.
    const r = await pedir(() => probar(e, correo), () => true);
    if (!('datos' in r)) return setFallo(r.queda);
    setAccion(null);
    setAviso({ tipo: 'ok', texto: `Prueba en camino a ${correo}.` });
  }

  async function irse<T>(peticion: () => Promise<Resultado<T>>, destino: (datos: T) => string) {
    const r = await pedir(peticion);
    if ('datos' in r) window.location.assign(destino(r.datos));
  }

  function alElegir(a: Accion) {
    // Nada de esto puede dejar atrás lo escrito en el formulario.
    if (tocado) return setAviso({ tipo: 'error', texto: SIN_GUARDAR });
    if (a === 'prueba' && !e.cuerpo) return setAviso({ tipo: 'error', texto: SIN_TEXTO });
    if (a === 'editar') return void hacer('editar', () => aBorrador(e));
    if (a === 'duplicar') return void irse(() => duplicar(e), (copia) => rutaEnvio(copia.id));
    setFallo('');
    setAccion(a);
  }

  const dialogo = { enviando, onCerrar: () => setAccion(null) };
  return (
    <>
      <Volver />
      <h2 className="area-admin-titulo-ficha">{e.asunto}</h2>
      <p className="area-admin-nota-lista">
        {CATEGORIAS[e.categoria]} · {textoAudiencia(e)}
      </p>
      <AvisoGuardar aviso={aviso} onRecargar={recargar} />
      {e.aviso && (
        <p className="area-admin-alerta-bloque" role="note">
          <CircleAlert size={16} aria-hidden="true" /> {e.aviso}
        </p>
      )}
      <div className="admin-editor area-admin-ficha">
        <div className="area-admin-columna">
          {e.estado === 'borrador' ? (
            <>
              {conVista && (
                <PanelVistaPrevia
                  e={e}
                  tocado={tocado}
                  onCerrar={() => {
                    setConVista(false);
                    document.getElementById(ID_VISTA)?.focus();
                  }}
                />
              )}
              <ConListas onSinSesion={onSinSesion}>
                {(l) => <FormularioEnvio key={`${e.version}-${vez}`} inicial={datosDe(e)} nueva={false} modalidades={l.modalidades} publicaciones={opcionesPublicacion(l.publicaciones, e.publicacion)} onGuardar={guardar} onRecargar={recargar} onCambio={() => setTocado(true)} />}
              </ConListas>
            </>
          ) : (
            <>
              {conCifras(e) && <Progreso e={e} sinConexion={sinConexion} />}
              {e.cifras.fallidos > 0 && <Fallidos key={e.cifras.fallidos} id={e.id} onSinSesion={onSinSesion} />}
              <Contenido e={e} onSinSesion={onSinSesion} />
            </>
          )}
        </div>
        <EstadoEnvioPanel e={e} ocupado={enviando} conVista={conVista} onVista={() => setConVista((v) => !v)} onAccion={alElegir} />
      </div>
      {(accion === 'enviar' || accion === 'programar') && <ConfirmarEnvio e={e} programar={accion === 'programar'} {...dialogo} onConfirmar={(destinatarios, cuando) => hacer(accion, () => confirmar(e, destinatarios, cuando))} />}
      {accion === 'prueba' && <DialogoPrueba fallo={fallo} {...dialogo} onConfirmar={(correo) => void mandarPrueba(correo)} />}
      {accion === 'cancelar' && (
        <Confirmacion titulo="¿Cancelar el envío?" boton="Cancelar el envío" haciendo="Cancelando…" {...dialogo} onConfirmar={() => void hacer('cancelar', () => cancelar(e))}>
          <p>No saldrá, y no podrás volver a programarlo: si cambias de idea, duplícalo.</p>
        </Confirmacion>
      )}
      {accion === 'detener' && (
        <Confirmacion titulo="¿Detener el envío?" boton="Detener" haciendo="Deteniendo…" {...dialogo} onConfirmar={() => void hacer('detener', () => detener(e))}>
          <p>Dejarán de salir los que faltan ({cuantos(e.cifras.pendientes)}). Los que ya han salido no se pueden recoger.</p>
          <p>No se puede reanudar. Si después lo duplicas y lo envías, les llegará otra vez a quienes ya lo tienen.</p>
        </Confirmacion>
      )}
      {accion === 'reintentar' && (
        <Confirmacion titulo="¿Reintentar los fallidos?" boton="Reintentar" haciendo="Reintentando…" {...dialogo} onConfirmar={() => void hacer('reintentar', () => reintentar(e))}>
          <p>Se volverá a enviar {cuantos(e.cifras.fallidos)}, solo a quienes no les llegó. A los demás no se les escribe.</p>
        </Confirmacion>
      )}
      {accion === 'borrar' && (
        <Confirmacion titulo="¿Borrar el borrador?" boton="Borrar" haciendo="Borrando…" {...dialogo} onConfirmar={() => void irse(() => borrar(e), () => RUTA_COMUNICACIONES)}>
          <p>Se borrará «{e.asunto}». No se puede deshacer.</p>
        </Confirmacion>
      )}
    </>
  );
}
