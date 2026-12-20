/**
 * Área Peñasagra (feature 013, R18). Se carga bajo demanda desde `Site.tsx`, dentro de la cabecera
 * y el pie reales, y despacha por el segundo segmento de la ruta. Cada pantalla resuelve sus cinco
 * estados (FR-030). `GET /api/area/sesion` decide si el área está encendida (404 → apagada).
 */
import { useCallback, useEffect, useState, type ReactNode } from 'react';
import '@/styles/area.css';
import Estado from './componentes/Estado';
import { CabeceraArea, CuerpoArea } from './componentes/Pagina';
import Acceso from './pantallas/Acceso';
import Inicio from './pantallas/Inicio';
import Registro from './pantallas/Registro';
import Verificacion from './pantallas/Verificacion';
import { destinoSeguro, INICIO_AREA, rutaAcceso } from './lib/destino';
import { almacenLocal, consultarSesion, leerPista, type EstadoSesion } from './lib/sesion';
import { TEXTOS } from './lib/textos';

export type SesionArea = { estado: EstadoSesion | null | 'cargando'; teniaSesion: boolean; recargar: () => void };

/**
 * Estado de la sesión del área; `null` si el servidor no respondió. `teniaSesion` dice si la
 * pista de la visita anterior la daba por abierta: así una página privada distingue «tu sesión ha
 * caducado» de «todavía no has entrado».
 */
export function useSesionArea(): SesionArea {
  const [teniaSesion] = useState(() => leerPista(almacenLocal())?.autenticada ?? false);
  const [estado, setEstado] = useState<EstadoSesion | null | 'cargando'>('cargando');
  const recargar = useCallback(() => {
    setEstado('cargando');
    void consultarSesion().then(setEstado);
  }, []);
  useEffect(() => {
    recargar();
  }, [recargar]);
  return { estado, teniaSesion, recargar };
}

/** Sin sesión en una página privada: a la de acceso, que devolverá aquí al entrar (FR-015). */
function IrAAcceso({ destino }: { destino: string }) {
  const href = rutaAcceso(destino);
  useEffect(() => window.location.replace(href), [href]);
  return (
    <CuerpoArea>
      <Estado tipo="carga" titulo={TEXTOS.llevandoAcceso}>
        <a className="text-link" href={href}>
          {TEXTOS.acceder}
        </a>
      </Estado>
    </CuerpoArea>
  );
}

/** Página privada abierta por una cuenta sin verificar (FR-010): acceso denegado con salida. */
export function ConfirmaAntes() {
  return (
    <CuerpoArea>
      <Estado tipo="denegado" titulo={TEXTOS.confirmaCorreo} mensaje={TEXTOS.confirmaParaSeguir}>
        <a className="button" href={INICIO_AREA}>
          {TEXTOS.irAMiArea}
        </a>
      </Estado>
    </CuerpoArea>
  );
}

/** Ruta del área desconocida: la misma respuesta que el resto de la web (Caddy ya da 404). */
function NoEncontrada() {
  return (
    <CuerpoArea>
      <Estado tipo="vacio" titulo="Este sendero no está en el mapa." mensaje="La página no existe o todavía no está publicada.">
        <a className="button" href="/">
          Volver al inicio
        </a>
      </Estado>
    </CuerpoArea>
  );
}

/** Pantalla provisional de un destino aún sin construir en esta fase de la feature. */
function Provisional({ titulo, miga }: { titulo: string; miga?: string }) {
  return (
    <>
      <CabeceraArea titulo={titulo} miga={miga} />
      <CuerpoArea>
        <Estado tipo="vacio" titulo={TEXTOS.disponibleProximamente} mensaje="Esta pantalla del área se está preparando." />
      </CuerpoArea>
    </>
  );
}

/**
 * Pantallas del área. `privada`: exige sesión (si no, a la página de acceso con el destino);
 * `verificada`: exige además el correo confirmado (si no, acceso denegado con salida al inicio).
 */
type Pantalla = { privada?: boolean; verificada?: boolean; mostrar: (sesion: EstadoSesion) => ReactNode };

/** `?destino=` de la página de acceso, validado (solo páginas del área). */
function destinoDeLaUrl(): string {
  return destinoSeguro(typeof window === 'undefined' ? null : new URLSearchParams(window.location.search).get('destino'));
}

const PANTALLAS: Record<string, Pantalla> = {
  '': { mostrar: (sesion) => <Inicio sesion={sesion} /> },
  acceso: { mostrar: (sesion) => <Acceso destino={destinoDeLaUrl()} sesion={sesion} /> },
  registro: { mostrar: (sesion) => <Registro condicionesPendientes={sesion.condicionesPendientes} /> },
  verificacion: { mostrar: (sesion) => <Verificacion sesion={sesion} /> },
  recuperar: { mostrar: () => <Provisional titulo="Recuperar la contraseña" miga="Recuperar" /> },
  perfil: { privada: true, verificada: true, mostrar: () => <Provisional titulo="Mi perfil" miga="Mi perfil" /> },
};

export default function Area({ path }: { path: string }) {
  const segmentos = path.replace(/\/+$/, '').split('/');
  const pantalla = segmentos.length <= 3 ? PANTALLAS[segmentos[2] ?? ''] : undefined;
  const { estado, teniaSesion, recargar } = useSesionArea();
  if (!pantalla) return <NoEncontrada />;
  if (estado === 'cargando')
    return (
      <CuerpoArea>
        <Estado tipo="carga" />
      </CuerpoArea>
    );
  if (estado === null)
    return (
      <CuerpoArea>
        <Estado tipo="error" mensaje="No se ha podido conectar con el servidor. Comprueba tu conexión y vuelve a intentarlo." onReintentar={recargar} />
      </CuerpoArea>
    );
  if (!estado.activa) return <NoEncontrada />;
  const ruta = segmentos.join('/') || INICIO_AREA;
  if (pantalla.privada && !estado.autenticada)
    return teniaSesion ? (
      <CuerpoArea>
        <Estado tipo="sesion_caducada" destino={ruta} />
      </CuerpoArea>
    ) : (
      <IrAAcceso destino={ruta} />
    );
  if (pantalla.verificada && !estado.cuenta?.verificada) return <ConfirmaAntes />;
  return <>{pantalla.mostrar(estado)}</>;
}
