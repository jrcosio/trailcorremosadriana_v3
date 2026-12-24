/**
 * Cabecera y cuerpo de las páginas del área (feature 013, R18): la cabecera de página de la web
 * (`.page-head`, miga de pan y montaña decorativa) y una sección con el ancho del contenedor.
 */
import type { ReactNode } from 'react';
import { ChevronRight, Mountain } from 'lucide-react';
import { TEXTOS } from '../lib/textos';
import { AvisoPausa } from './Modulo';

export function CabeceraArea({ titulo, descripcion, miga }: { titulo: string; descripcion?: string; miga?: string }) {
  return (
    <div className="page-head area-head">
      <div className="container">
        <div className="breadcrumb">
          <a href="/">Inicio</a>
          <ChevronRight size={14} aria-hidden="true" />
          {miga ? (
            <>
              <a href="/area-penasagra">{TEXTOS.area}</a>
              <ChevronRight size={14} aria-hidden="true" />
              <span>{miga}</span>
            </>
          ) : (
            <span>{TEXTOS.area}</span>
          )}
        </div>
        <span className="eyebrow">ÁREA PEÑASAGRA</span>
        <h1>{titulo}</h1>
        {descripcion && <p>{descripcion}</p>}
      </div>
      <Mountain className="head-mountain" size={230} aria-hidden="true" />
    </div>
  );
}

export function CuerpoArea({ children, estrecho = false }: { children: ReactNode; estrecho?: boolean }) {
  return (
    <section className={`container section area-cuerpo${estrecho ? ' area-estrecho' : ''}`}>
      <AvisoPausa />
      {children}
    </section>
  );
}

/** Error general de un formulario (no ligado a un campo), anunciado al aparecer. */
export function ErrorFormulario({ mensaje }: { mensaje: string }) {
  return mensaje ? (
    <p className="error-message area-error-formulario" role="alert">
      {mensaje}
    </p>
  ) : null;
}
