/**
 * Formulario de una quedada (feature 020, US2, US9 y US10; research R18): el mismo para el
 * organizador y para el panel, que aportan cómo se guarda y cómo se sube el track.
 *
 * Los errores salen junto a su campo y nada de lo escrito se pierde si el envío falla. Pensado
 * para el móvil: una columna, teclados numéricos y controles del propio dispositivo (FR-028).
 */
import { useState, type ChangeEvent, type FormEvent, type ReactNode } from 'react';
import { Info, Paperclip, Upload } from 'lucide-react';
import type { Resultado } from '../lib/api';
import {
  AUDIENCIAS,
  avisoConInscritos,
  campoDeQuedada,
  CAMPOS_QUEDADA,
  cuerpoQuedada,
  DIFICULTADES,
  LIMITES,
  textoTamano,
  TEXTOS_QUEDADAS as T,
  TRACK_MAXIMO,
  validarQuedada,
  type Audiencia,
  type CampoQuedada,
  type CuerpoQuedada,
  type DatosQuedada,
  type Dificultad,
  type ErroresQuedada,
  type Track,
} from '../lib/quedadas';
import { TEXTOS } from '../lib/textos';
import Campo, { AreaTexto, Ayuda, descritoPor, Selector } from './Campo';
import { ErrorFormulario } from './Pagina';
import { falloDeRespuesta, type FalloRespuesta } from './SolicitudesVinculo';

type Props = {
  inicial: DatosQuedada;
  nueva: boolean;
  inscritos?: number;
  volver: string;
  /** Dónde vuelve a entrar un corredor si su sesión caduca mientras rellena; el panel tiene su propio aviso. */
  acceso?: string;
  /** Si guarda bien, quien llama cambia de pantalla; el resto de respuestas se leen aquí. */
  onGuardar: (cuerpo: CuerpoQuedada) => Promise<Resultado<unknown>>;
  onSubir: (archivo: File) => Promise<Resultado<Track>>;
  onRecargar?: () => void;
  onCambio?: () => void;
  errores?: ErroresQuedada;
  fallo?: Fallo | null;
};

type Fallo = FalloRespuesta & { entrar?: boolean };
const ID_ENTRAR = 'quedada-volver-a-entrar';

const idCampo = (campo: CampoQuedada) => (campo === 'audiencia' ? 'quedada-audiencia-socios' : `quedada-${campo}`);

type PropsTrack = { track: Track | null; error?: string; onSubir: Props['onSubir']; onCambio: (track: Track | null) => void; onError: (mensaje: string) => void; onSubiendo: (subiendo: boolean) => void };

function CampoTrack({ track, error, onSubir, onCambio, onError, onSubiendo }: PropsTrack) {
  const [estado, setEstado] = useState<'' | 'subiendo' | 'listo' | 'quitado'>('');
  const id = idCampo('gpx');

  async function alElegir(e: ChangeEvent<HTMLInputElement>) {
    const campo = e.currentTarget;
    const archivo = campo.files?.[0];
    // Vacío otra vez: elegir el mismo archivo tras un error también avisa.
    campo.value = '';
    if (!archivo || estado === 'subiendo') return;
    onError('');
    if (archivo.size > TRACK_MAXIMO) return onError(T.trackGrande);
    setEstado('subiendo');
    onSubiendo(true);
    const r = await onSubir(archivo);
    onSubiendo(false);
    setEstado(r.tipo === 'ok' ? 'listo' : '');
    if (r.tipo === 'ok') onCambio(r.datos);
    else onError(falloDeRespuesta(r).mensaje);
  }

  function quitar() {
    onCambio(null);
    onError('');
    setEstado('quitado');
    // El botón desaparece: el foco pasa a lo que queda en su sitio.
    document.getElementById(id)?.focus();
  }

  const aviso = estado === 'subiendo' ? T.subiendoTrack : estado === 'listo' ? T.trackListo : estado === 'quitado' ? T.trackQuitado : '';
  return (
    <div className="area-campo area-track">
      <span className="area-track-titulo" id={`${id}-titulo`}>
        {T.trackGpx} <span className="area-opcional">(opcional)</span>
      </span>
      {track && (
        <p className="area-track-archivo">
          <Paperclip size={16} aria-hidden="true" /> {track.nombre} <small>{textoTamano(track.tamano)}</small>
        </p>
      )}
      <div className="area-enlaces">
        {/* Sin `accept`: hay móviles que no reconocen «.gpx» y no dejarían elegirlo. Lo que vale es el contenido, y lo mira el servidor. */}
        <input id={id} className="area-oculto" type="file" aria-labelledby={`${id}-titulo ${id}-boton`} aria-invalid={error ? true : undefined} aria-describedby={descritoPor(id, true, Boolean(error))} onChange={alElegir} />
        <label id={`${id}-boton`} htmlFor={id} className="button secondary area-track-boton">
          <Upload size={16} aria-hidden="true" /> {track ? T.cambiarTrack : T.elegirTrack}
        </label>
        {track && (
          <button type="button" className="text-link" onClick={quitar}>
            {T.quitarTrack}
          </button>
        )}
      </div>
      <span className="area-track-estado" role="status">
        {aviso}
      </span>
      <Ayuda id={id} ayuda={T.trackAyuda} error={error} />
    </div>
  );
}

function OpcionAudiencia({ valor, elegida, onElegir }: { valor: Audiencia; elegida: boolean; onElegir: (a: Audiencia) => void }) {
  const id = `quedada-audiencia-${valor}`;
  return (
    <div className="area-opcion">
      <input id={id} type="radio" name="quedada-audiencia" value={valor} checked={elegida} aria-describedby={`${id}-explica`} onChange={() => onElegir(valor)} />
      <label htmlFor={id}>
        <strong>{AUDIENCIAS[valor].titulo}</strong>
      </label>
      <p id={`${id}-explica`} className="form-help">
        {AUDIENCIAS[valor].explica}
      </p>
    </div>
  );
}

function Grupo({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <fieldset className="area-grupo area-quedada-grupo">
      <legend>{titulo}</legend>
      {children}
    </fieldset>
  );
}

export default function FormularioQuedada({ inicial, nueva, inscritos = 0, volver, acceso, onGuardar, onSubir, onRecargar, onCambio, errores: erroresIniciales = {}, fallo: falloInicial = null }: Props) {
  const [datos, setDatos] = useState(inicial);
  const [errores, setErrores] = useState(erroresIniciales);
  const [fallo, setFallo] = useState(falloInicial);
  const [enviando, setEnviando] = useState(false);
  const [subiendo, setSubiendo] = useState(false);

  function cambiar<C extends CampoQuedada>(campo: C, valor: DatosQuedada[C]) {
    setDatos((d) => ({ ...d, [campo]: valor }));
    onCambio?.();
  }
  const texto = (campo: Exclude<CampoQuedada, 'gpx' | 'audiencia' | 'dificultad'>) => ({
    id: idCampo(campo),
    value: datos[campo],
    error: errores[campo],
    onChange: (e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => cambiar(campo, e.target.value),
  });
  const enfocar = (campo: CampoQuedada) => requestAnimationFrame(() => document.getElementById(idCampo(campo))?.focus());

  /** Se entra en otra pestaña: salir de esta perdería lo escrito. */
  function pedirEntrar() {
    setFallo({ mensaje: T.sesionCaducadaRellenando, entrar: true });
    requestAnimationFrame(() => document.getElementById(ID_ENTRAR)?.focus());
  }

  async function subir(archivo: File) {
    setFallo(null);
    const r = await onSubir(archivo);
    if (r.tipo === 'sin_sesion' && acceso) pedirEntrar();
    return r;
  }

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando || subiendo) return;
    setFallo(null);
    const locales = validarQuedada(datos, nueva);
    setErrores(locales);
    const primero = CAMPOS_QUEDADA.find((c) => locales[c]);
    if (primero) return enfocar(primero);
    setEnviando(true);
    const r = await onGuardar(cuerpoQuedada(datos));
    // Publicada, el botón no vuelve: hasta que cambia la pantalla, otra pulsación la duplicaría.
    if (r.tipo === 'ok' && nueva) return;
    setEnviando(false);
    if (r.tipo === 'ok') return;
    if (r.tipo === 'sin_sesion' && acceso) return pedirEntrar();
    // El aforo corto llega como conflicto y se arregla en su campo, sin recargar (FR-025).
    const campo = r.tipo === 'error' || r.tipo === 'conflicto' ? campoDeQuedada(r.mensaje) : null;
    if (campo && 'mensaje' in r) {
      setErrores({ [campo]: r.mensaje });
      return enfocar(campo);
    }
    setFallo(falloDeRespuesta(r));
  }

  const aviso = nueva ? '' : avisoConInscritos(inscritos);
  return (
    <form className="area-formulario area-quedada-formulario" onSubmit={alEnviar} noValidate aria-busy={enviando || undefined}>
      {aviso && (
        <p className="info-bar area-aviso">
          <Info size={18} aria-hidden="true" />
          <span>{aviso}</span>
        </p>
      )}
      <Grupo titulo={T.losDatos}>
        <Campo {...texto('titulo')} etiqueta={T.titulo} required maxLength={LIMITES.titulo} autoComplete="off" />
        <div className="area-pareja">
          <Campo {...texto('inicio')} etiqueta={T.inicio} type="datetime-local" required ayuda={T.inicioAyuda} />
          <Campo {...texto('limite_inscripcion')} etiqueta={T.limiteInscripcion} type="datetime-local" opcional ayuda={T.limiteAyuda} />
        </div>
        <Campo {...texto('punto_encuentro')} etiqueta={T.puntoEncuentro} required maxLength={LIMITES.punto_encuentro} autoComplete="off" ayuda={T.puntoAyuda} />
        <Campo {...texto('responsable')} etiqueta={T.responsable} required maxLength={LIMITES.responsable} autoComplete="off" ayuda={T.responsableAyuda} />
      </Grupo>
      <Grupo titulo={T.elRecorrido}>
        <AreaTexto {...texto('recorrido')} etiqueta={T.recorrido} required rows={4} maxLength={LIMITES.recorrido} />
        <div className="area-pareja">
          <Campo {...texto('distancia_km')} etiqueta={T.distanciaKm} required inputMode="decimal" maxLength={6} autoComplete="off" />
          <Campo {...texto('desnivel_m')} etiqueta={T.desnivelM} required inputMode="numeric" maxLength={6} autoComplete="off" />
        </div>
        <div className="area-pareja">
          <Selector id={idCampo('dificultad')} etiqueta={T.dificultad} required value={datos.dificultad} error={errores.dificultad} onChange={(e) => cambiar('dificultad', e.target.value as Dificultad | '')}>
            <option value="">{T.eligeDificultad}</option>
            {Object.entries(DIFICULTADES).map(([valor, nombre]) => (
              <option key={valor} value={valor}>
                {nombre}
              </option>
            ))}
          </Selector>
          <Campo {...texto('ritmo')} etiqueta={T.ritmo} required maxLength={LIMITES.ritmo} autoComplete="off" ayuda={T.ritmoAyuda} />
        </div>
        <CampoTrack track={datos.gpx} error={errores.gpx} onSubir={subir} onSubiendo={setSubiendo} onCambio={(track) => cambiar('gpx', track)} onError={(mensaje) => setErrores((previos) => ({ ...previos, gpx: mensaje || undefined }))} />
      </Grupo>
      <Grupo titulo={T.paraQuienVenga}>
        <AreaTexto {...texto('descripcion')} etiqueta={T.descripcionCampo} opcional rows={4} maxLength={LIMITES.descripcion} />
        <AreaTexto {...texto('recomendaciones')} etiqueta={T.recomendaciones} opcional rows={3} maxLength={LIMITES.recomendaciones} ayuda={T.recomendacionesAyuda} />
        <Campo {...texto('aforo')} etiqueta={T.plazas} opcional inputMode="numeric" maxLength={3} autoComplete="off" ayuda={T.plazasAyuda} />
        <fieldset className="area-opciones area-quedada-audiencia">
          <legend>{T.quienPuedeVerla}</legend>
          {(['socios', 'cuentas'] as const).map((a) => (
            <OpcionAudiencia key={a} valor={a} elegida={datos.audiencia === a} onElegir={(valor) => cambiar('audiencia', valor)} />
          ))}
          {errores.audiencia && <span className="area-error-campo">{errores.audiencia}</span>}
        </fieldset>
      </Grupo>
      <ErrorFormulario mensaje={fallo?.mensaje ?? ''} />
      <div className="area-enlaces area-envio">
        <button type="submit" className="button" disabled={enviando || subiendo}>
          {enviando ? T.guardando : nueva ? T.publicar : T.guardarCambios}
        </button>
        {fallo?.entrar && acceso && (
          <a id={ID_ENTRAR} className="button secondary" href={acceso} target="_blank" rel="noopener">
            {TEXTOS.volverAEntrar} <span className="area-oculto">(se abre en otra pestaña)</span>
          </a>
        )}
        {fallo?.recargar && onRecargar && (
          <button type="button" className="button secondary" onClick={onRecargar}>
            {TEXTOS.recargar}
          </button>
        )}
        <a className="text-link" href={volver}>
          {TEXTOS.cancelar}
        </a>
      </div>
    </form>
  );
}
