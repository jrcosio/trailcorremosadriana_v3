/**
 * «Organizadores» del panel (feature 020 · US1; FR-001 a FR-005): quién puede convocar quedadas.
 * Se designa buscando la cuenta y se revoca con un motivo. No depende de la cuota.
 */
import { useEffect, useState } from 'react';
import { Search, UserPlus, UsersRound } from 'lucide-react';
import Dialogo from '@/area/componentes/Dialogo';
import { consulta, POR_PAGINA, type CuentaPanel, type Pagina } from './lib/api';
import { claseEstado, ESTADOS_CUENTA, fechaHora, nombreCuenta } from './lib/formato';
import { API_ORGANIZADORES, BUSQUEDA_MAX, designar, filtrosOrganizadoresDeUrl, noDesignable, revocar, textoProximas, urlDeOrganizadores, type Designacion, type FiltrosOrganizadores } from './lib/quedadas';
import { AvisoGuardar, avisoSinGuardar, ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel, type AvisoGuardado } from './comun';
import DialogoMotivo from './DialogoMotivo';

const ESPERA_BUSQUEDA = 300;
const BUSQUEDA = 'Buscar una cuenta por nombre o correo';

export function CuentasEncontradas({ cuentas, total, onElegir }: { cuentas: CuentaPanel[]; total: number; onElegir?: (c: CuentaPanel) => void }) {
  return (
    <>
      <p role="status" className="form-help">
        {!total ? 'No hay ninguna cuenta que coincida.' : total > cuentas.length ? `Se ven ${cuentas.length} de ${total}. Escribe algo más para acotar.` : `${total} ${total === 1 ? 'cuenta' : 'cuentas'}.`}
      </p>
      <ul className="area-admin-elegir">
        {cuentas.map((c) => {
          const impedimento = noDesignable(c);
          return (
            <li key={c.id}>
              <span>
                <strong>{nombreCuenta(c)}</strong>
                <small>{c.correo}</small>
              </span>
              {impedimento ? (
                <small>{impedimento}</small>
              ) : (
                <button type="button" className="button secondary" onClick={() => onElegir?.(c)} aria-label={`Designar a ${nombreCuenta(c)}`}>
                  <UserPlus size={16} aria-hidden="true" /> Designar
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </>
  );
}

function Encontradas({ q, onElegir, onSinSesion }: { q: string; onElegir: (c: CuentaPanel) => void; onSinSesion: () => void }) {
  const { estado, cargar } = useDatosPanel<Pagina<CuentaPanel>>(`/api/admin/area/cuentas${consulta({ q, limite: 10 })}`, onSinSesion);
  if (estado.tipo === 'carga')
    return (
      <p className="area-admin-cargando" role="status">
        Buscando…
      </p>
    );
  if (estado.tipo === 'error') return <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />;
  return <CuentasEncontradas cuentas={estado.datos.elementos} total={estado.datos.total} onElegir={onElegir} />;
}

function Designar({ vez, onElegir, onSinSesion }: { vez: number; onElegir: (c: CuentaPanel) => void; onSinSesion: () => void }) {
  const [texto, setTexto] = useState('');
  const [q, setQ] = useState('');
  useEffect(() => {
    const t = setTimeout(() => setQ(texto.trim()), ESPERA_BUSQUEDA);
    return () => clearTimeout(t);
  }, [texto]);
  // Designada: la búsqueda ha terminado.
  useEffect(() => {
    if (vez) setTexto('');
  }, [vez]);
  return (
    <section className="admin-card" aria-labelledby="organizador-nuevo">
      <h3 id="organizador-nuevo">Designar a un organizador</h3>
      <p className="area-admin-nota-lista">Podrá convocar quedadas y crear rutas desde su Área Peñasagra, y ver quién se apunta a las suyas. No hace falta que sea socio y no se le envía ningún correo.</p>
      <form className="admin-list-filters area-admin-filtros" role="search" aria-label="Buscar la cuenta que se va a designar" onSubmit={(e) => e.preventDefault()}>
        <div className="admin-search">
          <Search size={18} aria-hidden="true" />
          <input type="search" aria-label={BUSQUEDA} placeholder={BUSQUEDA} maxLength={BUSQUEDA_MAX} value={texto} onChange={(e) => setTexto(e.target.value)} />
        </div>
      </form>
      {q && <Encontradas q={q} onElegir={onElegir} onSinSesion={onSinSesion} />}
    </section>
  );
}

export function TablaOrganizadores({ filas, revocadas, onRevocar }: { filas: Designacion[]; revocadas: boolean; onRevocar?: (d: Designacion) => void }) {
  return (
    <div className="admin-table-wrap" role="region" aria-label="Organizadores" tabIndex={0}>
      <table className="admin-table area-admin-vinculaciones">
        <thead>
          <tr>
            <th scope="col">Organizador</th>
            <th scope="col">Designado</th>
            {revocadas ? <th scope="col">Revocado</th> : <th scope="col">Sus quedadas</th>}
            {revocadas ? <th scope="col">Motivo</th> : <th scope="col">Acciones</th>}
          </tr>
        </thead>
        <tbody>
          {filas.map((d) => {
            const nombre = d.cuenta.nombre || `Cuenta n.º ${d.cuenta.id}`;
            return (
              <tr key={d.id}>
                <td>
                  <a className="area-admin-nombre" href={`/admin/area-penasagra/cuentas/${d.cuenta.id}`}>
                    <strong>{nombre}</strong>
                  </a>
                  <small>{d.cuenta.correo}</small>
                  {d.cuenta.estado !== 'activa' && <span className={`status-pill ${claseEstado(d.cuenta.estado)}`}>{ESTADOS_CUENTA[d.cuenta.estado]}</span>}
                </td>
                <td>
                  {fechaHora(d.concedida_en)}
                  {d.concedida_por && <small>Por {d.concedida_por}</small>}
                </td>
                {revocadas ? (
                  <>
                    <td>
                      {fechaHora(d.revocada_en)}
                      {d.revocada_por && <small>Por {d.revocada_por}</small>}
                    </td>
                    <td>{d.motivo || '—'}</td>
                  </>
                ) : (
                  <>
                    <td>{textoProximas(d.proximas)}</td>
                    <td>
                      <button type="button" className="button secondary" onClick={() => onRevocar?.(d)} aria-label={`Revocar a ${nombre}`}>
                        Revocar
                      </button>
                    </td>
                  </>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function SinOrganizadores({ revocadas }: { revocadas: boolean }) {
  return (
    <div className="admin-empty">
      <UsersRound size={30} aria-hidden="true" />
      <h3>{revocadas ? 'No se ha revocado ninguna designación.' : 'Todavía no hay organizadores.'}</h3>
      <p>{revocadas ? 'Aquí quedará constancia de las que se revoquen.' : 'Busca una cuenta para designarla. Mientras tanto, las quedadas se convocan desde el panel.'}</p>
    </div>
  );
}

function explicaRevocar(d: Designacion): string {
  const siguen = d.proximas ? `${d.proximas === 1 ? 'Su quedada próxima sigue publicada y se gestionará' : `Sus ${d.proximas} quedadas próximas siguen publicadas y se gestionarán`} desde el panel. ` : '';
  return `Dejará de poder convocar quedadas, crear rutas y ver el listado de las suyas. ${siguen}No se le envía ningún correo.`;
}

export default function Organizadores({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosOrganizadores>(() => filtrosOrganizadoresDeUrl(parametrosIniciales()));
  const { estado, cargar } = useDatosPanel<Pagina<Designacion>>(API_ORGANIZADORES + consulta({ ...filtros, limite: POR_PAGINA }), onSinSesion);
  const [elegida, setElegida] = useState<CuentaPanel | null>(null);
  const [revocada, setRevocada] = useState<Designacion | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [fallo, setFallo] = useState('');
  const [aviso, setAviso] = useState<AvisoGuardado | null>(null);
  const [vez, setVez] = useState(0);
  const revocadas = filtros.estado === 'revocadas';

  async function confirmar(peticion: ReturnType<typeof designar>, hecho: (d: Designacion) => string) {
    setFallo('');
    setAviso(null);
    setEnviando(true);
    const r = await peticion;
    setEnviando(false);
    if (r.tipo === 'sin_sesion') return onSinSesion();
    if (r.tipo !== 'ok') return setFallo(avisoSinGuardar(r).texto);
    setElegida(null);
    setRevocada(null);
    setVez((v) => v + 1);
    setAviso({ tipo: 'ok', texto: hecho(r.datos) });
    void cargar();
  }
  const cerrar = () => {
    if (enviando) return;
    setElegida(null);
    setRevocada(null);
  };

  return (
    <div className="area-admin-columna">
      <AvisoGuardar aviso={aviso} onRecargar={cargar} />
      <Designar
        vez={vez}
        onSinSesion={onSinSesion}
        onElegir={(c) => {
          setFallo('');
          setElegida(c);
        }}
      />
      <section className="admin-card">
        <h3>Organizadores</h3>
        <nav className="area-admin-pestanas" aria-label="Qué designaciones ver">
          {(['vigentes', 'revocadas'] as const).map((e) => (
            <a key={e} href={urlDeOrganizadores({ estado: e, desplazamiento: 0 })} aria-current={filtros.estado === e ? 'page' : undefined}>
              {e === 'vigentes' ? 'Vigentes' : 'Revocadas'}
            </a>
          ))}
        </nav>
        {estado.tipo === 'carga' && (
          <p className="area-admin-cargando" role="status">
            Cargando organizadores…
          </p>
        )}
        {estado.tipo === 'error' && <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />}
        {estado.tipo === 'ok' && (
          <>
            {estado.datos.elementos.length ? (
              <TablaOrganizadores
                filas={estado.datos.elementos}
                revocadas={revocadas}
                onRevocar={(d) => {
                  setFallo('');
                  setRevocada(d);
                }}
              />
            ) : (
              <SinOrganizadores revocadas={revocadas} />
            )}
            <Paginacion
              {...estado.datos}
              mostrados={estado.datos.elementos.length}
              onCambiar={(desplazamiento) => {
                const f = { ...filtros, desplazamiento };
                setFiltros(f);
                window.history.replaceState(window.history.state, '', urlDeOrganizadores(f));
              }}
            />
          </>
        )}
      </section>
      <Dialogo abierto={elegida !== null} titulo="¿Designar como organizador?" onCerrar={cerrar}>
        <p>{elegida && `${nombreCuenta(elegida)} podrá convocar quedadas, editarlas, cancelarlas y ver quién se apunta a las suyas. También podrá crear rutas en la biblioteca.`}</p>
        {fallo && (
          <p className="error-message" role="alert">
            {fallo}
          </p>
        )}
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={cerrar} disabled={enviando}>
            Volver
          </button>
          <button type="button" className="button" disabled={enviando} onClick={() => elegida && void confirmar(designar(elegida.id), (d) => `${d.cuenta.nombre} ya puede organizar quedadas.`)}>
            {enviando ? 'Guardando…' : 'Designar'}
          </button>
        </div>
      </Dialogo>
      {revocada && <DialogoMotivo titulo="¿Revocar esta designación?" explicacion={explicaRevocar(revocada)} ayuda="Solo lo ve la administración." boton="Revocar" enviando={enviando} fallo={fallo} onCerrar={cerrar} onConfirmar={(motivo) => void confirmar(revocar(revocada.id, motivo), (d) => `${d.cuenta.nombre} ya no puede organizar quedadas.`)} />}
    </div>
  );
}
