/**
 * Confirmar el correo (feature 013, US2, FR-007–FR-009). Con `?token=`, lo retira de la URL, lo
 * envía por POST una sola vez y muestra el resultado; sin token, o con un enlace que ya no sirve,
 * ofrece pedir otro. «Usar otro correo» lleva al cambio de correo (con sesión) o al registro.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { CircleCheck } from 'lucide-react';
import Estado from '../componentes/Estado';
import { useModulos } from '../componentes/Modulo';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import Reenvio from '../componentes/Reenvio';
import { enviar, MENSAJE_RED, textoEspera } from '../lib/api';
import { consultarSesion, type EstadoSesion } from '../lib/sesion';
import { TEXTOS } from '../lib/textos';
import { useTokenDeLaUrl } from '../lib/token';

export type ResultadoVerificacion = 'verificado' | 'correo_cambiado' | 'ya_verificado';

export type FaseVerificacion =
  | { tipo: 'sin_token' }
  | { tipo: 'comprobando' }
  | { tipo: 'resultado'; resultado: ResultadoVerificacion }
  | { tipo: 'fallo'; mensaje: string; reintentable: boolean };

const RESULTADOS: Record<ResultadoVerificacion, [string, string]> = {
  verificado: [TEXTOS.correoConfirmado, TEXTOS.correoConfirmadoTexto],
  correo_cambiado: [TEXTOS.correoCambiado, TEXTOS.correoCambiadoTexto],
  ya_verificado: [TEXTOS.yaConfirmado, TEXTOS.yaConfirmadoTexto],
};

/** Marcado de cada fase, sin efectos (se prueba con `renderToStaticMarkup`). */
export function PantallaVerificacion({ fase, sesion, onReintentar }: { fase: FaseVerificacion; sesion: Pick<EstadoSesion, 'autenticada' | 'cuenta'>; onReintentar?: () => void }) {
  // Sin sesión, otro correo es otra cuenta: con las cuentas nuevas cerradas no se ofrece (025).
  const conRegistro = useModulos().registro === 'abierto';
  const otroCorreo = sesion.autenticada ? '/area-penasagra/perfil#correo' : conRegistro ? '/area-penasagra/registro' : null;
  const yaVerificada = sesion.autenticada && sesion.cuenta?.verificada;
  let contenido;
  if (fase.tipo === 'comprobando') contenido = <Estado tipo="carga" titulo={TEXTOS.comprobandoEnlace} />;
  else if (fase.tipo === 'resultado') {
    const [titulo, texto] = RESULTADOS[fase.resultado];
    contenido = (
      <div className="area-formulario area-enviado" role="status">
        <CircleCheck className="area-icono" aria-hidden="true" />
        <h2>{titulo}</h2>
        <p>{texto}</p>
        <a className="button" href={sesion.autenticada ? '/area-penasagra' : '/area-penasagra/acceso'}>
          {sesion.autenticada ? TEXTOS.irAMiArea : TEXTOS.acceder}
        </a>
      </div>
    );
  } else if (fase.tipo === 'fallo')
    contenido = (
      <>
        <Estado tipo="error" titulo={TEXTOS.enlaceNoSirve} mensaje={fase.mensaje} onReintentar={fase.reintentable ? onReintentar : undefined} />
        {!fase.reintentable && !yaVerificada && <Reenvio conSesion={sesion.autenticada} />}
      </>
    );
  else if (yaVerificada)
    contenido = (
      <Estado tipo="vacio" titulo={TEXTOS.yaConfirmado} mensaje={TEXTOS.yaConfirmadoTexto}>
        <a className="button" href="/area-penasagra">
          {TEXTOS.irAMiArea}
        </a>
      </Estado>
    );
  else
    contenido = (
      <>
        <div className="info-bar area-aviso">
          <p>
            <strong>{TEXTOS.teHemosEnviado}.</strong> {TEXTOS.teHemosEnviadoTexto}
          </p>
        </div>
        <Reenvio conSesion={sesion.autenticada} />
        {otroCorreo && (
          <p className="area-enlaces">
            <a className="text-link" href={otroCorreo}>
              {TEXTOS.usarOtroCorreo}
            </a>
          </p>
        )}
      </>
    );
  return (
    <>
      <CabeceraArea titulo={TEXTOS.confirmaCorreo} miga="Verificación" />
      <CuerpoArea estrecho>{contenido}</CuerpoArea>
    </>
  );
}

export default function Verificacion({ sesion }: { sesion: EstadoSesion }) {
  const token = useTokenDeLaUrl();
  const [fase, setFase] = useState<FaseVerificacion>(token ? { tipo: 'comprobando' } : { tipo: 'sin_token' });
  const enviado = useRef(false);

  const comprobar = useCallback(async () => {
    if (!token) return;
    setFase({ tipo: 'comprobando' });
    const r = await enviar<{ resultado: ResultadoVerificacion }>('/api/area/correo/verificar', 'POST', { token });
    if (r.tipo === 'ok') {
      setFase({ tipo: 'resultado', resultado: r.datos.resultado });
      void consultarSesion(); // la cabecera y el inicio verán la cuenta confirmada
    } else if (r.tipo === 'error' || r.tipo === 'conflicto') setFase({ tipo: 'fallo', mensaje: r.mensaje, reintentable: false });
    else if (r.tipo === 'limite') setFase({ tipo: 'fallo', mensaje: `${r.mensaje} ${textoEspera(r.segundos)}`, reintentable: true });
    else if (r.tipo === 'no_disponible') setFase({ tipo: 'fallo', mensaje: TEXTOS.noDisponible, reintentable: false });
    else setFase({ tipo: 'fallo', mensaje: 'mensaje' in r ? r.mensaje : MENSAJE_RED, reintentable: true });
  }, [token]);

  useEffect(() => {
    // Un solo envío por enlace, también con los efectos dobles de StrictMode en desarrollo.
    if (!token || enviado.current) return;
    enviado.current = true;
    void comprobar();
  }, [token, comprobar]);

  return <PantallaVerificacion fase={fase} sesion={sesion} onReintentar={comprobar} />;
}
