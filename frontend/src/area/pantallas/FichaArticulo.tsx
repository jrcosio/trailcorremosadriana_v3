/**
 * Ficha de un artículo exclusivo (feature 022 · US2 a US5; FR-009 a FR-016): qué es, hasta cuándo se
 * pide, dónde se recoge y sus condiciones; y pedirlo, gratis o pagando en Stripe.
 *
 * Nada de aquí confirma una compra: al pulsar «Reservar y pagar» se va a la página de Stripe y es el
 * servidor quien la confirma con el cobro verificado. Si el artículo o sus condiciones han cambiado
 * desde que se leyeron, se vuelve a cargar y hay que aceptarlas otra vez (FR-011).
 */
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { CircleCheck, CreditCard, Gift } from 'lucide-react';
import { Casilla, Selector } from '../componentes/Campo';
import { Datos } from '../componentes/Datos';
import Estado from '../componentes/Estado';
import { useEnPausa } from '../componentes/Modulo';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import { falloDeRespuesta } from '../componentes/SolicitudesVinculo';
import type { Resultado } from '../lib/api';
import { pedirArticulo, RUTA_ARTICULOS, RUTA_PEDIDOS, rutaArticulo, solicitar, TEXTOS_ARTICULOS as T, textoPrecio, validarPedido, type Articulo, type ErroresPedido } from '../lib/articulos';
import { esPaginaDePago } from '../lib/pagos';
import { fechaLarga } from '../lib/quedadas';
import { esDeModulo } from '../lib/textosModulos';
import { ArticulosSoloSocios } from './Articulos';
import { EstadoFallo } from './Pasaporte';

function NoSePuedePedir() {
  return (
    <Estado tipo="vacio" titulo={T.noExiste} mensaje={T.noExisteTexto}>
      <div className="area-enlaces area-centrado">
        <a className="button" href={RUTA_ARTICULOS}>
          {T.verCatalogo}
        </a>
        <a className="button secondary" href={RUTA_PEDIDOS}>
          {T.verMisPedidos}
        </a>
      </div>
    </Estado>
  );
}

function ElArticulo({ articulo: a }: { articulo: Articulo }) {
  return (
    <section className="area-formulario area-articulo-ficha" aria-labelledby="titulo-articulo">
      <img src={a.foto} alt="" />
      <h2 id="titulo-articulo">{textoPrecio(a)}</h2>
      {a.descripcion && <p className="area-texto-libre">{a.descripcion}</p>}
      <Datos
        filas={[
          [T.campana, a.campana.titulo],
          [T.plazo, fechaLarga(a.campana.fin)],
          [T.recogida, <span className="area-texto-libre">{a.campana.recogida}</span>],
          [T.fechasRecogida, <span className="area-texto-libre">{a.campana.recogida_fechas}</span>],
        ]}
      />
      <h3>{T.condiciones}</h3>
      <p className="area-texto-libre">{a.campana.condiciones}</p>
    </section>
  );
}

/** El pedido que ya tengo: no se ofrece otro (US2.3, US5). */
function TuPedido({ pedido: p }: { pedido: NonNullable<Articulo['pedido']> }) {
  return (
    <section className="area-formulario" aria-labelledby="titulo-pedido">
      <h2 id="titulo-pedido">{T.tuPedido}</h2>
      <p>
        {T.yaPedido} {T.unaUnidad}
      </p>
      <p>
        <span className="area-etiqueta-estado area-etiqueta-propia">{p.estado_texto}</span>
      </p>
      {p.variante && (
        <p>
          <strong>{T.variante}:</strong> {p.variante}
        </p>
      )}
      <a className="button" href={RUTA_PEDIDOS}>
        {T.verMisPedidos}
      </a>
    </section>
  );
}

/** Un regalo recién pedido: ya está reservado. */
export function PedidoReservado() {
  const titulo = useRef<HTMLHeadingElement>(null);
  // El botón pulsado ya no existe: el foco va a lo que ha pasado, que así se lee.
  useEffect(() => titulo.current?.focus(), []);
  return (
    <section className="area-formulario" aria-labelledby="titulo-hecho">
      <CircleCheck className="area-icono area-resultado-icono-ok" aria-hidden="true" />
      <h2 id="titulo-hecho" ref={titulo} tabIndex={-1}>
        {T.reservado}
      </h2>
      <p>{T.reservadoTexto}</p>
      <a className="button" href={RUTA_PEDIDOS}>
        {T.verMisPedidos}
      </a>
    </section>
  );
}

type PropsPedir = {
  articulo: Articulo;
  onReservado?: () => void;
  /** Lo que se leyó ya no vale: se vuelve a cargar con el motivo a la vista. */
  onRecargar?: (motivo: string) => void;
  onDenegado?: (r: Exclude<Resultado<unknown>, { tipo: 'ok' }>) => void;
  errores?: ErroresPedido;
  fallo?: string;
};

export function Pedirlo({ articulo: a, onReservado, onRecargar, onDenegado, errores: erroresIniciales = {}, fallo: falloInicial = '' }: PropsPedir) {
  const [variante, setVariante] = useState(a.pedido?.variante ?? '');
  const [acepta, setAcepta] = useState(false);
  const [errores, setErrores] = useState(erroresIniciales);
  const [fallo, setFallo] = useState(falloInicial);
  const [enviando, setEnviando] = useState(false);
  const gratis = a.modalidad === 'gratis';

  if (!gratis && !a.pagos_disponibles)
    return (
      <section className="area-formulario area-articulo-pedir" aria-labelledby="titulo-pedir">
        <h2 id="titulo-pedir">{T.sinPagos}</h2>
        <p>{T.sinPagosTexto}</p>
        <a className="text-link" href="/contacto">
          {T.escribir}
        </a>
      </section>
    );

  async function alEnviar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    const faltan = validarPedido(a, variante, acepta);
    setErrores(faltan);
    setFallo('');
    if (faltan.variante || faltan.acepta) {
      document.getElementById(faltan.variante ? 'pedido-variante' : 'pedido-acepta')?.focus();
      return;
    }
    setEnviando(true);
    const r = await solicitar(a, variante);
    if (r.tipo === 'ok') {
      const { checkout_url: pagina } = r.datos;
      if (!pagina) {
        // Un regalo queda reservado. Una compra sin página de pago es que ya se cobró.
        if (gratis) onReservado?.();
        else window.location.assign(RUTA_PEDIDOS);
        return;
      }
      if (esPaginaDePago(pagina)) return window.location.assign(pagina);
      setFallo(T.paginaNoValida);
    } else if (r.tipo === 'conflicto') return onRecargar?.(r.mensaje);
    // En pausa desde que se abrió la página: lo elegido sigue aquí (025).
    else if (r.tipo === 'denegado' && esDeModulo(r.mensaje)) setFallo(r.mensaje);
    else if (r.tipo === 'sin_sesion' || r.tipo === 'denegado' || r.tipo === 'no_disponible') return onDenegado?.(r);
    else setFallo(falloDeRespuesta(r).mensaje);
    setEnviando(false);
  }

  return (
    <section className="area-formulario area-articulo-pedir" aria-labelledby="titulo-pedir">
      <h2 id="titulo-pedir">{T.pedirlo}</h2>
      <p>
        <strong className="area-articulo-precio">{textoPrecio(a)}</strong> · {T.unaUnidad}
      </p>
      {a.pedido && <p>{T.sinAbrir}</p>}
      <form onSubmit={alEnviar} noValidate aria-busy={enviando || undefined}>
        {a.variantes.length > 0 && (
          // Con el pedido ya empezado se repite el mismo: otra variante exige anularlo antes (FR-013).
          <Selector id="pedido-variante" etiqueta={T.variante} required disabled={Boolean(a.pedido)} value={variante} error={errores.variante} onChange={(e) => setVariante(e.target.value)}>
            <option value="">{T.eligeVariante}</option>
            {a.variantes.map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </Selector>
        )}
        <Casilla id="pedido-acepta" etiqueta={T.acepto} required checked={acepta} error={errores.acepta} onChange={(e) => setAcepta(e.target.checked)} />
        <ErrorFormulario mensaje={fallo} />
        <button type="submit" className="button" disabled={enviando}>
          {gratis ? <Gift size={18} aria-hidden="true" /> : <CreditCard size={18} aria-hidden="true" />}
          {enviando ? (gratis ? T.solicitando : T.abriendoPago) : gratis ? T.solicitarGratis : T.reservarYPagar}
        </button>
      </form>
      {!gratis && <p className="form-help">{T.comoSePaga}</p>}
      {a.pedido && (
        <p>
          <a className="text-link" href={RUTA_PEDIDOS}>
            {T.verMisPedidos}
          </a>
        </p>
      )}
    </section>
  );
}

type PropsCuerpo = { resultado: Resultado<Articulo> | null; id: string; motivo?: string; reservado?: boolean; onReintentar?: () => void } & Pick<PropsPedir, 'onReservado' | 'onRecargar' | 'onDenegado'>;

export function CuerpoArticulo({ resultado, id, motivo = '', reservado = false, onReintentar, ...alPedir }: PropsCuerpo) {
  const aviso = useRef<HTMLDivElement>(null);
  const listo = resultado?.tipo === 'ok';
  const enPausa = useEnPausa('articulos');
  useEffect(() => {
    if (motivo && listo) aviso.current?.focus();
  }, [motivo, listo]);
  if (resultado === null) return <Estado tipo="carga" titulo={T.cargandoFicha} />;
  if (resultado.tipo === 'denegado') return <ArticulosSoloSocios motivo={resultado.mensaje} />;
  if (resultado.tipo === 'no_disponible') return <NoSePuedePedir />;
  if (resultado.tipo !== 'ok') return <EstadoFallo resultado={resultado} destino={rutaArticulo(id)} onReintentar={onReintentar} />;
  const a = resultado.datos;
  return (
    <div className="area-quedada">
      {motivo && (
        <div ref={aviso} tabIndex={-1} className="area-quedada-ancha area-articulo-motivo">
          <ErrorFormulario mensaje={motivo} />
        </div>
      )}
      <ElArticulo articulo={a} />
      {reservado ? <PedidoReservado /> : a.pedido && (enPausa || !a.pedido.por_abrir) ? <TuPedido pedido={a.pedido} /> : enPausa ? null : <Pedirlo key={`${a.version}-${a.campana.condiciones_version}`} articulo={a} {...alPedir} />}
      <p className="area-quedada-ancha">
        <a className="text-link" href={RUTA_ARTICULOS}>
          {T.verCatalogo}
        </a>
      </p>
    </div>
  );
}

export default function FichaArticulo({ id }: { id: string }) {
  const [resultado, setResultado] = useState<Resultado<Articulo> | null>(null);
  const [motivo, setMotivo] = useState('');
  const [reservado, setReservado] = useState(false);
  const cargar = useCallback(
    (porQue = '') => {
      setResultado(null);
      setMotivo(porQue);
      let vigente = true;
      void pedirArticulo(id).then((r) => vigente && setResultado(r));
      return () => {
        vigente = false;
      };
    },
    [id],
  );
  useEffect(() => cargar(), [cargar]);
  // Al volver de Stripe con «Atrás», el navegador puede enseñar la página tal como se dejó, con el
  // botón ocupado y sin el pedido que ya se ha empezado.
  useEffect(() => {
    const alVolver = (e: PageTransitionEvent) => {
      if (e.persisted) cargar();
    };
    window.addEventListener('pageshow', alVolver);
    return () => window.removeEventListener('pageshow', alVolver);
  }, [cargar]);
  return (
    <>
      <CabeceraArea titulo={resultado?.tipo === 'ok' ? resultado.datos.nombre : T.articulo} miga={T.articulos} />
      <CuerpoArea>
        <CuerpoArticulo resultado={resultado} id={id} motivo={motivo} reservado={reservado} onReintentar={() => cargar()} onReservado={() => setReservado(true)} onRecargar={cargar} onDenegado={setResultado} />
      </CuerpoArea>
    </>
  );
}
