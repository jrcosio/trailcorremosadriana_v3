/**
 * Ficha del pago del panel (feature 015 · US7.3, FR-042, research R18): los datos del pago, las
 * referencias de Stripe útiles para soporte con «Copiar», la anualidad que concedió enlazada a la
 * ficha del socio, los avisos de Stripe recibidos (tipo, fecha y resultado) y sus incidencias.
 * Es de solo lectura: no hay ninguna acción que cobre, cree o cambie un pago (US7.7). Las
 * incidencias se resuelven en su propia sección. Nunca muestra secretos ni datos de tarjeta.
 *
 * El pago de un artículo exclusivo (feature 022) enlaza su pedido en lugar de una anualidad.
 */
import { useState, type ReactNode } from 'react';
import { ChevronLeft, CircleAlert, Copy, ExternalLink, IdCard, ShoppingBag } from 'lucide-react';
import { euros, fechaHoraPeninsular, numeroSocio } from '@/area/lib/formato';
import type { AvisoStripe, IncidenciaPago, PagoFicha } from './lib/api';
import { rutaPedido } from './lib/articulos';
import { clasePago, ESTADOS_AVISO, esperadoRecibido } from './lib/formato';
import { Cargando, ErrorCarga, useDatosPanel } from './comun';
import { RUTA_INCIDENCIAS } from './Incidencias';
import { RUTA_PAGOS } from './Pagos';

/** Referencias de Stripe que se muestran, en el orden en que las pide el soporte. */
const REFERENCIAS: [keyof PagoFicha['stripe'], string, string][] = [
  ['payment_intent', 'Operación de pago (PaymentIntent)', 'la operación de pago'],
  ['checkout', 'Sesión de pago (Checkout)', 'la sesión de pago'],
  ['precio', 'Precio cobrado', 'el precio cobrado'],
  // Feature 016: las de una renovación automática.
  ['factura', 'Factura (Invoice)', 'la factura'],
  ['suscripcion', 'Suscripción (Subscription)', 'la suscripción'],
];

export function DatosPago({ p }: { p: PagoFicha }) {
  const filas: [string, ReactNode][] = [
    [
      'Persona',
      p.persona.estado_cuenta === 'baja' ? (
        p.persona.nombre
      ) : (
        <a href={`/admin/area-penasagra/cuentas/${p.persona.cuenta_id}`}>{p.persona.nombre}</a>
      ),
    ],
    ['N.º de socio', p.persona.numero_socio !== null ? numeroSocio(p.persona.numero_socio) : 'Todavía no es socio'],
    ['Concepto', p.concepto],
    // De la cuota; un artículo no tiene ni una ni otra (feature 022).
    ...(p.pedido
      ? []
      : ([
          ['Modalidad', p.plan?.nombre ?? '—'],
          ['Renovación', p.renovacion === 'automatica' ? 'Automática' : p.renovacion === 'manual' ? 'Manual' : '—'],
        ] as [string, ReactNode][])),
    ['Importe esperado', euros(p.importe_centimos)],
    ['Importe cobrado', p.cobrado_centimos !== null ? euros(p.cobrado_centimos) : 'Sin cobrar'],
  ];
  if (p.reembolsado_centimos > 0) filas.push(['Reembolsado', euros(p.reembolsado_centimos)]);
  // Feature 016 · US7 (P30): la disputa no cambia la anualidad; se responde en Stripe.
  if (p.disputa) filas.push(['Disputa', p.disputa]);
  filas.push(['Creado el', fechaHoraPeninsular(p.creado_en)], ['Cobrado el', p.pagado_en ? fechaHoraPeninsular(p.pagado_en) : '—']);
  if (p.motivo_fallo) filas.push(['Motivo', p.motivo_fallo]);
  filas.push(['Entorno de Stripe', p.modo_real ? 'Modo real' : 'Modo de pruebas']);
  if (p.url_recibo)
    filas.push([
      'Recibo',
      <a className="text-link" href={p.url_recibo} target="_blank" rel="noopener noreferrer" aria-label="Ver el recibo en Stripe (se abre en otra pestaña)">
        Ver el recibo en Stripe <ExternalLink size={14} aria-hidden="true" />
      </a>,
    ]);
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Datos del pago</h3>
        <span className={`status-pill ${clasePago(p.estado, p.en_revision)}`}>{p.estado_texto}</span>
      </div>
      {p.en_revision && (
        <p className="area-admin-alerta-bloque" role="note">
          <CircleAlert size={16} aria-hidden="true" /> {p.finalidad === 'pedido_articulo' ? 'Stripe confirmó el cobro, pero el pedido no está confirmado. Admítelo desde su ficha o devuelve el dinero en Stripe.' : 'Stripe confirmó el cobro, pero no se ha concedido ninguna anualidad. Revisa sus incidencias antes de darlo por revisado.'}
        </p>
      )}
      <dl className="area-admin-datos">
        {filas.map(([t, v]) => (
          <div key={t}>
            <dt>{t}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

/** Copia una referencia al portapapeles y lo anuncia; si el navegador no deja, lo dice. */
export function ReferenciasStripe({ stripe }: { stripe: PagoFicha['stripe'] }) {
  const [aviso, setAviso] = useState('');
  const copiar = async (valor: string, de: string) => {
    try {
      await navigator.clipboard.writeText(valor);
      setAviso(`Referencia de ${de} copiada.`);
    } catch {
      setAviso('No se ha podido copiar. Selecciona la referencia y cópiala a mano.');
    }
  };
  const presentes = REFERENCIAS.filter(([clave]) => stripe[clave]);
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Referencias de Stripe</h3>
      </div>
      {presentes.length ? (
        <dl className="area-admin-datos area-admin-referencias">
          {presentes.map(([clave, nombre, de]) => (
            <div key={clave}>
              <dt>{nombre}</dt>
              <dd>
                <code>{stripe[clave]}</code>
                <button type="button" className="area-admin-copiar" aria-label={`Copiar la referencia de ${de}`} onClick={() => void copiar(stripe[clave] ?? '', de)}>
                  <Copy size={14} aria-hidden="true" /> Copiar
                </button>
              </dd>
            </div>
          ))}
          {stripe.checkout_expira_en && (
            <div>
              <dt>La sesión de pago caduca</dt>
              <dd>{fechaHoraPeninsular(stripe.checkout_expira_en)}</dd>
            </div>
          )}
        </dl>
      ) : (
        <p>Este pago no llegó a tener referencias en Stripe.</p>
      )}
      <p className="area-admin-aviso-copia" role="status">
        {aviso}
      </p>
    </section>
  );
}

/** El pago de un artículo no toca la cuota: en lugar de la anualidad, su pedido (feature 022). */
export function PedidoDelPago({ pedido }: { pedido: NonNullable<PagoFicha['pedido']> }) {
  return (
    <section className="admin-card area-admin-membresia">
      <div className="admin-card-head">
        <h3>Pedido</h3>
        <ShoppingBag size={20} aria-hidden="true" />
      </div>
      <p>{pedido.estado_texto}.</p>
      <p>
        <a href={rutaPedido(pedido.id)}>Ver el pedido n.º {pedido.id}</a>
      </p>
    </section>
  );
}

export function AnualidadDelPago({ p }: { p: PagoFicha }) {
  const a = p.anualidad;
  return (
    <section className="admin-card area-admin-membresia">
      <div className="admin-card-head">
        <h3>Anualidad concedida</h3>
        <IdCard size={20} aria-hidden="true" />
      </div>
      {a ? (
        <>
          <p>
            Del {fechaHoraPeninsular(a.inicio)} al {fechaHoraPeninsular(a.fin)}.
          </p>
          {a.revocada_en && <p>Revocada el {fechaHoraPeninsular(a.revocada_en)}.</p>}
          <p>
            <a href={`/admin/area-penasagra/socios/${a.socio_id}`}>Ver socio n.º {numeroSocio(a.numero_socio)}</a>
          </p>
        </>
      ) : (
        <p>{p.en_revision ? 'Ninguna: el cobro está en revisión.' : 'Este pago no ha concedido ninguna anualidad.'}</p>
      )}
    </section>
  );
}

export function TablaAvisos({ avisos }: { avisos: AvisoStripe[] }) {
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Avisos de Stripe</h3>
      </div>
      {avisos.length ? (
        <div className="admin-table-wrap" role="region" aria-label="Avisos de Stripe del pago" tabIndex={0}>
          <table className="admin-table area-admin-avisos">
            <thead>
              <tr>
                <th scope="col">Recibido</th>
                <th scope="col">Tipo</th>
                <th scope="col">Resultado</th>
                <th scope="col">Intentos</th>
              </tr>
            </thead>
            <tbody>
              {avisos.map((a) => (
                <tr key={a.id}>
                  <td>{fechaHoraPeninsular(a.recibido_en)}</td>
                  <td>
                    <code>{a.tipo}</code>
                  </td>
                  <td>
                    {ESTADOS_AVISO[a.estado]}
                    {a.procesado_en && <small>El {fechaHoraPeninsular(a.procesado_en)}</small>}
                    {a.ultimo_error && <small>Error: {a.ultimo_error}</small>}
                  </td>
                  <td>{a.intentos}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>Todavía no ha llegado ningún aviso de Stripe sobre este pago.</p>
      )}
    </section>
  );
}

export function IncidenciasDelPago({ incidencias }: { incidencias: IncidenciaPago[] }) {
  const abiertas = incidencias.some((i) => i.estado === 'abierta');
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Incidencias</h3>
        {abiertas && (
          <a className="text-link" href={`${RUTA_INCIDENCIAS}?estado=abierta`}>
            Resolver en Incidencias
          </a>
        )}
      </div>
      {incidencias.length ? (
        <ul className="area-admin-incidencias-pago">
          {incidencias.map((i) => (
            <li key={i.id}>
              <p>
                <strong>{i.tipo_texto}</strong> <span className={`status-pill ${i.estado === 'abierta' ? 'draft' : 'published'}`}>{i.estado === 'abierta' ? 'Abierta' : 'Resuelta'}</span>
              </p>
              <p>{i.detalle}</p>
              {esperadoRecibido(i) && <p>{esperadoRecibido(i)}</p>}
              <small>Abierta el {fechaHoraPeninsular(i.creado_en)}</small>
              {i.estado === 'resuelta' && (
                <small>
                  Resuelta el {fechaHoraPeninsular(i.resuelta_en)} por {i.resuelta_por ?? 'un usuario borrado'}: «{i.nota_resolucion}»
                </small>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p>Este pago no tiene incidencias.</p>
      )}
    </section>
  );
}

export function VistaFichaPago({ p }: { p: PagoFicha }) {
  return (
    <>
      <a href={RUTA_PAGOS} className="back-link">
        <ChevronLeft size={17} aria-hidden="true" /> Volver a los pagos
      </a>
      <h2 className="area-admin-titulo-ficha">Pago n.º {p.id}</h2>
      <div className="admin-editor area-admin-ficha">
        <div className="area-admin-columna">
          <DatosPago p={p} />
          <ReferenciasStripe stripe={p.stripe} />
          <TablaAvisos avisos={p.avisos} />
          <IncidenciasDelPago incidencias={p.incidencias} />
        </div>
        {p.pedido ? <PedidoDelPago pedido={p.pedido} /> : <AnualidadDelPago p={p} />}
      </div>
    </>
  );
}

export default function FichaPago({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const valido = /^[1-9][0-9]{0,17}$/.test(id);
  const { estado, cargar } = useDatosPanel<PagoFicha>(`/api/admin/area/pagos/${valido ? id : 0}`, onSinSesion);
  if (estado.tipo === 'carga') return <Cargando texto="Cargando el pago…" />;
  if (estado.tipo === 'error')
    return estado.noExiste || !valido ? (
      <section className="admin-card">
        <h2>Este pago no existe.</h2>
        <a href={RUTA_PAGOS}>Volver a los pagos</a>
      </section>
    ) : (
      <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
    );
  return <VistaFichaPago p={estado.datos} />;
}
