/**
 * Los avisos en la ficha del socio (feature 017 · US6, FR-028 y FR-029): los últimos, con su
 * resultado, y «Reenviar un aviso», que solo ofrece los que describen la situación de hoy y pide
 * confirmarlo. El reenvío sale con los datos actuales y no altera el automático.
 */
import { useEffect, useRef, useState } from 'react';
import { Mail } from 'lucide-react';
import Dialogo from '@/area/componentes/Dialogo';
import { fechaHoraPeninsular } from '@/area/lib/formato';
import { enviarPanel, type AvisosSocio, type SocioFicha, type TipoAviso } from './lib/api';
import { CeldaResultado, CeldaTipo, MensajeAccion, RUTA_AVISOS, type AvisoAccion } from './Avisos';

export const SIN_AVISOS = 'Todavía no se le ha enviado ningún aviso.';
export const NADA_QUE_REENVIAR = 'Ahora mismo no hay ningún aviso que se le pueda reenviar.';
export const CUENTA_NO_ACTIVA = 'La cuenta no está activa: no se le puede enviar ningún aviso.';
export const REENVIO_EN_COLA = 'El aviso está en la cola y saldrá en unos momentos.';

type PropsVista = { a: AvisosSocio; socioId: number; cuentaActiva: boolean; ahora: Date; onReenviar?: () => void };

export function VistaAvisosSocio({ a, socioId, cuentaActiva, ahora, onReenviar }: PropsVista) {
  return (
    <>
      {a.ultimos.length > 0 ? (
        <div className="admin-table-wrap" role="region" aria-label="Últimos avisos del socio" tabIndex={0}>
          <table className="admin-table area-admin-tabla-avisos">
            <thead>
              <tr>
                <th scope="col">Aviso</th>
                <th scope="col">Tocaba el</th>
                <th scope="col">Resultado</th>
              </tr>
            </thead>
            <tbody>
              {a.ultimos.map((f) => (
                <tr key={f.id}>
                  <CeldaTipo a={f} />
                  <td>{fechaHoraPeninsular(f.debido_en)}</td>
                  <CeldaResultado a={f} ahora={ahora} />
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>{SIN_AVISOS}</p>
      )}
      {a.total > a.ultimos.length && (
        <p className="area-admin-ver-avisos">
          <a className="text-link" href={`${RUTA_AVISOS}?estado=enviado&socio=${socioId}`}>
            Ver los {a.total} avisos de este socio
          </a>
        </p>
      )}
      {onReenviar && a.reenviables.length > 0 ? (
        <button type="button" className="button secondary area-admin-reenviar" onClick={onReenviar}>
          <Mail size={16} aria-hidden="true" /> Reenviar un aviso
        </button>
      ) : (
        <p className="form-help area-admin-reenviar">{cuentaActiva ? NADA_QUE_REENVIAR : CUENTA_NO_ACTIVA}</p>
      )}
    </>
  );
}

type PropsDialogo = { abierto: boolean; a: AvisosSocio; nombre: string; tipo: TipoAviso | ''; error: string | null; enviando: boolean; onTipo: (t: TipoAviso) => void; onConfirmar: () => void; onCerrar: () => void };

export function DialogoReenviar({ abierto, a, nombre, tipo, error, enviando, onTipo, onConfirmar, onCerrar }: PropsDialogo) {
  return (
    <Dialogo abierto={abierto} titulo="Reenviar un aviso" onCerrar={onCerrar}>
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          onConfirmar();
        }}
      >
        <p>Se enviará ahora a {nombre}, a cualquier hora, con sus datos actuales. Queda en su histórico como reenvío y en la auditoría con tu usuario.</p>
        <fieldset className="area-admin-reenviables">
          <legend>¿Qué aviso?</legend>
          {a.reenviables.map((r) => (
            <label key={r.tipo}>
              <input type="radio" name="aviso-reenviar" value={r.tipo} checked={tipo === r.tipo} onChange={() => onTipo(r.tipo)} />
              <span>{r.texto}</span>
            </label>
          ))}
        </fieldset>
        {error && (
          <p className="error-message" role="alert">
            {error}
          </p>
        )}
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={onCerrar}>
            Cancelar
          </button>
          <button type="submit" className="button" disabled={enviando}>
            {enviando ? 'Enviando…' : 'Reenviar'}
          </button>
        </div>
      </form>
    </Dialogo>
  );
}

type Props = { s: SocioFicha; nombre: string; ahora: Date; onRecargar: () => void; onSinSesion: () => void };

export default function BloqueAvisos({ s, nombre, ahora, onRecargar, onSinSesion }: Props) {
  const [abierto, setAbierto] = useState(false);
  const [tipo, setTipo] = useState<TipoAviso | ''>('');
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState<AvisoAccion | null>(null);
  const refAviso = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (aviso) refAviso.current?.focus();
  }, [aviso]);

  const abrir = () => {
    // Con una sola opción no hay nada que elegir.
    setTipo(s.avisos.reenviables.length === 1 ? s.avisos.reenviables[0].tipo : '');
    setError(null);
    setAviso(null);
    setAbierto(true);
  };

  async function confirmar() {
    if (enviando) return;
    if (!tipo) {
      setError('Elige qué aviso quieres reenviar.');
      return;
    }
    setError(null);
    setEnviando(true);
    const r = await enviarPanel<AvisosSocio>(`/api/admin/area/socios/${s.id}/avisos`, { tipo });
    setEnviando(false);
    if (r.tipo === 'ok') {
      setAbierto(false);
      setAviso({ tipo: 'ok', texto: REENVIO_EN_COLA });
      onRecargar();
    } else if (r.tipo === 'sin_sesion') onSinSesion();
    else if (r.tipo === 'conflicto' || r.tipo === 'no_disponible') {
      // Ya hay uno en la cola o la situación ha cambiado: se explica y la ficha se pone al día.
      setAbierto(false);
      setAviso({ tipo: 'error', texto: r.tipo === 'conflicto' ? `${r.mensaje} La ficha se ha recargado con los datos actuales.` : 'Este socio no existe.' });
      onRecargar();
    } else setError(r.mensaje);
  }

  return (
    <section className="admin-card area-admin-bloque-avisos" aria-labelledby="avisos-titulo">
      <h3 id="avisos-titulo">Avisos</h3>
      <div ref={refAviso} tabIndex={-1} className="area-admin-aviso-accion">
        <MensajeAccion aviso={aviso} />
      </div>
      <VistaAvisosSocio a={s.avisos} socioId={s.id} cuentaActiva={s.estado_cuenta === 'activa'} ahora={ahora} onReenviar={abrir} />
      <DialogoReenviar
        abierto={abierto}
        a={s.avisos}
        nombre={nombre}
        tipo={tipo}
        error={error}
        enviando={enviando}
        onTipo={(t) => {
          setTipo(t);
          setError(null);
        }}
        onConfirmar={() => void confirmar()}
        onCerrar={() => {
          if (!enviando) setAbierto(false);
        }}
      />
    </section>
  );
}
