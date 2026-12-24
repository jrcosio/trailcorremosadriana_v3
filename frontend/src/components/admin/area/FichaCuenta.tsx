/**
 * Ficha de una cuenta en el panel (feature 013, US8, FR-035–FR-037): datos, estado, verificación,
 * sesiones abiertas y últimas acciones auditadas, nunca la contraseña ni los enlaces. Suspender y
 * reactivar piden motivo y confirmación y envían la versión leída: si otra persona la cambió, la
 * API responde 409 y no se pisa nada.
 *
 * Feature 014 · US10 (decisión P22): una cuenta creada desde el panel muestra «Invitación
 * pendiente» hasta que la persona la activa, y ofrece «Reenviar invitación» en lugar de reenviar la
 * verificación.
 */
import { useEffect, useRef, useState, type Ref } from 'react';
import { CalendarPlus, ChevronLeft, History, MailPlus, RotateCw, ShieldCheck, UserCheck, UserX } from 'lucide-react';
import Dialogo from '@/area/componentes/Dialogo';
import { Ayuda, descritoPor } from '@/area/componentes/Campo';
import { fechaHoraPeninsular, numeroSocio } from '@/area/lib/formato';
import { primerCampoConError } from '@/area/lib/validacion';
import { enviarPanel, type CuentaPanelFicha, type RegistroAuditoria, type SocioFicha } from './lib/api';
import { rutaCampana, rutaPedido, urlDePedidos } from './lib/articulos';
import { rutaEmpresa } from './lib/ventajas';
import { rutaVinculo } from './lib/vinculaciones';
import { claseEstado, claseMembresia, errorMotivo, ESTADOS_CUENTA, ESTADOS_MEMBRESIA, fechaHora, MOTIVO_MAX, nombreAccion, nombreCuenta } from './lib/formato';
import { Cargando, ErrorCarga, useDatosPanel } from './comun';
import { INVITACION_PENDIENTE } from './Cuentas';
import { ALTA_INICIAL, campoDeError, cuerpoAlta, FormularioAnualidad, hoyPeninsular, ORDEN_ALTA, validarAlta, type CampoAlta, type DatosAlta, type ErroresAlta } from './FormularioAnualidad';

export type AccionCuenta = 'suspender' | 'reactivar' | 'reenviar' | 'reenviar_invitacion';
type Aviso = { tipo: 'ok' | 'error'; texto: string; recargar?: boolean };

const sinIndicar = (v: string | null | undefined) => v || 'Sin indicar';
export const TEXTO_PENDIENTE = 'Creada desde el panel: aún no ha elegido su contraseña ni aceptado las condiciones, así que no puede entrar hasta que abra el enlace de la invitación.';

export function sesionesTexto(n: number): string {
  return n === 0 ? 'Ninguna sesión abierta' : n === 1 ? '1 sesión abierta' : `${n} sesiones abiertas`;
}

/** Las condiciones en palabras: pendientes de aprobación, sin aceptar (invitada) o la versión aceptada. */
export function condicionesTexto(c: Pick<CuentaPanelFicha, 'condiciones_version' | 'condiciones_aceptadas_en'>): string {
  if (c.condiciones_version === null) return 'Sin aceptar: la invitación está pendiente';
  if (c.condiciones_version === 'pendiente') return 'Pendientes de aprobación por la asociación';
  return `Versión ${c.condiciones_version}, aceptada el ${fechaHora(c.condiciones_aceptadas_en)}`;
}

export function DatosCuenta({ c }: { c: CuentaPanelFicha }) {
  const filas: [string, string][] = [
    ['Correo', c.correo],
    ['Verificación del correo', c.correo_verificado_en ? `Verificado el ${fechaHora(c.correo_verificado_en)}` : 'Sin verificar'],
    ['Teléfono', sinIndicar(c.telefono)],
    ['Talla de camiseta', sinIndicar(c.talla_camiseta)],
    ['Talla de sudadera', sinIndicar(c.talla_sudadera)],
    ['Comunicaciones', c.acepta_comunicaciones ? 'Acepta recibirlas' : 'No las acepta'],
    ['Figurar en listados', c.visible_en_listados ? 'Sí' : 'No'],
    ['Condiciones', condicionesTexto(c)],
    ['Alta', c.invitada_en ? `${fechaHora(c.creado_en)}, creada desde el panel por ${c.invitada_por ?? 'un administrador'}` : fechaHora(c.creado_en)],
    ['Último acceso', fechaHora(c.ultimo_acceso_en)],
    ['Sesiones', sesionesTexto(c.sesiones_activas)],
  ];
  return (
    <section className="admin-card">
      <h3>Datos de la cuenta</h3>
      <dl className="area-admin-datos">
        {filas.map(([t, v]) => (
          <div key={t}>
            <dt>{t}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

/**
 * Bloque «Membresía» de la ficha de la cuenta (feature 014, US1): estado, número con enlace a la
 * ficha del socio y «Registrar anualidad» si la cuenta está activa.
 */
export function MembresiaDeCuenta({ c, onRegistrar }: { c: CuentaPanelFicha; onRegistrar?: () => void }) {
  const m = c.membresia;
  const numero = m.numero !== null ? numeroSocio(m.numero) : null;
  return (
    <section className="admin-card area-admin-membresia">
      <div className="admin-card-head">
        <h3>Membresía</h3>
        <span className={`status-pill ${claseMembresia(m.estado)}`}>{ESTADOS_MEMBRESIA[m.estado]}</span>
      </div>
      {numero && m.socio_id !== null ? (
        <p>
          Socio n.º {numero}. <a href={`/admin/area-penasagra/socios/${m.socio_id}`}>Ver socio n.º {numero}</a>
        </p>
      ) : (
        <p>Esta cuenta aún no es socia: lo será con su primera anualidad.</p>
      )}
      {m.vigente_hasta && <p>Vigente hasta el {fechaHoraPeninsular(m.vigente_hasta)}.</p>}
      {/* Feature 015 · US7: el historial completo de pagos de la cuenta, también tras la baja. */}
      <p>
        <a href={`/admin/area-penasagra/pagos?cuenta=${c.id}`}>Ver pagos de esta cuenta</a>
      </p>
      {/* Feature 022 (FR-032). */}
      <p>
        <a href={urlDePedidos({ cuenta: String(c.id) })}>Ver pedidos de esta cuenta</a>
      </p>
      {c.estado === 'activa' ? (
        onRegistrar && (
          <button type="button" className="button" onClick={onRegistrar}>
            <CalendarPlus size={17} aria-hidden="true" /> Registrar anualidad
          </button>
        )
      ) : (
        <p>Solo se registran anualidades de cuentas activas.</p>
      )}
    </section>
  );
}

/** Sobre qué es una acción, enlazado a su ficha si la tiene. */
function SobreQue({ a }: { a: RegistroAuditoria }) {
  const { entidad, entidad_id: id } = a;
  if (entidad === 'cuenta') return <a href={`/admin/area-penasagra/cuentas/${id}`}>Cuenta n.º {id}</a>;
  if (entidad === 'socio') return <a href={`/admin/area-penasagra/socios/${id}`}>Ficha de socio {id}</a>;
  if (entidad === 'empresa') return <a href={rutaEmpresa(id)}>Empresa {id}</a>;
  // Una ventaja se abre dentro de su empresa, que consta en los datos de la acción (feature 018).
  if (entidad === 'ventaja' && typeof a.datos.empresa === 'number') return <a href={`${rutaEmpresa(a.datos.empresa)}/${id}`}>Ventaja {id}</a>;
  // Feature 019: tras la baja de la cuenta la solicitud ya no existe, y su ficha lo dice.
  if (entidad === 'solicitud_vinculo') return <a href={rutaVinculo(id)}>Vinculación {id}</a>;
  // Feature 022: un artículo se gestiona en su campaña, que consta en los datos de la acción.
  if (entidad === 'campana') return <a href={rutaCampana(id)}>Campaña {id}</a>;
  if (entidad === 'articulo') return typeof a.datos.campana_id === 'number' ? <a href={rutaCampana(a.datos.campana_id)}>Artículo {id}</a> : `Artículo ${id}`;
  if (entidad === 'pedido') return <a href={rutaPedido(id)}>Pedido n.º {id}</a>;
  // Feature 025: la restauración afecta a toda la base, no a una ficha.
  if (entidad === 'copia') return 'Toda la base';
  return `${entidad} ${id}`;
}

export function TablaAuditoria({ filas, etiqueta, conEntidad = false }: { filas: RegistroAuditoria[]; etiqueta: string; conEntidad?: boolean }) {
  // La tabla se desplaza en horizontal en pantallas estrechas: la zona se puede enfocar para
  // recorrerla con el teclado aunque sus filas no tengan enlaces (WCAG 2.1.1, axe
  // `scrollable-region-focusable`).
  return (
    <div className="admin-table-wrap" role="region" aria-label={etiqueta} tabIndex={0}>
      <table className="admin-table area-admin-auditoria">
        <thead>
          <tr>
            <th scope="col">Fecha</th>
            <th scope="col">Acción</th>
            {conEntidad && <th scope="col">Sobre</th>}
            <th scope="col">Quién</th>
            <th scope="col">Motivo</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((a) => (
            <tr key={a.id}>
              <td>{fechaHora(a.creado_en)}</td>
              <td>
                <strong>{nombreAccion(a.accion)}</strong>
              </td>
              {conEntidad && (
                <td>
                  <SobreQue a={a} />
                </td>
              )}
              <td>{a.actor}</td>
              <td>{a.motivo || '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function UltimasAcciones({ c }: { c: CuentaPanelFicha }) {
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Últimas acciones</h3>
        <a className="text-link" href={`/admin/area-penasagra/auditoria?entidad=cuenta&entidad_id=${c.id}`}>
          <History size={15} aria-hidden="true" /> Ver toda la auditoría
        </a>
      </div>
      {c.ultimas_acciones.length ? <TablaAuditoria filas={c.ultimas_acciones} etiqueta="Últimas acciones de la cuenta" /> : <p>Sin acciones registradas.</p>}
    </section>
  );
}

export function EstadoCuenta({ c, onAccion }: { c: CuentaPanelFicha; onAccion: (a: AccionCuenta) => void }) {
  return (
    <aside className="admin-card publish-card area-admin-estado">
      <h3>Estado de la cuenta</h3>
      <span className={`status-pill ${claseEstado(c.estado)}`}>{ESTADOS_CUENTA[c.estado]}</span>
      {c.invitacion_pendiente && c.estado !== 'baja' && <span className="status-pill area-admin-invitada">{INVITACION_PENDIENTE}</span>}
      {c.estado === 'suspendida' && (
        <p>
          Suspendida el {fechaHora(c.suspendida_en)}.{c.motivo_suspension && <> Motivo: «{c.motivo_suspension}».</>}
        </p>
      )}
      {c.estado === 'baja' && <p>Dada de baja el {fechaHora(c.baja_en)}. Una cuenta dada de baja no admite acciones.</p>}
      {c.estado === 'activa' && <p>{c.invitacion_pendiente ? TEXTO_PENDIENTE : c.verificada ? 'Puede entrar en el Área Peñasagra.' : 'Puede entrar, pero aún no ha confirmado su correo.'}</p>}
      {c.estado === 'activa' && (
        <button type="button" className="button" onClick={() => onAccion('suspender')}>
          <UserX size={17} aria-hidden="true" /> Suspender cuenta
        </button>
      )}
      {c.estado === 'suspendida' && (
        <button type="button" className="button" onClick={() => onAccion('reactivar')}>
          <UserCheck size={17} aria-hidden="true" /> Reactivar cuenta
        </button>
      )}
      {c.estado === 'activa' && c.invitacion_pendiente && (
        <button type="button" className="button secondary" onClick={() => onAccion('reenviar_invitacion')}>
          <MailPlus size={17} aria-hidden="true" /> Reenviar invitación
        </button>
      )}
      {c.estado === 'activa' && !c.verificada && !c.invitacion_pendiente && (
        <button type="button" className="button secondary" onClick={() => onAccion('reenviar')}>
          <MailPlus size={17} aria-hidden="true" /> Reenviar verificación
        </button>
      )}
    </aside>
  );
}

export const TEXTOS_ACCION: Record<AccionCuenta, { titulo: string; boton: string; hecho: string }> = {
  suspender: {
    titulo: '¿Suspender esta cuenta?',
    boton: 'Suspender cuenta',
    hecho: 'Cuenta suspendida. Sus sesiones abiertas se han cerrado.',
  },
  reactivar: {
    titulo: '¿Reactivar esta cuenta?',
    boton: 'Reactivar cuenta',
    hecho: 'Cuenta reactivada. Ya puede volver a entrar.',
  },
  reenviar: {
    titulo: '¿Reenviar la verificación?',
    boton: 'Reenviar enlace',
    hecho: 'Se ha enviado un enlace de verificación nuevo.',
  },
  reenviar_invitacion: {
    titulo: '¿Reenviar la invitación?',
    boton: 'Reenviar invitación',
    hecho: 'Se ha enviado una invitación nueva. El enlace anterior ya no vale.',
  },
};

/** Sin motivo: reenviar un enlace no cambia el estado de la cuenta. */
const SIN_MOTIVO: readonly AccionCuenta[] = ['reenviar', 'reenviar_invitacion'];

type PropsDialogo = {
  accion: AccionCuenta | null;
  c: CuentaPanelFicha;
  motivo: string;
  error: string | null;
  enviando: boolean;
  onMotivo: (m: string) => void;
  onConfirmar: () => void;
  onCerrar: () => void;
};

export function DialogoAccion({ accion, c, motivo, error, enviando, onMotivo, onConfirmar, onCerrar }: PropsDialogo) {
  const textos = accion ? TEXTOS_ACCION[accion] : null;
  const nombre = nombreCuenta(c);
  return (
    <Dialogo abierto={accion !== null} titulo={textos?.titulo ?? ''} onCerrar={onCerrar}>
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          onConfirmar();
        }}
      >
        {accion === 'suspender' && (
          <p>
            {nombre} no podrá entrar en el Área Peñasagra. {c.sesiones_activas ? `Se cerrarán sus sesiones abiertas (${c.sesiones_activas}).` : 'No tiene sesiones abiertas.'}
          </p>
        )}
        {accion === 'reactivar' && <p>{nombre} podrá volver a entrar con su contraseña.</p>}
        {accion === 'reenviar' && <p>Se enviará un enlace nuevo a {c.correo}. El enlace anterior dejará de valer.</p>}
        {accion === 'reenviar_invitacion' && <p>Se enviará a {c.correo} un enlace nuevo, válido durante 7 días, para elegir su contraseña y aceptar las condiciones. El enlace anterior dejará de valer.</p>}
        {accion && !SIN_MOTIVO.includes(accion) && (
          <div className="area-campo">
            <label htmlFor="motivo-accion">Motivo</label>
            <textarea
              id="motivo-accion"
              rows={3}
              maxLength={MOTIVO_MAX}
              required
              value={motivo}
              aria-invalid={error ? true : undefined}
              aria-describedby={descritoPor('motivo-accion', true, Boolean(error))}
              onChange={(e) => onMotivo(e.target.value)}
            />
            <Ayuda id="motivo-accion" ayuda="Queda en el registro de auditoría junto a tu usuario." error={error} />
          </div>
        )}
        {accion && SIN_MOTIVO.includes(accion) && error && (
          <p className="error-message" role="alert">
            {error}
          </p>
        )}
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={onCerrar}>
            Cancelar
          </button>
          <button type="submit" className="button" disabled={enviando}>
            {textos?.boton}
          </button>
        </div>
      </form>
    </Dialogo>
  );
}

export function VistaFicha({
  c,
  aviso,
  onAccion,
  onRecargar,
  onRegistrar,
  refAviso,
}: {
  c: CuentaPanelFicha;
  aviso: Aviso | null;
  onAccion: (a: AccionCuenta) => void;
  onRecargar: () => void;
  onRegistrar?: () => void;
  refAviso?: Ref<HTMLDivElement>;
}) {
  return (
    <>
      <a href="/admin/area-penasagra/cuentas" className="back-link">
        <ChevronLeft size={17} aria-hidden="true" /> Volver a las cuentas
      </a>
      <div ref={refAviso} tabIndex={-1} className="area-admin-aviso-accion">
        {aviso?.tipo === 'ok' && (
          <p className="success-message" role="status">
            <ShieldCheck size={16} aria-hidden="true" /> {aviso.texto}
          </p>
        )}
        {aviso?.tipo === 'error' && (
          <div className="error-message area-admin-error" role="alert">
            <span>{aviso.texto}</span>
            {aviso.recargar && (
              <button type="button" className="button secondary" onClick={onRecargar}>
                <RotateCw size={16} aria-hidden="true" /> Recargar la ficha
              </button>
            )}
          </div>
        )}
      </div>
      <h2 className="area-admin-titulo-ficha">{nombreCuenta(c)}</h2>
      <div className="admin-editor area-admin-ficha">
        <div className="area-admin-columna">
          <MembresiaDeCuenta c={c} onRegistrar={onRegistrar} />
          <DatosCuenta c={c} />
          <UltimasAcciones c={c} />
        </div>
        <EstadoCuenta c={c} onAccion={onAccion} />
      </div>
    </>
  );
}

export default function FichaCuenta({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const valido = /^[1-9][0-9]{0,9}$/.test(id);
  const { estado, setEstado, cargar } = useDatosPanel<CuentaPanelFicha>(valido ? `/api/admin/area/cuentas/${id}` : '/api/admin/area/cuentas/0', onSinSesion);
  const [accion, setAccion] = useState<AccionCuenta | null>(null);
  const [motivo, setMotivo] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState<Aviso | null>(null);
  const refAviso = useRef<HTMLDivElement>(null);
  // Feature 014 (US1): alta manual o de cortesía.
  const [alta, setAlta] = useState<{ abierto: boolean; datos: DatosAlta; errores: ErroresAlta; error: string | null }>({ abierto: false, datos: ALTA_INICIAL, errores: {}, error: null });

  // Tras una acción, el botón que abrió el diálogo puede haber desaparecido: el foco va al aviso.
  useEffect(() => {
    if (aviso) refAviso.current?.focus();
  }, [aviso]);

  if (estado.tipo === 'carga') return <Cargando texto="Cargando la ficha…" />;
  if (estado.tipo === 'error')
    return estado.noExiste ? (
      <section className="admin-card">
        <h2>La cuenta no existe.</h2>
        <a href="/admin/area-penasagra/cuentas">Volver a las cuentas</a>
      </section>
    ) : (
      <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
    );
  const c = estado.datos;

  const abrir = (a: AccionCuenta) => {
    setAccion(a);
    setMotivo('');
    setError(null);
    setAviso(null);
  };
  const cerrar = () => {
    if (!enviando) setAccion(null);
  };

  async function confirmar() {
    if (!accion) return;
    if (!SIN_MOTIVO.includes(accion)) {
      const e = errorMotivo(motivo);
      setError(e);
      if (e) {
        document.getElementById('motivo-accion')?.focus();
        return;
      }
    }
    setEnviando(true);
    const ruta = { reenviar: 'reenviar-verificacion', reenviar_invitacion: 'reenviar-invitacion', suspender: 'suspender', reactivar: 'reactivar' }[accion];
    const url = `/api/admin/area/cuentas/${c.id}/${ruta}`;
    const r =
      accion === 'reenviar'
        ? await enviarPanel<{ ok: boolean }>(url)
        : accion === 'reenviar_invitacion'
          ? await enviarPanel<CuentaPanelFicha>(url)
          : await enviarPanel<CuentaPanelFicha>(url, {
              motivo: motivo.trim(),
              version: c.version,
            });
    setEnviando(false);
    if (r.tipo === 'ok') {
      setAccion(null);
      setAviso({ tipo: 'ok', texto: TEXTOS_ACCION[accion].hecho });
      if (accion === 'reenviar') void cargar();
      else setEstado({ tipo: 'ok', datos: r.datos as CuentaPanelFicha });
    } else if (r.tipo === 'sin_sesion') {
      onSinSesion();
    } else if (r.tipo === 'conflicto' || r.tipo === 'no_disponible') {
      // Otra persona cambió la cuenta (o ya no existe): no se pisa nada y se ofrece recargar.
      setAccion(null);
      setAviso({
        tipo: 'error',
        texto: r.tipo === 'conflicto' ? r.mensaje : 'La cuenta no existe.',
        recargar: true,
      });
    } else {
      setError(r.mensaje);
    }
  }

  const ID_CAMPO_ALTA: Record<CampoAlta, string> = { plan: 'alta-plan', origen: 'alta-origen-manual', medio: 'alta-medio', importe: 'alta-importe', motivo: 'alta-motivo', cobrado_el: 'alta-cobrado' };
  const enfocarAlta = (errores: ErroresAlta) => {
    const campo = primerCampoConError(ORDEN_ALTA, errores);
    // Los campos ya están en el diálogo: el error no los crea ni los quita.
    if (campo) document.getElementById(ID_CAMPO_ALTA[campo])?.focus();
  };

  async function registrar() {
    const errores = validarAlta(alta.datos, hoyPeninsular());
    if (Object.keys(errores).length) {
      setAlta((a) => ({ ...a, errores, error: null }));
      enfocarAlta(errores);
      return;
    }
    setEnviando(true);
    const r = await enviarPanel<SocioFicha>(`/api/admin/area/cuentas/${c.id}/anualidades`, cuerpoAlta(alta.datos, c.membresia.inicio_siguiente));
    setEnviando(false);
    if (r.tipo === 'ok') {
      setAlta({ abierto: false, datos: ALTA_INICIAL, errores: {}, error: null });
      setAviso({ tipo: 'ok', texto: `Anualidad registrada: socio n.º ${numeroSocio(r.datos.numero)}.` });
      void cargar();
    } else if (r.tipo === 'sin_sesion') {
      onSinSesion();
    } else if (r.tipo === 'conflicto') {
      // Otra alta, un doble envío o un vencimiento cambiaron el inicio (o la cuenta ya no está
      // activa): se recarga la ficha y se vuelve a confirmar con el inicio nuevo.
      setAlta((a) => ({ ...a, errores: {}, error: `${r.mensaje} Revisa la fecha y vuelve a confirmar.` }));
      void cargar();
    } else if (r.tipo === 'no_disponible') {
      setAlta((a) => ({ ...a, abierto: false }));
      setAviso({ tipo: 'error', texto: 'La cuenta no existe.', recargar: true });
    } else {
      const mensaje = 'mensaje' in r ? r.mensaje : 'No se ha podido registrar la anualidad.';
      const campo = r.tipo === 'error' ? campoDeError(mensaje) : null;
      if (campo) {
        const errores = { [campo]: mensaje } as ErroresAlta;
        setAlta((a) => ({ ...a, errores, error: null }));
        enfocarAlta(errores);
      } else setAlta((a) => ({ ...a, errores: {}, error: mensaje }));
    }
  }

  return (
    <>
      <VistaFicha
        c={c}
        aviso={aviso}
        onAccion={abrir}
        onRecargar={() => {
          setAviso(null);
          void cargar();
        }}
        onRegistrar={() => {
          setAviso(null);
          setAlta({ abierto: true, datos: ALTA_INICIAL, errores: {}, error: null });
        }}
        refAviso={refAviso}
      />
      <FormularioAnualidad
        abierto={alta.abierto}
        nombre={nombreCuenta(c)}
        datos={alta.datos}
        errores={alta.errores}
        inicio={c.membresia.inicio_siguiente}
        hoy={hoyPeninsular()}
        enviando={enviando}
        errorGeneral={alta.error}
        onCambio={(datos) => setAlta((a) => ({ ...a, datos }))}
        onEnviar={() => void registrar()}
        onCerrar={() => {
          if (!enviando) setAlta((a) => ({ ...a, abierto: false }));
        }}
      />
      <DialogoAccion accion={accion} c={c} motivo={motivo} error={error} enviando={enviando} onMotivo={setMotivo} onConfirmar={() => void confirmar()} onCerrar={cerrar} />
    </>
  );
}
