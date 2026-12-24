/**
 * Catálogo de artículos exclusivos (feature 022 · US2; FR-007 y FR-008): lo que se puede pedir ahora,
 * por campaña, con su precio y mi pedido si ya lo hice. El servidor solo manda lo que se ofrece y, a
 * quien no es socio, nada: ni siquiera si hay algo. Resuelve los cinco estados del área.
 */
import { useCallback, useEffect, useState } from 'react';
import Estado from '../componentes/Estado';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import PestanasArticulos from '../componentes/PestanasArticulos';
import type { Resultado } from '../lib/api';
import { pedirCatalogo, RUTA_ARTICULOS, RUTA_PEDIDOS, rutaArticulo, TEXTOS_ARTICULOS as T, textoMiPedido, textoPlazo, textoPrecio, type ArticuloFila, type CampanaCatalogo, type Catalogo } from '../lib/articulos';
import { RUTA_MEMBRESIA } from '../lib/renovacion';
import { TEXTOS } from '../lib/textos';
import { esDeModulo } from '../lib/textosModulos';
import { EstadoFallo } from './Pasaporte';

/** Sin cuota: por qué no se ven y dónde está lo que ya pidió (US2.5, US9). */
export function ArticulosSoloSocios({ motivo }: { motivo?: string }) {
  // Se ha cerrado con la página abierta: no es por la cuota (025).
  if (esDeModulo(motivo))
    return (
      <Estado tipo="vacio" titulo={TEXTOS.disponibleProximamente} mensaje={motivo}>
        <a className="button" href={RUTA_PEDIDOS}>
          {T.verMisPedidos}
        </a>
      </Estado>
    );
  return (
    <Estado tipo="denegado" titulo={T.soloSocios} mensaje={T.soloSociosTexto}>
      <div className="area-enlaces area-centrado">
        <a className="button" href={RUTA_MEMBRESIA}>
          {TEXTOS.irAMiMembresiaEnlace}
        </a>
        <a className="button secondary" href={RUTA_PEDIDOS}>
          {T.verMisPedidos}
        </a>
      </div>
    </Estado>
  );
}

function TarjetaArticulo({ articulo: a }: { articulo: ArticuloFila }) {
  return (
    <li className="area-salida area-articulo">
      {/* El nombre va debajo: la foto es decorativa. */}
      <img src={a.foto} alt="" loading="lazy" />
      <h3>
        <a href={rutaArticulo(a.id)}>{a.nombre}</a>
      </h3>
      <p className="area-articulo-precio">{textoPrecio(a)}</p>
      {a.pedido && (
        <p className="area-articulo-pedido">
          <span className="area-etiqueta-estado area-etiqueta-propia">{textoMiPedido(a.pedido)}</span>
        </p>
      )}
    </li>
  );
}

function Campana({ campana: c }: { campana: CampanaCatalogo }) {
  const id = `campana-${c.id}`;
  return (
    <section className="area-campana" aria-labelledby={id}>
      <h2 id={id}>{c.titulo}</h2>
      <p className="area-campana-plazo">{textoPlazo(c.fin)}</p>
      {c.descripcion && <p className="area-texto-libre area-intro">{c.descripcion}</p>}
      <ul className="area-agenda area-articulos">
        {c.articulos.map((a) => (
          <TarjetaArticulo key={a.id} articulo={a} />
        ))}
      </ul>
    </section>
  );
}

export function CuerpoCatalogo({ resultado, onReintentar }: { resultado: Resultado<Catalogo> | null; onReintentar?: () => void }) {
  if (resultado === null) return <Estado tipo="carga" titulo={T.cargando} />;
  if (resultado.tipo === 'denegado') return <ArticulosSoloSocios motivo={resultado.mensaje} />;
  if (resultado.tipo !== 'ok') return <EstadoFallo resultado={resultado} destino={RUTA_ARTICULOS} onReintentar={onReintentar} />;
  const { campanas } = resultado.datos;
  return (
    <>
      <PestanasArticulos actual="catalogo" />
      {campanas.length ? campanas.map((c) => <Campana key={c.id} campana={c} />) : <Estado tipo="vacio" titulo={T.sinArticulos} mensaje={T.sinArticulosTexto} />}
    </>
  );
}

export default function Articulos() {
  const [resultado, setResultado] = useState<Resultado<Catalogo> | null>(null);
  const cargar = useCallback(() => {
    setResultado(null);
    let vigente = true;
    void pedirCatalogo().then((r) => vigente && setResultado(r));
    return () => {
      vigente = false;
    };
  }, []);
  useEffect(cargar, [cargar]);
  return (
    <>
      <CabeceraArea titulo={T.articulos} descripcion={T.descripcion} miga={T.articulos} />
      <CuerpoArea>
        <CuerpoCatalogo resultado={resultado} onReintentar={cargar} />
      </CuerpoArea>
    </>
  );
}
