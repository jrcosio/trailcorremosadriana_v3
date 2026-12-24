/**
 * Lo que comparten el formulario de una quedada y el de una ruta (features 020 y 021): los datos y
 * sus errores, qué pasa al enviar, y que nada de lo escrito se pierda si el envío falla o la sesión
 * caduca mientras se rellena.
 */
import { useState, type ChangeEvent, type FormEvent } from 'react';
import type { Resultado } from '../lib/api';
import { TEXTOS_QUEDADAS as T } from '../lib/quedadas';
import { TEXTOS } from '../lib/textos';
import { ErrorFormulario } from './Pagina';
import { falloDeRespuesta, type FalloRespuesta } from './SolicitudesVinculo';

export type Fallo = FalloRespuesta & { entrar?: boolean };
export type Campos<D> = keyof D & string;
export type Errores<D> = Partial<Record<Campos<D>, string>>;
type DeTexto<D> = { [C in Campos<D>]: D[C] extends string ? C : never }[Campos<D>];

export type PropsEnvio<D, Cuerpo> = {
  inicial: D;
  nueva: boolean;
  volver: string;
  /** Dónde vuelve a entrar un corredor si su sesión caduca mientras rellena; el panel tiene su propio aviso. */
  acceso?: string;
  /** Si guarda bien, quien llama cambia de pantalla; el resto de respuestas se leen aquí. */
  onGuardar: (cuerpo: Cuerpo) => Promise<Resultado<unknown>>;
  onRecargar?: () => void;
  onCambio?: () => void;
  errores?: Errores<D>;
  fallo?: Fallo | null;
};

type Reglas<D, Cuerpo> = {
  /** El elemento que recibe el foco cuando ese campo está mal. */
  id: (campo: Campos<D>) => string;
  /** En el orden en que se ven. */
  campos: readonly Campos<D>[];
  validar: (datos: D, nueva: boolean) => Errores<D>;
  cuerpo: (datos: D) => Cuerpo;
  campoDe: (mensaje: string) => Campos<D> | null;
};

const ID_ENTRAR = 'envio-volver-a-entrar';

export function useEnvio<D extends object, Cuerpo>({ inicial, nueva, acceso, onGuardar, onCambio, errores: erroresIniciales = {}, fallo: falloInicial = null }: PropsEnvio<D, Cuerpo>, reglas: Reglas<D, Cuerpo>) {
  const [datos, setDatos] = useState(inicial);
  const [errores, setErrores] = useState<Errores<D>>(erroresIniciales);
  const [fallo, setFallo] = useState(falloInicial);
  const [enviando, setEnviando] = useState(false);
  /** Un archivo a medias: hasta que termine no se puede enviar. */
  const [ocupado, setOcupado] = useState(false);

  // Mientras se guarda no se admite nada: al terminar, el formulario se vuelve a montar con lo
  // guardado, y lo tecleado entretanto desaparecería después de haberse visto escrito.
  function cambiar<C extends Campos<D>>(campo: C, valor: D[C]) {
    if (enviando) return;
    setDatos((d) => ({ ...d, [campo]: valor }));
    onCambio?.();
  }
  /** Varios a la vez, con sus errores: los de una ruta o los que salen del track. */
  function rellenar(cambio: (d: D) => D, campos: readonly Campos<D>[]) {
    if (enviando) return;
    setDatos(cambio);
    setErrores((previos) => ({ ...previos, ...Object.fromEntries(campos.map((c) => [c, undefined])) }));
    onCambio?.();
  }
  const ponerError = (campo: Campos<D>, mensaje: string) => setErrores((previos) => ({ ...previos, [campo]: mensaje || undefined }));
  const texto = (campo: DeTexto<D>) => ({
    id: reglas.id(campo),
    value: datos[campo] as string,
    error: errores[campo],
    onChange: (e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => cambiar(campo, e.target.value as D[typeof campo]),
  });
  const enfocar = (campo: Campos<D>) => requestAnimationFrame(() => document.getElementById(reglas.id(campo))?.focus());

  /** Se entra en otra pestaña: salir de esta perdería lo escrito. */
  function pedirEntrar() {
    setFallo({ mensaje: T.sesionCaducadaRellenando, entrar: true });
    requestAnimationFrame(() => document.getElementById(ID_ENTRAR)?.focus());
  }

  /** Una petición mientras se rellena, que no es el envío: subir el track o copiarlo. */
  async function pedirAparte<R>(peticion: Promise<Resultado<R>>): Promise<Resultado<R>> {
    setFallo(null);
    const r = await peticion;
    if (r.tipo === 'sin_sesion' && acceso) pedirEntrar();
    return r;
  }

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando || ocupado) return;
    setFallo(null);
    const locales = reglas.validar(datos, nueva);
    setErrores(locales);
    const primero = reglas.campos.find((c) => locales[c]);
    if (primero) return enfocar(primero);
    setEnviando(true);
    const r = await onGuardar(reglas.cuerpo(datos));
    // Publicada, el botón no vuelve: hasta que cambia la pantalla, otra pulsación la duplicaría.
    if (r.tipo === 'ok' && nueva) return;
    setEnviando(false);
    if (r.tipo === 'ok') return;
    if (r.tipo === 'sin_sesion' && acceso) return pedirEntrar();
    // El aforo corto llega como conflicto y se arregla en su campo, sin recargar (020, FR-025).
    const campo = r.tipo === 'error' || r.tipo === 'conflicto' ? reglas.campoDe(r.mensaje) : null;
    if (campo && 'mensaje' in r) {
      setErrores({ [campo]: r.mensaje } as Errores<D>);
      return enfocar(campo);
    }
    setFallo(falloDeRespuesta(r));
  }

  return { datos, errores, fallo, enviando, ocupado, setOcupado, cambiar, rellenar, ponerError, texto, pedirAparte, alEnviar };
}

type PropsPie = { fallo: Fallo | null; enviando: boolean; ocupado: boolean; boton: string; volver: string; acceso?: string; onRecargar?: () => void };

export function PieEnvio({ fallo, enviando, ocupado, boton, volver, acceso, onRecargar }: PropsPie) {
  return (
    <>
      <ErrorFormulario mensaje={fallo?.mensaje ?? ''} />
      <div className="area-enlaces area-envio">
        <button type="submit" className="button" disabled={enviando || ocupado}>
          {enviando ? T.guardando : boton}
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
    </>
  );
}
