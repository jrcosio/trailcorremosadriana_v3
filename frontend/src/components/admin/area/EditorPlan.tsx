/**
 * Editor de un plan en el panel (feature 014, US7, FR-038–FR-040, research R14), con el patrón
 * `admin-editor` de los demás editores y la lámina 12 «Editar plan». Se editan el nombre, la
 * descripción, el importe (se escribe en euros y se envía en céntimos), la visibilidad y la
 * renovación manual, con la `version` leída (409 si otra persona guardó antes). La renovación
 * automática y las dos referencias de precio se muestran desactivadas: llegan con el pago en
 * línea (015 y 016). Nunca se propone un importe.
 */
import { useEffect, useRef, useState, type FormEvent, type Ref } from 'react';
import { Check, ChevronLeft, CreditCard, LoaderCircle, RotateCw, Save } from 'lucide-react';
import { Ayuda, descritoPor } from '@/area/componentes/Campo';
import { centimosDeEuros, euros } from '@/area/lib/formato';
import { pedirPanel, type PlanCambio, type PlanPanel } from './lib/api';
import { Cargando, ErrorCarga, useDatosPanel } from './comun';
import { textoContratacion, textoImporte } from './Planes';

export const NOMBRE_MAX = 60;
export const DESCRIPCION_MAX = 1000;
export const IMPORTE_MAX = 100_000_000;
export const NOTA_PAGO_EN_LINEA = 'Llegan con el pago en línea: hasta entonces se muestran sin poder editarse.';
export const CONFLICTO_PLAN =
  'Otra persona ha guardado este plan mientras lo editabas. No se ha sobrescrito nada: recarga el plan para ver sus datos actuales y vuelve a hacer tus cambios.';

export type FormularioPlan = { nombre: string; descripcion: string; importe: string; visible: boolean; renovacion_manual: boolean };
type Campo = 'nombre' | 'descripcion' | 'importe';
export type ErroresPlan = Partial<Record<Campo, string>>;

/** Céntimos en el formato en que se escriben: 2000 → «20,00»; sin importe, vacío. */
export function importeEnEuros(centimos: number | null): string {
  if (centimos === null) return '';
  return `${Math.floor(centimos / 100)},${String(centimos % 100).padStart(2, '0')}`;
}

export function formularioDePlan(plan: PlanPanel): FormularioPlan {
  return { nombre: plan.nombre, descripcion: plan.descripcion, importe: importeEnEuros(plan.importe_centimos), visible: plan.visible, renovacion_manual: plan.renovacion_manual };
}

/** Errores por campo, con los mismos límites que la API (R14). */
export function validarPlan(f: FormularioPlan): ErroresPlan {
  const errores: ErroresPlan = {};
  const nombre = f.nombre.trim();
  if (!nombre) errores.nombre = 'Escribe el nombre del plan.';
  else if (nombre.length > NOMBRE_MAX) errores.nombre = `El nombre no puede pasar de ${NOMBRE_MAX} caracteres.`;
  if (f.descripcion.trim().length > DESCRIPCION_MAX) errores.descripcion = `La descripción no puede pasar de ${DESCRIPCION_MAX} caracteres.`;
  if (f.importe.trim()) {
    const centimos = centimosDeEuros(f.importe);
    if (centimos === null) errores.importe = 'Escribe el importe en euros, por ejemplo 20 o 12,50.';
    else if (centimos < 1) errores.importe = 'El importe tiene que ser mayor que cero. Déjalo vacío si aún no está aprobado.';
    else if (centimos > IMPORTE_MAX) errores.importe = `El importe no puede pasar de ${euros(IMPORTE_MAX)}.`;
  }
  return errores;
}

/** Lo que se envía: textos recortados, importe en céntimos (o nulo) y la versión leída. */
export function cuerpoPlan(f: FormularioPlan, version: number): PlanCambio {
  const importe = f.importe.trim();
  return {
    nombre: f.nombre.trim(),
    descripcion: f.descripcion.trim(),
    importe_centimos: importe ? centimosDeEuros(importe) : null,
    visible: f.visible,
    renovacion_manual: f.renovacion_manual,
    version,
  };
}

type Aviso = { tipo: 'ok' | 'conflicto' | 'error'; texto: string };

type PropsVista = {
  plan: PlanPanel;
  f: FormularioPlan;
  errores: ErroresPlan;
  enviando: boolean;
  aviso: Aviso | null;
  onCambio: (cambios: Partial<FormularioPlan>) => void;
  onGuardar: (e: FormEvent) => void;
  onRecargar: () => void;
  refAviso?: Ref<HTMLDivElement>;
};

export function VistaEditorPlan({ plan, f, errores, enviando, aviso, onCambio, onGuardar, onRecargar, refAviso }: PropsVista) {
  const error = (campo: Campo) => errores[campo] ?? null;
  return (
    <>
      <a href="/admin/area-penasagra/planes" className="back-link">
        <ChevronLeft size={17} aria-hidden="true" /> Volver a los planes
      </a>
      <h2 className="area-admin-titulo-ficha">Editar plan {plan.nombre}</h2>
      <form className="admin-editor area-admin-editor-plan" noValidate onSubmit={onGuardar}>
        <div className="area-admin-columna">
          <section className="admin-card">
            <h3>Datos del plan</h3>
            <div className="editor-fields">
              <div className="area-campo">
                <label htmlFor="plan-nombre">Nombre *</label>
                <input
                  id="plan-nombre"
                  required
                  maxLength={NOMBRE_MAX}
                  value={f.nombre}
                  aria-invalid={error('nombre') ? true : undefined}
                  aria-describedby={descritoPor('plan-nombre', false, Boolean(error('nombre')))}
                  onChange={(e) => onCambio({ nombre: e.target.value })}
                />
                <Ayuda id="plan-nombre" error={error('nombre')} />
              </div>
              <div className="area-campo">
                <label htmlFor="plan-importe">Importe anual en euros</label>
                <input
                  id="plan-importe"
                  inputMode="decimal"
                  autoComplete="off"
                  placeholder="Ej. 12,50"
                  value={f.importe}
                  aria-invalid={error('importe') ? true : undefined}
                  aria-describedby={descritoPor('plan-importe', true, Boolean(error('importe')))}
                  onChange={(e) => onCambio({ importe: e.target.value })}
                />
                <Ayuda id="plan-importe" ayuda="Con dos decimales como máximo. Déjalo vacío mientras la asociación no lo apruebe: el área dirá «Importe pendiente de aprobación»." error={error('importe')} />
              </div>
              <div className="area-campo wide">
                <label htmlFor="plan-descripcion">Descripción</label>
                <textarea
                  id="plan-descripcion"
                  rows={4}
                  maxLength={DESCRIPCION_MAX}
                  value={f.descripcion}
                  aria-invalid={error('descripcion') ? true : undefined}
                  aria-describedby={descritoPor('plan-descripcion', true, Boolean(error('descripcion')))}
                  onChange={(e) => onCambio({ descripcion: e.target.value })}
                />
                <Ayuda id="plan-descripcion" ayuda="Se muestra en «Hazte socio». Opcional." error={error('descripcion')} />
              </div>
            </div>
          </section>
          <section className="admin-card area-admin-pago-en-linea" aria-labelledby="pago-en-linea">
            <h3 id="pago-en-linea">Pago en línea</h3>
            <div className="editor-fields">
              <div className="area-campo">
                <label htmlFor="plan-precio-unico">Referencia de precio único</label>
                <input id="plan-precio-unico" disabled value={plan.stripe_price_unico ?? ''} placeholder="Sin configurar" aria-describedby="nota-pago-en-linea" />
              </div>
              <div className="area-campo">
                <label htmlFor="plan-precio-recurrente">Referencia de precio recurrente</label>
                <input id="plan-precio-recurrente" disabled value={plan.stripe_price_recurrente ?? ''} placeholder="Sin configurar" aria-describedby="nota-pago-en-linea" />
              </div>
            </div>
            <label className="switch-label">
              <div>
                <strong>Renovación automática</strong>
                <p>El plan se renovaría cada año con el pago guardado.</p>
              </div>
              <input type="checkbox" role="switch" disabled checked={plan.renovacion_automatica} aria-describedby="nota-pago-en-linea" />
            </label>
            <div className="info-bar">
              <CreditCard aria-hidden="true" />
              <p id="nota-pago-en-linea">{NOTA_PAGO_EN_LINEA}</p>
            </div>
          </section>
        </div>
        <aside className="admin-card publish-card area-admin-estado">
          <h3>Disponibilidad</h3>
          <p>{textoImporte(plan.importe_centimos)}.</p>
          <p>Contratación en línea: {textoContratacion(plan)}</p>
          <label className="switch-label">
            <span>Visible en el área</span>
            <input type="checkbox" role="switch" checked={f.visible} onChange={(e) => onCambio({ visible: e.target.checked })} />
          </label>
          <label className="switch-label">
            <span>Renovación manual disponible</span>
            <input type="checkbox" role="switch" checked={f.renovacion_manual} onChange={(e) => onCambio({ renovacion_manual: e.target.checked })} />
          </label>
          <button type="submit" className="button" disabled={enviando}>
            {enviando ? <LoaderCircle className="spin" size={17} aria-hidden="true" /> : <Save size={17} aria-hidden="true" />} {enviando ? 'Guardando…' : 'Guardar cambios'}
          </button>
          <a href="/admin/area-penasagra/planes" className="cancel-link">
            Volver a los planes
          </a>
          <div ref={refAviso} tabIndex={-1} className="area-admin-aviso-accion">
            {aviso?.tipo === 'ok' && (
              <p className="success-message" role="status">
                <Check size={16} aria-hidden="true" /> {aviso.texto}
              </p>
            )}
            {aviso && aviso.tipo !== 'ok' && (
              <div className="error-message area-admin-error" role="alert">
                <span>{aviso.texto}</span>
                {aviso.tipo === 'conflicto' && (
                  <button type="button" className="button secondary" onClick={onRecargar}>
                    <RotateCw size={16} aria-hidden="true" /> Recargar el plan
                  </button>
                )}
              </div>
            )}
          </div>
        </aside>
      </form>
    </>
  );
}

const ORDEN_CAMPOS: Campo[] = ['nombre', 'importe', 'descripcion'];
const ID_CAMPO: Record<Campo, string> = { nombre: 'plan-nombre', importe: 'plan-importe', descripcion: 'plan-descripcion' };

export default function EditorPlan({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const valido = /^[1-9][0-9]{0,9}$/.test(id);
  const { estado, setEstado, cargar } = useDatosPanel<PlanPanel>(`/api/admin/area/planes/${valido ? id : 0}`, onSinSesion);
  const [f, setF] = useState<FormularioPlan | null>(null);
  const [errores, setErrores] = useState<ErroresPlan>({});
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState<Aviso | null>(null);
  const refAviso = useRef<HTMLDivElement>(null);

  // Cada lectura de la API (al cargar, al guardar o al recargar tras un conflicto) rellena el
  // formulario con los datos actuales; mientras se escribe, `estado` no cambia.
  useEffect(() => {
    if (estado.tipo === 'ok') setF(formularioDePlan(estado.datos));
  }, [estado]);

  useEffect(() => {
    if (aviso) refAviso.current?.focus();
  }, [aviso]);

  if (estado.tipo === 'carga') return <Cargando texto="Cargando el plan…" />;
  if (estado.tipo === 'error')
    return estado.noExiste ? (
      <section className="admin-card">
        <h2>Este plan no existe.</h2>
        <a href="/admin/area-penasagra/planes">Volver a los planes</a>
      </section>
    ) : (
      <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
    );
  const plan = estado.datos;
  const formulario = f ?? formularioDePlan(plan);

  async function guardar(e: FormEvent) {
    e.preventDefault();
    const encontrados = validarPlan(formulario);
    setErrores(encontrados);
    setAviso(null);
    const primero = ORDEN_CAMPOS.find((c) => encontrados[c]);
    if (primero) {
      document.getElementById(ID_CAMPO[primero])?.focus();
      return;
    }
    setEnviando(true);
    const r = await pedirPanel<PlanPanel>(`/api/admin/area/planes/${plan.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(cuerpoPlan(formulario, plan.version)),
    });
    setEnviando(false);
    if (r.tipo === 'ok') {
      setEstado({ tipo: 'ok', datos: r.datos });
      setAviso({ tipo: 'ok', texto: 'Plan guardado.' });
    } else if (r.tipo === 'sin_sesion') onSinSesion();
    else if (r.tipo === 'conflicto') setAviso({ tipo: 'conflicto', texto: CONFLICTO_PLAN });
    else if (r.tipo === 'no_disponible') setAviso({ tipo: 'error', texto: 'Este plan no existe.' });
    else setAviso({ tipo: 'error', texto: r.mensaje });
  }

  return (
    <VistaEditorPlan
      plan={plan}
      f={formulario}
      errores={errores}
      enviando={enviando}
      aviso={aviso}
      refAviso={refAviso}
      onCambio={(cambios) => {
        setF({ ...formulario, ...cambios });
        if (aviso?.tipo === 'ok') setAviso(null);
      }}
      onGuardar={(e) => void guardar(e)}
      onRecargar={() => {
        setAviso(null);
        setErrores({});
        void cargar();
      }}
    />
  );
}
