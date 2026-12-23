/**
 * Una publicación de la asociación (feature 023, US3 a US5; FR-027). La que esta persona no puede ver
 * responde como la que no existe (FR-003).
 */
import { useCallback, useEffect, useState } from 'react';
import Estado from '../componentes/Estado';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import VistaPublicacion from '../componentes/VistaPublicacion';
import type { Resultado } from '../lib/api';
import { pedirPublicacion, rutaPublicacion, TEXTOS_ASOCIACION as T, urlDeSeccion, type Publicacion } from '../lib/asociacion';
import { EstadoFallo } from './Pasaporte';

type PropsCuerpo = { resultado: Resultado<Publicacion> | null; id: string; onReintentar?: () => void; onSinSesion?: () => void };

export function CuerpoPublicacion({ resultado, id, onReintentar, onSinSesion }: PropsCuerpo) {
  if (resultado === null) return <Estado tipo="carga" titulo={T.cargandoFicha} />;
  if (resultado.tipo === 'no_disponible')
    return (
      <Estado tipo="vacio" titulo={T.noExiste} mensaje={T.noExisteTexto}>
        <a className="button" href={urlDeSeccion(null)}>
          {T.volver}
        </a>
      </Estado>
    );
  if (resultado.tipo !== 'ok') return <EstadoFallo resultado={resultado} destino={rutaPublicacion(id)} onReintentar={onReintentar} />;
  const p = resultado.datos;
  return (
    <>
      <div className="area-formulario">
        <VistaPublicacion publicacion={p} onSinSesion={onSinSesion} />
      </div>
      <p className="area-publicacion-enlace">
        {/* Al año de lo que se estaba leyendo. */}
        <a className="text-link" href={urlDeSeccion(p.ejercicio)}>
          {T.volver}
        </a>
      </p>
    </>
  );
}

export default function FichaPublicacion({ id }: { id: string }) {
  const [resultado, setResultado] = useState<Resultado<Publicacion> | null>(null);
  const cargar = useCallback(() => {
    setResultado(null);
    let vigente = true;
    void pedirPublicacion(id).then((r) => vigente && setResultado(r));
    return () => {
      vigente = false;
    };
  }, [id]);
  useEffect(cargar, [cargar]);
  return (
    <>
      <CabeceraArea titulo={resultado?.tipo === 'ok' ? resultado.datos.titulo : T.asociacion} miga={T.asociacion} />
      <CuerpoArea>
        <CuerpoPublicacion resultado={resultado} id={id} onReintentar={cargar} onSinSesion={() => setResultado({ tipo: 'sin_sesion', mensaje: '' })} />
      </CuerpoArea>
    </>
  );
}
