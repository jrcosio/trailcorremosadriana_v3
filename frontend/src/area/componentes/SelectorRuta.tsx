/**
 * Elegir una ruta para una quedada (feature 021, US3): la biblioteca con sus filtros y sus páginas,
 * en un diálogo. Si hay algo escrito que se va a perder, lo dice y pregunta antes (FR-017).
 */
import { useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import type { Resultado } from '../lib/api';
import { DIFICULTADES } from '../lib/quedadas';
import { hayFiltro, POR_PAGINA_SELECTOR, SIN_FILTROS, TEXTOS_RUTAS as T, textoMedidas, textoSustituye, type FuenteRutas, type PaginaRutas, type RutaElegible } from '../lib/rutas';
import { TEXTOS } from '../lib/textos';
import Dialogo from './Dialogo';
import FiltrosRutas from './FiltrosRutas';
import { ErrorFormulario } from './Pagina';
import { falloDeRespuesta } from './SolicitudesVinculo';

type PropsLista = { pagina: PaginaRutas; filtrada: boolean; /** Tras cambiar de página, y no al filtrar: el foco sigue en el filtro. */ enfocar?: boolean; pidiendo?: number | null; onElegir?: (id: number) => void; onPagina?: (desplazamiento: number) => void };

export function ListaElegible({ pagina: { elementos, total, desplazamiento }, filtrada, enfocar = false, pidiendo = null, onElegir, onPagina }: PropsLista) {
  const lista = useRef<HTMLUListElement>(null);
  useEffect(() => {
    if (enfocar) lista.current?.focus();
  }, [enfocar, desplazamiento]);
  if (!elementos.length) return <p role="status">{filtrada ? T.sinCoincidencias : T.sinRutasQueElegir}</p>;
  const haySiguiente = desplazamiento + elementos.length < total;
  return (
    <>
      <ul className="area-rutas-elegibles" ref={lista} tabIndex={-1} aria-label={T.rutas}>
        {elementos.map((r) => (
          <li key={r.id}>
            <div>
              <strong>{r.titulo}</strong>
              <span>{r.punto_salida}</span>
              <span>
                {textoMedidas(r)} · {DIFICULTADES[r.dificultad]}
                {r.tiene_track ? ` · ${T.conTrack}` : ''}
              </span>
            </div>
            <button type="button" className="button secondary" aria-label={`${T.elegirEsta} «${r.titulo}»`} aria-disabled={pidiendo !== null || undefined} onClick={() => pidiendo === null && onElegir?.(r.id)}>
              {pidiendo === r.id ? TEXTOS.cargando : T.elegirEsta}
            </button>
          </li>
        ))}
      </ul>
      {(desplazamiento > 0 || haySiguiente) && (
        <nav className="area-paginacion" aria-label={T.paginas}>
          <button type="button" className="button secondary" disabled={desplazamiento <= 0} onClick={() => onPagina?.(Math.max(0, desplazamiento - POR_PAGINA_SELECTOR))}>
            <ChevronLeft size={16} aria-hidden="true" /> {T.anteriores}
          </button>
          <button type="button" className="button secondary" disabled={!haySiguiente} onClick={() => onPagina?.(desplazamiento + POR_PAGINA_SELECTOR)}>
            {T.siguientes} <ChevronRight size={16} aria-hidden="true" />
          </button>
        </nav>
      )}
    </>
  );
}

type PropsConfirmar = { ruta: RutaElegible; cosas: string[]; onUsar?: () => void; onVolver?: () => void };

export function ConfirmarSustituir({ ruta, cosas, onUsar, onVolver }: PropsConfirmar) {
  const aviso = useRef<HTMLParagraphElement>(null);
  useEffect(() => aviso.current?.focus(), []);
  return (
    <>
      <p ref={aviso} tabIndex={-1}>
        {textoSustituye(ruta.titulo, cosas)}
      </p>
      <div className="area-dialogo-botones">
        <button type="button" className="button secondary" onClick={onVolver}>
          {T.volverALaLista}
        </button>
        <button type="button" className="button" onClick={onUsar}>
          {T.usarEsta}
        </button>
      </div>
    </>
  );
}

const FILTROS = 'elegir-ruta';

type Props = {
  fuente: FuenteRutas;
  /** Lo que se perdería al usarla; vacío si no hay nada que preguntar. */
  sustituye: (r: RutaElegible) => string[];
  onUsar: (r: RutaElegible) => void;
  onCerrar: () => void;
};

export default function SelectorRuta({ fuente, sustituye, onUsar, onCerrar }: Props) {
  const [filtros, setFiltros] = useState(SIN_FILTROS);
  const [desplazamiento, setDesplazamiento] = useState(0);
  const [cambioDePagina, setCambioDePagina] = useState(false);
  const [vez, setVez] = useState(0);
  const [resultado, setResultado] = useState<Resultado<PaginaRutas> | null>(null);
  const [pidiendo, setPidiendo] = useState<number | null>(null);
  const [error, setError] = useState('');
  const [dudosa, setDudosa] = useState<{ ruta: RutaElegible; cosas: string[] } | null>(null);
  const cerrado = useRef(false);

  useEffect(() => {
    let vigente = true;
    void fuente.listar(filtros, desplazamiento).then((r) => vigente && setResultado(r));
    return () => {
      vigente = false;
    };
  }, [fuente, filtros, desplazamiento, vez]);
  useEffect(() => {
    cerrado.current = false;
    return () => {
      cerrado.current = true;
    };
  }, []);

  async function elegir(id: number) {
    setPidiendo(id);
    setError('');
    const r = await fuente.ver(id);
    // Cerró el diálogo mientras llegaba: ya no quiere elegirla.
    if (cerrado.current) return;
    setPidiendo(null);
    if (r.tipo !== 'ok') {
      setError(r.tipo === 'no_disponible' ? `${T.noExiste}. ${T.noExisteTexto}` : falloDeRespuesta(r).mensaje);
      return setVez((v) => v + 1);
    }
    const cosas = sustituye(r.datos);
    if (cosas.length) return setDudosa({ ruta: r.datos, cosas });
    onUsar(r.datos);
  }

  function volver() {
    setDudosa(null);
    requestAnimationFrame(() => document.getElementById(`${FILTROS}-dificultad`)?.focus());
  }

  return (
    <Dialogo abierto titulo={dudosa ? T.sustituir : T.elegir} onCerrar={onCerrar}>
      {dudosa ? (
        <ConfirmarSustituir ruta={dudosa.ruta} cosas={dudosa.cosas} onUsar={() => onUsar(dudosa.ruta)} onVolver={volver} />
      ) : (
        <div className="area-selector-rutas">
          <FiltrosRutas
            id={FILTROS}
            filtros={filtros}
            onCambiar={(f) => {
              setFiltros(f);
              setDesplazamiento(0);
              setCambioDePagina(false);
            }}
          />
          <ErrorFormulario mensaje={error} />
          {resultado === null && <p role="status">{T.cargando}</p>}
          {resultado?.tipo === 'ok' && <ListaElegible pagina={resultado.datos} filtrada={hayFiltro(filtros)} enfocar={cambioDePagina} pidiendo={pidiendo} onElegir={elegir} onPagina={(nuevo) => {
            setDesplazamiento(nuevo);
            setCambioDePagina(true);
          }} />}
          {resultado && resultado.tipo !== 'ok' && (
            <>
              <ErrorFormulario mensaje={falloDeRespuesta(resultado).mensaje} />
              <button type="button" className="button secondary" onClick={() => setVez((v) => v + 1)}>
                {TEXTOS.reintentar}
              </button>
            </>
          )}
          <div className="area-dialogo-botones">
            <button type="button" className="button secondary" onClick={onCerrar}>
              {T.cerrar}
            </button>
          </div>
        </div>
      )}
    </Dialogo>
  );
}
