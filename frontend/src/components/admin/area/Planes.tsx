/**
 * Planes en el panel (feature 014, US7, FR-037–FR-040, research R14): las dos modalidades, Base y
 * Colaborador, en tarjetas como la lámina 10, sin «Nuevo plan» ni importes inventados. Cada una
 * dice su importe (o que está pendiente de aprobación), si se ve en el área, si admite la
 * renovación manual y por qué no se puede contratar en línea, y enlaza a su editor. Desde la feature
 * 016 (US1, FR-048), también si admite la renovación automática.
 */
import { Pencil } from 'lucide-react';
import { euros } from '@/area/lib/formato';
import type { PlanPanel } from './lib/api';
import { Cargando, ErrorCarga, useDatosPanel } from './comun';

export const NOTA_PLANES =
  'Hay exactamente dos modalidades, Base y Colaborador: se editan, pero no se crean ni se borran. Cambiar un importe no toca las anualidades ya registradas.';

/** «20,00 € / año», o el aviso de que la asociación aún no lo ha aprobado (nunca un 0 €). */
export function textoImporte(importe: number | null): string {
  return importe === null ? 'Importe pendiente de aprobación' : `${euros(importe)} / año`;
}

/** Por qué no se puede contratar en línea, sin repetir el aviso del importe (FR-040). */
export function textoContratacion(plan: Pick<PlanPanel, 'contratable' | 'importe_centimos' | 'motivo_no_contratable'>): string {
  if (plan.contratable) return 'Disponible.';
  return plan.importe_centimos === null ? 'No disponible: falta el importe.' : (plan.motivo_no_contratable ?? 'No disponible.');
}

/** Si se puede contratar con renovación automática y, si está activada pero no se puede, por qué. */
export function textoAutomatica(plan: Pick<PlanPanel, 'renovacion_automatica' | 'contratable_automatica' | 'motivo_no_contratable_automatica'>): string {
  if (!plan.renovacion_automatica) return 'No disponible';
  if (plan.contratable_automatica) return 'Disponible';
  return `Activada, pero no se puede contratar. ${plan.motivo_no_contratable_automatica ?? ''}`.trim();
}

/** «1 socio», «3 socios». */
export function socios(n: number): string {
  return n === 1 ? '1 socio' : `${n} socios`;
}

export function TarjetaPlan({ plan }: { plan: PlanPanel }) {
  return (
    <section className="admin-card area-admin-plan" aria-labelledby={`plan-${plan.codigo}`}>
      <div className="admin-card-head">
        <h3 id={`plan-${plan.codigo}`}>{plan.nombre}</h3>
        <span className={`status-pill ${plan.visible ? 'published' : 'draft'}`}>{plan.visible ? 'Visible en el área' : 'Oculto en el área'}</span>
      </div>
      <p>{plan.descripcion || 'Sin descripción.'}</p>
      <p className="area-admin-importe">{textoImporte(plan.importe_centimos)}</p>
      <dl className="area-admin-datos">
        <div>
          <dt>Renovación manual</dt>
          <dd>{plan.renovacion_manual ? 'Disponible' : 'No disponible'}</dd>
        </div>
        <div>
          <dt>Renovación automática</dt>
          <dd>{textoAutomatica(plan)}</dd>
        </div>
        <div>
          <dt>Contratación en línea</dt>
          <dd>{textoContratacion(plan)}</dd>
        </div>
      </dl>
      <a className="edit-link area-admin-editar-plan" href={`/admin/area-penasagra/planes/${plan.id}`} aria-label={`Editar el plan ${plan.nombre}`}>
        <Pencil size={16} aria-hidden="true" /> Editar
      </a>
    </section>
  );
}

export function VistaPlanes({ planes }: { planes: PlanPanel[] }) {
  return (
    <>
      <p className="area-admin-nota-planes">{NOTA_PLANES}</p>
      {planes.length ? (
        <div className="area-admin-planes">
          {planes.map((p) => (
            <TarjetaPlan key={p.id} plan={p} />
          ))}
        </div>
      ) : (
        <section className="admin-card admin-empty">
          <h3>No hay planes.</h3>
          <p>Los planes Base y Colaborador se crean con la migración de la base de datos.</p>
        </section>
      )}
    </>
  );
}

export default function Planes({ onSinSesion }: { onSinSesion: () => void }) {
  const { estado, cargar } = useDatosPanel<{ planes: PlanPanel[] }>('/api/admin/area/planes', onSinSesion);
  if (estado.tipo === 'carga') return <Cargando texto="Cargando los planes…" />;
  if (estado.tipo === 'error') return <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />;
  return <VistaPlanes planes={estado.datos.planes} />;
}
