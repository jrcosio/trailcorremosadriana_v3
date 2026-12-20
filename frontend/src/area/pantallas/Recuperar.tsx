/**
 * Recuperar la contraseña (feature 013, US4, FR-016–FR-018, R8). Dos pasos:
 * 1. Sin token: pide el correo y responde siempre lo mismo, exista o no la cuenta.
 * 2. Con `?token=`: lo retira de la barra de direcciones, pide la contraseña nueva dos veces
 *    (avisa si no coinciden antes de enviar) y explica el enlace usado o caducado con «Pedir otro
 *    enlace». Al cambiarla se cierran todas las sesiones de la cuenta, también la de este navegador.
 */
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { CircleCheck } from 'lucide-react';
import Campo from '../componentes/Campo';
import CampoPassword from '../componentes/CampoPassword';
import Estado from '../componentes/Estado';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import { enviar, MENSAJE_RED, textoEspera, type Resultado } from '../lib/api';
import { almacenLocal, guardarPista } from '../lib/sesion';
import { TEXTOS } from '../lib/textos';
import { useTokenDeLaUrl } from '../lib/token';
import { validarConfirmacion, validarCorreo, validarPassword } from '../lib/validacion';

const RUTA = '/area-penasagra/recuperar';

function enfocar(id: string) {
  requestAnimationFrame(() => document.getElementById(id)?.focus());
}

/** Mensaje de un error que no es de un campo (límite, red, área apagada). */
function mensajeGeneral(r: Exclude<Resultado<unknown>, { tipo: 'ok' }>): string {
  if (r.tipo === 'limite') return `${r.mensaje} ${textoEspera(r.segundos)}`;
  if (r.tipo === 'no_disponible') return TEXTOS.noDisponible;
  return 'mensaje' in r ? r.mensaje : MENSAJE_RED;
}

/** Los dos pasos, como en la lámina 01; el actual se anuncia con `aria-current`. */
export function Pasos({ paso }: { paso: 1 | 2 }) {
  return (
    <ol className="area-pasos" aria-label="Pasos">
      {[TEXTOS.pasoEnlace, TEXTOS.pasoNueva].map((texto, i) => (
        <li key={texto} aria-current={paso === i + 1 ? 'step' : undefined}>
          {`${i + 1}. ${texto}`}
        </li>
      ))}
    </ol>
  );
}

/** Paso 1: pedir el enlace. `hecho` muestra la respuesta uniforme (se usa en las pruebas). */
export function PedirEnlace({ hecho: inicial = '' }: { hecho?: string }) {
  const [correo, setCorreo] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [general, setGeneral] = useState('');
  const [hecho, setHecho] = useState(inicial);
  const [enviando, setEnviando] = useState(false);
  const id = 'recuperar-correo';

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setGeneral('');
    const local = validarCorreo(correo);
    setError(local);
    if (local) return enfocar(id);
    setEnviando(true);
    const r = await enviar<{ mensaje: string }>('/api/area/password/solicitar', 'POST', { correo });
    setEnviando(false);
    if (r.tipo === 'ok') return setHecho(r.datos.mensaje);
    if (r.tipo === 'error' && /«correo»/.test(r.mensaje)) {
      setError(r.mensaje);
      return enfocar(id);
    }
    setGeneral(mensajeGeneral(r));
  }

  if (hecho)
    return (
      <div className="area-formulario area-enviado" role="status">
        <CircleCheck className="area-icono" aria-hidden="true" />
        <h2>{TEXTOS.revisaCorreo}</h2>
        <p>{hecho}</p>
        <p>{TEXTOS.recuperarNota}</p>
        <div className="area-enlaces">
          <a className="button" href="/area-penasagra/acceso">
            {TEXTOS.acceder}
          </a>
        </div>
      </div>
    );
  return (
    <form className="area-formulario" onSubmit={alEnviar} noValidate aria-busy={enviando || undefined}>
      <Pasos paso={1} />
      <h2>{TEXTOS.pasoEnlace}</h2>
      <p className="area-aviso">{TEXTOS.recuperarIntro}</p>
      <Campo id={id} etiqueta="Correo" type="email" autoComplete="email" inputMode="email" maxLength={254} required value={correo} error={error} onChange={(e) => setCorreo(e.target.value)} />
      <ErrorFormulario mensaje={general} />
      <button type="submit" className="button" disabled={enviando}>
        {enviando ? TEXTOS.enviandoEnlace : TEXTOS.enviarEnlace}
      </button>
      <p className="area-enlaces">
        <a className="text-link" href="/area-penasagra/acceso">
          {TEXTOS.volverAEntrar}
        </a>
      </p>
    </form>
  );
}

export function ContrasenaCambiada() {
  const titulo = useRef<HTMLHeadingElement>(null);
  // El formulario desaparece: el foco pasa al resultado para no perderse.
  useEffect(() => titulo.current?.focus(), []);
  return (
    <div className="area-formulario area-enviado" role="status">
      <CircleCheck className="area-icono" aria-hidden="true" />
      <h2 ref={titulo} tabIndex={-1}>
        {TEXTOS.passwordCambiada}
      </h2>
      <p>{TEXTOS.passwordCambiadaTexto}</p>
      <a className="button" href="/area-penasagra/acceso">
        {TEXTOS.acceder}
      </a>
    </div>
  );
}

/** Enlace usado, caducado o no válido: lo explica y ofrece pedir otro. */
export function EnlaceNoSirve({ mensaje }: { mensaje: string }) {
  return (
    <Estado tipo="error" titulo={TEXTOS.enlaceNoSirve} mensaje={mensaje}>
      <a className="button" href={RUTA}>
        {TEXTOS.pedirOtro}
      </a>
    </Estado>
  );
}

type Fase = { tipo: 'formulario' } | { tipo: 'hecho' } | { tipo: 'enlace'; mensaje: string };

/** Paso 2: la contraseña nueva con el token del enlace (ya fuera de la URL). */
export function ElegirContrasena({ token }: { token: string }) {
  const [password, setPassword] = useState('');
  const [confirmacion, setConfirmacion] = useState('');
  const [errores, setErrores] = useState<{ password?: string; confirmacion?: string }>({});
  const [general, setGeneral] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [fase, setFase] = useState<Fase>({ tipo: 'formulario' });

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setGeneral('');
    // El servidor comprueba además que no sea igual al correo de la cuenta (P20).
    const locales = { password: validarPassword(password, '') ?? undefined, confirmacion: validarConfirmacion(password, confirmacion) ?? undefined };
    setErrores(locales);
    if (locales.password) return enfocar('recuperar-password');
    if (locales.confirmacion) return enfocar('recuperar-confirmacion');
    setEnviando(true);
    const r = await enviar<{ ok: boolean }>('/api/area/password/restablecer', 'POST', { token, password });
    setEnviando(false);
    if (r.tipo === 'ok') {
      // Las sesiones de la cuenta se han cerrado, también la de este navegador si la había.
      guardarPista(almacenLocal(), { activa: true, autenticada: false });
      return setFase({ tipo: 'hecho' });
    }
    if (r.tipo === 'error' && /contraseña/i.test(r.mensaje)) {
      setErrores({ password: r.mensaje });
      return enfocar('recuperar-password');
    }
    if (r.tipo === 'error') return setFase({ tipo: 'enlace', mensaje: r.mensaje });
    setGeneral(mensajeGeneral(r));
  }

  if (fase.tipo === 'hecho') return <ContrasenaCambiada />;
  if (fase.tipo === 'enlace') return <EnlaceNoSirve mensaje={fase.mensaje} />;
  return (
    <form className="area-formulario" onSubmit={alEnviar} noValidate aria-busy={enviando || undefined}>
      <Pasos paso={2} />
      <h2>{TEXTOS.eligeNueva}</h2>
      <CampoPassword id="recuperar-password" etiqueta={TEXTOS.nuevaPassword} autoComplete="new-password" maxLength={128} required ayuda={TEXTOS.ayudaPassword} value={password} error={errores.password} onChange={(e) => setPassword(e.target.value)} />
      <CampoPassword id="recuperar-confirmacion" etiqueta={TEXTOS.repitePassword} autoComplete="new-password" maxLength={128} required value={confirmacion} error={errores.confirmacion} onChange={(e) => setConfirmacion(e.target.value)} />
      <p className="form-help">{TEXTOS.cerraranSesiones}</p>
      <ErrorFormulario mensaje={general} />
      <button type="submit" className="button" disabled={enviando}>
        {enviando ? TEXTOS.guardando : TEXTOS.guardarPassword}
      </button>
    </form>
  );
}

export default function Recuperar() {
  const token = useTokenDeLaUrl();
  return (
    <>
      <CabeceraArea titulo={TEXTOS.recuperar} descripcion={TEXTOS.recuperarTexto} miga="Recuperar" />
      <CuerpoArea estrecho>{token ? <ElegirContrasena token={token} /> : <PedirEnlace />}</CuerpoArea>
    </>
  );
}
