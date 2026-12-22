/**
 * Confirmación con un motivo de 3 a 500 caracteres (feature 020): revocar una designación, cancelar
 * una quedada o liberar una plaza. Si el envío falla, el diálogo sigue abierto con lo escrito.
 */
import { useState, type FormEvent } from 'react';
import { AreaTexto } from '@/area/componentes/Campo';
import Dialogo from '@/area/componentes/Dialogo';
import { errorMotivo, LIMITES } from '@/area/lib/quedadas';

type Props = {
  titulo: string;
  explicacion: string;
  /** Quién leerá el motivo. */
  ayuda: string;
  boton: string;
  enviando: boolean;
  fallo?: string;
  onConfirmar: (motivo: string) => void;
  onCerrar: () => void;
};

export default function DialogoMotivo({ titulo, explicacion, ayuda, boton, enviando, fallo = '', onConfirmar, onCerrar }: Props) {
  const [motivo, setMotivo] = useState('');
  const [error, setError] = useState<string | null>(null);

  function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    const falta = errorMotivo(motivo);
    setError(falta);
    if (falta) document.getElementById('motivo-texto')?.focus();
    else onConfirmar(motivo);
  }

  return (
    <Dialogo abierto titulo={titulo} onCerrar={() => !enviando && onCerrar()}>
      <form noValidate onSubmit={alEnviar} aria-busy={enviando || undefined}>
        <p>{explicacion}</p>
        <AreaTexto id="motivo-texto" etiqueta="Motivo" required rows={4} maxLength={LIMITES.motivo} ayuda={ayuda} value={motivo} error={error} onChange={(e) => setMotivo(e.target.value)} />
        {fallo && (
          <p className="error-message" role="alert">
            {fallo}
          </p>
        )}
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={onCerrar} disabled={enviando}>
            Volver
          </button>
          <button type="submit" className="button" disabled={enviando}>
            {enviando ? 'Guardando…' : boton}
          </button>
        </div>
      </form>
    </Dialogo>
  );
}
