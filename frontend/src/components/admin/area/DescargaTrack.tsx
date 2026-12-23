/** La descarga de un track desde el panel, con su espera y su error (features 020 y 021). */
import { useState } from 'react';
import { Download } from 'lucide-react';
import { guardarArchivo } from '@/area/lib/pasaporte';
import { textoTamano, TEXTOS_QUEDADAS as T, type Track } from '@/area/lib/quedadas';
import { pedirTrack } from './lib/quedadas';

export default function DescargaTrack({ track, onSinSesion }: { track: Track; onSinSesion: () => void }) {
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  async function descargar() {
    if (ocupado) return;
    setOcupado(true);
    setError('');
    const r = await pedirTrack(track.id);
    setOcupado(false);
    if (r.tipo === 'ok') guardarArchivo(r.datos, track.nombre);
    else if (r.tipo === 'sin_sesion') onSinSesion();
    else setError(r.tipo === 'no_disponible' ? T.trackNoDisponible : r.mensaje);
  }
  return (
    <>
      <button type="button" className="button secondary" onClick={descargar} aria-disabled={ocupado || undefined}>
        <Download size={17} aria-hidden="true" /> {ocupado ? T.preparandoGpx : T.descargarGpx}
      </button>
      <p>
        {track.nombre} · {textoTamano(track.tamano)}
      </p>
      {error && (
        <p className="area-error-campo" role="alert">
          {error}
        </p>
      )}
    </>
  );
}
