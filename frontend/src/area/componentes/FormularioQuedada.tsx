/**
 * Formulario de una quedada (feature 020, US2, US9 y US10; research R18): el mismo para el
 * organizador y para el panel, que aportan cómo se guarda y cómo se sube el track.
 *
 * Los errores salen junto a su campo y nada de lo escrito se pierde si el envío falla. Pensado
 * para el móvil: una columna, teclados numéricos y controles del propio dispositivo (FR-028).
 */
import type { ChangeEvent } from 'react';
import { Info } from 'lucide-react';
import type { Resultado } from '../lib/api';
import {
  AUDIENCIAS,
  avisoConInscritos,
  campoDeQuedada,
  CAMPOS_QUEDADA,
  cuerpoQuedada,
  DIFICULTADES,
  LIMITES,
  TEXTOS_QUEDADAS as T,
  validarQuedada,
  type Audiencia,
  type CampoQuedada,
  type CuerpoQuedada,
  type DatosQuedada,
  type Dificultad,
  type Track,
} from '../lib/quedadas';
import type { FuenteRutas, RutaElegible } from '../lib/rutas';
import Campo, { AreaTexto, Grupo, Selector } from './Campo';
import CampoTrack from './CampoTrack';
import { PieEnvio, useEnvio, type PropsEnvio } from './envio';
import RutaDeLaQuedada, { useRutaDeQuedada } from './RutaDeLaQuedada';

type Props = PropsEnvio<DatosQuedada, CuerpoQuedada> & {
  inscritos?: number;
  onSubir: (archivo: File) => Promise<Resultado<Track>>;
  /** De dónde se eligen las rutas (021). */
  rutas: FuenteRutas;
  /** La ruta con la que empieza, si se llega desde su ficha. Ya cargada: si llegara después, pisaría lo escrito. */
  rutaInicial?: RutaElegible | null;
};

const idCampo = (campo: CampoQuedada) => (campo === 'audiencia' ? 'quedada-audiencia-socios' : `quedada-${campo}`);
const REGLAS = { id: idCampo, campos: CAMPOS_QUEDADA, validar: validarQuedada, cuerpo: cuerpoQuedada, campoDe: campoDeQuedada };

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

export default function FormularioQuedada({ inscritos = 0, onSubir, rutas, rutaInicial = null, ...props }: Props) {
  const { nueva, volver, acceso, onRecargar } = props;
  const envio = useEnvio(props, REGLAS);
  const { datos, errores, fallo, enviando, ocupado, setOcupado, cambiar, ponerError, texto, pedirAparte, alEnviar } = envio;
  const ruta = useRutaDeQuedada(envio, rutas, rutaInicial);

  const aviso = nueva ? '' : avisoConInscritos(inscritos);
  return (
    <form className="area-formulario area-quedada-formulario" onSubmit={alEnviar} noValidate aria-busy={enviando || undefined}>
      {aviso && (
        <p className="info-bar area-aviso">
          <Info size={18} aria-hidden="true" />
          <span>{aviso}</span>
        </p>
      )}
      <RutaDeLaQuedada id={idCampo('ruta')} estado={ruta} elegida={datos.ruta} error={errores.ruta} fuente={rutas} ocupado={ocupado} />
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
          <Selector id={idCampo('dificultad')} etiqueta={T.dificultad} required value={datos.dificultad} error={errores.dificultad} onChange={(e: ChangeEvent<HTMLSelectElement>) => cambiar('dificultad', e.target.value as Dificultad | '')}>
            <option value="">{T.eligeDificultad}</option>
            {Object.entries(DIFICULTADES).map(([valor, nombre]) => (
              <option key={valor} value={valor}>
                {nombre}
              </option>
            ))}
          </Selector>
          <Campo {...texto('ritmo')} etiqueta={T.ritmo} required maxLength={LIMITES.ritmo} autoComplete="off" ayuda={T.ritmoAyuda} />
        </div>
        {/* `key`: con otra ruta, lo que dijera del track anterior ya no viene al caso. */}
        <CampoTrack key={ruta.vez} id={idCampo('gpx')} track={datos.gpx} error={errores.gpx} ayuda={T.trackAyuda} listo={T.trackListo} onSubir={(archivo) => pedirAparte(onSubir(archivo))} onSubiendo={setOcupado} bloqueado={ruta.copiando} onCambio={(track) => cambiar('gpx', track)} onError={(mensaje) => ponerError('gpx', mensaje)} />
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
      <PieEnvio fallo={fallo} enviando={enviando} ocupado={ocupado} boton={nueva ? T.publicar : T.guardarCambios} volver={volver} acceso={acceso} onRecargar={onRecargar} />
    </form>
  );
}
