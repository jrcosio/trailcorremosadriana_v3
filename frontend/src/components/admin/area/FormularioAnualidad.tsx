/**
 * Alta manual o de cortesía desde el panel (feature 014, US1, research R16, P15 y P23). Diálogo
 * con modalidad, origen, medio, importe en euros, motivo y fecha de cobro. La confirmación dice
 * cuándo empezará la anualidad (`inicio_siguiente` de la ficha) y reenvía ese inicio: si otra
 * alta lo cambió entretanto, la API responde 409, la ficha se recarga y se vuelve a confirmar.
 * Una anualidad manual nunca se presenta como un pago en línea.
 */
import Dialogo from '@/area/componentes/Dialogo';
import { Ayuda, descritoPor, Selector } from '@/area/componentes/Campo';
import { centimosDeEuros, euros, fechaHoraPeninsular } from '@/area/lib/formato';
import { campoDelMensaje } from '@/area/lib/validacion';
import type { AltaAnualidad, CodigoPlan, MedioPago } from './lib/api';
import { errorMotivo, MEDIOS_PAGO, MOTIVO_MAX, ORIGENES } from './lib/formato';

export type OrigenAlta = 'manual' | 'cortesia';
export type DatosAlta = { plan: CodigoPlan; origen: OrigenAlta; medio: MedioPago | ''; importe: string; motivo: string; cobrado_el: string };
export type CampoAlta = 'plan' | 'origen' | 'medio' | 'importe' | 'motivo' | 'cobrado_el';
export type ErroresAlta = Partial<Record<CampoAlta, string>>;

export const ALTA_INICIAL: DatosAlta = { plan: 'base', origen: 'manual', medio: '', importe: '', motivo: '', cobrado_el: '' };
export const ORDEN_ALTA: readonly CampoAlta[] = ['plan', 'origen', 'medio', 'importe', 'motivo', 'cobrado_el'];
/** Mismo tope que la API (100 000 000 céntimos). */
const IMPORTE_MAX = 100_000_000;

/** Modalidades del alta: las dos de la asociación (FR-037). */
export const MODALIDADES: Record<CodigoPlan, string> = { base: 'Base', colaborador: 'Colaborador' };

/** Mensajes «Revisa el campo «…».» de la API → campo del formulario. */
export const CAMPOS_DEL_MENSAJE: Record<CampoAlta, RegExp> = {
  plan: /«modalidad»/,
  origen: /«origen»/,
  medio: /«medio de pago»/,
  importe: /«importe»/,
  motivo: /«motivo»/,
  cobrado_el: /«fecha de cobro»/,
};

const HOY = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid', year: 'numeric', month: '2-digit', day: '2-digit' });

/** Fecha de hoy en la península, `AAAA-MM-DD` (tope de la fecha de cobro, P23). */
export function hoyPeninsular(ahora: Date = new Date()): string {
  return HOY.format(ahora);
}

/** Cuándo empezará la anualidad: ahora, o al terminar la última registrada (R2). */
export function textoInicio(inicio: string | null): string {
  return inicio ? `Empezará el ${fechaHoraPeninsular(inicio)}, cuando termine la que está registrada, y durará doce meses.` : 'Empezará ahora y durará doce meses.';
}

/** Errores antes de enviar, con las mismas reglas que la API (data-model «Validación»). */
export function validarAlta(d: DatosAlta, hoy: string): ErroresAlta {
  const errores: ErroresAlta = {};
  if (d.origen === 'manual') {
    if (!d.medio) errores.medio = 'Elige cómo se ha cobrado.';
    const centimos = centimosDeEuros(d.importe);
    if (centimos === null) errores.importe = 'Escribe el importe en euros, por ejemplo 20 o 20,50.';
    else if (centimos <= 0) errores.importe = 'El importe tiene que ser mayor que cero.';
    else if (centimos > IMPORTE_MAX) errores.importe = `El importe no puede pasar de ${euros(IMPORTE_MAX)}.`;
    if (d.cobrado_el && d.cobrado_el > hoy) errores.cobrado_el = 'La fecha de cobro no puede ser posterior a hoy.';
  }
  const motivo = errorMotivo(d.motivo);
  if (motivo) errores.motivo = motivo;
  return errores;
}

/** Cuerpo de `POST /api/admin/area/cuentas/{id}/anualidades`. */
export function cuerpoAlta(d: DatosAlta, inicioPrevisto: string | null): AltaAnualidad {
  if (d.origen === 'cortesia') return { plan: d.plan, origen: 'cortesia', importe_centimos: 0, motivo: d.motivo.trim(), inicio_previsto: inicioPrevisto };
  return {
    plan: d.plan,
    origen: 'manual',
    medio: d.medio || null,
    importe_centimos: centimosDeEuros(d.importe) ?? 0,
    motivo: d.motivo.trim(),
    cobrado_el: d.cobrado_el || null,
    inicio_previsto: inicioPrevisto,
  };
}

/** Campo al que se refiere un error 400 de la API, si lo nombra. */
export function campoDeError(mensaje: string): CampoAlta | null {
  return campoDelMensaje(mensaje, CAMPOS_DEL_MENSAJE);
}

type Props = {
  abierto: boolean;
  nombre: string;
  datos: DatosAlta;
  errores: ErroresAlta;
  /** `inicio_siguiente` de la ficha: nulo = «empezará ahora». */
  inicio: string | null;
  hoy: string;
  enviando: boolean;
  errorGeneral: string | null;
  onCambio: (d: DatosAlta) => void;
  onEnviar: () => void;
  onCerrar: () => void;
};

export function FormularioAnualidad({ abierto, nombre, datos, errores, inicio, hoy, enviando, errorGeneral, onCambio, onEnviar, onCerrar }: Props) {
  const cambiar = (c: Partial<DatosAlta>) => onCambio({ ...datos, ...c });
  const manual = datos.origen === 'manual';
  return (
    <Dialogo abierto={abierto} titulo="Registrar anualidad" onCerrar={onCerrar}>
      <form
        noValidate
        className="area-alta"
        onSubmit={(e) => {
          e.preventDefault();
          onEnviar();
        }}
      >
        <p>
          Anualidad de {nombre}, cobrada fuera del pago en línea o concedida como cortesía. Quedará registrada con tu usuario y nunca figurará como un pago en línea.
        </p>
        {errorGeneral && (
          <p className="error-message" role="alert">
            {errorGeneral}
          </p>
        )}
        <Selector id="alta-plan" etiqueta="Modalidad" value={datos.plan} error={errores.plan} onChange={(e) => cambiar({ plan: e.target.value as CodigoPlan })}>
          {(Object.keys(MODALIDADES) as CodigoPlan[]).map((c) => (
            <option key={c} value={c}>
              {MODALIDADES[c]}
            </option>
          ))}
        </Selector>
        <fieldset className="area-alta-origen" aria-describedby={errores.origen ? 'alta-origen-error' : undefined}>
          <legend>Origen</legend>
          {(['manual', 'cortesia'] as const).map((o) => (
            <label key={o} className="area-casilla-etiqueta">
              <input type="radio" id={`alta-origen-${o}`} name="alta-origen" value={o} checked={datos.origen === o} onChange={() => cambiar({ origen: o, ...(o === 'cortesia' ? { medio: '', importe: '', cobrado_el: '' } : {}) })} />
              <span>{o === 'manual' ? `${ORIGENES.manual} (efectivo, Bizum o transferencia)` : ORIGENES.cortesia}</span>
            </label>
          ))}
          <Ayuda id="alta-origen" error={errores.origen} />
        </fieldset>
        {manual && (
          <Selector id="alta-medio" etiqueta="Medio de pago" value={datos.medio} error={errores.medio} required onChange={(e) => cambiar({ medio: e.target.value as MedioPago | '' })}>
            <option value="">Elige uno</option>
            {(Object.keys(MEDIOS_PAGO) as MedioPago[]).map((m) => (
              <option key={m} value={m}>
                {MEDIOS_PAGO[m]}
              </option>
            ))}
          </Selector>
        )}
        <div className="area-campo">
          <label htmlFor="alta-importe">Importe (€)</label>
          {manual ? (
            <input
              id="alta-importe"
              inputMode="decimal"
              autoComplete="off"
              required
              value={datos.importe}
              aria-invalid={errores.importe ? true : undefined}
              aria-describedby={descritoPor('alta-importe', true, Boolean(errores.importe))}
              onChange={(e) => cambiar({ importe: e.target.value })}
            />
          ) : (
            <input id="alta-importe" readOnly value="0" aria-describedby="alta-importe-ayuda" />
          )}
          <Ayuda id="alta-importe" ayuda={manual ? 'Lo cobrado, en euros: por ejemplo 20 o 20,50.' : 'Una cortesía no tiene importe.'} error={errores.importe} />
        </div>
        <div className="area-campo">
          <label htmlFor="alta-motivo">Motivo</label>
          <textarea
            id="alta-motivo"
            rows={3}
            maxLength={MOTIVO_MAX}
            required
            value={datos.motivo}
            aria-invalid={errores.motivo ? true : undefined}
            aria-describedby={descritoPor('alta-motivo', true, Boolean(errores.motivo))}
            onChange={(e) => cambiar({ motivo: e.target.value })}
          />
          <Ayuda id="alta-motivo" ayuda="Queda en el registro de auditoría junto a tu usuario." error={errores.motivo} />
        </div>
        {manual && (
          <div className="area-campo">
            <label htmlFor="alta-cobrado">
              Fecha de cobro<span className="area-opcional"> (opcional)</span>
            </label>
            <input
              id="alta-cobrado"
              type="date"
              max={hoy}
              value={datos.cobrado_el}
              aria-invalid={errores.cobrado_el ? true : undefined}
              aria-describedby={descritoPor('alta-cobrado', true, Boolean(errores.cobrado_el))}
              onChange={(e) => cambiar({ cobrado_el: e.target.value })}
            />
            <Ayuda id="alta-cobrado" ayuda="Solo informativa: no cambia cuándo empieza la anualidad." error={errores.cobrado_el} />
          </div>
        )}
        <p className="area-alta-inicio">
          <strong>{textoInicio(inicio)}</strong>
        </p>
        <div className="area-dialogo-botones">
          <button type="button" className="button secondary" onClick={onCerrar}>
            Cancelar
          </button>
          <button type="submit" className="button" disabled={enviando}>
            Registrar anualidad
          </button>
        </div>
      </form>
    </Dialogo>
  );
}
