/**
 * La descarga de un archivo privado con su espera y su error al lado (features 020, 021, 023 y 025). Se
 * pide aquí y no con un enlace: si ya no se puede descargar, se lee y no se guarda nada.
 */
import { useState } from 'react';
import { Download } from 'lucide-react';
import type { Resultado } from '../lib/api';
import { guardarArchivo } from '../lib/pasaporte';
import { textoTamano } from '../lib/quedadas';
import { falloDeRespuesta } from './SolicitudesVinculo';

type Props = {
  /** Sin tamaño si se hace al pedirlo, como los datos propios. */
  archivo: { nombre: string; tamano?: number };
  textos: { descargar: string; preparando: string; descargado: string; noDisponible: string };
  /** De qué es, para quien recorre los botones sin ver lo que hay al lado. */
  de?: string;
  pedir: () => Promise<Resultado<Blob>>;
  error?: string;
  onSinSesion?: () => void;
};

export default function BotonArchivo({ archivo, textos: T, de, pedir, error: errorInicial = '', onSinSesion }: Props) {
  const [estado, setEstado] = useState<'reposo' | 'preparando' | 'hecho'>('reposo');
  const [error, setError] = useState(errorInicial);

  async function descargar() {
    if (estado === 'preparando') return;
    setEstado('preparando');
    setError('');
    const r = await pedir();
    if (r.tipo === 'ok') {
      guardarArchivo(r.datos, archivo.nombre);
      return setEstado('hecho');
    }
    if (r.tipo === 'sin_sesion') return onSinSesion?.();
    setEstado('reposo');
    setError(r.tipo === 'no_disponible' ? T.noDisponible : falloDeRespuesta(r).mensaje);
  }

  return (
    <div className="area-descarga">
      <button type="button" className="button secondary" onClick={descargar} aria-disabled={estado === 'preparando' || undefined}>
        <Download size={16} aria-hidden="true" /> {estado === 'preparando' ? T.preparando : T.descargar}
        {de && <span className="area-oculto"> «{de}»</span>}
      </button>
      <small>
        {archivo.nombre}
        {archivo.tamano !== undefined && ` · ${textoTamano(archivo.tamano)}`}
      </small>
      <span className="area-oculto" role="status">
        {estado === 'preparando' ? T.preparando : estado === 'hecho' ? T.descargado : ''}
      </span>
      {error && (
        <p className="area-error-campo" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
