/**
 * Agenda de quedadas (feature 020, US3; FR-006 y FR-010). Próximas, la más cercana primero, y
 * pasadas (`?ver=pasadas`), la más reciente primero. Las canceladas siguen en su lista, marcadas.
 *
 * El servidor manda solo las que esta persona puede ver. Resuelve los cinco estados del área.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { CalendarPlus, ChevronLeft, ChevronRight, Info } from 'lucide-react';
import Estado from '../componentes/Estado';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import type { Resultado } from '../lib/api';
import { textoDesnivel, textoKm } from '../lib/pasaporte';
import { DIFICULTADES, fechaCorta, pedirAgenda, POR_PAGINA_QUEDADAS, RUTA_NUEVA, RUTA_PASADAS, RUTA_QUEDADAS, rutaQuedada, SITUACIONES_QUEDADA, textoPlazas, TEXTOS_QUEDADAS as T, type Agenda, type QuedadaAgenda } from '../lib/quedadas';
import { RUTA_MEMBRESIA } from '../lib/renovacion';
import { TEXTOS } from '../lib/textos';
import { EstadoFallo } from './Pasaporte';

function FilaQuedada({ quedada: q }: { quedada: QuedadaAgenda }) {
  const terminada = q.situacion === 'cancelada' || q.situacion === 'realizada';
  return (
    <li className={`area-salida${q.situacion === 'cancelada' ? ' area-salida-cancelada' : ''}`}>
      <p className="area-salida-fecha">
        <time dateTime={q.inicio}>{fechaCorta(q.inicio)}</time>
      </p>
      <h2>
        <a href={rutaQuedada(q.id)}>{q.titulo}</a>
      </h2>
      <p>{q.punto_encuentro}</p>
      <p>
        {textoKm(q.distancia_km)} · {textoDesnivel(q.desnivel_m)} de desnivel · Dificultad {DIFICULTADES[q.dificultad].toLowerCase()}
      </p>
      <p>{textoPlazas(q)}</p>
      <ul className="area-salida-marcas">
        <li className="area-etiqueta-estado">{SITUACIONES_QUEDADA[q.situacion]}</li>
        {q.apuntado && <li className="area-etiqueta-estado area-etiqueta-propia">{terminada ? T.teApuntaste : T.teHasApuntado}</li>}
        {q.organizo && <li className="area-etiqueta-estado">{T.laOrganizas}</li>}
      </ul>
    </li>
  );
}

function Pestanas({ pasadas }: { pasadas: boolean }) {
  return (
    <nav className="area-pestanas" aria-label={T.verQuedadas}>
      <a href={RUTA_QUEDADAS} aria-current={pasadas ? undefined : 'page'}>
        {T.proximas}
      </a>
      <a href={RUTA_PASADAS} aria-current={pasadas ? 'page' : undefined}>
        {T.pasadas}
      </a>
    </nav>
  );
}

type PropsCuerpo = { resultado: Resultado<Agenda> | null; pasadas: boolean; enfocar?: boolean; onCambiar?: (desplazamiento: number) => void; onReintentar?: () => void };

export function CuerpoAgenda({ resultado, pasadas, enfocar = false, onCambiar, onReintentar }: PropsCuerpo) {
  const lista = useRef<HTMLUListElement>(null);
  useEffect(() => {
    if (enfocar) lista.current?.focus();
  }, [enfocar, resultado]);
  if (resultado === null) return <Estado tipo="carga" titulo={T.cargando} />;
  if (resultado.tipo !== 'ok') return <EstadoFallo resultado={resultado} destino={RUTA_QUEDADAS} onReintentar={onReintentar} />;
  const { elementos, total, desplazamiento, socio, organizador } = resultado.datos;
  const haySiguiente = desplazamiento + elementos.length < total;
  return (
    <>
      {!socio && (
        <p className="info-bar area-aviso">
          <Info size={18} aria-hidden="true" />
          <span>
            {T.soloAbiertas}{' '}
            <a className="text-link" href={RUTA_MEMBRESIA}>
              {TEXTOS.irAMiMembresiaEnlace}
            </a>
          </span>
        </p>
      )}
      <div className="area-agenda-cabecera">
        <Pestanas pasadas={pasadas} />
        {organizador && (
          <a className="button" href={RUTA_NUEVA}>
            <CalendarPlus size={18} aria-hidden="true" /> {T.organizar}
          </a>
        )}
      </div>
      {elementos.length ? (
        <ul className="area-agenda" ref={lista} tabIndex={-1} aria-label={pasadas ? T.pasadas : T.proximas}>
          {elementos.map((q) => (
            <FilaQuedada key={q.id} quedada={q} />
          ))}
        </ul>
      ) : (
        <Estado tipo="vacio" titulo={pasadas ? T.sinPasadas : T.sinProximas} mensaje={pasadas ? T.sinPasadasTexto : T.sinProximasTexto} />
      )}
      {(desplazamiento > 0 || haySiguiente) && (
        <nav className="area-paginacion" aria-label={T.paginas}>
          <button type="button" className="button secondary" disabled={desplazamiento <= 0} onClick={() => onCambiar?.(Math.max(0, desplazamiento - POR_PAGINA_QUEDADAS))}>
            <ChevronLeft size={16} aria-hidden="true" /> {T.anteriores}
          </button>
          <button type="button" className="button secondary" disabled={!haySiguiente} onClick={() => onCambiar?.(desplazamiento + POR_PAGINA_QUEDADAS)}>
            {T.siguientes} <ChevronRight size={16} aria-hidden="true" />
          </button>
        </nav>
      )}
    </>
  );
}

export default function Quedadas() {
  const [pasadas] = useState(() => typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('ver') === 'pasadas');
  const [desplazamiento, setDesplazamiento] = useState(0);
  const [cambioDePagina, setCambioDePagina] = useState(false);
  const [resultado, setResultado] = useState<Resultado<Agenda> | null>(null);
  const cargar = useCallback(() => {
    setResultado(null);
    let vigente = true;
    void pedirAgenda(pasadas, desplazamiento).then((r) => vigente && setResultado(r));
    return () => {
      vigente = false;
    };
  }, [pasadas, desplazamiento]);
  useEffect(cargar, [cargar]);
  return (
    <>
      <CabeceraArea titulo={T.quedadas} descripcion={T.descripcion} miga={T.quedadas} />
      <CuerpoArea>
        <CuerpoAgenda
          resultado={resultado}
          pasadas={pasadas}
          enfocar={cambioDePagina}
          onReintentar={cargar}
          onCambiar={(nuevo) => {
            setCambioDePagina(true);
            setDesplazamiento(nuevo);
          }}
        />
      </CuerpoArea>
    </>
  );
}
