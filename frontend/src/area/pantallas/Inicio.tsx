/**
 * Inicio del área (feature 013, US3, FR-027 y FR-028).
 * - Sin sesión: qué es el área, «Acceder» y «Crear cuenta», y los cinco destinos.
 * - Con sesión: saludo, aviso «Confirma tu correo» si procede (con «Reenviar» y «Usar otro
 *   correo»), resumen del perfil, «Hazte socio» sin precios, los cinco destinos y «Cerrar sesión».
 * Los datos salen de `GET /api/area/yo`; la pantalla resuelve sus cinco estados (FR-030).
 */
import { useCallback, useEffect, useState } from 'react';
import { MailWarning } from 'lucide-react';
import Destinos from '../componentes/Destinos';
import Estado from '../componentes/Estado';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import Reenvio from '../componentes/Reenvio';
import { enviar, pedir, MENSAJE_RED, type Resultado } from '../lib/api';
import { INICIO_AREA } from '../lib/destino';
import { almacenLocal, guardarPista, type EstadoSesion } from '../lib/sesion';
import { TEXTOS } from '../lib/textos';

/** Lo que el inicio usa de `GET /api/area/yo` (contracts/area-cuenta.openapi.yaml, `CuentaYo`). */
export type CuentaYo = {
  nombre: string;
  apellidos: string;
  correo: string;
  verificada: boolean;
  perfil: {
    telefono: string;
    talla_camiseta: string | null;
    talla_sudadera: string | null;
    acepta_comunicaciones: boolean;
    visible_en_listados: boolean;
  };
};

export function InicioSinSesion() {
  return (
    <>
      <CabeceraArea titulo={TEXTOS.area} descripcion={TEXTOS.presentacion} />
      <CuerpoArea>
        <div className="area-formulario area-bienvenida">
          <h2>{TEXTOS.tuCuenta}</h2>
          <p>{TEXTOS.presentacionCuenta}</p>
          <div className="area-enlaces">
            <a className="button" href="/area-penasagra/acceso">
              {TEXTOS.acceder}
            </a>
            <a className="button secondary" href="/area-penasagra/registro">
              {TEXTOS.crearCuenta}
            </a>
          </div>
        </div>
        <h2 className="area-subtitulo">{TEXTOS.queEncontraras}</h2>
        <Destinos />
      </CuerpoArea>
    </>
  );
}

/** «Confirma tu correo»: reenviar el enlace o corregir la dirección (FR-010, US2 escenario 6). */
export function AvisoVerificacion() {
  return (
    <section className="area-formulario area-verificacion" aria-labelledby="aviso-verificacion">
      <MailWarning className="area-icono" aria-hidden="true" />
      <h2 id="aviso-verificacion">{TEXTOS.confirmaCorreo}</h2>
      <p>{TEXTOS.confirmaCorreoTexto}</p>
      <Reenvio conSesion sinTitulo />
      <p className="area-enlaces">
        <a className="text-link" href="/area-penasagra/perfil#correo">
          {TEXTOS.usarOtroCorreo}
        </a>
      </p>
    </section>
  );
}

function ResumenPerfil({ yo }: { yo: CuentaYo }) {
  const talla = (t: string | null) => t ?? TEXTOS.sinTalla;
  return (
    <section className="area-formulario area-resumen" aria-labelledby="resumen-perfil">
      <h2 id="resumen-perfil">{TEXTOS.tuPerfil}</h2>
      <dl>
        <dt>Nombre</dt>
        <dd>{`${yo.nombre} ${yo.apellidos}`.trim()}</dd>
        <dt>Correo</dt>
        <dd>
          {yo.correo}
          {!yo.verificada && <span className="area-etiqueta">{TEXTOS.sinConfirmar}</span>}
        </dd>
        <dt>Teléfono</dt>
        <dd>{yo.perfil.telefono || TEXTOS.sinIndicar}</dd>
        <dt>Tallas</dt>
        <dd>{`Camiseta: ${talla(yo.perfil.talla_camiseta)} · Sudadera: ${talla(yo.perfil.talla_sudadera)}`}</dd>
        <dt>Comunicaciones</dt>
        <dd>{yo.perfil.acepta_comunicaciones ? TEXTOS.si : TEXTOS.no}</dd>
      </dl>
      {yo.verificada && (
        <a className="text-link" href="/area-penasagra/perfil">
          {TEXTOS.editarPerfil}
        </a>
      )}
    </section>
  );
}

/** «Hazte socio»: qué habilita la cuota, sin precios ni enlaces de pago (FR-028, P14). */
function HazteSocio() {
  return (
    <section className="area-formulario area-socio" aria-labelledby="hazte-socio">
      <h2 id="hazte-socio">{TEXTOS.hazteSocio}</h2>
      <p>{TEXTOS.hazteSocioTexto}</p>
      <p className="form-help">{TEXTOS.hazteSocioPendiente}</p>
    </section>
  );
}

/** Marcado del inicio con sesión, sin efectos (se prueba con `renderToStaticMarkup`). */
export function InicioConSesion({ yo, onCerrar, cerrando = false, error = '' }: { yo: CuentaYo; onCerrar?: () => void; cerrando?: boolean; error?: string }) {
  return (
    <>
      <CabeceraArea titulo={`Hola, ${yo.nombre}`} descripcion={TEXTOS.presentacion} />
      <CuerpoArea>
        <div className="area-barra-sesion">
          <p>
            {TEXTOS.sesionIniciada} <strong>{yo.correo}</strong>
          </p>
          <button type="button" className="button secondary" onClick={onCerrar} disabled={cerrando}>
            {cerrando ? TEXTOS.cerrandoSesion : TEXTOS.cerrarSesion}
          </button>
        </div>
        <ErrorFormulario mensaje={error} />
        {!yo.verificada && <AvisoVerificacion />}
        <div className="area-rejilla">
          <ResumenPerfil yo={yo} />
          <HazteSocio />
        </div>
        <h2 className="area-subtitulo">{TEXTOS.seccionesArea}</h2>
        <Destinos />
      </CuerpoArea>
    </>
  );
}

/** Cierra la sesión del corredor; la del panel, si la hay, sigue abierta (FR-013). */
export async function cerrarSesion(): Promise<Resultado<{ ok: boolean }>> {
  const r = await enviar<{ ok: boolean }>('/api/area/sesion/cerrar', 'POST');
  if (r.tipo === 'ok') guardarPista(almacenLocal(), { activa: true, autenticada: false });
  return r;
}

function InicioConCuenta() {
  const [resultado, setResultado] = useState<Resultado<CuentaYo> | null>(null);
  const [cerrando, setCerrando] = useState(false);
  const [error, setError] = useState('');

  const cargar = useCallback(() => {
    setResultado(null);
    void pedir<CuentaYo>('/api/area/yo').then(setResultado);
  }, []);
  useEffect(cargar, [cargar]);

  async function alCerrar() {
    if (cerrando) return;
    setCerrando(true);
    setError('');
    const r = await cerrarSesion();
    if (r.tipo === 'ok') return window.location.assign(INICIO_AREA);
    setCerrando(false);
    setError('mensaje' in r ? r.mensaje : MENSAJE_RED);
  }

  if (resultado === null)
    return (
      <CuerpoArea>
        <Estado tipo="carga" />
      </CuerpoArea>
    );
  if (resultado.tipo === 'ok') return <InicioConSesion yo={resultado.datos} onCerrar={alCerrar} cerrando={cerrando} error={error} />;
  let estado;
  if (resultado.tipo === 'sin_sesion') estado = <Estado tipo="sesion_caducada" destino={INICIO_AREA} />;
  else if (resultado.tipo === 'denegado') estado = <Estado tipo="denegado" mensaje={resultado.mensaje} />;
  else if (resultado.tipo === 'no_disponible') estado = <Estado tipo="vacio" titulo={TEXTOS.noDisponible} />;
  else estado = <Estado tipo="error" mensaje={'mensaje' in resultado ? resultado.mensaje : MENSAJE_RED} onReintentar={cargar} />;
  return (
    <>
      <CabeceraArea titulo={TEXTOS.area} />
      <CuerpoArea>{estado}</CuerpoArea>
    </>
  );
}

export default function Inicio({ sesion }: { sesion: Pick<EstadoSesion, 'autenticada'> }) {
  return sesion.autenticada ? <InicioConCuenta /> : <InicioSinSesion />;
}
