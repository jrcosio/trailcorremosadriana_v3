/**
 * Biblioteca de rutas en el panel (feature 021 · US5; contracts/rutas.openapi.yaml): tipos, filtros
 * de la dirección y peticiones. El formulario, el selector y los formatos son los del área.
 */
import { useEffect, useMemo, useRef } from 'react';
import { cuerpoArchivo, type Dificultad, type Track } from '@/area/lib/quedadas';
import { esDificultad, esTramo, POR_PAGINA_SELECTOR, type CuerpoRuta, type EstadoRuta, type FuenteRutas, type PaginaRutas, type RutaDetalle, type RutaElegible, type RutaFila, type Tramo, type TrackSubido } from '@/area/lib/rutas';
import { consulta, enviarPanel, pedirPanel, type Resultado } from './api';
import { API_ARCHIVOS, BUSQUEDA_MAX, desplazamientoDe, type Organizador } from './quedadas';

export const RUTA_RUTAS = '/admin/area-penasagra/rutas';
export const RUTA_CREAR = `${RUTA_RUTAS}/nueva`;
export const rutaDeRuta = (id: number) => `${RUTA_RUTAS}/${id}`;
export const API_RUTAS = '/api/admin/area/rutas';

/** `autor` nulo: la administración. En el panel sale con su nombre completo (FR-030). */
export type RutaFilaPanel = RutaFila & { autor: Organizador | null };
export type RutaPanel = RutaDetalle & { autor: Organizador | null; version: number; creado_en: string; actualizado_en: string };

export const ESTADOS_RUTA: Record<EstadoRuta, string> = { publicada: 'Publicada', retirada: 'Retirada' };
export const claseEstadoRuta = (e: EstadoRuta) => (e === 'publicada' ? 'published' : 'draft');

export const FILTRO_ESTADO: readonly [string, string][] = [
  ['', 'Publicadas'],
  ['retiradas', 'Retiradas'],
  ['todas', 'Todas'],
];

export type FiltrosPanel = { q: string; estado: string; dificultad: Dificultad | ''; distancia: Tramo | ''; desplazamiento: number };

/** «Publicadas» es el valor de partida; lo que no se reconoce no filtra. */
export function filtrosRutasDeUrl(busqueda: string | URLSearchParams): FiltrosPanel {
  const p = new URLSearchParams(busqueda);
  const estado = p.get('estado') ?? '';
  const dificultad = p.get('dificultad');
  const distancia = p.get('distancia');
  return {
    q: (p.get('q') ?? '').slice(0, BUSQUEDA_MAX),
    estado: FILTRO_ESTADO.some(([v]) => v === estado) ? estado : '',
    dificultad: esDificultad(dificultad) ? dificultad : '',
    distancia: esTramo(distancia) ? distancia : '',
    desplazamiento: desplazamientoDe(p),
  };
}

export function parametrosRutas(f: FiltrosPanel): Record<string, string | number> {
  return { q: f.q.trim(), estado: f.estado, dificultad: f.dificultad, distancia: f.distancia, desplazamiento: f.desplazamiento || '' };
}

export function urlDeRutas(f: FiltrosPanel): string {
  return RUTA_RUTAS + consulta(parametrosRutas(f));
}

export function crearRuta(cuerpo: CuerpoRuta): Promise<Resultado<RutaPanel>> {
  return enviarPanel(API_RUTAS, cuerpo);
}

export function editarRuta(r: Pick<RutaPanel, 'id' | 'version'>, cuerpo: CuerpoRuta): Promise<Resultado<RutaPanel>> {
  return enviarPanel(`${API_RUTAS}/${r.id}`, { ...cuerpo, version: r.version }, 'PATCH');
}

export function cambiarEstadoRuta(r: Pick<RutaPanel, 'id' | 'version'>, accion: 'retirar' | 'publicar'): Promise<Resultado<RutaPanel>> {
  return enviarPanel(`${API_RUTAS}/${r.id}/${accion}`, { version: r.version });
}

export function subirTrackDeRuta(archivo: File): Promise<Resultado<TrackSubido>> {
  return pedirPanel(`${API_ARCHIVOS}?para=ruta`, cuerpoArchivo(archivo));
}

/** Las publicadas, para elegir una en una quedada. Sin sesión, el panel vuelve a su acceso. */
export function useRutasDelPanel(onSinSesion: () => void): FuenteRutas {
  const sinSesion = useRef(onSinSesion);
  useEffect(() => {
    sinSesion.current = onSinSesion;
  }, [onSinSesion]);
  return useMemo(() => {
    async function avisando<T>(peticion: Promise<Resultado<T>>) {
      const r = await peticion;
      if (r.tipo === 'sin_sesion') sinSesion.current();
      return r;
    }
    return {
      listar: ({ dificultad, distancia }, desplazamiento) => avisando(pedirPanel<PaginaRutas>(API_RUTAS + consulta({ dificultad, distancia, limite: POR_PAGINA_SELECTOR, desplazamiento: desplazamiento || '' }))),
      ver: (id) => avisando(pedirPanel<RutaElegible>(`${API_RUTAS}/${id}`)),
      copiarTrack: (id) => avisando(enviarPanel<Track>(`${API_RUTAS}/${id}/copiar-track`)),
    };
  }, []);
}
