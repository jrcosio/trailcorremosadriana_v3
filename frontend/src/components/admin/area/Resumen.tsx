/**
 * Resumen del Área Peñasagra en el panel (feature 013, US8, FR-038): cuentas registradas y
 * verificadas, correos pendientes y fallidos y el último envío correcto del servicio de correo.
 * Las features 014, 015 y 017 añaden aquí sus propios bloques.
 *
 * Feature 014 · US8 (FR-041, research R15): bloque de socios encima, con los vigentes, los que
 * caducan en 7 y 30 días, los caducados y los suspendidos, y las altas de un periodo por origen.
 * Cada número enlaza al listado con el filtro exacto que devuelve la API, así que el listado
 * muestra el mismo total (SC-006).
 */
import { useState, type FormEvent } from 'react';
import { CalendarClock, CalendarRange, CalendarX, ChevronRight, CirclePause, ClipboardPen, CreditCard, Gift, IdCard, MailCheck, MailWarning, Send, UserCheck, UserMinus, UserPlus, UserX, Users, type LucideIcon } from 'lucide-react';
import { consulta, type Indicador, type OrigenAnualidad, type ResumenArea, type ResumenSocios } from './lib/api';
import { fechaHora } from './lib/formato';
import { Cargando, ErrorCarga, useDatosPanel } from './comun';
import { RUTA_SOCIOS } from './Socios';

const CUENTAS = '/admin/area-penasagra/cuentas';
const RESUMEN = '/api/admin/area/resumen';
const FECHA = /^\d{4}-\d{2}-\d{2}$/;

/** Dirección del listado de socios con el filtro que reproduce el total del indicador (R15). */
export function enlaceIndicador(i: Indicador): string {
  return RUTA_SOCIOS + consulta(i.filtro);
}

/** «2026-12-21» → «21/12/2026» (las fechas del periodo son días, sin hora). */
export function fechaDia(dia: string): string {
  return FECHA.test(dia) ? dia.split('-').reverse().join('/') : dia;
}

export type Periodo = { desde: string; hasta: string };
export type ErroresPeriodo = Partial<Record<keyof Periodo, string>>;

/** Las dos fechas son obligatorias y la final no puede ser anterior a la inicial (como la API). */
export function validarPeriodo(p: Periodo): ErroresPeriodo {
  const errores: ErroresPeriodo = {};
  if (!FECHA.test(p.desde)) errores.desde = 'Indica la fecha de inicio del periodo.';
  if (!FECHA.test(p.hasta)) errores.hasta = 'Indica la fecha final del periodo.';
  if (!errores.desde && !errores.hasta && p.desde > p.hasta) errores.hasta = 'La fecha final no puede ser anterior a la inicial.';
  return errores;
}

const SOCIOS: [keyof Omit<ResumenSocios, 'periodo' | 'altas'>, string, LucideIcon][] = [
  ['vigentes', 'Socios vigentes', IdCard],
  ['caducan_7', 'Caducan en 7 días', CalendarClock],
  ['caducan_30', 'Caducan en 30 días', CalendarRange],
  ['caducados', 'Socios caducados', CalendarX],
  ['suspendidos', 'Socios suspendidos', CirclePause],
];

const ALTAS: [OrigenAnualidad, string, LucideIcon][] = [
  ['stripe', 'Pago en línea', CreditCard],
  ['manual', 'Registradas por administración', ClipboardPen],
  ['cortesia', 'Cortesía', Gift],
];

function Tarjeta({ titulo, indicador, Icono }: { titulo: string; indicador: Indicador; Icono: LucideIcon }) {
  return (
    <a href={enlaceIndicador(indicador)}>
      <Icono size={21} aria-hidden="true" />
      <strong>{indicador.total}</strong>
      <span>{titulo}</span>
      <ChevronRight size={16} aria-hidden="true" />
    </a>
  );
}

/** Altas del periodo con su formulario; sin `onPeriodo` (pruebas), el formulario no cambia nada. */
export function AltasDelPeriodo({ s, onPeriodo }: { s: ResumenSocios; onPeriodo?: (p: Periodo) => void }) {
  const [periodo, setPeriodo] = useState<Periodo>(s.periodo);
  const [errores, setErrores] = useState<ErroresPeriodo>({});
  const calculando = periodo.desde !== s.periodo.desde || periodo.hasta !== s.periodo.hasta;
  const [pedido, setPedido] = useState(false);

  const cambiar = (campo: keyof Periodo, valor: string) => {
    setPeriodo((p) => ({ ...p, [campo]: valor }));
    setPedido(false);
    if (errores[campo]) setErrores((e) => ({ ...e, [campo]: undefined }));
  };

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const nuevos = validarPeriodo(periodo);
    setErrores(nuevos);
    const primero = (['desde', 'hasta'] as const).find((c) => nuevos[c]);
    if (primero) {
      document.getElementById(`periodo-${primero}`)?.focus();
      return;
    }
    setPedido(true);
    onPeriodo?.(periodo);
  };

  // Cada aviso va debajo de su campo, también cuando el formulario ocupa una sola columna.
  const campo = (c: keyof Periodo, etiqueta: string) => (
    <div>
      <label>
        {etiqueta}
        <input id={`periodo-${c}`} type="date" required value={periodo[c]} aria-invalid={errores[c] ? true : undefined} aria-describedby={errores[c] ? `periodo-${c}-error` : undefined} onChange={(e) => cambiar(c, e.target.value)} />
      </label>
      {errores[c] && (
        <p id={`periodo-${c}-error`} className="area-error-campo">
          {errores[c]}
        </p>
      )}
    </div>
  );

  return (
    <section className="admin-card area-admin-altas" aria-labelledby="altas-titulo">
      <div className="admin-card-head">
        <h3 id="altas-titulo">Altas de socios del periodo</h3>
        <UserPlus size={20} aria-hidden="true" />
      </div>
      <p aria-live="polite">
        Socios nuevos del {fechaDia(s.periodo.desde)} al {fechaDia(s.periodo.hasta)}, según cómo se registró su primera anualidad.
      </p>
      <form className="area-admin-periodo" noValidate aria-label="Periodo de las altas" onSubmit={enviar}>
        {campo('desde', 'Desde')}
        {campo('hasta', 'Hasta')}
        <div className="area-admin-periodo-accion">
          <button className="button" type="submit" disabled={pedido && calculando}>
            {pedido && calculando ? 'Calculando…' : 'Ver el periodo'}
          </button>
        </div>
      </form>
      <div className="admin-stat-grid area-admin-altas-grid">
        {ALTAS.map(([origen, titulo, Icono]) => (
          <Tarjeta key={origen} titulo={titulo} indicador={s.altas[origen]} Icono={Icono} />
        ))}
      </div>
    </section>
  );
}

export function VistaResumen({ r, onPeriodo }: { r: ResumenArea; onPeriodo?: (p: Periodo) => void }) {
  const tarjetas = [
    ['Cuentas registradas', r.cuentas.total, Users, CUENTAS],
    ['Con el correo verificado', r.cuentas.verificadas, UserCheck, `${CUENTAS}?verificada=true`],
    ['Cuentas suspendidas', r.cuentas.suspendidas, UserX, `${CUENTAS}?estado=suspendida`],
    ['Bajas', r.cuentas.bajas, UserMinus, `${CUENTAS}?estado=baja`],
  ] as const;
  const w = r.worker;
  return (
    <>
      <div className="admin-stat-grid area-admin-indicadores">
        {SOCIOS.map(([clave, titulo, Icono]) => (
          <Tarjeta key={clave} titulo={titulo} indicador={r.socios[clave]} Icono={Icono} />
        ))}
      </div>
      <AltasDelPeriodo s={r.socios} onPeriodo={onPeriodo} />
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
  // Sin periodo elegido, la API usa los últimos 30 días; al cambiarlo, el resumen se recalcula
  // conservando lo que ya se ve hasta que llegan los datos nuevos.
  const [periodo, setPeriodo] = useState<Periodo | null>(null);
  const { estado, cargar } = useDatosPanel<ResumenArea>(RESUMEN + (periodo ? consulta(periodo) : ''), onSinSesion);
  if (estado.tipo === 'carga') return <Cargando texto="Cargando el resumen…" />;
  if (estado.tipo === 'error') return <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />;
  return <VistaResumen r={estado.datos} onPeriodo={setPeriodo} />;
}
