/**
 * Piezas comunes de las vistas del área en el panel (feature 013, US8, R20): carga de datos con
 * sus estados, error con reintento y paginación. Usan las clases del panel.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { Check, ChevronLeft, ChevronRight, LoaderCircle, RotateCw } from 'lucide-react';
import { pedirPanel, rangoPagina, type Pagina, type Resultado } from './lib/api';

export const SESION_CADUCADA_AQUI = 'Tu sesión ha caducado. Entra en el panel en otra pestaña y pulsa «Reintentar»: lo que has escrito sigue aquí.';

export type Carga<T> = { tipo: 'carga' } | { tipo: 'ok'; datos: T } | { tipo: 'error'; mensaje: string; noExiste?: boolean };

/**
 * Pide `url` cada vez que cambia y expone el estado. Una respuesta 401 llama a `onSinSesion` (el
 * panel vuelve al acceso); una respuesta que llega tarde, tras otra petición, se descarta.
 *
 * Con `onSinSesion` nulo se dice ahí mismo: lo que se pide junto a un formulario a medio escribir no
 * puede llevárselo por delante (feature 024, FR-040).
 */
export function useDatosPanel<T>(url: string, onSinSesion: (() => void) | null) {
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
    else if (r.tipo === 'sin_sesion' && sinSesion.current) sinSesion.current();
    else if (r.tipo === 'sin_sesion') setEstado({ tipo: 'error', mensaje: SESION_CADUCADA_AQUI });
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

/** Un filtro de un listado: su nombre no se ve, porque lo dice su primera opción. */
export function ListaFiltro({ nombre, valor, opciones, onCambiar }: { nombre: string; valor: string; opciones: readonly (readonly [string, string])[]; onCambiar: (valor: string) => void }) {
  return (
    <select aria-label={nombre} value={valor} onChange={(e) => onCambiar(e.target.value)}>
      {opciones.map(([v, t]) => (
        <option key={v} value={v}>
          {t}
        </option>
      ))}
    </select>
  );
}

/** Parámetros de la dirección actual (filtros enlazables desde el resumen y la ficha). */
export function parametrosIniciales(): URLSearchParams {
  return new URLSearchParams(typeof window === 'undefined' ? '' : window.location.search);
}

export type AvisoGuardado = { tipo: 'ok' | 'conflicto' | 'error'; texto: string };

/** El 409 de versión de la API; cualquier otro 409 dice su propio motivo. */
const CONFLICTO_VERSION = 'Otra persona ha modificado estos datos. Recarga la página antes de guardar.';

/** Qué se dice cuando no se ha podido guardar (feature 018, FR-007 y FR-018). */
export function avisoSinGuardar(r: Exclude<Resultado<unknown>, { tipo: 'ok' }>): AvisoGuardado {
  if (r.tipo === 'no_disponible') return { tipo: 'error', texto: 'Esto ya no existe.' };
  if (r.tipo === 'conflicto' && r.mensaje === CONFLICTO_VERSION) return { tipo: 'conflicto', texto: 'Otra persona ha guardado cambios mientras editabas. No se ha sobrescrito nada: recarga para ver los datos actuales y vuelve a hacer tus cambios.' };
  return { tipo: 'error', texto: r.mensaje };
}

/** Resultado de guardar, con el foco puesto en él y, ante un conflicto, el botón de recargar. */
export function AvisoGuardar({ aviso, onRecargar }: { aviso: AvisoGuardado | null; onRecargar: () => void }) {
  const caja = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (aviso) caja.current?.focus();
  }, [aviso]);
  return (
    <div ref={caja} tabIndex={-1} className="area-admin-aviso-accion">
      {aviso?.tipo === 'ok' && (
        <p className="success-message" role="status">
          <Check size={16} aria-hidden="true" /> {aviso.texto}
        </p>
      )}
      {aviso && aviso.tipo !== 'ok' && (
        <div className="error-message area-admin-error" role="alert">
          <span>{aviso.texto}</span>
          {aviso.tipo === 'conflicto' && (
            <button type="button" className="button secondary" onClick={onRecargar}>
              <RotateCw size={16} aria-hidden="true" /> Recargar los datos
            </button>
          )}
        </div>
      )}
    </div>
  );
}
