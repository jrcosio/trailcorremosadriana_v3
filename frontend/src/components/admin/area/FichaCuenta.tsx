/**
 * Ficha de una cuenta en el panel (feature 013, US8, FR-035–FR-037): datos, estado, verificación,
 * sesiones abiertas y últimas acciones auditadas, nunca la contraseña ni los enlaces. Suspender y
 * reactivar piden motivo y confirmación y envían la versión leída: si otra persona la cambió, la
 * API responde 409 y no se pisa nada.
 */
import { useEffect, useRef, useState, type Ref } from 'react';
import { ChevronLeft, History, MailPlus, RotateCw, ShieldCheck, UserCheck, UserX } from 'lucide-react';
import Dialogo from '@/area/componentes/Dialogo';
import { Ayuda, descritoPor } from '@/area/componentes/Campo';
import { enviarPanel, type CuentaPanelFicha, type RegistroAuditoria } from './lib/api';
import { claseEstado, errorMotivo, ESTADOS_CUENTA, fechaHora, MOTIVO_MAX, nombreAccion } from './lib/formato';
import { Cargando, ErrorCarga, useDatosPanel } from './comun';

export type AccionCuenta = 'suspender' | 'reactivar' | 'reenviar';
type Aviso = { tipo: 'ok' | 'error'; texto: string; recargar?: boolean };

const sinIndicar = (v: string | null | undefined) => v || 'Sin indicar';

export function sesionesTexto(n: number): string {
  return n === 0 ? 'Ninguna sesión abierta' : n === 1 ? '1 sesión abierta' : `${n} sesiones abiertas`;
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
    ['Condiciones', c.condiciones_version === 'pendiente' ? 'Pendientes de aprobación por la asociación' : `Versión ${c.condiciones_version}, aceptada el ${fechaHora(c.condiciones_aceptadas_en)}`],
    ['Alta', fechaHora(c.creado_en)],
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
              {conEntidad && <td>{a.entidad === 'cuenta' ? <a href={`/admin/area-penasagra/cuentas/${a.entidad_id}`}>Cuenta n.º {a.entidad_id}</a> : `${a.entidad} ${a.entidad_id}`}</td>}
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
      {c.estado === 'suspendida' && (
        <p>
          Suspendida el {fechaHora(c.suspendida_en)}.{c.motivo_suspension && <> Motivo: «{c.motivo_suspension}».</>}
        </p>
      )}
      {c.estado === 'baja' && <p>Dada de baja el {fechaHora(c.baja_en)}. Una cuenta dada de baja no admite acciones.</p>}
      {c.estado === 'activa' && <p>{c.verificada ? 'Puede entrar en el Área Peñasagra.' : 'Puede entrar, pero aún no ha confirmado su correo.'}</p>}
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
      {c.estado === 'activa' && !c.verificada && (
        <button type="button" className="button secondary" onClick={() => onAccion('reenviar')}>
          <MailPlus size={17} aria-hidden="true" /> Reenviar verificación
        </button>
      )}
    </aside>
  );
}

const TEXTOS_ACCION: Record<AccionCuenta, { titulo: string; boton: string; hecho: string }> = {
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
};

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
  const nombre = `${c.nombre} ${c.apellidos}`.trim();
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
        {accion !== 'reenviar' && (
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
        {accion === 'reenviar' && error && (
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
  refAviso,
}: {
  c: CuentaPanelFicha;
  aviso: Aviso | null;
  onAccion: (a: AccionCuenta) => void;
  onRecargar: () => void;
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
      <h2 className="area-admin-titulo-ficha">
        {c.nombre} {c.apellidos}
      </h2>
      <div className="admin-editor area-admin-ficha">
        <div className="area-admin-columna">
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
    if (accion !== 'reenviar') {
      const e = errorMotivo(motivo);
      setError(e);
      if (e) {
        document.getElementById('motivo-accion')?.focus();
        return;
      }
    }
    setEnviando(true);
    const url = `/api/admin/area/cuentas/${c.id}/${accion === 'reenviar' ? 'reenviar-verificacion' : accion}`;
    const r =
      accion === 'reenviar'
        ? await enviarPanel<{ ok: boolean }>(url)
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
        refAviso={refAviso}
      />
      <DialogoAccion accion={accion} c={c} motivo={motivo} error={error} enviando={enviando} onMotivo={setMotivo} onConfirmar={() => void confirmar()} onCerrar={cerrar} />
    </>
  );
}
