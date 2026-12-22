/**
 * Vincular una participación (feature 019, US1; FR-005 a FR-009): edición, prueba, dorsal e
 * información privada para quien la revisa.
 *
 * Solo ofrece pruebas con la clasificación publicada. Los errores salen junto a su campo y lo
 * escrito no se pierde si el envío falla. No se piden documentos (FR-017).
 */
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { CircleCheck } from 'lucide-react';
import Campo, { AreaTexto, Selector } from '../componentes/Campo';
import Estado from '../componentes/Estado';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import { falloDeRespuesta } from '../componentes/SolicitudesVinculo';
import { pedir, type Resultado } from '../lib/api';
import {
  CAMPOS_SOLICITUD,
  CLAVES_SOLICITUD,
  enviarSolicitud,
  pedirOpciones,
  RUTA_PASAPORTE,
  RUTA_VINCULAR,
  SOLICITUD_VACIA,
  textoKm,
  TEXTOS_PASAPORTE as T,
  validarSolicitud,
  type CampoSolicitud,
  type DatosSolicitud,
  type OpcionEdicion,
  type OpcionPrueba,
  type Pasaporte,
  type Solicitud,
} from '../lib/pasaporte';
import { RUTA_MEMBRESIA } from '../lib/renovacion';
import { TEXTOS } from '../lib/textos';
import { campoDelMensaje } from '../lib/validacion';
import { EstadoFallo, PasaporteNoDisponible } from './Pasaporte';

/** «Trail Peñasagra (27 km)» y, si no se puede pedir otra vez, por qué. */
export function rotuloPrueba(p: OpcionPrueba): string {
  return `${p.prueba}${p.km === null ? '' : ` (${textoKm(p.km)})`}${p.ya_pedida ? ` · ${T.yaPedida}` : ''}`;
}

export function FormularioVincular({ ediciones, onEnviada, inicial = SOLICITUD_VACIA, errores: erroresIniciales = {}, general: generalInicial = '' }: { ediciones: OpcionEdicion[]; onEnviada?: (s: Solicitud) => void; inicial?: DatosSolicitud; errores?: Partial<Record<CampoSolicitud, string>>; general?: string }) {
  const [datos, setDatos] = useState(inicial);
  const [errores, setErrores] = useState(erroresIniciales);
  const [general, setGeneral] = useState(generalInicial);
  const [enviando, setEnviando] = useState(false);
  const pruebas = ediciones.find((e) => e.anio === datos.anio)?.pruebas ?? [];

  const enfocar = (campo: CampoSolicitud) => requestAnimationFrame(() => document.getElementById(`vincular-${campo}`)?.focus());

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setGeneral('');
    const locales = validarSolicitud(datos);
    setErrores(locales);
    const primero = CAMPOS_SOLICITUD.find((c) => locales[c]);
    if (primero) return enfocar(primero);
    setEnviando(true);
    const r = await enviarSolicitud(datos);
    setEnviando(false);
    if (r.tipo === 'ok') return onEnviada?.(r.datos);
    const campo = r.tipo === 'error' ? campoDelMensaje(r.mensaje, CLAVES_SOLICITUD) : null;
    if (campo && 'mensaje' in r) {
      setErrores({ [campo]: r.mensaje });
      return enfocar(campo);
    }
    setGeneral(falloDeRespuesta(r).mensaje);
  }

  return (
    <form className="area-formulario" onSubmit={alEnviar} noValidate aria-busy={enviando || undefined}>
      <h2>{T.tuParticipacion}</h2>
      <Selector id="vincular-anio" etiqueta={T.edicion} required value={datos.anio} error={errores.anio} onChange={(e) => setDatos({ ...datos, anio: e.target.value, clasificacion: '' })}>
        <option value="">{T.eligeEdicion}</option>
        {ediciones.map((e) => (
          <option key={e.anio} value={e.anio}>
            {e.anio}
          </option>
        ))}
      </Selector>
      <Selector id="vincular-clasificacion" etiqueta={T.prueba} required value={datos.clasificacion} error={errores.clasificacion} disabled={!datos.anio} onChange={(e) => setDatos({ ...datos, clasificacion: e.target.value })}>
        <option value="">{datos.anio ? T.eligePrueba : T.antesLaEdicion}</option>
        {pruebas.map((p) => (
          <option key={p.clasificacion} value={p.clasificacion} disabled={p.ya_pedida}>
            {rotuloPrueba(p)}
          </option>
        ))}
      </Selector>
      <Campo id="vincular-dorsal" etiqueta={T.dorsal} required maxLength={30} autoComplete="off" value={datos.dorsal} error={errores.dorsal} ayuda={T.dorsalAyuda} onChange={(e) => setDatos({ ...datos, dorsal: e.target.value })} />
      <AreaTexto id="vincular-comentario" etiqueta={T.comentario} opcional rows={5} maxLength={1000} value={datos.comentario} error={errores.comentario} ayuda={T.comentarioAyuda} onChange={(e) => setDatos({ ...datos, comentario: e.target.value })} />
      <ErrorFormulario mensaje={general} />
      <div className="area-enlaces area-envio">
        <button type="submit" className="button" disabled={enviando}>
          {enviando ? T.enviando : T.enviarSolicitud}
        </button>
        <a className="text-link" href={RUTA_PASAPORTE}>
          {TEXTOS.cancelar}
        </a>
      </div>
    </form>
  );
}

/** Enviada: qué pasa ahora. El foco va al título, que anuncia el resultado. */
export function SolicitudEnviada({ solicitud: s, onOtra }: { solicitud: Solicitud; onOtra?: () => void }) {
  const titulo = useRef<HTMLHeadingElement>(null);
  useEffect(() => titulo.current?.focus(), []);
  return (
    <div className="area-formulario area-enviado">
      <CircleCheck className="area-icono" aria-hidden="true" />
      <h2 ref={titulo} tabIndex={-1}>
        {T.solicitudEnviada}
      </h2>
      <p>
        <strong>
          {s.prueba} · {s.anio} · {T.dorsal} {s.dorsal}
        </strong>
      </p>
      <p>{T.solicitudEnviadaTexto}</p>
      <div className="area-enlaces">
        <a className="button" href={RUTA_PASAPORTE}>
          {T.verPasaporte}
        </a>
        <button type="button" className="button secondary" onClick={onOtra}>
          {T.vincularOtra}
        </button>
      </div>
    </div>
  );
}

type DatosVincular = { pasaporte: Pasaporte; ediciones: OpcionEdicion[] };

/** Primero, si puede: con el Pasaporte cerrado no se piden las opciones. */
async function cargarVincular(): Promise<Resultado<DatosVincular>> {
  const r = await pedir<Pasaporte>('/api/area/yo/pasaporte');
  if (r.tipo !== 'ok') return r;
  if (!r.datos.puede_solicitar) return { tipo: 'ok', datos: { pasaporte: r.datos, ediciones: [] } };
  const o = await pedirOpciones();
  return o.tipo === 'ok' ? { tipo: 'ok', datos: { pasaporte: r.datos, ediciones: o.datos.ediciones } } : o;
}

export function CuerpoVincular({ resultado, enviada = null, onEnviada, onOtra, onReintentar }: { resultado: Resultado<DatosVincular> | null; enviada?: Solicitud | null; onEnviada?: (s: Solicitud) => void; onOtra?: () => void; onReintentar?: () => void }) {
  if (enviada) return <SolicitudEnviada solicitud={enviada} onOtra={onOtra} />;
  if (resultado === null) return <Estado tipo="carga" titulo={T.cargandoPruebas} />;
  if (resultado.tipo !== 'ok') return <EstadoFallo resultado={resultado} destino={RUTA_VINCULAR} onReintentar={onReintentar} />;
  const { pasaporte, ediciones } = resultado.datos;
  if (!pasaporte.disponible) return <PasaporteNoDisponible cerrado={pasaporte.acceso === 'cerrado'} />;
  if (!pasaporte.puede_solicitar)
    return (
      <Estado tipo="denegado" mensaje={T.solicitarSocios}>
        <a className="button" href={RUTA_MEMBRESIA}>
          {TEXTOS.irAMiMembresiaEnlace}
        </a>
      </Estado>
    );
  if (!ediciones.length)
    return (
      <Estado tipo="vacio" titulo={T.sinPruebas} mensaje={T.sinPruebasTexto}>
        <a className="button secondary" href={RUTA_PASAPORTE}>
          {T.irAlPasaporte}
        </a>
      </Estado>
    );
  return <FormularioVincular ediciones={ediciones} onEnviada={onEnviada} />;
}

export default function VincularParticipacion() {
  const [resultado, setResultado] = useState<Resultado<DatosVincular> | null>(null);
  const [enviada, setEnviada] = useState<Solicitud | null>(null);
  const cargar = useCallback(() => {
    setResultado(null);
    setEnviada(null);
    let vigente = true;
    void cargarVincular().then((r) => vigente && setResultado(r));
    return () => {
      vigente = false;
    };
  }, []);
  useEffect(cargar, [cargar]);
  return (
    <>
      <CabeceraArea titulo={T.vincular} descripcion={T.vincularTexto} miga={T.pasaporte} />
      <CuerpoArea estrecho>
        <CuerpoVincular resultado={resultado} enviada={enviada} onEnviada={setEnviada} onOtra={cargar} onReintentar={cargar} />
      </CuerpoArea>
    </>
  );
}
