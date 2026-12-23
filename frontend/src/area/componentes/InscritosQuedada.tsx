/**
 * Quién va a una quedada (feature 020, US6 y US7; FR-029 a FR-031).
 *
 * Para quien la ve: cuántas personas van y, abreviados, los nombres de quienes aceptan figurar. El
 * servidor no manda los demás. Para quien la organiza: el listado operativo, con las plazas
 * canceladas al final y sin correo ni teléfono.
 */
import { useCallback, useEffect, useState } from 'react';
import { MENSAJE_RED, type Resultado } from '../lib/api';
import { rutaAcceso } from '../lib/destino';
import { fechaHoraPeninsular } from '../lib/formato';
import { conSiguientes, pedirInscritos, pedirParticipantes, rutaQuedada, textoSinNombre, TEXTOS_QUEDADAS as T, type Inscritos, type ParticipanteQuedada, type Participantes } from '../lib/quedadas';
import { TEXTOS } from '../lib/textos';

/** El fallo de una parte de la ficha: el resto se sigue leyendo. */
export function FalloParcial({ id, resultado, onReintentar }: { id: number; resultado: Exclude<Resultado<unknown>, { tipo: 'ok' }>; onReintentar?: () => void }) {
  return (
    <div role="alert">
      <p className="area-error-campo">{resultado.tipo === 'no_disponible' ? TEXTOS.noDisponible : resultado.mensaje || MENSAJE_RED}</p>
      {resultado.tipo === 'sin_sesion' ? (
        <a className="button secondary" href={rutaAcceso(rutaQuedada(id))}>
          {TEXTOS.volverAEntrar}
        </a>
      ) : (
        onReintentar && (
          <button type="button" className="button secondary" onClick={onReintentar}>
            {TEXTOS.reintentar}
          </button>
        )
      )}
    </div>
  );
}

export function ListaNombres({ inscritos: i, onMas, cargando = false }: { inscritos: Inscritos; onMas?: () => void; cargando?: boolean }) {
  if (!i.inscritos) return <p>{T.nadieTodavia}</p>;
  return (
    <>
      {i.nombres.length > 0 && (
        <ul className="area-nombres">
          {i.nombres.map((nombre, n) => (
            // Puede haber dos «Ana G.»: la posición es lo único que las distingue.
            <li key={n}>{nombre}</li>
          ))}
        </ul>
      )}
      {i.nombres.length < i.total && onMas && (
        <button type="button" className="text-link area-ver-mas" onClick={onMas} aria-disabled={cargando || undefined}>
          {T.verMas}
        </button>
      )}
      {i.sin_nombre > 0 && <p>{textoSinNombre(i.sin_nombre, i.nombres.length > 0)}</p>}
      <p className="form-help">{T.consentimiento}</p>
    </>
  );
}

/** Se vuelve a pedir cuando cambia el recuento: la propia plaza sale o se va de la lista. */
export function NombresQuedada({ id, inscritos }: { id: number; inscritos: number }) {
  const [resultado, setResultado] = useState<Resultado<Inscritos> | null>(null);
  const [cargando, setCargando] = useState(false);
  const cargar = useCallback(() => {
    let vigente = true;
    void pedirInscritos(id).then((r) => vigente && setResultado(r));
    return () => {
      vigente = false;
    };
  }, [id]);
  useEffect(cargar, [cargar, inscritos]);

  async function mas() {
    if (cargando || resultado?.tipo !== 'ok') return;
    setCargando(true);
    const r = await pedirInscritos(id, resultado.datos.nombres.length);
    setCargando(false);
    setResultado(r.tipo === 'ok' ? { tipo: 'ok', datos: { ...r.datos, nombres: [...resultado.datos.nombres, ...r.datos.nombres] } } : r);
  }

  return (
    <section className="area-formulario" aria-labelledby="titulo-quien-va">
      <h2 id="titulo-quien-va">{T.quienVa}</h2>
      {resultado === null ? <p role="status">{T.cargandoNombres}</p> : resultado.tipo === 'ok' ? <ListaNombres inscritos={resultado.datos} onMas={mas} cargando={cargando} /> : <FalloParcial id={id} resultado={resultado} onReintentar={cargar} />}
    </section>
  );
}

export function textoParticipante(p: ParticipanteQuedada): string {
  if (p.estado === 'confirmada') return T.confirmada;
  return p.cancelada_en ? `${T.cancelada} el ${fechaHoraPeninsular(p.cancelada_en)}` : T.cancelada;
}

/** Tabla que en el móvil se lee como fichas: los papeles explícitos la conservan (019). */
export function TablaParticipantes({ participantes }: { participantes: ParticipanteQuedada[] }) {
  return (
    <table className="area-tabla area-tabla-participantes" role="table">
      <thead role="rowgroup">
        <tr role="row">
          {[T.nombre, T.estado, T.apuntadaEl].map((c) => (
            <th key={c} scope="col" role="columnheader">
              {c}
            </th>
          ))}
        </tr>
      </thead>
      <tbody role="rowgroup">
        {participantes.map((p) => (
          <tr key={p.id} role="row">
            <th scope="row" role="rowheader">
              {p.nombre}
            </th>
            <td role="cell" data-rotulo={T.estado}>
              {textoParticipante(p)}
            </td>
            <td role="cell" data-rotulo={T.apuntadaEl}>
              {fechaHoraPeninsular(p.inscrita_en)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function textoConfirmadas(n: number): string {
  return n === 1 ? '1 plaza confirmada' : `${n} plazas confirmadas`;
}

export function ListadoOperativo({ id, inscritos }: { id: number; inscritos: number }) {
  const [resultado, setResultado] = useState<Resultado<Participantes> | null>(null);
  const [cargando, setCargando] = useState(false);
  const cargar = useCallback(() => {
    let vigente = true;
    void pedirParticipantes(id).then((r) => vigente && setResultado(r));
    return () => {
      vigente = false;
    };
  }, [id]);
  useEffect(cargar, [cargar, inscritos]);

  async function mas() {
    if (cargando || resultado?.tipo !== 'ok') return;
    setCargando(true);
    const previos = resultado.datos;
    const r = await pedirParticipantes(id, previos.elementos.length);
    const juntos = r.tipo === 'ok' ? conSiguientes(previos, r.datos) : null;
    const siguiente: Resultado<Participantes> = r.tipo !== 'ok' ? r : juntos ? { tipo: 'ok', datos: juntos } : await pedirParticipantes(id);
    setCargando(false);
    setResultado(siguiente);
  }

  if (resultado === null) return <p role="status">{T.cargandoListado}</p>;
  if (resultado.tipo !== 'ok') return <FalloParcial id={id} resultado={resultado} onReintentar={cargar} />;
  const { elementos, confirmadas, total } = resultado.datos;
  if (!total) return <p>{T.sinParticipantes}</p>;
  return (
    <>
      <p>
        <strong>{textoConfirmadas(confirmadas)}</strong>
      </p>
      <TablaParticipantes participantes={elementos} />
      {elementos.length < total && (
        <button type="button" className="button secondary" onClick={mas} disabled={cargando}>
          {T.verMas}
        </button>
      )}
    </>
  );
}
