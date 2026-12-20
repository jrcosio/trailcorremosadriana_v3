/**
 * Diálogo de confirmación del área (feature 013, FR-050, R18): atrapa el foco, se cierra con Esc
 * y devuelve el foco al elemento que lo abrió. Usa `.modal-backdrop` y `.confirm-modal` del panel.
 */
import { useEffect, useId, useRef, type ReactNode } from 'react';

const ENFOCABLES = 'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';

/** Índice del siguiente elemento con Tab (o Mayús+Tab), dando la vuelta; -1 si no hay ninguno. */
export function siguienteFoco(actual: number, total: number, atras: boolean): number {
  if (total <= 0) return -1;
  if (actual < 0) return atras ? total - 1 : 0;
  return (actual + (atras ? -1 : 1) + total) % total;
}

type Props = {
  abierto: boolean;
  titulo: string;
  onCerrar: () => void;
  children: ReactNode;
};

export default function Dialogo({ abierto, titulo, onCerrar, children }: Props) {
  const idTitulo = useId();
  const caja = useRef<HTMLElement | null>(null);
  const cerrar = useRef(onCerrar);
  useEffect(() => {
    cerrar.current = onCerrar;
  }, [onCerrar]);

  useEffect(() => {
    if (!abierto) return;
    const origen = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const enfocables = () => [...(caja.current?.querySelectorAll<HTMLElement>(ENFOCABLES) ?? [])];
    (enfocables()[0] ?? caja.current)?.focus();
    const alPulsar = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        cerrar.current();
        return;
      }
      if (e.key !== 'Tab') return;
      const lista = enfocables();
      const i = siguienteFoco(lista.indexOf(document.activeElement as HTMLElement), lista.length, e.shiftKey);
      if (i < 0) return;
      e.preventDefault();
      lista[i].focus();
    };
    document.addEventListener('keydown', alPulsar);
    return () => {
      document.removeEventListener('keydown', alPulsar);
      origen?.focus();
    };
  }, [abierto]);

  if (!abierto) return null;
  return (
    <div className="modal-backdrop">
      <section ref={caja} className="confirm-modal area-dialogo" role="dialog" aria-modal="true" aria-labelledby={idTitulo} tabIndex={-1}>
        <h2 id={idTitulo}>{titulo}</h2>
        {children}
      </section>
    </div>
  );
}
