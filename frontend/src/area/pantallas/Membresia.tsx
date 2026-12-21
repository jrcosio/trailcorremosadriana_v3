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
 * El navegador solo envía la modalidad (y la renovación manual): el importe sale del plan en el
 * servidor (FR-003). «Continuar al pago» se deshabilita mientras se envía (sin dobles envíos) y
 * lleva a la página de Stripe con `window.location.assign`.
 */
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { CircleAlert, CreditCard } from 'lucide-react';
import Estado from '../componentes/Estado';
import AccionesPagoAbierto, { AvisoAnulacion, avisoAnulacion } from '../componentes/PagoAbierto';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import { MENSAJE_RED, textoEspera, type Resultado } from '../lib/api';
import type { CodigoPlan, Membresia as DatosMembresia } from '../lib/cuenta';
import { euros, fechaHoraPeninsular, fechaPeninsular, numeroSocio } from '../lib/formato';
import { esPaginaDePago, iniciarPago, membresia as pedirMembresia, RUTA_MIS_PAGOS, rutaResultado, type MembresiaPagos, type PagoResultado, type PlanMembresia } from '../lib/pagos';
import { concepto, TEXTOS } from '../lib/textos';
import { AvisoVerificacion } from './Inicio';

export const RUTA_MEMBRESIA = '/area-penasagra/membresia';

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
  const contratables = datos.planes.filter((p) => p.contratable);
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

type Formulario = {
  elegido: CodigoPlan | null;
  enviando: boolean;
  error: string;
  onElegir: (codigo: CodigoPlan) => void;
  onContinuar: () => void;
};

/** Modalidades, resumen y «Continuar al pago» (con «Reintentar» tras un error). */
function ElegirYPagar({ datos, form }: { datos: MembresiaPagos; form: Formulario }) {
  const plan = datos.planes.find((p) => p.codigo === form.elegido && p.contratable) ?? null;
  function alEnviar(e: FormEvent) {
    e.preventDefault();
    form.onContinuar();
  }
  return (
    <form className="area-formulario area-pago" aria-labelledby="pago-cuota" noValidate onSubmit={alEnviar}>
      <h2 id="pago-cuota">{TEXTOS.pagoDeLaCuota}</h2>
      <fieldset className="area-opciones">
        <legend>{TEXTOS.eligeModalidad}</legend>
        {datos.planes.map((p) => (
          <Modalidad key={p.codigo} plan={p} elegido={form.elegido === p.codigo} deshabilitado={form.enviando} onElegir={form.onElegir} />
        ))}
      </fieldset>
      {plan && <ResumenPago plan={plan} datos={datos} />}
      <ErrorFormulario mensaje={form.error} />
      <button type="submit" className="button" disabled={!plan || form.enviando}>
        <CreditCard size={18} aria-hidden="true" />
        {form.enviando ? TEXTOS.abriendoPago : form.error ? TEXTOS.reintentar : TEXTOS.continuarAlPago}
      </button>
    </form>
  );
}

/** Marcado de Mi membresía con los datos ya cargados, sin efectos (se prueba sin navegador). */
export function VistaMembresia({ datos, form, aviso = '', onAnulado = () => undefined }: { datos: MembresiaPagos; form: Formulario; aviso?: string; onAnulado?: AlAnular }) {
  let bloque;
  // Un pago sin terminar se puede continuar o anular aunque los pagos nuevos no estén disponibles
  // o la membresía esté suspendida (FR-030, P26, US9.7; convergencia T107).
  if (datos.pago_abierto) bloque = <PagoSinTerminar pago={datos.pago_abierto} onAnulado={onAnulado} />;
  else if (!datos.pagos_disponibles) bloque = <AltaIndisponible motivo={datos.motivo_no_disponible} />;
  else if (datos.bloqueo) bloque = <Bloqueo bloqueo={datos.bloqueo} />;
  else if (datos.planes.length === 0) bloque = <Estado tipo="vacio" titulo={TEXTOS.sinModalidades} />;
  else bloque = <ElegirYPagar datos={datos} form={form} />;
  return (
    <div className="area-mi-membresia">
      <AvisoAnulacion aviso={aviso} />
      <EstadoActual membresia={datos.membresia} />
      {bloque}
    </div>
  );
}

/** Los cinco estados del área (FR-058) o la vista con datos. */
export function CuerpoMembresia({ resultado, form, aviso, onAnulado, onReintentar }: { resultado: Resultado<MembresiaPagos> | null; form: Formulario; aviso?: string; onAnulado?: AlAnular; onReintentar?: () => void }) {
  if (resultado === null) return <Estado tipo="carga" titulo={TEXTOS.cargandoMembresia} />;
  switch (resultado.tipo) {
    case 'ok':
      return <VistaMembresia datos={resultado.datos} form={form} aviso={aviso} onAnulado={onAnulado} />;
    case 'sin_sesion':
      return <Estado tipo="sesion_caducada" destino={RUTA_MEMBRESIA} />;
    case 'denegado':
      return <Estado tipo="denegado" mensaje={resultado.mensaje} />;
    case 'no_disponible':
      return <Estado tipo="vacio" titulo={TEXTOS.noDisponible} />;
    default:
      return <Estado tipo="error" mensaje={'mensaje' in resultado ? resultado.mensaje : MENSAJE_RED} onReintentar={onReintentar} />;
  }
}

export default function Membresia() {
  const [resultado, setResultado] = useState<Resultado<MembresiaPagos> | null>(null);
  const [elegido, setElegido] = useState<CodigoPlan | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');

  const cargar = useCallback(() => {
    setResultado(null);
    void pedirMembresia().then(setResultado);
  }, []);
  useEffect(cargar, [cargar]);
  useEffect(() => {
    if (resultado?.tipo === 'ok') setElegido((actual) => actual ?? modalidadInicial(resultado.datos));
  }, [resultado]);

  async function continuar() {
    if (enviando || elegido === null) return;
    setEnviando(true);
    setError('');
    const r = await iniciarPago(elegido);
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
    void pedirMembresia().then(setResultado);
  }

  const form: Formulario = { elegido, enviando, error, onElegir: setElegido, onContinuar: () => void continuar() };
  return (
    <>
      <CabeceraArea titulo={TEXTOS.miMembresia} descripcion={TEXTOS.miMembresiaTexto} miga={TEXTOS.miMembresia} />
      <CuerpoArea>
        <CuerpoMembresia resultado={resultado} form={form} aviso={aviso} onAnulado={alAnular} onReintentar={cargar} />
      </CuerpoArea>
    </>
  );
}
