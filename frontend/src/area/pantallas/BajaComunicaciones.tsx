/**
 * Dejar de recibir las novedades desde un correo, sin iniciar sesión (feature 024 · US4, FR-029 a
 * FR-031). Abrir el enlace solo dice de qué cuenta es; la baja se confirma con un botón. El código se
 * quita de la dirección al cargar, como en los demás enlaces de los correos.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { CircleCheck } from 'lucide-react';
import Estado from '../componentes/Estado';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import { enviar, MENSAJE_RED, pedir, type Resultado } from '../lib/api';
import { TEXTOS } from '../lib/textos';
import { useTokenDeLaUrl } from '../lib/token';

/** `correo`, enmascarado; nulo si esa cuenta ya se dio de baja de la web. */
export type Preferencia = { correo: string | null; recibe: boolean };

export type FaseBaja = { tipo: 'comprobando' } | { tipo: 'leida'; datos: Preferencia; enviando: boolean; fallo: string } | { tipo: 'no_sirve' } | { tipo: 'prueba' } | { tipo: 'fallo'; mensaje: string };

/** El de los correos de prueba del panel (R17): no se pregunta por él al servidor. */
const DE_PRUEBA = 'prueba';
const RUTA_API = '/api/area/comunicaciones/baja';

export function faseInicial(token: string | null): FaseBaja {
  if (!token) return { tipo: 'no_sirve' };
  return token === DE_PRUEBA ? { tipo: 'prueba' } : { tipo: 'comprobando' };
}

function AlPerfil({ centrado = false }: { centrado?: boolean }) {
  return (
    <p className={centrado ? 'area-enlaces area-centrado' : 'area-enlaces'}>
      <a className="text-link" href="/area-penasagra/perfil">
        {TEXTOS.irAMiPerfil}
      </a>
    </p>
  );
}

/** Marcado de cada fase, sin efectos. */
export function PantallaBaja({ fase, onConfirmar, onReintentar }: { fase: FaseBaja; onConfirmar?: () => void; onReintentar?: () => void }) {
  const hecho = fase.tipo === 'leida' && !fase.datos.recibe;
  const titulo = useRef<HTMLHeadingElement>(null);
  const confirmando = useRef(false);
  useEffect(() => {
    if (fase.tipo === 'leida' && fase.enviando) confirmando.current = true;
    // El botón desaparece al terminar: el foco va a lo que ha pasado.
    if (hecho && confirmando.current) titulo.current?.focus();
  }, [fase, hecho]);

  let contenido;
  if (fase.tipo === 'comprobando') contenido = <Estado tipo="carga" titulo={TEXTOS.comprobandoEnlace} />;
  else if (fase.tipo === 'fallo') contenido = <Estado tipo="error" mensaje={fase.mensaje} onReintentar={onReintentar} />;
  else if (fase.tipo === 'no_sirve')
    contenido = (
      <Estado tipo="vacio" titulo={TEXTOS.enlaceNoSirve} mensaje={TEXTOS.bajaNoSirveTexto}>
        <AlPerfil centrado />
      </Estado>
    );
  else if (fase.tipo === 'prueba') contenido = <Estado tipo="vacio" titulo={TEXTOS.bajaDePrueba} mensaje={TEXTOS.bajaDePruebaTexto} />;
  else if (fase.datos.correo === null) contenido = <Estado tipo="vacio" titulo={TEXTOS.bajaSinCuenta} mensaje={TEXTOS.bajaSinCuentaTexto} />;
  else if (hecho)
    contenido = (
      <div className="area-formulario area-enviado" role="status">
        <CircleCheck className="area-icono" aria-hidden="true" />
        <h2 ref={titulo} tabIndex={-1}>
          {TEXTOS.sinNovedades}
        </h2>
        <p>
          {TEXTOS.sinNovedadesPara} <strong>{fase.datos.correo}</strong>.
        </p>
        <p>{TEXTOS.sinNovedadesSigue}</p>
        <p>{TEXTOS.sinNovedadesVolver}</p>
        <AlPerfil />
      </div>
    );
  else
    contenido = (
      <div className="area-formulario">
        <h2>{TEXTOS.bajaPregunta}</h2>
        <p>
          {TEXTOS.bajaPreguntaPara} <strong>{fase.datos.correo}</strong>.
        </p>
        <p>{TEXTOS.sinNovedadesSigue}</p>
        {fase.fallo && (
          <p className="error-message area-error-formulario" role="alert">
            {fase.fallo}
          </p>
        )}
        <button type="button" className="button" onClick={onConfirmar} disabled={fase.enviando}>
          {fase.enviando ? TEXTOS.guardando : TEXTOS.dejarDeRecibirlas}
        </button>
        <AlPerfil />
      </div>
    );
  return (
    <>
      <CabeceraArea titulo={TEXTOS.novedadesPorCorreo} miga="Novedades" />
      <CuerpoArea estrecho>{contenido}</CuerpoArea>
    </>
  );
}

const mensajeDe = (r: Exclude<Resultado<unknown>, { tipo: 'ok' }>) => ('mensaje' in r ? r.mensaje : MENSAJE_RED);

export default function BajaComunicaciones() {
  const token = useTokenDeLaUrl();
  const [fase, setFase] = useState<FaseBaja>(() => faseInicial(token));
  const direccion = `${RUTA_API}?token=${encodeURIComponent(token ?? '')}`;

  const comprobar = useCallback(async () => {
    if (faseInicial(token).tipo !== 'comprobando') return;
    setFase({ tipo: 'comprobando' });
    const r = await pedir<Preferencia>(direccion);
    if (r.tipo === 'ok') setFase({ tipo: 'leida', datos: r.datos, enviando: false, fallo: '' });
    else setFase(r.tipo === 'no_disponible' || r.tipo === 'error' ? { tipo: 'no_sirve' } : { tipo: 'fallo', mensaje: mensajeDe(r) });
  }, [token, direccion]);
  useEffect(() => void comprobar(), [comprobar]);

  async function confirmar() {
    if (fase.tipo !== 'leida' || fase.enviando) return;
    setFase({ ...fase, enviando: true, fallo: '' });
    const r = await enviar<Preferencia>(direccion, 'POST');
    setFase({ ...fase, ...(r.tipo === 'ok' ? { datos: r.datos, fallo: '' } : { fallo: mensajeDe(r) }), enviando: false });
  }

  return <PantallaBaja fase={fase} onConfirmar={() => void confirmar()} onReintentar={() => void comprobar()} />;
}
