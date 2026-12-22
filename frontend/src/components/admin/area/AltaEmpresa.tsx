/**
 * Añadir una empresa al área (feature 018 · US1, FR-001 y FR-002): un colaborador que ya está en la
 * web, o uno nuevo, que se crea sin publicar en ella. En los dos casos empieza sin habilitar.
 */
import { useState, type FormEvent } from 'react';
import { ChevronLeft, Plus } from 'lucide-react';
import Campo, { Selector } from '@/area/componentes/Campo';
import { enviarPanel } from './lib/api';
import { API_EMPRESAS, LIMITES, RUTA_VENTAJAS, rutaEmpresa, validarEmpresaNueva, type Disponibles, type EmpresaNueva, type EmpresaPanel, type Errores } from './lib/ventajas';
import CampoImagen from './CampoImagen';
import { AvisoGuardar, avisoSinGuardar, Cargando, ErrorCarga, useDatosPanel, type AvisoGuardado } from './comun';

type PropsExistente = { disponibles: Disponibles; elegido: string; error: string | null; enviando: boolean; aviso?: AvisoGuardado | null; onElegir: (id: string) => void; onEnviar: (e: FormEvent) => void; onRecargar: () => void };

export function FormularioExistente({ disponibles, elegido, error, enviando, aviso = null, onElegir, onEnviar, onRecargar }: PropsExistente) {
  const { elementos, total } = disponibles;
  return (
    <section className="admin-card" aria-labelledby="empresa-existente">
      <h3 id="empresa-existente">Un colaborador que ya está en la web</h3>
      {elementos.length ? (
        <form className="area-admin-alta-empresa" noValidate onSubmit={onEnviar}>
          <Selector id="empresa-colaborador" etiqueta="Colaborador" value={elegido} error={error} ayuda={total > elementos.length ? `Se muestran los ${elementos.length} primeros de ${total}.` : 'En la web no cambia nada.'} onChange={(e) => onElegir(e.target.value)}>
            <option value="">Elige uno</option>
            {elementos.map((d) => (
              <option key={d.entidad_id} value={d.entidad_id}>
                {d.nombre}
                {d.publicada_web ? '' : ' (sin publicar en la web)'}
              </option>
            ))}
          </Selector>
          <button type="submit" className="button" disabled={enviando}>
            <Plus size={16} aria-hidden="true" /> {enviando ? 'Añadiendo…' : 'Añadir al área'}
          </button>
        </form>
      ) : (
        <p>No queda ninguno por añadir.</p>
      )}
      <AvisoGuardar aviso={aviso} onRecargar={onRecargar} />
    </section>
  );
}

type PropsNueva = { f: EmpresaNueva; errores: Errores<EmpresaNueva>; enviando: boolean; subiendo: boolean; aviso?: AvisoGuardado | null; onCambio: (cambios: Partial<EmpresaNueva>) => void; onSubiendo: (subiendo: boolean) => void; onEnviar: (e: FormEvent) => void; onRecargar: () => void; onSinSesion: () => void };

export function FormularioNueva({ f, errores, enviando, subiendo, aviso = null, onCambio, onSubiendo, onEnviar, onRecargar, onSinSesion }: PropsNueva) {
  return (
    <section className="admin-card" aria-labelledby="empresa-nueva">
      <h3 id="empresa-nueva">Una empresa nueva</h3>
      <p>Se crea también en «Colaboradores», sin publicar: su logotipo no sale en la web hasta que lo decidas.</p>
      <form className="area-admin-alta-empresa" noValidate onSubmit={onEnviar}>
        <Campo id="empresa-nombre" etiqueta="Nombre" required maxLength={LIMITES.nombre} value={f.nombre} error={errores.nombre} onChange={(e) => onCambio({ nombre: e.target.value })} />
        <CampoImagen id="empresa-logo" etiqueta="Logotipo" valor={f.logo} error={errores.logo} onCambio={(logo) => onCambio({ logo })} onSubiendo={onSubiendo} onSinSesion={onSinSesion} />
        <Campo id="empresa-web" etiqueta="Página web" opcional type="url" maxLength={LIMITES.web} placeholder="https://…" value={f.web} error={errores.web} onChange={(e) => onCambio({ web: e.target.value })} />
        <button type="submit" className="button" disabled={enviando || subiendo}>
          <Plus size={16} aria-hidden="true" /> {enviando ? 'Creando…' : 'Crear la empresa'}
        </button>
      </form>
      <AvisoGuardar aviso={aviso} onRecargar={onRecargar} />
    </section>
  );
}

const ORDEN_CAMPOS = ['nombre', 'logo', 'web'] as const;

export default function AltaEmpresa({ onSinSesion }: { onSinSesion: () => void }) {
  const { estado, cargar } = useDatosPanel<Disponibles>(`${API_EMPRESAS}/disponibles`, onSinSesion);
  const [elegido, setElegido] = useState('');
  const [sinElegir, setSinElegir] = useState<string | null>(null);
  const [f, setF] = useState<EmpresaNueva>({ nombre: '', logo: '', web: '' });
  const [errores, setErrores] = useState<Errores<EmpresaNueva>>({});
  const [enviando, setEnviando] = useState<'existente' | 'nueva' | null>(null);
  const [subiendo, setSubiendo] = useState(false);
  const [aviso, setAviso] = useState<{ en: 'existente' | 'nueva'; aviso: AvisoGuardado } | null>(null);

  async function crear(en: 'existente' | 'nueva', cuerpo: unknown) {
    setAviso(null);
    setEnviando(en);
    const r = await enviarPanel<EmpresaPanel>(API_EMPRESAS, cuerpo);
    if (r.tipo === 'ok') {
      // El botón sigue deshabilitado hasta que se abre la ficha: no se puede crear dos veces.
      window.location.assign(rutaEmpresa(r.datos.id));
      return;
    }
    setEnviando(null);
    if (r.tipo === 'sin_sesion') onSinSesion();
    else {
      setAviso({ en, aviso: avisoSinGuardar(r) });
      // Otra persona lo ha añadido o borrado: la lista se pone al día.
      if (en === 'existente') void cargar();
    }
  }

  function enviarExistente(e: FormEvent) {
    e.preventDefault();
    setSinElegir(elegido ? null : 'Elige el colaborador que quieres añadir.');
    if (elegido) void crear('existente', { entidad_id: Number(elegido) });
    else document.getElementById('empresa-colaborador')?.focus();
  }

  function enviarNueva(e: FormEvent) {
    e.preventDefault();
    const encontrados = validarEmpresaNueva(f);
    setErrores(encontrados);
    const primero = ORDEN_CAMPOS.find((c) => encontrados[c]);
    if (primero) document.getElementById(`empresa-${primero}`)?.focus();
    else void crear('nueva', { nombre: f.nombre.trim(), logo: f.logo, web: f.web.trim() });
  }

  const avisoDe = (en: 'existente' | 'nueva') => (aviso?.en === en ? aviso.aviso : null);
  return (
    <>
      <a href={RUTA_VENTAJAS} className="back-link">
        <ChevronLeft size={17} aria-hidden="true" /> Volver a las empresas
      </a>
      <h2 className="area-admin-titulo-ficha">Añadir una empresa</h2>
      <p className="area-admin-nota-lista">Empieza sin habilitar: los socios no ven nada de ella hasta que la habilites y publiques alguna ventaja.</p>
      <div className="area-admin-columna">
        {estado.tipo === 'carga' ? (
          <Cargando texto="Cargando los colaboradores…" />
        ) : estado.tipo === 'error' ? (
          <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
        ) : (
          <FormularioExistente disponibles={estado.datos} elegido={elegido} error={sinElegir} enviando={enviando === 'existente'} aviso={avisoDe('existente')} onElegir={setElegido} onEnviar={enviarExistente} onRecargar={cargar} />
        )}
        <FormularioNueva f={f} errores={errores} enviando={enviando === 'nueva'} subiendo={subiendo} aviso={avisoDe('nueva')} onCambio={(c) => setF((antes) => ({ ...antes, ...c }))} onSubiendo={setSubiendo} onEnviar={enviarNueva} onRecargar={cargar} onSinSesion={onSinSesion} />
      </div>
    </>
  );
}
