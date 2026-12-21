/**
 * Activar una cuenta creada desde el panel (feature 014, US10, decisión P22, FR-043, research
 * R12). Con `?token=`, lo retira de la barra de direcciones; la persona elige su contraseña (P20)
 * y acepta las condiciones. Al activarla se abre la sesión y pasa al inicio del área, donde ve su
 * carnet si ya es socia. Un enlace usado, caducado o no válido se explica y ofrece pedir otro: la
 * recuperación de la contraseña reenvía la invitación mientras esté pendiente (FR-044).
 */
import { useState, type FormEvent } from 'react';
import { Casilla } from '../componentes/Campo';
import CampoPassword from '../componentes/CampoPassword';
import Estado from '../componentes/Estado';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import { enviar, MENSAJE_RED, textoEspera } from '../lib/api';
import { INICIO_AREA } from '../lib/destino';
import { almacenLocal, guardarPista, type CuentaResumen } from '../lib/sesion';
import { TEXTOS } from '../lib/textos';
import { useTokenDeLaUrl } from '../lib/token';
import { DEBES_ACEPTAR, validarPassword } from '../lib/validacion';

const ID = 'invitacion';

function enfocar(campo: 'password' | 'acepta') {
  requestAnimationFrame(() => document.getElementById(`${ID}-${campo}`)?.focus());
}

/** El enlace ya no sirve (usado, caducado o no válido) o falta: cómo pedir otro o entrar. */
export function InvitacionNoSirve({ mensaje }: { mensaje?: string }) {
  return (
    <Estado tipo={mensaje ? 'error' : 'vacio'} titulo={mensaje ? TEXTOS.enlaceNoSirve : TEXTOS.abreElEnlace} mensaje={mensaje ?? TEXTOS.abreElEnlaceTexto}>
      <p>{TEXTOS.pedirOtraInvitacion}</p>
      <div className="area-enlaces">
        <a className="button" href="/area-penasagra/recuperar">
          {TEXTOS.pedirOtro}
        </a>
        <a className="text-link" href="/area-penasagra/acceso">
          {TEXTOS.acceder}
        </a>
      </div>
    </Estado>
  );
}

type Errores = { password?: string; acepta?: string };

/** Formulario de activación, sin efectos: `errores` y `general` permiten probar su marcado. */
export function FormularioInvitacion({ token, condicionesPendientes, errores: iniciales = {}, general: generalInicial = '' }: { token: string; condicionesPendientes: boolean; errores?: Errores; general?: string }) {
  const [password, setPassword] = useState('');
  const [acepta, setAcepta] = useState(false);
  const [errores, setErrores] = useState<Errores>(iniciales);
  const [general, setGeneral] = useState(generalInicial);
  const [enviando, setEnviando] = useState(false);
  const [enlace, setEnlace] = useState<string | null>(null);

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setGeneral('');
    // El servidor comprueba además que no sea igual al correo de la cuenta (P20).
    const locales: Errores = { password: validarPassword(password, '') ?? undefined, acepta: acepta ? undefined : DEBES_ACEPTAR };
    setErrores(locales);
    if (locales.password) return enfocar('password');
    if (locales.acepta) return enfocar('acepta');
    setEnviando(true);
    const r = await enviar<{ cuenta: CuentaResumen }>('/api/area/invitacion/aceptar', 'POST', { token, password, acepta_condiciones: acepta });
    if (r.tipo === 'ok') {
      guardarPista(almacenLocal(), { activa: true, autenticada: true });
      // Recarga completa: la cabecera y el inicio leen la sesión nueva (la web navega con `<a>`).
      window.location.assign(INICIO_AREA);
      return;
    }
    setEnviando(false);
    if (r.tipo === 'error' && /contraseña/i.test(r.mensaje)) {
      setErrores({ password: r.mensaje });
      return enfocar('password');
    }
    if (r.tipo === 'error' && /condiciones/.test(r.mensaje)) {
      setErrores({ acepta: r.mensaje });
      return enfocar('acepta');
    }
    if (r.tipo === 'error') return setEnlace(r.mensaje);
    // Límite, área apagada o red: el formulario sigue ahí y el botón vuelve a intentarlo.
    if (r.tipo === 'limite') return setGeneral(`${r.mensaje} ${textoEspera(r.segundos)}`);
    if (r.tipo === 'no_disponible') return setGeneral(TEXTOS.noDisponible);
    setGeneral('mensaje' in r ? r.mensaje : MENSAJE_RED);
  }

  if (enlace) return <InvitacionNoSirve mensaje={enlace} />;
  return (
    <form className="area-formulario" onSubmit={alEnviar} noValidate aria-busy={enviando || undefined}>
      <h2>{TEXTOS.eligeTuPassword}</h2>
      <CampoPassword id={`${ID}-password`} etiqueta="Contraseña" autoComplete="new-password" maxLength={128} required ayuda={TEXTOS.ayudaPassword} value={password} error={errores.password} onChange={(e) => setPassword(e.target.value)} />
      <Casilla
        id={`${ID}-acepta`}
        etiqueta={TEXTOS.aceptoCondiciones}
        checked={acepta}
        error={errores.acepta}
        ayuda={condicionesPendientes ? TEXTOS.condicionesPendientes : undefined}
        onChange={(e) => setAcepta(e.target.checked)}
      />
      <ErrorFormulario mensaje={general} />
      <button type="submit" className="button" disabled={enviando}>
        {enviando ? TEXTOS.activando : TEXTOS.activarCuenta}
      </button>
    </form>
  );
}

/** Marcado de la pantalla según haya token o no (se prueba con `renderToStaticMarkup`). */
export function PantallaInvitacion({ token, condicionesPendientes }: { token: string | null; condicionesPendientes: boolean }) {
  return (
    <>
      <CabeceraArea titulo={TEXTOS.activaTuCuenta} descripcion={TEXTOS.activaTuCuentaTexto} miga={TEXTOS.invitacion} />
      <CuerpoArea estrecho>{token ? <FormularioInvitacion token={token} condicionesPendientes={condicionesPendientes} /> : <InvitacionNoSirve />}</CuerpoArea>
    </>
  );
}

export default function Invitacion({ condicionesPendientes }: { condicionesPendientes: boolean }) {
  const token = useTokenDeLaUrl();
  return <PantallaInvitacion token={token} condicionesPendientes={condicionesPendientes} />;
}
