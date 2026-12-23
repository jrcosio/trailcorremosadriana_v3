/**
 * Ficha de un pedido (feature 022 · US8 y US10; FR-023, FR-029 a FR-037): qué es, de quién, su pago,
 * los pasos que admite ahora y su historial. Uno pagado no se anula aquí: el dinero se devuelve en
 * Stripe y la devolución total lo anula sola (P41).
 */
import { useState } from 'react';
import { ChevronLeft, CircleAlert } from 'lucide-react';
import { euros, numeroSocio } from '@/area/lib/formato';
import type { Resultado } from './lib/api';
import { API_PEDIDOS, articuloConVariante, clasePedido, darPaso, precioPanel, resolverPedido, RUTA_PEDIDOS, rutaCampana, type PasoSiguiente, type PedidoPanel } from './lib/articulos';
import { fechaHora } from './lib/formato';
import { AvisoGuardar, avisoSinGuardar, Cargando, ErrorCarga, useDatosPanel, type AvisoGuardado } from './comun';
import DialogoMotivo from './DialogoMotivo';
import { TablaAuditoria } from './FichaCuenta';
import { nombreDe } from './Pedidos';
import { RUTA_PAGOS } from './Pagos';

export function DatosPedido({ p }: { p: PedidoPanel }) {
  const persona = p.persona && p.persona.estado_cuenta !== 'baja' ? <a href={`/admin/area-penasagra/cuentas/${p.persona.cuenta_id}`}>{p.persona.nombre}</a> : nombreDe(p);
  const filas = [
    ['Persona', persona],
    ['N.º de socio', p.persona && p.persona.numero_socio !== null ? numeroSocio(p.persona.numero_socio) : '—'],
    ['Campaña', <a href={rutaCampana(p.campana_id)}>{p.campana}</a>],
    ['Artículo', p.articulo],
    ['Variante', p.variante ?? '—'],
    ['Precio', precioPanel(p)],
    ['Pedido el', fechaHora(p.creado_en)],
    ['Confirmado el', p.confirmado_en && fechaHora(p.confirmado_en)],
    ['Disponible desde el', p.disponible_en && fechaHora(p.disponible_en)],
    ['Entregado el', p.entregado_en && fechaHora(p.entregado_en)],
    [p.estado === 'expirado' ? 'Caducado el' : 'Anulado el', p.cancelado_en && fechaHora(p.cancelado_en)],
    ['Respecto al encargo', p.ajuste],
  ] as const;
  return (
    <section className="admin-card" aria-labelledby="pedido-datos">
      <div className="admin-card-head">
        <h3 id="pedido-datos">Datos del pedido</h3>
        <span className={`status-pill ${clasePedido(p.estado)}`}>{p.estado_texto}</span>
      </div>
      <dl className="area-admin-datos">
        {filas
          .filter(([, valor]) => valor)
          .map(([rotulo, valor]) => (
            <div key={rotulo}>
              <dt>{rotulo}</dt>
              <dd>{valor}</dd>
            </div>
          ))}
      </dl>
      <details className="area-pedido-condiciones">
        <summary>Condiciones que aceptó</summary>
        <p className="area-texto-libre">{p.condiciones}</p>
      </details>
    </section>
  );
}

export function PagoDelPedido({ p }: { p: PedidoPanel }) {
  const { pago } = p;
  if (!pago) return null;
  return (
    <section className="admin-card" aria-labelledby="pedido-pago">
      <h3 id="pedido-pago">Pago</h3>
      <p>
        <a className="area-admin-enlace" href={`${RUTA_PAGOS}/${pago.id}`}>
          Pago n.º {pago.id}
        </a>{' '}
        · {euros(pago.importe_centimos)} · {pago.estado_texto}
        {pago.reembolsado_centimos > 0 && ` · Devuelto: ${euros(pago.reembolsado_centimos)}`}
      </p>
    </section>
  );
}

export type AccionConMotivo = { tipo: 'anular' | 'admitir' } | { tipo: 'deshacer'; paso: PasoSiguiente };
type PropsAcciones = { p: PedidoPanel; ocupado?: boolean; onPaso?: (paso: PasoSiguiente) => void; onMotivo?: (accion: AccionConMotivo) => void };

/** Solo lo que el servidor admite ahora (R14). */
export function AccionesPedido({ p, ocupado = false, onPaso, onMotivo }: PropsAcciones) {
  const cobrado = p.modalidad === 'de_pago' && p.siguientes.length > 0;
  return (
    <aside className="admin-card publish-card area-admin-estado area-admin-estado-quedada">
      <h3>Qué se puede hacer</h3>
      {p.estado === 'en_revision' && (
        <p className="area-admin-alerta-bloque" role="note">
          <CircleAlert size={16} aria-hidden="true" /> Está cobrado, pero no confirmado. Admítelo o devuelve el dinero en Stripe.
        </p>
      )}
      {p.estado === 'pendiente_pago' && <p>Espera a que Stripe confirme el cobro.</p>}
      {p.siguientes.map((s) =>
        s.exige_motivo ? (
          <button key={s.estado} type="button" className="button secondary" disabled={ocupado} onClick={() => onMotivo?.({ tipo: 'deshacer', paso: s })}>
            Deshacer la entrega
          </button>
        ) : (
          <button key={s.estado} type="button" className="button" disabled={ocupado} onClick={() => onPaso?.(s)}>
            Marcar como «{s.texto}»
          </button>
        ),
      )}
      {p.siguientes.some((s) => s.estado === 'disponible' && !s.exige_motivo) && <p>Al marcarlo como disponible, la persona recibe un correo con la recogida.</p>}
      {p.admisible && (
        <button type="button" className="button" disabled={ocupado} onClick={() => onMotivo?.({ tipo: 'admitir' })}>
          Admitir el pedido
        </button>
      )}
      {p.anulable && (
        <button type="button" className="button secondary" disabled={ocupado} onClick={() => onMotivo?.({ tipo: 'anular' })}>
          Anular el pedido
        </button>
      )}
      {cobrado && p.estado !== 'entregado' && <p>Para anular un pedido pagado, devuelve el importe completo en Stripe: se anula solo.</p>}
      {!p.siguientes.length && !p.admisible && !p.anulable && p.estado !== 'pendiente_pago' && p.estado !== 'en_revision' && <p>Este pedido ya no admite cambios.</p>}
    </aside>
  );
}

const MOTIVOS = {
  anular: { titulo: '¿Anular el pedido?', explicacion: 'Dejará de contar en las unidades y la persona podrá volver a pedir el artículo si el plazo sigue abierto.', boton: 'Anular el pedido' },
  admitir: { titulo: '¿Admitir el pedido?', explicacion: 'Pasará a reservado y contará en las unidades. Si la campaña ya está cerrada, quedará como un cambio sobre lo encargado.', boton: 'Admitir el pedido' },
  deshacer: { titulo: '¿Deshacer la entrega?', explicacion: 'Volverá a estar disponible para recogida. No se envía ningún correo.', boton: 'Deshacer la entrega' },
} as const;

export default function FichaPedido({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const { estado, setEstado, cargar } = useDatosPanel<PedidoPanel>(`${API_PEDIDOS}/${id}`, onSinSesion);
  const [accion, setAccion] = useState<AccionConMotivo | null>(null);
  const [fallo, setFallo] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState<AvisoGuardado | null>(null);

  if (estado.tipo === 'carga') return <Cargando texto="Cargando el pedido…" />;
  if (estado.tipo === 'error')
    return estado.noExiste ? (
      <section className="admin-card">
        <h2>Este pedido no existe.</h2>
        <a href={RUTA_PEDIDOS}>Volver a los pedidos</a>
      </section>
    ) : (
      <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
    );
  const p = estado.datos;

  async function hacer(peticion: () => Promise<Resultado<PedidoPanel>>, conMotivo: boolean) {
    if (enviando) return;
    setEnviando(true);
    setAviso(null);
    setFallo('');
    const r = await peticion();
    setEnviando(false);
    if (r.tipo === 'sin_sesion') return onSinSesion();
    if (r.tipo === 'ok') {
      setAccion(null);
      setEstado({ tipo: 'ok', datos: r.datos });
      return setAviso({ tipo: 'ok', texto: `Pedido actualizado: ${r.datos.estado_texto.toLowerCase()}.` });
    }
    const sinGuardar = avisoSinGuardar(r);
    // El motivo escrito no se pierde por un fallo pasajero; si el pedido ha cambiado, hay que releerlo.
    if (conMotivo && r.tipo !== 'conflicto') return setFallo(sinGuardar.texto);
    setAccion(null);
    setAviso(sinGuardar);
  }

  const conMotivo = (a: AccionConMotivo, motivo: string) => hacer(() => (a.tipo === 'deshacer' ? darPaso(p, a.paso.estado, motivo) : resolverPedido(p, a.tipo, motivo)), true);

  return (
    <>
      <a href={RUTA_PEDIDOS} className="back-link">
        <ChevronLeft size={17} aria-hidden="true" /> Volver a los pedidos
      </a>
      <h2 className="area-admin-titulo-ficha">
        Pedido n.º {p.id}: {articuloConVariante(p)}
      </h2>
      <AvisoGuardar
        aviso={aviso}
        onRecargar={() => {
          setAviso(null);
          void cargar();
        }}
      />
      <div className="admin-editor area-admin-ficha">
        <div className="area-admin-columna">
          <DatosPedido p={p} />
          <PagoDelPedido p={p} />
          <section className="admin-card" aria-labelledby="pedido-historial">
            <div className="admin-card-head">
              <h3 id="pedido-historial">Historial</h3>
            </div>
            {p.historial.length ? <TablaAuditoria filas={p.historial} etiqueta="Historial del pedido" /> : <p>Sin movimientos.</p>}
          </section>
        </div>
        <AccionesPedido p={p} ocupado={enviando} onPaso={(s) => void hacer(() => darPaso(p, s.estado), false)} onMotivo={setAccion} />
      </div>
      {accion && (
        <DialogoMotivo
          {...MOTIVOS[accion.tipo]}
          ayuda="Queda en el historial del pedido. La persona no lo ve."
          enviando={enviando}
          fallo={fallo}
          onConfirmar={(motivo) => void conMotivo(accion, motivo)}
          onCerrar={() => {
            setAccion(null);
            setFallo('');
          }}
        />
      )}
    </>
  );
}
