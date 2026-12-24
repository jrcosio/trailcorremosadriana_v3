/**
 * Grupo «Área Peñasagra» del panel (feature 013, R20, FR-033). Se carga bajo demanda desde
 * `Admin.tsx` y lee `/admin/area-penasagra/<sección>/<id>`. En la vista de demostración muestra un
 * aviso y no llama a la API; con el área apagada, «Esta sección no está disponible».
 */
import { Eye, LockKeyhole } from 'lucide-react';
import '@/styles/area.css';
import Ajustes from './Ajustes';
import AltaEmpresa from './AltaEmpresa';
import Auditoria from './Auditoria';
import AvisoModulo from './AvisoModulo';
import Avisos from './Avisos';
import Campanas from './Campanas';
import Comunicaciones from './Comunicaciones';
import Cuentas from './Cuentas';
import EditorPlan from './EditorPlan';
import EditorVentaja from './EditorVentaja';
import EmpresasVentajas from './EmpresasVentajas';
import FichaCampana, { NuevaCampana } from './FichaCampana';
import FichaCuenta from './FichaCuenta';
import FichaEmpresa from './FichaEmpresa';
import FichaEnvio, { NuevoEnvio } from './FichaEnvio';
import FichaPago from './FichaPago';
import FichaPedido from './FichaPedido';
import FichaPublicacion, { NuevaPublicacion } from './FichaPublicacion';
import FichaQuedada, { NuevaQuedada } from './FichaQuedada';
import FichaRuta, { NuevaRuta } from './FichaRuta';
import FichaSocio from './FichaSocio';
import FichaVinculacion from './FichaVinculacion';
import Incidencias from './Incidencias';
import Organizadores from './Organizadores';
import Pagos from './Pagos';
import Pedidos from './Pedidos';
import Planes from './Planes';
import Plantilla from './Plantilla';
import Publicaciones from './Publicaciones';
import Quedadas from './Quedadas';
import Resumen from './Resumen';
import Rutas from './Rutas';
import Socios from './Socios';
import Vinculaciones from './Vinculaciones';
import { CON_FICHA, seccionArea, type SeccionArea } from './secciones';
import { MODULO_DE_SECCION } from './lib/modulos';
import { pantallaVentajas, type PantallaVentajas } from './lib/ventajas';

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

/** Las pantallas de «Empresas y ventajas» (feature 018): una ventaja cuelga de su empresa. */
function Ventajas({ pantalla: p, onSinSesion }: { pantalla: PantallaVentajas; onSinSesion: () => void }) {
  if (p.tipo === 'alta') return <AltaEmpresa onSinSesion={onSinSesion} />;
  if (p.tipo === 'empresa') return <FichaEmpresa key={p.empresa} id={p.empresa} onSinSesion={onSinSesion} />;
  if (p.tipo === 'listado') return <EmpresasVentajas onSinSesion={onSinSesion} />;
  const ventaja = p.tipo === 'ventaja' ? p.ventaja : null;
  return <EditorVentaja key={`${p.empresa}/${ventaja}`} empresa={p.empresa} ventaja={ventaja} onSinSesion={onSinSesion} />;
}

type PropsSeccion = { ruta: SeccionArea['ruta']; id: string | undefined; ventajas: PantallaVentajas | null; onSinSesion: () => void };

function Seccion({ ruta, id, ventajas, onSinSesion }: PropsSeccion) {
  if (ruta === 'cuentas') return id ? <FichaCuenta key={id} id={id} onSinSesion={onSinSesion} /> : <Cuentas onSinSesion={onSinSesion} />;
  if (ruta === 'socios') return id ? <FichaSocio key={id} id={id} onSinSesion={onSinSesion} /> : <Socios onSinSesion={onSinSesion} />;
  if (ruta === 'pagos') return id ? <FichaPago key={id} id={id} onSinSesion={onSinSesion} /> : <Pagos onSinSesion={onSinSesion} />;
  if (ruta === 'incidencias') return <Incidencias onSinSesion={onSinSesion} />;
  if (ruta === 'planes') return id ? <EditorPlan key={id} id={id} onSinSesion={onSinSesion} /> : <Planes onSinSesion={onSinSesion} />;
  if (ventajas) return <Ventajas pantalla={ventajas} onSinSesion={onSinSesion} />;
  if (ruta === 'campanas') {
    if (id === 'nueva') return <NuevaCampana onSinSesion={onSinSesion} />;
    return id ? <FichaCampana key={id} id={id} onSinSesion={onSinSesion} /> : <Campanas onSinSesion={onSinSesion} />;
  }
  if (ruta === 'pedidos') return id ? <FichaPedido key={id} id={id} onSinSesion={onSinSesion} /> : <Pedidos onSinSesion={onSinSesion} />;
  if (ruta === 'publicaciones') {
    if (id === 'nueva') return <NuevaPublicacion />;
    return id ? <FichaPublicacion key={id} id={id} onSinSesion={onSinSesion} /> : <Publicaciones onSinSesion={onSinSesion} />;
  }
  if (ruta === 'vinculaciones') return id ? <FichaVinculacion key={id} id={id} onSinSesion={onSinSesion} /> : <Vinculaciones onSinSesion={onSinSesion} />;
  if (ruta === 'quedadas') {
    if (id === 'nueva') return <NuevaQuedada onSinSesion={onSinSesion} />;
    return id ? <FichaQuedada key={id} id={id} onSinSesion={onSinSesion} /> : <Quedadas onSinSesion={onSinSesion} />;
  }
  if (ruta === 'rutas') {
    if (id === 'nueva') return <NuevaRuta onSinSesion={onSinSesion} />;
    return id ? <FichaRuta key={id} id={id} onSinSesion={onSinSesion} /> : <Rutas onSinSesion={onSinSesion} />;
  }
  if (ruta === 'organizadores') return <Organizadores onSinSesion={onSinSesion} />;
  if (ruta === 'auditoria') return <Auditoria onSinSesion={onSinSesion} />;
  if (ruta === 'comunicaciones') {
    if (id === 'nueva') return <NuevoEnvio onSinSesion={onSinSesion} />;
    return id ? <FichaEnvio key={id} id={id} onSinSesion={onSinSesion} /> : <Comunicaciones onSinSesion={onSinSesion} />;
  }
  if (ruta === 'avisos') return <Avisos onSinSesion={onSinSesion} />;
  if (ruta === 'ajustes') return id ? <Plantilla key={id} nombre={id} onSinSesion={onSinSesion} /> : <Ajustes onSinSesion={onSinSesion} />;
  return <Resumen onSinSesion={onSinSesion} />;
}

export default function AreaAdmin({ path, previewOnly, areaActiva, onSinSesion }: Props) {
  const [, , , ruta, id, segundo, ...resto] = path.split('/');
  const seccion = seccionArea(ruta);
  if (previewOnly) return <Aviso demostracion titulo="Vista de diseño" texto="Las secciones del Área Peñasagra trabajan con cuentas reales, así que aquí no se consultan ni se guardan datos. Entra en el panel real para usarlas." />;
  if (!areaActiva) return <Aviso titulo="Esta sección no está disponible." texto="El Área Peñasagra está apagada en este servidor." />;
  // Solo la ficha o el editor llevan un segmento más (`socios/<id>`, `cuentas/<id>`,
  // `planes/<id>`; feature 014; `pagos/<id>`, feature 015; `ajustes/<plantilla>`, feature 017;
  // `vinculaciones/<id>`, feature 019; `quedadas/<id>` y `quedadas/nueva`, feature 020; `rutas/<id>`
  // y `rutas/nueva`, feature 021; `campanas/<id>`, `campanas/nueva` y `pedidos/<id>`, feature 022;
  // `publicaciones/<id>` y `publicaciones/nueva`, feature 023; `comunicaciones/<id>` y
  // `comunicaciones/nueva`, feature 024), y las ventajas, otro más (`ventajas/<empresa>/<ventaja>`,
  // feature 018); cualquier otra ruta no existe.
  const ventajas = seccion?.ruta === 'ventajas' ? pantallaVentajas(id, segundo) : null;
  const sobra = resto.some(Boolean) || Boolean(segundo && !ventajas) || Boolean(id && !(seccion && CON_FICHA.includes(seccion.ruta)));
  if (!seccion || sobra || (seccion.ruta === 'ventajas' && !ventajas)) return <Aviso titulo="Esta sección no existe." texto="Elige Resumen, Socios, Cuentas, Cuotas y pagos, Incidencias, Planes, Empresas y ventajas, Campañas, Pedidos, Publicaciones, Vinculaciones, Quedadas, Rutas, Organizadores, Auditoría, Comunicaciones, Avisos o Ajustes del área en la barra lateral." />;
  const modulo = MODULO_DE_SECCION[seccion.ruta];
  return (
    <>
      {modulo && <AvisoModulo clave={modulo} />}
      <Seccion ruta={seccion.ruta} id={id} ventajas={ventajas} onSinSesion={onSinSesion} />
    </>
  );
}
