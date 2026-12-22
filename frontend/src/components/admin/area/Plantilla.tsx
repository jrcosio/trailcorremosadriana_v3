/**
 * Una plantilla de correo con datos de ejemplo (feature 017 · US7.5, FR-036, research R15). Es de
 * solo lectura. Los datos son fijos e inventados, así que se dice bien claro, y los enlaces se ven
 * con su dirección pero no se pueden pulsar: no llevan a ninguna parte.
 */
import { ChevronLeft, Info } from 'lucide-react';
import type { BloquePlantilla, PlantillaPanel } from './lib/api';
import { Cargando, ErrorCarga, useDatosPanel } from './comun';
import { RUTA_AJUSTES } from './Ajustes';

export const NOTA_EJEMPLO = 'Los datos son de ejemplo: el nombre, las fechas, los importes y los enlaces no son de nadie. En el correo real van los de cada persona.';

function Bloques({ bloques }: { bloques: BloquePlantilla[] }) {
  return bloques.map((b, i) => (
    <p key={i}>
      {b.url ? (
        <>
          <strong>{b.texto}</strong>
          <span className="area-admin-enlace-ejemplo">{b.url}</span>
        </>
      ) : (
        b.texto
      )}
    </p>
  ));
}

export function VistaPlantilla({ p }: { p: PlantillaPanel }) {
  return (
    <>
      <a href={RUTA_AJUSTES} className="back-link">
        <ChevronLeft size={17} aria-hidden="true" /> Volver a los ajustes del área
      </a>
      <h2 className="area-admin-titulo-ficha">{p.titulo}</h2>
      <section className="admin-card">
        <dl className="area-admin-datos">
          <div>
            <dt>Cuándo se envía</dt>
            <dd>{p.cuando}</dd>
          </div>
          <div>
            <dt>Asunto</dt>
            <dd>
              <strong>{p.asunto}</strong>
            </dd>
          </div>
        </dl>
        <p className="area-admin-alerta-bloque area-admin-nota-ejemplo" role="note">
          <Info size={16} aria-hidden="true" /> {NOTA_EJEMPLO}
        </p>
        <div className="area-admin-correo-ejemplo" role="group" aria-label="Texto del correo con datos de ejemplo">
          <Bloques bloques={p.bloques} />
          {p.pie.length > 0 && (
            <div className="area-admin-pie-ejemplo">
              <Bloques bloques={p.pie} />
            </div>
          )}
        </div>
      </section>
    </>
  );
}

export default function Plantilla({ nombre, onSinSesion }: { nombre: string; onSinSesion: () => void }) {
  const { estado, cargar } = useDatosPanel<PlantillaPanel>(`/api/admin/area/plantillas/${encodeURIComponent(nombre)}`, onSinSesion);
  if (estado.tipo === 'carga') return <Cargando texto="Cargando la plantilla…" />;
  if (estado.tipo === 'error')
    return estado.noExiste ? (
      <section className="admin-card">
        <h2>Esta plantilla no existe.</h2>
        <a href={RUTA_AJUSTES}>Volver a los ajustes del área</a>
      </section>
    ) : (
      <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
    );
  return <VistaPlantilla p={estado.datos} />;
}
