/**
 * Resumen del Área Peñasagra en el panel (feature 013, US8, FR-038): cuentas registradas y
 * verificadas, correos pendientes y fallidos y el último envío correcto del servicio de correo.
 * Las features 014, 015 y 017 añaden aquí sus propios bloques.
 */
import { ChevronRight, MailCheck, MailWarning, Send, UserCheck, UserMinus, UserX, Users } from 'lucide-react';
import type { ResumenArea } from './lib/api';
import { fechaHora } from './lib/formato';
import { Cargando, ErrorCarga, useDatosPanel } from './comun';

const CUENTAS = '/admin/area-penasagra/cuentas';

export function VistaResumen({ r }: { r: ResumenArea }) {
  const tarjetas = [
    ['Cuentas registradas', r.cuentas.total, Users, CUENTAS],
    ['Con el correo verificado', r.cuentas.verificadas, UserCheck, `${CUENTAS}?verificada=true`],
    ['Cuentas suspendidas', r.cuentas.suspendidas, UserX, `${CUENTAS}?estado=suspendida`],
    ['Bajas', r.cuentas.bajas, UserMinus, `${CUENTAS}?estado=baja`],
  ] as const;
  const w = r.worker;
  return (
    <>
      <div className="admin-stat-grid">
        {tarjetas.map(([titulo, n, Icono, href]) => (
          <a key={titulo} href={href}>
            <Icono size={21} aria-hidden="true" />
            <strong>{n}</strong>
            <span>{titulo}</span>
            <ChevronRight size={16} aria-hidden="true" />
          </a>
        ))}
      </div>
      <section className="admin-card area-admin-correo">
        <div className="admin-card-head">
          <h3>Correo del área</h3>
          <Send size={20} aria-hidden="true" />
        </div>
        <p>Los correos de verificación, recuperación y avisos esperan en una cola hasta que el servicio de envío los entrega.</p>
        <dl className="area-admin-datos">
          <div>
            <dt>
              <MailCheck size={16} aria-hidden="true" /> Último envío correcto
            </dt>
            <dd>{w.ultimo_envio_en ? fechaHora(w.ultimo_envio_en) : 'Todavía no se ha enviado ningún correo.'}</dd>
          </div>
          <div>
            <dt>Última vuelta del servicio de envío</dt>
            <dd>{w.ultimo_intento_en ? fechaHora(w.ultimo_intento_en) : 'Sin actividad registrada.'}</dd>
          </div>
          <div>
            <dt>Correos pendientes</dt>
            <dd>{r.correos.pendientes}</dd>
          </div>
          <div>
            <dt>
              <MailWarning size={16} aria-hidden="true" /> Correos fallidos
            </dt>
            <dd>{r.correos.fallidos}</dd>
          </div>
        </dl>
        {w.ultimo_error && <p className="error-message area-admin-nota">Último error del servicio de envío: {w.ultimo_error}</p>}
      </section>
    </>
  );
}

export default function Resumen({ onSinSesion }: { onSinSesion: () => void }) {
  const { estado, cargar } = useDatosPanel<ResumenArea>('/api/admin/area/resumen', onSinSesion);
  if (estado.tipo === 'carga') return <Cargando texto="Cargando el resumen…" />;
  if (estado.tipo === 'error') return <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />;
  return <VistaResumen r={estado.datos} />;
}
