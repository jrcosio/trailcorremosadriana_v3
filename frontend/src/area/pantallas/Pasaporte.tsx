/**
 * Pasaporte (feature 019, US1, US4 y US5; research R7 a R10 y R15).
 *
 * El resumen, las participaciones verificadas con su diploma, las que ahora no cuentan, las marcas
 * y las solicitudes. Los datos son los de la clasificación publicada en ese momento: lo que falta
 * se muestra con una raya, nunca con un cero (FR-030). Cerrado, o «solo socios» para quien nunca lo
 * ha sido, el servidor no manda nada más que el porqué. Resuelve los cinco estados del área.
 */
import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { Download, Plus } from 'lucide-react';
import Estado from '../componentes/Estado';
import { useEnPausa } from '../componentes/Modulo';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import SolicitudesVinculo, { falloDeRespuesta } from '../componentes/SolicitudesVinculo';
import { MENSAJE_RED, type Resultado } from '../lib/api';
import { INICIO_AREA } from '../lib/destino';
import {
  cargarPasaporte,
  CAUSAS_EN_PAUSA,
  guardarArchivo,
  pedirDiploma,
  RUTA_PASAPORTE,
  RUTA_VINCULAR,
  textoDesnivel,
  textoDiferencia,
  textoFaltan,
  textoKm,
  textoRitmo,
  TEXTOS_PASAPORTE as T,
  type DatosPantalla,
  type EnPausa,
  type Historial,
  type Marca,
  type Participacion,
  type ResumenPasaporte,
  type Solicitud,
} from '../lib/pasaporte';
import { RUTA_MEMBRESIA } from '../lib/renovacion';
import { TEXTOS } from '../lib/textos';
import { MODULOS_AREA } from '../lib/textosModulos';

/** Lo que falta: una raya a la vista y «Sin dato» para el lector de pantalla (FR-030). */
export function Raya() {
  return (
    <>
      <span aria-hidden="true">—</span>
      <span className="area-oculto">{T.sinDato}</span>
    </>
  );
}

function Dato({ children }: { children: ReactNode }) {
  return children === null || children === '' ? <Raya /> : children;
}

export function Resumen({ resumen: r }: { resumen: ResumenPasaporte }) {
  const datos: [string, ReactNode, string][] = [
    [T.ediciones, r.ediciones, ''],
    [T.pruebas, r.pruebas, ''],
    [T.kilometros, r.km === null ? null : textoKm(r.km), textoFaltan(r.sin_km)],
    [T.desnivel, r.desnivel === null ? null : textoDesnivel(r.desnivel), textoFaltan(r.sin_desnivel)],
  ];
  return (
    <section aria-labelledby="titulo-resumen">
      <h2 id="titulo-resumen" className="area-subtitulo">
        {T.resumen}
      </h2>
      <dl className="area-cifras">
        {datos.map(([rotulo, valor, falta]) => (
          <div key={rotulo}>
            <dt>{rotulo}</dt>
            <dd>
              <strong>
                <Dato>{valor}</Dato>
              </strong>
              {falta && <small>{falta}</small>}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

/** La descarga con su espera y su error al lado (R15). */
export function BotonDiploma({ participacion: p, error: errorInicial = '' }: { participacion: Participacion; error?: string }) {
  const [estado, setEstado] = useState<'reposo' | 'preparando' | 'hecho'>('reposo');
  const [error, setError] = useState(errorInicial);

  async function descargar() {
    if (estado === 'preparando') return;
    setEstado('preparando');
    setError('');
    const r = await pedirDiploma(p.id);
    if (r.tipo === 'ok') {
      guardarArchivo(r.datos.archivo, r.datos.nombre);
      return setEstado('hecho');
    }
    setEstado('reposo');
    setError(falloDeRespuesta(r).mensaje);
  }

  return (
    <div className="area-diploma">
      <button type="button" className="text-link" onClick={descargar} aria-disabled={estado === 'preparando' || undefined} aria-label={`${T.descargarDiploma}: ${p.prueba}, ${p.anio}`}>
        <Download size={16} aria-hidden="true" />
        {estado === 'preparando' ? T.preparandoDiploma : T.descargarDiploma}
      </button>
      <span className="area-oculto" role="status">
        {estado === 'preparando' ? T.preparandoDiploma : estado === 'hecho' ? T.diplomaDescargado : ''}
      </span>
      {error && (
        <p className="area-error-campo" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

const COLUMNAS = [T.edicion, T.prueba, T.dorsal, T.tiempo, T.puesto, T.categoria, T.ritmo, T.estado, T.diploma] as const;

/** «3.º Veterana», «Veterana» si no se puede saber el puesto, o raya (FR-026). */
function Categoria({ p }: { p: Participacion }) {
  if (!p.categoria) return <Raya />;
  if (p.puesto_categoria === null) return <>{p.categoria}</>;
  return (
    <>
      {p.puesto_categoria}.º <small>{p.categoria}</small>
    </>
  );
}

/**
 * Tabla que a 1000 px o menos se lee como fichas. Al cambiar `display`, los navegadores olvidan
 * que es una tabla: los papeles explícitos la conservan para el lector de pantalla.
 */
export function TablaParticipaciones({ participaciones }: { participaciones: Participacion[] }) {
  const celdas = (p: Participacion): ReactNode[] => [
    <Dato>{p.dorsal}</Dato>,
    <Dato>{p.tiempo}</Dato>,
    p.puesto === null ? <Raya /> : `${p.puesto}.º`,
    <Categoria p={p} />,
    p.ritmo === null ? <Raya /> : textoRitmo(p.ritmo),
    p.estado || (p.terminada ? T.terminada : <Raya />),
    p.diploma ? (
      <BotonDiploma participacion={p} />
    ) : (
      <>
        <span aria-hidden="true">—</span>
        <span className="area-oculto">{T.sinDiploma}</span>
      </>
    ),
  ];
  return (
    <table className="area-tabla" role="table">
      <thead role="rowgroup">
        <tr role="row">
          {COLUMNAS.map((c) => (
            <th key={c} scope="col" role="columnheader">
              {c}
            </th>
          ))}
        </tr>
      </thead>
      <tbody role="rowgroup">
        {participaciones.map((p) => (
          <tr key={p.id} role="row">
            <td role="cell" data-rotulo={T.edicion}>
              {p.anio}
            </td>
            <th scope="row" role="rowheader">
              {p.prueba}
              {p.km !== null && <small>{textoKm(p.km)}</small>}
            </th>
            {celdas(p).map((contenido, i) => (
              <td key={COLUMNAS[i + 2]} role="cell" data-rotulo={COLUMNAS[i + 2]}>
                <span>{contenido}</span>
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function NoCuentan({ enPausa }: { enPausa: EnPausa[] }) {
  if (!enPausa.length) return null;
  return (
    <section aria-labelledby="titulo-pausa">
      <h2 id="titulo-pausa" className="area-subtitulo">
        {T.enPausa}
      </h2>
      <p className="area-intro">{T.enPausaTexto}</p>
      <ul className="area-pausa">
        {enPausa.map((e) => (
          <li key={e.id}>
            <strong>
              {e.prueba} · {e.anio}
            </strong>{' '}
            · {T.dorsal} {e.dorsal}
            <span>{CAUSAS_EN_PAUSA[e.causa]}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Marcas({ marcas }: { marcas: Marca[] }) {
  if (!marcas.length) return null;
  return (
    <section aria-labelledby="titulo-marcas">
      <h2 id="titulo-marcas" className="area-subtitulo">
        {T.marcas}
      </h2>
      <p className="area-intro">{T.marcasTexto}</p>
      <div className="area-marcas">
        {marcas.map((m) => (
          <article className="area-marca" key={`${m.prueba}-${m.km}`}>
            <h3>
              {m.prueba} · {textoKm(m.km)}
            </h3>
            <p>
              {T.mejorMarca}: <strong>{m.mejor.tiempo}</strong> ({m.mejor.anio})
            </p>
            <ol>
              {m.evolucion.map((e, i) => (
                <li key={e.anio}>
                  <span>
                    {e.anio} · {e.tiempo}
                  </span>
                  {e.diferencia !== null && <small>{textoDiferencia(e.diferencia, m.evolucion[i - 1].anio)}</small>}
                </li>
              ))}
            </ol>
          </article>
        ))}
      </div>
    </section>
  );
}

function BotonVincular({ puedeSolicitar }: { puedeSolicitar: boolean }) {
  // En pausa no se solicita: lo dice el aviso que encabeza la página (025).
  if (useEnPausa('pasaporte')) return null;
  if (puedeSolicitar)
    return (
      <a className="button" href={RUTA_VINCULAR}>
        <Plus size={18} aria-hidden="true" />
        {T.vincular}
      </a>
    );
  return (
    <p>
      {T.solicitarSocios}{' '}
      <a className="text-link" href={RUTA_MEMBRESIA}>
        {TEXTOS.irAMiMembresiaEnlace}
      </a>
    </p>
  );
}

/** Aviso con salto a las solicitudes que esperan una respuesta del corredor. */
function EsperaRespuesta({ solicitudes }: { solicitudes: Solicitud[] }) {
  const enPausa = useEnPausa('pasaporte');
  const cuantas = solicitudes.filter((s) => s.estado === 'requiere_informacion').length;
  if (!cuantas || enPausa) return null;
  return (
    <div className="info-bar area-aviso">
      <p>
        {cuantas === 1 ? T.esperaTuRespuesta : T.esperanTuRespuesta}{' '}
        <a className="text-link" href="#solicitudes">
          {T.verSolicitudes}
        </a>
      </p>
    </div>
  );
}

/** El contenido de quien puede consultarlo. */
export function PasaporteAbierto({ historial: h, solicitudes, puedeSolicitar, onActualizada, onRecargar }: { historial: Historial; solicitudes: Solicitud[]; puedeSolicitar: boolean; onActualizada?: (s: Solicitud) => void; onRecargar?: () => void }) {
  const hay = h.participaciones.length > 0;
  const abiertas = solicitudes.some((s) => s.estado === 'pendiente' || s.estado === 'requiere_informacion');
  if (!hay && !h.en_pausa.length && !solicitudes.length)
    return (
      <Estado tipo="vacio" titulo={T.sinParticipaciones} mensaje={T.sinParticipacionesTexto}>
        <div className="area-estado-accion">
          <BotonVincular puedeSolicitar={puedeSolicitar} />
        </div>
      </Estado>
    );
  return (
    <div className="area-pasaporte">
      <EsperaRespuesta solicitudes={solicitudes} />
      <BotonVincular puedeSolicitar={puedeSolicitar} />
      {/* Sin ninguna terminada no hay nada que sumar: sin cifras a cero (US4, escenario 7). */}
      {h.resumen.pruebas > 0 && <Resumen resumen={h.resumen} />}
      {hay && (
        <section aria-labelledby="titulo-participaciones">
          <h2 id="titulo-participaciones" className="area-subtitulo">
            {T.participaciones}
          </h2>
          <p className="area-intro">{T.participacionesTexto}</p>
          <TablaParticipaciones participaciones={h.participaciones} />
        </section>
      )}
      {!hay && !h.en_pausa.length && abiertas && <p className="area-intro">{T.esperandoPrimera}</p>}
      <NoCuentan enPausa={h.en_pausa} />
      <Marcas marcas={h.marcas} />
      <SolicitudesVinculo solicitudes={solicitudes} puedeSolicitar={puedeSolicitar} onActualizada={onActualizada} onRecargar={onRecargar} />
    </div>
  );
}

/** Cerrado o «solo socios»: por qué, y qué puede hacer (FR-001, FR-002). */
export function PasaporteNoDisponible({ cerrado }: { cerrado: boolean }) {
  return cerrado ? (
    <Estado tipo="vacio" titulo={TEXTOS.disponibleProximamente} mensaje={MODULOS_AREA.pasaporte.cerrado}>
      <a className="button secondary" href={INICIO_AREA}>
        {TEXTOS.volverAlInicio}
      </a>
    </Estado>
  ) : (
    <Estado tipo="denegado" titulo={T.soloSocios} mensaje={T.soloSociosTexto}>
      <a className="button" href={RUTA_MEMBRESIA}>
        {TEXTOS.irAMiMembresiaEnlace}
      </a>
    </Estado>
  );
}

/** Los estados que no son «ok», iguales en las dos pantallas del Pasaporte. */
export function EstadoFallo({ resultado, destino, onReintentar }: { resultado: Exclude<Resultado<unknown>, { tipo: 'ok' }>; destino: string; onReintentar?: () => void }) {
  if (resultado.tipo === 'sin_sesion') return <Estado tipo="sesion_caducada" destino={destino} />;
  if (resultado.tipo === 'denegado') return <Estado tipo="denegado" mensaje={resultado.mensaje} />;
  if (resultado.tipo === 'no_disponible') return <Estado tipo="vacio" titulo={TEXTOS.noDisponible} />;
  return <Estado tipo="error" mensaje={resultado.mensaje || MENSAJE_RED} onReintentar={onReintentar} />;
}

export function CuerpoPasaporte({ resultado, onActualizada, onReintentar }: { resultado: Resultado<DatosPantalla> | null; onActualizada?: (s: Solicitud) => void; onReintentar?: () => void }) {
  if (resultado === null) return <Estado tipo="carga" titulo={T.cargando} />;
  if (resultado.tipo !== 'ok') return <EstadoFallo resultado={resultado} destino={RUTA_PASAPORTE} onReintentar={onReintentar} />;
  const { pasaporte, solicitudes } = resultado.datos;
  if (!pasaporte.disponible) return <PasaporteNoDisponible cerrado={pasaporte.acceso === 'cerrado'} />;
  return <PasaporteAbierto historial={pasaporte} solicitudes={solicitudes} puedeSolicitar={pasaporte.puede_solicitar} onActualizada={onActualizada} onRecargar={onReintentar} />;
}

export default function Pasaporte() {
  const [resultado, setResultado] = useState<Resultado<DatosPantalla> | null>(null);
  const cargar = useCallback(() => {
    setResultado(null);
    let vigente = true;
    void cargarPasaporte().then((r) => vigente && setResultado(r));
    return () => {
      vigente = false;
    };
  }, []);
  useEffect(cargar, [cargar]);
  // El aviso del inicio lleva a las solicitudes, que aún no existen cuando el navegador llega.
  const listo = resultado?.tipo === 'ok';
  useEffect(() => {
    if (listo && window.location.hash === '#solicitudes') document.getElementById('solicitudes')?.scrollIntoView();
  }, [listo]);

  const actualizar = (nueva: Solicitud) =>
    setResultado((r) => (r?.tipo === 'ok' ? { ...r, datos: { ...r.datos, solicitudes: r.datos.solicitudes.map((s) => (s.id === nueva.id ? nueva : s)) } } : r));

  return (
    <>
      <CabeceraArea titulo={T.pasaporte} descripcion={T.descripcion} miga={T.pasaporte} />
      <CuerpoArea>
        <CuerpoPasaporte resultado={resultado} onActualizada={actualizar} onReintentar={cargar} />
      </CuerpoArea>
    </>
  );
}
