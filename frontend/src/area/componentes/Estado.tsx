/**
 * Los cinco estados de cada pantalla del área (feature 013, FR-030, BASE_COMUN §8): vacío, carga,
 * error recuperable con «Reintentar», sesión caducada (vuelve a esta misma pantalla al entrar) y
 * acceso denegado. Los mensajes se anuncian con `role="status"` o `role="alert"`.
 */
import type { ReactNode } from 'react';
import { CircleAlert, Inbox, LoaderCircle, LockKeyhole, ShieldAlert } from 'lucide-react';
import { rutaAcceso } from '../lib/destino';
import { TEXTOS } from '../lib/textos';

export type TipoEstado = 'vacio' | 'carga' | 'error' | 'sesion_caducada' | 'denegado';

type Props = {
  tipo: TipoEstado;
  titulo?: string;
  mensaje?: string;
  /** Ruta a la que volver tras entrar de nuevo (sesión caducada). */
  destino?: string;
  onReintentar?: () => void;
  children?: ReactNode;
};

const ICONOS = { vacio: Inbox, carga: LoaderCircle, error: CircleAlert, sesion_caducada: LockKeyhole, denegado: ShieldAlert } as const;

const TITULOS: Record<TipoEstado, string> = {
  vacio: 'Todavía no hay nada aquí.',
  carga: TEXTOS.cargando,
  error: 'No se ha podido cargar esta sección.',
  sesion_caducada: TEXTOS.sesionCaducada,
  denegado: 'No tienes acceso a esta sección.',
};

export default function Estado({ tipo, titulo, mensaje, destino, onReintentar, children }: Props) {
  const Icono = ICONOS[tipo];
  const alerta = tipo === 'error' || tipo === 'sesion_caducada' || tipo === 'denegado';
  const texto = mensaje ?? (tipo === 'sesion_caducada' ? TEXTOS.sesionCaducadaTexto : undefined);
  return (
    <div className={`empty-state area-estado area-estado-${tipo}`} role={alerta ? 'alert' : 'status'} aria-busy={tipo === 'carga' ? true : undefined}>
      <Icono aria-hidden="true" />
      <h2>{titulo ?? TITULOS[tipo]}</h2>
      {texto && <p>{texto}</p>}
      {tipo === 'error' && onReintentar && (
        <button type="button" className="button secondary" onClick={onReintentar}>
          {TEXTOS.reintentar}
        </button>
      )}
      {tipo === 'sesion_caducada' && (
        <a className="button" href={rutaAcceso(destino)}>
          {TEXTOS.volverAEntrar}
        </a>
      )}
      {children}
    </div>
  );
}
