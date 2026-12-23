/**
 * Acciones de un pago sin terminar (feature 015 · US6, decisión P26, research R11 y R17).
 *
 * - «Continuar el pago» vuelve a la misma página de Stripe del pago abierto, sin crear otro
 *   (FR-033). La dirección la da el servidor y solo se admite `https`.
 * - «Anularlo» pide confirmación en el `Dialogo` del área (foco atrapado y Esc). El servidor cierra
 *   antes la operación en Stripe y solo entonces la marca como anulada (FR-034). Si Stripe dice que
 *   ya se cobró, el pago vuelve confirmado; si no responde, el error se anuncia en el diálogo y el
 *   pago sigue abierto para reintentarlo.
 *
 * Nada de esto activa una membresía: lo que se muestra después es lo que devuelve el servidor.
 */
import { useEffect, useRef, useState } from 'react';
import { CircleX, CreditCard } from 'lucide-react';
import Dialogo from './Dialogo';
import { MENSAJE_RED } from '../lib/api';
import { anularPago, esPaginaDePago, type PagoCorredor, type PagoResultado } from '../lib/pagos';
import { TEXTOS } from '../lib/textos';

/** Lo que se anuncia tras anular, según lo que devolvió el servidor. */
export function avisoAnulacion(pago: PagoResultado): string {
  if (pago.estado === 'cancelado') return TEXTOS.pagoAnulado;
  if (pago.estado === 'expirado') return TEXTOS.pagoYaCaducado;
  return `${TEXTOS.pagoYaCompletado} ${TEXTOS.suEstado}: ${pago.estado_texto}.`;
}

/** El resultado de anular, anunciado; recibe el foco porque el botón pulsado ya no existe. */
export function AvisoAnulacion({ aviso }: { aviso: string }) {
  const parrafo = useRef<HTMLParagraphElement | null>(null);
  useEffect(() => {
    if (aviso) parrafo.current?.focus();
  }, [aviso]);
  return (
    <div className="area-aviso-anulacion" role="status">
      {aviso && (
        <p ref={parrafo} tabIndex={-1} className="success-message">
          {aviso}
        </p>
      )}
    </div>
  );
}

type PropsDialogo = {
  abierto: boolean;
  enviando: boolean;
  error: string;
  onConfirmar: () => void;
  onCerrar: () => void;
};

/** El diálogo de confirmación, sin efectos (se prueba con `renderToStaticMarkup`). */
export function DialogoAnular({ abierto, enviando, error, onConfirmar, onCerrar }: PropsDialogo) {
  return (
    <Dialogo abierto={abierto} titulo={TEXTOS.anularTitulo} onCerrar={onCerrar}>
      <p>{TEXTOS.anularTexto}</p>
      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}
      <div className="area-dialogo-botones">
        <button type="button" className="button secondary" onClick={onCerrar}>
          {TEXTOS.volver}
        </button>
        <button type="button" className="button" disabled={enviando} aria-busy={enviando || undefined} onClick={onConfirmar}>
          {enviando ? TEXTOS.anulando : error ? TEXTOS.reintentar : TEXTOS.anularConfirmar}
        </button>
      </div>
    </Dialogo>
  );
}

type Props = {
  pago: Pick<PagoCorredor, 'id' | 'estado' | 'checkout_url'>;
  /** El pago tal como queda tras anular; `null` si ya no estaba abierto (hay que recargar). */
  onResultado: (pago: PagoResultado | null) => void;
};

/** «Continuar el pago» y «Anularlo» de un pago abierto. */
export default function AccionesPagoAbierto({ pago, onResultado }: Props) {
  const [abierto, setAbierto] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  const continuar = pago.checkout_url && esPaginaDePago(pago.checkout_url) ? pago.checkout_url : null;
  // Solo un pago pendiente se puede anular: uno «procesando» ya está en manos de Stripe.
  const anulable = pago.estado === 'pendiente';

  function cerrar() {
    if (enviando) return;
    setAbierto(false);
    setError('');
  }

  async function confirmar() {
    if (enviando) return;
    setEnviando(true);
    setError('');
    const r = await anularPago(pago.id);
    setEnviando(false);
    if (r.tipo === 'ok') {
      setAbierto(false);
      onResultado(r.datos);
    } else if (r.tipo === 'conflicto' || r.tipo === 'no_disponible') {
      setAbierto(false);
      onResultado(null);
    } else {
      setError('mensaje' in r ? r.mensaje : MENSAJE_RED);
    }
  }

  if (!continuar && !anulable) return null;
  return (
    <>
      <div className="area-enlaces area-pago-acciones">
        {continuar && (
          <button type="button" className="button" onClick={() => window.location.assign(continuar)}>
            <CreditCard size={18} aria-hidden="true" />
            {TEXTOS.continuarPago}
          </button>
        )}
        {anulable && (
          <button type="button" className="button secondary" aria-haspopup="dialog" onClick={() => setAbierto(true)}>
            <CircleX size={18} aria-hidden="true" />
            {TEXTOS.anularlo}
          </button>
        )}
      </div>
      <DialogoAnular abierto={abierto} enviando={enviando} error={error} onConfirmar={() => void confirmar()} onCerrar={cerrar} />
    </>
  );
}
