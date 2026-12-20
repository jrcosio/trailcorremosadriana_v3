/**
 * Contraseña con «Mostrar/Ocultar» (feature 013, R18). El botón no envía el formulario y su
 * nombre accesible dice qué hará; el valor nunca sale de este campo.
 */
import { useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { Ayuda, descritoPor, type PropsCampo } from './Campo';

export default function CampoPassword({ id, etiqueta, error, ayuda, ...input }: Omit<PropsCampo, 'type' | 'opcional'>) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="area-campo">
      <label htmlFor={id}>{etiqueta}</label>
      <div className="password-input">
        <input id={id} type={visible ? 'text' : 'password'} aria-invalid={error ? true : undefined} aria-describedby={descritoPor(id, Boolean(ayuda), Boolean(error))} {...input} />
        <button type="button" aria-label={`${visible ? 'Ocultar' : 'Mostrar'} ${etiqueta.toLowerCase()}`} onClick={() => setVisible(!visible)}>
          {visible ? <EyeOff size={19} aria-hidden="true" /> : <Eye size={19} aria-hidden="true" />}
        </button>
      </div>
      <Ayuda id={id} ayuda={ayuda} error={error} />
    </div>
  );
}
