/**
 * Una publicación entera, sin su título (feature 023; FR-013 y FR-027): la leen los socios en su
 * página y la administración en la vista previa, con el mismo componente y los mismos datos (R13).
 * Solo cambia de dónde salen los archivos, que cada audiencia pide con su sesión.
 */
import { useState } from 'react';
import { clase, fechaDelDia, TEXTOS_ASOCIACION as T, type Documento, type Publicacion } from '../lib/asociacion';
import { API_ARCHIVOS, descargarArchivo } from '../lib/quedadas';
import BotonArchivo from './BotonArchivo';
import Reparto from './Reparto';

type PropsDescarga = { archivo: Documento; de: string; base?: string; onSinSesion?: () => void };

export function DescargaDocumento({ archivo, de, base = API_ARCHIVOS, onSinSesion }: PropsDescarga) {
  return <BotonArchivo archivo={archivo} textos={T} de={de} pedir={() => descargarArchivo(`${base}/${archivo.id}`)} onSinSesion={onSinSesion} />;
}

/** Si ya no se puede ver, no deja un hueco roto. */
function Foto({ foto, base }: { foto: NonNullable<Publicacion['foto']>; base: string }) {
  const [falla, setFalla] = useState(false);
  if (falla) return null;
  return <img className="area-publicacion-foto" src={`${base}/${foto.id}`} alt={foto.alt} width={foto.ancho} height={foto.alto} onError={() => setFalla(true)} />;
}

export default function VistaPublicacion({ publicacion: p, base = API_ARCHIVOS, onSinSesion }: { publicacion: Publicacion; base?: string; onSinSesion?: () => void }) {
  return (
    <article className="area-publicacion">
      <p className="area-publicacion-datos">
        <strong>{clase(p)}</strong>
        <time dateTime={p.fecha}>{fechaDelDia(p.fecha)}</time>
        {p.ejercicio !== null && <span>Ejercicio {p.ejercicio}</span>}
      </p>
      {p.foto && <Foto key={p.foto.id} foto={p.foto} base={base} />}
      {p.extracto && <p className="area-publicacion-extracto area-texto-libre">{p.extracto}</p>}
      {p.cuerpo && <p className="area-texto-libre">{p.cuerpo}</p>}
      {p.partidas.length > 0 && <Reparto partidas={p.partidas} titulo={p.titulo} />}
      {/* `key`: tras cambiarlo, el aviso de la descarga anterior no es del nuevo. */}
      {p.archivo && <DescargaDocumento key={p.archivo.id} archivo={p.archivo} de={p.titulo} base={base} onSinSesion={onSinSesion} />}
    </article>
  );
}
