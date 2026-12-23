/** La descarga de un track con su espera y su error al lado (features 020 y 021). */
import { pedirTrack, TEXTOS_QUEDADAS as T, type Track } from '../lib/quedadas';
import BotonArchivo from './BotonArchivo';

const TEXTOS = { descargar: T.descargarGpx, preparando: T.preparandoGpx, descargado: T.gpxDescargado, noDisponible: T.trackNoDisponible };

export default function BotonTrack({ track, error, onSinSesion }: { track: Track; error?: string; onSinSesion?: () => void }) {
  return <BotonArchivo archivo={track} textos={TEXTOS} pedir={() => pedirTrack(track.id)} error={error} onSinSesion={onSinSesion} />;
}
