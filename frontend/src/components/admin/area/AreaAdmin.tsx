/**
 * Grupo «Área Peñasagra» del panel (feature 013, R20, FR-033). Se carga bajo demanda desde
 * `Admin.tsx` y lee `/admin/area-penasagra/<sección>/<id>`. En la vista de demostración muestra un
 * aviso y no llama a la API; con el área apagada, «Esta sección no está disponible».
 */
import { Eye, LockKeyhole } from 'lucide-react';
import { seccionArea } from './secciones';

type Props = { path: string; previewOnly: boolean; areaActiva: boolean };

function Aviso({ titulo, texto, demostracion = false }: { titulo: string; texto: string; demostracion?: boolean }) {
  return (
    <section className="admin-card area-admin-aviso" role="status">
      <div className="admin-card-head">
        <h3>{titulo}</h3>
        {demostracion ? <Eye size={20} aria-hidden="true" /> : <LockKeyhole size={20} aria-hidden="true" />}
      </div>
      <p>{texto}</p>
    </section>
  );
}

export default function AreaAdmin({ path, previewOnly, areaActiva }: Props) {
  const seccion = seccionArea(path.split('/')[3]);
  if (previewOnly) return <Aviso demostracion titulo="Vista de diseño" texto="Las secciones del Área Peñasagra trabajan con cuentas reales, así que aquí no se consultan ni se guardan datos. Entra en el panel real para usarlas." />;
  if (!areaActiva) return <Aviso titulo="Esta sección no está disponible." texto="El Área Peñasagra está apagada en este servidor." />;
  if (!seccion) return <Aviso titulo="Esta sección no existe." texto="Elige Resumen, Cuentas o Auditoría en la barra lateral." />;
  return <Aviso titulo={seccion.titulo} texto="Esta vista se está preparando." />;
}
