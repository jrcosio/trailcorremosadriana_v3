/**
 * Alta y ficha de una ruta en el panel (feature 021 · US5; FR-021 y FR-030): el formulario de quien
 * organiza, el perfil, las próximas quedadas que la usan, y retirarla o volver a publicarla.
 */
import { useState } from 'react';
import { Archive, ChevronLeft } from 'lucide-react';
import Dialogo from '@/area/componentes/Dialogo';
import FormularioRuta from '@/area/componentes/FormularioRuta';
import PerfilAltitud from '@/area/componentes/PerfilAltitud';
import { fechaLarga, TEXTOS_QUEDADAS as TQ } from '@/area/lib/quedadas';
import { datosDeRuta, RUTA_VACIA, TEXTOS_RUTAS as T, textoMasQuedadas, type CuerpoRuta } from '@/area/lib/rutas';
import { fechaHora } from './lib/formato';
import { rutaQuedada, textoOrganizador } from './lib/quedadas';
import { API_RUTAS, cambiarEstadoRuta, claseEstadoRuta, crearRuta, editarRuta, ESTADOS_RUTA, RUTA_RUTAS, rutaDeRuta, subirTrackDeRuta, type RutaPanel } from './lib/rutas';
import { AvisoGuardar, avisoSinGuardar, Cargando, ErrorCarga, useDatosPanel, type AvisoGuardado } from './comun';
import DescargaTrack from './DescargaTrack';

const SIN_GUARDAR = 'Tienes cambios sin guardar en el formulario. Guárdalos antes, o recarga la página para descartarlos.';

function Volver() {
  return (
    <a href={RUTA_RUTAS} className="back-link">
      <ChevronLeft size={17} aria-hidden="true" /> Volver a las rutas
    </a>
  );
}

async function subir(archivo: File, onSinSesion: () => void) {
  const r = await subirTrackDeRuta(archivo);
  if (r.tipo === 'sin_sesion') onSinSesion();
  return r;
}

export function NuevaRuta({ onSinSesion }: { onSinSesion: () => void }) {
  async function guardar(cuerpo: CuerpoRuta) {
    const r = await crearRuta(cuerpo);
    // Sustituye al formulario en el historial: con «Atrás» no se vuelve a uno ya publicado.
    if (r.tipo === 'ok') window.location.replace(rutaDeRuta(r.datos.id));
    if (r.tipo === 'sin_sesion') onSinSesion();
    return r;
  }
  return (
    <>
      <Volver />
      <h2 className="area-admin-titulo-ficha">Crear una ruta</h2>
      <div className="area-admin-quedada">
        <p className="area-admin-nota-lista">Se publica en la biblioteca al guardarla, como propuesta de la organización. Podrás corregirla o retirarla cuando quieras.</p>
        <FormularioRuta inicial={RUTA_VACIA} nueva volver={RUTA_RUTAS} onGuardar={guardar} onSubir={(archivo) => subir(archivo, onSinSesion)} />
      </div>
    </>
  );
}

export function QuedadasDeLaRuta({ r }: { r: RutaPanel }) {
  const mas = textoMasQuedadas(r);
  return (
    <section className="admin-card" aria-labelledby="ruta-quedadas">
      <h3 id="ruta-quedadas">{T.proximas}</h3>
      {r.quedadas.length ? (
        <ul className="area-ruta-quedadas">
          {r.quedadas.map((q) => (
            <li key={q.id}>
              <a className="area-admin-enlace" href={rutaQuedada(q.id)}>
                {q.titulo}
              </a>
              <span>
                {fechaLarga(q.inicio)} · {q.punto_encuentro}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p>{T.sinQuedadas}</p>
      )}
      {mas && <p>{mas}</p>}
    </section>
  );
}

type PropsEstado = { r: RutaPanel; ocupado?: boolean; onRetirar?: () => void; onPublicar?: () => void; onSinSesion?: () => void };

export function EstadoRutaPanel({ r, ocupado = false, onRetirar, onPublicar, onSinSesion = () => {} }: PropsEstado) {
  return (
    <aside className="admin-card publish-card area-admin-estado area-admin-estado-quedada">
      <h3>Estado</h3>
      <span className={`status-pill ${claseEstadoRuta(r.estado)}`}>{ESTADOS_RUTA[r.estado]}</span>
      <p>
        <strong>La creó:</strong> {textoOrganizador(r.autor)}
        {r.autor && (
          <>
            . <a className="area-admin-enlace" href={`/admin/area-penasagra/cuentas/${r.autor.cuenta_id}`}>Ver su cuenta</a>
          </>
        )}
      </p>
      <p>Creada el {fechaHora(r.creado_en)}.</p>
      {r.gpx && <DescargaTrack track={r.gpx} onSinSesion={onSinSesion} />}
      {r.estado === 'publicada' ? (
        <button type="button" className="button secondary" onClick={onRetirar}>
          <Archive size={17} aria-hidden="true" /> {T.retirar}
        </button>
      ) : (
        <button type="button" className="button secondary" aria-disabled={ocupado || undefined} onClick={onPublicar}>
          {ocupado ? T.publicando : T.volverAPublicar}
        </button>
      )}
    </aside>
  );
}

export default function FichaRuta({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const { estado, setEstado, cargar } = useDatosPanel<RutaPanel>(`${API_RUTAS}/${id}`, onSinSesion);
  const [retirar, setRetirar] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState<AvisoGuardado | null>(null);
  const [vez, setVez] = useState(0);
  /** El formulario tiene algo sin guardar. */
  const [tocado, setTocado] = useState(false);

  if (estado.tipo === 'carga') return <Cargando texto={T.cargandoFicha} />;
  if (estado.tipo === 'error')
    return estado.noExiste ? (
      <section className="admin-card">
        <h2>Esta ruta no existe.</h2>
        <a href={RUTA_RUTAS}>Volver a las rutas</a>
      </section>
    ) : (
      <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
    );
  const r = estado.datos;
  const recargar = () => {
    setAviso(null);
    setTocado(false);
    setVez((v) => v + 1);
    void cargar();
  };

  async function guardar(cuerpo: CuerpoRuta) {
    setAviso(null);
    const respuesta = await editarRuta(r, cuerpo);
    if (respuesta.tipo === 'ok') {
      setEstado({ tipo: 'ok', datos: respuesta.datos });
      setTocado(false);
      setAviso({ tipo: 'ok', texto: `${T.guardada}. ${T.guardadaTexto}` });
    }
    if (respuesta.tipo === 'sin_sesion') onSinSesion();
    return respuesta;
  }

  /** Retirarla o publicarla vuelve a pintar el formulario: se perdería lo escrito y se publicaría lo anterior. */
  const siGuardado = (seguir: () => void) => (tocado ? setAviso({ tipo: 'error', texto: SIN_GUARDAR }) : seguir());

  async function cambiar(accion: 'retirar' | 'publicar') {
    if (enviando) return;
    setEnviando(true);
    setAviso(null);
    const respuesta = await cambiarEstadoRuta(r, accion);
    setEnviando(false);
    setRetirar(false);
    if (respuesta.tipo === 'sin_sesion') return onSinSesion();
    if (respuesta.tipo !== 'ok') return setAviso(avisoSinGuardar(respuesta));
    setEstado({ tipo: 'ok', datos: respuesta.datos });
    setAviso({ tipo: 'ok', texto: accion === 'retirar' ? T.yaRetirada : T.yaPublicada });
  }

  return (
    <>
      <Volver />
      <h2 className="area-admin-titulo-ficha">{r.titulo}</h2>
      <AvisoGuardar aviso={aviso} onRecargar={recargar} />
      <div className="admin-editor area-admin-ficha">
        <div className="area-admin-columna area-admin-quedada">
          <FormularioRuta key={`${r.version}-${vez}`} inicial={datosDeRuta(r)} nueva={false} volver={RUTA_RUTAS} onGuardar={guardar} onSubir={(archivo) => subir(archivo, onSinSesion)} onRecargar={recargar} onCambio={() => setTocado(true)} />
          {r.perfil && (
            <section className="admin-card" aria-labelledby="ruta-perfil">
              <h3 id="ruta-perfil">{T.perfil}</h3>
              <PerfilAltitud perfil={r.perfil} />
            </section>
          )}
          <QuedadasDeLaRuta r={r} />
        </div>
        <EstadoRutaPanel r={r} ocupado={enviando} onRetirar={() => siGuardado(() => setRetirar(true))} onPublicar={() => siGuardado(() => void cambiar('publicar'))} onSinSesion={onSinSesion} />
      </div>
      <Dialogo abierto={retirar} titulo={T.confirmarRetirar} onCerrar={() => !enviando && setRetirar(false)}>
        <p>{T.confirmarRetirarTexto}</p>
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={() => setRetirar(false)} disabled={enviando}>
            {T.noRetirar}
          </button>
          <button type="button" className="button" onClick={() => void cambiar('retirar')} disabled={enviando}>
            {enviando ? T.retirando : T.retirar}
          </button>
        </div>
      </Dialogo>
    </>
  );
}
