/**
 * Verificador público del carnet: `/verificar/<token>` (feature 014, US3, FR-024–FR-030; lámina
 * 04, research R9 y R19).
 *
 * Un comercio escanea el QR y ve, con una sola lectura y sin cuenta, «Socio activo — Asociación
 * Peñasagra» con el titular abreviado y la vigencia, o «Membresía no activa» sin ningún dato.
 * Si el servicio falla, «No se ha podido verificar» con «Reintentar»; si la IP superó el límite,
 * cuántos minutos esperar. El resultado se anuncia con `role="status"`.
 *
 * Se carga aparte desde `Site.tsx`, sin la cabecera ni el pie de la web y sin pedir
 * `/api/content`. No usa la sesión del corredor ni los textos del área: la petición sale sin
 * cookies y sin `Referer`.
 */
import { useCallback, useEffect, useState } from 'react';
import { Check, CircleAlert, Clock, LoaderCircle, X } from 'lucide-react';
import { LogoImg } from '@/components/Logo';
import { fechaHoraPeninsular } from '../lib/formato';
import '@/styles/area.css';

export const TEXTOS_VERIFICADOR = {
  comprobando: 'Comprobando el carnet…',
  activo: 'Socio activo',
  asociacion: 'Asociación Peñasagra',
  titular: 'Titular',
  validaHasta: 'Válida hasta',
  noActivo: 'Membresía no activa',
  noActivoTexto: 'Este carnet no corresponde a una membresía activa.',
  error: 'No se ha podido verificar',
  errorTexto: 'Comprueba la conexión y vuelve a intentarlo.',
  reintentar: 'Reintentar',
  limite: 'Demasiadas comprobaciones',
  web: 'trailpeñasagra.com',
} as const;

export type EstadoVerificacion =
  | { tipo: 'carga' }
  | { tipo: 'activo'; titular: string; valido_hasta: string }
  | { tipo: 'no_activo' }
  | { tipo: 'error' }
  | { tipo: 'limite'; minutos: number };

/** «Prueba de nuevo en N minutos.» a partir de los minutos de `Retry-After`. */
export function textoLimite(minutos: number): string {
  return `Prueba de nuevo en ${minutos} ${minutos === 1 ? 'minuto' : 'minutos'}.`;
}

/** El código del carnet de `/verificar/<token>`; cadena vacía si la ruta no lo trae. */
export function tokenDeRuta(path: string): string {
  const [, pagina, token = ''] = path.split('/');
  return pagina === 'verificar' ? token : '';
}

/**
 * Pregunta a la API por el estado **actual** del carnet. Un 404 (código mal formado) se muestra
 * como «Membresía no activa», sin distinguirlo de los demás casos (FR-026).
 */
export async function comprobar(token: string, pedir: typeof fetch = fetch): Promise<EstadoVerificacion> {
  try {
    const r = await pedir(`/api/area/verificar/${encodeURIComponent(token)}`, {
      credentials: 'omit',
      cache: 'no-store',
      referrerPolicy: 'no-referrer',
      headers: { Accept: 'application/json' },
    });
    if (r.status === 429) {
      const segundos = Number.parseInt(r.headers.get('Retry-After') ?? '', 10);
      return { tipo: 'limite', minutos: Math.max(1, Math.ceil((segundos > 0 ? segundos : 60) / 60)) };
    }
    if (r.status === 404) return { tipo: 'no_activo' };
    if (!r.ok) return { tipo: 'error' };
    const cuerpo: unknown = await r.json();
    if (cuerpo && typeof cuerpo === 'object') {
      const v = cuerpo as Record<string, unknown>;
      if (v.resultado === 'activo' && typeof v.titular === 'string' && typeof v.valido_hasta === 'string') return { tipo: 'activo', titular: v.titular, valido_hasta: v.valido_hasta };
      if (v.resultado === 'no_activo') return { tipo: 'no_activo' };
    }
    return { tipo: 'error' };
  } catch {
    return { tipo: 'error' };
  }
}

const ICONOS = { carga: LoaderCircle, activo: Check, no_activo: X, error: CircleAlert, limite: Clock } as const;

function Resultado({ estado }: { estado: EstadoVerificacion }) {
  const t = TEXTOS_VERIFICADOR;
  switch (estado.tipo) {
    case 'carga':
      return <h1 id="verificador-titulo">{t.comprobando}</h1>;
    case 'activo':
      return (
        <>
          <h1 id="verificador-titulo">{t.activo}</h1>
          <p className="area-verificador-asociacion">{t.asociacion}</p>
          <dl className="area-verificador-datos">
            <div>
              <dt>{t.titular}</dt>
              <dd>{estado.titular}</dd>
            </div>
            <div>
              <dt>{t.validaHasta}</dt>
              <dd>
                <time dateTime={estado.valido_hasta}>{fechaHoraPeninsular(estado.valido_hasta)}</time>
              </dd>
            </div>
          </dl>
        </>
      );
    case 'no_activo':
      return (
        <>
          <h1 id="verificador-titulo">{t.noActivo}</h1>
          <p>{t.noActivoTexto}</p>
        </>
      );
    case 'error':
      return (
        <>
          <h1 id="verificador-titulo">{t.error}</h1>
          <p>{t.errorTexto}</p>
        </>
      );
    case 'limite':
      return (
        <>
          <h1 id="verificador-titulo">{t.limite}</h1>
          <p>{textoLimite(estado.minutos)}</p>
        </>
      );
  }
}

/** Marcado del verificador en cada estado, sin efectos (se prueba con `renderToStaticMarkup`). */
export function VistaVerificador({ estado, onReintentar }: { estado: EstadoVerificacion; onReintentar?: () => void }) {
  const Icono = ICONOS[estado.tipo];
  return (
    <div className="area-verificador">
      <header className="area-verificador-cabecera">
        <span className="area-verificador-logo">
          <LogoImg en="cabecera" />
        </span>
      </header>
      <main id="contenido" className="area-verificador-cuerpo">
        <section className={`area-verificador-tarjeta area-verificador-${estado.tipo}`} aria-labelledby="verificador-titulo">
          <div className="area-verificador-resultado" role="status" aria-busy={estado.tipo === 'carga' ? true : undefined}>
            <span className="area-verificador-icono" aria-hidden="true">
              <Icono />
            </span>
            <Resultado estado={estado} />
          </div>
          {estado.tipo === 'error' && (
            <button type="button" className="button secondary area-verificador-reintentar" onClick={onReintentar}>
              {TEXTOS_VERIFICADOR.reintentar}
            </button>
          )}
          <a className="button area-verificador-web" href="/">
            {TEXTOS_VERIFICADOR.web}
          </a>
        </section>
      </main>
    </div>
  );
}

export default function Verificador({ path }: { path: string }) {
  const token = tokenDeRuta(path);
  const [estado, setEstado] = useState<EstadoVerificacion>({ tipo: 'carga' });
  const cargar = useCallback(() => {
    setEstado({ tipo: 'carga' });
    void comprobar(token).then(setEstado);
  }, [token]);
  useEffect(cargar, [cargar]);
  return <VistaVerificador estado={estado} onReintentar={cargar} />;
}
