/**
 * Área Peñasagra (feature 013, R18). Se carga bajo demanda desde `Site.tsx`, dentro de la cabecera
 * y el pie reales, y despacha por el segundo segmento de la ruta. Cada pantalla resuelve sus cinco
 * estados (FR-030). `GET /api/area/sesion` decide si el área está encendida (404 → apagada).
 */
import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { ChevronRight, Mountain } from 'lucide-react';
import '@/styles/area.css';
import Estado from './componentes/Estado';
import Destinos from './componentes/Destinos';
import { consultarSesion, type EstadoSesion } from './lib/sesion';
import { TEXTOS } from './lib/textos';

export type SesionArea = { estado: EstadoSesion | null | 'cargando'; recargar: () => void };

/** Estado de la sesión del área; `null` si el servidor no respondió. */
export function useSesionArea(): SesionArea {
  const [estado, setEstado] = useState<EstadoSesion | null | 'cargando'>('cargando');
  const recargar = useCallback(() => {
    setEstado('cargando');
    void consultarSesion().then(setEstado);
  }, []);
  useEffect(() => {
    recargar();
  }, [recargar]);
  return { estado, recargar };
}

export function CabeceraArea({ titulo, descripcion, miga }: { titulo: string; descripcion?: string; miga?: string }) {
  return (
    <div className="page-head area-head">
      <div className="container">
        <div className="breadcrumb">
          <a href="/">Inicio</a>
          <ChevronRight size={14} aria-hidden="true" />
          {miga ? (
            <>
              <a href="/area-penasagra">{TEXTOS.area}</a>
              <ChevronRight size={14} aria-hidden="true" />
              <span>{miga}</span>
            </>
          ) : (
            <span>{TEXTOS.area}</span>
          )}
        </div>
        <span className="eyebrow">ÁREA PEÑASAGRA</span>
        <h1>{titulo}</h1>
        {descripcion && <p>{descripcion}</p>}
      </div>
      <Mountain className="head-mountain" size={230} aria-hidden="true" />
    </div>
  );
}

export function CuerpoArea({ children, estrecho = false }: { children: ReactNode; estrecho?: boolean }) {
  return <section className={`container section area-cuerpo${estrecho ? ' area-estrecho' : ''}`}>{children}</section>;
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

function Inicio() {
  return (
    <>
      <CabeceraArea titulo={TEXTOS.area} descripcion={TEXTOS.presentacion} />
      <CuerpoArea>
        <Destinos />
      </CuerpoArea>
    </>
  );
}

const PANTALLAS: Record<string, () => ReactNode> = {
  '': () => <Inicio />,
  acceso: () => <Provisional titulo={TEXTOS.acceder} miga={TEXTOS.acceder} />,
  registro: () => <Provisional titulo={TEXTOS.crearCuenta} miga={TEXTOS.crearCuenta} />,
  verificacion: () => <Provisional titulo={TEXTOS.confirmaCorreo} miga="Verificación" />,
  recuperar: () => <Provisional titulo="Recuperar la contraseña" miga="Recuperar" />,
  perfil: () => <Provisional titulo="Mi perfil" miga="Mi perfil" />,
};

export default function Area({ path }: { path: string }) {
  const segmentos = path.replace(/\/+$/, '').split('/');
  const pantalla = segmentos.length <= 3 ? PANTALLAS[segmentos[2] ?? ''] : undefined;
  const { estado, recargar } = useSesionArea();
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
  return <>{pantalla()}</>;
}
