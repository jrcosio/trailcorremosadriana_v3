/**
 * Ficha de una vinculación en el panel (feature 019 · US2, US3 y US7; FR-015 a FR-022, FR-037 y
 * FR-038): quién lo pide, qué cuenta y la fila oficial, que nunca viene elegida. Aprobar y confirmar
 * piden la fila y la casilla de evidencia; aclarar, rechazar y retirar, un texto que leerá el
 * solicitante. Se envía la versión leída: si algo ha cambiado, la API responde 409 y no se toca nada.
 */
import { useEffect, useState, type FormEvent } from 'react';
import { CheckCheck, ChevronLeft, LoaderCircle, MessageCircleQuestion, Search, Unlink, X } from 'lucide-react';
import { AreaTexto, Casilla } from '@/area/componentes/Campo';
import Dialogo from '@/area/componentes/Dialogo';
import { consulta, enviarPanel, type Resultado } from './lib/api';
import { claseEstado, ESTADOS_CUENTA, fechaHora } from './lib/formato';
import {
  API_VINCULOS,
  API_VINCULOS_RESULTADO,
  BUSQUEDA_MAX,
  claseSituacion,
  contrastar,
  DECISIONES,
  errorTexto,
  FALTA_EVIDENCIA,
  FALTA_FILA,
  LO_LEERA,
  motivoSinClasificacion,
  NO_BASTA,
  NOTA_MAX,
  resumenContraste,
  resumenFila,
  RUTA_VINCULACIONES,
  rutaVinculo,
  SITUACIONES,
  SOLO_ADMINISTRACION,
  TEXTO_MAX,
  type ConTexto,
  type Copia,
  type FilaOficial,
  type VinculoFicha,
} from './lib/vinculaciones';
import { AvisoGuardar, avisoSinGuardar, Cargando, ErrorCarga, useDatosPanel, type AvisoGuardado } from './comun';

const ESPERA_BUSQUEDA = 300;

/** Todo 409 deja la ficha anticuada: se ofrece recargarla, con el motivo que da el servidor. */
export function avisoDecision(r: Exclude<Resultado<unknown>, { tipo: 'ok' }>): AvisoGuardado {
  const aviso = avisoSinGuardar(r);
  return r.tipo === 'conflicto' ? { ...aviso, tipo: 'conflicto' } : aviso;
}

export function Solicitante({ e }: { e: VinculoFicha }) {
  const { cuenta: c } = e;
  return (
    <section className="admin-card" aria-labelledby="vinculo-quien">
      <div className="admin-card-head">
        <h3 id="vinculo-quien">Quién lo pide</h3>
        {c.estado !== 'activa' && <span className={`status-pill ${claseEstado(c.estado)}`}>{ESTADOS_CUENTA[c.estado]}</span>}
      </div>
      <dl className="area-admin-datos">
        <div>
          <dt>Nombre</dt>
          <dd>
            <a href={`/admin/area-penasagra/cuentas/${c.id}`}>{`${c.nombre} ${c.apellidos}`.trim()}</a>
          </dd>
        </div>
        <div>
          <dt>Correo</dt>
          <dd>{c.correo}</dd>
        </div>
        <div>
          <dt>Teléfono</dt>
          <dd>{c.telefono || 'Sin indicar'}</dd>
        </div>
        <div>
          <dt>Prueba y dorsal que indica</dt>
          <dd>
            {e.prueba} · {e.anio} · Dorsal {e.dorsal}
          </dd>
        </div>
        <div>
          <dt>Información para la revisión</dt>
          <dd className="area-texto-libre">{e.comentario || 'No ha escrito nada.'}</dd>
        </div>
      </dl>
      {e.aclaraciones.map((a) => (
        <div className="area-conversacion" key={a.pedida_en}>
          <p>
            <strong>Pregunta{a.pedida_por ? ` de ${a.pedida_por}` : ''}</strong> · {fechaHora(a.pedida_en)}
          </p>
          <p className="area-texto-libre">{a.pregunta}</p>
          {a.respuesta === null ? (
            <p>Sin respuesta todavía.</p>
          ) : (
            <>
              <p>
                <strong>Respuesta</strong> · {fechaHora(a.respondida_en)}
              </p>
              <p className="area-texto-libre">{a.respuesta}</p>
            </>
          )}
        </div>
      ))}
    </section>
  );
}

/** Otras personas que piden, o ya tienen, el mismo dorsal (US3, FR-015). */
export function OtrasSolicitudes({ e }: { e: VinculoFicha }) {
  if (!e.otras.length) return null;
  return (
    <div className="area-admin-otras">
      <h4>También piden este dorsal</h4>
      <ul>
        {e.otras.map((o) => (
          <li key={o.id}>
            <a href={rutaVinculo(o.id)}>{o.cuenta}</a> · {SITUACIONES[o.situacion]}
          </li>
        ))}
      </ul>
    </div>
  );
}

type PropsFilas = { titulo: string; filas: FilaOficial[]; propia: number; elegida: number | null; onElegir?: (f: FilaOficial) => void };

/** Filas para elegir una. La que ya es de una cuenta se ve, pero no se puede elegir (FR-020). */
export function Filas({ titulo, filas, propia, elegida, onElegir }: PropsFilas) {
  return (
    <fieldset className="area-admin-filas">
      <legend>{titulo}</legend>
      {filas.map((f) => (
        <div key={f.id}>
          <label>
            <input type="radio" name="vinculo-fila" checked={elegida === f.id} disabled={Boolean(f.vinculada)} onChange={() => onElegir?.(f)} />
            <span>
              <strong>{f.nombre || 'Sin nombre'}</strong>
              <small>{resumenFila(f)}</small>
            </span>
          </label>
          {f.vinculada && f.vinculada.solicitud_id !== propia && (
            <p>
              Ya está vinculada a {f.vinculada.cuenta ?? 'otra cuenta'}. <a href={rutaVinculo(f.vinculada.solicitud_id)}>Ver su vinculación</a>
            </p>
          )}
        </div>
      ))}
    </fieldset>
  );
}

/** `vez` cambia al recargar la ficha: las filas encontradas se vuelven a pedir, porque al importar otra vez la
    clasificación son otras. */
type PropsBuscar = { e: VinculoFicha; elegida: number | null; vez: number; onElegir: (f: FilaOficial) => void; onSinSesion: () => void };

function Encontradas({ q, e, elegida, onElegir, onSinSesion }: PropsBuscar & { q: string }) {
  const { estado, cargar } = useDatosPanel<{ filas: FilaOficial[]; total: number }>(`${API_VINCULOS}/${e.id}/filas${consulta({ q })}`, onSinSesion);
  if (estado.tipo === 'carga')
    return (
      <p className="area-admin-cargando" role="status">
        Buscando…
      </p>
    );
  if (estado.tipo === 'error') return <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />;
  // La del dorsal pedido ya se ve arriba.
  const filas = estado.datos.filas.filter((f) => f.id !== e.candidata?.id);
  const { total } = estado.datos;
  return (
    <>
      <p role="status" className="form-help">
        {!total ? 'No hay ninguna fila que coincida.' : !filas.length ? 'Solo coincide la fila que ya ves arriba.' : total > estado.datos.filas.length ? `Se ven ${estado.datos.filas.length} de ${total}. Escribe algo más para acotar.` : `${total} ${total === 1 ? 'fila' : 'filas'}.`}
      </p>
      {filas.length > 0 && <Filas titulo="Filas encontradas" filas={filas} propia={e.id} elegida={elegida} onElegir={onElegir} />}
    </>
  );
}

function BuscarFila(props: PropsBuscar) {
  const [texto, setTexto] = useState('');
  const [q, setQ] = useState('');
  useEffect(() => {
    const t = setTimeout(() => setQ(texto.trim()), ESPERA_BUSQUEDA);
    return () => clearTimeout(t);
  }, [texto]);
  return (
    <form className="area-admin-buscar-fila" role="search" aria-label="Buscar otra fila de la clasificación" onSubmit={(ev) => ev.preventDefault()}>
      <label htmlFor="vinculo-buscar">Buscar otra fila</label>
      <div className="admin-search">
        <Search size={18} aria-hidden="true" />
        <input id="vinculo-buscar" type="search" placeholder="Dorsal, nombre o club" maxLength={BUSQUEDA_MAX} value={texto} onChange={(ev) => setTexto(ev.target.value)} />
      </div>
      {q && <Encontradas key={props.vez} q={q} {...props} />}
    </form>
  );
}

/** Lo contrastado al aprobar frente a la fila de ahora; las diferencias, también en palabras. */
export function TablaContraste({ copia, fila }: { copia: Copia; fila: Copia }) {
  const filas = contrastar(copia, fila);
  return (
    <>
      <p className="area-admin-alerta-bloque">
        <span>{resumenContraste(filas)}</span>
      </p>
      <div className="admin-table-wrap" role="region" aria-label="Qué ha cambiado" tabIndex={0}>
        <table className="admin-table area-admin-contraste">
          <thead>
            <tr>
              <th scope="col">Dato</th>
              <th scope="col">Cuando se aprobó</th>
              <th scope="col">Ahora</th>
            </tr>
          </thead>
          <tbody>
            {filas.map((f) => (
              <tr key={f.dato} className={f.cambia ? 'area-admin-cambia' : undefined}>
                <th scope="row">{f.dato}</th>
                <td>{f.antes}</td>
                <td>
                  {f.ahora} {f.cambia && <strong>Ha cambiado</strong>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Contrastado({ v }: { v: NonNullable<VinculoFicha['vinculo']> }) {
  return (
    <>
      <p>
        <strong>{v.copia.nombre || 'Sin nombre'}</strong>
        <br />
        {resumenFila({ ...v.copia, club: '', sexo: '' })}
      </p>
      <p className="form-help">
        Comprobado el {fechaHora(v.aprobado_en)}
        {v.aprobado_por && ` por ${v.aprobado_por}`}, con la clasificación importada el {fechaHora(v.importada_en_origen)}.
      </p>
    </>
  );
}

type PropsResultado = { e: VinculoFicha; elegida: FilaOficial | null; vez?: number; onElegir?: (f: FilaOficial) => void; onSinSesion?: () => void };

/** La clasificación: elegir la fila si hay algo que decidir, o lo que se contrastó. */
export function ResultadoOficial({ e, elegida, vez = 0, onElegir = () => {}, onSinSesion = () => {} }: PropsResultado) {
  const { vinculo: v, clasificacion, candidata } = e;
  const revisa = e.situacion === 'en_revision';
  const decide = revisa || e.estado === 'pendiente' || e.estado === 'requiere_informacion';
  const impedimento = motivoSinClasificacion(clasificacion);
  const comparada = elegida ?? candidata;
  return (
    <section className="admin-card area-admin-resultado" aria-labelledby="vinculo-resultado">
      <h3 id="vinculo-resultado">{decide ? 'Resultado oficial' : 'Resultado vinculado'}</h3>
      {revisa && v && (
        <>
          <h4>Lo que se aprobó</h4>
          <Contrastado v={v} />
        </>
      )}
      {decide && impedimento && <p className="info-bar">{impedimento}</p>}
      {decide && !impedimento && (
        <>
          <p>{NO_BASTA}</p>
          {candidata ? <Filas titulo={`Fila con el dorsal ${candidata.dorsal}`} filas={[candidata]} propia={e.id} elegida={elegida?.id ?? null} onElegir={onElegir} /> : <p className="info-bar">Ninguna fila de la clasificación tiene el dorsal {v?.copia.dorsal || e.dorsal}. Busca la que corresponde.</p>}
          <BuscarFila e={e} elegida={elegida?.id ?? null} vez={vez} onElegir={onElegir} onSinSesion={onSinSesion} />
          {revisa && v && comparada && (
            <>
              <h4>
                {elegida ? 'La fila elegida' : 'La fila con ese dorsal'}, frente a lo que se aprobó
              </h4>
              <TablaContraste copia={v.copia} fila={comparada} />
            </>
          )}
        </>
      )}
      {!decide && (v ? <Contrastado v={v} /> : <p>No hay ningún resultado vinculado.</p>)}
      <OtrasSolicitudes e={e} />
    </section>
  );
}

export type Decision = { fila: FilaOficial | null; evidencia: boolean; nota: string | null };
export type ErroresDecision = { fila?: string; evidencia?: string };

type PropsDecidir = {
  e: VinculoFicha;
  d: Decision;
  errores?: ErroresDecision;
  enviando?: boolean;
  aviso?: AvisoGuardado | null;
  onCambio?: (c: Partial<Decision>) => void;
  onAprobar?: (ev: FormEvent) => void;
  onTexto?: (c: ConTexto) => void;
  onRecargar?: () => void;
};

/** Qué se puede hacer ahora, según la situación (FR-016, FR-018, FR-019 y FR-022). */
export function Decidir({ e, d, errores = {}, enviando = false, aviso = null, onCambio = () => {}, onAprobar, onTexto = () => {}, onRecargar = () => {} }: PropsDecidir) {
  const abierta = e.estado === 'pendiente' || e.estado === 'requiere_informacion';
  const revisa = e.situacion === 'en_revision';
  const vincula = (abierta || revisa) && !motivoSinClasificacion(e.clasificacion);
  return (
    <aside className="admin-card publish-card area-admin-estado area-admin-decidir">
      <h3>{abierta || revisa ? 'Tu decisión' : 'Estado'}</h3>
      <span className={`status-pill ${claseSituacion(e.situacion)}`}>{SITUACIONES[e.situacion]}</span>
      <p>Enviada el {fechaHora(e.creado_en)}.</p>
      {e.estado === 'requiere_informacion' && <p>Se espera la respuesta del solicitante. Puedes resolverla sin esperar.</p>}
      {revisa && <p>La clasificación cambió el {fechaHora(e.vinculo?.en_revision_desde)}. No cuenta en su Pasaporte hasta que confirmes la fila.</p>}
      {!abierta && e.resuelta_en && (
        <p>
          {e.estado === 'aprobada' ? 'Aprobada' : 'Resuelta'} el {fechaHora(e.resuelta_en)}
          {e.resuelta_por && ` por ${e.resuelta_por}`}.
        </p>
      )}
      {e.motivo && (
        <p className="area-texto-libre">
          <strong>Motivo que lee el solicitante:</strong> {e.motivo}
        </p>
      )}
      {!abierta && e.nota_interna && (
        <p className="area-texto-libre">
          <strong>Nota interna:</strong> {e.nota_interna}
        </p>
      )}
      {vincula && (
        <form noValidate onSubmit={onAprobar}>
          <p id="vinculo-elegida" className="area-admin-elegida">
            <strong>Fila elegida:</strong> {d.fila ? `${d.fila.nombre || 'Sin nombre'}, ${d.fila.dorsal ? `dorsal ${d.fila.dorsal}` : 'sin dorsal'}` : 'ninguna todavía'}
          </p>
          {errores.fila && (
            <p className="area-error-campo" role="alert">
              {errores.fila}
            </p>
          )}
          <Casilla id="vinculo-evidencia" etiqueta="He comprobado que es esta persona con los datos de la organización" checked={d.evidencia} error={errores.evidencia} aria-required onChange={(ev) => onCambio({ evidencia: ev.target.checked })} />
          <button type="submit" className="button" disabled={enviando}>
            {enviando ? <LoaderCircle className="spin" size={17} aria-hidden="true" /> : <CheckCheck size={17} aria-hidden="true" />} {enviando ? 'Guardando…' : revisa ? 'Confirmar el resultado' : 'Aprobar y vincular'}
          </button>
        </form>
      )}
      {abierta && (
        <>
          {e.estado === 'pendiente' && (
            <button type="button" className="button secondary" disabled={enviando} onClick={() => onTexto('pedir_aclaracion')}>
              <MessageCircleQuestion size={17} aria-hidden="true" /> {DECISIONES.pedir_aclaracion.boton}
            </button>
          )}
          <button type="button" className="button secondary" disabled={enviando} onClick={() => onTexto('rechazar')}>
            <X size={17} aria-hidden="true" /> {DECISIONES.rechazar.boton}
          </button>
          <AreaTexto id="vinculo-nota" etiqueta="Nota interna" opcional rows={3} maxLength={NOTA_MAX} ayuda={SOLO_ADMINISTRACION} value={d.nota ?? e.nota_interna ?? ''} onChange={(ev) => onCambio({ nota: ev.target.value })} />
        </>
      )}
      {e.vinculo && (
        <button type="button" className="button secondary" disabled={enviando} onClick={() => onTexto('retirar')}>
          <Unlink size={17} aria-hidden="true" /> {DECISIONES.retirar.boton}
        </button>
      )}
      <AvisoGuardar aviso={aviso} onRecargar={onRecargar} />
    </aside>
  );
}

type PropsTexto = { cual: ConTexto | null; texto: string; error: string | null; enviando: boolean; onTexto: (t: string) => void; onConfirmar: () => void; onCerrar: () => void };

export function DialogoTexto({ cual, texto, error, enviando, onTexto, onConfirmar, onCerrar }: PropsTexto) {
  const t = cual && DECISIONES[cual];
  return (
    <Dialogo abierto={cual !== null} titulo={t?.titulo ?? ''} onCerrar={onCerrar}>
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          onConfirmar();
        }}
      >
        <p>{t?.explicacion}</p>
        <AreaTexto id="vinculo-texto" etiqueta={t?.campo ?? ''} rows={4} maxLength={TEXTO_MAX} required ayuda={LO_LEERA} error={error} value={texto} onChange={(e) => onTexto(e.target.value)} />
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={onCerrar}>
            Cancelar
          </button>
          <button type="submit" className="button" disabled={enviando}>
            {t?.boton}
          </button>
        </div>
      </form>
    </Dialogo>
  );
}

const SIN_DECIDIR: Decision = { fila: null, evidencia: false, nota: null };

export default function FichaVinculacion({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const url = `${API_VINCULOS}/${id}`;
  const { estado, setEstado, cargar } = useDatosPanel<VinculoFicha>(url, onSinSesion);
  const [d, setD] = useState<Decision>(SIN_DECIDIR);
  const [errores, setErrores] = useState<ErroresDecision>({});
  const [cual, setCual] = useState<ConTexto | null>(null);
  // Un borrador por decisión: si el envío falla o se cierra el diálogo, lo escrito se conserva.
  const [textos, setTextos] = useState<Partial<Record<ConTexto, string>>>({});
  const [errorDelTexto, setErrorDelTexto] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState<AvisoGuardado | null>(null);
  const [vez, setVez] = useState(0);

  if (estado.tipo === 'carga') return <Cargando texto="Cargando la vinculación…" />;
  if (estado.tipo === 'error')
    return estado.noExiste ? (
      <section className="admin-card">
        <h2>Esta vinculación no existe.</h2>
        <p>Puede que la cuenta se haya dado de baja: sus solicitudes se borran con ella.</p>
        <a href={RUTA_VINCULACIONES}>Volver a las vinculaciones</a>
      </section>
    ) : (
      <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
    );
  const e = estado.datos;

  async function enviar(peticion: Promise<Resultado<VinculoFicha>>, hecho: string) {
    setAviso(null);
    setEnviando(true);
    const r = await peticion;
    setEnviando(false);
    if (r.tipo === 'ok') {
      setEstado({ tipo: 'ok', datos: r.datos });
      setD(SIN_DECIDIR);
      setTextos({});
      setAviso({ tipo: 'ok', texto: hecho });
    } else if (r.tipo === 'sin_sesion') onSinSesion();
    else setAviso(avisoDecision(r));
  }

  const nota = d.nota === null ? {} : { nota_interna: d.nota.trim() };

  function aprobar(ev: FormEvent) {
    ev.preventDefault();
    if (enviando) return;
    const faltan: ErroresDecision = { fila: d.fila ? undefined : FALTA_FILA, evidencia: d.evidencia ? undefined : FALTA_EVIDENCIA };
    setErrores(faltan);
    if (!d.fila || !d.evidencia) {
      setAviso(null);
      const donde = d.fila ? '#vinculo-evidencia' : 'input[name="vinculo-fila"]:not(:disabled),#vinculo-buscar';
      document.querySelector<HTMLElement>(donde)?.focus();
      return;
    }
    const elegida = { resultado_id: d.fila.id, evidencia: true };
    if (e.situacion === 'en_revision' && e.vinculo) void enviar(enviarPanel(`${API_VINCULOS_RESULTADO}/${e.vinculo.id}/confirmar`, { ...elegida, version: e.vinculo.version }), 'Resultado confirmado: vuelve a contar en su Pasaporte.');
    else void enviar(enviarPanel(url, { decision: 'aprobar', ...elegida, ...nota, version: e.version }, 'PATCH'), 'Solicitud aprobada: el resultado ya está en su Pasaporte.');
  }

  function decidirConTexto() {
    if (!cual || enviando) return;
    const texto = textos[cual] ?? '';
    const falta = errorTexto(texto);
    setErrorDelTexto(falta);
    if (falta) {
      document.getElementById('vinculo-texto')?.focus();
      return;
    }
    const motivo = texto.trim();
    setCual(null);
    if (cual !== 'retirar') void enviar(enviarPanel(url, { decision: cual, motivo, ...nota, version: e.version }, 'PATCH'), DECISIONES[cual].hecho);
    else if (e.vinculo) void enviar(enviarPanel(`${API_VINCULOS_RESULTADO}/${e.vinculo.id}/retirar`, { motivo, version: e.vinculo.version }), DECISIONES.retirar.hecho);
  }

  return (
    <>
      <a href={RUTA_VINCULACIONES} className="back-link">
        <ChevronLeft size={17} aria-hidden="true" /> Volver a las vinculaciones
      </a>
      <h2 className="area-admin-titulo-ficha">
        {e.prueba} · {e.anio} · Dorsal {e.dorsal}
      </h2>
      <div className="admin-editor area-admin-ficha">
        <div className="area-admin-columna">
          <Solicitante e={e} />
          <ResultadoOficial
            e={e}
            elegida={d.fila}
            vez={vez}
            onElegir={(fila) => {
              setD((antes) => ({ ...antes, fila, evidencia: false }));
              setErrores({});
            }}
            onSinSesion={onSinSesion}
          />
        </div>
        <Decidir
          e={e}
          d={d}
          errores={errores}
          enviando={enviando}
          aviso={aviso}
          onCambio={(c) => {
            setD((antes) => ({ ...antes, ...c }));
            if (c.evidencia) setErrores(({ evidencia: _, ...resto }) => resto);
          }}
          onAprobar={aprobar}
          onTexto={(c) => {
            setErrorDelTexto(null);
            setCual(c);
          }}
          onRecargar={() => {
            setAviso(null);
            setErrores({});
            setD((antes) => ({ ...SIN_DECIDIR, nota: antes.nota }));
            setVez((v) => v + 1);
            void cargar();
          }}
        />
      </div>
      <DialogoTexto cual={cual} texto={(cual && textos[cual]) ?? ''} error={errorDelTexto} enviando={enviando} onTexto={(t) => cual && setTextos((antes) => ({ ...antes, [cual]: t }))} onConfirmar={decidirConTexto} onCerrar={() => setCual(null)} />
    </>
  );
}
