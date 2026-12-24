/**
 * Crear una cuenta gratuita (feature 013, US1, FR-001–FR-006). Valida con las mismas reglas que
 * el servidor, muestra cada error junto a su campo y lleva el foco al primero. La respuesta es
 * siempre «Revisa tu correo», exista o no la cuenta: la pantalla no revela nada (FR-004).
 *
 * Feature 025 (FR-023): con las cuentas nuevas cerradas lo dice, sin pedir ningún dato.
 */
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { MailCheck } from 'lucide-react';
import Campo, { Casilla } from '../componentes/Campo';
import CampoPassword from '../componentes/CampoPassword';
import Estado from '../componentes/Estado';
import { useModulos } from '../componentes/Modulo';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import { enviar, MENSAJE_RED, textoEspera } from '../lib/api';
import { TEXTOS } from '../lib/textos';
import { TEXTOS_MODULOS } from '../lib/textosModulos';
import { CAMPOS_REGISTRO, campoDelMensaje, primerCampoConError, validarRegistro, type CampoRegistro, type DatosRegistro } from '../lib/validacion';

const ID = 'registro';
const CLAVES: Record<CampoRegistro, RegExp> = {
  nombre: /«nombre»/,
  apellidos: /«apellidos»/,
  correo: /«correo»/,
  password: /contraseña/i,
  acepta: /condiciones/,
};

function enfocar(campo: CampoRegistro | null) {
  if (campo) requestAnimationFrame(() => document.getElementById(`${ID}-${campo}`)?.focus());
}

/** Resultado del alta: el mismo exista o no la cuenta. */
export function RegistroEnviado() {
  const titulo = useRef<HTMLHeadingElement>(null);
  useEffect(() => titulo.current?.focus(), []);
  return (
    <div className="area-formulario area-enviado" role="status">
      <MailCheck className="area-icono" aria-hidden="true" />
      <h2 ref={titulo} tabIndex={-1}>
        {TEXTOS.revisaCorreo}
      </h2>
      <p>{TEXTOS.revisaCorreoTexto}</p>
      <div className="area-enlaces">
        <a className="button" href="/area-penasagra/acceso">
          {TEXTOS.acceder}
        </a>
        <a className="text-link" href="/area-penasagra/verificacion">
          {TEXTOS.noTeLlega}
        </a>
      </div>
    </div>
  );
}

/** Con las cuentas nuevas cerradas; entrar sigue funcionando. */
function RegistroCerrado() {
  return (
    <Estado tipo="vacio" titulo={TEXTOS_MODULOS.registroCerrado} mensaje={TEXTOS_MODULOS.registroCerradoTexto}>
      <a className="button" href="/area-penasagra/acceso">
        {TEXTOS.acceder}
      </a>
    </Estado>
  );
}

export default function Registro({ condicionesPendientes }: { condicionesPendientes: boolean }) {
  const [datos, setDatos] = useState<DatosRegistro>({ nombre: '', apellidos: '', correo: '', password: '', acepta: false });
  const [errores, setErrores] = useState<Partial<Record<CampoRegistro, string>>>({});
  const [general, setGeneral] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [enviado, setEnviado] = useState(false);
  const cerrado = useModulos().registro === 'cerrado';

  const texto = (campo: Exclude<CampoRegistro, 'acepta'>) => ({
    id: `${ID}-${campo}`,
    value: datos[campo],
    error: errores[campo],
    onChange: (e: { target: { value: string } }) => setDatos({ ...datos, [campo]: e.target.value }),
  });

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setGeneral('');
    const locales = validarRegistro(datos);
    setErrores(locales);
    if (Object.keys(locales).length) return enfocar(primerCampoConError(CAMPOS_REGISTRO, locales));
    setEnviando(true);
    const r = await enviar('/api/area/cuentas', 'POST', {
      nombre: datos.nombre,
      apellidos: datos.apellidos,
      correo: datos.correo,
      password: datos.password,
      acepta_condiciones: datos.acepta,
    });
    setEnviando(false);
    if (r.tipo === 'ok') return setEnviado(true);
    if (r.tipo === 'error') {
      const campo = campoDelMensaje(r.mensaje, CLAVES);
      if (campo) {
        setErrores({ [campo]: r.mensaje });
        return enfocar(campo);
      }
      return setGeneral(r.mensaje);
    }
    if (r.tipo === 'limite') return setGeneral(`${r.mensaje} ${textoEspera(r.segundos)}`);
    if (r.tipo === 'no_disponible') return setGeneral(TEXTOS.noDisponible);
    setGeneral('mensaje' in r ? r.mensaje : MENSAJE_RED);
  }

  return (
    <>
      <CabeceraArea titulo={TEXTOS.crearCuenta} descripcion={cerrado ? undefined : TEXTOS.presentacionCuenta} miga={TEXTOS.crearCuenta} />
      <CuerpoArea estrecho>
        {enviado ? (
          <RegistroEnviado />
        ) : cerrado ? (
          <RegistroCerrado />
        ) : (
          <form className="area-formulario" onSubmit={alEnviar} noValidate aria-busy={enviando || undefined}>
            <h2>{TEXTOS.tusDatos}</h2>
            <Campo etiqueta="Nombre" autoComplete="given-name" maxLength={80} required {...texto('nombre')} />
            <Campo etiqueta="Apellidos" autoComplete="family-name" maxLength={120} required {...texto('apellidos')} />
            <Campo etiqueta="Correo" type="email" autoComplete="email" inputMode="email" maxLength={254} required {...texto('correo')} />
            <CampoPassword etiqueta="Contraseña" autoComplete="new-password" maxLength={128} required ayuda={TEXTOS.ayudaPassword} {...texto('password')} />
            <Casilla
              id={`${ID}-acepta`}
              etiqueta={TEXTOS.aceptoCondiciones}
              checked={datos.acepta}
              error={errores.acepta}
              ayuda={condicionesPendientes ? TEXTOS.condicionesPendientes : undefined}
              onChange={(e) => setDatos({ ...datos, acepta: e.target.checked })}
            />
            <ErrorFormulario mensaje={general} />
            <button type="submit" className="button" disabled={enviando}>
              {enviando ? TEXTOS.creandoCuenta : TEXTOS.crearCuenta}
            </button>
            <p className="area-enlaces">
              <span>{TEXTOS.yaTienesCuenta}</span>
              <a className="text-link" href="/area-penasagra/acceso">
                {TEXTOS.acceder}
              </a>
            </p>
          </form>
        )}
      </CuerpoArea>
    </>
  );
}
