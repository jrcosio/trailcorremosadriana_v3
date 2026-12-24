/**
 * Crear o editar una ruta de la biblioteca (feature 021, US1 y US5; FR-008 a FR-011 y FR-021). Sin
 * designación explica quién las crea; la de otra persona no se puede editar.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { CircleCheck } from 'lucide-react';
import Estado from '../componentes/Estado';
import FormularioRuta from '../componentes/FormularioRuta';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import { pedir, type Resultado } from '../lib/api';
import type { CuentaYo } from '../lib/cuenta';
import { rutaAcceso } from '../lib/destino';
import { TEXTOS_QUEDADAS as TQ } from '../lib/quedadas';
import { crearRuta, datosDeRuta, editarRuta, pedirRuta, RUTA_BIBLIOTECA, RUTA_CREAR_RUTA, RUTA_VACIA, rutaEditarRuta, rutaFicha, subirTrackDeRuta, TEXTOS_RUTAS as T, type CuerpoRuta, type Ruta } from '../lib/rutas';
import { RutaNoExiste } from './FichaRuta';
import { EstadoFallo } from './Pasaporte';
import { SoloSocios } from './Rutas';

/** `ruta` nula al crear una. */
export type DatosEditorRuta = { ruta: Ruta | null; organizador: boolean };

export async function cargarEditorRuta(id: string | null): Promise<Resultado<DatosEditorRuta>> {
  if (id === null) {
    const r = await pedir<CuentaYo>('/api/area/yo');
    return r.tipo === 'ok' ? { tipo: 'ok', datos: { ruta: null, organizador: r.datos.organizador } } : r;
  }
  const r = await pedirRuta(id);
  return r.tipo === 'ok' ? { tipo: 'ok', datos: { ruta: r.datos, organizador: r.datos.organizador } } : r;
}

/** Guardada: qué ha pasado y por dónde seguir. El foco va al título, que lo anuncia. */
export function RutaGuardada({ ruta: r, nueva }: { ruta: Ruta; nueva: boolean }) {
  const titulo = useRef<HTMLHeadingElement>(null);
  useEffect(() => titulo.current?.focus(), []);
  return (
    <div className="area-formulario area-enviado">
      <CircleCheck className="area-icono" aria-hidden="true" />
      <h2 ref={titulo} tabIndex={-1}>
        {nueva ? T.publicada : T.guardada}
      </h2>
      <p>
        <strong>{r.titulo}</strong>
      </p>
      <p>{nueva ? T.publicadaTexto : T.guardadaTexto}</p>
      <div className="area-enlaces">
        <a className="button" href={rutaFicha(r.id)}>
          {T.verFicha}
        </a>
        <a className="button secondary" href={nueva ? RUTA_CREAR_RUTA : RUTA_BIBLIOTECA}>
          {nueva ? T.crearOtra : T.verTodas}
        </a>
      </div>
    </div>
  );
}

type PropsCuerpo = { resultado: Resultado<DatosEditorRuta> | null; id: string | null; guardada?: Ruta | null; onGuardada?: (r: Ruta) => void; onReintentar?: () => void };

export function CuerpoEditorRuta({ resultado, id, guardada = null, onGuardada, onReintentar }: PropsCuerpo) {
  if (guardada) return <RutaGuardada ruta={guardada} nueva={id === null} />;
  if (resultado === null) return <Estado tipo="carga" titulo={T.cargandoFicha} />;
  if (id !== null && resultado.tipo === 'no_disponible') return <RutaNoExiste />;
  if (id !== null && resultado.tipo === 'denegado') return <SoloSocios motivo={resultado.mensaje} />;
  if (resultado.tipo !== 'ok') return <EstadoFallo resultado={resultado} destino={id === null ? RUTA_CREAR_RUTA : rutaEditarRuta(id)} onReintentar={onReintentar} />;
  const { ruta, organizador } = resultado.datos;
  if (!organizador)
    return (
      <Estado tipo="denegado" titulo={T.noOrganizas} mensaje={T.noOrganizasTexto}>
        <a className="button" href="/contacto">
          {TQ.contactar}
        </a>
      </Estado>
    );
  if (ruta && !ruta.editable)
    return (
      <Estado tipo="denegado" titulo={T.noEsTuya} mensaje={T.noEsTuyaTexto}>
        <a className="button" href={rutaFicha(ruta.id)}>
          {T.verFicha}
        </a>
      </Estado>
    );

  async function guardar(cuerpo: CuerpoRuta) {
    const r = ruta ? await editarRuta(ruta.id, ruta.version ?? 0, cuerpo) : await crearRuta(cuerpo);
    if (r.tipo === 'ok') onGuardada?.(r.datos);
    return r;
  }

  const volver = ruta ? rutaFicha(ruta.id) : RUTA_BIBLIOTECA;
  return (
    <FormularioRuta
      key={ruta ? `${ruta.id}-${ruta.version}` : 'nueva'}
      inicial={ruta ? datosDeRuta(ruta) : RUTA_VACIA}
      nueva={ruta === null}
      volver={volver}
      acceso={rutaAcceso(volver)}
      onGuardar={guardar}
      onSubir={subirTrackDeRuta}
      onRecargar={onReintentar}
    />
  );
}

export default function EditorRuta({ id }: { id: string | null }) {
  const [resultado, setResultado] = useState<Resultado<DatosEditorRuta> | null>(null);
  const [guardada, setGuardada] = useState<Ruta | null>(null);
  const cargar = useCallback(() => {
    setResultado(null);
    let vigente = true;
    void cargarEditorRuta(id).then((r) => vigente && setResultado(r));
    return () => {
      vigente = false;
    };
  }, [id]);
  useEffect(cargar, [cargar]);
  // Solo mientras se rellena: publicada, o sin poder crearlas, ya no viene al caso.
  const rellenando = id === null && !guardada && resultado?.tipo === 'ok' && resultado.datos.organizador;
  return (
    <>
      <CabeceraArea titulo={id === null ? T.crear : T.editar} descripcion={rellenando ? T.nuevaTexto : undefined} miga={T.rutas} />
      <CuerpoArea estrecho>
        <CuerpoEditorRuta resultado={resultado} id={id} guardada={guardada} onGuardada={setGuardada} onReintentar={cargar} />
      </CuerpoArea>
    </>
  );
}
