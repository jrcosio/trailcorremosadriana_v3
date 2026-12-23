/**
 * Formulario de una ruta de la biblioteca (feature 021, US1, US5 y US6; R12): el mismo para quien
 * organiza y para el panel. El track va antes que la distancia y el desnivel porque los propone.
 */
import { useState } from 'react';
import type { Resultado } from '../lib/api';
import { DIFICULTADES, TEXTOS_QUEDADAS as TQ, type Dificultad } from '../lib/quedadas';
import { avisoDelTrack, campoDeRuta, CAMPOS_RUTA, comparar, conElTrack, cuerpoRuta, LIMITES_RUTA, TEXTOS_RUTAS as T, validarRuta, type Analisis, type CampoRuta, type CuerpoRuta, type DatosRuta, type TrackSubido } from '../lib/rutas';
import Campo, { AreaTexto, Grupo, Selector } from './Campo';
import CampoTrack from './CampoTrack';
import { PieEnvio, useEnvio, type PropsEnvio } from './envio';

type Props = PropsEnvio<DatosRuta, CuerpoRuta> & {
  onSubir: (archivo: File) => Promise<Resultado<TrackSubido>>;
  /** Lo que dice el track recién subido; solo para las pruebas. */
  analisis?: Analisis | null;
};

const idCampo = (campo: CampoRuta) => `ruta-${campo}`;
const REGLAS = { id: idCampo, campos: CAMPOS_RUTA, validar: validarRuta, cuerpo: cuerpoRuta, campoDe: campoDeRuta };
const MEDIDAS = ['distancia_km', 'desnivel_m'] as const;

export default function FormularioRuta({ onSubir, analisis: analisisInicial, ...props }: Props) {
  const { nueva, volver, acceso, onRecargar } = props;
  const { datos, errores, fallo, enviando, ocupado, setOcupado, cambiar, rellenar, ponerError, texto, pedirAparte, alEnviar } = useEnvio(props, REGLAS);
  // Sin definir hasta que se sube uno: del que ya tenía la ruta no hay nada que proponer.
  const [analisis, setAnalisis] = useState<Analisis | null | undefined>(analisisInicial);

  function alCambiarTrack(track: TrackSubido | null) {
    const nuevo = track ? track.analisis : undefined;
    setAnalisis(nuevo);
    const vacias = MEDIDAS.filter((m) => !datos[m].trim() && nuevo?.[m] != null);
    rellenar((d) => conElTrack({ ...d, gpx: track && { id: track.id, nombre: track.nombre, tamano: track.tamano } }, nuevo ?? null), ['gpx', ...vacias]);
  }

  const aviso = avisoDelTrack(datos, analisis);
  return (
    <form className="area-formulario area-quedada-formulario" onSubmit={alEnviar} noValidate aria-busy={enviando || undefined}>
      <Grupo titulo={T.laRuta}>
        <Campo {...texto('titulo')} etiqueta={T.titulo} required maxLength={LIMITES_RUTA.titulo} autoComplete="off" />
        <Campo {...texto('punto_salida')} etiqueta={T.puntoSalida} required maxLength={LIMITES_RUTA.punto_salida} autoComplete="off" ayuda={T.puntoSalidaAyuda} />
        <AreaTexto {...texto('descripcion')} etiqueta={T.descripcionCampo} required rows={5} maxLength={LIMITES_RUTA.descripcion} ayuda={T.descripcionAyuda} />
      </Grupo>
      <Grupo titulo={TQ.elRecorrido}>
        <CampoTrack id={idCampo('gpx')} track={datos.gpx} error={errores.gpx} ayuda={T.trackAyuda} listo={T.trackListo} onSubir={(archivo) => pedirAparte(onSubir(archivo))} onSubiendo={setOcupado} onCambio={alCambiarTrack} onError={(mensaje) => ponerError('gpx', mensaje)} />
        <div className="area-propuesta">
          <p role="status">{aviso}</p>
          {analisis && comparar(datos, analisis).distintas.length > 0 && (
            <button
              type="button"
              className="text-link"
              onClick={() => {
                rellenar((d) => conElTrack(d, analisis, true), MEDIDAS);
                // El botón desaparece: el foco pasa a lo que se acaba de rellenar.
                document.getElementById(idCampo('distancia_km'))?.focus();
              }}
            >
              {T.usarDelTrack}
            </button>
          )}
        </div>
        <div className="area-pareja">
          <Campo {...texto('distancia_km')} etiqueta={TQ.distanciaKm} required inputMode="decimal" maxLength={6} autoComplete="off" />
          <Campo {...texto('desnivel_m')} etiqueta={TQ.desnivelM} required inputMode="numeric" maxLength={6} autoComplete="off" />
        </div>
        <Selector id={idCampo('dificultad')} etiqueta={TQ.dificultad} required value={datos.dificultad} error={errores.dificultad} onChange={(e) => cambiar('dificultad', e.target.value as Dificultad | '')}>
          <option value="">{TQ.eligeDificultad}</option>
          {Object.entries(DIFICULTADES).map(([valor, nombre]) => (
            <option key={valor} value={valor}>
              {nombre}
            </option>
          ))}
        </Selector>
        <Campo {...texto('wikiloc_url')} etiqueta={T.wikiloc} type="url" opcional maxLength={LIMITES_RUTA.wikiloc_url} autoComplete="off" ayuda={T.wikilocAyuda} />
      </Grupo>
      <PieEnvio fallo={fallo} enviando={enviando} ocupado={ocupado} boton={nueva ? T.publicar : TQ.guardarCambios} volver={volver} acceso={acceso} onRecargar={onRecargar} />
    </form>
  );
}
