/**
 * Biblioteca de rutas (feature 021, US2 y US5; FR-002 a FR-005): por orden alfabético, con dos
 * filtros que quedan en la dirección y, para quien organiza, las suyas, también las retiradas.
 *
 * Los filtros siguen en su sitio mientras llega cada respuesta: quien los usa con el teclado no
 * pierde el foco. Resuelve los cinco estados del área.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, MapPlus } from 'lucide-react';
import { Casilla } from '../componentes/Campo';
import Estado from '../componentes/Estado';
import FiltrosRutas from '../componentes/FiltrosRutas';
import { useEnPausa } from '../componentes/Modulo';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import PestanasEntrenamientos from '../componentes/PestanasEntrenamientos';
import type { Resultado } from '../lib/api';
import { DIFICULTADES } from '../lib/quedadas';
import { RUTA_MEMBRESIA } from '../lib/renovacion';
import { filtrosDeUrl, hayFiltro, pedirBiblioteca, POR_PAGINA_RUTAS, RUTA_CREAR_RUTA, rutaFicha, TEXTOS_RUTAS as T, textoCuantas, textoMedidas, urlBiblioteca, type Biblioteca, type FiltrosRutas as Filtros, type RutaFila } from '../lib/rutas';
import { TEXTOS } from '../lib/textos';
import { esDeModulo } from '../lib/textosModulos';
import { EstadoFallo } from './Pasaporte';

/** Una cuenta sin cuota ni designación: por qué no la ve y cómo verla, sin decir qué hay (FR-002). */
export function SoloSocios({ motivo }: { motivo?: string }) {
  // Se ha cerrado con la página abierta: no es por la cuota (025).
  if (esDeModulo(motivo)) return <Estado tipo="vacio" titulo={TEXTOS.disponibleProximamente} mensaje={motivo} />;
  return (
    <Estado tipo="denegado" titulo={T.soloSocios} mensaje={T.soloSociosTexto}>
      <a className="button" href={RUTA_MEMBRESIA}>
        {TEXTOS.irAMiMembresiaEnlace}
      </a>
    </Estado>
  );
}

function FilaRuta({ ruta: r }: { ruta: RutaFila }) {
  const retirada = r.estado === 'retirada';
  return (
    <li className={`area-salida${retirada ? ' area-salida-cancelada' : ''}`}>
      <h2>
        <a href={rutaFicha(r.id)}>{r.titulo}</a>
      </h2>
      <p>{r.punto_salida}</p>
      <p>{textoMedidas(r)}</p>
      <ul className="area-salida-marcas">
        {retirada && <li className="area-etiqueta-estado">{T.retirada}</li>}
        <li className="area-etiqueta-estado">Dificultad {DIFICULTADES[r.dificultad].toLowerCase()}</li>
        {r.tiene_track && <li className="area-etiqueta-estado">{T.conTrack}</li>}
      </ul>
    </li>
  );
}

function Vacia({ filtros }: { filtros: Filtros }) {
  if (hayFiltro(filtros)) return <Estado tipo="vacio" titulo={T.sinCoincidencias} mensaje={T.sinCoincidenciasTexto} />;
  if (filtros.mias) return <Estado tipo="vacio" titulo={T.sinMias} mensaje={T.sinMiasTexto} />;
  return <Estado tipo="vacio" titulo={T.sinRutas} mensaje={T.sinRutasTexto} />;
}

type PropsLista = { pagina: Biblioteca; filtros: Filtros; enfocar?: boolean; onPagina?: (desplazamiento: number) => void };

function Lista({ pagina: { elementos, total, desplazamiento }, filtros, enfocar = false, onPagina }: PropsLista) {
  const lista = useRef<HTMLUListElement>(null);
  useEffect(() => {
    if (enfocar) lista.current?.focus();
  }, [enfocar, desplazamiento]);
  const haySiguiente = desplazamiento + elementos.length < total;
  return (
    <>
      {elementos.length ? (
        <ul className="area-agenda" ref={lista} tabIndex={-1} aria-label={filtros.mias ? T.misRutas : T.rutas}>
          {elementos.map((r) => (
            <FilaRuta key={r.id} ruta={r} />
          ))}
        </ul>
      ) : (
        <Vacia filtros={filtros} />
      )}
      {(desplazamiento > 0 || haySiguiente) && (
        <nav className="area-paginacion" aria-label={T.paginas}>
          <button type="button" className="button secondary" disabled={desplazamiento <= 0} onClick={() => onPagina?.(Math.max(0, desplazamiento - POR_PAGINA_RUTAS))}>
            <ChevronLeft size={16} aria-hidden="true" /> {T.anteriores}
          </button>
          <button type="button" className="button secondary" disabled={!haySiguiente} onClick={() => onPagina?.(desplazamiento + POR_PAGINA_RUTAS)}>
            {T.siguientes} <ChevronRight size={16} aria-hidden="true" />
          </button>
        </nav>
      )}
    </>
  );
}

type PropsCuerpo = {
  resultado: Resultado<Biblioteca> | null;
  filtros: Filtros;
  /** Si organiza, según la última respuesta; nulo hasta la primera. */
  organizador?: boolean | null;
  enfocar?: boolean;
  onFiltrar?: (f: Filtros) => void;
  onPagina?: (desplazamiento: number) => void;
  onReintentar?: () => void;
};

export function CuerpoBiblioteca({ resultado, filtros, organizador: previo = null, enfocar, onFiltrar, onPagina, onReintentar }: PropsCuerpo) {
  const enPausa = useEnPausa('entrenamientos');
  if (resultado?.tipo === 'denegado') return <SoloSocios motivo={resultado.mensaje} />;
  const pagina = resultado?.tipo === 'ok' ? resultado.datos : null;
  const organizador = pagina ? pagina.organizador : previo;
  // Sin ninguna ruta no hay nada que filtrar; quien organiza puede tener retiradas.
  const nadaQueFiltrar = pagina?.total === 0 && !hayFiltro(filtros) && !organizador;
  return (
    <>
      {organizador !== null && (
        <>
          <div className="area-agenda-cabecera">
            <PestanasEntrenamientos actual="rutas" rutas />
            {organizador && !enPausa && (
              <a className="button" href={RUTA_CREAR_RUTA}>
                <MapPlus size={18} aria-hidden="true" /> {T.crear}
              </a>
            )}
          </div>
          {!nadaQueFiltrar && (
            <FiltrosRutas id="rutas" filtros={filtros} onCambiar={onFiltrar}>
              {organizador && <Casilla id="rutas-mias" etiqueta={T.misRutas} ayuda={T.misRutasAyuda} checked={filtros.mias} onChange={(e) => onFiltrar?.({ ...filtros, mias: e.target.checked })} />}
            </FiltrosRutas>
          )}
          {/* Siempre en la página: así se anuncia cuántas quedan al filtrar. */}
          <p className="area-rutas-total" role="status">
            {pagina?.total ? textoCuantas(pagina.total) : ''}
          </p>
        </>
      )}
      {resultado === null && <Estado tipo="carga" titulo={T.cargando} />}
      {pagina && <Lista pagina={pagina} filtros={filtros} enfocar={enfocar} onPagina={onPagina} />}
      {resultado && resultado.tipo !== 'ok' && <EstadoFallo resultado={resultado} destino={urlBiblioteca(filtros)} onReintentar={onReintentar} />}
    </>
  );
}

export default function Rutas() {
  const [filtros, setFiltros] = useState(() => filtrosDeUrl(typeof window === 'undefined' ? '' : window.location.search));
  const [desplazamiento, setDesplazamiento] = useState(0);
  const [cambioDePagina, setCambioDePagina] = useState(false);
  const [organizador, setOrganizador] = useState<boolean | null>(null);
  const [resultado, setResultado] = useState<Resultado<Biblioteca> | null>(null);

  const filtrar = useCallback((nuevos: Filtros) => {
    setFiltros(nuevos);
    setDesplazamiento(0);
    setCambioDePagina(false);
    // Lo que se ve es de los filtros anteriores: con ellos ya quitados, un «0 rutas» ocultaría el bloque.
    setResultado(null);
    // En la dirección, para recargar o compartirla; sin llenar de pasos el botón «atrás».
    window.history.replaceState(window.history.state, '', urlBiblioteca(nuevos));
  }, []);

  const cargar = useCallback(() => {
    setResultado(null);
    let vigente = true;
    void pedirBiblioteca(filtros, desplazamiento).then((r) => {
      if (!vigente) return;
      if (r.tipo === 'ok') {
        setOrganizador(r.datos.organizador);
        // «Mis rutas» es de quien organiza: sin designación, la biblioteca.
        if (filtros.mias && !r.datos.organizador) return filtrar({ ...filtros, mias: false });
      }
      setResultado(r);
    });
    return () => {
      vigente = false;
    };
  }, [filtros, desplazamiento, filtrar]);
  useEffect(cargar, [cargar]);

  return (
    <>
      <CabeceraArea titulo={T.rutas} descripcion={T.descripcion} miga={T.rutas} />
      <CuerpoArea>
        <CuerpoBiblioteca
          resultado={resultado}
          filtros={filtros}
          organizador={organizador}
          enfocar={cambioDePagina}
          onFiltrar={filtrar}
          onReintentar={cargar}
          onPagina={(nuevo) => {
            setCambioDePagina(true);
            setDesplazamiento(nuevo);
          }}
        />
      </CuerpoArea>
    </>
  );
}
