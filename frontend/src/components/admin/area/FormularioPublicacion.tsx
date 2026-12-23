/**
 * Datos de una publicación (feature 023 · US1, US6 y US8; FR-005 a FR-009, FR-015 y FR-016). Los
 * campos dependen del tipo, que solo se elige al crearla. En borrador basta el título.
 */
import Campo, { AreaTexto, Casilla, Selector } from '@/area/componentes/Campo';
import CampoArchivo, { NombreArchivo } from '@/area/componentes/CampoArchivo';
import { PieEnvio, useEnvio, type PropsEnvio } from '@/area/componentes/envio';
import { CATEGORIAS, TIPOS, type Categoria, type TipoPublicacion } from '@/area/lib/asociacion';
import Partidas, { primeraMala } from './Partidas';
import { ARCHIVO_MAXIMO, AUDIENCIAS, campoDe, CAMPOS_DE, CAMPOS_PUBLICACION, envioDe, LIMITES, RUTA_PUBLICACIONES, subirFoto, subirPdf, validar, type Audiencia, type DatosPublicacion, type EnvioPublicacion, type FotoFormulario } from './lib/publicaciones';

const PDF = { titulo: 'Archivo PDF', elegir: 'Elegir un PDF', cambiar: 'Cambiar el PDF', quitar: 'Quitar el PDF', subiendo: 'Subiendo el PDF…', listo: 'PDF subido. Se adjuntará al guardar.', quitado: 'El PDF se quitará al guardar.', grande: 'El PDF no puede superar 10 MB.' };
const FOTO = { titulo: 'Foto', elegir: 'Elegir una foto', cambiar: 'Cambiar la foto', quitar: 'Quitar la foto', subiendo: 'Subiendo la foto…', listo: 'Foto subida. Se guardará con la publicación.', quitado: 'La foto se quitará al guardar.', grande: 'La foto no puede superar 10 MB.' };

const QUIENES: Record<Audiencia, string> = { socios: 'los socios con la cuota al día', cuentas: 'todas las cuentas, también quien no es socio' };

const AYUDA_TIPO: Record<TipoPublicacion, string> = {
  boletin: 'Lo que cuenta la asociación. Puede llevar una foto y un PDF.',
  documento: 'Estatutos, actas, convocatorias o memorias, en PDF o como texto.',
  resumen_economico: 'El destino de las aportaciones de un ejercicio, por conceptos.',
};
const AYUDA_EJERCICIO: Record<TipoPublicacion, string> = {
  boletin: 'El año en el que saldrá.',
  documento: 'Vacío si vale para todos, como los estatutos.',
  resumen_economico: 'Solo puede haber un resumen publicado de cada año.',
};

function FotoElegida({ foto }: { foto: FotoFormulario }) {
  return (
    <p className="area-foto-elegida">
      {/* Decorativa: su descripción se escribe justo debajo. */}
      {foto.vista && <img src={foto.vista} alt="" width={foto.ancho} height={foto.alto} />}
      <small>
        {foto.ancho} × {foto.alto} píxeles
      </small>
    </p>
  );
}

type Props = Omit<PropsEnvio<DatosPublicacion, EnvioPublicacion>, 'volver' | 'acceso'> & {
  publicada?: boolean;
  /** Quién la ve ahora, si está publicada: ampliarlo se confirma (FR-016). */
  audienciaActual?: Audiencia;
};

export default function FormularioPublicacion({ publicada = false, audienciaActual, ...props }: Props) {
  const amplia = (d: DatosPublicacion) => publicada && audienciaActual === 'socios' && d.audiencia === 'cuentas';
  const { datos, errores, fallo, enviando, ocupado, setOcupado, texto, cambiar, ponerError, pedirAparte, alEnviar } = useEnvio(
    // Si la sesión caduca, se entra en otra pestaña y no se pierde lo escrito.
    { ...props, volver: RUTA_PUBLICACIONES, acceso: '/admin' },
    { id: (c) => (c === 'partidas' ? primeraMala() : `publicacion-${c}`), campos: CAMPOS_PUBLICACION, validar: (d) => validar(d, { publicada, amplia: amplia(d) }), cuerpo: envioDe, campoDe },
  );
  const lleva = (campo: keyof DatosPublicacion) => CAMPOS_DE[datos.tipo].includes(campo);
  const quienes = QUIENES[datos.audiencia];
  return (
    <form className="admin-card area-admin-formulario" noValidate onSubmit={alEnviar} aria-busy={enviando || undefined} aria-labelledby="publicacion-datos">
      <h3 id="publicacion-datos">Contenido</h3>
      {publicada && <p className="info-bar area-aviso">Está publicada: los cambios se verán en cuanto los guardes.</p>}
      {props.nueva && (
        <Selector id="publicacion-tipo" etiqueta="Tipo" ayuda={`${AYUDA_TIPO[datos.tipo]} Después no se puede cambiar.`} value={datos.tipo} error={errores.tipo} onChange={(e) => cambiar('tipo', e.target.value as TipoPublicacion)}>
          {Object.entries(TIPOS).map(([valor, nombre]) => (
            <option key={valor} value={valor}>
              {nombre}
            </option>
          ))}
        </Selector>
      )}
      <Campo etiqueta="Título" required maxLength={LIMITES.titulo} {...texto('titulo')} />
      {lleva('categoria') && (
        <Selector id="publicacion-categoria" etiqueta="Categoría" value={datos.categoria} error={errores.categoria} onChange={(e) => cambiar('categoria', e.target.value as Categoria | '')}>
          <option value="">Elige qué documento es</option>
          {Object.entries(CATEGORIAS).map(([valor, nombre]) => (
            <option key={valor} value={valor}>
              {nombre}
            </option>
          ))}
        </Selector>
      )}
      <div className="area-pareja">
        <Campo etiqueta="Fecha" type="date" required ayuda="La que se verá. No programa nada: se ve al publicar." {...texto('fecha')} />
        <Campo etiqueta="Ejercicio" inputMode="numeric" maxLength={4} opcional={datos.tipo === 'documento'} ayuda={AYUDA_EJERCICIO[datos.tipo]} {...texto('ejercicio')} />
      </div>
      {lleva('partidas') && <Partidas filas={datos.partidas} error={errores.partidas} onCambio={(filas) => cambiar('partidas', filas)} />}
      <AreaTexto etiqueta="Extracto" opcional rows={2} maxLength={LIMITES.extracto} ayuda="Una o dos frases, para la lista." {...texto('extracto')} />
      <AreaTexto etiqueta="Texto" opcional={datos.tipo !== 'boletin'} rows={10} maxLength={LIMITES.cuerpo} ayuda="Deja una línea en blanco entre los párrafos. Se muestra tal cual lo escribas." {...texto('cuerpo')} />
      {lleva('foto') && (
        <>
          <CampoArchivo
            id="publicacion-foto"
            textos={FOTO}
            accept="image/jpeg,image/png,image/webp"
            maximo={ARCHIVO_MAXIMO}
            elegido={datos.foto && <FotoElegida foto={datos.foto} />}
            error={errores.foto}
            ayuda={`JPG, PNG o WebP, hasta 10 MB. La verán ${quienes}. Se guarda reducida y sin la ubicación ni los demás datos de la original.`}
            onSubir={(archivo) => pedirAparte(subirFoto(archivo))}
            onCambio={(foto) => cambiar('foto', foto)}
            onError={(mensaje) => ponerError('foto', mensaje)}
            onSubiendo={setOcupado}
          />
          {datos.foto && <Campo etiqueta="Descripción de la foto" required maxLength={LIMITES.foto_alt} ayuda="Lo que se ve en ella, para quien no puede verla." {...texto('foto_alt')} />}
        </>
      )}
      <CampoArchivo
        id="publicacion-archivo"
        textos={PDF}
        accept="application/pdf"
        maximo={ARCHIVO_MAXIMO}
        elegido={datos.archivo && <NombreArchivo {...datos.archivo} />}
        error={errores.archivo}
        ayuda={`Uno, de hasta 10 MB. Lo podrán descargar ${quienes}. Revisa antes los datos personales que contenga: se entrega tal como lo subas.`}
        onSubir={(archivo) => pedirAparte(subirPdf(archivo))}
        onCambio={(archivo) => cambiar('archivo', archivo)}
        onError={(mensaje) => ponerError('archivo', mensaje)}
        onSubiendo={setOcupado}
      />
      <Selector id="publicacion-audiencia" etiqueta="Quién puede verla" value={datos.audiencia} error={errores.audiencia} ayuda={datos.audiencia === 'socios' ? 'Solo quien tenga la cuota al día.' : 'Cualquiera que tenga cuenta en el área, también quien no es socio.'} onChange={(e) => cambiar('audiencia', e.target.value as Audiencia)}>
        {Object.entries(AUDIENCIAS).map(([valor, nombre]) => (
          <option key={valor} value={valor}>
            {nombre}
          </option>
        ))}
      </Selector>
      {amplia(datos) && <Casilla id="publicacion-confirma" etiqueta="Confirmo que la podrá ver también quien no es socio" checked={datos.confirma} error={errores.confirma} onChange={(e) => cambiar('confirma', e.target.checked)} />}
      <PieEnvio fallo={fallo} enviando={enviando} ocupado={ocupado} boton={props.nueva ? 'Guardar borrador' : 'Guardar los cambios'} volver={RUTA_PUBLICACIONES} acceso="/admin" onRecargar={props.onRecargar} />
    </form>
  );
}
