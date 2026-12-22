/**
 * El bloque Renovación de Mi membresía (feature 016 · US3–US6, FR-019–FR-026).
 *
 * Dice cómo se renueva la cuota y ofrece solo las acciones que da el servidor. Nada se da por hecho
 * hasta que Stripe lo confirma: si no responde, el error queda en el diálogo y se puede reintentar.
 * Si la situación cambió en otra pestaña (409), se avisa y se recarga el estado real (FR-023).
 */
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { CircleAlert, CreditCard } from 'lucide-react';
import { MENSAJE_RED, textoEspera, type Resultado } from '../lib/api';
import type { Membresia } from '../lib/cuenta';
import { euros, fechaHoraPeninsular } from '../lib/formato';
import { esPaginaDePago } from '../lib/pagos';
import { abrirPortal, cambiarRenovacion, descartarActivacion, TEXTOS_RENOVACION as T, textoAceptacion, textoDesactivar, textoIntento, type Renovacion } from '../lib/renovacion';
import { TEXTOS } from '../lib/textos';
import { Casilla } from './Campo';
import Dialogo from './Dialogo';

type Confirmable = 'desactivar' | 'reanudar' | 'descartar';

const DIALOGOS: Record<Confirmable, { titulo: string; confirmar: string; enviando: string; hecha: string }> = {
  desactivar: { titulo: T.desactivarTitulo, confirmar: T.desactivar, enviando: T.desactivando, hecha: T.hechaDesactivar },
  reanudar: { titulo: T.reanudarTitulo, confirmar: T.reanudar, enviando: T.reanudando, hecha: T.hechaReanudar },
  descartar: { titulo: T.descartarTitulo, confirmar: T.descartar, enviando: T.descartando, hecha: T.hechaDescartar },
};

/** El mensaje de una respuesta que no ha salido bien. */
export function mensajeDeFallo(r: Exclude<Resultado<unknown>, { tipo: 'ok' }>): string {
  if (r.tipo === 'limite') return `${r.mensaje} ${textoEspera(r.segundos)}`;
  return 'mensaje' in r ? r.mensaje : MENSAJE_RED;
}

type PropsDialogo = {
  accion: Confirmable;
  renovacion: Renovacion;
  vigenteHasta: string | null;
  acepta?: boolean;
  faltaAceptar?: boolean;
  enviando?: boolean;
  error?: string;
  onAceptar?: (acepta: boolean) => void;
  onConfirmar?: () => void;
  onCerrar?: () => void;
};

/** La confirmación de cada acción, sin efectos (se prueba con `renderToStaticMarkup`). */
export function DialogoRenovacion({ accion, renovacion, vigenteHasta, acepta = false, faltaAceptar = false, enviando = false, error = '', onAceptar, onConfirmar, onCerrar = () => undefined }: PropsDialogo) {
  const textos = DIALOGOS[accion];
  const importe = renovacion.importe_centimos ?? 0;
  return (
    <Dialogo abierto titulo={textos.titulo} onCerrar={onCerrar}>
      {accion === 'desactivar' && <p>{textoDesactivar(renovacion, vigenteHasta)}</p>}
      {accion === 'descartar' && <p>{T.descartarTexto}</p>}
      {accion === 'reanudar' && (
        <>
          <p>{`${T.hoyNada} El próximo cargo será de ${euros(importe)}, el ${fechaHoraPeninsular(renovacion.periodo_fin)}.`}</p>
          <Casilla id="reanudar-acepta" etiqueta={textoAceptacion(importe)} checked={acepta} error={faltaAceptar ? T.faltaAceptar : null} onChange={(e) => onAceptar?.(e.target.checked)} />
        </>
      )}
      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}
      <div className="area-dialogo-botones">
        <button type="button" className="button secondary" onClick={onCerrar}>
          {TEXTOS.volver}
        </button>
        <button type="button" className="button" disabled={enviando} aria-busy={enviando || undefined} onClick={onConfirmar}>
          {enviando ? textos.enviando : error ? TEXTOS.reintentar : textos.confirmar}
        </button>
      </div>
    </Dialogo>
  );
}

function Datos({ children }: { children: ReactNode }) {
  return <dl className="area-renovacion-datos">{children}</dl>;
}

function Dato({ nombre, valor }: { nombre: string; valor: string | null }) {
  if (!valor) return null;
  return (
    <>
      <dt>{nombre}</dt>
      <dd>{valor}</dd>
    </>
  );
}

/** Lo que se sabe de la renovación en cada estado (FR-019). */
function Situacion({ renovacion, membresia }: { renovacion: Renovacion; membresia: Membresia }) {
  const importe = renovacion.importe_centimos === null ? null : euros(renovacion.importe_centimos);
  const fin = fechaHoraPeninsular(membresia.vigente_hasta) || null;
  switch (renovacion.estado) {
    case 'activa':
      return (
        <Datos>
          <Dato nombre={T.modo} valor={T.automatica} />
          <Dato nombre={TEXTOS.modalidad} valor={renovacion.plan?.nombre ?? null} />
          <Dato nombre={TEXTOS.importe} valor={importe} />
          <Dato nombre={T.proximoCargo} valor={fechaHoraPeninsular(renovacion.proximo_cargo_en) || null} />
          <Dato nombre={T.finDeTuAnualidad} valor={fin} />
        </Datos>
      );
    case 'desactivada':
      return (
        <>
          <p>
            {T.sinMasCargos}
            {renovacion.motivo !== 'persona' && renovacion.motivo_texto && ` ${renovacion.motivo_texto}`}
          </p>
          <Datos>
            <Dato nombre={T.finDeTuAnualidad} valor={fin} />
          </Datos>
        </>
      );
    case 'cobro_fallido':
      return (
        <>
          <p>{`${importe} · ${textoIntento(renovacion.proximo_intento_en)}`}</p>
          <p>{T.cobroFallidoQueHacer}</p>
        </>
      );
    case 'cobrando':
      return <p>{importe ? `${importe}. ${T.cobrandoTexto}` : T.cobrandoTexto}</p>;
    case 'sin_terminar':
      return (
        <>
          <p>{T.sinTerminarTexto}</p>
          <Datos>
            <Dato nombre={TEXTOS.modalidad} valor={renovacion.plan?.nombre ?? null} />
            <Dato nombre={T.cadaCargo} valor={importe} />
            <Dato nombre={T.primerCargo} valor={fechaHoraPeninsular(renovacion.proximo_cargo_en) || null} />
          </Datos>
        </>
      );
    default:
      return <p>{T.modoManual}</p>;
  }
}

const TITULOS: Partial<Record<Renovacion['estado'], string>> = {
  desactivada: T.desactivada,
  cobro_fallido: T.cobroFallido,
  cobrando: T.cobrando,
  sin_terminar: T.sinTerminar,
};

type PropsVista = {
  renovacion: Renovacion;
  membresia: Membresia;
  aviso?: string;
  error?: string;
  abriendo?: boolean;
  onAccion?: (accion: Confirmable) => void;
  onPortal?: () => void;
  /** Lleva a contratarla, si se puede (FR-020). */
  onActivar?: () => void;
};

/** El bloque con sus acciones, sin efectos. */
export function VistaRenovacion({ renovacion, membresia, aviso = '', error = '', abriendo = false, onAccion, onPortal, onActivar }: PropsVista) {
  const parrafo = useRef<HTMLParagraphElement | null>(null);
  // El botón pulsado ya no existe: el foco pasa al resultado, que además se anuncia.
  useEffect(() => {
    if (aviso) parrafo.current?.focus();
  }, [aviso]);
  const puede = (accion: Renovacion['acciones'][number]) => renovacion.acciones.includes(accion);
  const continuar = puede('continuar') && renovacion.checkout_url && esPaginaDePago(renovacion.checkout_url) ? renovacion.checkout_url : null;
  const alerta = renovacion.estado === 'cobro_fallido';
  const boton = (accion: Confirmable, texto: string) =>
    puede(accion) && (
      <button type="button" className="button secondary" aria-haspopup="dialog" onClick={() => onAccion?.(accion)}>
        {texto}
      </button>
    );
  return (
    <section className={`area-formulario area-renovacion${alerta ? ' area-pago-aviso' : ''}`} aria-labelledby="renovacion">
      {alerta && <CircleAlert className="area-icono" aria-hidden="true" />}
      <h2 id="renovacion">{TITULOS[renovacion.estado] ?? T.renovacion}</h2>
      <div className="area-aviso-anulacion" role="status">
        {aviso && (
          <p ref={parrafo} tabIndex={-1} className="success-message">
            {aviso}
          </p>
        )}
      </div>
      <Situacion renovacion={renovacion} membresia={membresia} />
      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}
      {(renovacion.acciones.length > 0 || onActivar) && (
        <div className="area-enlaces">
          {continuar && (
            <button type="button" className="button" onClick={() => window.location.assign(continuar)}>
              {T.continuar}
            </button>
          )}
          {puede('metodo_pago') && (
            <button type="button" className={`button${alerta ? '' : ' secondary'}`} disabled={abriendo} aria-busy={abriendo || undefined} onClick={onPortal}>
              <CreditCard size={18} aria-hidden="true" />
              {abriendo ? T.abriendoPortal : T.metodoDePago}
            </button>
          )}
          {boton('reanudar', T.reanudar)}
          {boton('desactivar', T.desactivar)}
          {boton('descartar', T.descartar)}
          {onActivar && (
            <button type="button" className="button secondary" onClick={onActivar}>
              {T.activarTitulo}
            </button>
          )}
        </div>
      )}
    </section>
  );
}

type Props = {
  renovacion: Renovacion;
  membresia: Membresia;
  /** Tras cualquier cambio, o si la situación era otra: hay que volver a pedir Mi membresía. */
  onCambio: () => void;
  onSinSesion: () => void;
  onActivar?: () => void;
};

export default function BloqueRenovacion({ renovacion, membresia, onCambio, onSinSesion, onActivar }: Props) {
  const [accion, setAccion] = useState<Confirmable | null>(null);
  const [acepta, setAcepta] = useState(false);
  const [faltaAceptar, setFaltaAceptar] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [abriendo, setAbriendo] = useState(false);
  const [error, setError] = useState('');
  const [errorDialogo, setErrorDialogo] = useState('');
  const [aviso, setAviso] = useState('');

  function abrir(nueva: Confirmable) {
    setAcepta(false);
    setFaltaAceptar(false);
    setErrorDialogo('');
    setError('');
    setAviso('');
    setAccion(nueva);
  }

  async function confirmar() {
    if (enviando || accion === null) return;
    if (accion === 'reanudar' && !acepta) {
      setFaltaAceptar(true);
      document.getElementById('reanudar-acepta')?.focus();
      return;
    }
    setEnviando(true);
    setErrorDialogo('');
    const r = accion === 'descartar' ? await descartarActivacion() : await cambiarRenovacion(accion === 'reanudar' ? 'automatica' : 'manual', renovacion.version);
    setEnviando(false);
    if (r.tipo === 'ok') {
      setAccion(null);
      setAviso(DIALOGOS[accion].hecha);
      return onCambio();
    }
    if (r.tipo === 'sin_sesion') return onSinSesion();
    if (r.tipo === 'conflicto') {
      setAccion(null);
      setError(r.mensaje);
      return onCambio();
    }
    setErrorDialogo(mensajeDeFallo(r));
  }

  async function portal() {
    if (abriendo) return;
    setAbriendo(true);
    setError('');
    setAviso('');
    const r = await abrirPortal();
    // Se queda «Abriendo Stripe…» hasta que el navegador sale.
    if (r.tipo === 'ok' && esPaginaDePago(r.datos.portal_url)) return window.location.assign(r.datos.portal_url);
    setAbriendo(false);
    if (r.tipo === 'sin_sesion') return onSinSesion();
    setError(r.tipo === 'ok' ? MENSAJE_RED : mensajeDeFallo(r));
    if (r.tipo === 'conflicto') onCambio();
  }

  return (
    <>
      <VistaRenovacion renovacion={renovacion} membresia={membresia} aviso={aviso} error={error} abriendo={abriendo} onAccion={abrir} onPortal={() => void portal()} onActivar={onActivar} />
      {accion && (
        <DialogoRenovacion
          accion={accion}
          renovacion={renovacion}
          vigenteHasta={membresia.vigente_hasta}
          acepta={acepta}
          faltaAceptar={faltaAceptar}
          enviando={enviando}
          error={errorDialogo}
          onAceptar={(valor) => {
            setAcepta(valor);
            setFaltaAceptar(false);
          }}
          onConfirmar={() => void confirmar()}
          onCerrar={() => !enviando && setAccion(null)}
        />
      )}
    </>
  );
}
