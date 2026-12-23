/**
 * Organizar o editar una quedada (feature 020, US2 y US9; FR-019 a FR-028). Sin designación
 * explica quién puede organizarlas; con la quedada ya salida o cancelada, que no se puede tocar.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { CircleCheck } from 'lucide-react';
import Estado from '../componentes/Estado';
import FormularioQuedada from '../componentes/FormularioQuedada';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import { falloDeRespuesta } from '../componentes/SolicitudesVinculo';
import { pedir, type Resultado } from '../lib/api';
import type { CuentaYo } from '../lib/cuenta';
import { rutaAcceso } from '../lib/destino';
import { crearQuedada, datosDe, editarQuedada, pedirQuedada, quedadaVacia, RUTA_NUEVA, RUTA_QUEDADAS, rutaEditar, rutaQuedada, subirTrack, TEXTOS_QUEDADAS as T, type CuerpoQuedada, type DatosQuedada, type Quedada } from '../lib/quedadas';
import { BIBLIOTECA, rutaDeLaUrl, TEXTOS_RUTAS, type RutaElegible } from '../lib/rutas';
import { QuedadaNoExiste } from './FichaQuedada';
import { EstadoFallo } from './Pasaporte';

/** Lo que hace falta para el formulario; `quedada` nula al organizar una nueva. */
export type DatosEditor = {
  inicial: DatosQuedada;
  quedada: Quedada | null;
  organizador: boolean;
  /** La ruta de la que parte (021), o por qué no se ha podido usar. */
  ruta?: RutaElegible;
  falloRuta?: string;
};

/** `idRuta`: la de `?ruta=`, al llegar desde su ficha. Si falla, el formulario se puede rellenar igual. */
export async function cargarEditor(id: string | null, idRuta: number | null = null): Promise<Resultado<DatosEditor>> {
  if (id === null) {
    const [r, ruta] = await Promise.all([pedir<CuentaYo>('/api/area/yo'), idRuta === null ? null : BIBLIOTECA.ver(idRuta)]);
    if (r.tipo !== 'ok') return r;
    const datos: DatosEditor = { inicial: quedadaVacia(`${r.datos.nombre} ${r.datos.apellidos}`.trim()), quedada: null, organizador: r.datos.organizador };
    if (ruta?.tipo === 'ok') datos.ruta = ruta.datos;
    else if (ruta) datos.falloRuta = ruta.tipo === 'no_disponible' ? `${TEXTOS_RUTAS.noExiste}.` : falloDeRespuesta(ruta).mensaje;
    return { tipo: 'ok', datos };
  }
  const r = await pedirQuedada(id);
  return r.tipo === 'ok' ? { tipo: 'ok', datos: { inicial: datosDe(r.datos), quedada: r.datos, organizador: r.datos.organizo } } : r;
}

/** Guardada: qué ha pasado y por dónde seguir. El foco va al título, que lo anuncia. */
export function QuedadaGuardada({ quedada: q, nueva }: { quedada: Quedada; nueva: boolean }) {
  const titulo = useRef<HTMLHeadingElement>(null);
  useEffect(() => titulo.current?.focus(), []);
  return (
    <div className="area-formulario area-enviado">
      <CircleCheck className="area-icono" aria-hidden="true" />
      <h2 ref={titulo} tabIndex={-1}>
        {nueva ? T.publicada : T.guardada}
      </h2>
      <p>
        <strong>{q.titulo}</strong>
      </p>
      <p>{nueva ? T.publicadaTexto : T.guardadaTexto}</p>
      <div className="area-enlaces">
        <a className="button" href={rutaQuedada(q.id)}>
          {T.verFicha}
        </a>
        <a className="button secondary" href={nueva ? RUTA_NUEVA : RUTA_QUEDADAS}>
          {nueva ? T.organizarOtra : T.verTodas}
        </a>
      </div>
    </div>
  );
}

type PropsCuerpo = { resultado: Resultado<DatosEditor> | null; id: string | null; guardada?: Quedada | null; onGuardada?: (q: Quedada) => void; onReintentar?: () => void };

export function CuerpoEditor({ resultado, id, guardada = null, onGuardada, onReintentar }: PropsCuerpo) {
  if (guardada) return <QuedadaGuardada quedada={guardada} nueva={id === null} />;
  if (resultado === null) return <Estado tipo="carga" titulo={T.cargandoFicha} />;
  if (resultado.tipo === 'no_disponible' && id !== null) return <QuedadaNoExiste />;
  if (resultado.tipo !== 'ok') return <EstadoFallo resultado={resultado} destino={id === null ? RUTA_NUEVA : rutaEditar(id)} onReintentar={onReintentar} />;
  const { inicial, quedada, organizador, ruta, falloRuta } = resultado.datos;
  if (!organizador)
    return (
      <Estado tipo="denegado" titulo={T.noOrganizas} mensaje={T.noOrganizasTexto}>
        <a className="button" href="/contacto">
          {T.contactar}
        </a>
      </Estado>
    );
  if (quedada && !quedada.editable)
    return (
      <Estado tipo="denegado" titulo={T.noEditable} mensaje={T.noEditableTexto}>
        <a className="button" href={rutaQuedada(quedada.id)}>
          {T.verFicha}
        </a>
      </Estado>
    );

  async function guardar(cuerpo: CuerpoQuedada) {
    const r = quedada ? await editarQuedada(quedada.id, quedada.version ?? 0, cuerpo) : await crearQuedada(cuerpo);
    if (r.tipo === 'ok') onGuardada?.(r.datos);
    return r;
  }

  return (
    <FormularioQuedada
      key={quedada ? `${quedada.id}-${quedada.version}` : 'nueva'}
      inicial={inicial}
      nueva={quedada === null}
      inscritos={quedada?.inscritos}
      volver={quedada ? rutaQuedada(quedada.id) : RUTA_QUEDADAS}
      acceso={rutaAcceso(quedada ? rutaQuedada(quedada.id) : RUTA_QUEDADAS)}
      onGuardar={guardar}
      onSubir={subirTrack}
      rutas={BIBLIOTECA}
      rutaInicial={ruta}
      errores={{ ruta: falloRuta }}
      onRecargar={onReintentar}
    />
  );
}

export default function EditorQuedada({ id }: { id: string | null }) {
  const [resultado, setResultado] = useState<Resultado<DatosEditor> | null>(null);
  const [guardada, setGuardada] = useState<Quedada | null>(null);
  const cargar = useCallback(() => {
    setResultado(null);
    let vigente = true;
    void cargarEditor(id, id === null ? rutaDeLaUrl(window.location.search) : null).then((r) => vigente && setResultado(r));
    return () => {
      vigente = false;
    };
  }, [id]);
  useEffect(cargar, [cargar]);
  // Solo mientras se rellena: publicada, o sin poder organizar, ya no viene al caso.
  const rellenando = id === null && !guardada && resultado?.tipo === 'ok' && resultado.datos.organizador;
  return (
    <>
      <CabeceraArea titulo={id === null ? T.organizar : T.editarQuedada} descripcion={rellenando ? T.nuevaTexto : undefined} miga={T.quedadas} />
      <CuerpoArea estrecho>
        <CuerpoEditor resultado={resultado} id={id} guardada={guardada} onGuardada={setGuardada} onReintentar={cargar} />
      </CuerpoArea>
    </>
  );
}
