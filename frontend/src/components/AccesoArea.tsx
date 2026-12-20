/**
 * Acceso al Área Peñasagra en la cabecera de la web (feature 013, US7, decisión P18; research R19
 * y A-010 en `ajustes.css`).
 *
 * - Por encima de 1000 px, botón secundario entre la navegación y «INSCRIPCIONES» (`.nav-area`).
 *   En los anchos sin hueco para el texto se queda en su forma compacta, con el icono; su nombre
 *   accesible es siempre el rótulo.
 * - Hasta 1000 px, enlace al final del desplegable (`.nav-area-movil`); la barra no cambia.
 * - «Mi área» con sesión de corredor; «Área Peñasagra» sin ella.
 * - Con el área apagada, o mientras no se sabe, no se pinta nada: la cabecera queda como antes.
 *
 * Cada enlace de la web recarga la página, así que el estado conocido se pinta al instante desde la
 * pista de `localStorage` y se confirma con `GET /api/area/sesion` (404 = apagada).
 */
import { useEffect, useState } from 'react';
import { CircleUserRound } from 'lucide-react';
import { INICIO_AREA } from '@/area/lib/destino';
import { ROTULO_AREA, ROTULO_MI_AREA } from '@/area/lib/rotulos';
import { almacenLocal, CLAVE_PISTA, consultarSesion, escucharPista, leerPista, type Pista } from '@/area/lib/sesion';

export function usePistaArea(): Pista | null {
  const [pista, setPista] = useState<Pista | null>(() => leerPista(almacenLocal()));
  useEffect(() => {
    let vivo = true;
    const releer = () => {
      if (vivo) setPista(leerPista(almacenLocal()));
    };
    // Otra pestaña entra o sale: el evento `storage` solo llega a las demás pestañas.
    const deOtraPestana = (e: StorageEvent) => {
      if (e.key === CLAVE_PISTA) releer();
    };
    const dejar = escucharPista(releer);
    window.addEventListener('storage', deOtraPestana);
    // Sin respuesta (red caída) se conserva la pista: no se quita un acceso que ya se mostraba.
    void consultarSesion().then((estado) => {
      if (vivo && estado) setPista({ activa: estado.activa, autenticada: estado.autenticada });
    });
    return () => {
      vivo = false;
      dejar();
      window.removeEventListener('storage', deOtraPestana);
    };
  }, []);
  return pista;
}

export function rotuloArea(pista: Pista): string {
  return pista.autenticada ? ROTULO_MI_AREA : ROTULO_AREA;
}

/** Botón de escritorio, entre `<nav>` y «INSCRIPCIONES». */
export function AccesoArea({ pista }: { pista: Pista | null }) {
  if (!pista?.activa) return null;
  const rotulo = rotuloArea(pista);
  return (
    <a className="nav-area" href={INICIO_AREA} aria-label={rotulo} title={rotulo}>
      <CircleUserRound aria-hidden="true" />
      <span>{rotulo}</span>
    </a>
  );
}

/** Enlace del desplegable (hasta 1000 px), al final de `<nav>`. */
export function AccesoAreaMovil({ pista, activo = false }: { pista: Pista | null; activo?: boolean }) {
  if (!pista?.activa) return null;
  return (
    <a className={activo ? 'nav-area-movil active' : 'nav-area-movil'} href={INICIO_AREA}>
      <CircleUserRound size={16} aria-hidden="true" /> {rotuloArea(pista)}
    </a>
  );
}
