/**
 * El bloque «¿Repites un recorrido?» del formulario de una quedada (feature 021, US3): elegir una
 * ruta de la biblioteca, cambiarla o quitar el enlace. Va el primero porque rellena los demás.
 *
 * Los datos se copian en el formulario y el track, en un archivo nuevo de quien organiza: desde ese
 * momento la quedada no depende de la ruta (FR-018).
 */
import { useEffect, useRef, useState } from 'react';
import { Route } from 'lucide-react';
import type { DatosQuedada, RutaDeQuedada } from '../lib/quedadas';
import { aplicarRuta, CAMPOS_DE_LA_RUTA, sustituye, TEXTOS_RUTAS as T, textoRutaAplicada, type FuenteRutas, type RutaElegible } from '../lib/rutas';
import type { useEnvio } from './envio';
import SelectorRuta from './SelectorRuta';
import { falloDeRespuesta } from './SolicitudesVinculo';

type Envio = Pick<ReturnType<typeof useEnvio<DatosQuedada, unknown>>, 'datos' | 'rellenar' | 'cambiar' | 'ponerError' | 'setOcupado' | 'pedirAparte'>;

export type EstadoRutaElegida = {
  /** Cuántas veces se ha elegido una: el campo del track empieza de nuevo con cada una. */
  vez: number;
  aviso: string;
  /** Se está copiando su track. */
  copiando: boolean;
  usar: (r: RutaElegible) => Promise<void>;
  quitar: () => void;
  sustituye: (r: RutaElegible) => string[];
};

export function useRutaDeQuedada({ datos, rellenar, cambiar, ponerError, setOcupado, pedirAparte }: Envio, fuente: FuenteRutas, inicial: number | null): EstadoRutaElegida {
  const [vez, setVez] = useState(0);
  const [aviso, setAviso] = useState('');
  const [copiando, setCopiando] = useState(false);

  async function usar(r: RutaElegible) {
    rellenar((d) => aplicarRuta(d, r), CAMPOS_DE_LA_RUTA);
    setVez((v) => v + 1);
    if (!r.gpx) return setAviso(textoRutaAplicada(r.titulo));
    setAviso(T.copiandoTrack);
    setCopiando(true);
    setOcupado(true);
    const copia = await pedirAparte(fuente.copiarTrack(r.id));
    setCopiando(false);
    setOcupado(false);
    setAviso(textoRutaAplicada(r.titulo));
    if (copia.tipo === 'ok') return cambiar('gpx', copia.datos);
    // Lo demás ya está relleno: se puede volver a elegir la ruta o subir el archivo.
    ponerError('gpx', copia.tipo === 'no_disponible' ? T.trackSinCopiar : `${T.trackSinCopiar} ${falloDeRespuesta(copia).mensaje}`);
  }

  function quitar() {
    cambiar('ruta', null);
    ponerError('ruta', '');
    setAviso(T.enlaceQuitado);
  }

  // Desde la ficha de una ruta: como si se acabara de elegir, una sola vez.
  const pendiente = useRef(inicial);
  useEffect(() => {
    const id = pendiente.current;
    pendiente.current = null;
    if (id === null) return;
    void fuente.ver(id).then((r) => {
      if (r.tipo === 'ok') return usar(r.datos);
      ponerError('ruta', r.tipo === 'no_disponible' ? `${T.noExiste}.` : falloDeRespuesta(r).mensaje);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return { vez, aviso, copiando, usar, quitar, sustituye: (r) => sustituye(datos, r) };
}

type Props = { id: string; estado: EstadoRutaElegida; elegida: RutaDeQuedada | null; error?: string; fuente: FuenteRutas; /** Con un track a medias, cambiar de ruta los mezclaría. */ ocupado?: boolean };

export default function RutaDeLaQuedada({ id, estado, elegida, error, fuente, ocupado = false }: Props) {
  const [abierto, setAbierto] = useState(false);
  const boton = useRef<HTMLButtonElement>(null);

  return (
    <section className="area-ruta-elegida" aria-labelledby={`${id}-titulo`}>
      <h2 id={`${id}-titulo`}>
        <Route size={20} aria-hidden="true" /> {elegida ? `${T.ruta}: ${elegida.titulo}` : T.repites}
      </h2>
      <p>{!elegida ? T.repitesTexto : elegida.disponible ? T.enlazada : T.yaNoDisponible}</p>
      <div className="area-enlaces">
        <button ref={boton} id={id} type="button" className="button secondary" aria-describedby={error ? `${id}-error` : undefined} aria-disabled={ocupado || undefined} onClick={() => !ocupado && setAbierto(true)}>
          {elegida ? T.cambiar : T.elegir}
        </button>
        {elegida && !ocupado && (
          <button
            type="button"
            className="text-link"
            onClick={() => {
              estado.quitar();
              // El botón desaparece: el foco pasa al que queda.
              boton.current?.focus();
            }}
          >
            {T.quitarEnlace}
          </button>
        )}
      </div>
      {error && (
        <span id={`${id}-error`} className="area-error-campo">
          {error}
        </span>
      )}
      <p className="area-track-estado" role="status">
        {estado.aviso}
      </p>
      {abierto && (
        <SelectorRuta
          fuente={fuente}
          sustituye={estado.sustituye}
          onCerrar={() => setAbierto(false)}
          onUsar={(r) => {
            setAbierto(false);
            void estado.usar(r);
          }}
        />
      )}
    </section>
  );
}
