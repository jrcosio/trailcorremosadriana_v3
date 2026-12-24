/**
 * Alta y ficha de una publicación (feature 023 · US1, US2 y US8; FR-010 a FR-020 y FR-033): sus datos,
 * cómo se verá, y publicarla, retirarla, volver a publicarla o borrarla.
 */
import { useEffect, useRef, useState } from 'react';
import { Archive, ChevronLeft, CircleAlert, Eye, Megaphone, Trash2, X } from 'lucide-react';
import { Casilla } from '@/area/componentes/Campo';
import Dialogo from '@/area/componentes/Dialogo';
import VistaPublicacion from '@/area/componentes/VistaPublicacion';
import type { Publicacion } from '@/area/lib/asociacion';
import type { Resultado } from './lib/api';
import { fechaHora } from './lib/formato';
import { API_ARCHIVOS } from './lib/quedadas';
import { API_PUBLICACIONES, borrar, cambiosDe, claseEstado, CONFIRMA_PUBLICA, crear, datosDe, editar, ESTADOS, publicacionVacia, publicar, quienLaVera, retirar, RUTA_PUBLICACIONES, rutaPublicacion, textoTipo, type EnvioPublicacion, type PublicacionPanel } from './lib/publicaciones';
import { AvisoGuardar, avisoSinGuardar, Cargando, ErrorCarga, useDatosPanel, type AvisoGuardado } from './comun';
import DialogoMotivo from './DialogoMotivo';
import FormularioPublicacion from './FormularioPublicacion';

const SIN_GUARDAR = 'Tienes cambios sin guardar en el formulario. Guárdalos antes, o recarga la página para descartarlos.';

function Volver() {
  return (
    <a href={RUTA_PUBLICACIONES} className="back-link">
      <ChevronLeft size={17} aria-hidden="true" /> Volver a las publicaciones
    </a>
  );
}

export function NuevaPublicacion() {
  const [inicial] = useState(() => publicacionVacia());
  async function guardar(envio: EnvioPublicacion) {
    const r = await crear(envio);
    // Sustituye al formulario en el historial: con «Atrás» no se vuelve a una ya creada.
    if (r.tipo === 'ok') window.location.replace(rutaPublicacion(r.datos.id));
    return r;
  }
  return (
    <>
      <Volver />
      <h2 className="area-admin-titulo-ficha">Publicación nueva</h2>
      <p className="area-admin-nota-lista">Se guarda como borrador: nadie la ve hasta que la publiques. Basta el título para guardarla.</p>
      <div className="area-admin-ficha">
        <FormularioPublicacion inicial={inicial} nueva onGuardar={guardar} />
      </div>
    </>
  );
}

// ── Vista previa (FR-013) ────────────────────────────────────────────────────────────────────

const AVISO_VISTA: Record<PublicacionPanel['estado'], string> = {
  borrador: 'No está publicada: solo la ve la administración.',
  publicada: 'Así la ve ahora su audiencia.',
  retirada: 'Está retirada: solo la ve la administración.',
};

export function TarjetaVista({ p, vista, tocado }: { p: Pick<PublicacionPanel, 'estado'>; vista: Publicacion; tocado: boolean }) {
  return (
    <>
      <p className="info-bar area-aviso">
        {AVISO_VISTA[p.estado]}
        {tocado && ' Lo que no has guardado no sale.'}
      </p>
      <h4 className="area-admin-vista-titulo">{vista.titulo}</h4>
      <VistaPublicacion publicacion={vista} base={API_ARCHIVOS} />
    </>
  );
}

function VistaPrevia({ p, tocado, onCerrar }: { p: PublicacionPanel; tocado: boolean; onCerrar: () => void }) {
  // El formulario está al lado, quizá a medio escribir: si la sesión caduca, se dice aquí.
  const { estado, cargar } = useDatosPanel<Publicacion>(`${API_PUBLICACIONES}/${p.id}/vista-previa`, null);
  const titulo = useRef<HTMLHeadingElement>(null);
  // Sale lejos del botón: el foco va a ella.
  useEffect(() => titulo.current?.focus(), []);
  return (
    <section className="admin-card area-admin-vista" aria-labelledby="publicacion-vista">
      <div className="admin-card-head">
        <h3 id="publicacion-vista" ref={titulo} tabIndex={-1}>
          Vista previa
        </h3>
        <button type="button" className="button secondary" onClick={onCerrar}>
          <X size={17} aria-hidden="true" /> Cerrar la vista previa
        </button>
      </div>
      {estado.tipo === 'carga' && (
        <p className="area-admin-cargando" role="status">
          Cargando la vista previa…
        </p>
      )}
      {estado.tipo === 'error' && <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />}
      {estado.tipo === 'ok' && <TarjetaVista p={p} vista={estado.datos} tocado={tocado} />}
    </section>
  );
}

// ── Estado y acciones ────────────────────────────────────────────────────────────────────────

export const ID_VISTA = 'publicacion-ver-vista';

type PropsEstado = { p: PublicacionPanel; ocupado?: boolean; conVista?: boolean; onVista?: () => void; onPublicar?: () => void; onRetirar?: () => void; onBorrar?: () => void };

export function EstadoPublicacionPanel({ p, ocupado = false, conVista = false, onVista, onPublicar, onRetirar, onBorrar }: PropsEstado) {
  const publicada = p.estado === 'publicada';
  return (
    <aside className="admin-card publish-card area-admin-estado area-admin-estado-quedada">
      <h3>Estado</h3>
      <span className={`status-pill ${claseEstado(p.estado)}`}>{ESTADOS[p.estado]}</span>
      {p.estado === 'borrador' && <p>Nadie la ve todavía.</p>}
      {publicada && p.publicada_en && <p>Desde el {fechaHora(p.publicada_en)}.</p>}
      {p.estado === 'retirada' && p.retirada_en && (
        <>
          <p>Desde el {fechaHora(p.retirada_en)}. Nadie la ve.</p>
          <p>Motivo: {p.motivo_retirada}</p>
        </>
      )}
      <p>
        {publicada ? 'La ven' : 'La verán'} <strong>{p.audiencia === 'socios' ? 'los socios' : 'todas las cuentas'}</strong>.
      </p>
      <p>La creó {p.autor ?? 'un usuario borrado'}.</p>
      <button id={ID_VISTA} type="button" className="button secondary" aria-pressed={conVista} onClick={onVista}>
        <Eye size={17} aria-hidden="true" /> Vista previa
      </button>
      {!publicada && p.falta.length > 0 && (
        <>
          <p>Para publicarla falta:</p>
          <ul className="area-admin-falta">
            {p.falta.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
        </>
      )}
      {!publicada && !p.falta.length && (
        <button type="button" className="button" disabled={ocupado} onClick={onPublicar}>
          <Megaphone size={17} aria-hidden="true" /> {p.estado === 'retirada' ? 'Volver a publicar' : 'Publicar'}
        </button>
      )}
      {publicada ? (
        <button type="button" className="button secondary" disabled={ocupado} onClick={onRetirar}>
          <Archive size={17} aria-hidden="true" /> Retirar
        </button>
      ) : (
        <button type="button" className="button secondary" disabled={ocupado} onClick={onBorrar}>
          <Trash2 size={17} aria-hidden="true" /> Borrar
        </button>
      )}
    </aside>
  );
}

// ── Confirmaciones ───────────────────────────────────────────────────────────────────────────

type PropsPublicar = { p: PublicacionPanel; enviando: boolean; error?: string; onConfirmar?: (confirma: boolean) => void; onCerrar?: () => void };

/** Quién lo verá, qué revisar y, si es para todas las cuentas, su confirmación (FR-014 y FR-016). */
export function ConfirmarPublicar({ p, enviando, error: inicial = '', onConfirmar, onCerrar }: PropsPublicar) {
  const abierta = p.audiencia === 'cuentas';
  const [confirma, setConfirma] = useState(false);
  const [error, setError] = useState(inicial);
  function alConfirmar() {
    if (abierta && !confirma) {
      setError(CONFIRMA_PUBLICA);
      return document.getElementById('publicar-confirma')?.focus();
    }
    onConfirmar?.(confirma);
  }
  return (
    <Dialogo abierto titulo={p.estado === 'retirada' ? '¿Volver a publicarla?' : '¿Publicarla?'} onCerrar={() => !enviando && onCerrar?.()}>
      <p>{quienLaVera(p.audiencia)} Se ve desde este momento.</p>
      {p.archivo && (
        <p className="area-admin-alerta-bloque" role="note">
          <CircleAlert size={16} aria-hidden="true" /> Podrán descargar «{p.archivo.nombre}». Comprueba antes los datos personales que contenga.
        </p>
      )}
      {abierta && (
        <Casilla
          id="publicar-confirma"
          etiqueta="Confirmo que la podrá ver también quien no es socio"
          checked={confirma}
          error={error}
          onChange={(e) => {
            setConfirma(e.target.checked);
            setError('');
          }}
        />
      )}
      <div className="area-dialogo-botones">
        <button type="button" className="button secondary" onClick={onCerrar} disabled={enviando}>
          Volver
        </button>
        <button type="button" className="button" onClick={alConfirmar} disabled={enviando}>
          {enviando ? 'Publicando…' : 'Publicar'}
        </button>
      </div>
    </Dialogo>
  );
}

export function ConfirmarBorrar({ p, enviando, onConfirmar, onCerrar }: { p: PublicacionPanel; enviando: boolean; onConfirmar?: () => void; onCerrar?: () => void }) {
  return (
    <Dialogo abierto titulo="¿Borrar la publicación?" onCerrar={() => !enviando && onCerrar?.()}>
      <p>
        Se borrará «{p.titulo}»{p.archivo || p.foto ? ' con sus archivos' : ''}. No se puede deshacer.
      </p>
      <div className="area-dialogo-botones">
        <button type="button" className="button secondary" onClick={onCerrar} disabled={enviando}>
          Volver
        </button>
        <button type="button" className="button" onClick={onConfirmar} disabled={enviando}>
          {enviando ? 'Borrando…' : 'Borrar'}
        </button>
      </div>
    </Dialogo>
  );
}

// ── Ficha ────────────────────────────────────────────────────────────────────────────────────

type Accion = 'publicar' | 'retirar' | 'borrar';

export default function FichaPublicacion({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const { estado, setEstado, cargar } = useDatosPanel<PublicacionPanel>(`${API_PUBLICACIONES}/${id}`, onSinSesion);
  const [accion, setAccion] = useState<Accion | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState<AvisoGuardado | null>(null);
  const [fallo, setFallo] = useState('');
  const [conVista, setConVista] = useState(false);
  const [vez, setVez] = useState(0);
  /** El formulario tiene algo sin guardar. */
  const [tocado, setTocado] = useState(false);

  if (estado.tipo === 'carga') return <Cargando texto="Cargando la publicación…" />;
  if (estado.tipo === 'error')
    return estado.noExiste ? (
      <section className="admin-card">
        <h2>Esta publicación no existe.</h2>
        <a href={RUTA_PUBLICACIONES}>Volver a las publicaciones</a>
      </section>
    ) : (
      <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
    );
  const p = estado.datos;

  const recargar = () => {
    setAviso(null);
    setTocado(false);
    setVez((v) => v + 1);
    void cargar();
  };
  const mostrar = (datos: PublicacionPanel, texto: string) => {
    setEstado({ tipo: 'ok', datos });
    setAviso({ tipo: 'ok', texto });
  };
  /** Publicar, retirar o borrar no puede dejar atrás lo escrito en el formulario. */
  const siGuardado = (siguiente: Accion) => {
    if (tocado) return setAviso({ tipo: 'error', texto: SIN_GUARDAR });
    setFallo('');
    setAccion(siguiente);
  };

  async function guardar({ cuerpo, confirma }: EnvioPublicacion): Promise<Resultado<unknown>> {
    setAviso(null);
    const cambios = cambiosDe(p, cuerpo);
    if (!Object.keys(cambios).length) {
      setTocado(false);
      setAviso({ tipo: 'ok', texto: 'No había cambios que guardar.' });
      return { tipo: 'ok', datos: p };
    }
    const r = await editar(p, cambios, confirma);
    if (r.tipo === 'ok') {
      setTocado(false);
      mostrar(r.datos, r.datos.estado === 'publicada' ? 'Cambios guardados. Ya se ven.' : 'Cambios guardados.');
    }
    // Con la sesión caducada, el formulario lo dice y conserva lo escrito.
    return r;
  }

  async function ejecutar(peticion: () => Promise<Resultado<PublicacionPanel | void>>, hecho: (datos: PublicacionPanel) => string) {
    if (enviando) return;
    setEnviando(true);
    setAviso(null);
    setFallo('');
    const r = await peticion();
    // Borrada, la página se va: el botón no vuelve.
    if (r.tipo === 'ok' && !r.datos) return window.location.replace(RUTA_PUBLICACIONES);
    setEnviando(false);
    if (r.tipo === 'sin_sesion') return onSinSesion();
    if (r.tipo !== 'ok' && accion === 'retirar') return setFallo(avisoSinGuardar(r).texto);
    setAccion(null);
    if (r.tipo !== 'ok') return setAviso(avisoSinGuardar(r));
    if (!r.datos) return;
    setVez((v) => v + 1);
    mostrar(r.datos, hecho(r.datos));
  }

  const cerrar = () => setAccion(null);
  return (
    <>
      <Volver />
      <h2 className="area-admin-titulo-ficha">{p.titulo}</h2>
      <p className="area-admin-nota-lista">{textoTipo(p)}</p>
      <AvisoGuardar aviso={aviso} onRecargar={recargar} />
      <div className="admin-editor area-admin-ficha">
        <div className="area-admin-columna area-admin-quedada">
          {conVista && (
            <VistaPrevia
              key={p.version}
              p={p}
              tocado={tocado}
              onCerrar={() => {
                setConVista(false);
                document.getElementById(ID_VISTA)?.focus();
              }}
            />
          )}
          <FormularioPublicacion key={`${p.version}-${vez}`} inicial={datosDe(p)} nueva={false} publicada={p.estado === 'publicada'} audienciaActual={p.audiencia} onGuardar={guardar} onRecargar={recargar} onCambio={() => setTocado(true)} />
        </div>
        <EstadoPublicacionPanel p={p} ocupado={enviando} conVista={conVista} onVista={() => setConVista((v) => !v)} onPublicar={() => siGuardado('publicar')} onRetirar={() => siGuardado('retirar')} onBorrar={() => siGuardado('borrar')} />
      </div>
      {accion === 'publicar' && <ConfirmarPublicar p={p} enviando={enviando} onCerrar={cerrar} onConfirmar={(confirma) => void ejecutar(() => publicar(p, confirma), () => 'Publicada. Ya se ve.')} />}
      {accion === 'retirar' && (
        <DialogoMotivo
          titulo="¿Retirar la publicación?"
          explicacion="Dejará de verse y sus archivos dejarán de poder descargarse, también para quien la tenga abierta. Podrás corregirla y volver a publicarla."
          ayuda="Solo lo verá la administración."
          boton="Retirar"
          enviando={enviando}
          fallo={fallo}
          onCerrar={cerrar}
          onConfirmar={(motivo) => void ejecutar(() => retirar(p, motivo), () => 'Retirada. Ya no se ve.')}
        />
      )}
      {accion === 'borrar' && <ConfirmarBorrar p={p} enviando={enviando} onCerrar={cerrar} onConfirmar={() => void ejecutar(() => borrar(p), () => '')} />}
    </>
  );
}
