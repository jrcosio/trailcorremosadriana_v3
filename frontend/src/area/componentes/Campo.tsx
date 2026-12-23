/**
 * Campo de formulario del área (feature 013, R18, FR-050): etiqueta asociada, ayuda y error
 * anunciados con `aria-describedby`, y `aria-invalid` cuando el valor no es válido.
 */
import type { InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from 'react';

export type PropsCampo = Omit<InputHTMLAttributes<HTMLInputElement>, 'id'> & {
  id: string;
  etiqueta: string;
  error?: string | null;
  ayuda?: ReactNode;
  opcional?: boolean;
};

/** Ids de la ayuda y del error que describen el campo, en orden de lectura. */
export function descritoPor(id: string, ayuda: boolean, error: boolean): string | undefined {
  const ids = [ayuda ? `${id}-ayuda` : '', error ? `${id}-error` : ''].filter(Boolean);
  return ids.length ? ids.join(' ') : undefined;
}

export function Ayuda({ id, ayuda, error }: { id: string; ayuda?: ReactNode; error?: string | null }) {
  return (
    <>
      {ayuda && <span id={`${id}-ayuda`} className="form-help">{ayuda}</span>}
      {error && <span id={`${id}-error`} className="area-error-campo">{error}</span>}
    </>
  );
}

export default function Campo({ id, etiqueta, error, ayuda, opcional, ...input }: PropsCampo) {
  return (
    <div className="area-campo">
      <label htmlFor={id}>
        {etiqueta}
        {opcional && <span className="area-opcional"> (opcional)</span>}
      </label>
      <input id={id} aria-invalid={error ? true : undefined} aria-describedby={descritoPor(id, Boolean(ayuda), Boolean(error))} {...input} />
      <Ayuda id={id} ayuda={ayuda} error={error} />
    </div>
  );
}

type PropsCasilla = Omit<InputHTMLAttributes<HTMLInputElement>, 'id' | 'type'> & {
  id: string;
  etiqueta: ReactNode;
  error?: string | null;
  ayuda?: ReactNode;
};

/** Casilla con su texto como etiqueta (aceptación, preferencias), con ayuda y error anunciados. */
export function Casilla({ id, etiqueta, error, ayuda, ...input }: PropsCasilla) {
  return (
    <div className="area-casilla">
      <label htmlFor={id} className="area-casilla-etiqueta">
        <input id={id} type="checkbox" aria-invalid={error ? true : undefined} aria-describedby={descritoPor(id, Boolean(ayuda), Boolean(error))} {...input} />
        <span>{etiqueta}</span>
      </label>
      <Ayuda id={id} ayuda={ayuda} error={error} />
    </div>
  );
}

type PropsSelector = Omit<SelectHTMLAttributes<HTMLSelectElement>, 'id'> & {
  id: string;
  etiqueta: string;
  error?: string | null;
  ayuda?: ReactNode;
  opcional?: boolean;
  children: ReactNode;
};

/** Lista desplegable con su etiqueta, ayuda y error (tallas del perfil, US5). */
export function Selector({ id, etiqueta, error, ayuda, opcional, children, ...select }: PropsSelector) {
  return (
    <div className="area-campo">
      <label htmlFor={id}>
        {etiqueta}
        {opcional && <span className="area-opcional"> (opcional)</span>}
      </label>
      <select id={id} aria-invalid={error ? true : undefined} aria-describedby={descritoPor(id, Boolean(ayuda), Boolean(error))} {...select}>
        {children}
      </select>
      <Ayuda id={id} ayuda={ayuda} error={error} />
    </div>
  );
}

/** Una parte de un formulario largo, con su título (quedadas y rutas). */
export function Grupo({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <fieldset className="area-grupo area-quedada-grupo">
      <legend>{titulo}</legend>
      {children}
    </fieldset>
  );
}

type PropsAreaTexto = Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, 'id'> & {
  id: string;
  etiqueta: string;
  error?: string | null;
  ayuda?: ReactNode;
  opcional?: boolean;
};

/** Texto de varias líneas con su etiqueta, ayuda y error (Pasaporte, feature 019). */
export function AreaTexto({ id, etiqueta, error, ayuda, opcional, ...area }: PropsAreaTexto) {
  return (
    <div className="area-campo">
      <label htmlFor={id}>
        {etiqueta}
        {opcional && <span className="area-opcional"> (opcional)</span>}
      </label>
      <textarea id={id} aria-invalid={error ? true : undefined} aria-describedby={descritoPor(id, Boolean(ayuda), Boolean(error))} {...area} />
      <Ayuda id={id} ayuda={ayuda} error={error} />
    </div>
  );
}
