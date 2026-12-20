/**
 * Reenviar el enlace de verificación (feature 013, US2, R6). Con sesión, para la cuenta de la
 * sesión; sin ella, pide el correo. La respuesta es la misma exista o no la cuenta.
 */
import { useState, type FormEvent } from 'react';
import Campo from './Campo';
import { ErrorFormulario } from './Pagina';
import { enviar, MENSAJE_RED, textoEspera } from '../lib/api';
import { TEXTOS } from '../lib/textos';
import { validarCorreo } from '../lib/validacion';

const ID = 'reenvio-correo';

/** `sinTitulo`: dentro de otro bloque con su propio título (el aviso de verificación del inicio). */
export default function Reenvio({ conSesion, sinTitulo = false }: { conSesion: boolean; sinTitulo?: boolean }) {
  const [correo, setCorreo] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [general, setGeneral] = useState('');
  const [hecho, setHecho] = useState('');
  const [enviando, setEnviando] = useState(false);

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setGeneral('');
    setHecho('');
    const local = conSesion ? null : validarCorreo(correo);
    setError(local);
    if (local) return document.getElementById(ID)?.focus();
    setEnviando(true);
    const r = await enviar<{ mensaje: string }>('/api/area/correo/reenviar', 'POST', conSesion ? {} : { correo });
    setEnviando(false);
    if (r.tipo === 'ok') return setHecho(r.datos.mensaje);
    if (r.tipo === 'error' && !conSesion && /«correo»/.test(r.mensaje)) {
      setError(r.mensaje);
      return document.getElementById(ID)?.focus();
    }
    if (r.tipo === 'limite') return setGeneral(`${r.mensaje} ${textoEspera(r.segundos)}`);
    if (r.tipo === 'no_disponible') return setGeneral(TEXTOS.noDisponible);
    setGeneral('mensaje' in r ? r.mensaje : MENSAJE_RED);
  }

  return (
    <form className={sinTitulo ? 'area-reenvio' : 'area-formulario area-reenvio'} onSubmit={alEnviar} noValidate aria-busy={enviando || undefined}>
      {!sinTitulo && <h2>{TEXTOS.pideOtroEnlace}</h2>}
      {!conSesion && (
        <>
          <p>{TEXTOS.pideOtroEnlaceTexto}</p>
          <Campo id={ID} etiqueta="Correo" type="email" autoComplete="email" inputMode="email" maxLength={254} value={correo} error={error} onChange={(e) => setCorreo(e.target.value)} />
        </>
      )}
      {hecho && (
        <p className="success-message" role="status">
          {hecho}
        </p>
      )}
      <ErrorFormulario mensaje={general} />
      <button type="submit" className="button secondary" disabled={enviando}>
        {enviando ? TEXTOS.enviandoEnlace : TEXTOS.reenviar}
      </button>
    </form>
  );
}
