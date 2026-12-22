/**
 * Mis pagos (feature 015 · US5, research R17, FR-038 y FR-039).
 *
 * Los pagos propios, paginados y del más reciente al más antiguo (`GET /api/area/yo/pagos`), con
 * la fecha, el concepto, el importe, el estado en palabras y «Ver recibo» cuando Stripe ofrece un
 * justificante (se llama «recibo», nunca «factura»). Un pago abierto enlaza a su resultado. Sigue
 * disponible para quien ya no es socio. Sin pagos: «Aún no has hecho ningún pago» y cómo hacerse
 * socio. Resuelve los cinco estados del área con `Estado` (FR-058).
 *
 * Feature 016: marca los cobros de la renovación automática, dice lo devuelto y, si un cobro ha
 * fallado, lleva a Mi membresía (FR-018, FR-027 y FR-040).
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, ReceiptText } from 'lucide-react';
import Estado from '../componentes/Estado';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import { MENSAJE_RED, type Resultado } from '../lib/api';
import { euros, fechaHoraPeninsular } from '../lib/formato';
import { pagos as pedirPagos, POR_PAGINA, RUTA_MIS_PAGOS, rutaResultado, type PaginaPagos, type PagoCorredor } from '../lib/pagos';
import { RUTA_MEMBRESIA, TEXTOS_RENOVACION } from '../lib/renovacion';
import { ESTADOS_PAGO, TEXTOS } from '../lib/textos';

/** «Pagos 21–40 de 45», o «Pago 3 de 3» si en la página solo hay uno. */
export function rangoPagos(total: number, desplazamiento: number, mostrados: number): string {
  if (mostrados === 1) return `Pago ${desplazamiento + 1} de ${total}`;
  return `Pagos ${desplazamiento + 1}–${desplazamiento + mostrados} de ${total}`;
}

/** La fecha que se muestra: la del cobro si lo hubo; si no, la del inicio del pago. */
export function fechaDelPago(pago: PagoCorredor): string {
  return fechaHoraPeninsular(pago.pagado_en ?? pago.creado_en);
}

function FilaPago({ pago }: { pago: PagoCorredor }) {
  const fecha = fechaDelPago(pago);
  const cobroFallido = pago.estado_texto === ESTADOS_PAGO.cobro_fallido;
  return (
    <li className="area-pago-fila">
      <h3>{pago.concepto}</h3>
      {pago.renovacion === 'automatica' && <p className="area-pago-tipo">{TEXTOS_RENOVACION.renovacionAutomatica}</p>}
      <dl>
        <dt>{TEXTOS.fecha}</dt>
        <dd>{fecha}</dd>
        <dt>{TEXTOS.importe}</dt>
        <dd>{euros(pago.importe_centimos)}</dd>
        {pago.reembolsado_centimos > 0 && (
          <>
            <dt>{TEXTOS_RENOVACION.devuelto}</dt>
            <dd>{euros(pago.reembolsado_centimos)}</dd>
          </>
        )}
        <dt>{TEXTOS.estado}</dt>
        <dd>{pago.estado_texto}</dd>
      </dl>
      {(pago.url_recibo || pago.abierto || cobroFallido) && (
        <div className="area-enlaces">
          {pago.url_recibo && (
            // El recibo es una página de Stripe: se abre aparte y sin enviar la dirección de origen.
            <a className="text-link" href={pago.url_recibo} target="_blank" rel="noopener noreferrer" aria-label={`${TEXTOS.verRecibo}: ${pago.concepto}, ${fecha} (${TEXTOS.otraPestana})`}>
              <ReceiptText size={16} aria-hidden="true" />
              {TEXTOS.verRecibo}
            </a>
          )}
          {pago.abierto && (
            <a className="text-link" href={rutaResultado(pago.id)}>
              {TEXTOS.consultarEstado}
            </a>
          )}
          {cobroFallido && (
            <a className="text-link" href={RUTA_MEMBRESIA}>
              {TEXTOS_RENOVACION.verRenovacion}
            </a>
          )}
        </div>
      )}
    </li>
  );
}

/** La página de pagos con su rango y los botones de página anterior y siguiente. */
export function ListaPagos({ pagina, desplazamiento, enfocar = false, onCambiar }: { pagina: PaginaPagos; desplazamiento: number; enfocar?: boolean; onCambiar?: (desplazamiento: number) => void }) {
  const titulo = useRef<HTMLHeadingElement>(null);
  const mostrados = pagina.pagos.length;
  const hayAnterior = desplazamiento > 0;
  const haySiguiente = desplazamiento + mostrados < pagina.total;
  // Tras cambiar de página, el foco va al título de la lista nueva (no se queda en un botón
  // que ha desaparecido mientras cargaba).
  useEffect(() => {
    if (enfocar) titulo.current?.focus();
  }, [enfocar]);
  const cambiar = (nuevo: number) => onCambiar?.(nuevo);
  return (
    <section className="area-formulario area-mis-pagos" aria-labelledby="historial-pagos">
      <h2 id="historial-pagos" ref={titulo} tabIndex={-1}>
        {TEXTOS.historialPagos}
      </h2>
      <p className="area-mis-pagos-rango" aria-live="polite">
        {rangoPagos(pagina.total, desplazamiento, mostrados)}
      </p>
      <ul className="area-pagos-lista">
        {pagina.pagos.map((p) => (
          <FilaPago key={p.id} pago={p} />
        ))}
      </ul>
      {(hayAnterior || haySiguiente) && (
        <nav className="area-paginacion" aria-label={TEXTOS.paginasPagos}>
          <button type="button" className="button secondary" disabled={!hayAnterior} onClick={() => cambiar(Math.max(0, desplazamiento - POR_PAGINA))}>
            <ChevronLeft size={16} aria-hidden="true" /> {TEXTOS.masRecientes}
          </button>
          <button type="button" className="button secondary" disabled={!haySiguiente} onClick={() => cambiar(desplazamiento + POR_PAGINA)}>
            {TEXTOS.masAntiguos} <ChevronRight size={16} aria-hidden="true" />
          </button>
        </nav>
      )}
    </section>
  );
}

/** Los cinco estados del área (FR-058), la lista vacía o la página de pagos. */
export function CuerpoMisPagos({ resultado, desplazamiento, enfocar, onCambiar, onReintentar }: { resultado: Resultado<PaginaPagos> | null; desplazamiento: number; enfocar?: boolean; onCambiar?: (desplazamiento: number) => void; onReintentar?: () => void }) {
  if (resultado === null) return <Estado tipo="carga" titulo={TEXTOS.cargandoPagos} />;
  switch (resultado.tipo) {
    case 'ok':
      if (resultado.datos.total === 0)
        return (
          <Estado tipo="vacio" titulo={TEXTOS.sinPagos} mensaje={TEXTOS.sinPagosTexto}>
            <a className="button" href={RUTA_MEMBRESIA}>
              {TEXTOS.irAMiMembresiaEnlace}
            </a>
          </Estado>
        );
      return <ListaPagos pagina={resultado.datos} desplazamiento={desplazamiento} enfocar={enfocar} onCambiar={onCambiar} />;
    case 'sin_sesion':
      return <Estado tipo="sesion_caducada" destino={RUTA_MIS_PAGOS} />;
    case 'denegado':
      return <Estado tipo="denegado" mensaje={resultado.mensaje} />;
    case 'no_disponible':
      return <Estado tipo="vacio" titulo={TEXTOS.noDisponible} />;
    default:
      return <Estado tipo="error" mensaje={'mensaje' in resultado ? resultado.mensaje : MENSAJE_RED} onReintentar={onReintentar} />;
  }
}

export default function MisPagos() {
  const [desplazamiento, setDesplazamiento] = useState(0);
  const [cambioDePagina, setCambioDePagina] = useState(false);
  const [resultado, setResultado] = useState<Resultado<PaginaPagos> | null>(null);
  const cambiarPagina = (nuevo: number) => {
    setCambioDePagina(true);
    setDesplazamiento(nuevo);
  };

  const cargar = useCallback(() => {
    setResultado(null);
    let vigente = true;
    void pedirPagos(desplazamiento).then((r) => vigente && setResultado(r));
    return () => {
      vigente = false;
    };
  }, [desplazamiento]);
  useEffect(cargar, [cargar]);

  return (
    <>
      <CabeceraArea titulo={TEXTOS.misPagos} descripcion={TEXTOS.misPagosTexto} miga={TEXTOS.misPagos} />
      <CuerpoArea>
        <CuerpoMisPagos resultado={resultado} desplazamiento={desplazamiento} enfocar={cambioDePagina} onCambiar={cambiarPagina} onReintentar={cargar} />
      </CuerpoArea>
    </>
  );
}
