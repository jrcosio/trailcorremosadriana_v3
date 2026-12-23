/** La descarga de un track con su espera y su error al lado (features 020 y 021). */
import { useState } from 'react';
import { Download } from 'lucide-react';
import { guardarArchivo } from '../lib/pasaporte';
import { pedirTrack, textoTamano, TEXTOS_QUEDADAS as T, type Track } from '../lib/quedadas';
import { falloDeRespuesta } from './SolicitudesVinculo';

export default function BotonTrack({ track, error: errorInicial = '', onSinSesion }: { track: Track; error?: string; onSinSesion?: () => void }) {
  const [estado, setEstado] = useState<'reposo' | 'preparando' | 'hecho'>('reposo');
  const [error, setError] = useState(errorInicial);

  async function descargar() {
    if (estado === 'preparando') return;
    setEstado('preparando');
    setError('');
    const r = await pedirTrack(track.id);
    if (r.tipo === 'ok') {
      guardarArchivo(r.datos, track.nombre);
      return setEstado('hecho');
    }
    if (r.tipo === 'sin_sesion') return onSinSesion?.();
    setEstado('reposo');
    setError(r.tipo === 'no_disponible' ? T.trackNoDisponible : falloDeRespuesta(r).mensaje);
  }

  return (
    <div className="area-descarga">
      <button type="button" className="button secondary" onClick={descargar} aria-disabled={estado === 'preparando' || undefined}>
        <Download size={16} aria-hidden="true" /> {estado === 'preparando' ? T.preparandoGpx : T.descargarGpx}
      </button>
      <small>
        {track.nombre} · {textoTamano(track.tamano)}
      </small>
      <span className="area-oculto" role="status">
        {estado === 'preparando' ? T.preparandoGpx : estado === 'hecho' ? T.gpxDescargado : ''}
      </span>
      {error && (
        <p className="area-error-campo" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
