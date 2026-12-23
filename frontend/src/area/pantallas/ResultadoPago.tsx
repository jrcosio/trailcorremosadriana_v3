/**
 * Resultado del pago (feature 015 · US3, research R10 y R17, FR-027–FR-032 y FR-040).
 *
 * Stripe vuelve aquí con `?pago=<id>` (y `&cancelado=1` si la persona pulsó «Volver»). La página
 * no decide nada: pide al servidor el estado del pago (`GET /api/area/yo/pagos/{id}`), que puede
 * preguntar a Stripe y aplicar el cobro con las mismas reglas que el aviso (FR-029). Ni la vuelta,
 * ni sus parámetros, ni ningún botón activan una membresía (FR-013).
 *
 * - Mientras el pago sigue abierto, «Verificando el pago» en una región `aria-live="polite"`, con
 *   consultas espaciadas (`esperasConsulta`, unos 62 s). La espera se detiene en un estado final
 *   o al ocultarse la pestaña, y se reanuda con una consulta al volver a ella.
 * - Agotada la espera: «Sigue pendiente de confirmar», con el correo prometido y Mis pagos.
 * - `cancelado=1` solo cambia el texto: «Pago no completado», sin esperar (FR-032). Si el pago
 *   sigue abierto, con «Continuar el pago» y «Anularlo» (US6, P26); tras anular se muestra lo que
 *   devuelve el servidor y el foco pasa al título.
 * - Un pago de otra cuenta o inexistente: «No encontramos ese pago» (FR-028, el mismo 404).
 * - El pago de un artículo (feature 022, FR-039) habla de su pedido, nunca de la cuota, y lleva a Mis
 *   pedidos.
 * - Sin sesión: entrar y volver a este mismo resultado (FR-031); el destino lo valida
 *   `destinoSeguro` con un patrón cerrado.
 */
import { useCallback, useEffect, useState } from 'react';
import { CircleAlert, CircleCheck, Clock, LoaderCircle, ReceiptText } from 'lucide-react';
import Estado from '../componentes/Estado';
import AccionesPagoAbierto from '../componentes/PagoAbierto';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import { Datos } from '../componentes/Datos';
import type { Resultado } from '../lib/api';
import { confirmado, porRecoger, RUTA_PEDIDOS, rutaArticulo, TEXTOS_ARTICULOS, type Pedido } from '../lib/articulos';
import { esFinal, esperasConsulta } from '../lib/consulta';
import { INICIO_AREA } from '../lib/destino';
import { euros, fechaHoraPeninsular, numeroSocio } from '../lib/formato';
import { pago as pedirPago, RUTA_MIS_PAGOS, rutaResultado, type PagoResultado } from '../lib/pagos';
import { RUTA_MEMBRESIA, TEXTOS_RENOVACION } from '../lib/renovacion';
import { ESTADOS_PAGO, TEXTOS } from '../lib/textos';

const CIERRES_SIN_COBRO = new Set(['expirado', 'cancelado', 'fallido']);

/** El pago y la cancelación que trae la dirección; un id que no sea un entero seguro no vale. */
export function leerRetorno(consulta: string): { id: number | null; cancelado: boolean } {
  const parametros = new URLSearchParams(consulta);
  const valor = parametros.get('pago') ?? '';
  const numero = /^[0-9]{1,18}$/.test(valor) ? Number(valor) : NaN;
  const id = Number.isSafeInteger(numero) && numero >= 1 ? numero : null;
  return { id, cancelado: parametros.get('cancelado') === '1' };
}

export type VistaResultado =
  | { tipo: 'carga' }
  | { tipo: 'pago'; pago: PagoResultado; agotado: boolean }
  | { tipo: 'no_encontrado' }
  | { tipo: 'sin_sesion' }
  | { tipo: 'denegado'; mensaje: string }
  | { tipo: 'error'; mensaje: string };

/**
 * Lo que se muestra tras una respuesta. Un fallo pasajero mientras ya se ve el pago no lo
 * oculta: se sigue esperando con el último estado confirmado.
 */
export function siguienteVista(anterior: VistaResultado, r: Resultado<PagoResultado>): VistaResultado {
  switch (r.tipo) {
    case 'ok':
      return { tipo: 'pago', pago: r.datos, agotado: false };
    case 'no_disponible':
      return { tipo: 'no_encontrado' };
    case 'sin_sesion':
      return { tipo: 'sin_sesion' };
    case 'denegado':
      return { tipo: 'denegado', mensaje: r.mensaje };
    default:
      return anterior.tipo === 'pago' ? anterior : { tipo: 'error', mensaje: r.mensaje };
  }
}

/** Se sigue consultando mientras el pago esté abierto, sin `cancelado=1` y sin agotar la espera. */
export function sigueEsperando(vista: VistaResultado, cancelado: boolean): boolean {
  return vista.tipo === 'pago' && !vista.agotado && !cancelado && !esFinal(vista.pago.estado);
}

function Concepto({ pago }: { pago: PagoResultado }) {
  return <p className="area-resultado-concepto">{`${pago.concepto} · ${euros(pago.importe_centimos)}`}</p>;
}

/** Las salidas del pago de un artículo: su pedido y, si no se hizo y aún se puede pedir, su ficha. */
function EnlacesPedido({ pedido, principal }: { pedido: Pedido; principal: 'pedidos' | 'articulo' | null }) {
  const alArticulo = principal === 'articulo' && pedido.articulo_id !== null;
  const aPedidos = principal !== null && !alArticulo;
  return (
    <div className="area-enlaces">
      {alArticulo && (
        <a className="button" href={rutaArticulo(pedido.articulo_id!)}>
          {TEXTOS_ARTICULOS.volverAlArticulo}
        </a>
      )}
      <a className={aPedidos ? 'button' : 'text-link'} href={RUTA_PEDIDOS}>
        {TEXTOS_ARTICULOS.verMisPedidos}
      </a>
      <a className="text-link" href={RUTA_MIS_PAGOS}>
        {TEXTOS.verMisPagos}
      </a>
    </div>
  );
}

/** Lo que cambia según se pague la cuota o un artículo. */
function textosDe(pago: PagoResultado) {
  const T = TEXTOS_ARTICULOS;
  if (pago.pedido) return { revision: T.pagoEnRevision, revisado: T.pagoRevisado, noTerminado: T.pagoNoTerminado, cerrado: T.pagoCerrado, pendiente: T.siguePendiente };
  const cerrado = pago.estado_texto === ESTADOS_PAGO.cobro_fallido ? TEXTOS_RENOVACION.cobroFallidoResultado : TEXTOS.pagoCerrado;
  return { revision: TEXTOS.pagoEnRevisionTexto, revisado: TEXTOS.pagoRevisadoTexto, noTerminado: TEXTOS.pagoNoTerminado, cerrado, pendiente: TEXTOS.siguePendienteTexto };
}

/** Las salidas de cada estado; sin principal cuando ya hay acciones del pago (US6). */
function EnlacesFinales({ principal, pedido = null }: { principal: 'pagos' | 'membresia' | null; pedido?: Pedido | null }) {
  if (pedido) return <EnlacesPedido pedido={pedido} principal={principal && (principal === 'pagos' ? 'pedidos' : 'articulo')} />;
  return (
    <div className="area-enlaces">
      {principal === 'membresia' && (
        <a className="button" href={RUTA_MEMBRESIA}>
          {TEXTOS.irAMiMembresiaEnlace}
        </a>
      )}
      {principal === 'pagos' && (
        <a className="button" href={RUTA_MIS_PAGOS}>
          {TEXTOS.verMisPagos}
        </a>
      )}
      {principal !== 'pagos' && (
        <a className="text-link" href={RUTA_MIS_PAGOS}>
          {TEXTOS.verMisPagos}
        </a>
      )}
      <a className="text-link" href={INICIO_AREA}>
        {TEXTOS.volverAlInicio}
      </a>
    </div>
  );
}

function EnlaceRecibo({ url }: { url: string }) {
  return (
    <a className="text-link" href={url} target="_blank" rel="noopener noreferrer" aria-label={`${TEXTOS.verRecibo} (${TEXTOS.otraPestana})`}>
      <ReceiptText size={16} aria-hidden="true" />
      {TEXTOS.verRecibo}
    </a>
  );
}

/** «Pago confirmado»: número, modalidad, vigencia e importe, y enlaces al carnet y a Mis pagos. */
function Confirmado({ pago, membresia }: { pago: PagoResultado; membresia: NonNullable<PagoResultado['membresia']> }) {
  return (
    <>
      <CircleCheck className="area-icono area-resultado-icono-ok" aria-hidden="true" />
      <h2 id="resultado-pago" tabIndex={-1}>{TEXTOS.pagoConfirmado}</h2>
      {/* Lo ocurrido al confirmarse, no la finalidad del inicio (FR-010; convergencia T109). */}
      <p>{membresia.alta ? TEXTOS.yaEresSocio : TEXTOS.cuotaRenovada}</p>
      <dl className="area-resultado-datos">
        <dt>{TEXTOS.numeroDeSocio}</dt>
        <dd>{numeroSocio(membresia.numero)}</dd>
        {pago.plan && (
          <>
            <dt>{TEXTOS.modalidad}</dt>
            <dd>{pago.plan.nombre}</dd>
          </>
        )}
        <dt>{TEXTOS.vigenteHasta}</dt>
        <dd>{fechaHoraPeninsular(membresia.vigente_hasta)}</dd>
        <dt>{TEXTOS.importePagado}</dt>
        <dd>{euros(pago.importe_centimos)}</dd>
        {/* Feature 016 (FR-018): su próximo cargo y cómo pararlo están en Mi membresía. */}
        {pago.renovacion === 'automatica' && (
          <>
            <dt>{TEXTOS_RENOVACION.renovacion}</dt>
            <dd>{TEXTOS_RENOVACION.automatica}</dd>
          </>
        )}
      </dl>
      <div className="area-enlaces">
        <a className="button" href={INICIO_AREA}>
          {TEXTOS.verMiCarnet}
        </a>
        {pago.renovacion === 'automatica' && (
          <a className="text-link" href={RUTA_MEMBRESIA}>
            {TEXTOS_RENOVACION.verRenovacion}
          </a>
        )}
        <a className="text-link" href={RUTA_MIS_PAGOS}>
          {TEXTOS.verMisPagos}
        </a>
        {pago.url_recibo && <EnlaceRecibo url={pago.url_recibo} />}
      </div>
    </>
  );
}

/** El pago de un artículo, ya cobrado y con su pedido reservado (feature 022, FR-039). */
function PedidoConfirmado({ pago, pedido }: { pago: PagoResultado; pedido: Pedido }) {
  const T = TEXTOS_ARTICULOS;
  return (
    <>
      <CircleCheck className="area-icono area-resultado-icono-ok" aria-hidden="true" />
      <h2 id="resultado-pago" tabIndex={-1}>{TEXTOS.pagoConfirmado}</h2>
      <p>{T.pedidoReservado}</p>
      <Datos
        filas={[
          [T.articulo, pedido.articulo],
          [T.variante, pedido.variante],
          [TEXTOS.importePagado, euros(pago.importe_centimos)],
          [TEXTOS.estado, pedido.estado_texto],
          [T.recogida, porRecoger(pedido) ? <span className="area-texto-libre">{pedido.recogida}</span> : null],
          [T.fechasRecogida, porRecoger(pedido) ? <span className="area-texto-libre">{pedido.recogida_fechas}</span> : null],
        ]}
      />
      <div className="area-enlaces">
        <a className="button" href={RUTA_PEDIDOS}>
          {T.verMisPedidos}
        </a>
        {pago.url_recibo && <EnlaceRecibo url={pago.url_recibo} />}
      </div>
    </>
  );
}

type AlAnular = (pago: PagoResultado | null) => void;

/** Cada estado del pago con su título, su explicación y sus salidas. */
function ContenidoPago({ pago, agotado, cancelado, onAnulado }: { pago: PagoResultado; agotado: boolean; cancelado: boolean; onAnulado: AlAnular }) {
  const { pedido } = pago;
  const textos = textosDe(pago);
  // FR-040: cobrado y en revisión nunca se presenta como alta ni renovación.
  if (pago.en_revision)
    return (
      <>
        <CircleAlert className="area-icono" aria-hidden="true" />
        <h2 id="resultado-pago" tabIndex={-1}>{TEXTOS.pagoEnRevision}</h2>
        <Concepto pago={pago} />
        <p>{textos.revision}</p>
        <EnlacesFinales principal="pagos" pedido={pedido} />
      </>
    );
  // US8: ya revisado por la asociación, pero sin anualidad; tampoco es un alta.
  if (pago.estado_texto === ESTADOS_PAGO.revisado)
    return (
      <>
        <ReceiptText className="area-icono" aria-hidden="true" />
        <h2 id="resultado-pago" tabIndex={-1}>{TEXTOS.pagoRevisado}</h2>
        <Concepto pago={pago} />
        <p>{textos.revisado}</p>
        <EnlacesFinales principal="pagos" pedido={pedido} />
      </>
    );
  if (pago.estado === 'pagado' && pago.membresia) return <Confirmado pago={pago} membresia={pago.membresia} />;
  if (pago.estado === 'pagado' && pedido && confirmado(pedido)) return <PedidoConfirmado pago={pago} pedido={pedido} />;
  const abierto = !esFinal(pago.estado);
  if ((abierto && cancelado) || CIERRES_SIN_COBRO.has(pago.estado))
    return (
      <>
        <CircleAlert className="area-icono" aria-hidden="true" />
        <h2 id="resultado-pago" tabIndex={-1}>{TEXTOS.pagoNoCompletado}</h2>
        <Concepto pago={pago} />
        <p>{abierto ? textos.noTerminado : textos.cerrado}</p>
        {abierto && <AccionesPagoAbierto pago={pago} onResultado={onAnulado} />}
        <EnlacesFinales principal={abierto ? null : 'membresia'} pedido={pedido} />
      </>
    );
  if (abierto && agotado)
    return (
      <>
        <Clock className="area-icono" aria-hidden="true" />
        <h2 id="resultado-pago" tabIndex={-1}>{TEXTOS.siguePendiente}</h2>
        <Concepto pago={pago} />
        <p>{textos.pendiente}</p>
        <EnlacesFinales principal="pagos" pedido={pedido} />
      </>
    );
  if (abierto)
    return (
      <>
        <LoaderCircle className="area-icono area-resultado-girando" aria-hidden="true" />
        <h2 id="resultado-pago" tabIndex={-1}>{TEXTOS.verificandoPago}</h2>
        <Concepto pago={pago} />
        <p>{TEXTOS.verificandoPagoTexto}</p>
      </>
    );
  // Reembolsos, disputas o un cobro con su anualidad ya revocada: el estado en palabras.
  return (
    <>
      <ReceiptText className="area-icono" aria-hidden="true" />
      <h2 id="resultado-pago" tabIndex={-1}>{TEXTOS.estadoDelPago}</h2>
      <Concepto pago={pago} />
      <p>{`${pago.estado_texto}.`}</p>
      <EnlacesFinales principal="pagos" pedido={pedido} />
    </>
  );
}

/** Marcado del resultado según la vista, sin efectos (se prueba con `renderToStaticMarkup`). */
export function CuerpoResultado({ vista, id, cancelado, onReintentar, onAnulado = () => undefined }: { vista: VistaResultado; id: number | null; cancelado: boolean; onReintentar?: () => void; onAnulado?: AlAnular }) {
  switch (vista.tipo) {
    case 'carga':
      return <Estado tipo="carga" titulo={TEXTOS.consultandoPago} />;
    case 'no_encontrado':
      return (
        <Estado tipo="vacio" titulo={TEXTOS.pagoNoEncontrado} mensaje={TEXTOS.pagoNoEncontradoTexto}>
          <a className="button" href={RUTA_MIS_PAGOS}>
            {TEXTOS.verMisPagos}
          </a>
        </Estado>
      );
    case 'sin_sesion':
      return <Estado tipo="sesion_caducada" destino={id === null ? RUTA_MIS_PAGOS : rutaResultado(id, cancelado)} />;
    case 'denegado':
      return <Estado tipo="denegado" mensaje={vista.mensaje} />;
    case 'error':
      return <Estado tipo="error" mensaje={vista.mensaje} onReintentar={onReintentar} />;
    default:
      return (
        <div className="area-resultado" aria-live="polite">
          <section className="area-formulario area-resultado-pago" aria-labelledby="resultado-pago">
            <ContenidoPago pago={vista.pago} agotado={vista.agotado} cancelado={cancelado} onAnulado={onAnulado} />
          </section>
        </div>
      );
  }
}

/**
 * Consulta el pago al abrir y, mientras siga abierto, tras cada espera. La pestaña oculta
 * detiene el temporizador; al volver se consulta enseguida y se sigue con las esperas que queden.
 */
function useConsultaPago(id: number | null, cancelado: boolean): [VistaResultado, () => void, (pago: PagoResultado) => void] {
  const [vista, setVista] = useState<VistaResultado>(id === null ? { tipo: 'no_encontrado' } : { tipo: 'carga' });
  const [ronda, setRonda] = useState(0);

  useEffect(() => {
    if (id === null) return;
    const esperas = esperasConsulta();
    let vivo = true;
    let enCurso = false;
    let paso = 0;
    let temporizador: number | undefined;
    let ultima: VistaResultado = { tipo: 'carga' };

    const mostrar = (nueva: VistaResultado) => {
      ultima = nueva;
      setVista(nueva);
    };
    const programar = () => {
      if (!vivo || !sigueEsperando(ultima, cancelado)) return;
      if (paso >= esperas.length) {
        if (ultima.tipo === 'pago') mostrar({ ...ultima, agotado: true });
        return;
      }
      if (document.hidden) return; // se reanuda en `alCambiarVisibilidad`
      temporizador = window.setTimeout(() => void consultar(), esperas[paso++] * 1000);
    };
    const consultar = async () => {
      temporizador = undefined;
      enCurso = true;
      const r = await pedirPago(id);
      enCurso = false;
      if (!vivo) return;
      mostrar(siguienteVista(ultima, r));
      programar();
    };
    const alCambiarVisibilidad = () => {
      if (document.hidden) {
        window.clearTimeout(temporizador);
        temporizador = undefined;
      } else if (!enCurso && temporizador === undefined && sigueEsperando(ultima, cancelado)) {
        void consultar();
      }
    };

    void consultar();
    document.addEventListener('visibilitychange', alCambiarVisibilidad);
    return () => {
      vivo = false;
      window.clearTimeout(temporizador);
      document.removeEventListener('visibilitychange', alCambiarVisibilidad);
    };
  }, [id, cancelado, ronda]);

  const reintentar = useCallback(() => {
    setVista({ tipo: 'carga' });
    setRonda((n) => n + 1);
  }, []);
  // US6: el pago tal como lo deja la anulación (cerrado, o confirmado si ya estaba cobrado).
  const reemplazar = useCallback((pago: PagoResultado) => setVista({ tipo: 'pago', pago, agotado: false }), []);
  return [vista, reintentar, reemplazar];
}

export default function ResultadoPago() {
  const [{ id, cancelado }] = useState(() => leerRetorno(typeof window === 'undefined' ? '' : window.location.search));
  const [vista, reintentar, reemplazar] = useConsultaPago(id, cancelado);
  const [anulaciones, setAnulaciones] = useState(0);
  useEffect(() => {
    // El botón «Anularlo» ya no existe: el foco pasa al título del resultado nuevo.
    if (anulaciones && vista.tipo === 'pago') document.getElementById('resultado-pago')?.focus();
  }, [anulaciones, vista]);
  const alAnular = useCallback(
    (pago: PagoResultado | null) => {
      if (pago) reemplazar(pago);
      else reintentar();
      setAnulaciones((n) => n + 1);
    },
    [reemplazar, reintentar],
  );
  return (
    <>
      <CabeceraArea titulo={TEXTOS.resultadoPago} descripcion={TEXTOS.resultadoPagoTexto} miga={TEXTOS.resultadoPago} />
      <CuerpoArea>
        <CuerpoResultado vista={vista} id={id} cancelado={cancelado} onReintentar={reintentar} onAnulado={alAnular} />
      </CuerpoArea>
    </>
  );
}
