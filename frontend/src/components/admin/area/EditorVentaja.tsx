/**
 * Editor de una ventaja (feature 018 · US2, FR-011–FR-018). Una ventaja nueva se guarda en borrador;
 * publicar y despublicar son acciones aparte. La vista previa pinta la ventaja guardada con el mismo
 * componente que ve el socio y dice si ahora se ve y para quién.
 */
import { useState, type FormEvent, type ReactNode } from 'react';
import { ChevronLeft, Eye, EyeOff, LoaderCircle, Save } from 'lucide-react';
import Campo, { Ayuda, descritoPor, Selector } from '@/area/componentes/Campo';
import VentajasSocio from '@/area/componentes/Ventajas';
import type { TipoBeneficio } from '@/area/lib/ventajas';
import { enviarPanel, type CodigoPlan } from './lib/api';
import {
  API_EMPRESAS,
  API_VENTAJAS,
  cambiosDe,
  claseVentaja,
  cuerpoVentajaNueva,
  formularioDeVentaja,
  LIMITES,
  paraQuien,
  RUTA_VENTAJAS,
  rutaEmpresa,
  rutaVentaja,
  validarVentaja,
  sinEnviar,
  VENTAJA_VACIA,
  type EmpresaPanel,
  type Errores,
  type FormularioVentaja,
  type VentajaPanel,
  type VistaPrevia,
} from './lib/ventajas';
import CampoImagen from './CampoImagen';
import { AvisoGuardar, avisoSinGuardar, Cargando, ErrorCarga, useDatosPanel, type AvisoGuardado, type Carga } from './comun';

const TIPOS: [TipoBeneficio, string, string][] = [
  ['porcentaje', 'Descuento porcentual', 'Ej. 10 % en toda la tienda'],
  ['importe', 'Descuento fijo', 'Ej. 5 € menos en compras de más de 30 €'],
  ['regalo', 'Regalo', 'Ej. Un café con cada menú'],
  ['condicion', 'Condición especial', 'Ej. Prueba de pisada gratuita'],
];
const AYUDA_VALOR = 'Los socios lo leen tal como lo escribas.';
const AYUDA_MODALIDAD = '«Colaborador» es una modalidad de socio, no una empresa colaboradora. Cuenta la de su cuota vigente.';

type PropsCampos = { f: FormularioVentaja; errores: Errores<FormularioVentaja>; nueva?: boolean; onCambio: (cambios: Partial<FormularioVentaja>) => void; onSubiendo: (subiendo: boolean) => void; onSinSesion: () => void };

function AreaTexto({ campo, etiqueta, filas, ayuda, opcional = false, f, errores, onCambio }: Pick<PropsCampos, 'f' | 'errores' | 'onCambio'> & { campo: 'descripcion' | 'condiciones'; etiqueta: string; filas: number; ayuda?: string; opcional?: boolean }) {
  const id = `ventaja-${campo}`;
  const error = errores[campo];
  return (
    <div className="area-campo wide">
      <label htmlFor={id}>
        {etiqueta}
        {opcional && <span className="area-opcional"> (opcional)</span>}
      </label>
      <textarea id={id} rows={filas} required={!opcional} maxLength={LIMITES[campo]} value={f[campo]} aria-invalid={error ? true : undefined} aria-describedby={descritoPor(id, Boolean(ayuda), Boolean(error))} onChange={(e) => onCambio({ [campo]: e.target.value })} />
      <Ayuda id={id} ayuda={ayuda} error={error} />
    </div>
  );
}

export function CamposVentaja(props: PropsCampos) {
  const { f, errores, nueva = false, onCambio, onSubiendo, onSinSesion } = props;
  const ejemplo = TIPOS.find(([tipo]) => tipo === f.tipo_beneficio)?.[2];
  return (
    <div className="area-admin-columna">
      <section className="admin-card" aria-labelledby="ventaja-que">
        <h3 id="ventaja-que">Qué se ofrece</h3>
        <div className="editor-fields">
          <div className="wide">
            <Campo id="ventaja-titulo" etiqueta="Título" required maxLength={LIMITES.titulo} value={f.titulo} error={errores.titulo} onChange={(e) => onCambio({ titulo: e.target.value })} />
          </div>
          <Selector id="ventaja-tipo_beneficio" etiqueta="Tipo de beneficio" required value={f.tipo_beneficio} error={errores.tipo_beneficio} onChange={(e) => onCambio({ tipo_beneficio: e.target.value as TipoBeneficio | '' })}>
            <option value="">Elige uno</option>
            {TIPOS.map(([tipo, texto]) => (
              <option key={tipo} value={tipo}>
                {texto}
              </option>
            ))}
          </Selector>
          <Campo id="ventaja-valor" etiqueta="Beneficio" required maxLength={LIMITES.valor} placeholder={ejemplo} value={f.valor} error={errores.valor} ayuda={AYUDA_VALOR} onChange={(e) => onCambio({ valor: e.target.value })} />
          <AreaTexto {...props} campo="descripcion" etiqueta="Descripción" filas={3} opcional />
          <AreaTexto {...props} campo="condiciones" etiqueta="Condiciones de uso" filas={5} ayuda="Qué hay que hacer para usarla y qué no incluye." />
          <Campo id="ventaja-ambito" etiqueta="Dónde se aplica" opcional maxLength={LIMITES.ambito} placeholder="Ej. Solo en la tienda" value={f.ambito} onChange={(e) => onCambio({ ambito: e.target.value })} />
          <Campo id="ventaja-codigo" etiqueta="Código" opcional autoComplete="off" spellCheck={false} maxLength={LIMITES.codigo} value={f.codigo} ayuda="Solo lo reciben los socios que pueden usar la ventaja." onChange={(e) => onCambio({ codigo: e.target.value })} />
          <div className="wide">
            <CampoImagen id="ventaja-imagen" etiqueta="Imagen" opcional valor={f.imagen} ayuda="Cualquiera que tenga su dirección puede verla: no pongas el código en la imagen." onCambio={(imagen) => onCambio({ imagen })} onSubiendo={onSubiendo} onSinSesion={onSinSesion} />
          </div>
        </div>
      </section>
      <section className="admin-card" aria-labelledby="ventaja-cuando">
        <h3 id="ventaja-cuando">Cuándo y para quién</h3>
        <div className="editor-fields">
          <Campo id="ventaja-desde" etiqueta="Primer día" type="date" required value={f.desde} error={errores.desde} onChange={(e) => onCambio({ desde: e.target.value })} />
          <Campo id="ventaja-hasta" etiqueta="Último día" opcional type="date" value={f.hasta} error={errores.hasta} ayuda="Ese día aún vale. Vacío, no caduca." onChange={(e) => onCambio({ hasta: e.target.value })} />
          <Selector id="ventaja-modalidad" etiqueta="Socios que la pueden usar" value={f.modalidad} ayuda={AYUDA_MODALIDAD} onChange={(e) => onCambio({ modalidad: e.target.value as CodigoPlan | '' })}>
            <option value="">Todos los socios</option>
            <option value="base">Solo los de modalidad Base</option>
            <option value="colaborador">Solo los de modalidad Colaborador</option>
          </Selector>
          <Campo id="ventaja-orden" etiqueta="Orden" opcional={nueva} inputMode="numeric" maxLength={4} value={f.orden} error={errores.orden} ayuda={nueva ? 'Primero, los números más bajos. Vacío, va la última.' : 'Primero, los números más bajos.'} onChange={(e) => onCambio({ orden: e.target.value })} />
        </div>
      </section>
    </div>
  );
}

const ORDEN_CAMPOS = ['titulo', 'tipo_beneficio', 'valor', 'condiciones', 'desde', 'hasta', 'orden'] as const;

/** Lleva el foco al primer campo con error; falso si no hay ninguno. */
function irAlError(errores: Errores<FormularioVentaja>): boolean {
  const primero = ORDEN_CAMPOS.find((c) => errores[c]);
  if (primero) document.getElementById(`ventaja-${primero}`)?.focus();
  return Boolean(primero);
}

function Guardando({ enviando, Icono, children }: { enviando: boolean; Icono: typeof Save; children: ReactNode }) {
  return (
    <>
      {enviando ? <LoaderCircle className="spin" size={17} aria-hidden="true" /> : <Icono size={17} aria-hidden="true" />} {enviando ? 'Guardando…' : children}
    </>
  );
}

function Volver({ empresa, nombre }: { empresa: number; nombre: string }) {
  return (
    <a href={rutaEmpresa(empresa)} className="back-link">
      <ChevronLeft size={17} aria-hidden="true" /> Volver a {nombre}
    </a>
  );
}

function NoExiste() {
  return (
    <section className="admin-card">
      <h2>No se encuentra lo que buscas.</h2>
      <a href={RUTA_VENTAJAS}>Volver a las empresas</a>
    </section>
  );
}

function SinDatos({ estado, texto, onReintentar }: { estado: Exclude<Carga<unknown>, { tipo: 'ok' }>; texto: string; onReintentar: () => void }) {
  if (estado.tipo === 'carga') return <Cargando texto={texto} />;
  return estado.noExiste ? <NoExiste /> : <ErrorCarga mensaje={estado.mensaje} onReintentar={onReintentar} />;
}

function VentajaNueva({ empresa, onSinSesion }: { empresa: string; onSinSesion: () => void }) {
  const { estado, cargar } = useDatosPanel<EmpresaPanel>(`${API_EMPRESAS}/${empresa}`, onSinSesion);
  const [f, setF] = useState<FormularioVentaja>(VENTAJA_VACIA);
  const [errores, setErrores] = useState<Errores<FormularioVentaja>>({});
  const [enviando, setEnviando] = useState(false);
  const [subiendo, setSubiendo] = useState(false);
  const [aviso, setAviso] = useState<AvisoGuardado | null>(null);
  if (estado.tipo !== 'ok') return <SinDatos estado={estado} texto="Cargando la empresa…" onReintentar={cargar} />;
  const e = estado.datos;

  async function crear(ev: FormEvent) {
    ev.preventDefault();
    const encontrados = validarVentaja(f, true);
    setErrores(encontrados);
    setAviso(null);
    if (irAlError(encontrados)) return;
    setEnviando(true);
    const r = await enviarPanel<VentajaPanel>(API_VENTAJAS, cuerpoVentajaNueva(f, e.id));
    if (r.tipo === 'ok') {
      // El botón sigue deshabilitado hasta que se abre el editor: no se puede crear dos veces.
      window.location.assign(rutaVentaja(r.datos));
      return;
    }
    setEnviando(false);
    if (r.tipo === 'sin_sesion') onSinSesion();
    else setAviso(avisoSinGuardar(r));
  }

  return (
    <>
      <Volver empresa={e.id} nombre={e.nombre} />
      <h2 className="area-admin-titulo-ficha">Nueva ventaja de {e.nombre}</h2>
      {e.estado === 'archivada' ? (
        <section className="admin-card">
          <p>La empresa está archivada. Recupérala antes de añadirle ventajas.</p>
        </section>
      ) : (
        <form className="admin-editor area-admin-editor-plan" noValidate onSubmit={(ev) => void crear(ev)}>
          <CamposVentaja nueva f={f} errores={errores} onCambio={(c) => setF((antes) => ({ ...antes, ...c }))} onSubiendo={setSubiendo} onSinSesion={onSinSesion} />
          <aside className="admin-card publish-card area-admin-estado">
            <h3>Borrador</h3>
            <p>Se guarda sin publicar. Después podrás ver cómo queda y publicarla.</p>
            <button type="submit" className="button" disabled={enviando || subiendo}>
              <Guardando enviando={enviando} Icono={Save}>
                Guardar borrador
              </Guardando>
            </button>
            <AvisoGuardar aviso={aviso} onRecargar={cargar} />
          </aside>
        </form>
      )}
    </>
  );
}

/** Si ahora se ve, para quién y, si no, por qué (FR-015, FR-017). */
export function EstadoVentajaPanel({ v }: { v: Pick<VentajaPanel, 'estado' | 'estado_texto' | 'motivo' | 'modalidad'> }) {
  return (
    <>
      <span className={`status-pill ${claseVentaja(v.estado)}`}>{v.estado_texto}</span>
      <p>
        {v.motivo ?? 'Los socios la ven ahora.'} {v.modalidad ? `Es solo para ${paraQuien(v.modalidad).toLowerCase()}.` : 'Es para todos los socios.'}
      </p>
    </>
  );
}

export function VistaPreviaVentaja({ previa, sinGuardar }: { previa: VistaPrevia; sinGuardar: boolean }) {
  return (
    <section className="admin-card area-admin-vista-previa" aria-labelledby="ventaja-previa">
      <h3 id="ventaja-previa">Así la verá el socio</h3>
      <p>{sinGuardar ? 'Tienes cambios sin guardar: aquí se ve lo último guardado.' : 'Es lo último guardado, aunque todavía no esté publicada.'}</p>
      <EstadoVentajaPanel v={previa} />
      <div className="area-ventajas">
        <VentajasSocio empresas={previa.directorio.empresas} abiertas />
      </div>
    </section>
  );
}

function Previa({ id, sinGuardar, onSinSesion }: { id: number; sinGuardar: boolean; onSinSesion: () => void }) {
  const { estado, cargar } = useDatosPanel<VistaPrevia>(`${API_VENTAJAS}/${id}/vista-previa`, onSinSesion);
  if (estado.tipo !== 'ok') return <SinDatos estado={estado} texto="Cargando la vista previa…" onReintentar={cargar} />;
  return <VistaPreviaVentaja previa={estado.datos} sinGuardar={sinGuardar} />;
}

type PropsPublicacion = { v: VentajaPanel; enviando: boolean; subiendo: boolean; aviso: AvisoGuardado | null; onPublicar: () => void; onDespublicar: () => void; onRecargar: () => void };

export function PublicacionVentaja({ v, enviando, subiendo, aviso, onPublicar, onDespublicar, onRecargar }: PropsPublicacion) {
  return (
    <aside className="admin-card publish-card area-admin-estado">
      <h3>Publicación</h3>
      <EstadoVentajaPanel v={v} />
      <button type="submit" className="button" disabled={enviando || subiendo}>
        <Guardando enviando={enviando} Icono={Save}>
          Guardar cambios
        </Guardando>
      </button>
      {v.publicada ? (
        <button type="button" className="button secondary" disabled={enviando} onClick={onDespublicar}>
          <EyeOff size={17} aria-hidden="true" /> Despublicar
        </button>
      ) : (
        <button type="button" className="button secondary" disabled={enviando || subiendo} onClick={onPublicar}>
          <Eye size={17} aria-hidden="true" /> Guardar y publicar
        </button>
      )}
      <AvisoGuardar aviso={aviso} onRecargar={onRecargar} />
    </aside>
  );
}

function VentajaExistente({ empresa, ventaja, onSinSesion }: { empresa: string; ventaja: string; onSinSesion: () => void }) {
  const url = `${API_VENTAJAS}/${ventaja}`;
  const { estado, setEstado, cargar } = useDatosPanel<VentajaPanel>(url, onSinSesion);
  // Solo lo que se ha tocado: despublicar no guarda ni pierde lo que falta por guardar.
  const [cambios, setCambios] = useState<Partial<FormularioVentaja>>({});
  const [errores, setErrores] = useState<Errores<FormularioVentaja>>({});
  const [enviando, setEnviando] = useState(false);
  const [subiendo, setSubiendo] = useState(false);
  const [aviso, setAviso] = useState<AvisoGuardado | null>(null);
  if (estado.tipo !== 'ok') return <SinDatos estado={estado} texto="Cargando la ventaja…" onReintentar={cargar} />;
  const v = estado.datos;
  if (String(v.empresa.id) !== empresa) return <NoExiste />;
  const guardado = formularioDeVentaja(v);
  const f = { ...guardado, ...cambios };
  const pendientes = cambiosDe(f, guardado);

  async function enviar(cuerpo: Record<string, unknown>, hecho: string, alGuardar?: () => void) {
    setAviso(null);
    setEnviando(true);
    const r = await enviarPanel<VentajaPanel>(url, { ...cuerpo, version: v.version }, 'PATCH');
    setEnviando(false);
    if (r.tipo === 'ok') {
      setEstado({ tipo: 'ok', datos: r.datos });
      alGuardar?.();
      setAviso({ tipo: 'ok', texto: hecho });
    } else if (r.tipo === 'sin_sesion') onSinSesion();
    else setAviso(avisoSinGuardar(r));
  }

  function guardar(publicar: boolean) {
    const encontrados = validarVentaja(f, false);
    setErrores(encontrados);
    if (irAlError(encontrados)) setAviso(null);
    else void enviar(publicar ? { ...pendientes, publicada: true } : pendientes, publicar ? 'Ventaja publicada.' : 'Ventaja guardada.', () => setCambios((ahora) => sinEnviar(ahora, cambios)));
  }

  return (
    <>
      <Volver empresa={v.empresa.id} nombre={v.empresa.nombre} />
      <h2 className="area-admin-titulo-ficha">{v.titulo}</h2>
      <div className="area-admin-columna">
        <form
          className="admin-editor area-admin-editor-plan"
          noValidate
          onSubmit={(ev) => {
            ev.preventDefault();
            guardar(false);
          }}
        >
          <CamposVentaja
            f={f}
            errores={errores}
            onCambio={(c) => {
              setCambios((antes) => ({ ...antes, ...c }));
              setAviso((antes) => (antes?.tipo === 'ok' ? null : antes));
            }}
            onSubiendo={setSubiendo}
            onSinSesion={onSinSesion}
          />
          <PublicacionVentaja
            v={v}
            enviando={enviando}
            subiendo={subiendo}
            aviso={aviso}
            onPublicar={() => guardar(true)}
            onDespublicar={() => void enviar({ publicada: false }, 'Ventaja despublicada.')}
            onRecargar={() => {
              setAviso(null);
              setErrores({});
              setCambios({});
              void cargar();
            }}
          />
        </form>
        <Previa key={v.version} id={v.id} sinGuardar={Object.keys(pendientes).length > 0} onSinSesion={onSinSesion} />
      </div>
    </>
  );
}

/** `ventaja` nula: una nueva de esa empresa. */
export default function EditorVentaja({ empresa, ventaja, onSinSesion }: { empresa: string; ventaja: string | null; onSinSesion: () => void }) {
  return ventaja ? <VentajaExistente empresa={empresa} ventaja={ventaja} onSinSesion={onSinSesion} /> : <VentajaNueva empresa={empresa} onSinSesion={onSinSesion} />;
}
