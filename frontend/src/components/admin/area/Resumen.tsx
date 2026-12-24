/**
 * Resumen del Área Peñasagra en el panel (feature 013, US8, FR-038): cuentas registradas y
 * verificadas, correos pendientes y fallidos y el último envío correcto del servicio de correo.
 * Las features 014, 015 y 017 añaden aquí sus propios bloques.
 *
 * Feature 014 · US8 (FR-041, research R15): bloque de socios encima, con los vigentes, los que
 * caducan en 7 y 30 días, los caducados y los suspendidos, y las altas de un periodo por origen.
 * Cada número enlaza al listado con el filtro exacto que devuelve la API, así que el listado
 * muestra el mismo total (SC-006).
 *
 * Feature 015 · US7.8 (FR-046, research R16): bloque «Cuotas del periodo» debajo de las altas, con
 * el mismo periodo: cuotas cobradas en línea (número e importe bruto), lo reembolsado y el neto,
 * las anualidades registradas por administración en su propia línea, los pagos sin terminar y las
 * incidencias abiertas, y el estado de los pagos en línea. Cada número enlaza a su listado con el
 * filtro exacto que devuelve la API (pagos, socios o incidencias).
 *
 * Feature 017 · US8 (FR-037–FR-039, research R13): arriba, una alerta por cada proceso que lleva
 * demasiado sin terminar bien; bloque «Avisos y procesos» con los avisos en cola y fallidos y la
 * última vez que funcionó cada uno; y los cobros fallidos entre las cuotas del periodo.
 *
 * Feature 018 · US7 (FR-029): cuántas empresas están habilitadas y cuántas ventajas se ven ahora.
 *
 * Feature 019 (FR-047): quién puede usar el Pasaporte, y las solicitudes y vinculaciones que esperan.
 *
 * Feature 020 (FR-039): las quedadas próximas y las que se han quedado sin organizador.
 *
 * Feature 022 (FR-040): lo vendido de los artículos exclusivos, aparte de las cuotas.
 */
import { useState, type FormEvent } from 'react';
import { Activity, BellRing, BookUser, CalendarClock, CalendarRange, CalendarX, ChevronRight, CircleAlert, CirclePause, CircleX, ClipboardPen, CreditCard, Footprints, Gift, Hourglass, IdCard, MailCheck, MailWarning, Receipt, RefreshCw, Send, ShoppingBag, Store, TicketPercent, UserCheck, UserMinus, UserPlus, UserX, Users, type LucideIcon } from 'lucide-react';
import { euros } from '@/area/lib/formato';
import { consulta, type Indicador, type IndicadorPagos, type OrigenAnualidad, type ProcesoPanel, type ResumenArea, type ResumenArticulos, type ResumenAvisos, type ResumenCuotas, type ResumenPasaporte, type ResumenQuedadas, type ResumenSocios, type ResumenVentajas } from './lib/api';
import { RUTA_QUEDADAS } from './lib/quedadas';
import { RUTA_VENTAJAS } from './lib/ventajas';
import { RUTA_VINCULACIONES } from './lib/vinculaciones';
import { ESTADOS_PAGOS, fechaHora } from './lib/formato';
import { Cargando, ErrorCarga, useDatosPanel } from './comun';
import { RUTA_AJUSTES } from './Ajustes';
import { RUTA_AVISOS } from './Avisos';
import { RUTA_INCIDENCIAS } from './Incidencias';
import { RUTA_PAGOS } from './Pagos';
import { RUTA_SOCIOS } from './Socios';

const CUENTAS = '/admin/area-penasagra/cuentas';
const RESUMEN = '/api/admin/area/resumen';
const FECHA = /^\d{4}-\d{2}-\d{2}$/;

/** Dirección del listado de socios con el filtro que reproduce el total del indicador (R15). */
export function enlaceIndicador(i: Indicador): string {
  return RUTA_SOCIOS + consulta(i.filtro);
}

/** Dirección del listado (pagos, socios, incidencias, avisos, ventajas, vinculaciones o quedadas) que reproduce un indicador. */
export function enlaceCuotas(i: IndicadorPagos): string {
  const rutas = { socios: RUTA_SOCIOS, incidencias: RUTA_INCIDENCIAS, avisos: RUTA_AVISOS, ventajas: RUTA_VENTAJAS, vinculaciones: RUTA_VINCULACIONES, quedadas: RUTA_QUEDADAS, pagos: RUTA_PAGOS };
  const ruta = rutas[i.listado ?? 'pagos'];
  const filtro: Record<string, string | number> = {};
  for (const [clave, valor] of Object.entries(i.filtro)) filtro[clave] = String(valor);
  return ruta + consulta(filtro);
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

function TarjetaCuotas({ titulo, indicador, Icono }: { titulo: string; indicador: IndicadorPagos; Icono: LucideIcon }) {
  return (
    <a href={enlaceCuotas(indicador)}>
      <Icono size={21} aria-hidden="true" />
      <strong>{indicador.total}</strong>
      <span>{titulo}</span>
      <ChevronRight size={16} aria-hidden="true" />
    </a>
  );
}

function Importes({ bruto, reembolsado, neto }: { bruto: number; reembolsado: number; neto: number }) {
  return (
    <dl className="area-admin-datos area-admin-importes">
      <div>
        <dt>Cobrado en línea (bruto)</dt>
        <dd>{euros(bruto)}</dd>
      </div>
      <div>
        <dt>Reembolsado</dt>
        <dd>{euros(reembolsado)}</dd>
      </div>
      <div>
        <dt>Neto</dt>
        <dd>
          <strong>{euros(neto)}</strong>
        </dd>
      </div>
    </dl>
  );
}

/** Cuotas del periodo (US7.8). Lo cobrado en la web, no el saldo que liquida Stripe. */
export function CuotasDelPeriodo({ c, periodo }: { c: ResumenCuotas; periodo: Periodo }) {
  const bruto = c.cobradas.importe_centimos ?? 0;
  return (
    <section className="admin-card area-admin-cuotas" aria-labelledby="cuotas-titulo">
      <div className="admin-card-head">
        <h3 id="cuotas-titulo">Cuotas del periodo</h3>
        <Receipt size={20} aria-hidden="true" />
      </div>
      <p>
        Del {fechaDia(periodo.desde)} al {fechaDia(periodo.hasta)}. Son los importes cobrados por la web, no el saldo que liquida Stripe, que descuenta sus comisiones.
      </p>
      <p className="area-admin-estado-pagos">
        Pagos en línea: <strong>{ESTADOS_PAGOS[c.estado_pagos]}</strong>
      </p>
      <div className="admin-stat-grid area-admin-cuotas-grid">
        <TarjetaCuotas titulo={`Cuotas cobradas en línea · ${euros(bruto)} brutos`} indicador={c.cobradas} Icono={CreditCard} />
        <TarjetaCuotas titulo="Anualidades registradas por administración" indicador={c.por_administracion} Icono={ClipboardPen} />
        <TarjetaCuotas titulo="Pagos de cuota sin terminar" indicador={c.pendientes} Icono={Hourglass} />
        <TarjetaCuotas titulo="Cobros de cuota fallidos" indicador={c.fallidas} Icono={CircleX} />
        <TarjetaCuotas titulo="Incidencias abiertas" indicador={c.incidencias_abiertas} Icono={CircleAlert} />
      </div>
      <Importes bruto={bruto} reembolsado={c.reembolsado_centimos} neto={c.neto_centimos} />
    </section>
  );
}

/** Ventas de artículos del mismo periodo, aparte de las cuotas (feature 022, FR-040). */
export function ArticulosDelPeriodo({ a, periodo }: { a: ResumenArticulos; periodo: Periodo }) {
  const bruto = a.cobrados.importe_centimos ?? 0;
  return (
    <section className="admin-card area-admin-cuotas" aria-labelledby="articulos-titulo">
      <div className="admin-card-head">
        <h3 id="articulos-titulo">Artículos exclusivos del periodo</h3>
        <ShoppingBag size={20} aria-hidden="true" />
      </div>
      <p>
        Del {fechaDia(periodo.desde)} al {fechaDia(periodo.hasta)}. No se suman a las cuotas.
      </p>
      <div className="admin-stat-grid area-admin-avisos-grid">
        <TarjetaCuotas titulo={`Artículos cobrados · ${euros(bruto)} brutos`} indicador={a.cobrados} Icono={ShoppingBag} />
        <TarjetaCuotas titulo="Pagos de artículos sin terminar" indicador={a.pendientes} Icono={Hourglass} />
      </div>
      <Importes bruto={bruto} reembolsado={a.reembolsado_centimos} neto={a.neto_centimos} />
    </section>
  );
}

/** Lo primero del resumen: cada proceso parado, desde cuándo y qué hacer (FR-038). */
export function AlertasProcesos({ procesos }: { procesos: ProcesoPanel[] }) {
  const alertas = procesos.filter((p) => p.alerta);
  if (!alertas.length) return null;
  return (
    <div className="area-admin-alertas" role="alert">
      {alertas.map((p) => (
        <p key={p.nombre} className="area-admin-alerta-bloque">
          <CircleAlert size={16} aria-hidden="true" />
          <span>
            <strong>{p.titulo}.</strong> {p.alerta}
          </span>
        </p>
      ))}
    </div>
  );
}

/** Los avisos en cola y fallidos y cuándo funcionó cada proceso por última vez (FR-037, FR-039). */
export function AvisosYProcesos({ avisos, procesos }: { avisos: ResumenAvisos; procesos: ProcesoPanel[] }) {
  return (
    <section className="admin-card area-admin-procesos" aria-labelledby="procesos-titulo">
      <div className="admin-card-head">
        <h3 id="procesos-titulo">Avisos y procesos</h3>
        <Activity size={20} aria-hidden="true" />
      </div>
      <p>Los avisos de la cuota salen solos y los datos antiguos se borran solos si estos procesos funcionan.</p>
      <div className="admin-stat-grid area-admin-avisos-grid">
        <TarjetaCuotas titulo="Avisos en cola" indicador={avisos.en_cola} Icono={BellRing} />
        <TarjetaCuotas titulo="Avisos fallidos" indicador={avisos.fallidos} Icono={MailWarning} />
      </div>
      <dl className="area-admin-datos">
        {procesos.map((p) => (
          <div key={p.nombre}>
            <dt>{p.titulo}</dt>
            <dd>
              {p.ultimo_exito_en ? `Última vez correcta: ${fechaHora(p.ultimo_exito_en)}` : 'Sin ejecuciones correctas todavía.'}
              {p.ultimo_error && <small>Último error: {p.ultimo_error}</small>}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

/** Lo que la asociación ofrece ahora mismo a los socios (FR-029). */
export function EmpresasYVentajas({ v }: { v: ResumenVentajas }) {
  return (
    <section className="admin-card area-admin-procesos" aria-labelledby="ventajas-titulo">
      <div className="admin-card-head">
        <h3 id="ventajas-titulo">Empresas y ventajas</h3>
        <TicketPercent size={20} aria-hidden="true" />
      </div>
      <p>Lo que los socios encuentran ahora debajo de su carnet.</p>
      <div className="admin-stat-grid area-admin-avisos-grid">
        <TarjetaCuotas titulo="Empresas habilitadas" indicador={v.empresas_habilitadas} Icono={Store} />
        <TarjetaCuotas titulo="Ventajas a la vista" indicador={v.visibles} Icono={TicketPercent} />
      </div>
    </section>
  );
}

const ACCESO_PASAPORTE: Record<ResumenPasaporte['acceso'], string> = {
  cerrado: 'Está cerrado: los corredores aún no lo pueden usar.',
  cuentas: 'Está abierto a todas las cuentas con el correo verificado.',
  socios: 'Está abierto solo para los socios.',
};

/** Lo que espera a la administración en el Pasaporte (feature 019, FR-047). */
export function Pasaporte({ p }: { p: ResumenPasaporte }) {
  return (
    <section className="admin-card area-admin-procesos" aria-labelledby="pasaporte-titulo">
      <div className="admin-card-head">
        <h3 id="pasaporte-titulo">Pasaporte</h3>
        <BookUser size={20} aria-hidden="true" />
      </div>
      <p>
        {ACCESO_PASAPORTE[p.acceso]} {p.en_pausa && p.acceso !== 'cerrado' && 'Ahora está en pausa: no llegan solicitudes nuevas. '}
        <a href={RUTA_AJUSTES}>Cambiarlo en los ajustes</a>
      </p>
      <div className="admin-stat-grid area-admin-avisos-grid">
        <TarjetaCuotas titulo="Solicitudes pendientes" indicador={p.pendientes} Icono={BookUser} />
        <TarjetaCuotas titulo="Vinculaciones en revisión" indicador={p.en_revision} Icono={RefreshCw} />
      </div>
    </section>
  );
}

/** Lo que hay convocado, y lo que ya solo puede gestionar la administración (feature 020, FR-039). */
export function BloqueQuedadas({ q }: { q: ResumenQuedadas }) {
  return (
    <section className="admin-card area-admin-procesos" aria-labelledby="quedadas-titulo">
      <div className="admin-card-head">
        <h3 id="quedadas-titulo">Quedadas</h3>
        <Footprints size={20} aria-hidden="true" />
      </div>
      <p>Publicadas y sin salir todavía.</p>
      <div className="admin-stat-grid area-admin-avisos-grid">
        <TarjetaCuotas titulo="Próximas" indicador={q.proximas} Icono={Footprints} />
        <TarjetaCuotas titulo="Próximas sin organizador" indicador={q.sin_organizador} Icono={UserX} />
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
      <AlertasProcesos procesos={r.procesos} />
      <div className="admin-stat-grid area-admin-indicadores">
        {SOCIOS.map(([clave, titulo, Icono]) => (
          <Tarjeta key={clave} titulo={titulo} indicador={r.socios[clave]} Icono={Icono} />
        ))}
      </div>
      <AltasDelPeriodo s={r.socios} onPeriodo={onPeriodo} />
      {r.cuotas && <CuotasDelPeriodo c={r.cuotas} periodo={r.socios.periodo} />}
      <ArticulosDelPeriodo a={r.articulos} periodo={r.socios.periodo} />
      <EmpresasYVentajas v={r.ventajas} />
      <Pasaporte p={r.pasaporte} />
      <BloqueQuedadas q={r.quedadas} />
      <AvisosYProcesos avisos={r.avisos} procesos={r.procesos} />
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
