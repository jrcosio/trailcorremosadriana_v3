/**
 * Piezas comunes de las vistas del área en el panel (feature 013, US8, R20): carga de datos con
 * sus estados, error con reintento y paginación. Usan las clases del panel.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, LoaderCircle, RotateCw } from 'lucide-react';
import { pedirPanel, rangoPagina, type Pagina, type Resultado } from './lib/api';

export type Carga<T> = { tipo: 'carga' } | { tipo: 'ok'; datos: T } | { tipo: 'error'; mensaje: string; noExiste?: boolean };

/**
 * Pide `url` cada vez que cambia y expone el estado. Una respuesta 401 llama a `onSinSesion` (el
 * panel vuelve al acceso); una respuesta que llega tarde, tras otra petición, se descarta.
 */
export function useDatosPanel<T>(url: string, onSinSesion: () => void) {
  const [estado, setEstado] = useState<Carga<T>>({ tipo: 'carga' });
  const turno = useRef(0);
  const sinSesion = useRef(onSinSesion);
  useEffect(() => {
    sinSesion.current = onSinSesion;
  }, [onSinSesion]);

  const cargar = useCallback(async () => {
    const mio = ++turno.current;
    setEstado((e) => (e.tipo === 'ok' ? e : { tipo: 'carga' }));
    const r: Resultado<T> = await pedirPanel<T>(url);
    if (mio !== turno.current) return;
    if (r.tipo === 'ok') setEstado({ tipo: 'ok', datos: r.datos });
    else if (r.tipo === 'sin_sesion') sinSesion.current();
    else if (r.tipo === 'no_disponible')
      setEstado({
        tipo: 'error',
        mensaje: 'No se encuentra lo que buscas.',
        noExiste: true,
      });
    else
      setEstado({
        tipo: 'error',
        mensaje: 'mensaje' in r ? r.mensaje : 'No se han podido cargar los datos.',
      });
  }, [url]);

  useEffect(() => {
    void cargar();
  }, [cargar]);

  return { estado, setEstado, cargar };
}

export function Cargando({ texto = 'Cargando…' }: { texto?: string }) {
  return (
    <section className="admin-card area-admin-cargando" role="status">
      <LoaderCircle className="spin" size={18} aria-hidden="true" /> {texto}
    </section>
  );
}

export function ErrorCarga({ mensaje, onReintentar }: { mensaje: string; onReintentar: () => void }) {
  return (
    <div className="error-message area-admin-error" role="alert">
      <span>{mensaje}</span>
      <button type="button" className="button secondary" onClick={onReintentar}>
        <RotateCw size={16} aria-hidden="true" /> Reintentar
      </button>
    </div>
  );
}

type PropsPaginacion = Pick<Pagina<unknown>, 'total' | 'limite' | 'desplazamiento'> & {
  mostrados: number;
  onCambiar: (desplazamiento: number) => void;
};

/** Rango visible y botones de página anterior y siguiente (el total viene de la API). */
export function Paginacion({ total, limite, desplazamiento, mostrados, onCambiar }: PropsPaginacion) {
  const hayAnterior = desplazamiento > 0;
  const haySiguiente = desplazamiento + mostrados < total;
  return (
    <nav className="area-admin-paginacion" aria-label="Páginas de resultados">
      <span className="table-total" aria-live="polite">
        {rangoPagina({ total, desplazamiento, mostrados })}
      </span>
      {(hayAnterior || haySiguiente) && (
        <div>
          <button type="button" className="button secondary" disabled={!hayAnterior} onClick={() => onCambiar(Math.max(0, desplazamiento - limite))}>
            <ChevronLeft size={16} aria-hidden="true" /> Anterior
          </button>
          <button type="button" className="button secondary" disabled={!haySiguiente} onClick={() => onCambiar(desplazamiento + limite)}>
            Siguiente <ChevronRight size={16} aria-hidden="true" />
          </button>
        </div>
      )}
    </nav>
  );
}

/** Parámetros de la dirección actual (filtros enlazables desde el resumen y la ficha). */
export function parametrosIniciales(): URLSearchParams {
  return new URLSearchParams(typeof window === 'undefined' ? '' : window.location.search);
}
