/**
 * Ficha del socio en el panel (feature 014, US1, US5, US6 y US9): datos, estado de la membresía,
 * número, modalidad, historial completo de anualidades con su origen en palabras (una anualidad
 * manual nunca figura como pago en línea, P15), últimas acciones auditadas y las acciones
 * suspender, reactivar, regenerar el carnet y revocar una anualidad, cada una con su motivo.
 * Nunca muestra el código del carnet ni su huella.
 *
 * Feature 016 · US8 y US10: la renovación automática con «Resincronizar» (`BloqueSuscripcion.tsx`), y
 * lo que le pasa al suspender, reactivar o revocar, antes de confirmarlo (FR-034, FR-039).
 *
 * Feature 017 · US6: el histórico de sus avisos y «Reenviar un aviso» (`BloqueAvisos.tsx`).
 */
import { useEffect, useRef, useState, type ReactNode, type Ref } from 'react';
import { Ban, ChevronLeft, History, QrCode, ShieldCheck, UserCheck, UserX } from 'lucide-react';
import Dialogo from '@/area/componentes/Dialogo';
import { Ayuda, descritoPor } from '@/area/componentes/Campo';
import { euros, fechaHoraPeninsular, numeroSocio } from '@/area/lib/formato';
import { enviarPanel, type AnualidadPanel, type Resincronizacion, type SocioFicha } from './lib/api';
import { urlDePedidos } from './lib/articulos';
import { claseMembresia, errorMotivo, ESTADOS_CUENTA, ESTADOS_MEMBRESIA, fechaHora, MOTIVO_MAX, ORIGENES, origenTexto } from './lib/formato';
import BloqueAvisos from './BloqueAvisos';
import BloqueSuscripcion, { renovacionEnMarcha, type Sincronizacion } from './BloqueSuscripcion';
import { Cargando, ErrorCarga, useDatosPanel } from './comun';
import { TablaAuditoria } from './FichaCuenta';

export type AccionSocio = 'suspender' | 'reactivar' | 'regenerar' | 'revocar';
type Aviso = { tipo: 'ok' | 'error'; texto: string };

/** Título, efecto que se avisa antes de confirmar, botón y mensaje tras hacerlo (FR-034, FR-035). */
export const TEXTOS_ACCION_SOCIO: Record<AccionSocio, { titulo: string; efecto: string; boton: string; hecho: string }> = {
  suspender: {
    titulo: '¿Suspender esta membresía?',
    efecto: 'El carnet dejará de valer al instante: el verificador dirá «Membresía no activa». Las anualidades no cambian.',
    boton: 'Suspender membresía',
    hecho: 'Membresía suspendida. El carnet ya no es válido.',
  },
  reactivar: {
    titulo: '¿Reactivar esta membresía?',
    efecto: 'El carnet volverá a valer si hay una anualidad en vigor. No se crea ninguna anualidad ni equivale a un pago.',
    boton: 'Reactivar membresía',
    hecho: 'Membresía reactivada.',
  },
  regenerar: {
    titulo: '¿Regenerar el carnet?',
    efecto: 'El carnet actual dejará de valer al instante y el socio verá un código QR nuevo en su área. La membresía no cambia.',
    boton: 'Regenerar carnet',
    hecho: 'Carnet regenerado. El código QR anterior ya no es válido.',
  },
  // US9 (FR-009, FR-036): la anualidad deja de contar, pero nunca se borra ni cambia de fechas.
  revocar: {
    titulo: '¿Revocar esta anualidad?',
    efecto:
      'Dejará de contar al instante para el estado y la vigencia de la membresía, y seguirá en el historial marcada como revocada. Las demás anualidades no cambian de fechas. No se puede deshacer.',
    boton: 'Revocar anualidad',
    hecho: 'Anualidad revocada. Ya no cuenta para la membresía.',
  },
};

/** Aviso añadido al revocar la anualidad en vigor: el carnet deja de valer con ella (US9). */
export const EFECTO_REVOCAR_VIGENTE = 'Es la anualidad en vigor: el carnet dejará de valer en cuanto la revoques.';

/** Lo que le pasa a la renovación automática, si la tiene (feature 016 · US10, FR-034 y FR-036). */
export const EFECTO_DESACTIVA = 'Su renovación automática se desactivará: no se le cobrará más y, si la quiere otra vez, tendrá que contratarla de nuevo.';
export const EFECTO_NO_REACTIVA = 'La renovación automática no vuelve a activarse.';

export function efectoEnRenovacion(accion: AccionSocio | null, s: SocioFicha, anualidad: AnualidadPanel | null, ahora: number = Date.now()): string | null {
  if (accion === 'reactivar') return s.suscripcion ? EFECTO_NO_REACTIVA : null;
  if (!renovacionEnMarcha(s)) return null;
  // Revocar un año ya terminado no la toca: solo el vigente o uno por empezar.
  const cuenta = accion === 'suspender' || (accion === 'revocar' && anualidad !== null && new Date(anualidad.fin).getTime() > ahora);
  return cuenta ? EFECTO_DESACTIVA : null;
}

/** Mensaje tras un 409: la ficha ya se ha recargado con los datos actuales (FR-034). */
export const CONFLICTO_FICHA =
  'Otra persona ha cambiado esta ficha mientras la tenías abierta. Se ha recargado con los datos actuales: revísala antes de repetir la acción.';

export function mensajeConflicto(mensaje: string): string {
  return mensaje.startsWith('Otra persona') ? CONFLICTO_FICHA : `${mensaje} La ficha se ha recargado con los datos actuales.`;
}

/** Dirección de la API de cada acción; revocar va sobre la anualidad, no sobre el socio (US9). */
export function rutaAccion(id: number, accion: AccionSocio, anualidadId?: number): string {
  if (accion === 'revocar') return `/api/admin/area/anualidades/${anualidadId}/revocar`;
  return `/api/admin/area/socios/${id}/${accion === 'regenerar' ? 'carnet/regenerar' : accion}`;
}

/** Nombre visible del socio; una cuenta dada de baja ya no lo conserva (feature 013). */
export function nombreSocio(s: Pick<SocioFicha, 'nombre' | 'apellidos'>): string {
  return `${s.nombre} ${s.apellidos}`.trim() || 'Cuenta dada de baja';
}

/** Situación de una anualidad en un instante: vigente, próxima, terminada o revocada. */
export function situacionAnualidad(a: AnualidadPanel, ahora: number = Date.now()): string {
  if (a.revocada_en) return `Revocada el ${fechaHoraPeninsular(a.revocada_en)}`;
  if (a.vigente) return 'Vigente';
  return new Date(a.inicio).getTime() > ahora ? 'Próxima' : 'Terminada';
}

type PropsTabla = { anualidades: AnualidadPanel[]; ahora?: number; onRevocar?: (a: AnualidadPanel) => void };

export function TablaAnualidades({ anualidades, ahora, onRevocar }: PropsTabla) {
  // La tabla se desplaza en horizontal en pantallas estrechas: la zona es enfocable (WCAG 2.1.1).
  return (
    <div className="admin-table-wrap" role="region" aria-label="Anualidades del socio" tabIndex={0}>
      <table className="admin-table area-admin-anualidades">
        <thead>
          <tr>
            <th scope="col">Periodo</th>
            <th scope="col">Modalidad</th>
            <th scope="col">Origen</th>
            <th scope="col">Importe</th>
            <th scope="col">Motivo</th>
            <th scope="col">Registro</th>
            <th scope="col">Situación</th>
          </tr>
        </thead>
        <tbody>
          {anualidades.map((a) => (
            <tr key={a.id}>
              <td>
                <strong>Del {fechaHoraPeninsular(a.inicio)}</strong> al {fechaHoraPeninsular(a.fin)}
              </td>
              <td>{a.plan.nombre}</td>
              <td>
                {origenTexto(a.origen, a.medio)}
                {a.cobrado_el && <small>Cobrada el {a.cobrado_el.split('-').reverse().join('/')}</small>}
                {/* Feature 015 · US7.9: la anualidad pagada en línea enlaza a su pago. */}
                {a.pago_id != null && (
                  <a className="area-admin-ver-pago" href={`/admin/area-penasagra/pagos/${a.pago_id}`} aria-label={`Ver pago de la anualidad del ${fechaHoraPeninsular(a.inicio)}`}>
                    Ver pago
                  </a>
                )}
              </td>
              <td>{euros(a.importe_centimos)}</td>
              <td>{a.motivo || '—'}</td>
              <td>
                {fechaHora(a.registrada_en)}
                <small>{a.registrada_por ?? (a.origen === 'stripe' ? 'Sistema' : 'Usuario borrado')}</small>
              </td>
              <td>
                {situacionAnualidad(a, ahora)}
                {a.revocada_en && <small>Por {a.revocada_por ?? 'un usuario borrado'}</small>}
                {a.motivo_revocacion && <small>Motivo: «{a.motivo_revocacion}»</small>}
                {/* US9: cada anualidad no revocada se puede revocar; el nombre accesible dice cuál. */}
                {onRevocar && !a.revocada_en && (
                  <button type="button" className="area-admin-revocar" aria-label={`Revocar la anualidad del ${fechaHoraPeninsular(a.inicio)}`} onClick={() => onRevocar(a)}>
                    <Ban size={15} aria-hidden="true" /> Revocar
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function DatosSocio({ s }: { s: SocioFicha }) {
  const filas: [string, string][] = [
    ['Correo', s.correo],
    ['Teléfono', s.telefono || 'Sin indicar'],
    ['Cuenta', `${ESTADOS_CUENTA[s.estado_cuenta]}${s.invitacion_pendiente ? ' · invitación pendiente' : ''}${s.verificada ? '' : ' · correo sin verificar'}`],
    ['Socio desde', fechaHora(s.alta)],
    ['Modalidad', s.plan.nombre],
    ['Renovación', s.renovacion === 'manual' ? 'Manual' : 'Automática'],
    ['Origen del alta', ORIGENES[s.origen_alta]],
    ['Carnet', s.carnet_emitido_en ? `Emitido el ${fechaHora(s.carnet_emitido_en)}` : 'Sin carnet vigente'],
  ];
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Datos del socio</h3>
        <a className="text-link" href={`/admin/area-penasagra/cuentas/${s.cuenta_id}`}>
          Ver la cuenta
        </a>
      </div>
      <dl className="area-admin-datos">
        {filas.map(([t, v]) => (
          <div key={t}>
            <dt>{t}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      {/* Feature 022 (FR-032). */}
      <p>
        <a href={urlDePedidos({ cuenta: String(s.cuenta_id) })}>Ver sus pedidos</a>
      </p>
    </section>
  );
}

/**
 * Primera anualidad no revocada que aún no ha empezado. Sin una vigente solo existe si se revocó la
 * que estaba en vigor (US9): el socio no está activo hasta que empiece (spec, casos límite).
 */
export function anualidadSiguiente(s: SocioFicha, ahora: number = Date.now()): AnualidadPanel | null {
  const futuras = s.anualidades.filter((a) => !a.revocada_en && new Date(a.inicio).getTime() > ahora);
  return futuras.sort((a, b) => a.inicio.localeCompare(b.inicio))[0] ?? null;
}

export function EstadoSocio({ s, ahora, onAccion }: { s: SocioFicha; ahora?: number; onAccion?: (a: AccionSocio) => void }) {
  const siguiente = s.estado === 'caducada' ? anualidadSiguiente(s, ahora) : null;
  return (
    <aside className="admin-card publish-card area-admin-estado">
      <h3>Estado de la membresía</h3>
      <span className={`status-pill ${claseMembresia(s.estado)}`}>{ESTADOS_MEMBRESIA[s.estado]}</span>
      {s.estado === 'activa' && s.vigente_hasta && <p>Vigente hasta el {fechaHoraPeninsular(s.vigente_hasta)}.</p>}
      {s.estado === 'caducada' && s.vencimiento && <p>Caducó el {fechaHoraPeninsular(s.vencimiento)}.</p>}
      {siguiente && <p>Sin anualidad en vigor: la siguiente empieza el {fechaHoraPeninsular(siguiente.inicio)}.</p>}
      {s.estado === 'suspendida' && (
        <p>
          Suspendida el {fechaHoraPeninsular(s.suspendido_en)}.{s.motivo_suspension && <> Motivo: «{s.motivo_suspension}».</>}
          {s.vigente_hasta && <> Su anualidad sigue registrada hasta el {fechaHoraPeninsular(s.vigente_hasta)}.</>}
        </p>
      )}
      {s.estado === 'sin_membresia' && <p>No tiene ninguna anualidad en vigor ni pasada: conserva su número.</p>}
      {s.inicio_siguiente && <p>Una anualidad registrada ahora empezaría el {fechaHoraPeninsular(s.inicio_siguiente)}.</p>}
      {onAccion && <AccionesSocio s={s} onAccion={onAccion} />}
    </aside>
  );
}

/**
 * Botones de las acciones, hijos directos del lateral para compartir el estilo de la ficha de la
 * cuenta (013); una cuenta dada de baja no admite ninguna.
 */
export function AccionesSocio({ s, onAccion }: { s: SocioFicha; onAccion: (a: AccionSocio) => void }) {
  if (s.estado_cuenta === 'baja') return <p>Una cuenta dada de baja no admite acciones.</p>;
  return (
    <>
      {s.suspendido_en ? (
        <button type="button" className="button" onClick={() => onAccion('reactivar')}>
          <UserCheck size={17} aria-hidden="true" /> Reactivar membresía
        </button>
      ) : (
        <button type="button" className="button" onClick={() => onAccion('suspender')}>
          <UserX size={17} aria-hidden="true" /> Suspender membresía
        </button>
      )}
      <button type="button" className="button secondary" onClick={() => onAccion('regenerar')}>
        <QrCode size={17} aria-hidden="true" /> Regenerar carnet
      </button>
    </>
  );
}

type PropsDialogo = {
  accion: AccionSocio | null;
  s: SocioFicha;
  /** La anualidad que se revoca (US9); las demás acciones no la usan. */
  anualidad?: AnualidadPanel | null;
  motivo: string;
  error: string | null;
  enviando: boolean;
  onMotivo: (m: string) => void;
  onConfirmar: () => void;
  onCerrar: () => void;
};

export function DialogoAccionSocio({ accion, s, anualidad = null, motivo, error, enviando, onMotivo, onConfirmar, onCerrar }: PropsDialogo) {
  const textos = accion ? TEXTOS_ACCION_SOCIO[accion] : null;
  const revocada = accion === 'revocar' ? anualidad : null;
  const efectoRenovacion = efectoEnRenovacion(accion, s, anualidad);
  return (
    <Dialogo abierto={accion !== null} titulo={textos?.titulo ?? ''} onCerrar={onCerrar}>
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          onConfirmar();
        }}
      >
        <p>
          Socio n.º {numeroSocio(s.numero)} · {nombreSocio(s)}.
          {revocada && (
            <>
              {' '}
              Anualidad {revocada.plan.nombre} del {fechaHoraPeninsular(revocada.inicio)} al {fechaHoraPeninsular(revocada.fin)}.
            </>
          )}{' '}
          {textos?.efecto}
          {revocada?.vigente && <> {EFECTO_REVOCAR_VIGENTE}</>}
          {efectoRenovacion && <> {efectoRenovacion}</>}
        </p>
        <div className="area-campo">
          <label htmlFor="motivo-socio">Motivo</label>
          <textarea
            id="motivo-socio"
            rows={3}
            maxLength={MOTIVO_MAX}
            required
            value={motivo}
            aria-invalid={error ? true : undefined}
            aria-describedby={descritoPor('motivo-socio', true, Boolean(error))}
            onChange={(e) => onMotivo(e.target.value)}
          />
          <Ayuda id="motivo-socio" ayuda="Queda en el registro de auditoría junto a tu usuario." error={error} />
        </div>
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

/** Aviso tras una acción: lo hecho, o el conflicto con la ficha ya recargada. */
export function AvisoAccion({ aviso, refAviso }: { aviso: Aviso | null; refAviso?: Ref<HTMLDivElement> }) {
  return (
    <div ref={refAviso} tabIndex={-1} className="area-admin-aviso-accion">
      {aviso?.tipo === 'ok' && (
        <p className="success-message" role="status">
          <ShieldCheck size={16} aria-hidden="true" /> {aviso.texto}
        </p>
      )}
      {aviso?.tipo === 'error' && (
        <p className="error-message area-admin-error" role="alert">
          {aviso.texto}
        </p>
      )}
    </div>
  );
}

type PropsVista = {
  s: SocioFicha;
  ahora?: number;
  aviso?: Aviso | null;
  onAccion?: (a: AccionSocio) => void;
  onRevocar?: (a: AnualidadPanel) => void;
  sincronizacion?: Sincronizacion;
  onResincronizar?: () => void;
  refAviso?: Ref<HTMLDivElement>;
  /** Feature 017 · US6: el bloque «Avisos», con su propio estado. */
  avisos?: ReactNode;
};

export function VistaFichaSocio({ s, ahora, aviso = null, onAccion, onRevocar, sincronizacion, onResincronizar, refAviso, avisos }: PropsVista) {
  // Una cuenta dada de baja no admite acciones (feature 013), tampoco revocar (US9).
  const revocar = s.estado_cuenta === 'baja' ? undefined : onRevocar;
  return (
    <>
      <a href="/admin/area-penasagra/socios" className="back-link">
        <ChevronLeft size={17} aria-hidden="true" /> Volver a los socios
      </a>
      <AvisoAccion aviso={aviso} refAviso={refAviso} />
      <h2 className="area-admin-titulo-ficha">
        Socio n.º {numeroSocio(s.numero)} · {nombreSocio(s)}
      </h2>
      <div className="admin-editor area-admin-ficha">
        <div className="area-admin-columna">
          <DatosSocio s={s} />
          <BloqueSuscripcion s={s} sincronizacion={sincronizacion} onResincronizar={onResincronizar} />
          <section className="admin-card">
            <h3>Anualidades</h3>
            {s.anualidades.length ? <TablaAnualidades anualidades={s.anualidades} ahora={ahora} onRevocar={revocar} /> : <p>Sin anualidades registradas.</p>}
          </section>
          {avisos}
          <section className="admin-card">
            <div className="admin-card-head">
              <h3>Últimas acciones</h3>
              <a className="text-link" href={`/admin/area-penasagra/auditoria?entidad=socio&entidad_id=${s.id}`}>
                <History size={15} aria-hidden="true" /> Ver toda la auditoría
              </a>
            </div>
            {s.ultimas_acciones.length ? <TablaAuditoria filas={s.ultimas_acciones} etiqueta="Últimas acciones del socio" /> : <p>Sin acciones registradas.</p>}
          </section>
        </div>
        <EstadoSocio s={s} ahora={ahora} onAccion={onAccion} />
      </div>
    </>
  );
}

export default function FichaSocio({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const valido = /^[1-9][0-9]{0,9}$/.test(id);
  const { estado, setEstado, cargar } = useDatosPanel<SocioFicha>(`/api/admin/area/socios/${valido ? id : 0}`, onSinSesion);
  const [accion, setAccion] = useState<AccionSocio | null>(null);
  const [anualidad, setAnualidad] = useState<AnualidadPanel | null>(null);
  const [motivo, setMotivo] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState<Aviso | null>(null);
  const [sincronizacion, setSincronizacion] = useState<Sincronizacion>({ tipo: 'quieto' });
  const refAviso = useRef<HTMLDivElement>(null);

  // Tras una acción, el botón que abrió el diálogo puede haber cambiado: el foco va al aviso.
  useEffect(() => {
    if (aviso) refAviso.current?.focus();
  }, [aviso]);

  if (estado.tipo === 'carga') return <Cargando texto="Cargando la ficha…" />;
  if (estado.tipo === 'error')
    return estado.noExiste ? (
      <section className="admin-card">
        <h2>Este socio no existe.</h2>
        <a href="/admin/area-penasagra/socios">Volver a los socios</a>
      </section>
    ) : (
      <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
    );
  const s = estado.datos;

  const abrir = (a: AccionSocio, revocada: AnualidadPanel | null = null) => {
    setAccion(a);
    setAnualidad(revocada);
    setMotivo('');
    setError(null);
    setAviso(null);
    setSincronizacion({ tipo: 'quieto' });
  };

  // Feature 016 · US8 (FR-047): la respuesta trae los cambios y la ficha ya al día.
  async function resincronizar() {
    if (sincronizacion.tipo === 'enviando') return;
    setAviso(null);
    setSincronizacion({ tipo: 'enviando' });
    const r = await enviarPanel<Resincronizacion>(`/api/admin/area/socios/${s.id}/resincronizar`);
    if (r.tipo === 'ok') {
      setEstado({ tipo: 'ok', datos: r.datos.socio });
      setSincronizacion({ tipo: 'hecha', cambios: r.datos.cambios });
    } else if (r.tipo === 'sin_sesion') onSinSesion();
    else setSincronizacion({ tipo: 'error', mensaje: 'mensaje' in r ? r.mensaje : 'Este socio no existe.' });
  }

  async function confirmar() {
    if (!accion) return;
    const e = errorMotivo(motivo);
    setError(e);
    if (e) {
      document.getElementById('motivo-socio')?.focus();
      return;
    }
    setEnviando(true);
    // Solo suspender y reactivar comprueban la versión del socio; regenerar no cambia la membresía
    // y revocar dos veces la misma anualidad ya es un conflicto en el servidor (US9).
    const conVersion = accion === 'suspender' || accion === 'reactivar';
    const cuerpo = conVersion ? { motivo: motivo.trim(), version: s.version } : { motivo: motivo.trim() };
    const r = await enviarPanel<SocioFicha>(rutaAccion(s.id, accion, anualidad?.id), cuerpo);
    setEnviando(false);
    if (r.tipo === 'ok') {
      setAccion(null);
      setAviso({ tipo: 'ok', texto: TEXTOS_ACCION_SOCIO[accion].hecho });
      setEstado({ tipo: 'ok', datos: r.datos });
    } else if (r.tipo === 'sin_sesion') {
      onSinSesion();
    } else if (r.tipo === 'conflicto' || r.tipo === 'no_disponible') {
      // Otra persona cambió la ficha (o el socio ya no existe): no se pisa nada y se recarga.
      setAccion(null);
      const noExiste = accion === 'revocar' ? 'Esta anualidad ya no existe. La ficha se ha recargado con los datos actuales.' : 'Este socio no existe.';
      setAviso({ tipo: 'error', texto: r.tipo === 'conflicto' ? mensajeConflicto(r.mensaje) : noExiste });
      void cargar();
    } else {
      setError(r.mensaje);
    }
  }

  return (
    <>
      <VistaFichaSocio s={s} aviso={aviso} onAccion={abrir} onRevocar={(a) => abrir('revocar', a)} sincronizacion={sincronizacion} onResincronizar={() => void resincronizar()} refAviso={refAviso} avisos={<BloqueAvisos s={s} nombre={nombreSocio(s)} ahora={new Date()} onRecargar={() => void cargar()} onSinSesion={onSinSesion} />} />
      <DialogoAccionSocio
        accion={accion}
        s={s}
        anualidad={anualidad}
        motivo={motivo}
        error={error}
        enviando={enviando}
        onMotivo={setMotivo}
        onConfirmar={() => void confirmar()}
        onCerrar={() => {
          if (!enviando) setAccion(null);
        }}
      />
    </>
  );
}
