/**
 * Asociación (feature 023, US3 a US5 y US7; FR-021 a FR-026): el destino de las aportaciones, el
 * boletín y los documentos del ejercicio elegido, que queda en la dirección.
 *
 * El servidor manda ya filtrado lo que esta persona puede ver. A quien no es socio se le dice lo
 * mismo haya o no algo reservado, y el selector sigue en su sitio mientras llega cada respuesta.
 */
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { Selector } from '../componentes/Campo';
import Estado from '../componentes/Estado';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import Reparto from '../componentes/Reparto';
import { falloDeRespuesta } from '../componentes/SolicitudesVinculo';
import { DescargaDocumento } from '../componentes/VistaPublicacion';
import type { Resultado } from '../lib/api';
import { clase, conMas, ejercicioDeUrl, fechaDelDia, pedirMas, pedirSeccion, rutaPublicacion, TEXTOS_ASOCIACION as T, textoQuedan, urlDeSeccion, type FilaPublicacion, type PaginaPublicaciones, type Publicacion, type Seccion } from '../lib/asociacion';
import { RUTA_MEMBRESIA } from '../lib/renovacion';
import { TEXTOS } from '../lib/textos';
import { EstadoFallo } from './Pasaporte';

/** En la del boletín, la fecha basta; un documento dice además qué es y de qué año. */
function Fila({ fila: p, onSinSesion }: { fila: FilaPublicacion; onSinSesion?: () => void }) {
  return (
    <li id={`publicacion-${p.id}`} className="area-publicacion-fila">
      <p className="area-publicacion-datos">
        {p.tipo === 'documento' && <strong>{clase(p)}</strong>}
        <time dateTime={p.fecha}>{fechaDelDia(p.fecha)}</time>
        {p.tipo === 'documento' && p.ejercicio !== null && <span>Ejercicio {p.ejercicio}</span>}
      </p>
      <h3>
        <a href={rutaPublicacion(p.id)}>{p.titulo}</a>
      </h3>
      {p.extracto && <p className="area-texto-libre">{p.extracto}</p>}
      {p.archivo && <DescargaDocumento archivo={p.archivo} de={p.titulo} onSinSesion={onSinSesion} />}
    </li>
  );
}

type PropsListado = { tipo: 'boletin' | 'documento'; titulo: string; vacio: string; ejercicio: number; inicial: PaginaPublicaciones; onSinSesion?: () => void; error?: string };

export function Listado({ tipo, titulo, vacio, ejercicio, inicial, onSinSesion, error: errorInicial = '' }: PropsListado) {
  const [pagina, setPagina] = useState(inicial);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState(errorInicial);
  const nueva = useRef<number | null>(null);
  // Quien pide más con el teclado sigue por la primera que no había leído.
  useEffect(() => {
    if (nueva.current === null) return;
    document.querySelector<HTMLElement>(`#publicacion-${nueva.current} a`)?.focus();
    nueva.current = null;
  }, [pagina]);

  async function verMas() {
    if (cargando) return;
    setCargando(true);
    setError('');
    const r = await pedirMas(tipo, ejercicio, pagina.elementos.length);
    setCargando(false);
    if (r.tipo === 'sin_sesion') return onSinSesion?.();
    if (r.tipo !== 'ok') return setError(falloDeRespuesta(r).mensaje);
    const juntas = conMas(pagina, r.datos);
    nueva.current = juntas.elementos[pagina.elementos.length]?.id ?? null;
    // Si entre tanto se ha retirado alguna, puede no quedar ninguna: el botón no se queda sin efecto.
    setPagina(r.datos.elementos.length ? juntas : { ...juntas, total: juntas.elementos.length });
  }

  const id = `asociacion-${tipo}`;
  return (
    <section className="area-formulario" aria-labelledby={id}>
      <h2 id={id}>{titulo}</h2>
      {pagina.elementos.length ? (
        <ul className="area-publicaciones">
          {pagina.elementos.map((p) => (
            <Fila key={p.id} fila={p} onSinSesion={onSinSesion} />
          ))}
        </ul>
      ) : (
        <p>{vacio}</p>
      )}
      {pagina.elementos.length < pagina.total && (
        <div className="area-publicaciones-mas">
          <button type="button" className="button secondary" aria-disabled={cargando || undefined} onClick={verMas}>
            {cargando ? T.cargandoMas : T.verMas}
            <span className="area-oculto"> de «{titulo}»</span>
          </button>
          <span className="form-help">{textoQuedan(pagina.elementos.length, pagina.total)}</span>
        </div>
      )}
      {error && (
        <p className="area-error-campo" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}

function Resumen({ resumen: r, esSocio }: { resumen: Publicacion | null; esSocio: boolean }) {
  return (
    <section className="area-formulario" aria-labelledby="asociacion-destino">
      <h2 id="asociacion-destino">{T.destino}</h2>
      {r && (
        <>
          {r.extracto && <p className="area-texto-libre">{r.extracto}</p>}
          <Reparto partidas={r.partidas} titulo={r.titulo} />
          <p className="area-publicacion-enlace">
            <a className="text-link" href={rutaPublicacion(r.id)}>
              {T.verResumen}
            </a>
          </p>
        </>
      )}
      {!r && esSocio && (
        <>
          <p className="area-publicacion-pendiente">{T.pendiente}</p>
          <p>{T.pendienteTexto}</p>
        </>
      )}
      {!r && !esSocio && <p>{T.sinResumen}</p>}
    </section>
  );
}

type PropsCuerpo = {
  resultado: Resultado<Seccion> | null;
  /** El que se ha elegido; nulo si no se ha pedido ninguno. */
  ejercicio: number | null;
  /** Los de la última respuesta: el selector no desaparece al cambiar de año. */
  ejercicios?: number[];
  onEjercicio?: (ejercicio: number) => void;
  onReintentar?: () => void;
  onSinSesion?: () => void;
};

export function CuerpoAsociacion({ resultado, ejercicio, ejercicios: previos = [], onEjercicio, onReintentar, onSinSesion }: PropsCuerpo) {
  const seccion = resultado?.tipo === 'ok' ? resultado.datos : null;
  const ejercicios = seccion?.ejercicios ?? previos;
  const elegido = seccion?.ejercicio ?? ejercicio;
  let cuerpo: ReactNode;
  if (resultado === null) cuerpo = <Estado tipo="carga" titulo={T.cargando} />;
  else if (!seccion) cuerpo = <EstadoFallo resultado={resultado as Exclude<Resultado<Seccion>, { tipo: 'ok' }>} destino={urlDeSeccion(ejercicio)} onReintentar={onReintentar} />;
  else
    cuerpo = (
      <>
        {!seccion.es_socio && (
          <p className="info-bar area-aviso">
            <span>
              {T.hayMas}{' '}
              <a className="text-link" href={RUTA_MEMBRESIA}>
                {TEXTOS.irAMiMembresiaEnlace}
              </a>
            </span>
          </p>
        )}
        <Resumen resumen={seccion.resumen} esSocio={seccion.es_socio} />
        {/* `key`: lo que se había añadido con «Ver más» es de otro año. */}
        <Listado key={`b${seccion.ejercicio}`} tipo="boletin" titulo={T.boletin} vacio={T.sinBoletin} ejercicio={seccion.ejercicio} inicial={seccion.boletin} onSinSesion={onSinSesion} />
        <Listado key={`d${seccion.ejercicio}`} tipo="documento" titulo={T.documentacion} vacio={T.sinDocumentos} ejercicio={seccion.ejercicio} inicial={seccion.documentos} onSinSesion={onSinSesion} />
      </>
    );
  return (
    <div className="area-asociacion">
      {ejercicios.length > 0 && elegido !== null && (
        <div className="area-asociacion-ejercicio">
          <Selector id="asociacion-ejercicio" etiqueta={T.ejercicio} value={elegido} onChange={(e) => onEjercicio?.(Number(e.target.value))}>
            {ejercicios.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </Selector>
        </div>
      )}
      {cuerpo}
    </div>
  );
}

export default function Asociacion() {
  const [ejercicio, setEjercicio] = useState(() => ejercicioDeUrl(typeof window === 'undefined' ? '' : window.location.search));
  const [ejercicios, setEjercicios] = useState<number[]>([]);
  const [resultado, setResultado] = useState<Resultado<Seccion> | null>(null);

  const cargar = useCallback(() => {
    setResultado(null);
    let vigente = true;
    void pedirSeccion(ejercicio).then((r) => {
      if (!vigente) return;
      if (r.tipo === 'ok') {
        setEjercicios(r.datos.ejercicios);
        // Un año que aquí no hay: se ve el de por defecto, y la dirección no dice otro.
        if (ejercicio !== null && r.datos.ejercicio !== ejercicio) window.history.replaceState(window.history.state, '', urlDeSeccion(null));
      }
      setResultado(r);
    });
    return () => {
      vigente = false;
    };
  }, [ejercicio]);
  useEffect(cargar, [cargar]);

  return (
    <>
      <CabeceraArea titulo={T.asociacion} descripcion={T.descripcion} miga={T.asociacion} />
      <CuerpoArea>
        <CuerpoAsociacion
          resultado={resultado}
          ejercicio={ejercicio}
          ejercicios={ejercicios}
          onReintentar={cargar}
          onSinSesion={() => setResultado({ tipo: 'sin_sesion', mensaje: '' })}
          onEjercicio={(nuevo) => {
            setEjercicio(nuevo);
            // Para recargar o compartirla; sin llenar de pasos el botón «atrás».
            window.history.replaceState(window.history.state, '', urlDeSeccion(nuevo));
          }}
        />
      </CuerpoArea>
    </>
  );
}
