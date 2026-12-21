/**
 * Cuentas de corredor en el panel (feature 013, US8, FR-034): búsqueda por nombre, apellidos o
 * correo, filtros de estado y verificación y paginación en la API (nunca se cargan todas).
 *
 * Feature 014 · US10 (decisión P22): «Crear cuenta e invitar» para quien no se registra por sí
 * mismo. Si el correo ya tiene cuenta, el diálogo lo dice y enlaza a su ficha (FR-042).
 */
import { useEffect, useState } from 'react';
import { MailPlus, Search, Users } from 'lucide-react';
import Campo from '@/area/componentes/Campo';
import Dialogo from '@/area/componentes/Dialogo';
import { campoDelMensaje, erroresDe, primerCampoConError, validarCorreo, validarTexto } from '@/area/lib/validacion';
import { consulta, invitarCuenta, POR_PAGINA, type CuentaPanel, type CuentaPanelFicha, type EstadoCuenta, type Invitar, type Pagina } from './lib/api';
import { claseEstado, ESTADOS_CUENTA, fechaHora, nombreCuenta } from './lib/formato';
import { ErrorCarga, Paginacion, parametrosIniciales, useDatosPanel } from './comun';

export type FiltrosCuentas = {
  q: string;
  estado: '' | EstadoCuenta;
  verificada: '' | 'true' | 'false';
};

const ESPERA_BUSQUEDA = 300;

export function filtrosDe(p: URLSearchParams): FiltrosCuentas {
  const estado = p.get('estado');
  const verificada = p.get('verificada');
  return {
    q: (p.get('q') ?? '').slice(0, 100),
    estado: estado === 'activa' || estado === 'suspendida' || estado === 'baja' ? estado : '',
    verificada: verificada === 'true' || verificada === 'false' ? verificada : '',
  };
}

export function FiltrosLista({ filtros, onCambiar }: { filtros: FiltrosCuentas; onCambiar: (f: FiltrosCuentas) => void }) {
  return (
    <form className="admin-list-filters area-admin-filtros" role="search" onSubmit={(e) => e.preventDefault()}>
      <div className="admin-search">
        <Search size={18} aria-hidden="true" />
        <input type="search" aria-label="Buscar cuentas" placeholder="Nombre, apellidos o correo" maxLength={100} value={filtros.q} onChange={(e) => onCambiar({ ...filtros, q: e.target.value })} />
      </div>
      <select
        aria-label="Filtrar por estado"
        value={filtros.estado}
        onChange={(e) =>
          onCambiar({
            ...filtros,
            estado: e.target.value as FiltrosCuentas['estado'],
          })
        }
      >
        <option value="">Todos los estados</option>
        <option value="activa">Activas</option>
        <option value="suspendida">Suspendidas</option>
        <option value="baja">Dadas de baja</option>
      </select>
      <select
        aria-label="Filtrar por verificación"
        value={filtros.verificada}
        onChange={(e) =>
          onCambiar({
            ...filtros,
            verificada: e.target.value as FiltrosCuentas['verificada'],
          })
        }
      >
        <option value="">Verificadas y sin verificar</option>
        <option value="true">Correo verificado</option>
        <option value="false">Sin verificar</option>
      </select>
    </form>
  );
}

export function TablaCuentas({ pagina, filtrando, onPagina }: { pagina: Pagina<CuentaPanel>; filtrando: boolean; onPagina: (desplazamiento: number) => void }) {
  return (
    <>
      <div className="admin-table-wrap">
        {pagina.elementos.length > 0 && (
          <table className="admin-table">
            <thead>
              <tr>
                <th scope="col">Cuenta</th>
                <th scope="col">Estado</th>
                <th scope="col">Alta</th>
                <th scope="col">Último acceso</th>
              </tr>
            </thead>
            <tbody>
              {pagina.elementos.map((c) => (
                <tr key={c.id}>
                  <td>
                    <a className="area-admin-nombre" href={`/admin/area-penasagra/cuentas/${c.id}`}>
                      <strong>{nombreCuenta(c)}</strong>
                    </a>
                    <small className="area-admin-correo-fila">{c.correo}</small>
                  </td>
                  <td>
                    <span className={`status-pill ${claseEstado(c.estado)}`}>{ESTADOS_CUENTA[c.estado]}</span>
                    <small>{c.invitacion_pendiente ? INVITACION_PENDIENTE : c.verificada ? 'Correo verificado' : 'Sin verificar'}</small>
                  </td>
                  <td>{fechaHora(c.creado_en)}</td>
                  <td>{fechaHora(c.ultimo_acceso_en)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {!pagina.elementos.length && (
          <div className="admin-empty">
            <Users size={30} aria-hidden="true" />
            <h3>{filtrando ? 'No hay cuentas que coincidan.' : 'Todavía no hay cuentas.'}</h3>
            <p>{filtrando ? 'Cambia la búsqueda o los filtros.' : 'Las cuentas aparecerán aquí cuando alguien se registre en el Área Peñasagra.'}</p>
          </div>
        )}
      </div>
      <Paginacion total={pagina.total} limite={pagina.limite} desplazamiento={pagina.desplazamiento} mostrados={pagina.elementos.length} onCambiar={onPagina} />
    </>
  );
}

// ── Crear cuenta e invitar (feature 014, US10, decisión P22) ─────────────────────────────

export const INVITACION_PENDIENTE = 'Invitación pendiente';
export type CampoInvitar = keyof Invitar;
export type ErroresInvitar = Partial<Record<CampoInvitar, string>>;
export const INVITAR_INICIAL: Invitar = { nombre: '', apellidos: '', correo: '' };
const ORDEN_INVITAR: readonly CampoInvitar[] = ['nombre', 'apellidos', 'correo'];
const CLAVES_INVITAR: Record<CampoInvitar, RegExp> = { nombre: /«nombre»/, apellidos: /«apellidos»/, correo: /«correo»/ };
export const TEXTO_INVITAR =
  'Para quien no se registra por sí mismo. Le llegará un correo con un enlace, válido durante 7 días, para elegir su contraseña y aceptar las condiciones. Hasta entonces no podrá entrar, pero ya puedes registrar su anualidad.';

/** Las mismas reglas que el servidor: nombre hasta 80 caracteres, apellidos hasta 120 y correo válido. */
export function validarInvitar(d: Invitar): ErroresInvitar {
  return erroresDe({ nombre: validarTexto(d.nombre, 80, 'nombre'), apellidos: validarTexto(d.apellidos, 120, 'apellidos'), correo: validarCorreo(d.correo) }) as ErroresInvitar;
}

type FormularioInvitar = { tipo: 'formulario'; errores: ErroresInvitar; error: string | null; existente: number | null };
export type FaseInvitar = FormularioInvitar | { tipo: 'hecho'; cuenta: CuentaPanelFicha };
export const FORMULARIO_INVITAR: FormularioInvitar = { tipo: 'formulario', errores: {}, error: null, existente: null };
const ID_HECHO = 'invitar-ficha';

type PropsInvitar = {
  abierto: boolean;
  datos: Invitar;
  fase: FaseInvitar;
  enviando: boolean;
  onCambio: (d: Invitar) => void;
  onEnviar: () => void;
  onCerrar: () => void;
};

export function DialogoInvitar({ abierto, datos, fase, enviando, onCambio, onEnviar, onCerrar }: PropsInvitar) {
  if (fase.tipo === 'hecho') {
    const ficha = `/admin/area-penasagra/cuentas/${fase.cuenta.id}`;
    return (
      <Dialogo abierto={abierto} titulo="Cuenta creada" onCerrar={onCerrar}>
        <div role="status">
          <p>Hemos enviado la invitación a {fase.cuenta.correo}. El enlace vale durante 7 días.</p>
          <p>Puedes registrar su anualidad ya, sin esperar a que active la cuenta.</p>
        </div>
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={onCerrar}>
            Cerrar
          </button>
          <a id={ID_HECHO} className="button" href={ficha}>
            Abrir la ficha
          </a>
        </div>
      </Dialogo>
    );
  }
  const campo = (c: CampoInvitar) => ({
    id: `invitar-${c}`,
    value: datos[c],
    error: fase.errores[c],
    onChange: (e: { target: { value: string } }) => onCambio({ ...datos, [c]: e.target.value }),
  });
  return (
    <Dialogo abierto={abierto} titulo="Crear cuenta e invitar" onCerrar={onCerrar}>
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          onEnviar();
        }}
      >
        <p>{TEXTO_INVITAR}</p>
        <Campo etiqueta="Nombre" autoComplete="off" maxLength={80} required {...campo('nombre')} />
        <Campo etiqueta="Apellidos" autoComplete="off" maxLength={120} required {...campo('apellidos')} />
        <Campo etiqueta="Correo" type="email" autoComplete="off" inputMode="email" maxLength={254} required {...campo('correo')} />
        {fase.error && (
          <div className="error-message area-admin-error" role="alert">
            <span>{fase.error}</span>
            {fase.existente !== null && <a href={`/admin/area-penasagra/cuentas/${fase.existente}`}>Abrir la ficha de esa cuenta</a>}
          </div>
        )}
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={onCerrar}>
            Cancelar
          </button>
          <button type="submit" className="button" disabled={enviando}>
            <MailPlus size={16} aria-hidden="true" /> {enviando ? 'Creando…' : 'Crear e invitar'}
          </button>
        </div>
      </form>
    </Dialogo>
  );
}

export default function Cuentas({ onSinSesion }: { onSinSesion: () => void }) {
  const [filtros, setFiltros] = useState<FiltrosCuentas>(() => filtrosDe(parametrosIniciales()));
  const [busqueda, setBusqueda] = useState(filtros.q);
  const [desplazamiento, setDesplazamiento] = useState(0);

  // La búsqueda espera a que se deje de escribir; los desplegables se aplican al momento. Un
  // cambio de búsqueda o de filtro vuelve a la primera página.
  useEffect(() => {
    const t = setTimeout(() => {
      const q = filtros.q.trim();
      if (q === busqueda) return;
      setBusqueda(q);
      setDesplazamiento(0);
    }, ESPERA_BUSQUEDA);
    return () => clearTimeout(t);
  }, [filtros.q, busqueda]);
  const cambiarFiltros = (f: FiltrosCuentas) => {
    if (f.estado !== filtros.estado || f.verificada !== filtros.verificada) setDesplazamiento(0);
    setFiltros(f);
  };

  const url =
    '/api/admin/area/cuentas' +
    consulta({
      q: busqueda,
      estado: filtros.estado,
      verificada: filtros.verificada,
      limite: POR_PAGINA,
      desplazamiento,
    });
  const { estado, cargar } = useDatosPanel<Pagina<CuentaPanel>>(url, onSinSesion);
  const filtrando = Boolean(busqueda || filtros.estado || filtros.verificada);
  const [invitar, setInvitar] = useState<{ abierto: boolean; datos: Invitar; fase: FaseInvitar; enviando: boolean }>({ abierto: false, datos: INVITAR_INICIAL, fase: FORMULARIO_INVITAR, enviando: false });

  const enfocarInvitar = (errores: ErroresInvitar) => {
    const campo = primerCampoConError(ORDEN_INVITAR, errores);
    if (campo) document.getElementById(`invitar-${campo}`)?.focus();
  };

  async function crearEInvitar() {
    if (invitar.enviando) return;
    const errores = validarInvitar(invitar.datos);
    if (Object.keys(errores).length) {
      setInvitar((i) => ({ ...i, fase: { ...FORMULARIO_INVITAR, errores } }));
      return enfocarInvitar(errores);
    }
    setInvitar((i) => ({ ...i, enviando: true }));
    const r = await invitarCuenta(invitar.datos);
    if (r.tipo === 'ok') {
      setInvitar((i) => ({ ...i, enviando: false, fase: { tipo: 'hecho', cuenta: r.datos } }));
      // El formulario desaparece: el foco pasa a «Abrir la ficha», el siguiente paso habitual.
      requestAnimationFrame(() => document.getElementById(ID_HECHO)?.focus());
      void cargar();
      return;
    }
    if (r.tipo === 'sin_sesion') return onSinSesion();
    const mensaje = 'mensaje' in r ? r.mensaje : 'No se ha podido crear la cuenta.';
    const campo = r.tipo === 'error' ? campoDelMensaje(mensaje, CLAVES_INVITAR) : null;
    const fase: FormularioInvitar = campo
      ? { ...FORMULARIO_INVITAR, errores: { [campo]: mensaje } }
      : { ...FORMULARIO_INVITAR, error: mensaje, existente: r.tipo === 'existe' ? r.cuenta_id : null };
    setInvitar((i) => ({ ...i, enviando: false, fase }));
    if (campo) enfocarInvitar(fase.errores);
  }

  return (
    <section className="admin-card" aria-busy={estado.tipo === 'carga'}>
      <div className="admin-card-head area-admin-cabecera-lista">
        <h3>Cuentas</h3>
        <button type="button" className="button" onClick={() => setInvitar({ abierto: true, datos: INVITAR_INICIAL, fase: FORMULARIO_INVITAR, enviando: false })}>
          <MailPlus size={16} aria-hidden="true" /> Crear cuenta e invitar
        </button>
      </div>
      <FiltrosLista filtros={filtros} onCambiar={cambiarFiltros} />
      {estado.tipo === 'carga' ? (
        <p className="area-admin-cargando" role="status">
          Cargando cuentas…
        </p>
      ) : estado.tipo === 'error' ? (
        <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
      ) : (
        <TablaCuentas pagina={estado.datos} filtrando={filtrando} onPagina={setDesplazamiento} />
      )}
      <DialogoInvitar
        abierto={invitar.abierto}
        datos={invitar.datos}
        fase={invitar.fase}
        enviando={invitar.enviando}
        onCambio={(datos) => setInvitar((i) => ({ ...i, datos }))}
        onEnviar={() => void crearEInvitar()}
        onCerrar={() => {
          if (!invitar.enviando) setInvitar((i) => ({ ...i, abierto: false }));
        }}
      />
    </section>
  );
}
