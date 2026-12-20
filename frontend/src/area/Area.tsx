/**
 * Área Peñasagra (feature 013, R18). Se carga bajo demanda desde `Site.tsx`, dentro de la cabecera
 * y el pie reales, y despacha por el segundo segmento de la ruta. Cada pantalla resuelve sus cinco
 * estados (FR-030). `GET /api/area/sesion` decide si el área está encendida (404 → apagada).
 */
import { useCallback, useEffect, useState, type ReactNode } from 'react';
import '@/styles/area.css';
import Estado from './componentes/Estado';
import Destinos from './componentes/Destinos';
import { CabeceraArea, CuerpoArea } from './componentes/Pagina';
import Registro from './pantallas/Registro';
import Verificacion from './pantallas/Verificacion';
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

const PANTALLAS: Record<string, (sesion: EstadoSesion) => ReactNode> = {
  '': () => <Inicio />,
  acceso: () => <Provisional titulo={TEXTOS.acceder} miga={TEXTOS.acceder} />,
  registro: (sesion) => <Registro condicionesPendientes={sesion.condicionesPendientes} />,
  verificacion: (sesion) => <Verificacion sesion={sesion} />,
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
  return <>{pantalla(estado)}</>;
}
