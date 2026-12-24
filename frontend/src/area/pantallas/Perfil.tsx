/**
 * Mi perfil (feature 013, lámina 02).
 *
 * - «Tus datos» (US5, FR-019 y FR-020): nombre, apellidos, teléfono, tallas y las dos casillas de
 *   preferencias, que parten desactivadas. El guardado lleva la `version` leída: si otra pestaña
 *   guardó antes, el servidor responde 409 y la pantalla ofrece «Recargar» sin sobrescribir nada.
 *   Una cuenta sin verificar ve que debe confirmar el correo para editar (US5, escenario 6).
 * - «Correo» (US6, FR-021–FR-023): pide la dirección nueva y la contraseña; el correo no cambia
 *   hasta abrir el enlace. Está también sin verificar: es el destino de «Usar otro correo».
 * - «Contraseña» (US6, FR-024): pide la actual y cierra las demás sesiones; solo verificada.
 * - «Una copia de tus datos» (025, FR-028): el archivo con todo lo que se guarda; también sin verificar.
 * - «Darse de baja» (US9, decisión P21, FR-025): diálogo con la contraseña y un motivo opcional;
 *   también sin verificar. Tras la baja la sesión ya no existe y se vuelve a la web. Con una
 *   renovación automática, explica antes la diferencia con desactivarla (016, FR-039).
 */
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import BotonArchivo from '../componentes/BotonArchivo';
import Campo, { Ayuda, Casilla, descritoPor, Selector } from '../componentes/Campo';
import CampoPassword from '../componentes/CampoPassword';
import Dialogo from '../componentes/Dialogo';
import Estado from '../componentes/Estado';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import Reenvio from '../componentes/Reenvio';
import { enviar, pedir, MENSAJE_RED, textoEspera, type Resultado } from '../lib/api';
import type { CuentaYo } from '../lib/cuenta';
import { pedirDatos } from '../lib/quedadas';
import { RUTA_MEMBRESIA, TEXTOS_RENOVACION, type Renovacion } from '../lib/renovacion';
import { almacenLocal, guardarPista } from '../lib/sesion';
import { TEXTOS } from '../lib/textos';
import { TALLAS, validarConfirmacion, validarCorreo, validarPassword, validarTelefono, validarTexto } from '../lib/validacion';

export const RUTA_PERFIL = '/area-penasagra/perfil';

type Datos = {
  nombre: string;
  apellidos: string;
  telefono: string;
  talla_camiseta: string;
  talla_sudadera: string;
  acepta_comunicaciones: boolean;
  visible_en_listados: boolean;
};
type CampoDatos = 'nombre' | 'apellidos' | 'telefono' | 'talla_camiseta' | 'talla_sudadera';

/** Orden de los campos (foco en el primer error) y el nombre con que los citan los mensajes. */
const CAMPOS: readonly [CampoDatos, RegExp][] = [
  ['nombre', /«nombre»/],
  ['apellidos', /«apellidos»/],
  ['telefono', /«teléfono»/],
  ['talla_camiseta', /«talla de camiseta»/],
  ['talla_sudadera', /«talla de sudadera»/],
];

export type Aviso = { tipo: 'guardado' } | { tipo: 'conflicto'; mensaje: string } | { tipo: 'caducada' } | { tipo: 'general'; mensaje: string };

function datosDe(yo: CuentaYo): Datos {
  const p = yo.perfil;
  return {
    nombre: p.nombre,
    apellidos: p.apellidos,
    telefono: p.telefono,
    talla_camiseta: p.talla_camiseta ?? '',
    talla_sudadera: p.talla_sudadera ?? '',
    acepta_comunicaciones: p.acepta_comunicaciones,
    visible_en_listados: p.visible_en_listados,
  };
}

function enfocar(campo: CampoDatos) {
  requestAnimationFrame(() => document.getElementById(`perfil-${campo}`)?.focus());
}

function Tallas() {
  return (
    <>
      <option value="">{TEXTOS.sinTalla}</option>
      {TALLAS.map((t) => (
        <option key={t} value={t}>
          {t}
        </option>
      ))}
    </>
  );
}

/** «Tus datos». `aviso` fija el aviso inicial (se usa en las pruebas de marcado). */
export function FormularioDatos({ yo, onGuardado, onRecargar, aviso: avisoInicial = null }: { yo: CuentaYo; onGuardado?: (yo: CuentaYo) => void; onRecargar?: () => void; aviso?: Aviso | null }) {
  const [datos, setDatos] = useState<Datos>(() => datosDe(yo));
  const [version, setVersion] = useState(yo.perfil.version);
  const [errores, setErrores] = useState<Partial<Record<CampoDatos, string>>>({});
  const [aviso, setAviso] = useState<Aviso | null>(avisoInicial);
  const [enviando, setEnviando] = useState(false);

  const texto = (campo: 'nombre' | 'apellidos' | 'telefono') => ({
    id: `perfil-${campo}`,
    value: datos[campo],
    error: errores[campo],
    onChange: (e: { target: { value: string } }) => setDatos({ ...datos, [campo]: e.target.value }),
  });

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setAviso(null);
    const reglas: Record<CampoDatos, string | null> = {
      nombre: validarTexto(datos.nombre, 80, 'nombre'),
      apellidos: validarTexto(datos.apellidos, 120, 'apellidos'),
      telefono: validarTelefono(datos.telefono),
      talla_camiseta: null,
      talla_sudadera: null,
    };
    const locales = Object.fromEntries(Object.entries(reglas).filter(([, v]) => v)) as Partial<Record<CampoDatos, string>>;
    setErrores(locales);
    const primero = CAMPOS.find(([c]) => locales[c])?.[0];
    if (primero) return enfocar(primero);
    setEnviando(true);
    const r: Resultado<CuentaYo> = await enviar<CuentaYo>('/api/area/yo/perfil', 'PATCH', {
      ...datos,
      talla_camiseta: datos.talla_camiseta || null,
      talla_sudadera: datos.talla_sudadera || null,
      version,
    });
    setEnviando(false);
    if (r.tipo === 'ok') {
      setDatos(datosDe(r.datos));
      setVersion(r.datos.perfil.version);
      setAviso({ tipo: 'guardado' });
      onGuardado?.(r.datos);
      return;
    }
    if (r.tipo === 'conflicto') return setAviso({ tipo: 'conflicto', mensaje: r.mensaje });
    if (r.tipo === 'sin_sesion') return setAviso({ tipo: 'caducada' });
    if (r.tipo === 'error') {
      const campo = CAMPOS.find(([, patron]) => patron.test(r.mensaje))?.[0];
      if (campo) {
        setErrores({ [campo]: r.mensaje });
        return enfocar(campo);
      }
    }
    if (r.tipo === 'limite') return setAviso({ tipo: 'general', mensaje: `${r.mensaje} ${textoEspera(r.segundos)}` });
    if (r.tipo === 'no_disponible') return setAviso({ tipo: 'general', mensaje: TEXTOS.noDisponible });
    setAviso({ tipo: 'general', mensaje: 'mensaje' in r ? r.mensaje : MENSAJE_RED });
  }

  // Sesión caducada al guardar: se vuelve a entrar y se regresa al perfil (FR-030).
  if (aviso?.tipo === 'caducada') return <Estado tipo="sesion_caducada" destino={RUTA_PERFIL} />;
  return (
    <form id="datos" className="area-formulario" onSubmit={alEnviar} noValidate aria-busy={enviando || undefined} aria-labelledby="titulo-datos">
      <h2 id="titulo-datos">{TEXTOS.tusDatos}</h2>
      <Campo etiqueta="Nombre" autoComplete="given-name" maxLength={80} required {...texto('nombre')} />
      <Campo etiqueta="Apellidos" autoComplete="family-name" maxLength={120} required {...texto('apellidos')} />
      <Campo etiqueta="Teléfono" type="tel" autoComplete="tel" inputMode="tel" maxLength={25} opcional {...texto('telefono')} />
      <div className="area-pareja">
        <Selector id="perfil-talla_camiseta" etiqueta="Talla de camiseta" opcional value={datos.talla_camiseta} error={errores.talla_camiseta} onChange={(e) => setDatos({ ...datos, talla_camiseta: e.target.value })}>
          <Tallas />
        </Selector>
        <Selector id="perfil-talla_sudadera" etiqueta="Talla de sudadera" opcional value={datos.talla_sudadera} error={errores.talla_sudadera} onChange={(e) => setDatos({ ...datos, talla_sudadera: e.target.value })}>
          <Tallas />
        </Selector>
      </div>
      <fieldset className="area-grupo">
        <legend>{TEXTOS.preferencias}</legend>
        <Casilla id="perfil-comunicaciones" etiqueta={TEXTOS.aceptaComunicaciones} checked={datos.acepta_comunicaciones} ayuda={TEXTOS.aceptaComunicacionesAyuda} onChange={(e) => setDatos({ ...datos, acepta_comunicaciones: e.target.checked })} />
        <Casilla id="perfil-listados" etiqueta={TEXTOS.visibleListados} checked={datos.visible_en_listados} ayuda={TEXTOS.puedesCambiarlo} onChange={(e) => setDatos({ ...datos, visible_en_listados: e.target.checked })} />
      </fieldset>
      {aviso?.tipo === 'guardado' && (
        <p className="success-message" role="status">
          {TEXTOS.cambiosGuardados}
        </p>
      )}
      {aviso?.tipo === 'conflicto' && (
        <div className="error-message area-error-formulario area-conflicto" role="alert">
          <p>{aviso.mensaje}</p>
          <button type="button" className="button secondary" onClick={onRecargar}>
            {TEXTOS.recargar}
          </button>
        </div>
      )}
      <ErrorFormulario mensaje={aviso?.tipo === 'general' ? aviso.mensaje : ''} />
      <button type="submit" className="button" disabled={enviando}>
        {enviando ? TEXTOS.guardando : TEXTOS.guardarCambios}
      </button>
    </form>
  );
}

/** Mensaje de un resultado fallido que no corresponde a ningún campo. */
function mensajeGeneral(r: Exclude<Resultado<unknown>, { tipo: 'ok' }>): string {
  if (r.tipo === 'limite') return `${r.mensaje} ${textoEspera(r.segundos)}`;
  if (r.tipo === 'no_disponible') return TEXTOS.noDisponible;
  return 'mensaje' in r ? r.mensaje : MENSAJE_RED;
}

function enfocarId(id: string) {
  requestAnimationFrame(() => document.getElementById(id)?.focus());
}

/**
 * «Correo» (US6, R10). La respuesta es la misma tanto si la dirección está libre como si no
 * (FR-023). Tras un error de contraseña, esta se vacía y recibe el foco.
 */
export function FormularioCorreo({ yo, enviado: enviadoInicial = '' }: { yo: CuentaYo; enviado?: string }) {
  const [correo, setCorreo] = useState('');
  const [password, setPassword] = useState('');
  const [errores, setErrores] = useState<{ correo?: string; password?: string }>({});
  const [general, setGeneral] = useState('');
  const [enviado, setEnviado] = useState(enviadoInicial);
  const [caducada, setCaducada] = useState(false);
  const [enviando, setEnviando] = useState(false);

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setGeneral('');
    setEnviado('');
    const locales = {
      correo: validarCorreo(correo) ? 'Revisa el campo «correo nuevo».' : undefined,
      password: password ? undefined : TEXTOS.escribePassword,
    };
    setErrores(locales);
    if (locales.correo) return enfocarId('correo-nuevo');
    if (locales.password) return enfocarId('correo-password');
    setEnviando(true);
    const r = await enviar<{ ok: boolean; mensaje: string }>('/api/area/yo/correo', 'POST', { correo_nuevo: correo, password });
    setEnviando(false);
    setPassword('');
    if (r.tipo === 'ok') {
      setCorreo('');
      return setEnviado(r.datos.mensaje);
    }
    if (r.tipo === 'sin_sesion') return setCaducada(true);
    if (r.tipo === 'error' && /contraseña/i.test(r.mensaje)) {
      setErrores({ password: r.mensaje });
      return enfocarId('correo-password');
    }
    if (r.tipo === 'error') {
      setErrores({ correo: r.mensaje });
      return enfocarId('correo-nuevo');
    }
    setGeneral(mensajeGeneral(r));
  }

  if (caducada) return <Estado tipo="sesion_caducada" destino={`${RUTA_PERFIL}#correo`} />;
  return (
    <form id="correo" className="area-formulario" onSubmit={alEnviar} noValidate aria-busy={enviando || undefined} aria-labelledby="titulo-correo">
      <h2 id="titulo-correo">{TEXTOS.correo}</h2>
      <p className="area-correo-actual">
        {TEXTOS.correoActual}: <strong>{yo.correo}</strong>
        {!yo.verificada && ` (${TEXTOS.sinConfirmar})`}
      </p>
      <Campo id="correo-nuevo" etiqueta={TEXTOS.correoNuevo} type="email" autoComplete="email" inputMode="email" maxLength={254} required ayuda={TEXTOS.cambioCorreoAyuda} value={correo} error={errores.correo} onChange={(e) => setCorreo(e.target.value)} />
      <CampoPassword id="correo-password" etiqueta={TEXTOS.passwordActual} autoComplete="current-password" maxLength={128} required value={password} error={errores.password} onChange={(e) => setPassword(e.target.value)} />
      {enviado && (
        <p className="success-message" role="status">
          {enviado}
        </p>
      )}
      <ErrorFormulario mensaje={general} />
      <button type="submit" className="button" disabled={enviando}>
        {enviando ? TEXTOS.enviandoEnlace : TEXTOS.cambiarCorreo}
      </button>
    </form>
  );
}

/** «Contraseña» (US6, R11): la sesión actual sigue abierta y las demás se cierran. */
export function FormularioContrasena({ yo, cambiada: cambiadaInicial = false }: { yo: CuentaYo; cambiada?: boolean }) {
  const [actual, setActual] = useState('');
  const [nueva, setNueva] = useState('');
  const [confirmacion, setConfirmacion] = useState('');
  const [errores, setErrores] = useState<{ actual?: string; nueva?: string; confirmacion?: string }>({});
  const [general, setGeneral] = useState('');
  const [cambiada, setCambiada] = useState(cambiadaInicial);
  const [caducada, setCaducada] = useState(false);
  const [enviando, setEnviando] = useState(false);

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setGeneral('');
    setCambiada(false);
    const locales = {
      actual: actual ? undefined : TEXTOS.escribePassword,
      nueva: validarPassword(nueva, yo.correo) ?? undefined,
      confirmacion: validarConfirmacion(nueva, confirmacion) ?? undefined,
    };
    setErrores(locales);
    const primero = (['actual', 'nueva', 'confirmacion'] as const).find((c) => locales[c]);
    if (primero) return enfocarId(`password-${primero}`);
    setEnviando(true);
    const r = await enviar<{ ok: boolean }>('/api/area/yo/password', 'POST', { actual, nueva });
    setEnviando(false);
    setActual('');
    if (r.tipo === 'ok') {
      setNueva('');
      setConfirmacion('');
      return setCambiada(true);
    }
    if (r.tipo === 'sin_sesion') return setCaducada(true);
    if (r.tipo === 'error' && /actual/i.test(r.mensaje)) {
      setErrores({ actual: r.mensaje });
      return enfocarId('password-actual');
    }
    if (r.tipo === 'error' && /contraseña/i.test(r.mensaje)) {
      setErrores({ nueva: r.mensaje });
      return enfocarId('password-nueva');
    }
    setGeneral(mensajeGeneral(r));
  }

  if (caducada) return <Estado tipo="sesion_caducada" destino={RUTA_PERFIL} />;
  return (
    <form id="contrasena" className="area-formulario" onSubmit={alEnviar} noValidate aria-busy={enviando || undefined} aria-labelledby="titulo-contrasena">
      <h2 id="titulo-contrasena">{TEXTOS.contrasena}</h2>
      <CampoPassword id="password-actual" etiqueta={TEXTOS.passwordActual} autoComplete="current-password" maxLength={128} required value={actual} error={errores.actual} onChange={(e) => setActual(e.target.value)} />
      <CampoPassword id="password-nueva" etiqueta={TEXTOS.nuevaPassword} autoComplete="new-password" maxLength={128} required ayuda={TEXTOS.ayudaPassword} value={nueva} error={errores.nueva} onChange={(e) => setNueva(e.target.value)} />
      <CampoPassword id="password-confirmacion" etiqueta={TEXTOS.repitePassword} autoComplete="new-password" maxLength={128} required value={confirmacion} error={errores.confirmacion} onChange={(e) => setConfirmacion(e.target.value)} />
      <p className="form-help">{TEXTOS.cerraranOtras}</p>
      {cambiada && (
        <p className="success-message" role="status">
          {TEXTOS.passwordCambiadaPerfil}
        </p>
      )}
      <ErrorFormulario mensaje={general} />
      <button type="submit" className="button" disabled={enviando}>
        {enviando ? TEXTOS.guardando : TEXTOS.cambiarPassword}
      </button>
    </form>
  );
}

export const ARCHIVO_DATOS = { nombre: 'mis-datos-penasagra.json' };
const TEXTOS_DATOS = { descargar: TEXTOS.descargarDatos, preparando: TEXTOS.preparandoDatos, descargado: TEXTOS.datosDescargados, noDisponible: TEXTOS.noDisponible };

/** Sus datos en un archivo (025, FR-028). Se hace al pedirlo y no se guarda en ningún sitio. */
export function CopiaDatos() {
  const [caducada, setCaducada] = useState(false);
  if (caducada) return <Estado tipo="sesion_caducada" destino={RUTA_PERFIL} />;
  return (
    <section id="copia-datos" className="area-formulario" aria-labelledby="titulo-copia-datos">
      <h2 id="titulo-copia-datos">{TEXTOS.copiaDatos}</h2>
      <p>{TEXTOS.copiaDatosTexto}</p>
      <p className="form-help">{TEXTOS.copiaDatosAyuda}</p>
      <BotonArchivo archivo={ARCHIVO_DATOS} textos={TEXTOS_DATOS} pedir={pedirDatos} onSinSesion={() => setCaducada(true)} />
    </section>
  );
}

/** Darse de baja (US9): el diálogo atrapa el foco, se cierra con Esc y pide la contraseña. */
export function DarseDeBaja({ abierto: abiertoInicial = false, renovacion = null }: { abierto?: boolean; renovacion?: Renovacion | null }) {
  const [abierto, setAbierto] = useState(abiertoInicial);
  const [password, setPassword] = useState('');
  const [motivo, setMotivo] = useState('');
  const [error, setError] = useState<string | undefined>();
  const [general, setGeneral] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [caducada, setCaducada] = useState(false);

  const cerrar = () => {
    if (enviando) return;
    setAbierto(false);
    setPassword('');
    setError(undefined);
    setGeneral('');
  };

  async function alConfirmar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setGeneral('');
    if (!password) {
      setError(TEXTOS.escribePassword);
      return enfocarId('baja-password');
    }
    setError(undefined);
    setEnviando(true);
    const r = await enviar<{ ok: boolean }>('/api/area/yo/baja', 'POST', { password, motivo: motivo.trim() || undefined });
    setEnviando(false);
    setPassword('');
    if (r.tipo === 'ok') {
      // La cuenta ya no existe: la cabecera vuelve a «Área Peñasagra» y se vuelve a la web.
      guardarPista(almacenLocal(), { activa: true, autenticada: false });
      return window.location.assign('/');
    }
    if (r.tipo === 'sin_sesion') return setCaducada(true);
    if (r.tipo === 'error' && /contraseña/i.test(r.mensaje)) {
      setError(r.mensaje);
      return enfocarId('baja-password');
    }
    setGeneral(mensajeGeneral(r));
  }

  if (caducada) return <Estado tipo="sesion_caducada" destino={RUTA_PERFIL} />;
  return (
    <section id="baja" className="area-formulario" aria-labelledby="titulo-baja">
      <h2 id="titulo-baja">{TEXTOS.darseDeBaja}</h2>
      <p>{TEXTOS.bajaTexto}</p>
      <p>{TEXTOS.bajaQuedadas}</p>
      <p>{TEXTOS.bajaConserva}</p>
      {renovacion && renovacion.estado !== 'desactivada' && (
        <p className="area-baja-renovacion">
          {TEXTOS_RENOVACION.bajaConRenovacion}{' '}
          <a className="text-link" href={RUTA_MEMBRESIA}>
            {TEXTOS_RENOVACION.verRenovacion}
          </a>
        </p>
      )}
      <button type="button" className="button secondary" onClick={() => setAbierto(true)}>
        {TEXTOS.darmeDeBaja}
      </button>
      <Dialogo abierto={abierto} titulo={TEXTOS.confirmarBaja} onCerrar={cerrar}>
        <form onSubmit={alConfirmar} noValidate aria-busy={enviando || undefined}>
          <p>{TEXTOS.bajaAviso}</p>
          <CampoPassword id="baja-password" etiqueta={TEXTOS.contrasena} autoComplete="current-password" maxLength={128} required value={password} error={error} onChange={(e) => setPassword(e.target.value)} />
          <div className="area-campo">
            <label htmlFor="baja-motivo">
              {TEXTOS.motivoBaja}
              <span className="area-opcional"> (opcional)</span>
            </label>
            <textarea id="baja-motivo" rows={3} maxLength={500} value={motivo} aria-describedby={descritoPor('baja-motivo', true, false)} onChange={(e) => setMotivo(e.target.value)} />
            <Ayuda id="baja-motivo" ayuda={TEXTOS.motivoBajaAyuda} />
          </div>
          <ErrorFormulario mensaje={general} />
          <div className="area-dialogo-botones">
            <button type="button" className="button secondary" onClick={cerrar}>
              {TEXTOS.cancelar}
            </button>
            <button type="submit" className="button" disabled={enviando}>
              {enviando ? TEXTOS.dandoDeBaja : TEXTOS.darmeDeBaja}
            </button>
          </div>
        </form>
      </Dialogo>
    </section>
  );
}

/** Cuenta sin verificar: no edita sus datos; puede reenviar el enlace o corregir el correo. */
export function DatosSinVerificar() {
  return (
    <Estado tipo="denegado" titulo={TEXTOS.confirmaCorreo} mensaje={TEXTOS.confirmaParaEditar}>
      <Reenvio conSesion sinTitulo />
      <p className="area-enlaces area-centrado">
        <a className="text-link" href={`${RUTA_PERFIL}#correo`}>
          {TEXTOS.usarOtroCorreo}
        </a>
      </p>
    </Estado>
  );
}

/** Contenido del perfil con la cuenta ya cargada, sin efectos (se prueba con `renderToStaticMarkup`). */
export function PantallaPerfil({ yo, recargas = 0, onGuardado, onRecargar }: { yo: CuentaYo; recargas?: number; onGuardado?: (yo: CuentaYo) => void; onRecargar?: () => void }) {
  return (
    <div className="area-perfil">
      {/* `key`: «Recargar» rehace el formulario con los datos y la versión del servidor. */}
      {yo.verificada ? <FormularioDatos key={recargas} yo={yo} onGuardado={onGuardado} onRecargar={onRecargar} /> : <DatosSinVerificar />}
      <div className="area-columna">
        <FormularioCorreo yo={yo} />
        {yo.verificada && <FormularioContrasena yo={yo} />}
        <CopiaDatos />
        <DarseDeBaja renovacion={yo.renovacion} />
      </div>
    </div>
  );
}

export default function Perfil() {
  const [resultado, setResultado] = useState<Resultado<CuentaYo> | null>(null);
  const [recargas, setRecargas] = useState(0);
  const anclaAtendida = useRef(false);

  const cargar = useCallback(() => {
    void pedir<CuentaYo>('/api/area/yo').then((r) => {
      setResultado(r);
      setRecargas((n) => n + 1);
    });
  }, []);
  useEffect(cargar, [cargar]);

  // «Usar otro correo» llega con `#correo`: la sección aparece tras cargar, así que el navegador
  // no puede desplazarse a ella; se hace aquí, una vez, y el foco va al campo del correo nuevo.
  useEffect(() => {
    if (resultado?.tipo !== 'ok' || anclaAtendida.current || location.hash !== '#correo') return;
    anclaAtendida.current = true;
    requestAnimationFrame(() => {
      document.getElementById('correo')?.scrollIntoView();
      document.getElementById('correo-nuevo')?.focus({ preventScroll: true });
    });
  }, [resultado]);

  let contenido;
  if (resultado === null) contenido = <Estado tipo="carga" />;
  else if (resultado.tipo === 'ok') contenido = <PantallaPerfil yo={resultado.datos} recargas={recargas} onRecargar={cargar} onGuardado={(yo) => setResultado({ tipo: 'ok', datos: yo })} />;
  else if (resultado.tipo === 'sin_sesion') contenido = <Estado tipo="sesion_caducada" destino={RUTA_PERFIL} />;
  else if (resultado.tipo === 'no_disponible') contenido = <Estado tipo="vacio" titulo={TEXTOS.noDisponible} />;
  else
    contenido = (
      <Estado
        tipo="error"
        mensaje={'mensaje' in resultado ? resultado.mensaje : MENSAJE_RED}
        onReintentar={() => {
          setResultado(null);
          cargar();
        }}
      />
    );
  return (
    <>
      <CabeceraArea titulo={TEXTOS.miPerfil} descripcion={TEXTOS.miPerfilTexto} miga={TEXTOS.miPerfil} />
      <CuerpoArea>{contenido}</CuerpoArea>
    </>
  );
}
