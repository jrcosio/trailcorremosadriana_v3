/**
 * El texto de un correo tal como llegará, con su pie (features 017 y 024). Lo comparten las plantillas,
 * cuyos enlaces son inventados y se enseñan con su dirección sin poder pulsarse, y la vista previa de
 * un envío, donde conviene poder comprobarlos.
 */
import type { BloquePlantilla, ParteCorreo } from './lib/api';

type Props = { etiqueta: string; bloques: BloquePlantilla[]; pie: BloquePlantilla[]; conEnlaces?: boolean };

function Enlace({ url, texto }: { url: string; texto: string }) {
  return (
    <a href={url} target="_blank" rel="noopener noreferrer">
      {texto}
      <span className="area-oculto"> (se abre en otra pestaña)</span>
    </a>
  );
}

/** Un enlace que ocupa su propia línea. */
function EnSuLinea({ parte, conEnlaces }: { parte: ParteCorreo; conEnlaces: boolean }) {
  if (!parte.url) return parte.texto;
  if (conEnlaces) return <Enlace url={parte.url} texto={parte.texto} />;
  return (
    <>
      <strong>{parte.texto}</strong>
      <span className="area-admin-enlace-ejemplo">{parte.url}</span>
    </>
  );
}

function DentroDelTexto({ parte, conEnlaces }: { parte: ParteCorreo; conEnlaces: boolean }) {
  if (!parte.url) return parte.texto;
  if (conEnlaces) return <Enlace url={parte.url} texto={parte.texto} />;
  return <strong>{parte.texto === parte.url ? parte.texto : `${parte.texto} (${parte.url})`}</strong>;
}

function Bloques({ bloques, conEnlaces }: { bloques: BloquePlantilla[]; conEnlaces: boolean }) {
  return bloques.map((b, i) => <p key={i}>{'partes' in b ? b.partes.map((parte, n) => <DentroDelTexto key={n} parte={parte} conEnlaces={conEnlaces} />) : <EnSuLinea parte={b} conEnlaces={conEnlaces} />}</p>);
}

export default function CorreoCompuesto({ etiqueta, bloques, pie, conEnlaces = false }: Props) {
  return (
    <div className="area-admin-correo-ejemplo" role="group" aria-label={etiqueta}>
      <Bloques bloques={bloques} conEnlaces={conEnlaces} />
      {pie.length > 0 && (
        <div className="area-admin-pie-ejemplo">
          <Bloques bloques={pie} conEnlaces={conEnlaces} />
        </div>
      )}
    </div>
  );
}
