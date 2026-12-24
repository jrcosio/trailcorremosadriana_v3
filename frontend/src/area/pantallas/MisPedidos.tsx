/**
 * Mis pedidos (feature 022 · US3, US4, US7 y US9; FR-021, FR-022 y FR-038): todos los de la cuenta, del
 * más reciente al más antiguo, también sin cuota vigente, con su progreso y lo que se puede hacer.
 *
 * Un regalo se anula aquí mientras dure el plazo (P39). El de un pago sin terminar se anula con su
 * pago, que cierra antes la página de Stripe. Uno pagado se remite a la organización.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, CircleX, ReceiptText } from 'lucide-react';
import Dialogo from '../componentes/Dialogo';
import Estado from '../componentes/Estado';
import { useModulos } from '../componentes/Modulo';
import AccionesPagoAbierto, { AvisoAnulacion } from '../componentes/PagoAbierto';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import PestanasArticulos from '../componentes/PestanasArticulos';
import ProgresoPedido from '../componentes/ProgresoPedido';
import { falloDeRespuesta } from '../componentes/SolicitudesVinculo';
import type { Resultado } from '../lib/api';
import {
  anularPedido,
  avisoPagoAnulado,
  desplazamientoDeUrl,
  explicaPedido,
  pedirMisPedidos,
  porRecoger,
  POR_PAGINA_PEDIDOS,
  rangoPedidos,
  RUTA_ARTICULOS,
  RUTA_PEDIDOS,
  rutaArticulo,
  TEXTOS_ARTICULOS as T,
  textoPrecio,
  urlMisPedidos,
  type PaginaPedidos,
  type Pedido,
} from '../lib/articulos';
import { fechaPeninsular } from '../lib/formato';
import type { PagoResultado } from '../lib/pagos';
import { TEXTOS } from '../lib/textos';
import { EstadoFallo } from './Pasaporte';

/** Tras anular: el pedido como queda, o `null` si hay que volver a cargar la lista. */
type AlAnular = (pedido: Pedido | null, aviso: string) => void;

type PropsAnular = { pedido: Pedido; onAnulado?: AlAnular; onSinSesion?: () => void; confirmando?: boolean; fallo?: string };

export function AnularRegalo({ pedido: p, onAnulado, onSinSesion, confirmando = false, fallo: falloInicial = '' }: PropsAnular) {
  const [confirmar, setConfirmar] = useState(confirmando);
  const [enviando, setEnviando] = useState(false);
  const [fallo, setFallo] = useState(falloInicial);

  async function anular() {
    if (enviando) return;
    setEnviando(true);
    setFallo('');
    const r = await anularPedido(p.id);
    setEnviando(false);
    if (r.tipo === 'sin_sesion') return onSinSesion?.();
    if (r.tipo === 'ok' || r.tipo === 'conflicto' || r.tipo === 'no_disponible') {
      setConfirmar(false);
      return onAnulado?.(r.tipo === 'ok' ? r.datos : null, r.tipo === 'ok' ? `${p.articulo}: ${T.anulado}` : r.tipo === 'conflicto' ? r.mensaje : '');
    }
    setFallo(falloDeRespuesta(r).mensaje);
  }

  const cerrar = () => {
    if (enviando) return;
    setConfirmar(false);
    setFallo('');
  };
  return (
    <>
      <button type="button" className="button secondary" aria-haspopup="dialog" onClick={() => setConfirmar(true)}>
        <CircleX size={18} aria-hidden="true" /> {T.anularPedido}
      </button>
      <Dialogo abierto={confirmar} titulo={T.confirmarAnular} onCerrar={cerrar}>
        <p>{T.confirmarAnularTexto}</p>
        {fallo && (
          <p className="error-message" role="alert">
            {fallo}
          </p>
        )}
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={cerrar} disabled={enviando}>
            {T.conservar}
          </button>
          <button type="button" className="button" onClick={() => void anular()} disabled={enviando}>
            {enviando ? T.anulando : T.anularPedido}
          </button>
        </div>
      </Dialogo>
    </>
  );
}

function Acciones({ pedido: p, onAnulado, onSinSesion }: Pick<PropsAnular, 'pedido' | 'onAnulado' | 'onSinSesion'>) {
  const { pago } = p;
  // Volver a pagar abre otra página de pago, y eso es pedir: en pausa o cerrado, solo se anula (025).
  const sePide = useModulos().articulos === 'abierto';
  if (p.estado === 'pendiente_pago' && pago) {
    const alAnularPago = (r: PagoResultado | null) => onAnulado?.(r?.pedido ?? null, r ? `${p.articulo}: ${avisoPagoAnulado(r)}` : '');
    return (
      <>
        {sePide && !pago.checkout_url && p.articulo_id !== null && pago.estado === 'pendiente' && (
          <a className="button" href={rutaArticulo(p.articulo_id)}>
            {T.volverAPagar}
          </a>
        )}
        <AccionesPagoAbierto pago={pago} onResultado={alAnularPago} />
      </>
    );
  }
  return (
    <>
      {p.anulable && <AnularRegalo pedido={p} onAnulado={onAnulado} onSinSesion={onSinSesion} />}
      {pago?.url_recibo && (
        // El recibo es una página de Stripe: se abre aparte y sin enviar la dirección de origen.
        <a className="text-link" href={pago.url_recibo} target="_blank" rel="noopener noreferrer" aria-label={`${TEXTOS.verRecibo}: ${p.articulo} (${TEXTOS.otraPestana})`}>
          <ReceiptText size={16} aria-hidden="true" /> {TEXTOS.verRecibo}
        </a>
      )}
      {porRecoger(p) && !p.anulable && (
        <p className="area-pedido-contacto">
          {T.paraAnular}{' '}
          <a className="text-link" href="/contacto">
            {T.escribir}
          </a>
        </p>
      )}
    </>
  );
}

export function TarjetaPedido({ pedido: p, onAnulado, onSinSesion }: Pick<PropsAnular, 'pedido' | 'onAnulado' | 'onSinSesion'>) {
  const explicacion = explicaPedido(p);
  return (
    <li className="area-pedido">
      <div className="area-pedido-cabecera">
        <img src={p.foto} alt="" loading="lazy" />
        <div>
          <h2>{p.articulo}</h2>
          <p>{[p.variante, textoPrecio(p)].filter(Boolean).join(' · ')}</p>
          <p className="area-pedido-numero">
            Pedido n.º {p.id} · <time dateTime={p.creado_en}>{fechaPeninsular(p.creado_en)}</time> · {p.campana}
          </p>
        </div>
        <p className="area-etiqueta-estado">{p.estado_texto}</p>
      </div>
      {explicacion && <p>{explicacion}</p>}
      {p.pasos.length > 0 && <ProgresoPedido pasos={p.pasos} />}
      {porRecoger(p) && (
        <dl>
          <dt>{T.recogida}</dt>
          <dd className="area-texto-libre">{p.recogida}</dd>
          <dt>{T.fechasRecogida}</dt>
          <dd className="area-texto-libre">{p.recogida_fechas}</dd>
        </dl>
      )}
      <details className="area-pedido-condiciones">
        <summary>{T.verCondiciones}</summary>
        <p className="area-texto-libre">{p.condiciones}</p>
      </details>
      <div className="area-pedido-acciones">
        <Acciones pedido={p} onAnulado={onAnulado} onSinSesion={onSinSesion} />
      </div>
    </li>
  );
}

type PropsLista = { pagina: PaginaPedidos; desplazamiento: number; enfocar?: boolean; onPagina?: (desplazamiento: number) => void } & Pick<PropsAnular, 'onAnulado' | 'onSinSesion'>;

export function ListaPedidos({ pagina: { pedidos, total }, desplazamiento, enfocar = false, onPagina, onAnulado, onSinSesion }: PropsLista) {
  const lista = useRef<HTMLUListElement>(null);
  useEffect(() => {
    if (enfocar) lista.current?.focus();
  }, [enfocar, desplazamiento]);
  const haySiguiente = desplazamiento + pedidos.length < total;
  return (
    <>
      <p className="area-rutas-total">{rangoPedidos(total, desplazamiento, pedidos.length)}</p>
      <ul className="area-pedidos" ref={lista} tabIndex={-1} aria-label={T.misPedidos}>
        {pedidos.map((p) => (
          <TarjetaPedido key={p.id} pedido={p} onAnulado={onAnulado} onSinSesion={onSinSesion} />
        ))}
      </ul>
      {(desplazamiento > 0 || haySiguiente) && (
        <nav className="area-paginacion" aria-label={T.paginas}>
          <button type="button" className="button secondary" disabled={desplazamiento <= 0} onClick={() => onPagina?.(Math.max(0, desplazamiento - POR_PAGINA_PEDIDOS))}>
            <ChevronLeft size={16} aria-hidden="true" /> {TEXTOS.masRecientes}
          </button>
          <button type="button" className="button secondary" disabled={!haySiguiente} onClick={() => onPagina?.(desplazamiento + POR_PAGINA_PEDIDOS)}>
            {TEXTOS.masAntiguos} <ChevronRight size={16} aria-hidden="true" />
          </button>
        </nav>
      )}
    </>
  );
}

type PropsCuerpo = Omit<PropsLista, 'pagina'> & { resultado: Resultado<PaginaPedidos> | null; aviso?: string; onReintentar?: () => void };

export function CuerpoMisPedidos({ resultado, aviso = '', onReintentar, ...lista }: PropsCuerpo) {
  const hayCatalogo = useModulos().articulos !== 'cerrado';
  if (resultado?.tipo === 'sin_sesion') return <EstadoFallo resultado={resultado} destino={RUTA_PEDIDOS} />;
  return (
    <>
      <PestanasArticulos actual="pedidos" />
      {/* Fuera de la lista: al recargarla, lo que ha pasado se sigue leyendo. */}
      <AvisoAnulacion aviso={aviso} />
      {resultado === null ? (
        <Estado tipo="carga" titulo={T.cargandoPedidos} />
      ) : resultado.tipo !== 'ok' ? (
        <EstadoFallo resultado={resultado} destino={RUTA_PEDIDOS} onReintentar={onReintentar} />
      ) : resultado.datos.total ? (
        <ListaPedidos pagina={resultado.datos} {...lista} />
      ) : (
        <Estado tipo="vacio" titulo={T.sinPedidos} mensaje={T.sinPedidosTexto}>
          {hayCatalogo && (
            <a className="button" href={RUTA_ARTICULOS}>
              {T.verCatalogo}
            </a>
          )}
        </Estado>
      )}
    </>
  );
}

export default function MisPedidos() {
  const [desplazamiento, setDesplazamiento] = useState(() => desplazamientoDeUrl(typeof window === 'undefined' ? '' : window.location.search));
  const [cambioDePagina, setCambioDePagina] = useState(false);
  const [aviso, setAviso] = useState('');
  const [resultado, setResultado] = useState<Resultado<PaginaPedidos> | null>(null);

  const irA = useCallback((nuevo: number) => {
    setDesplazamiento(nuevo);
    // En la dirección, para volver a la misma página; sin llenar de pasos el botón «atrás».
    window.history.replaceState(window.history.state, '', urlMisPedidos(nuevo));
  }, []);

  const cargar = useCallback(() => {
    setResultado(null);
    let vigente = true;
    void pedirMisPedidos(desplazamiento).then((r) => {
      if (!vigente) return;
      // Una página que ya no existe: la primera.
      if (r.tipo === 'ok' && r.datos.total > 0 && !r.datos.pedidos.length) return irA(0);
      setResultado(r);
    });
    return () => {
      vigente = false;
    };
  }, [desplazamiento, irA]);
  useEffect(cargar, [cargar]);

  const alAnular: AlAnular = (pedido, texto) => {
    setAviso(texto);
    if (!pedido) return void cargar();
    setResultado((r) => (r?.tipo === 'ok' ? { tipo: 'ok', datos: { ...r.datos, pedidos: r.datos.pedidos.map((p) => (p.id === pedido.id ? pedido : p)) } } : r));
  };

  return (
    <>
      <CabeceraArea titulo={T.misPedidos} descripcion={T.misPedidosTexto} miga={T.misPedidos} />
      <CuerpoArea>
        <CuerpoMisPedidos
          resultado={resultado}
          desplazamiento={desplazamiento}
          enfocar={cambioDePagina}
          aviso={aviso}
          onReintentar={cargar}
          onSinSesion={() => setResultado({ tipo: 'sin_sesion', mensaje: '' })}
          onAnulado={alAnular}
          onPagina={(nuevo) => {
            setAviso('');
            setCambioDePagina(true);
            irA(nuevo);
          }}
        />
      </CuerpoArea>
    </>
  );
}
