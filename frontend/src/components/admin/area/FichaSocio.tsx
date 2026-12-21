/**
 * Ficha del socio en el panel (feature 014, US1 y US5): datos, estado de la membresía, número,
 * modalidad, historial completo de anualidades con su origen en palabras (una anualidad manual
 * nunca figura como pago en línea, P15) y últimas acciones auditadas. Nunca muestra el código
 * del carnet ni su huella.
 */
import { ChevronLeft, History } from 'lucide-react';
import { euros, fechaHoraPeninsular, numeroSocio } from '@/area/lib/formato';
import type { AnualidadPanel, SocioFicha } from './lib/api';
import { claseMembresia, ESTADOS_CUENTA, ESTADOS_MEMBRESIA, fechaHora, ORIGENES, origenTexto } from './lib/formato';
import { Cargando, ErrorCarga, useDatosPanel } from './comun';
import { TablaAuditoria } from './FichaCuenta';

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

export function TablaAnualidades({ anualidades, ahora }: { anualidades: AnualidadPanel[]; ahora?: number }) {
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
    </section>
  );
}

export function EstadoSocio({ s }: { s: SocioFicha }) {
  return (
    <aside className="admin-card publish-card area-admin-estado">
      <h3>Estado de la membresía</h3>
      <span className={`status-pill ${claseMembresia(s.estado)}`}>{ESTADOS_MEMBRESIA[s.estado]}</span>
      {s.estado === 'activa' && s.vigente_hasta && <p>Vigente hasta el {fechaHoraPeninsular(s.vigente_hasta)}.</p>}
      {s.estado === 'caducada' && s.vencimiento && <p>Caducó el {fechaHoraPeninsular(s.vencimiento)}.</p>}
      {s.estado === 'suspendida' && (
        <p>
          Suspendida el {fechaHoraPeninsular(s.suspendido_en)}.{s.motivo_suspension && <> Motivo: «{s.motivo_suspension}».</>}
          {s.vigente_hasta && <> Su anualidad sigue registrada hasta el {fechaHoraPeninsular(s.vigente_hasta)}.</>}
        </p>
      )}
      {s.estado === 'sin_membresia' && <p>No tiene ninguna anualidad en vigor ni pasada: conserva su número.</p>}
      {s.inicio_siguiente && <p>Una anualidad registrada ahora empezaría el {fechaHoraPeninsular(s.inicio_siguiente)}.</p>}
    </aside>
  );
}

export function VistaFichaSocio({ s, ahora }: { s: SocioFicha; ahora?: number }) {
  return (
    <>
      <a href="/admin/area-penasagra/socios" className="back-link">
        <ChevronLeft size={17} aria-hidden="true" /> Volver a los socios
      </a>
      <h2 className="area-admin-titulo-ficha">
        Socio n.º {numeroSocio(s.numero)} · {nombreSocio(s)}
      </h2>
      <div className="admin-editor area-admin-ficha">
        <div className="area-admin-columna">
          <DatosSocio s={s} />
          <section className="admin-card">
            <h3>Anualidades</h3>
            {s.anualidades.length ? <TablaAnualidades anualidades={s.anualidades} ahora={ahora} /> : <p>Sin anualidades registradas.</p>}
          </section>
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
        <EstadoSocio s={s} />
      </div>
    </>
  );
}

export default function FichaSocio({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const valido = /^[1-9][0-9]{0,9}$/.test(id);
  const { estado, cargar } = useDatosPanel<SocioFicha>(`/api/admin/area/socios/${valido ? id : 0}`, onSinSesion);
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
  return <VistaFichaSocio s={estado.datos} />;
}
