/** El track GPX de una quedada o de una ruta (features 020 y 021). */
import { TEXTOS_QUEDADAS as T, TRACK_MAXIMO, type Track } from '../lib/quedadas';
import CampoArchivo, { NombreArchivo, type PropsArchivo } from './CampoArchivo';

type Props<S extends Track> = Omit<PropsArchivo<S>, 'textos' | 'elegido' | 'maximo' | 'accept'> & {
  track: Track | null;
  /** Qué se dice al terminar de subirlo. */
  listo: string;
};

const TEXTOS = { titulo: T.trackGpx, elegir: T.elegirTrack, cambiar: T.cambiarTrack, quitar: T.quitarTrack, subiendo: T.subiendoTrack, quitado: T.trackQuitado, grande: T.trackGrande };

/** Sin `accept`: hay móviles que no reconocen «.gpx». `bloqueado`, mientras se copia el de una ruta. */
export default function CampoTrack<S extends Track>({ track, listo, ...props }: Props<S>) {
  return <CampoArchivo {...props} textos={{ ...TEXTOS, listo }} maximo={TRACK_MAXIMO} elegido={track && <NombreArchivo {...track} />} />;
}
