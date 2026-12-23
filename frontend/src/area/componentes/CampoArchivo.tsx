/**
 * Un archivo de un formulario (features 020, 021 y 023): elegirlo, subirlo en el momento, cambiarlo y
 * quitarlo. El servidor lo guarda suelto hasta que se envía el formulario; qué se admite lo mira él.
 */
import { useState, type ChangeEvent, type ReactNode } from 'react';
import { Paperclip, Upload } from 'lucide-react';
import type { Resultado } from '../lib/api';
import { textoTamano } from '../lib/quedadas';
import { Ayuda, descritoPor } from './Campo';
import { falloDeRespuesta } from './SolicitudesVinculo';

export type TextosArchivo = { titulo: string; elegir: string; cambiar: string; quitar: string; subiendo: string; listo: string; quitado: string; grande: string };

export type PropsArchivo<S> = {
  id: string;
  textos: TextosArchivo;
  /** Lo que hay elegido, como se ve; nulo si no hay nada. */
  elegido: ReactNode;
  maximo: number;
  /** Solo si los móviles reconocen ese tipo: si no, no dejarían elegirlo. */
  accept?: string;
  error?: string;
  ayuda: string;
  onSubir: (archivo: File) => Promise<Resultado<S>>;
  onCambio: (subido: S | null) => void;
  onError: (mensaje: string) => void;
  onSubiendo: (subiendo: boolean) => void;
  bloqueado?: boolean;
};

export function NombreArchivo({ nombre, tamano }: { nombre: string; tamano: number }) {
  return (
    <p className="area-track-archivo">
      <Paperclip size={16} aria-hidden="true" /> {nombre} <small>{textoTamano(tamano)}</small>
    </p>
  );
}

export default function CampoArchivo<S>({ id, textos: T, elegido, maximo, accept, error, ayuda, onSubir, onCambio, onError, onSubiendo, bloqueado }: PropsArchivo<S>) {
  const [estado, setEstado] = useState<'' | 'subiendo' | 'listo' | 'quitado'>('');

  async function alElegir(e: ChangeEvent<HTMLInputElement>) {
    const campo = e.currentTarget;
    const archivo = campo.files?.[0];
    // Vacío otra vez: elegir el mismo archivo tras un error también avisa.
    campo.value = '';
    if (!archivo || estado === 'subiendo') return;
    onError('');
    if (archivo.size > maximo) return onError(T.grande);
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

  const aviso = estado === 'subiendo' ? T.subiendo : estado === 'listo' ? T.listo : estado === 'quitado' ? T.quitado : '';
  return (
    <div className="area-campo area-track">
      <span className="area-track-titulo" id={`${id}-titulo`}>
        {T.titulo} <span className="area-opcional">(opcional)</span>
      </span>
      {elegido}
      <div className="area-enlaces">
        <input id={id} className="area-oculto" type="file" accept={accept} disabled={bloqueado} aria-labelledby={`${id}-titulo ${id}-boton`} aria-invalid={error ? true : undefined} aria-describedby={descritoPor(id, true, Boolean(error))} onChange={alElegir} />
        <label id={`${id}-boton`} htmlFor={id} className="button secondary area-track-boton">
          <Upload size={16} aria-hidden="true" /> {elegido ? T.cambiar : T.elegir}
        </label>
        {elegido && (
          <button type="button" className="text-link" onClick={quitar}>
            {T.quitar}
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
