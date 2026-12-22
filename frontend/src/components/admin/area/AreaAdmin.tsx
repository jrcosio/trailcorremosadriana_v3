/**
 * Grupo «Área Peñasagra» del panel (feature 013, R20, FR-033). Se carga bajo demanda desde
 * `Admin.tsx` y lee `/admin/area-penasagra/<sección>/<id>`. En la vista de demostración muestra un
 * aviso y no llama a la API; con el área apagada, «Esta sección no está disponible».
 */
import { Eye, LockKeyhole } from 'lucide-react';
import '@/styles/area.css';
import Ajustes from './Ajustes';
import Auditoria from './Auditoria';
import Avisos from './Avisos';
import Cuentas from './Cuentas';
import EditorPlan from './EditorPlan';
import FichaCuenta from './FichaCuenta';
import FichaPago from './FichaPago';
import FichaSocio from './FichaSocio';
import Incidencias from './Incidencias';
import Pagos from './Pagos';
import Planes from './Planes';
import Plantilla from './Plantilla';
import Resumen from './Resumen';
import Socios from './Socios';
import { CON_FICHA, seccionArea } from './secciones';

type Props = { path: string; previewOnly: boolean; areaActiva: boolean; onSinSesion: () => void };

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

export default function AreaAdmin({ path, previewOnly, areaActiva, onSinSesion }: Props) {
  const [, , , ruta, id, ...resto] = path.split('/');
  const seccion = seccionArea(ruta);
  if (previewOnly) return <Aviso demostracion titulo="Vista de diseño" texto="Las secciones del Área Peñasagra trabajan con cuentas reales, así que aquí no se consultan ni se guardan datos. Entra en el panel real para usarlas." />;
  if (!areaActiva) return <Aviso titulo="Esta sección no está disponible." texto="El Área Peñasagra está apagada en este servidor." />;
  // Solo la ficha o el editor llevan un segmento más (`socios/<id>`, `cuentas/<id>`,
  // `planes/<id>`; feature 014; `pagos/<id>`, feature 015; `ajustes/<plantilla>`, feature 017);
  // cualquier otra ruta no existe.
  const sobra = resto.some(Boolean) || Boolean(id && !(seccion && CON_FICHA.includes(seccion.ruta)));
  if (!seccion || sobra) return <Aviso titulo="Esta sección no existe." texto="Elige Resumen, Socios, Cuentas, Cuotas y pagos, Incidencias, Planes, Auditoría, Avisos o Ajustes del área en la barra lateral." />;
  if (seccion.ruta === 'cuentas') return id ? <FichaCuenta key={id} id={id} onSinSesion={onSinSesion} /> : <Cuentas onSinSesion={onSinSesion} />;
  if (seccion.ruta === 'socios') return id ? <FichaSocio key={id} id={id} onSinSesion={onSinSesion} /> : <Socios onSinSesion={onSinSesion} />;
  if (seccion.ruta === 'pagos') return id ? <FichaPago key={id} id={id} onSinSesion={onSinSesion} /> : <Pagos onSinSesion={onSinSesion} />;
  if (seccion.ruta === 'incidencias') return <Incidencias onSinSesion={onSinSesion} />;
  if (seccion.ruta === 'planes') return id ? <EditorPlan key={id} id={id} onSinSesion={onSinSesion} /> : <Planes onSinSesion={onSinSesion} />;
  if (seccion.ruta === 'auditoria') return <Auditoria onSinSesion={onSinSesion} />;
  if (seccion.ruta === 'avisos') return <Avisos onSinSesion={onSinSesion} />;
  if (seccion.ruta === 'ajustes') return id ? <Plantilla key={id} nombre={id} onSinSesion={onSinSesion} /> : <Ajustes onSinSesion={onSinSesion} />;
  return <Resumen onSinSesion={onSinSesion} />;
}
