/**
 * El track GPX de un formulario (feature 020, US2; compartido con las rutas desde la 021): elegirlo,
 * subirlo en el momento, cambiarlo y quitarlo. El servidor lo guarda suelto hasta que se envía.
 */
import { useState, type ChangeEvent } from 'react';
import { Paperclip, Upload } from 'lucide-react';
import type { Resultado } from '../lib/api';
import { textoTamano, TEXTOS_QUEDADAS as T, TRACK_MAXIMO, type Track } from '../lib/quedadas';
import { Ayuda, descritoPor } from './Campo';
import { falloDeRespuesta } from './SolicitudesVinculo';

type Props<S extends Track> = {
  id: string;
  track: Track | null;
  error?: string;
  ayuda: string;
  /** Qué se dice al terminar de subirlo. */
  listo: string;
  onSubir: (archivo: File) => Promise<Resultado<S>>;
  onCambio: (track: S | null) => void;
  onError: (mensaje: string) => void;
  onSubiendo: (subiendo: boolean) => void;
  /** Mientras se copia el de una ruta: otro archivo a la vez lo pisaría. */
  bloqueado?: boolean;
};

export default function CampoTrack<S extends Track>({ id, track, error, ayuda, listo, onSubir, onCambio, onError, onSubiendo, bloqueado }: Props<S>) {
  const [estado, setEstado] = useState<'' | 'subiendo' | 'listo' | 'quitado'>('');

  async function alElegir(e: ChangeEvent<HTMLInputElement>) {
    const campo = e.currentTarget;
    const archivo = campo.files?.[0];
    // Vacío otra vez: elegir el mismo archivo tras un error también avisa.
    campo.value = '';
    if (!archivo || estado === 'subiendo') return;
    onError('');
    if (archivo.size > TRACK_MAXIMO) return onError(T.trackGrande);
    setEstado('subiendo');
    onSubiendo(true);
    const r = await onSubir(archivo);
    onSubiendo(false);
    setEstado(r.tipo === 'ok' ? 'listo' : '');
    if (r.tipo === 'ok') onCambio(r.datos);
    else onError(falloDeRespuesta(r).mensaje);
  }

  function quitar() {
    onCambio(null);
    onError('');
    setEstado('quitado');
    // El botón desaparece: el foco pasa a lo que queda en su sitio.
    document.getElementById(id)?.focus();
  }

  const aviso = estado === 'subiendo' ? T.subiendoTrack : estado === 'listo' ? listo : estado === 'quitado' ? T.trackQuitado : '';
  return (
    <div className="area-campo area-track">
      <span className="area-track-titulo" id={`${id}-titulo`}>
        {T.trackGpx} <span className="area-opcional">(opcional)</span>
      </span>
      {track && (
        <p className="area-track-archivo">
          <Paperclip size={16} aria-hidden="true" /> {track.nombre} <small>{textoTamano(track.tamano)}</small>
        </p>
      )}
      <div className="area-enlaces">
        {/* Sin `accept`: hay móviles que no reconocen «.gpx» y no dejarían elegirlo. Lo que vale es el contenido, y lo mira el servidor. */}
        <input id={id} className="area-oculto" type="file" disabled={bloqueado} aria-labelledby={`${id}-titulo ${id}-boton`} aria-invalid={error ? true : undefined} aria-describedby={descritoPor(id, true, Boolean(error))} onChange={alElegir} />
        <label id={`${id}-boton`} htmlFor={id} className="button secondary area-track-boton">
          <Upload size={16} aria-hidden="true" /> {track ? T.cambiarTrack : T.elegirTrack}
        </label>
        {track && (
          <button type="button" className="text-link" onClick={quitar}>
            {T.quitarTrack}
          </button>
        )}
      </div>
      <span className="area-track-estado" role="status">
        {aviso}
      </span>
      <Ayuda id={id} ayuda={ayuda} error={error} />
    </div>
  );
}
