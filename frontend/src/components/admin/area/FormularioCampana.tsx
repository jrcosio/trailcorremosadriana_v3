/**
 * Datos de una campaña (feature 022 · US1; FR-002 a FR-005). En borrador basta el título. Ya abierta
 * no puede quedarse sin nada de lo que hizo falta para abrirla. Cerrada, solo se corrige la recogida.
 */
import Campo, { AreaTexto, Casilla } from '@/area/componentes/Campo';
import { PieEnvio, useEnvio, type PropsEnvio } from '@/area/componentes/envio';
import { campoDeCampana, CAMPOS_CAMPANA, CAMPOS_CERRADA, cuerpoCampana, LIMITES, RUTA_CAMPANAS, validarCampana, type CuerpoCampana, type DatosCampana } from './lib/articulos';

type Props = Omit<PropsEnvio<DatosCampana, CuerpoCampana>, 'volver'> & { completa?: boolean; cerrada?: boolean };

export default function FormularioCampana({ completa = false, cerrada = false, ...props }: Props) {
  const { datos, errores, fallo, enviando, ocupado, texto, cambiar, alEnviar } = useEnvio(
    { ...props, volver: RUTA_CAMPANAS },
    { id: (c) => `campana-${c}`, campos: cerrada ? CAMPOS_CERRADA : CAMPOS_CAMPANA, validar: (d) => validarCampana(d, completa || cerrada), cuerpo: cuerpoCampana, campoDe: campoDeCampana },
  );
  const recogida = (
    <>
      <AreaTexto etiqueta="Lugar y modo de recogida" rows={3} maxLength={LIMITES.recogida} ayuda="Los socios lo ven antes de pedir y en el correo que les avisa." {...texto('recogida')} />
      <AreaTexto etiqueta="Fechas de recogida" rows={2} maxLength={LIMITES.recogida_fechas} ayuda="Si aún no se saben, dilo: podrás cambiarlas cuando quieras." {...texto('recogida_fechas')} />
    </>
  );
  return (
    <form className="admin-card area-admin-formulario" noValidate onSubmit={alEnviar} aria-busy={enviando || undefined} aria-labelledby="campana-datos">
      <h3 id="campana-datos">Datos de la campaña</h3>
      {cerrada ? (
        <>
          <p>La campaña está cerrada: solo se puede cambiar la recogida.</p>
          {recogida}
        </>
      ) : (
        <>
          <Campo etiqueta="Título" required maxLength={LIMITES.titulo} {...texto('titulo')} />
          <AreaTexto etiqueta="Descripción" rows={3} maxLength={LIMITES.descripcion} {...texto('descripcion')} />
          <div className="area-pareja">
            <Campo etiqueta="Inicio del plazo" type="datetime-local" ayuda="En hora peninsular." {...texto('inicio')} />
            <Campo etiqueta="Fin del plazo" type="datetime-local" ayuda="Después ya no se puede pedir." {...texto('fin')} />
          </div>
          {recogida}
          <AreaTexto etiqueta="Condiciones" rows={7} maxLength={LIMITES.condiciones} ayuda="Quien pide las acepta. Incluye cómo se anula, se cambia o se devuelve." {...texto('condiciones')} />
          <Casilla id="campana-fabricacion" etiqueta="Hay que encargar la fabricación" ayuda="Añade el paso «En producción» a sus pedidos." checked={datos.fabricacion} error={errores.fabricacion} onChange={(e) => cambiar('fabricacion', e.target.checked)} />
        </>
      )}
      <PieEnvio fallo={fallo} enviando={enviando} ocupado={ocupado} boton={props.nueva ? 'Guardar borrador' : 'Guardar los cambios'} volver={RUTA_CAMPANAS} onRecargar={props.onRecargar} />
    </form>
  );
}
