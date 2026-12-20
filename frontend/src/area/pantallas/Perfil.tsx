/**
 * Mi perfil (feature 013, US5, FR-019 y FR-020; lámina 02). Sección «Tus datos»: nombre,
 * apellidos, teléfono, tallas y las dos casillas de preferencias, que parten desactivadas. El
 * guardado lleva la `version` leída: si otra pestaña guardó antes, el servidor responde 409 y la
 * pantalla ofrece «Recargar» sin sobrescribir nada. Una cuenta sin verificar ve que debe confirmar
 * el correo para editar (US5, escenario 6). Las secciones de correo, contraseña (US6) y baja (US9)
 * se añaden en sus historias.
 */
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import Campo, { Casilla, Selector } from '../componentes/Campo';
import Estado from '../componentes/Estado';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import Reenvio from '../componentes/Reenvio';
import { enviar, pedir, MENSAJE_RED, textoEspera, type Resultado } from '../lib/api';
import type { CuentaYo } from '../lib/cuenta';
import { TEXTOS } from '../lib/textos';
import { TALLAS, validarTelefono, validarTexto } from '../lib/validacion';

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
        <Casilla id="perfil-comunicaciones" etiqueta={TEXTOS.aceptaComunicaciones} checked={datos.acepta_comunicaciones} onChange={(e) => setDatos({ ...datos, acepta_comunicaciones: e.target.checked })} />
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
    </div>
  );
}

export default function Perfil() {
  const [resultado, setResultado] = useState<Resultado<CuentaYo> | null>(null);
  const [recargas, setRecargas] = useState(0);

  const cargar = useCallback(() => {
    void pedir<CuentaYo>('/api/area/yo').then((r) => {
      setResultado(r);
      setRecargas((n) => n + 1);
    });
  }, []);
  useEffect(cargar, [cargar]);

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
