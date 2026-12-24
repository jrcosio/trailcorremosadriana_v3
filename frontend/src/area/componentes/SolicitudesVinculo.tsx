/**
 * Solicitudes de vinculación del corredor (feature 019, US1 y US8; FR-010).
 *
 * Cada una con su estado en palabras, el siguiente paso y la conversación con la organización. Si
 * espera una respuesta, se contesta aquí mismo: si el envío falla, lo escrito se conserva.
 */
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { MENSAJE_RED, textoEspera, type Resultado } from '../lib/api';
import { fechaPeninsular } from '../lib/formato';
import { enviarRespuesta, ESTADOS_SOLICITUD, RUTA_VINCULAR, siguientePaso, TEXTOS_PASAPORTE, type Aclaracion, type Solicitud } from '../lib/pasaporte';
import { RUTA_MEMBRESIA } from '../lib/renovacion';
import { TEXTOS } from '../lib/textos';
import { AreaTexto } from './Campo';
import { useEnPausa } from './Modulo';
import { ErrorFormulario } from './Pagina';

const FALTA_RESPUESTA = 'Escribe tu respuesta.';

/** El aviso de un envío que no se ha guardado. `recargar`: la solicitud ya no es la que se ve. */
export type FalloRespuesta = { mensaje: string; recargar?: boolean };

export function falloDeRespuesta(r: Exclude<Resultado<unknown>, { tipo: 'ok' }>): FalloRespuesta {
  if (r.tipo === 'conflicto') return { mensaje: r.mensaje, recargar: true };
  if (r.tipo === 'limite') return { mensaje: `${r.mensaje} ${textoEspera(r.segundos)}` };
  if (r.tipo === 'no_disponible') return { mensaje: TEXTOS.noDisponible };
  return { mensaje: r.mensaje || MENSAJE_RED };
}

export function FormularioRespuesta({ solicitud, onEnviada, onRecargar, fallo: falloInicial = null }: { solicitud: Solicitud; onEnviada?: (s: Solicitud) => void; onRecargar?: () => void; fallo?: FalloRespuesta | null }) {
  const [respuesta, setRespuesta] = useState('');
  const [error, setError] = useState('');
  const [fallo, setFallo] = useState(falloInicial);
  const [enviando, setEnviando] = useState(false);
  const id = `respuesta-${solicitud.id}`;

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setFallo(null);
    const falta = respuesta.trim() ? '' : FALTA_RESPUESTA;
    setError(falta);
    if (falta) return document.getElementById(id)?.focus();
    setEnviando(true);
    const r = await enviarRespuesta(solicitud, respuesta);
    setEnviando(false);
    if (r.tipo === 'ok') return onEnviada?.(r.datos);
    setFallo(falloDeRespuesta(r));
  }

  return (
    <form className="area-respuesta" onSubmit={alEnviar} noValidate aria-busy={enviando || undefined}>
      <AreaTexto id={id} etiqueta={TEXTOS_PASAPORTE.tuRespuesta} rows={4} maxLength={1000} required value={respuesta} error={error} onChange={(e) => setRespuesta(e.target.value)} />
      <ErrorFormulario mensaje={fallo?.mensaje ?? ''} />
      <div className="area-enlaces">
        <button type="submit" className="button" disabled={enviando}>
          {enviando ? TEXTOS_PASAPORTE.enviando : TEXTOS_PASAPORTE.enviarRespuesta}
        </button>
        {fallo?.recargar && (
          <button type="button" className="button secondary" onClick={onRecargar}>
            {TEXTOS.recargar}
          </button>
        )}
      </div>
    </form>
  );
}

function Conversacion({ aclaraciones }: { aclaraciones: Aclaracion[] }) {
  return aclaraciones.map((a) => (
    <div className="area-conversacion" key={a.pedida_en}>
      <p>
        <strong>{TEXTOS_PASAPORTE.preguntaDe}</strong> · {fechaPeninsular(a.pedida_en)}
      </p>
      <p className="area-texto-libre">{a.pregunta}</p>
      {a.respuesta !== null && (
        <>
          <p>
            <strong>{TEXTOS_PASAPORTE.tuRespuesta}</strong> · {fechaPeninsular(a.respondida_en)}
          </p>
          <p className="area-texto-libre">{a.respuesta}</p>
        </>
      )}
    </div>
  ));
}

type PropsTarjeta = { solicitud: Solicitud; puedeSolicitar: boolean; respondida?: boolean; onEnviada?: (s: Solicitud) => void; onRecargar?: () => void };

function Tarjeta({ solicitud: s, puedeSolicitar, respondida = false, onEnviada, onRecargar }: PropsTarjeta) {
  const titulo = useRef<HTMLHeadingElement>(null);
  const enPausa = useEnPausa('pasaporte');
  // El formulario desaparece al responder: el foco va al título de su solicitud.
  useEffect(() => {
    if (respondida) titulo.current?.focus();
  }, [respondida]);
  const espera = s.estado === 'requiere_informacion';
  return (
    <li className={`area-solicitud${espera ? ' area-solicitud-espera' : ''}`}>
      <h3 ref={titulo} tabIndex={-1}>
        {s.prueba} · {s.anio}
      </h3>
      <p className="area-solicitud-estado">
        <span className="area-etiqueta-estado">{ESTADOS_SOLICITUD[s.estado]}</span>
      </p>
      <dl>
        <dt>{TEXTOS_PASAPORTE.siguientePaso}</dt>
        <dd>{siguientePaso(s)}</dd>
        {s.motivo && (
          <>
            <dt>{TEXTOS_PASAPORTE.motivo}</dt>
            <dd className="area-texto-libre">{s.motivo}</dd>
          </>
        )}
        <dt>{TEXTOS_PASAPORTE.dorsal}</dt>
        <dd>{s.dorsal}</dd>
        <dt>{TEXTOS_PASAPORTE.enviadaEl}</dt>
        <dd>{fechaPeninsular(s.creado_en)}</dd>
        {s.comentario && (
          <>
            <dt>{TEXTOS_PASAPORTE.loQueContaste}</dt>
            <dd className="area-texto-libre">{s.comentario}</dd>
          </>
        )}
      </dl>
      <Conversacion aclaraciones={s.aclaraciones} />
      {respondida && (
        <p className="success-message" role="status">
          {TEXTOS_PASAPORTE.respuestaEnviada}
        </p>
      )}
      {espera &&
        !enPausa &&
        (puedeSolicitar ? (
          <FormularioRespuesta solicitud={s} onEnviada={onEnviada} onRecargar={onRecargar} />
        ) : (
          <p>
            {TEXTOS_PASAPORTE.responderSocios}{' '}
            <a className="text-link" href={RUTA_MEMBRESIA}>
              {TEXTOS.irAMiMembresiaEnlace}
            </a>
          </p>
        ))}
      {s.estado === 'rechazada' && puedeSolicitar && !enPausa && (
        <p className="area-enlaces">
          <a className="text-link" href={RUTA_VINCULAR} aria-label={`${TEXTOS_PASAPORTE.volverAPedirla}: ${s.prueba}, ${s.anio}`}>
            {TEXTOS_PASAPORTE.volverAPedirla}
          </a>
        </p>
      )}
    </li>
  );
}

export default function SolicitudesVinculo({ solicitudes, puedeSolicitar, onActualizada, onRecargar }: { solicitudes: Solicitud[]; puedeSolicitar: boolean; onActualizada?: (s: Solicitud) => void; onRecargar?: () => void }) {
  const [respondida, setRespondida] = useState<number | null>(null);
  if (!solicitudes.length) return null;
  return (
    <section className="area-formulario area-solicitudes" id="solicitudes" aria-labelledby="titulo-solicitudes">
      <h2 id="titulo-solicitudes">{TEXTOS_PASAPORTE.solicitudes}</h2>
      <ul>
        {solicitudes.map((s) => (
          <Tarjeta
            key={s.id}
            solicitud={s}
            puedeSolicitar={puedeSolicitar}
            respondida={respondida === s.id}
            onRecargar={onRecargar}
            onEnviada={(nueva) => {
              setRespondida(nueva.id);
              onActualizada?.(nueva);
            }}
          />
        ))}
      </ul>
    </section>
  );
}
