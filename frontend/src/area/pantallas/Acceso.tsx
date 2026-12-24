/**
 * Entrar en el área (feature 013, US3, FR-009–FR-015). Un único mensaje ante cualquier error de
 * credenciales; la cuenta suspendida recibe el suyo (403) y el límite dice cuánto esperar. Al
 * entrar se vuelve al destino de `?destino=` solo si es una página del área (`destinoSeguro`).
 */
import { useState, type FormEvent } from 'react';
import { CircleCheck } from 'lucide-react';
import Campo from '../componentes/Campo';
import CampoPassword from '../componentes/CampoPassword';
import { useModulos } from '../componentes/Modulo';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import { enviar, MENSAJE_RED, textoEspera } from '../lib/api';
import { INICIO_AREA } from '../lib/destino';
import { almacenLocal, guardarPista, type CuentaResumen, type EstadoSesion } from '../lib/sesion';
import { TEXTOS } from '../lib/textos';
import { validarCorreo } from '../lib/validacion';

const ID = 'acceso';

function enfocar(campo: 'correo' | 'password') {
  requestAnimationFrame(() => document.getElementById(`${ID}-${campo}`)?.focus());
}

/** Con la sesión ya abierta: no se vuelve a pedir la contraseña, se ofrece seguir al destino. */
export function YaHasEntrado({ destino }: { destino: string }) {
  return (
    <div className="area-formulario area-enviado" role="status">
      <CircleCheck className="area-icono" aria-hidden="true" />
      <h2>{TEXTOS.yaHasEntrado}</h2>
      <p>{TEXTOS.yaHasEntradoTexto}</p>
      <a className="button" href={destino}>
        {destino === INICIO_AREA ? TEXTOS.irAMiArea : TEXTOS.continuar}
      </a>
    </div>
  );
}

export default function Acceso({ destino, sesion }: { destino: string; sesion: Pick<EstadoSesion, 'autenticada'> }) {
  const [correo, setCorreo] = useState('');
  const [password, setPassword] = useState('');
  const [errores, setErrores] = useState<{ correo?: string; password?: string }>({});
  const [general, setGeneral] = useState('');
  const [enviando, setEnviando] = useState(false);
  const { registro } = useModulos();

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setGeneral('');
    const locales = { correo: validarCorreo(correo) ?? undefined, password: password ? undefined : TEXTOS.escribePassword };
    setErrores(locales);
    if (locales.correo) return enfocar('correo');
    if (locales.password) return enfocar('password');
    setEnviando(true);
    const r = await enviar<{ cuenta: CuentaResumen }>('/api/area/sesion', 'POST', { correo, password });
    if (r.tipo === 'ok') {
      guardarPista(almacenLocal(), { activa: true, autenticada: true });
      // Recarga completa: la cabecera y el área leen la sesión nueva (la web navega con `<a>`).
      window.location.assign(destino);
      return;
    }
    setEnviando(false);
    // Tras un error se borra la contraseña y se vuelve a ella: el correo suele estar bien.
    setPassword('');
    if (r.tipo === 'limite') setGeneral(`${r.mensaje} ${textoEspera(r.segundos)}`);
    else if (r.tipo === 'no_disponible') setGeneral(TEXTOS.noDisponible);
    else setGeneral('mensaje' in r ? r.mensaje : MENSAJE_RED);
    enfocar('password');
  }

  return (
    <>
      <CabeceraArea titulo={TEXTOS.acceder} descripcion={TEXTOS.accederTexto} miga={TEXTOS.acceder} />
      <CuerpoArea estrecho>
        {sesion.autenticada ? (
          <YaHasEntrado destino={destino} />
        ) : (
          <form className="area-formulario" onSubmit={alEnviar} noValidate aria-busy={enviando || undefined}>
            <h2>{TEXTOS.acceder}</h2>
            {destino !== INICIO_AREA && <p className="form-help area-aviso">{TEXTOS.volveras}</p>}
            <Campo id={`${ID}-correo`} etiqueta="Correo" type="email" autoComplete="email" inputMode="email" maxLength={254} required value={correo} error={errores.correo} onChange={(e) => setCorreo(e.target.value)} />
            <CampoPassword id={`${ID}-password`} etiqueta="Contraseña" autoComplete="current-password" maxLength={128} required value={password} error={errores.password} onChange={(e) => setPassword(e.target.value)} />
            <ErrorFormulario mensaje={general} />
            <button type="submit" className="button" disabled={enviando}>
              {enviando ? TEXTOS.entrando : TEXTOS.acceder}
            </button>
            <p className="area-enlaces">
              <a className="text-link" href="/area-penasagra/recuperar">
                {TEXTOS.olvidaste}
              </a>
            </p>
            {registro === 'abierto' && (
              <p className="area-enlaces area-separado">
                <span>{TEXTOS.aunNoTienesCuenta}</span>
                <a className="text-link" href="/area-penasagra/registro">
                  {TEXTOS.crearCuenta}
                </a>
              </p>
            )}
          </form>
        )}
      </CuerpoArea>
    </>
  );
}
