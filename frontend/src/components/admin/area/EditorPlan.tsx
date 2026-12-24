/**
 * Editor de un plan en el panel (feature 014, US7, FR-038–FR-040, research R14), con el patrón
 * `admin-editor` de los demás editores y la lámina 12 «Editar plan». Se editan el nombre, la
 * descripción, el importe (se escribe en euros y se envía en céntimos), la visibilidad y la
 * renovación manual, con la `version` leída (409 si otra persona guardó antes). Nunca se propone
 * un importe.
 *
 * Feature 015 · US9 (FR-049, FR-050, research R14): la referencia de precio único se edita y el
 * servidor la comprueba en Stripe al guardar; si no vale, el 409 trae el motivo y se muestra tal
 * cual. El editor dice también cómo están los pagos en línea.
 *
 * Feature 016 · US1 y US10 (FR-035, FR-048): la renovación automática y su precio recurrente se
 * editan igual. Cambiar la cuota desactiva las renovaciones aceptadas por la anterior (decisión P29):
 * si hay alguna, se dice a cuántos socios afecta y se pide confirmarlo antes de guardar.
 */
import { useEffect, useRef, useState, type FormEvent, type Ref } from 'react';
import { Check, ChevronLeft, CreditCard, LoaderCircle, RotateCw, Save } from 'lucide-react';
import { Ayuda, descritoPor } from '@/area/componentes/Campo';
import Dialogo from '@/area/componentes/Dialogo';
import { centimosDeEuros, euros } from '@/area/lib/formato';
import { pedirPanel, type ConfiguracionPagos, type EstadoPagos, type PlanCambio, type PlanPanel } from './lib/api';
import { Cargando, ErrorCarga, useDatosPanel } from './comun';
import { ESTADOS_PAGOS } from './lib/formato';
import { socios, textoAutomatica, textoContratacion, textoImporte } from './Planes';

export const NOMBRE_MAX = 60;
export const DESCRIPCION_MAX = 1000;
export const IMPORTE_MAX = 100_000_000;
export const NOTA_PAGO_EN_LINEA =
  'Los precios de Stripe no se modifican. Para cambiar la cuota, crea antes los nuevos en Stripe y guarda aquí el importe y sus referencias a la vez.';
/** Ayuda del precio recurrente (feature 016 · US1, FR-048). */
export const AYUDA_PRECIO_RECURRENTE =
  'La que cobra la renovación automática. Al guardar se comprueba en Stripe que existe, está activa, es anual, en euros, del mismo modo (pruebas o real) y cobra el importe del plan.';
/** Ayuda del precio único (US9, R14): lo que el servidor comprueba en Stripe al guardar. */
export const AYUDA_PRECIO_UNICO =
  'Cópiala de Stripe: empieza por «price_». Al guardar se comprueba en Stripe que existe, está activa, es de pago único, en euros, del mismo modo (pruebas o real) y cobra el importe del plan. Déjala vacía para que esta modalidad no se pueda pagar en línea.';
export const ERROR_PRECIO = 'Escribe la referencia tal como la da Stripe: «price_» seguido de letras y números.';
/** El 409 de versión de la API; cualquier otro 409 del plan es el motivo del precio (R14). */
export const CONFLICTO_VERSION_API = 'Otra persona ha modificado estos datos. Recarga la página antes de guardar.';
const PRECIO_PATRON = /^price_[A-Za-z0-9]{1,90}$/;
export const CONFLICTO_PLAN =
  'Otra persona ha guardado este plan mientras lo editabas. No se ha sobrescrito nada: recarga el plan para ver sus datos actuales y vuelve a hacer tus cambios.';

export type FormularioPlan = { nombre: string; descripcion: string; importe: string; precio: string; recurrente: string; visible: boolean; renovacion_manual: boolean; renovacion_automatica: boolean };
type Campo = 'nombre' | 'descripcion' | 'importe' | 'precio' | 'recurrente';
export type ErroresPlan = Partial<Record<Campo, string>>;

/** Céntimos en el formato en que se escriben: 2000 → «20,00»; sin importe, vacío. */
export function importeEnEuros(centimos: number | null): string {
  if (centimos === null) return '';
  return `${Math.floor(centimos / 100)},${String(centimos % 100).padStart(2, '0')}`;
}

export function formularioDePlan(plan: PlanPanel): FormularioPlan {
  return {
    nombre: plan.nombre,
    descripcion: plan.descripcion,
    importe: importeEnEuros(plan.importe_centimos),
    precio: plan.stripe_price_unico ?? '',
    recurrente: plan.stripe_price_recurrente ?? '',
    visible: plan.visible,
    renovacion_manual: plan.renovacion_manual,
    renovacion_automatica: plan.renovacion_automatica,
  };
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
  for (const campo of ['precio', 'recurrente'] as const) {
    const precio = f[campo].trim();
    if (precio && !PRECIO_PATRON.test(precio)) errores[campo] = ERROR_PRECIO;
  }
  return errores;
}

/**
 * A cuántos socios se les desactiva la renovación automática al guardar (P29, FR-035): a quienes
 * aceptaron otro importe. Dejar el plan sin importe no desactiva ninguna.
 */
export function renovacionesAfectadas(plan: PlanPanel, f: FormularioPlan): number {
  const importe = f.importe.trim() ? centimosDeEuros(f.importe) : null;
  return importe === null || importe === plan.importe_centimos ? 0 : plan.renovaciones_activas;
}

/** Lo que se envía: textos recortados, importe en céntimos (o nulo), precios (o nulos) y la versión. */
export function cuerpoPlan(f: FormularioPlan, version: number): PlanCambio {
  const importe = f.importe.trim();
  return {
    nombre: f.nombre.trim(),
    descripcion: f.descripcion.trim(),
    importe_centimos: importe ? centimosDeEuros(importe) : null,
    stripe_price_unico: f.precio.trim() || null,
    stripe_price_recurrente: f.recurrente.trim() || null,
    visible: f.visible,
    renovacion_manual: f.renovacion_manual,
    renovacion_automatica: f.renovacion_automatica,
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
  /** Estado de los pagos en línea (FR-050); nulo mientras se lee o si no se ha podido leer. */
  estadoPagos?: EstadoPagos | null;
  onCambio: (cambios: Partial<FormularioPlan>) => void;
  onGuardar: (e: FormEvent) => void;
  onRecargar: () => void;
  refAviso?: Ref<HTMLDivElement>;
};

export function VistaEditorPlan({ plan, f, errores, enviando, aviso, estadoPagos = null, onCambio, onGuardar, onRecargar, refAviso }: PropsVista) {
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
            {estadoPagos && (
              <p className="area-admin-estado-pagos">
                Pagos en línea: <strong>{ESTADOS_PAGOS[estadoPagos]}</strong>
              </p>
            )}
            <div className="editor-fields">
              <div className="area-campo wide">
                <label htmlFor="plan-precio-unico">Referencia de precio único</label>
                <input
                  id="plan-precio-unico"
                  autoComplete="off"
                  spellCheck={false}
                  placeholder="price_…"
                  value={f.precio}
                  aria-invalid={error('precio') ? true : undefined}
                  aria-describedby={descritoPor('plan-precio-unico', true, Boolean(error('precio')))}
                  onChange={(e) => onCambio({ precio: e.target.value })}
                />
                <Ayuda id="plan-precio-unico" ayuda={AYUDA_PRECIO_UNICO} error={error('precio')} />
              </div>
              <div className="area-campo wide">
                <label htmlFor="plan-precio-recurrente">Referencia de precio recurrente</label>
                <input
                  id="plan-precio-recurrente"
                  autoComplete="off"
                  spellCheck={false}
                  placeholder="price_…"
                  value={f.recurrente}
                  aria-invalid={error('recurrente') ? true : undefined}
                  aria-describedby={descritoPor('plan-precio-recurrente', true, Boolean(error('recurrente')))}
                  onChange={(e) => onCambio({ recurrente: e.target.value })}
                />
                <Ayuda id="plan-precio-recurrente" ayuda={AYUDA_PRECIO_RECURRENTE} error={error('recurrente')} />
              </div>
            </div>
            <label className="switch-label">
              <div>
                <strong>Renovación automática</strong>
                <p>Quien la elija paga la cuota cada año, hasta que la desactive. Quitarla aquí no cancela las que ya están en marcha.</p>
              </div>
              <input type="checkbox" role="switch" checked={f.renovacion_automatica} onChange={(e) => onCambio({ renovacion_automatica: e.target.checked })} />
            </label>
            <div className="info-bar">
              <CreditCard aria-hidden="true" />
              <p>{NOTA_PAGO_EN_LINEA}</p>
            </div>
          </section>
        </div>
        <aside className="admin-card publish-card area-admin-estado">
          <h3>Disponibilidad</h3>
          <p>{textoImporte(plan.importe_centimos)}.</p>
          <p>Contratación en línea: {textoContratacion(plan)}</p>
          <p>Renovación automática: {textoAutomatica(plan).replace(/\.$/, '')}.</p>
          {plan.renovaciones_activas > 0 && <p>La tienen en marcha {socios(plan.renovaciones_activas)}.</p>}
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

type PropsCuota = { abierto: boolean; plan: PlanPanel; f: FormularioPlan; onConfirmar: () => void; onCerrar: () => void };

/** Antes de cambiar la cuota: a cuántos socios se les desactiva la renovación y qué les pasa (P29). */
export function DialogoCuota({ abierto, plan, f, onConfirmar, onCerrar }: PropsCuota) {
  const n = renovacionesAfectadas(plan, f);
  return (
    <Dialogo abierto={abierto} titulo="¿Cambiar la cuota?" onCerrar={onCerrar}>
      <p>
        {`La cuota ${plan.nombre} pasará a ${euros(centimosDeEuros(f.importe) ?? 0)}. Se desactivará la renovación automática de ${socios(n)}, que `}
        {n === 1 ? 'aceptó' : 'aceptaron'} otro importe.
      </p>
      <p>Se les avisará por correo. Conservan lo que ya han pagado y, para seguir, tendrán que renovar como la primera vez. No se puede deshacer.</p>
      <div className="area-dialogo-botones">
        <button type="button" className="button secondary" onClick={onCerrar}>
          Cancelar
        </button>
        <button type="button" className="button" onClick={onConfirmar}>
          Cambiar la cuota
        </button>
      </div>
    </Dialogo>
  );
}

const ORDEN_CAMPOS: Campo[] = ['nombre', 'importe', 'descripcion', 'precio', 'recurrente'];
const ID_CAMPO: Record<Campo, string> = { nombre: 'plan-nombre', importe: 'plan-importe', descripcion: 'plan-descripcion', precio: 'plan-precio-unico', recurrente: 'plan-precio-recurrente' };

/** Aviso de un 409: el de versión ofrece recargar; los del precio dicen el motivo (R14). */
export function avisoConflicto(mensaje: string): Aviso {
  return mensaje === CONFLICTO_VERSION_API ? { tipo: 'conflicto', texto: CONFLICTO_PLAN } : { tipo: 'error', texto: mensaje };
}

export default function EditorPlan({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  const valido = /^[1-9][0-9]{0,9}$/.test(id);
  const { estado, setEstado, cargar } = useDatosPanel<PlanPanel>(`/api/admin/area/planes/${valido ? id : 0}`, onSinSesion);
  const [f, setF] = useState<FormularioPlan | null>(null);
  const [errores, setErrores] = useState<ErroresPlan>({});
  const [enviando, setEnviando] = useState(false);
  const [confirmando, setConfirmando] = useState(false);
  const [aviso, setAviso] = useState<Aviso | null>(null);
  const [estadoPagos, setEstadoPagos] = useState<EstadoPagos | null>(null);
  const refAviso = useRef<HTMLDivElement>(null);

  // El estado de los pagos es informativo: si no se puede leer, el editor funciona igual.
  useEffect(() => {
    let vivo = true;
    void pedirPanel<ConfiguracionPagos>('/api/admin/area/pagos/configuracion').then((r) => {
      if (vivo && r.tipo === 'ok') setEstadoPagos(r.datos.estado_pagos);
    });
    return () => {
      vivo = false;
    };
  }, []);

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

  function revisar(e: FormEvent) {
    e.preventDefault();
    const encontrados = validarPlan(formulario);
    setErrores(encontrados);
    setAviso(null);
    const primero = ORDEN_CAMPOS.find((c) => encontrados[c]);
    if (primero) {
      document.getElementById(ID_CAMPO[primero])?.focus();
      return;
    }
    if (renovacionesAfectadas(plan, formulario) > 0) setConfirmando(true);
    else void guardar();
  }

  async function guardar() {
    setConfirmando(false);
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
    else if (r.tipo === 'conflicto') setAviso(avisoConflicto(r.mensaje));
    else if (r.tipo === 'no_disponible') setAviso({ tipo: 'error', texto: 'Este plan no existe.' });
    else setAviso({ tipo: 'error', texto: r.mensaje });
  }

  return (
    <>
      <VistaEditorPlan
        plan={plan}
        f={formulario}
        errores={errores}
        enviando={enviando}
        aviso={aviso}
        estadoPagos={estadoPagos}
        refAviso={refAviso}
        onCambio={(cambios) => {
          // Al guardar se vuelve a rellenar: lo tecleado entretanto se perdería sin avisar.
          if (enviando) return;
          setF({ ...formulario, ...cambios });
          if (aviso?.tipo === 'ok') setAviso(null);
        }}
        onGuardar={revisar}
        onRecargar={() => {
          setAviso(null);
          setErrores({});
          void cargar();
        }}
      />
      <DialogoCuota abierto={confirmando} plan={plan} f={formulario} onConfirmar={() => void guardar()} onCerrar={() => setConfirmando(false)} />
    </>
  );
}
