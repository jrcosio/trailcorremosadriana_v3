/**
 * Ficha de una empresa en el panel (feature 018 · US1, FR-003–FR-008): los datos que comparte con la
 * web, los que solo ven los socios, sus ventajas y los dos interruptores independientes. Archivar y
 * recuperar son acciones aparte. Se envía solo lo que cambia, con las dos versiones leídas: la de
 * la ficha y la del colaborador, que también se edita en «Colaboradores» (research R2).
 */
import { useState, type FormEvent } from 'react';
import { Archive, ArchiveRestore, ChevronLeft, LoaderCircle, Plus, Save } from 'lucide-react';
import Campo from '@/area/componentes/Campo';
import Dialogo from '@/area/componentes/Dialogo';
import { consulta, enviarPanel, type Pagina } from './lib/api';
import { fechaHora } from './lib/formato';
import { API_EMPRESAS, API_VENTAJAS, cambiosDe, claseEmpresa, formularioDeEmpresa, LIMITES, RUTA_VENTAJAS, rutaEmpresa, sinEnviar, validarEmpresa, type EmpresaPanel, type Errores, type FormularioEmpresa, type VentajaFila } from './lib/ventajas';
import CampoImagen from './CampoImagen';
import { AvisoGuardar, avisoSinGuardar, Cargando, ErrorCarga, Paginacion, useDatosPanel, type AvisoGuardado } from './comun';
import { TablaVentajas } from './EmpresasVentajas';

const POR_PAGINA_FICHA = 50;

export function VentajasDeLaEmpresa({ e, pagina, onPagina }: { e: Pick<EmpresaPanel, 'id' | 'estado'>; pagina: Pagina<VentajaFila>; onPagina: (desplazamiento: number) => void }) {
  return (
    <section className="admin-card" aria-labelledby="empresa-ventajas">
      <div className="admin-card-head area-admin-cabecera-lista">
        <h3 id="empresa-ventajas">Ventajas</h3>
        {e.estado !== 'archivada' && (
          <a className="button secondary" href={`${rutaEmpresa(e.id)}/nueva`}>
            <Plus size={16} aria-hidden="true" /> Nueva ventaja
          </a>
        )}
      </div>
      {pagina.elementos.length ? <TablaVentajas filas={pagina.elementos} conEmpresa={false} /> : <p>{e.estado === 'archivada' ? 'No tiene ninguna. Recupera la empresa para añadirle ventajas.' : 'Todavía no tiene ninguna.'}</p>}
      {pagina.total > pagina.limite && <Paginacion {...pagina} mostrados={pagina.elementos.length} onCambiar={onPagina} />}
    </section>
  );
}

function Ventajas({ e, onSinSesion }: { e: EmpresaPanel; onSinSesion: () => void }) {
  const [desplazamiento, setDesplazamiento] = useState(0);
  const { estado, cargar } = useDatosPanel<Pagina<VentajaFila>>(API_VENTAJAS + consulta({ empresa: e.id, limite: POR_PAGINA_FICHA, desplazamiento: desplazamiento || '' }), onSinSesion);
  if (estado.tipo === 'carga') return <Cargando texto="Cargando sus ventajas…" />;
  if (estado.tipo === 'error') return <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />;
  return <VentajasDeLaEmpresa e={e} pagina={estado.datos} onPagina={setDesplazamiento} />;
}

type PropsVista = {
  e: EmpresaPanel;
  f: FormularioEmpresa;
  errores: Errores<FormularioEmpresa>;
  enviando: boolean;
  subiendo: boolean;
  aviso: AvisoGuardado | null;
  onCambio: (cambios: Partial<FormularioEmpresa>) => void;
  onSubiendo: (subiendo: boolean) => void;
  onGuardar: (e: FormEvent) => void;
  onRecargar: () => void;
  onArchivar: () => void;
  onSinSesion: () => void;
};

/** El formulario y, al lado, dónde aparece la empresa: dos decisiones independientes (FR-005). */
export function VistaFichaEmpresa({ e, f, errores, enviando, subiendo, aviso, onCambio, onSubiendo, onGuardar, onRecargar, onArchivar, onSinSesion }: PropsVista) {
  const archivada = e.estado === 'archivada';
  return (
    <form className="admin-editor area-admin-editor-plan" noValidate onSubmit={onGuardar}>
      <div className="area-admin-columna">
        <section className="admin-card" aria-labelledby="empresa-web-titulo">
          <h3 id="empresa-web-titulo">Datos de la web</h3>
          <p>Son los mismos que en «Colaboradores»: un cambio aquí se ve allí, y al revés.</p>
          <div className="editor-fields">
            <Campo id="empresa-nombre" etiqueta="Nombre" required maxLength={LIMITES.nombre} value={f.nombre} error={errores.nombre} onChange={(ev) => onCambio({ nombre: ev.target.value })} />
            <Campo id="empresa-web" etiqueta="Página web" opcional type="url" maxLength={LIMITES.web} placeholder="https://…" value={f.web} error={errores.web} onChange={(ev) => onCambio({ web: ev.target.value })} />
            <div className="wide">
              <CampoImagen id="empresa-logo" etiqueta="Logotipo" valor={f.logo} error={errores.logo} onCambio={(logo) => onCambio({ logo })} onSubiendo={onSubiendo} onSinSesion={onSinSesion} />
            </div>
          </div>
        </section>
        <section className="admin-card" aria-labelledby="empresa-socios-titulo">
          <h3 id="empresa-socios-titulo">Datos para los socios</h3>
          <p>Los socios los ven en el detalle de cada ventaja. Pon solo un contacto que la empresa quiera dar.</p>
          <div className="editor-fields">
            <div className="area-campo wide">
              <label htmlFor="empresa-descripcion">
                Descripción<span className="area-opcional"> (opcional)</span>
              </label>
              <textarea id="empresa-descripcion" rows={4} maxLength={LIMITES.descripcion} value={f.descripcion} onChange={(ev) => onCambio({ descripcion: ev.target.value })} />
            </div>
            <div className="wide">
              <Campo id="empresa-direccion" etiqueta="Dirección" opcional maxLength={LIMITES.direccion} value={f.direccion} onChange={(ev) => onCambio({ direccion: ev.target.value })} />
            </div>
            <Campo id="empresa-correo" etiqueta="Correo de contacto" opcional type="email" autoComplete="off" maxLength={LIMITES.correo} value={f.correo} onChange={(ev) => onCambio({ correo: ev.target.value })} />
            <Campo id="empresa-telefono" etiqueta="Teléfono de contacto" opcional type="tel" autoComplete="off" maxLength={LIMITES.telefono} value={f.telefono} onChange={(ev) => onCambio({ telefono: ev.target.value })} />
            <Campo id="empresa-orden" etiqueta="Orden" inputMode="numeric" maxLength={4} value={f.orden} error={errores.orden} ayuda="Primero, los números más bajos." onChange={(ev) => onCambio({ orden: ev.target.value })} />
          </div>
        </section>
      </div>
      <aside className="admin-card publish-card area-admin-estado">
        <h3>Dónde aparece</h3>
        <span className={`status-pill ${claseEmpresa(e.estado)}`}>{e.estado_texto}</span>
        {archivada && <p>Archivada el {fechaHora(e.archivada_en)}. Los socios no ven nada de ella.</p>}
        <label className="switch-label">
          <div>
            <strong>Logotipo en la web pública</strong>
            <p id="empresa-publicada-ayuda">Lo ve cualquier visitante de la web.</p>
          </div>
          <input type="checkbox" role="switch" aria-label="Logotipo en la web pública" aria-describedby="empresa-publicada-ayuda" checked={f.publicada_web} onChange={(ev) => onCambio({ publicada_web: ev.target.checked })} />
        </label>
        <label className="switch-label">
          <div>
            <strong>Habilitada en el área</strong>
            <p id="empresa-habilitada-ayuda">{archivada ? 'Recupera la empresa para poder habilitarla.' : 'Los socios ven sus ventajas publicadas.'}</p>
          </div>
          <input type="checkbox" role="switch" aria-label="Habilitada en el área" aria-describedby="empresa-habilitada-ayuda" disabled={archivada} checked={f.habilitada} onChange={(ev) => onCambio({ habilitada: ev.target.checked })} />
        </label>
        <button type="submit" className="button" disabled={enviando || subiendo}>
          {enviando ? <LoaderCircle className="spin" size={17} aria-hidden="true" /> : <Save size={17} aria-hidden="true" />} {enviando ? 'Guardando…' : 'Guardar cambios'}
        </button>
        <button type="button" className="button secondary" disabled={enviando} onClick={onArchivar}>
          {archivada ? <ArchiveRestore size={17} aria-hidden="true" /> : <Archive size={17} aria-hidden="true" />} {archivada ? 'Recuperar la empresa' : 'Archivar la empresa'}
        </button>
        <a href={RUTA_VENTAJAS} className="cancel-link">
          Volver a las empresas
        </a>
        <AvisoGuardar aviso={aviso} onRecargar={onRecargar} />
      </aside>
    </form>
  );
}

/** Qué pasa al archivar y qué no: la web pública no cambia (FR-008). */
export function DialogoArchivar({ abierto, e, onConfirmar, onCerrar }: { abierto: boolean; e: EmpresaPanel; onConfirmar: () => void; onCerrar: () => void }) {
  return (
    <Dialogo abierto={abierto} titulo={`¿Archivar ${e.nombre}?`} onCerrar={onCerrar}>
      <p>Los socios dejarán de ver sus ventajas. No se borra nada: podrás recuperarla cuando quieras, y volverá sin habilitar.</p>
      <p>{e.publicada_web ? 'Su logotipo seguirá en la web pública. Si también quieres quitarlo de allí, desactiva antes «Logotipo en la web pública».' : 'Su logotipo no está en la web pública, y seguirá sin estarlo.'}</p>
      <div className="area-dialogo-botones">
        <button type="button" className="button secondary" onClick={onCerrar}>
          Cancelar
        </button>
        <button type="button" className="button" onClick={onConfirmar}>
          Archivar
        </button>
      </div>
    </Dialogo>
  );
}

const ORDEN_CAMPOS = ['nombre', 'web', 'logo', 'orden'] as const;

export default function FichaEmpresa({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const url = `${API_EMPRESAS}/${id}`;
  const { estado, setEstado, cargar } = useDatosPanel<EmpresaPanel>(url, onSinSesion);
  // Solo lo que se ha tocado: archivar o recuperar no se lleva por delante lo que falta por guardar.
  const [cambios, setCambios] = useState<Partial<FormularioEmpresa>>({});
  const [errores, setErrores] = useState<Errores<FormularioEmpresa>>({});
  const [enviando, setEnviando] = useState(false);
  const [subiendo, setSubiendo] = useState(false);
  const [archivando, setArchivando] = useState(false);
  const [aviso, setAviso] = useState<AvisoGuardado | null>(null);

  if (estado.tipo === 'carga') return <Cargando texto="Cargando la empresa…" />;
  if (estado.tipo === 'error')
    return estado.noExiste ? (
      <section className="admin-card">
        <h2>Esta empresa no existe.</h2>
        <a href={RUTA_VENTAJAS}>Volver a las empresas</a>
      </section>
    ) : (
      <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
    );
  const e = estado.datos;
  const guardado = formularioDeEmpresa(e);
  const f = { ...guardado, ...cambios };

  async function enviar(cuerpo: Record<string, unknown>, hecho: string, alGuardar: () => void) {
    setAviso(null);
    setEnviando(true);
    const r = await enviarPanel<EmpresaPanel>(url, { ...cuerpo, version: e.version, version_web: e.version_web }, 'PATCH');
    setEnviando(false);
    if (r.tipo === 'ok') {
      setEstado({ tipo: 'ok', datos: r.datos });
      alGuardar();
      setAviso({ tipo: 'ok', texto: hecho });
    } else if (r.tipo === 'sin_sesion') onSinSesion();
    else setAviso(avisoSinGuardar(r));
  }

  function guardar(ev: FormEvent) {
    ev.preventDefault();
    const encontrados = validarEmpresa(f);
    setErrores(encontrados);
    const primero = ORDEN_CAMPOS.find((c) => encontrados[c]);
    if (primero) {
      setAviso(null);
      document.getElementById(`empresa-${primero}`)?.focus();
      return;
    }
    void enviar(cambiosDe(f, guardado), 'Empresa guardada.', () => setCambios((ahora) => sinEnviar(ahora, cambios)));
  }

  function archivar(archivada: boolean) {
    setArchivando(false);
    // Al archivar se deshabilita, y al recuperar vuelve sin habilitar: ese cambio pendiente ya no vale.
    void enviar({ archivada }, archivada ? 'Empresa archivada.' : 'Empresa recuperada, sin habilitar.', () => setCambios(({ habilitada: _, ...resto }) => resto));
  }

  return (
    <>
      <a href={RUTA_VENTAJAS} className="back-link">
        <ChevronLeft size={17} aria-hidden="true" /> Volver a las empresas
      </a>
      <h2 className="area-admin-titulo-ficha">{e.nombre}</h2>
      <div className="area-admin-columna">
        <VistaFichaEmpresa
          e={e}
          f={f}
          errores={errores}
          enviando={enviando}
          subiendo={subiendo}
          aviso={aviso}
          onCambio={(c) => {
            setCambios((antes) => ({ ...antes, ...c }));
            setAviso((antes) => (antes?.tipo === 'ok' ? null : antes));
          }}
          onSubiendo={setSubiendo}
          onGuardar={guardar}
          onRecargar={() => {
            setAviso(null);
            setErrores({});
            setCambios({});
            void cargar();
          }}
          onArchivar={() => (e.estado === 'archivada' ? archivar(false) : setArchivando(true))}
          onSinSesion={onSinSesion}
        />
        {/* Con cada guardado se vuelven a pedir: habilitar o archivar cambia su estado. */}
        <Ventajas key={e.version} e={e} onSinSesion={onSinSesion} />
      </div>
      <DialogoArchivar abierto={archivando} e={e} onConfirmar={() => archivar(true)} onCerrar={() => setArchivando(false)} />
    </>
  );
}
