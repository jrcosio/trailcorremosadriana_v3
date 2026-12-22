/**
 * Ficha de una quedada (feature 020, US3 a US8; FR-009, FR-011, FR-016, FR-017 y FR-032).
 *
 * Los datos, la propia plaza, quién va, el track y, para quien la organiza, el listado y la
 * cancelación. Solo ofrece lo que la persona puede hacer, y dice por qué no puede lo demás. Si al
 * apuntarse la situación había cambiado, explica el motivo y muestra la actual (US8.5).
 */
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Ban, Download, Pencil } from 'lucide-react';
import { AreaTexto } from '../componentes/Campo';
import Dialogo from '../componentes/Dialogo';
import Estado from '../componentes/Estado';
import { ListadoOperativo, NombresQuedada } from '../componentes/InscritosQuedada';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import { falloDeRespuesta, type FalloRespuesta } from '../componentes/SolicitudesVinculo';
import type { Resultado } from '../lib/api';
import { guardarArchivo, textoDesnivel, textoKm } from '../lib/pasaporte';
import {
  apuntarme,
  cancelarPlaza,
  cancelarQuedada,
  DIFICULTADES,
  errorMotivo,
  explicaMotivo,
  fechaLarga,
  LIMITES,
  pedirQuedada,
  pedirTrack,
  RUTA_QUEDADAS,
  rutaEditar,
  rutaQuedada,
  SITUACIONES_QUEDADA,
  textoPlazas,
  textoTamano,
  TEXTOS_QUEDADAS as T,
  type MiPlaza,
  type Quedada,
  type Track,
} from '../lib/quedadas';
import { RUTA_MEMBRESIA } from '../lib/renovacion';
import { TEXTOS } from '../lib/textos';
import { EstadoFallo } from './Pasaporte';

/** También la que existe pero no puede ver: no se distinguen (FR-008). */
export function QuedadaNoExiste() {
  return (
    <Estado tipo="vacio" titulo={T.noExiste} mensaje={T.noExisteTexto}>
      <a className="button" href={RUTA_QUEDADAS}>
        {T.verTodas}
      </a>
    </Estado>
  );
}

function Datos({ filas }: { filas: [string, ReactNode][] }) {
  return (
    <dl className="area-resultado-datos">
      {filas
        .filter(([, valor]) => valor !== '' && valor !== null)
        .map(([rotulo, valor]) => (
          <div key={rotulo} className="area-dato">
            <dt>{rotulo}</dt>
            <dd>{valor}</dd>
          </div>
        ))}
    </dl>
  );
}

function LaSalida({ quedada: q }: { quedada: Quedada }) {
  return (
    <section className="area-formulario" aria-labelledby="titulo-salida">
      <h2 id="titulo-salida">{T.losDatos}</h2>
      {q.descripcion && <p className="area-texto-libre">{q.descripcion}</p>}
      <Datos
        filas={[
          [T.salida, <time dateTime={q.inicio}>{fechaLarga(q.inicio)}</time>],
          [T.puntoEncuentro, q.punto_encuentro],
          [T.responsable, q.responsable],
          [T.limite, q.limite_inscripcion && <time dateTime={q.limite_inscripcion}>{fechaLarga(q.limite_inscripcion)}</time>],
        ]}
      />
    </section>
  );
}

/** La descarga con su espera y su error al lado. */
export function BotonTrack({ track, error: errorInicial = '', onSinSesion }: { track: Track; error?: string; onSinSesion?: () => void }) {
  const [estado, setEstado] = useState<'reposo' | 'preparando' | 'hecho'>('reposo');
  const [error, setError] = useState(errorInicial);

  async function descargar() {
    if (estado === 'preparando') return;
    setEstado('preparando');
    setError('');
    const r = await pedirTrack(track.id);
    if (r.tipo === 'ok') {
      guardarArchivo(r.datos, track.nombre);
      return setEstado('hecho');
    }
    if (r.tipo === 'sin_sesion') return onSinSesion?.();
    setEstado('reposo');
    setError(r.tipo === 'no_disponible' ? T.trackNoDisponible : falloDeRespuesta(r).mensaje);
  }

  return (
    <div className="area-descarga">
      <button type="button" className="button secondary" onClick={descargar} aria-disabled={estado === 'preparando' || undefined}>
        <Download size={16} aria-hidden="true" /> {estado === 'preparando' ? T.preparandoGpx : T.descargarGpx}
      </button>
      <small>
        {track.nombre} · {textoTamano(track.tamano)}
      </small>
      <span className="area-oculto" role="status">
        {estado === 'preparando' ? T.preparandoGpx : estado === 'hecho' ? T.gpxDescargado : ''}
      </span>
      {error && (
        <p className="area-error-campo" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

function ElRecorrido({ quedada: q, onSinSesion }: { quedada: Quedada; onSinSesion?: () => void }) {
  return (
    <section className="area-formulario" aria-labelledby="titulo-recorrido">
      <h2 id="titulo-recorrido">{T.elRecorrido}</h2>
      <p className="area-texto-libre">{q.recorrido}</p>
      <Datos
        filas={[
          [T.distancia, textoKm(q.distancia_km)],
          [T.desnivel, textoDesnivel(q.desnivel_m)],
          [T.dificultad, DIFICULTADES[q.dificultad]],
          [T.ritmo, q.ritmo],
          [T.recomendaciones, q.recomendaciones && <span className="area-texto-libre">{q.recomendaciones}</span>],
        ]}
      />
      {q.gpx && <BotonTrack track={q.gpx} onSinSesion={onSinSesion} />}
    </section>
  );
}

type PropsPlaza = {
  quedada: Quedada;
  onPlaza?: (plaza: MiPlaza) => void;
  /** Vuelve a pedir la ficha sin quitar de la vista lo que se acaba de decir. */
  onActualizar?: () => void;
  /** La sesión caducó con la ficha abierta: se pide entrar y se vuelve a ella. */
  onSinSesion?: () => void;
  confirmando?: boolean;
  fallo?: FalloRespuesta | null;
};

export function TuPlaza({ quedada: q, onPlaza, onActualizar, onSinSesion, confirmando = false, fallo: falloInicial = null }: PropsPlaza) {
  const [confirmar, setConfirmar] = useState(confirmando);
  const [enviando, setEnviando] = useState(false);
  const [hecho, setHecho] = useState('');
  const [fallo, setFallo] = useState(falloInicial);
  const aviso = useRef<HTMLParagraphElement>(null);

  // El botón que se ha pulsado desaparece: el foco va a lo que ha pasado, que así se lee.
  useEffect(() => {
    if (hecho) aviso.current?.focus();
  }, [hecho]);

  async function cambiar(accion: (id: number) => Promise<Resultado<MiPlaza>>, exito: string) {
    if (enviando) return;
    setEnviando(true);
    setFallo(null);
    setHecho('');
    const r = await accion(q.id);
    setEnviando(false);
    setConfirmar(false);
    if (r.tipo === 'ok') {
      onPlaza?.(r.datos);
      return setHecho(exito);
    }
    if (r.tipo === 'sin_sesion') return onSinSesion?.();
    setFallo(r.tipo === 'no_disponible' ? { mensaje: `${T.noExiste}.` } : falloDeRespuesta(r));
    // La situación no era la que se veía: se enseña la actual con el motivo al lado (US8.5).
    if (r.tipo === 'conflicto' || r.tipo === 'denegado' || r.tipo === 'no_disponible') onActualizar?.();
  }

  const terminada = q.situacion === 'cancelada' || q.situacion === 'realizada';
  return (
    <section className="area-formulario area-tu-plaza" aria-labelledby="titulo-plaza" aria-busy={enviando || undefined}>
      <h2 id="titulo-plaza">{T.tuPlaza}</h2>
      <p>
        <span className="area-etiqueta-estado">{SITUACIONES_QUEDADA[q.situacion]}</span>
      </p>
      <p>{textoPlazas(q)}</p>
      {hecho && (
        <p ref={aviso} tabIndex={-1} className="success-message area-plaza-hecha">
          {hecho}
        </p>
      )}
      <ErrorFormulario mensaje={fallo?.mensaje ?? ''} />
      {q.apuntado && !hecho && (
        <p>
          <strong>{terminada ? T.estuviste : T.plazaConfirmada}</strong>
        </p>
      )}
      {q.puede_cancelar && (
        <>
          <p>{T.puedesCancelar}</p>
          <button type="button" className="button secondary" onClick={() => setConfirmar(true)}>
            {T.cancelarPlaza}
          </button>
        </>
      )}
      {/* Recién rechazada, el motivo ya está arriba: no se repite. */}
      {q.motivo_no && !fallo && <p>{explicaMotivo(q.motivo_no, q)}</p>}
      {q.motivo_no === 'solo_socios' && (
        <a className="button" href={RUTA_MEMBRESIA}>
          {TEXTOS.irAMiMembresiaEnlace}
        </a>
      )}
      {q.puede_apuntarse && (
        <button type="button" className="button" disabled={enviando} onClick={() => cambiar(apuntarme, T.plazaTuya)}>
          {enviando ? T.apuntando : T.meApunto}
        </button>
      )}
      <Dialogo abierto={confirmar} titulo={T.confirmarCancelarPlaza} onCerrar={() => !enviando && setConfirmar(false)}>
        <p>{T.confirmarCancelarPlazaTexto}</p>
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={() => setConfirmar(false)} disabled={enviando}>
            {T.conservarPlaza}
          </button>
          <button type="button" className="button" onClick={() => cambiar(cancelarPlaza, T.plazaCancelada)} disabled={enviando}>
            {enviando ? T.cancelandoPlaza : T.cancelarPlaza}
          </button>
        </div>
      </Dialogo>
    </section>
  );
}

type PropsCancelar = { quedada: Quedada; abierto: boolean; onCerrar: () => void; onCancelada?: (q: Quedada) => void; onActualizar?: () => void; onSinSesion?: () => void; fallo?: FalloRespuesta | null };

export function CancelarQuedada({ quedada: q, abierto, onCerrar, onCancelada, onActualizar, onSinSesion, fallo: falloInicial = null }: PropsCancelar) {
  const [motivo, setMotivo] = useState('');
  const [error, setError] = useState('');
  const [fallo, setFallo] = useState(falloInicial);
  const [enviando, setEnviando] = useState(false);

  // Al volver a abrirlo se puede cancelar otra vez: el conflicto era de la versión anterior. El
  // motivo ya escrito se conserva.
  function cerrar() {
    setFallo(null);
    setError('');
    onCerrar();
  }

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setFallo(null);
    const falta = errorMotivo(motivo) ?? '';
    setError(falta);
    if (falta) return document.getElementById('cancelar-motivo')?.focus();
    setEnviando(true);
    const r = await cancelarQuedada(q.id, q.version ?? 0, motivo);
    setEnviando(false);
    if (r.tipo === 'ok') return onCancelada?.(r.datos);
    if (r.tipo === 'sin_sesion') return onSinSesion?.();
    setFallo(falloDeRespuesta(r));
  }

  return (
    <Dialogo abierto={abierto} titulo={T.confirmarCancelar} onCerrar={() => !enviando && cerrar()}>
      <p>{T.confirmarCancelarTexto}</p>
      <form onSubmit={alEnviar} noValidate aria-busy={enviando || undefined}>
        <AreaTexto id="cancelar-motivo" etiqueta={T.motivo} required rows={4} maxLength={LIMITES.motivo} value={motivo} error={error} ayuda={T.motivoAyuda} onChange={(e) => setMotivo(e.target.value)} />
        <ErrorFormulario mensaje={fallo?.mensaje ?? ''} />
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={cerrar} disabled={enviando}>
            {T.noCancelar}
          </button>
          {fallo?.recargar ? (
            <button
              type="button"
              className="button"
              onClick={() => {
                cerrar();
                onActualizar?.();
              }}
            >
              {TEXTOS.recargar}
            </button>
          ) : (
            <button type="submit" className="button" disabled={enviando}>
              {enviando ? T.cancelando : T.cancelarQuedada}
            </button>
          )}
        </div>
      </form>
    </Dialogo>
  );
}

type PropsTuQuedada = { quedada: Quedada; onCancelada?: (q: Quedada) => void; onActualizar?: () => void; onSinSesion?: () => void };

function TuQuedada({ quedada: q, onCancelada, onActualizar, onSinSesion }: PropsTuQuedada) {
  const [cancelar, setCancelar] = useState(false);
  const cerrar = () => setCancelar(false);
  return (
    <section className="area-formulario area-quedada-ancha" aria-labelledby="titulo-tu-quedada">
      <h2 id="titulo-tu-quedada">{T.tuQuedada}</h2>
      {q.editable && (
        <div className="area-enlaces area-envio">
          <a className="button secondary" href={rutaEditar(q.id)}>
            <Pencil size={16} aria-hidden="true" /> {T.editar}
          </a>
          <button type="button" className="button secondary" onClick={() => setCancelar(true)}>
            <Ban size={16} aria-hidden="true" /> {T.cancelarQuedada}
          </button>
        </div>
      )}
      <h3>{T.listado}</h3>
      <p className="form-help">{T.listadoTexto}</p>
      <ListadoOperativo id={q.id} inscritos={q.inscritos} />
      <CancelarQuedada
        quedada={q}
        abierto={cancelar}
        onCerrar={cerrar}
        onCancelada={(nueva) => {
          cerrar();
          onCancelada?.(nueva);
        }}
        onActualizar={onActualizar}
        onSinSesion={onSinSesion}
      />
    </section>
  );
}

type PropsCuerpo = { resultado: Resultado<Quedada> | null; id: string; aviso?: string; onCambio?: (q: Quedada, aviso?: string) => void; onReintentar?: () => void; onActualizar?: () => void; onSinSesion?: () => void };

export function CuerpoFicha({ resultado, id, aviso = '', onCambio, onReintentar, onActualizar, onSinSesion }: PropsCuerpo) {
  const cancelada = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (aviso) cancelada.current?.focus();
  }, [aviso]);
  if (resultado === null) return <Estado tipo="carga" titulo={T.cargandoFicha} />;
  if (resultado.tipo === 'no_disponible') return <QuedadaNoExiste />;
  if (resultado.tipo !== 'ok') return <EstadoFallo resultado={resultado} destino={rutaQuedada(id)} onReintentar={onReintentar} />;
  const q = resultado.datos;
  return (
    <div className="area-quedada">
      {q.situacion === 'cancelada' && (
        <div ref={cancelada} tabIndex={-1} className="area-quedada-ancha area-quedada-cancelada">
          <Ban size={22} aria-hidden="true" />
          <div>
            <p>
              <strong>{T.quedadaCancelada}</strong>
            </p>
            {q.motivo_cancelacion && (
              <p className="area-texto-libre">
                {T.motivoCancelacion}: {q.motivo_cancelacion}
              </p>
            )}
          </div>
        </div>
      )}
      <LaSalida quedada={q} />
      <TuPlaza quedada={q} onPlaza={(plaza) => onCambio?.({ ...q, ...plaza })} onActualizar={onActualizar} onSinSesion={onSinSesion} />
      <ElRecorrido quedada={q} onSinSesion={onSinSesion} />
      {q.ve_inscritos && <NombresQuedada id={q.id} inscritos={q.inscritos} />}
      {q.organizo && <TuQuedada quedada={q} onCancelada={(nueva) => onCambio?.(nueva, T.quedadaCancelada)} onActualizar={onActualizar} onSinSesion={onSinSesion} />}
      <p className="area-quedada-ancha">
        <a className="text-link" href={RUTA_QUEDADAS}>
          {T.verTodas}
        </a>
      </p>
    </div>
  );
}

export default function FichaQuedada({ id }: { id: string }) {
  const [resultado, setResultado] = useState<Resultado<Quedada> | null>(null);
  const [aviso, setAviso] = useState('');
  const cargar = useCallback(() => {
    setResultado(null);
    let vigente = true;
    void pedirQuedada(id).then((r) => vigente && setResultado(r));
    return () => {
      vigente = false;
    };
  }, [id]);
  useEffect(cargar, [cargar]);
  // Sin pasar por la carga: lo que se acaba de explicar sigue a la vista.
  const actualizar = () => void pedirQuedada(id).then((r) => r.tipo !== 'red' && setResultado(r));
  return (
    <>
      <CabeceraArea titulo={resultado?.tipo === 'ok' ? resultado.datos.titulo : T.quedada} miga={T.quedadas} />
      <CuerpoArea>
        <CuerpoFicha
          resultado={resultado}
          id={id}
          aviso={aviso}
          onReintentar={cargar}
          onActualizar={actualizar}
          onSinSesion={() => setResultado({ tipo: 'sin_sesion', mensaje: '' })}
          onCambio={(q, texto = '') => {
            setResultado({ tipo: 'ok', datos: q });
            setAviso(texto);
          }}
        />
      </CuerpoArea>
    </>
  );
}
