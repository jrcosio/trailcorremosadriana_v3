/**
 * Ficha de una ruta (feature 021, US2 a US6; FR-006, FR-007, FR-012, FR-021, FR-026 y FR-029): sus
 * datos, el track, el perfil y las próximas quedadas que la usan. Su autor, además, la edita, la
 * retira o la vuelve a publicar.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { Archive, CalendarPlus, ExternalLink, Pencil } from 'lucide-react';
import BotonTrack from '../componentes/BotonTrack';
import { Datos } from '../componentes/Datos';
import Dialogo from '../componentes/Dialogo';
import Estado from '../componentes/Estado';
import { useEnPausa } from '../componentes/Modulo';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import PerfilAltitud from '../componentes/PerfilAltitud';
import { falloDeRespuesta, type FalloRespuesta } from '../componentes/SolicitudesVinculo';
import type { Resultado } from '../lib/api';
import { textoDesnivel, textoKm } from '../lib/pasaporte';
import { DIFICULTADES, fechaLarga, rutaQuedada, TEXTOS_QUEDADAS as TQ } from '../lib/quedadas';
import { cambiarEstadoRuta, pedirRuta, RUTA_BIBLIOTECA, rutaEditarRuta, rutaFicha, rutaOrganizarCon, TEXTOS_RUTAS as T, textoMasQuedadas, type Ruta } from '../lib/rutas';
import { TEXTOS } from '../lib/textos';
import { esDeModulo } from '../lib/textosModulos';
import { EstadoFallo } from './Pasaporte';
import { SoloSocios } from './Rutas';

/** También la retirada de otra persona: no se distinguen (FR-005). */
export function RutaNoExiste() {
  return (
    <Estado tipo="vacio" titulo={T.noExiste} mensaje={T.noExisteTexto}>
      <a className="button" href={RUTA_BIBLIOTECA}>
        {T.verTodas}
      </a>
    </Estado>
  );
}

/** Wikiloc se abre aparte y no sabe de qué página viene la visita (FR-012). */
export function EnlaceWikiloc({ url }: { url: string }) {
  return (
    <a className="text-link area-ruta-wikiloc" href={url} target="_blank" rel="noopener noreferrer">
      <ExternalLink size={16} aria-hidden="true" /> {T.verWikiloc} <span className="area-oculto">{T.otraPestana}</span>
    </a>
  );
}

function LaRuta({ ruta: r }: { ruta: Ruta }) {
  return (
    <section className="area-formulario" aria-labelledby="titulo-ruta">
      <h2 id="titulo-ruta">{T.laRuta}</h2>
      <p className="area-texto-libre">{r.descripcion}</p>
      <Datos
        filas={[
          [T.puntoSalida, r.punto_salida],
          [TQ.distancia, textoKm(r.distancia_km)],
          [TQ.desnivel, textoDesnivel(r.desnivel_m)],
          [TQ.dificultad, DIFICULTADES[r.dificultad]],
          [T.creadaPor, r.autor],
        ]}
      />
    </section>
  );
}

function ElTrack({ ruta: r, onSinSesion }: { ruta: Ruta; onSinSesion?: () => void }) {
  return (
    <section className="area-formulario" aria-labelledby="titulo-track">
      <h2 id="titulo-track">{TQ.trackGpx}</h2>
      <p>{r.gpx ? T.trackTexto : T.sinTrack}</p>
      {/* `key`: tras editarla, el aviso de la descarga anterior no es del track nuevo. */}
      {r.gpx && <BotonTrack key={r.gpx.id} track={r.gpx} onSinSesion={onSinSesion} />}
      {r.wikiloc_url && <EnlaceWikiloc url={r.wikiloc_url} />}
    </section>
  );
}

function ProximasQuedadas({ ruta: r }: { ruta: Ruta }) {
  const mas = textoMasQuedadas(r);
  const enPausa = useEnPausa('entrenamientos');
  return (
    <section className="area-formulario area-quedada-ancha" aria-labelledby="titulo-quedadas">
      <h2 id="titulo-quedadas">{T.proximas}</h2>
      {r.quedadas.length ? (
        <ul className="area-ruta-quedadas">
          {r.quedadas.map((q) => (
            <li key={q.id}>
              <a className="text-link area-ruta-enlace" href={rutaQuedada(q.id)}>
                {q.titulo}
              </a>
              <span>
                <time dateTime={q.inicio}>{fechaLarga(q.inicio)}</time> · {q.punto_encuentro}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p>{T.sinQuedadas}</p>
      )}
      {mas && <p>{mas}</p>}
      {r.organizador && r.estado === 'publicada' && !enPausa && (
        <a className="button secondary" href={rutaOrganizarCon(r.id)}>
          <CalendarPlus size={16} aria-hidden="true" /> {T.organizarCon}
        </a>
      )}
    </section>
  );
}

type PropsTuRuta = { ruta: Ruta; onCambio?: (r: Ruta, aviso: string) => void; onActualizar?: () => void; onSinSesion?: () => void; confirmando?: boolean; fallo?: FalloRespuesta | null };

export function TuRuta({ ruta: r, onCambio, onActualizar, onSinSesion, confirmando = false, fallo: falloInicial = null }: PropsTuRuta) {
  const [confirmar, setConfirmar] = useState(confirmando);
  const [enviando, setEnviando] = useState(false);
  const [fallo, setFallo] = useState(falloInicial);
  const publicada = r.estado === 'publicada';
  const enPausa = useEnPausa('entrenamientos');

  async function cambiar(accion: 'retirar' | 'publicar') {
    if (enviando) return;
    setEnviando(true);
    setFallo(null);
    const respuesta = await cambiarEstadoRuta(r.id, r.version ?? 0, accion);
    setEnviando(false);
    setConfirmar(false);
    if (respuesta.tipo === 'ok') return onCambio?.(respuesta.datos, accion === 'retirar' ? T.yaRetirada : T.yaPublicada);
    if (respuesta.tipo === 'sin_sesion') return onSinSesion?.();
    // Ya no es suya: con la designación revocada, o borrada la cuenta en otra pestaña.
    if (respuesta.tipo === 'no_disponible' || (respuesta.tipo === 'denegado' && !esDeModulo(respuesta.mensaje))) return onActualizar?.();
    setFallo(falloDeRespuesta(respuesta));
  }

  // En pausa solo se puede retirar (025, FR-021).
  if (enPausa && !publicada) return null;
  return (
    <section className="area-formulario area-quedada-ancha" aria-labelledby="titulo-tu-ruta" aria-busy={enviando || undefined}>
      <h2 id="titulo-tu-ruta">{T.tuRuta}</h2>
      <ErrorFormulario mensaje={fallo?.mensaje ?? ''} />
      <div className="area-enlaces area-envio">
        {fallo?.recargar && (
          <button type="button" className="button" onClick={onActualizar}>
            {TEXTOS.recargar}
          </button>
        )}
        {!enPausa && (
          <a className="button secondary" href={rutaEditarRuta(r.id)}>
            <Pencil size={16} aria-hidden="true" /> {T.editar}
          </a>
        )}
        {publicada ? (
          <button type="button" className="button secondary" onClick={() => setConfirmar(true)}>
            <Archive size={16} aria-hidden="true" /> {T.retirar}
          </button>
        ) : (
          <button type="button" className="button secondary" aria-disabled={enviando || undefined} onClick={() => cambiar('publicar')}>
            {enviando ? T.publicando : T.volverAPublicar}
          </button>
        )}
      </div>
      <Dialogo abierto={confirmar} titulo={T.confirmarRetirar} onCerrar={() => !enviando && setConfirmar(false)}>
        <p>{T.confirmarRetirarTexto}</p>
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={() => setConfirmar(false)} disabled={enviando}>
            {T.noRetirar}
          </button>
          <button type="button" className="button" onClick={() => cambiar('retirar')} disabled={enviando}>
            {enviando ? T.retirando : T.retirar}
          </button>
        </div>
      </Dialogo>
    </section>
  );
}

type PropsCuerpo = { resultado: Resultado<Ruta> | null; id: string; aviso?: string; onCambio?: (r: Ruta, aviso: string) => void; onReintentar?: () => void; onSinSesion?: () => void };

export function CuerpoRuta({ resultado, id, aviso = '', onCambio, onReintentar, onSinSesion }: PropsCuerpo) {
  const hecho = useRef<HTMLParagraphElement>(null);
  // El botón pulsado desaparece: el foco va a lo que ha pasado, que así se lee.
  useEffect(() => {
    if (aviso) hecho.current?.focus();
  }, [aviso]);
  if (resultado === null) return <Estado tipo="carga" titulo={T.cargandoFicha} />;
  if (resultado.tipo === 'no_disponible') return <RutaNoExiste />;
  if (resultado.tipo === 'denegado') return <SoloSocios motivo={resultado.mensaje} />;
  if (resultado.tipo !== 'ok') return <EstadoFallo resultado={resultado} destino={rutaFicha(id)} onReintentar={onReintentar} />;
  const r = resultado.datos;
  return (
    <div className="area-quedada">
      {aviso && (
        <p ref={hecho} tabIndex={-1} className="success-message area-quedada-ancha area-plaza-hecha">
          {aviso}
        </p>
      )}
      {r.estado === 'retirada' && (
        <div className="area-quedada-ancha area-quedada-cancelada">
          <Archive size={22} aria-hidden="true" />
          <div>
            <p>
              <strong>{T.estaRetirada}</strong>
            </p>
            <p>{T.estaRetiradaTexto}</p>
          </div>
        </div>
      )}
      <LaRuta ruta={r} />
      <ElTrack ruta={r} onSinSesion={onSinSesion} />
      {r.perfil && (
        <section className="area-formulario area-quedada-ancha" aria-labelledby="titulo-perfil">
          <h2 id="titulo-perfil">{T.perfil}</h2>
          <PerfilAltitud perfil={r.perfil} />
        </section>
      )}
      <ProximasQuedadas ruta={r} />
      {r.editable && <TuRuta key={r.version} ruta={r} onCambio={onCambio} onActualizar={onReintentar} onSinSesion={onSinSesion} />}
      <p className="area-quedada-ancha">
        <a className="text-link" href={RUTA_BIBLIOTECA}>
          {T.verTodas}
        </a>
      </p>
    </div>
  );
}

export default function FichaRuta({ id }: { id: string }) {
  const [resultado, setResultado] = useState<Resultado<Ruta> | null>(null);
  const [aviso, setAviso] = useState('');
  const cargar = useCallback(() => {
    setResultado(null);
    setAviso('');
    let vigente = true;
    void pedirRuta(id).then((r) => vigente && setResultado(r));
    return () => {
      vigente = false;
    };
  }, [id]);
  useEffect(cargar, [cargar]);
  return (
    <>
      <CabeceraArea titulo={resultado?.tipo === 'ok' ? resultado.datos.titulo : T.ruta} miga={T.rutas} />
      <CuerpoArea>
        <CuerpoRuta
          resultado={resultado}
          id={id}
          aviso={aviso}
          onReintentar={cargar}
          onSinSesion={() => setResultado({ tipo: 'sin_sesion', mensaje: '' })}
          onCambio={(r, texto) => {
            setResultado({ tipo: 'ok', datos: r });
            setAviso(texto);
          }}
        />
      </CuerpoArea>
    </>
  );
}
