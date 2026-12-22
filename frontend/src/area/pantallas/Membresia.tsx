/**
 * Mi membresía (feature 015 · US1, research R17, FR-001, FR-002 y P27).
 *
 * Todo sale de `GET /api/area/yo/membresia` en una llamada. Según los datos se muestra:
 * - el alta indisponible (sin credenciales o con los pagos apagados), sin botón de pago;
 * - el bloqueo de la cuenta: sin verificar (con el reenvío), suspendida, cuenta no activa o una
 *   anualidad ya pagada por delante, con su fecha;
 * - el pago sin terminar, con «Continuar el pago» (la misma página de Stripe), «Anularlo» con
 *   diálogo de confirmación y «Consultar el estado» (US6, P26); tras anular se anuncia el resultado
 *   y vuelven las modalidades;
 * - las modalidades como grupo de radio y, al elegir una, el resumen de FR-002 con sus seis
 *   datos antes de salir a Stripe. Sin textos de reembolso ni de desistimiento (P27).
 *
 * El navegador solo envía la modalidad y la renovación: el importe sale del plan en el servidor
 * (FR-003). «Continuar al pago» se deshabilita mientras se envía (sin dobles envíos) y lleva a la
 * página de Stripe con `window.location.assign`.
 *
 * Feature 016: si el plan la admite, se elige entre la renovación manual y la automática. Esta pide
 * una aceptación expresa y enseña antes cuánto y cuándo se cobra (US1, FR-001–FR-003). El bloque
 * Renovación dice cómo está y ofrece sus acciones (US3–US6). Al volver de Stripe con
 * `?actualizar=1` se pide el estado real (FR-026).
 */
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { CircleAlert, CreditCard } from 'lucide-react';
import Estado from '../componentes/Estado';
import BloqueRenovacion from '../componentes/BloqueRenovacion';
import { Casilla } from '../componentes/Campo';
import AccionesPagoAbierto, { AvisoAnulacion, avisoAnulacion } from '../componentes/PagoAbierto';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import { MENSAJE_RED, textoEspera, type Resultado } from '../lib/api';
import type { CodigoPlan, Membresia as DatosMembresia } from '../lib/cuenta';
import { euros, fechaHoraPeninsular, fechaPeninsular, numeroSocio } from '../lib/formato';
import { esPaginaDePago, iniciarPago, membresia as pedirMembresia, RUTA_MIS_PAGOS, rutaResultado, type MembresiaPagos, type PagoResultado, type PlanMembresia } from '../lib/pagos';
import { planParaActivar, renovacionesDe, renovacionInicial, RUTA_MEMBRESIA, RUTA_VUELTA, TEXTOS_RENOVACION, textoAceptacion, textoCadaCargo, textoPrimerCargo, type ModoRenovacion } from '../lib/renovacion';
import { concepto, TEXTOS } from '../lib/textos';
import { AvisoVerificacion } from './Inicio';

/** Una línea con el estado actual de la membresía. */
export function estadoEnUnaLinea(m: DatosMembresia): string {
  switch (m.estado) {
    case 'activa':
      return `${TEXTOS.activaHasta} ${fechaHoraPeninsular(m.vigente_hasta)}.`;
    case 'caducada':
      return m.caducada_en ? `${TEXTOS.caducoEl} ${fechaHoraPeninsular(m.caducada_en)}.` : TEXTOS.carnetNoValido;
    case 'pendiente':
      return TEXTOS.pendienteDePago;
    case 'suspendida':
      return TEXTOS.suspendidaCorta;
    default:
      return TEXTOS.sinMembresiaAun;
  }
}

/** La modalidad que se propone al abrir: la de la membresía actual o la única contratable. */
export function modalidadInicial(datos: MembresiaPagos): CodigoPlan | null {
  const contratables = datos.planes.filter((p) => p.contratable && renovacionesDe(datos, p).length > 0);
  const actual = contratables.find((p) => p.codigo === datos.membresia.plan?.codigo);
  if (actual) return actual.codigo;
  return contratables.length === 1 ? contratables[0].codigo : null;
}

function EstadoActual({ membresia }: { membresia: DatosMembresia }) {
  return (
    <section className="area-formulario area-membresia-estado" aria-labelledby="tu-membresia">
      <h2 id="tu-membresia">{TEXTOS.tuMembresia}</h2>
      <p>
        {membresia.numero !== null && <strong>{`${TEXTOS.numeroDeSocio} ${numeroSocio(membresia.numero)}`}</strong>}
        {membresia.numero !== null && membresia.plan && ` · ${membresia.plan.nombre} · `}
        {estadoEnUnaLinea(membresia)}
      </p>
      {/* Feature 015 · US5 (R17): el historial y los recibos. */}
      <a className="text-link" href={RUTA_MIS_PAGOS}>
        {TEXTOS.verMisPagos}
      </a>
    </section>
  );
}

/** Sin credenciales o con los pagos apagados: un aviso, sin botón de pago (FR-047, SC-008). */
function AltaIndisponible({ motivo }: { motivo: string | null }) {
  return (
    <section className="area-formulario area-pago-aviso" aria-labelledby="alta-indisponible">
      <CircleAlert className="area-icono" aria-hidden="true" />
      <h2 id="alta-indisponible">{TEXTOS.altaIndisponible}</h2>
      <p>{motivo}</p>
      <a className="text-link" href="/contacto">
        {TEXTOS.contactarAsociacion}
      </a>
    </section>
  );
}

/** Lo que impide pagar ahora a esta cuenta, con su texto (R15). */
function Bloqueo({ bloqueo }: { bloqueo: NonNullable<MembresiaPagos['bloqueo']> }) {
  if (bloqueo.motivo === 'sin_verificar')
    return (
      <div className="area-pago-verificacion">
        <p className="area-pago-bloqueo">{bloqueo.texto}</p>
        <AvisoVerificacion />
      </div>
    );
  return (
    <section className="area-formulario area-pago-aviso" aria-labelledby="pago-bloqueado">
      <h2 id="pago-bloqueado">{TEXTOS.pagoDeLaCuota}</h2>
      <p>{bloqueo.texto}</p>
      {bloqueo.motivo !== 'anualidad_futura' && (
        <a className="text-link" href="/contacto">
          {TEXTOS.contactarAsociacion}
        </a>
      )}
    </section>
  );
}

type AlAnular = (pago: PagoResultado | null) => void;

/** El pago abierto: sin modalidades hasta continuarlo o anularlo (FR-006, P26, US6.1). */
function PagoSinTerminar({ pago, onAnulado }: { pago: NonNullable<MembresiaPagos['pago_abierto']>; onAnulado: AlAnular }) {
  return (
    <section className="area-formulario area-pago-aviso" aria-labelledby="pago-sin-terminar">
      <h2 id="pago-sin-terminar">{TEXTOS.pagoSinTerminar}</h2>
      <p>
        {`${pago.concepto} · ${euros(pago.importe_centimos)} · ${pago.estado_texto}.`} {TEXTOS.pagoSinTerminarTexto}
      </p>
      <AccionesPagoAbierto pago={pago} onResultado={onAnulado} />
      <a className="text-link" href={rutaResultado(pago.id)}>
        {TEXTOS.consultarEstado}
      </a>
    </section>
  );
}

function Modalidad({ plan, elegido, deshabilitado, onElegir }: { plan: PlanMembresia; elegido: boolean; deshabilitado: boolean; onElegir: (codigo: CodigoPlan) => void }) {
  const id = `modalidad-${plan.codigo}`;
  const importe = plan.importe_centimos === null ? TEXTOS.importePendiente : euros(plan.importe_centimos);
  // Sin importe, el motivo es el mismo «Importe pendiente de aprobación»: no se repite.
  const motivo = !plan.contratable && plan.importe_centimos !== null ? plan.motivo_no_contratable : null;
  const detalle = plan.descripcion || motivo;
  return (
    <div className={`area-opcion${plan.contratable ? '' : ' area-opcion-inactiva'}`}>
      <input type="radio" id={id} name="modalidad" value={plan.codigo} checked={elegido} disabled={deshabilitado || !plan.contratable} onChange={() => onElegir(plan.codigo)} aria-describedby={detalle ? `${id}-detalle` : undefined} />
      <label htmlFor={id}>
        <span className="area-opcion-nombre">{plan.nombre}</span>
        <span className="area-opcion-importe">{importe}</span>
      </label>
      {detalle && (
        <p id={`${id}-detalle`} className="form-help">
          {plan.descripcion}
          {plan.descripcion && motivo ? ' ' : ''}
          {motivo}
        </p>
      )}
    </div>
  );
}

/** Cuándo empezaría la anualidad: al confirmarse el pago o al terminar la vigente (FR-002). */
export function textoInicio(inicioPrevisto: string | null): string {
  return inicioPrevisto ? `El ${fechaHoraPeninsular(inicioPrevisto)}, cuando termina tu anualidad vigente.` : TEXTOS.alConfirmarse;
}

/** La referencia a las condiciones aceptadas por la cuenta, con versión y fecha (P27). */
export function textoCondiciones({ version, aceptadas_en }: MembresiaPagos['condiciones']): string {
  return version && aceptadas_en ? `Aceptaste las condiciones del Área Peñasagra (versión ${version}) el ${fechaPeninsular(aceptadas_en)}.` : TEXTOS.sinCondiciones;
}

/** Los seis datos de FR-002, en una lista de definiciones legible a 360 px. */
export function ResumenPago({ plan, datos }: { plan: PlanMembresia; datos: MembresiaPagos }) {
  const inicio = textoInicio(datos.inicio_previsto);
  const condiciones = textoCondiciones(datos.condiciones);
  return (
    <section className="area-pago-resumen" aria-labelledby="resumen-pago">
      <h3 id="resumen-pago">{TEXTOS.resumenAntesDePagar}</h3>
      <dl>
        <dt>{TEXTOS.conceptoEtiqueta}</dt>
        <dd>{concepto(plan.nombre, datos.finalidad)}</dd>
        <dt>{TEXTOS.total}</dt>
        <dd className="area-pago-total">{plan.importe_centimos === null ? TEXTOS.importePendiente : euros(plan.importe_centimos)}</dd>
        <dt>{TEXTOS.periodicidad}</dt>
        <dd>{TEXTOS.periodicidadTexto}</dd>
        <dt>{TEXTOS.empieza}</dt>
        <dd>{inicio}</dd>
        <dt>{TEXTOS.cobro}</dt>
        <dd>{TEXTOS.cobroTexto}</dd>
        <dt>{TEXTOS.condiciones}</dt>
        <dd>{condiciones}</dd>
      </dl>
    </section>
  );
}

/** Lo que hay que saber antes de aceptar un cargo que se repite (016, FR-002 y FR-008). */
export function ResumenAutomatica({ plan, datos }: { plan: PlanMembresia; datos: MembresiaPagos }) {
  const importe = plan.importe_centimos ?? 0;
  const { primer_cargo_en, siguiente_cargo_en } = datos.automatica;
  const T = TEXTOS_RENOVACION;
  return (
    <section className="area-pago-resumen" aria-labelledby="resumen-pago">
      <h3 id="resumen-pago">{primer_cargo_en ? T.hoyNada : TEXTOS.resumenAntesDePagar}</h3>
      <dl>
        <dt>{TEXTOS.conceptoEtiqueta}</dt>
        <dd>{concepto(plan.nombre, datos.finalidad)}</dd>
        <dt>{T.hoy}</dt>
        <dd className="area-pago-total">{euros(primer_cargo_en ? 0 : importe)}</dd>
        <dt>{T.cadaCargo}</dt>
        <dd>{textoCadaCargo(importe)}</dd>
        <dt>{T.primerCargo}</dt>
        <dd>{textoPrimerCargo(primer_cargo_en)}</dd>
        <dt>{T.siguienteCargo}</dt>
        <dd>{`El ${fechaPeninsular(siguiente_cargo_en)}, y después, cada año.`}</dd>
        <dt>{T.desactivarla}</dt>
        <dd>{T.desactivarlaTexto}</dd>
        <dt>{T.siCambia}</dt>
        <dd>{T.siCambiaTexto}</dd>
        <dt>{TEXTOS.cobro}</dt>
        <dd>{TEXTOS.cobroTexto}</dd>
        <dt>{TEXTOS.condiciones}</dt>
        <dd>{textoCondiciones(datos.condiciones)}</dd>
      </dl>
    </section>
  );
}

/** «Manual» o «Automática · cargo anual», solo con las que admite el plan (016, US1.1 y US1.7). */
function ElegirRenovacion({ opciones, datos, form }: { opciones: ModoRenovacion[]; datos: MembresiaPagos; form: Formulario }) {
  const T = TEXTOS_RENOVACION;
  const textos = { manual: [T.manual, T.manualTexto], automatica: [T.automatica, T.automaticaTexto] } as const;
  return (
    <fieldset className="area-opciones area-opciones-renovacion">
      <legend>{T.eligeRenovacion}</legend>
      {opciones.map((modo) => {
        // Sin margen para programar el primer cargo, se explica y no se puede elegir (FR-008).
        const motivo = modo === 'automatica' && !datos.automatica.disponible ? datos.automatica.motivo : null;
        const id = `renovacion-${modo}`;
        return (
          <div key={modo} className={`area-opcion${motivo ? ' area-opcion-inactiva' : ''}`}>
            <input type="radio" id={id} name="renovacion" value={modo} checked={form.renovacion === modo} disabled={form.enviando || motivo !== null} onChange={() => form.onRenovacion(modo)} aria-describedby={`${id}-detalle`} />
            <label htmlFor={id}>
              <span className="area-opcion-nombre">{textos[modo][0]}</span>
            </label>
            <p id={`${id}-detalle`} className="form-help">
              {motivo ?? textos[modo][1]}
            </p>
          </div>
        );
      })}
    </fieldset>
  );
}

export type Formulario = {
  elegido: CodigoPlan | null;
  renovacion: ModoRenovacion | null;
  acepta: boolean;
  faltaAceptar: boolean;
  enviando: boolean;
  error: string;
  onElegir: (codigo: CodigoPlan) => void;
  onRenovacion: (modo: ModoRenovacion) => void;
  onAceptar: (acepta: boolean) => void;
  onContinuar: () => void;
};

/** Modalidades, renovación, resumen y «Continuar al pago» (con «Reintentar» tras un error). */
function ElegirYPagar({ datos, form }: { datos: MembresiaPagos; form: Formulario }) {
  // Con un año ya pagado por delante solo se puede activar la automática (016, FR-008 y FR-030).
  const soloActivar = datos.bloqueo?.motivo === 'anualidad_futura';
  const planes = soloActivar ? datos.planes.filter((p) => renovacionesDe(datos, p).length > 0) : datos.planes;
  const plan = planes.find((p) => p.codigo === form.elegido && p.contratable) ?? null;
  const opciones = plan ? renovacionesDe(datos, plan) : [];
  const automatica = form.renovacion === 'automatica' && opciones.includes('automatica') && datos.automatica.disponible;
  const manual = form.renovacion === 'manual' && opciones.includes('manual');
  const enPlazo = automatica && datos.automatica.primer_cargo_en !== null;
  function alEnviar(e: FormEvent) {
    e.preventDefault();
    form.onContinuar();
  }
  return (
    <form id="pagar" className="area-formulario area-pago" aria-labelledby="pago-cuota" noValidate onSubmit={alEnviar}>
      <h2 id="pago-cuota">{soloActivar ? TEXTOS_RENOVACION.activarTitulo : TEXTOS.pagoDeLaCuota}</h2>
      {soloActivar && <p className="area-pago-nota">{datos.bloqueo?.texto}</p>}
      <fieldset className="area-opciones">
        <legend>{TEXTOS.eligeModalidad}</legend>
        {planes.map((p) => (
          <Modalidad key={p.codigo} plan={p} elegido={form.elegido === p.codigo} deshabilitado={form.enviando} onElegir={form.onElegir} />
        ))}
      </fieldset>
      {/* Si solo hay manual, todo queda como en la 015 (US1.7). */}
      {opciones.includes('automatica') && <ElegirRenovacion opciones={opciones} datos={datos} form={form} />}
      {plan && manual && <ResumenPago plan={plan} datos={datos} />}
      {plan && automatica && (
        <>
          <ResumenAutomatica plan={plan} datos={datos} />
          <div className="area-pago-aceptacion">
            <Casilla
              id="acepta-renovacion"
              etiqueta={textoAceptacion(plan.importe_centimos ?? 0)}
              required
              checked={form.acepta}
              disabled={form.enviando}
              error={form.faltaAceptar ? TEXTOS_RENOVACION.faltaAceptar : null}
              onChange={(e) => form.onAceptar(e.target.checked)}
            />
          </div>
        </>
      )}
      <ErrorFormulario mensaje={form.error} />
      <button type="submit" className="button" disabled={(!manual && !automatica) || form.enviando}>
        <CreditCard size={18} aria-hidden="true" />
        {form.enviando ? TEXTOS.abriendoPago : form.error ? TEXTOS.reintentar : enPlazo ? TEXTOS_RENOVACION.continuarEnStripe : TEXTOS.continuarAlPago}
      </button>
    </form>
  );
}

/** Con un año pagado por delante, la automática se puede activar si algún plan la admite (FR-008). */
function BloqueoOActivar({ datos, form }: { datos: MembresiaPagos; form: Formulario }) {
  const bloqueo = datos.bloqueo;
  if (!bloqueo) return null;
  const admiteAutomatica = datos.planes.some((p) => p.renovaciones.includes('automatica'));
  if (bloqueo.motivo !== 'anualidad_futura' || !admiteAutomatica) return <Bloqueo bloqueo={bloqueo} />;
  if (datos.automatica.disponible) return <ElegirYPagar datos={datos} form={form} />;
  // Ya está pagado y aún no se puede programar: solo el motivo, que ya dice hasta cuándo.
  return <Bloqueo bloqueo={{ ...bloqueo, texto: datos.automatica.motivo ?? bloqueo.texto }} />;
}

type Renovar = { onCambio: () => void; onSinSesion: () => void; onActivar: () => void };
const SIN_RENOVAR: Renovar = { onCambio: () => undefined, onSinSesion: () => undefined, onActivar: () => undefined };

/** Marcado de Mi membresía con los datos ya cargados, sin efectos (se prueba sin navegador). */
export function VistaMembresia({ datos, form, aviso = '', onAnulado = () => undefined, renovar = SIN_RENOVAR }: { datos: MembresiaPagos; form: Formulario; aviso?: string; onAnulado?: AlAnular; renovar?: Renovar }) {
  const { renovacion, membresia } = datos;
  // El bloque Renovación es para quien es o ha sido socio, o tiene algo a medias o una tarjeta que
  // gestionar en Stripe (016, FR-019 y FR-025).
  const conRenovacion = renovacion.estado !== 'ninguna' || renovacion.acciones.length > 0 || (membresia.numero !== null && datos.planes.some((p) => p.renovaciones.includes('automatica')));
  let bloque;
  // Un pago sin terminar se puede continuar o anular aunque los pagos nuevos no estén disponibles
  // o la membresía esté suspendida (FR-030, P26, US9.7; convergencia T107).
  if (datos.pago_abierto) bloque = <PagoSinTerminar pago={datos.pago_abierto} onAnulado={onAnulado} />;
  // Con la renovación automática en marcha, o su activación a medias, basta su bloque (016, FR-030).
  else if (renovacion.estado === 'sin_terminar' || datos.bloqueo?.motivo === 'renovacion_automatica') bloque = null;
  else if (!datos.pagos_disponibles) bloque = <AltaIndisponible motivo={datos.motivo_no_disponible} />;
  else if (datos.bloqueo) bloque = <BloqueoOActivar datos={datos} form={form} />;
  else if (datos.planes.length === 0) bloque = <Estado tipo="vacio" titulo={TEXTOS.sinModalidades} />;
  else bloque = <ElegirYPagar datos={datos} form={form} />;
  return (
    <div className="area-mi-membresia">
      <AvisoAnulacion aviso={aviso} />
      <EstadoActual membresia={datos.membresia} />
      {conRenovacion && <BloqueRenovacion renovacion={renovacion} membresia={membresia} onCambio={renovar.onCambio} onSinSesion={renovar.onSinSesion} onActivar={planParaActivar(datos, form.elegido) ? renovar.onActivar : undefined} />}
      {bloque}
    </div>
  );
}

/** Los cinco estados del área (FR-058) o la vista con datos. */
export function CuerpoMembresia({ resultado, form, aviso, onAnulado, onReintentar, renovar, vuelta = false }: { resultado: Resultado<MembresiaPagos> | null; form: Formulario; aviso?: string; onAnulado?: AlAnular; onReintentar?: () => void; renovar?: Renovar; vuelta?: boolean }) {
  if (resultado === null) return <Estado tipo="carga" titulo={TEXTOS.cargandoMembresia} />;
  switch (resultado.tipo) {
    case 'ok':
      return <VistaMembresia datos={resultado.datos} form={form} aviso={aviso} onAnulado={onAnulado} renovar={renovar} />;
    case 'sin_sesion':
      return <Estado tipo="sesion_caducada" destino={vuelta ? RUTA_VUELTA : RUTA_MEMBRESIA} />;
    case 'denegado':
      return <Estado tipo="denegado" mensaje={resultado.mensaje} />;
    case 'no_disponible':
      return <Estado tipo="vacio" titulo={TEXTOS.noDisponible} />;
    default:
      return <Estado tipo="error" mensaje={'mensaje' in resultado ? resultado.mensaje : MENSAJE_RED} onReintentar={onReintentar} />;
  }
}

/** Se vuelve de Stripe (activación o portal): hay que pedir el estado real (016, FR-026). */
export function esVuelta(consulta: string): boolean {
  return new URLSearchParams(consulta).get('actualizar') === '1';
}

export default function Membresia() {
  const [resultado, setResultado] = useState<Resultado<MembresiaPagos> | null>(null);
  const [vuelta] = useState(() => typeof window !== 'undefined' && esVuelta(window.location.search));
  const [elegido, setElegido] = useState<CodigoPlan | null>(null);
  const [renovacion, setRenovacion] = useState<ModoRenovacion | null>(null);
  const [acepta, setAcepta] = useState(false);
  const [faltaAceptar, setFaltaAceptar] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');

  const cargar = useCallback(() => {
    setResultado(null);
    void pedirMembresia(vuelta).then(setResultado);
  }, [vuelta]);
  useEffect(cargar, [cargar]);

  const datos = resultado?.tipo === 'ok' ? resultado.datos : null;

  // La aceptación es del importe que se ve: cambiar de modalidad o de renovación la retira.
  const elegirRenovacion = useCallback((modo: ModoRenovacion | null) => {
    setRenovacion(modo);
    setAcepta(false);
    setFaltaAceptar(false);
  }, []);
  const elegir = useCallback(
    (codigo: CodigoPlan, origen: MembresiaPagos) => {
      setElegido(codigo);
      elegirRenovacion(renovacionInicial(origen, origen.planes.find((p) => p.codigo === codigo) ?? null));
    },
    [elegirRenovacion],
  );
  useEffect(() => {
    if (!datos) return;
    // Datos nuevos, quizá con otro importe: hay que volver a aceptarlo. Lo elegido se conserva
    // solo si sigue siendo posible.
    setAcepta(false);
    const plan = datos.planes.find((p) => p.codigo === elegido && p.contratable);
    if (plan && renovacion && renovacionesDe(datos, plan).includes(renovacion)) return;
    const inicial = modalidadInicial(datos);
    if (inicial && inicial !== elegido) elegir(inicial, datos);
    else if (plan && renovacion) elegirRenovacion(renovacionInicial(datos, plan));
  }, [datos]); // solo al llegar datos nuevos: después manda lo que elija la persona

  const recargar = useCallback(() => void pedirMembresia().then(setResultado), []);

  async function continuar() {
    if (enviando || elegido === null || renovacion === null) return;
    if (renovacion === 'automatica' && !acepta) {
      setFaltaAceptar(true);
      document.getElementById('acepta-renovacion')?.focus();
      return;
    }
    setEnviando(true);
    setError('');
    const r = await iniciarPago(elegido, renovacion);
    if (r.tipo === 'ok' && esPaginaDePago(r.datos.checkout_url)) {
      // Se queda «Abriendo la página de pago…» hasta que el navegador sale hacia Stripe.
      window.location.assign(r.datos.checkout_url);
      return;
    }
    setEnviando(false);
    if (r.tipo === 'sin_sesion') return setResultado(r);
    if (r.tipo === 'limite') setError(`${r.mensaje} ${textoEspera(r.segundos)}`);
    else setError('mensaje' in r ? r.mensaje : MENSAJE_RED);
    // Un 409 dice que algo cambió (un pago abierto, el plan): se actualiza la vista sin perder el aviso.
    if (r.tipo === 'conflicto') void pedirMembresia().then((nuevo) => nuevo.tipo === 'ok' && setResultado(nuevo));
  }

  // US6: tras anular se anuncia el resultado y se recargan los datos sin pasar por «Cargando»,
  // para que vuelvan las modalidades (o el estado confirmado, si Stripe ya lo había cobrado).
  function alAnular(pago: PagoResultado | null) {
    setAviso(pago ? avisoAnulacion(pago) : '');
    recargar();
  }

  // «Activar la renovación automática»: la elige en el formulario y lleva hasta allí (016, FR-020).
  function activar() {
    if (!datos) return;
    const plan = planParaActivar(datos, elegido);
    if (!plan) return;
    setElegido(plan);
    elegirRenovacion('automatica');
    requestAnimationFrame(() => {
      document.getElementById('pagar')?.scrollIntoView();
      document.getElementById('renovacion-automatica')?.focus({ preventScroll: true });
    });
  }

  const form: Formulario = {
    elegido,
    renovacion,
    acepta,
    faltaAceptar,
    enviando,
    error,
    onElegir: (codigo) => datos && elegir(codigo, datos),
    onRenovacion: elegirRenovacion,
    onAceptar: (valor) => {
      setAcepta(valor);
      setFaltaAceptar(false);
    },
    onContinuar: () => void continuar(),
  };
  const renovar: Renovar = { onCambio: recargar, onSinSesion: () => setResultado({ tipo: 'sin_sesion', mensaje: '' }), onActivar: activar };
  return (
    <>
      <CabeceraArea titulo={TEXTOS.miMembresia} descripcion={TEXTOS.miMembresiaTexto} miga={TEXTOS.miMembresia} />
      <CuerpoArea>
        <CuerpoMembresia resultado={resultado} form={form} aviso={aviso} onAnulado={alAnular} onReintentar={cargar} renovar={renovar} vuelta={vuelta} />
      </CuerpoArea>
    </>
  );
}
