/**
 * Lo que se confirma antes de escribir a nadie (feature 024 · US1 y US3; FR-006, FR-013, FR-016 y
 * FR-020): cuántas personas lo recibirán y cuándo empezará a salir. También, la prueba.
 */
import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import Campo from '@/area/componentes/Campo';
import Dialogo from '@/area/componentes/Dialogo';
import { horaDeFormulario } from '@/area/lib/quedadas';
import { validarCorreo } from '@/area/lib/validacion';
import { CATEGORIAS, errorCuando, textoAudiencia, textoSalida, urlDePrevision, type EnvioPanel } from './lib/envios';
import Recuento, { usePrevision } from './Recuento';

const ESPERA_FECHA = 300;

type PropsBotones = { enviando: boolean; boton: string; haciendo: string; volver?: string; bloqueado?: boolean; onCerrar?: () => void; onConfirmar?: () => void };

/** Sin `onConfirmar`, envía el formulario que los contiene. */
function Botones({ enviando, boton, haciendo, volver = 'Volver', bloqueado = false, onCerrar, onConfirmar }: PropsBotones) {
  return (
    <div className="area-dialogo-botones">
      <button type="button" className="button secondary" onClick={onCerrar} disabled={enviando}>
        {volver}
      </button>
      <button type={onConfirmar ? 'button' : 'submit'} className="button" onClick={onConfirmar} disabled={enviando || bloqueado}>
        {enviando ? haciendo : boton}
      </button>
    </div>
  );
}

export function Confirmacion({ titulo, children, ...botones }: PropsBotones & { titulo: string; children: ReactNode }) {
  return (
    <Dialogo abierto titulo={titulo} onCerrar={() => !botones.enviando && botones.onCerrar?.()}>
      {children}
      <Botones {...botones} />
    </Dialogo>
  );
}

function Fallo({ texto }: { texto: string }) {
  return texto ? (
    <p className="error-message" role="alert">
      {texto}
    </p>
  ) : null;
}

type PropsConfirmar = {
  e: EnvioPanel;
  programar: boolean;
  enviando: boolean;
  /** Devuelve lo que haya que decir sin cerrar, como que el número ha cambiado; vacío si ya está. */
  onConfirmar: (destinatarios: number, cuando: string | null) => Promise<string>;
  onCerrar: () => void;
};

const aQuienes = (n: number) => (n === 1 ? '1 persona' : `${n} personas`);

export default function ConfirmarEnvio({ e, programar, enviando, onConfirmar, onCerrar }: PropsConfirmar) {
  const [cuando, setCuando] = useState('');
  /** La fecha con la que se ha contado: espera a que se deje de escribir. */
  const [asentada, setAsentada] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [fallo, setFallo] = useState('');
  useEffect(() => {
    const t = setTimeout(() => setAsentada(errorCuando(cuando) ? '' : cuando), ESPERA_FECHA);
    return () => clearTimeout(t);
  }, [cuando]);
  const { r, repetir } = usePrevision(urlDePrevision({ categoria: e.categoria, audiencia: e.audiencia, plan_id: String(e.plan_id ?? '') }, asentada));
  const cuantas = r?.tipo === 'ok' ? r.datos.destinatarios : 0;
  // Con una fecha mal, el botón no se apaga: al pulsarlo dice qué le pasa.
  const contando = cuantas === 0 || (programar && !errorCuando(cuando) && asentada !== cuando);

  async function alEnviar(ev: FormEvent) {
    ev.preventDefault();
    if (enviando || contando || r?.tipo !== 'ok') return;
    const falta = programar ? errorCuando(cuando) : null;
    setError(falta);
    if (falta) return document.getElementById('envio-cuando')?.focus();
    setFallo('');
    const queda = await onConfirmar(r.datos.destinatarios, programar ? cuando : null);
    if (!queda) return;
    setFallo(queda);
    repetir();
  }

  const verbo = programar ? 'Programar para' : 'Enviar a';
  return (
    <Dialogo abierto titulo={programar ? 'Programar el envío' : '¿Enviarlo ahora?'} onCerrar={() => !enviando && onCerrar()}>
      <form noValidate onSubmit={(ev) => void alEnviar(ev)} aria-busy={enviando || undefined}>
        <p>
          <strong>{e.asunto}</strong>
          <br />
          {CATEGORIAS[e.categoria]} · {textoAudiencia(e)}
        </p>
        {programar && (
          <Campo
            id="envio-cuando"
            etiqueta="Fecha y hora"
            type="datetime-local"
            required
            min={horaDeFormulario(new Date().toISOString())}
            ayuda="Hora peninsular."
            value={cuando}
            error={error}
            onChange={(ev) => {
              setCuando(ev.target.value);
              setError(null);
            }}
          />
        )}
        <Recuento r={r} onReintentar={repetir} />
        {r?.tipo === 'ok' && cuantas > 0 && (!programar || asentada) && <p>{textoSalida(r.datos, programar)}</p>}
        <p>{programar ? 'Los destinatarios se vuelven a calcular a la hora de salir. Hasta entonces podrás cancelarlo.' : 'Un correo enviado no se puede recoger.'}</p>
        <Fallo texto={fallo} />
        <Botones enviando={enviando} boton={cuantas ? `${verbo} ${aQuienes(cuantas)}` : programar ? 'Programar' : 'Enviar'} haciendo="Confirmando…" bloqueado={contando} onCerrar={onCerrar} />
      </form>
    </Dialogo>
  );
}

type PropsPrueba = { enviando: boolean; fallo: string; onConfirmar: (correo: string) => void; onCerrar: () => void };

export function DialogoPrueba({ enviando, fallo, onConfirmar, onCerrar }: PropsPrueba) {
  const [correo, setCorreo] = useState('');
  const [error, setError] = useState<string | null>(null);
  function alEnviar(ev: FormEvent) {
    ev.preventDefault();
    if (enviando) return;
    const falta = validarCorreo(correo);
    setError(falta);
    if (falta) document.getElementById('envio-prueba')?.focus();
    else onConfirmar(correo.trim());
  }
  return (
    <Dialogo abierto titulo="Enviar una prueba" onCerrar={() => !enviando && onCerrar()}>
      <form noValidate onSubmit={alEnviar} aria-busy={enviando || undefined}>
        <p>Llega solo a la dirección que escribas, con «[Prueba]» en el asunto y un nombre de ejemplo. Sale a cualquier hora y no cambia nada del envío.</p>
        <Campo id="envio-prueba" etiqueta="Correo" type="email" autoComplete="email" required maxLength={254} value={correo} error={error} onChange={(ev) => setCorreo(ev.target.value)} />
        <Fallo texto={fallo} />
        <Botones enviando={enviando} boton="Enviar la prueba" haciendo="Enviando…" onCerrar={onCerrar} />
      </form>
    </Dialogo>
  );
}
