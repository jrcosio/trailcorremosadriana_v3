/**
 * Alta y ficha de una quedada en el panel (feature 020 · US10; FR-036 y FR-037): el formulario del
 * organizador, sus participantes, el track, la cancelación y la plaza que hay que liberar.
 */
import { useState } from 'react';
import { Ban, ChevronLeft, Download } from 'lucide-react';
import FormularioQuedada from '@/area/componentes/FormularioQuedada';
import { textoConfirmadas, textoParticipante } from '@/area/componentes/InscritosQuedada';
import { guardarArchivo, textoDesnivel, textoKm } from '@/area/lib/pasaporte';
import { AUDIENCIAS, claseSituacionQuedada, datosDe, DIFICULTADES, fechaLarga, quedadaVacia, SITUACIONES_QUEDADA, textoPlazas, textoTamano, TEXTOS_QUEDADAS as T, type CuerpoQuedada, type ParticipanteQuedada, type Participantes as DatosParticipantes, type Track } from '@/area/lib/quedadas';
import { consulta, POR_PAGINA } from './lib/api';
import { fechaHora } from './lib/formato';
import { API_QUEDADAS, cancelarQuedada, crearQuedada, editarQuedada, liberarPlaza, pedirTrack, RUTA_QUEDADAS, rutaQuedada, subirTrack, textoOrganizador, type QuedadaPanel } from './lib/quedadas';
import { AvisoGuardar, avisoSinGuardar, Cargando, ErrorCarga, Paginacion, useDatosPanel, type AvisoGuardado } from './comun';
import DialogoMotivo from './DialogoMotivo';

function Volver() {
  return (
    <a href={RUTA_QUEDADAS} className="back-link">
      <ChevronLeft size={17} aria-hidden="true" /> Volver a las quedadas
    </a>
  );
}

async function subir(archivo: File, onSinSesion: () => void) {
  const r = await subirTrack(archivo);
  if (r.tipo === 'sin_sesion') onSinSesion();
  return r;
}

/**
 * Tras liberar una plaza cambia el recuento, no el formulario: si otra persona editó la quedada
 * entretanto, su versión lo volvería a montar y se perdería lo que se está escribiendo. Al guardar
 * ya avisará el conflicto.
 */
export function trasLiberar(q: QuedadaPanel, nueva: QuedadaPanel): QuedadaPanel {
  return { ...q, inscritos: nueva.inscritos, situacion: nueva.situacion };
}

export function NuevaQuedada({ onSinSesion }: { onSinSesion: () => void }) {
  async function guardar(cuerpo: CuerpoQuedada) {
    const r = await crearQuedada(cuerpo);
    // Sustituye al formulario en el historial: con «Atrás» no se vuelve a uno ya publicado.
    if (r.tipo === 'ok') window.location.replace(rutaQuedada(r.datos.id));
    if (r.tipo === 'sin_sesion') onSinSesion();
    return r;
  }
  return (
    <>
      <Volver />
      <h2 className="area-admin-titulo-ficha">Organizar una quedada</h2>
      <div className="area-admin-quedada">
        <p className="area-admin-nota-lista">Se publica al guardarla y la gestiona la administración. Podrás corregirla hasta la hora de salida.</p>
        <FormularioQuedada inicial={quedadaVacia()} nueva volver={RUTA_QUEDADAS} onGuardar={guardar} onSubir={(archivo) => subir(archivo, onSinSesion)} />
      </div>
    </>
  );
}

/** Ya ha salido o está cancelada: se consulta, pero no se cambia (FR-027). */
export function DatosQuedadaPanel({ q }: { q: QuedadaPanel }) {
  const filas: [string, string][] = [
    [T.salida, fechaLarga(q.inicio)],
    [T.limiteInscripcion, q.limite_inscripcion ? fechaLarga(q.limite_inscripcion) : 'Hasta la hora de salida'],
    [T.puntoEncuentro, q.punto_encuentro],
    [T.responsable, q.responsable],
    [T.recorrido, q.recorrido],
    [T.distancia, textoKm(q.distancia_km)],
    [T.desnivel, textoDesnivel(q.desnivel_m)],
    [T.dificultad, DIFICULTADES[q.dificultad]],
    [T.ritmo, q.ritmo],
    [T.descripcionCampo, q.descripcion],
    [T.recomendaciones, q.recomendaciones],
    [T.quienPuedeVerla, AUDIENCIAS[q.audiencia].titulo],
  ];
  return (
    <section className="admin-card" aria-labelledby="quedada-datos">
      <h3 id="quedada-datos">Datos de la quedada</h3>
      <dl className="area-admin-datos">
        {filas
          .filter(([, valor]) => valor)
          .map(([rotulo, valor]) => (
            <div key={rotulo}>
              <dt>{rotulo}</dt>
              <dd className="area-texto-libre">{valor}</dd>
            </div>
          ))}
      </dl>
    </section>
  );
}

function DescargaTrack({ track, onSinSesion }: { track: Track; onSinSesion: () => void }) {
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  async function descargar() {
    if (ocupado) return;
    setOcupado(true);
    setError('');
    const r = await pedirTrack(track.id);
    setOcupado(false);
    if (r.tipo === 'ok') guardarArchivo(r.datos, track.nombre);
    else if (r.tipo === 'sin_sesion') onSinSesion();
    else setError(r.tipo === 'no_disponible' ? T.trackNoDisponible : r.mensaje);
  }
  return (
    <>
      <button type="button" className="button secondary" onClick={descargar} aria-disabled={ocupado || undefined}>
        <Download size={17} aria-hidden="true" /> {ocupado ? T.preparandoGpx : T.descargarGpx}
      </button>
      <p>
        {track.nombre} · {textoTamano(track.tamano)}
      </p>
      {error && (
        <p className="area-error-campo" role="alert">
          {error}
        </p>
      )}
    </>
  );
}

export function EstadoQuedada({ q, onCancelar, onSinSesion = () => {} }: { q: QuedadaPanel; onCancelar?: () => void; onSinSesion?: () => void }) {
  return (
    <aside className="admin-card publish-card area-admin-estado area-admin-estado-quedada">
      <h3>Situación</h3>
      <span className={`status-pill ${claseSituacionQuedada(q.situacion)}`}>{SITUACIONES_QUEDADA[q.situacion]}</span>
      <p>{textoPlazas(q)}.</p>
      <p>
        <strong>La gestiona:</strong> {textoOrganizador(q.organizador)}
        {q.organizador && (
          <>
            . <a className="area-admin-enlace" href={`/admin/area-penasagra/cuentas/${q.organizador.cuenta_id}`}>Ver su cuenta</a>
          </>
        )}
      </p>
      <p>Creada el {fechaHora(q.creado_en)}.</p>
      {q.cancelada_en && <p>Cancelada el {fechaHora(q.cancelada_en)}.</p>}
      {q.motivo_cancelacion && (
        <p className="area-texto-libre">
          <strong>Motivo:</strong> {q.motivo_cancelacion}
        </p>
      )}
      {q.gpx && <DescargaTrack track={q.gpx} onSinSesion={onSinSesion} />}
      {q.editable && (
        <button type="button" className="button secondary" onClick={onCancelar}>
          <Ban size={17} aria-hidden="true" /> {T.cancelarQuedada}
        </button>
      )}
    </aside>
  );
}

export function TablaPlazas({ filas, editable, onLiberar }: { filas: ParticipanteQuedada[]; editable: boolean; onLiberar?: (p: ParticipanteQuedada) => void }) {
  return (
    <div className="admin-table-wrap" role="region" aria-label="Participantes" tabIndex={0}>
      <table className="admin-table area-admin-vinculaciones">
        <thead>
          <tr>
            <th scope="col">{T.nombre}</th>
            <th scope="col">{T.estado}</th>
            <th scope="col">{T.apuntadaEl}</th>
            {editable && <th scope="col">Acciones</th>}
          </tr>
        </thead>
        <tbody>
          {filas.map((p) => (
            <tr key={p.id}>
              <td>
                <strong>{p.nombre}</strong>
              </td>
              <td>{textoParticipante(p)}</td>
              <td>{fechaHora(p.inscrita_en)}</td>
              {editable && (
                <td>
                  {p.estado === 'confirmada' && (
                    <button type="button" className="button secondary" onClick={() => onLiberar?.(p)} aria-label={`Liberar la plaza de ${p.nombre}`}>
                      Liberar plaza
                    </button>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ParticipantesPanel({ q, onCambio, onSinSesion }: { q: QuedadaPanel; onCambio: (q: QuedadaPanel) => void; onSinSesion: () => void }) {
  const [desplazamiento, setDesplazamiento] = useState(0);
  const { estado, cargar } = useDatosPanel<DatosParticipantes>(`${API_QUEDADAS}/${q.id}/participantes${consulta({ limite: POR_PAGINA, desplazamiento: desplazamiento || '' })}`, onSinSesion);
  const [elegida, setElegida] = useState<ParticipanteQuedada | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [fallo, setFallo] = useState('');
  const [aviso, setAviso] = useState<AvisoGuardado | null>(null);

  async function liberar(p: ParticipanteQuedada, motivo: string) {
    setEnviando(true);
    setFallo('');
    const r = await liberarPlaza(q.id, p.id, motivo);
    setEnviando(false);
    if (r.tipo === 'sin_sesion') return onSinSesion();
    if (r.tipo !== 'ok') return setFallo(avisoSinGuardar(r).texto);
    setElegida(null);
    setAviso({ tipo: 'ok', texto: `La plaza de ${p.nombre} queda libre.` });
    onCambio(r.datos);
    void cargar();
  }

  return (
    <section className="admin-card" aria-labelledby="quedada-participantes">
      <h3 id="quedada-participantes">Participantes</h3>
      <AvisoGuardar aviso={aviso} onRecargar={cargar} />
      {estado.tipo === 'carga' && (
        <p className="area-admin-cargando" role="status">
          {T.cargandoListado}
        </p>
      )}
      {estado.tipo === 'error' && <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />}
      {estado.tipo === 'ok' &&
        (estado.datos.total ? (
          <>
            <p className="area-admin-nota-lista">{textoConfirmadas(estado.datos.confirmadas)}.</p>
            <TablaPlazas
              filas={estado.datos.elementos}
              editable={q.editable}
              onLiberar={(p) => {
                setFallo('');
                setAviso(null);
                setElegida(p);
              }}
            />
            <Paginacion {...estado.datos} mostrados={estado.datos.elementos.length} onCambiar={setDesplazamiento} />
          </>
        ) : (
          <p>{T.sinParticipantes}</p>
        ))}
      {elegida && <DialogoMotivo titulo="¿Liberar esta plaza?" explicacion={`La plaza de ${elegida.nombre} quedará libre para otra persona. No recibe ningún aviso: díselo tú si hace falta.`} ayuda="Solo lo ve la administración." boton="Liberar plaza" enviando={enviando} fallo={fallo} onCerrar={() => setElegida(null)} onConfirmar={(motivo) => void liberar(elegida, motivo)} />}
    </section>
  );
}

export default function FichaQuedada({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const { estado, setEstado, cargar } = useDatosPanel<QuedadaPanel>(`${API_QUEDADAS}/${id}`, onSinSesion);
  const [cancelar, setCancelar] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [fallo, setFallo] = useState('');
  const [aviso, setAviso] = useState<AvisoGuardado | null>(null);
  const [vez, setVez] = useState(0);

  if (estado.tipo === 'carga') return <Cargando texto="Cargando la quedada…" />;
  if (estado.tipo === 'error')
    return estado.noExiste ? (
      <section className="admin-card">
        <h2>Esta quedada no existe.</h2>
        <a href={RUTA_QUEDADAS}>Volver a las quedadas</a>
      </section>
    ) : (
      <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
    );
  const q = estado.datos;

  async function guardar(cuerpo: CuerpoQuedada) {
    setAviso(null);
    const r = await editarQuedada(q, cuerpo);
    if (r.tipo === 'ok') {
      setEstado({ tipo: 'ok', datos: r.datos });
      setAviso({ tipo: 'ok', texto: `${T.guardada}.` });
    }
    if (r.tipo === 'sin_sesion') onSinSesion();
    return r;
  }

  async function confirmar(motivo: string) {
    setEnviando(true);
    setFallo('');
    const r = await cancelarQuedada(q, motivo);
    setEnviando(false);
    if (r.tipo === 'sin_sesion') return onSinSesion();
    if (r.tipo !== 'ok') return setFallo(avisoSinGuardar(r).texto);
    setCancelar(false);
    setEstado({ tipo: 'ok', datos: r.datos });
    setAviso({ tipo: 'ok', texto: q.inscritos ? 'La quedada está cancelada y se avisa por correo a quienes tenían plaza.' : T.quedadaCancelada });
    setVez((v) => v + 1);
  }

  return (
    <>
      <Volver />
      <h2 className="area-admin-titulo-ficha">{q.titulo}</h2>
      <AvisoGuardar aviso={aviso} onRecargar={cargar} />
      <div className="admin-editor area-admin-ficha">
        <div className="area-admin-columna area-admin-quedada">
          {q.editable ? (
            <FormularioQuedada
              key={`${q.version}-${vez}`}
              inicial={datosDe(q)}
              nueva={false}
              inscritos={q.inscritos}
              volver={RUTA_QUEDADAS}
              onGuardar={guardar}
              onSubir={(archivo) => subir(archivo, onSinSesion)}
              onRecargar={() => {
                setVez((v) => v + 1);
                void cargar();
              }}
            />
          ) : (
            <DatosQuedadaPanel q={q} />
          )}
          <ParticipantesPanel key={`participantes-${vez}`} q={q} onCambio={(datos) => setEstado({ tipo: 'ok', datos: trasLiberar(q, datos) })} onSinSesion={onSinSesion} />
        </div>
        <EstadoQuedada
          q={q}
          onSinSesion={onSinSesion}
          onCancelar={() => {
            setFallo('');
            setCancelar(true);
          }}
        />
      </div>
      {cancelar && <DialogoMotivo titulo={T.confirmarCancelar} explicacion={T.confirmarCancelarTexto} ayuda={T.motivoAyuda} boton={T.cancelarQuedada} enviando={enviando} fallo={fallo} onCerrar={() => setCancelar(false)} onConfirmar={(motivo) => void confirmar(motivo)} />}
    </>
  );
}
