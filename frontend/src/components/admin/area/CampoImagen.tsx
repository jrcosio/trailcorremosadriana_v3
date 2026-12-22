/**
 * Imagen que se sube a la mediateca (feature 018, FR-033): el logotipo de una empresa o la foto de
 * una ventaja. Usa la subida y las clases del resto del panel. El tipo se mira antes de enviar; lo
 * que decide es la comprobación del servidor.
 */
import { useState, type ReactNode } from 'react';
import { Upload, X } from 'lucide-react';
import { Ayuda, descritoPor } from '@/area/componentes/Campo';
import { pedirPanel } from './lib/api';

export const TIPOS_IMAGEN = ['image/jpeg', 'image/png', 'image/webp'];
export const ERROR_TIPO = 'Elige una imagen JPG, PNG o WebP.';
/** La subida es la de todo el panel y, al rechazar un tipo, ofrece también PDF y GPX: aquí no valen. */
export const errorDeSubida = (mensaje: string) => (mensaje.includes('GPX') ? ERROR_TIPO : mensaje);

type Props = {
  id: string;
  etiqueta: string;
  valor: string;
  error?: string | null;
  ayuda?: ReactNode;
  opcional?: boolean;
  onCambio: (url: string) => void;
  /** El formulario no se envía con una imagen a medio subir: se guardaría sin ella. */
  onSubiendo: (subiendo: boolean) => void;
  onSinSesion: () => void;
};

export default function CampoImagen({ id, etiqueta, valor, error, ayuda, opcional = false, onCambio, onSubiendo, onSinSesion }: Props) {
  const [subiendo, setSubiendo] = useState(false);
  const [fallo, setFallo] = useState<string | null>(null);
  const mensaje = fallo ?? error;

  async function subir(entrada: HTMLInputElement) {
    const archivo = entrada.files?.[0];
    // Se vacía para poder elegir otra vez el mismo archivo tras un fallo.
    entrada.value = '';
    if (!archivo) return;
    if (!TIPOS_IMAGEN.includes(archivo.type)) {
      setFallo(ERROR_TIPO);
      return;
    }
    setFallo(null);
    setSubiendo(true);
    onSubiendo(true);
    const cuerpo = new FormData();
    cuerpo.set('file', archivo);
    const r = await pedirPanel<{ url: string }>('/api/upload', { method: 'POST', body: cuerpo });
    setSubiendo(false);
    onSubiendo(false);
    if (r.tipo === 'ok') onCambio(r.datos.url);
    else if (r.tipo === 'sin_sesion') onSinSesion();
    else setFallo('mensaje' in r ? errorDeSubida(r.mensaje) : 'No se ha podido subir la imagen.');
  }

  return (
    <div className="area-campo upload-field area-admin-imagen">
      <label htmlFor={id}>
        {etiqueta}
        {opcional && <span className="area-opcional"> (opcional)</span>}
      </label>
      {valor && <img className="upload-preview" src={valor} alt="Vista previa de la imagen" />}
      <div className="upload-zone">
        <Upload size={23} aria-hidden="true" />
        <strong>{subiendo ? 'Subiendo…' : valor ? 'Cambiar la imagen' : 'Seleccionar archivo'}</strong>
        <small>JPG, PNG o WebP · Máximo 10 MB</small>
        <input id={id} type="file" accept={TIPOS_IMAGEN.join(',')} disabled={subiendo} aria-invalid={mensaje ? true : undefined} aria-describedby={descritoPor(id, Boolean(ayuda), Boolean(mensaje))} onChange={(e) => void subir(e.target)} />
      </div>
      {opcional && valor && (
        <button type="button" className="area-admin-resolver" onClick={() => onCambio('')}>
          <X size={15} aria-hidden="true" /> Quitar la imagen
        </button>
      )}
      <Ayuda id={id} ayuda={ayuda} error={mensaje} />
    </div>
  );
}
