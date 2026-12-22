/**
 * La renovación automática en la ficha del socio (feature 016 · US8, FR-046 y FR-047): su estado, lo
 * que se aceptó y cuándo, el próximo cargo, por qué se desactivó y la referencia para localizarla en
 * Stripe. «Resincronizar» aplica lo que dice Stripe ahora, con las mismas reglas que los avisos, y
 * lista los cambios. Desde aquí no se cobra, no se reembolsa y no se activa ni se desactiva ninguna
 * renovación (FR-045): solo se explica qué hace cada acción (US8.5).
 */
import type { ReactNode } from 'react';
import { CircleAlert, RotateCw } from 'lucide-react';
import { euros, fechaHoraPeninsular } from '@/area/lib/formato';
import type { SocioFicha, SuscripcionPanel } from './lib/api';

export const TODO_AL_DIA = 'Todo estaba al día.';
export const SIN_SUSCRIPCION = 'Nunca ha tenido la renovación automática.';
export const CANCELACION_PENDIENTE =
  'Stripe todavía no ha confirmado la cancelación: podría intentar un cobro. Pulsa «Resincronizar» para completarla.';
export const AYUDA_RESINCRONIZAR = 'Consulta en Stripe su renovación, sus facturas y sus pagos, y pone la ficha al día. No cobra ni devuelve nada.';

/** Qué hace cada acción, quién la hace y qué se conserva (US8.5, FR-034, FR-037 y FR-039). */
export const EFECTOS_ACCIONES: [string, string][] = [
  ['Desactivar la renovación', 'La persona, desde su área, o el sistema si cambia la cuota. No se le cobra más y conserva lo que ya ha pagado.'],
  ['Suspender la membresía', 'La asociación, desde esta ficha. El carnet deja de valer al instante y la renovación se desactiva. Reactivarla no la vuelve a activar.'],
  ['Dar de baja la cuenta', 'Solo la persona, desde su perfil. Cancela antes la renovación y borra sus datos personales. Se conservan los pagos y las anualidades.'],
];

const CLASES: Record<SuscripcionPanel['estado'], string> = {
  activa: 'published',
  cobro_fallido: 'draft',
  cobrando: 'draft',
  sin_terminar: 'draft',
  desactivada: 'area-estado-baja',
  terminada: 'area-estado-baja',
};

/** Tiene una renovación que suspender o revocar dejaría desactivada (FR-034). */
export function renovacionEnMarcha(s: Pick<SocioFicha, 'suscripcion'>): boolean {
  return s.suscripcion !== null && s.suscripcion.estado !== 'terminada';
}

export type Sincronizacion = { tipo: 'quieto' } | { tipo: 'enviando' } | { tipo: 'hecha'; cambios: string[] } | { tipo: 'error'; mensaje: string };

function filasDe(s: SuscripcionPanel): [string, ReactNode][] {
  const filas: [string, ReactNode][] = [];
  if (s.plan) filas.push(['Modalidad', s.plan.nombre]);
  filas.push(['Importe aceptado', `${euros(s.importe_centimos)} / año`]);
  filas.push(['Aceptada el', `${fechaHoraPeninsular(s.aceptada_en)}${s.condiciones_version ? ` · condiciones ${s.condiciones_version}` : ''}`]);
  if (s.proximo_cargo_en) filas.push(['Próximo cargo', fechaHoraPeninsular(s.proximo_cargo_en)]);
  else if (s.periodo_fin) filas.push(['Termina el', fechaHoraPeninsular(s.periodo_fin)]);
  if (s.desactivada_en) filas.push(['Desactivada el', fechaHoraPeninsular(s.desactivada_en)]);
  if (s.motivo_texto) filas.push(['Motivo', s.motivo_texto]);
  if (s.stripe_subscription_id) filas.push(['Suscripción en Stripe', <code>{s.stripe_subscription_id}</code>]);
  return filas;
}

type Props = { s: SocioFicha; sincronizacion?: Sincronizacion; onResincronizar?: () => void };

export default function BloqueSuscripcion({ s, sincronizacion = { tipo: 'quieto' }, onResincronizar }: Props) {
  const { suscripcion } = s;
  const enviando = sincronizacion.tipo === 'enviando';
  return (
    <section className="admin-card area-admin-suscripcion" aria-labelledby="suscripcion-titulo">
      <div className="admin-card-head">
        <h3 id="suscripcion-titulo">Renovación automática</h3>
        {suscripcion && <span className={`status-pill ${CLASES[suscripcion.estado]}`}>{suscripcion.estado_texto}</span>}
      </div>
      {suscripcion?.cancelacion_pendiente && (
        <p className="area-admin-alerta-bloque" role="note">
          <CircleAlert size={16} aria-hidden="true" /> {CANCELACION_PENDIENTE}
        </p>
      )}
      {suscripcion ? (
        <dl className="area-admin-datos">
          {filasDe(suscripcion).map(([t, v]) => (
            <div key={t}>
              <dt>{t}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <p>{SIN_SUSCRIPCION}</p>
      )}
      {onResincronizar && (
        <div className="area-admin-resincronizar">
          <button type="button" className="button secondary" disabled={enviando} aria-busy={enviando || undefined} aria-describedby="resincronizar-ayuda" onClick={onResincronizar}>
            <RotateCw size={16} aria-hidden="true" /> {enviando ? 'Consultando Stripe…' : 'Resincronizar'}
          </button>
          <p id="resincronizar-ayuda" className="form-help">
            {AYUDA_RESINCRONIZAR}
          </p>
        </div>
      )}
      <div role="status">
        {sincronizacion.tipo === 'hecha' &&
          (sincronizacion.cambios.length ? (
            <div className="success-message area-admin-cambios">
              <p>Ficha puesta al día:</p>
              <ul>
                {sincronizacion.cambios.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </div>
          ) : (
            <p className="success-message">{TODO_AL_DIA}</p>
          ))}
      </div>
      {sincronizacion.tipo === 'error' && (
        <p className="error-message" role="alert">
          {sincronizacion.mensaje}
        </p>
      )}
      {suscripcion && (
        <>
          <h4>Qué hace cada acción</h4>
          <dl className="area-admin-datos area-admin-efectos">
            {EFECTOS_ACCIONES.map(([accion, efecto]) => (
              <div key={accion}>
                <dt>{accion}</dt>
                <dd>{efecto}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
    </section>
  );
}
