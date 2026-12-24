/**
 * Ajustes del área (feature 017 · US7, FR-032–FR-036, research R14 y R15): los días de aviso, el
 * aviso de caducidad y las horas para la alerta, con la `version` leída (409 si otra persona guardó
 * antes). El horario de envío (decisión P32) y las plantillas de los correos se consultan, pero no se
 * editan. Cambiar los días solo afecta a los avisos que aún no se han creado.
 *
 * Feature 019 (FR-001): quién puede usar el Pasaporte. Nace cerrado y se abre aquí.
 * Feature 024 (FR-010, P43): la información a los socios. Nace apagada, hasta que la asociación
 * confirme que puede escribirles.
 */
import { useEffect, useRef, useState, type FormEvent, type Ref } from 'react';
import { Check, CircleAlert, Clock, LoaderCircle, RotateCw, Save } from 'lucide-react';
import { Ayuda, descritoPor } from '@/area/componentes/Campo';
import type { AccesoPasaporte } from '@/area/lib/pasaporte';
import { pedirPanel, type AjustesPanel, type PlantillaFila } from './lib/api';
import { Cargando, ErrorCarga, useDatosPanel } from './comun';

export const RUTA_AJUSTES = '/admin/area-penasagra/ajustes';
export const DIAS_MAX = 90;
export const DIAS_CUANTOS = 5;
export const HORAS_MIN = 2;
export const HORAS_MAX = 72;
export const ERROR_DIAS = `Escribe números enteros de 1 a ${DIAS_MAX}, sin repetir, separados por comas y cinco como máximo.`;
export const ERROR_HORAS = `Escribe un número entero de ${HORAS_MIN} a ${HORAS_MAX}.`;
export const SIN_RECORDATORIOS = 'Sin recordatorios: no se avisará a nadie antes de que termine su cuota ni antes de un cargo.';
export const CONFLICTO_AJUSTES =
  'Otra persona ha guardado estos ajustes mientras los editabas. No se ha sobrescrito nada: recárgalos para ver los actuales y vuelve a hacer tus cambios.';
export const AJUSTES_GUARDADOS = 'Ajustes guardados. Los de los avisos se aplican a los que aún no se han creado.';

/** Quién usa el Pasaporte, y qué supone (feature 019, FR-001 a FR-003). */
export const ACCESOS_PASAPORTE: readonly [AccesoPasaporte, string, string][] = [
  ['cerrado', 'Cerrado', 'Nadie lo usa: en el área se anuncia como «Próximamente». Lo ya vinculado se conserva.'],
  ['cuentas', 'Abierto a todas las cuentas', 'Cualquier corredor con el correo verificado, sea socio o no.'],
  ['socios', 'Solo para socios', 'Quien ha sido socio consulta su historial y sus diplomas; para pedir más, su membresía tiene que estar activa.'],
];

/** Qué confirmar antes de encenderla (feature 024, P43). La base legal la decide la asociación. */
export const ANTES_DE_INFORMAR =
  'Antes de activarla, la asociación tiene que confirmar con quien lleve sus asuntos legales que puede escribir a sus socios sin pedirles permiso, y para qué. Apagada, estos envíos se pueden escribir y probar, pero no salen; los que ya estén saliendo no se paran.';

export type FormularioAjustes = { dias: string; caducidad: boolean; horas: string; pasaporte: AccesoPasaporte; informacion: boolean };
export type ErroresAjustes = { dias?: string; horas?: string };

export function formularioDeAjustes(a: AjustesPanel): FormularioAjustes {
  return { dias: a.dias_aviso.join(', '), caducidad: a.aviso_caducidad, horas: String(a.horas_alerta), pasaporte: a.pasaporte_acceso, informacion: a.informacion_a_socios };
}

/** «30, 7, 1» → [30, 7, 1], de mayor a menor; vacío, ninguno; nulo si algo no vale (FR-033). */
export function leerDias(texto: string): number[] | null {
  if (!texto.trim()) return [];
  const partes = texto.split(',').map((p) => p.trim());
  if (partes.some((p) => !/^[0-9]{1,3}$/.test(p))) return null;
  const dias = partes.map(Number);
  const validos = dias.every((d) => d >= 1 && d <= DIAS_MAX) && new Set(dias).size === dias.length && dias.length <= DIAS_CUANTOS;
  return validos ? dias.sort((a, b) => b - a) : null;
}

export function leerHoras(texto: string): number | null {
  if (!/^[0-9]{1,3}$/.test(texto.trim())) return null;
  const horas = Number(texto);
  return horas >= HORAS_MIN && horas <= HORAS_MAX ? horas : null;
}

export function validarAjustes(f: FormularioAjustes): ErroresAjustes {
  const errores: ErroresAjustes = {};
  if (leerDias(f.dias) === null) errores.dias = ERROR_DIAS;
  if (leerHoras(f.horas) === null) errores.horas = ERROR_HORAS;
  return errores;
}

/** Qué supone lo escrito: «Se avisará 30, 7 y 1 día antes.» */
export function resumenDias(dias: number[]): string {
  if (!dias.length) return SIN_RECORDATORIOS;
  const lista = dias.length > 1 ? `${dias.slice(0, -1).join(', ')} y ${dias[dias.length - 1]}` : String(dias[0]);
  return `Se avisará ${lista} ${dias[dias.length - 1] === 1 ? 'día' : 'días'} antes.`;
}

type Aviso = { tipo: 'ok' | 'error' | 'conflicto'; texto: string };
type PropsVista = {
  a: AjustesPanel;
  f: FormularioAjustes;
  errores?: ErroresAjustes;
  enviando?: boolean;
  aviso?: Aviso | null;
  onCambio?: (c: Partial<FormularioAjustes>) => void;
  onGuardar?: (e: FormEvent) => void;
  onRecargar?: () => void;
  refAviso?: Ref<HTMLDivElement>;
};

export function VistaAjustes({ a, f, errores = {}, enviando = false, aviso = null, onCambio = () => {}, onGuardar, onRecargar, refAviso }: PropsVista) {
  const dias = leerDias(f.dias);
  return (
    <form className="admin-editor area-admin-ajustes" noValidate onSubmit={onGuardar}>
      <div className="area-admin-columna">
        <section className="admin-card">
          <h3>Avisos automáticos</h3>
          <div className="editor-fields">
            <div className="area-campo wide">
              <label htmlFor="ajustes-dias">Días de aviso antes del fin de la cuota</label>
              <input
                id="ajustes-dias"
                inputMode="text"
                autoComplete="off"
                placeholder="Ninguno"
                maxLength={40}
                value={f.dias}
                aria-invalid={errores.dias ? true : undefined}
                aria-describedby={descritoPor('ajustes-dias', true, Boolean(errores.dias))}
                onChange={(e) => onCambio({ dias: e.target.value })}
              />
              <Ayuda
                id="ajustes-dias"
                ayuda={
                  <>
                    Hasta cinco días, separados por comas. Sirven para la cuota que termina y para el próximo cargo. Déjalo vacío para no enviar recordatorios.
                    {dias && <strong className="area-admin-dias"> {resumenDias(dias)}</strong>}
                  </>
                }
                error={errores.dias}
              />
            </div>
          </div>
          <label className="switch-label">
            <div>
              <strong>Aviso de membresía caducada</strong>
              <p>Se envía cuando termina la cuota y la persona no ha renovado.</p>
            </div>
            <input type="checkbox" role="switch" checked={f.caducidad} onChange={(e) => onCambio({ caducidad: e.target.checked })} />
          </label>
          <div className="editor-fields">
            <div className="area-campo">
              <label htmlFor="ajustes-horas">Horas para la alerta de los procesos</label>
              <input
                id="ajustes-horas"
                inputMode="numeric"
                autoComplete="off"
                maxLength={3}
                value={f.horas}
                aria-invalid={errores.horas ? true : undefined}
                aria-describedby={descritoPor('ajustes-horas', true, Boolean(errores.horas))}
                onChange={(e) => onCambio({ horas: e.target.value })}
              />
              <Ayuda id="ajustes-horas" ayuda={`De ${HORAS_MIN} a ${HORAS_MAX}. Si los avisos o el correo pasan ese tiempo sin funcionar, el resumen del área lo avisa.`} error={errores.horas} />
            </div>
          </div>
        </section>
        <section className="admin-card" aria-labelledby="ajustes-pasaporte">
          <h3 id="ajustes-pasaporte">Pasaporte</h3>
          <fieldset className="area-admin-reenviables area-admin-acceso">
            <legend>Quién puede usarlo</legend>
            {ACCESOS_PASAPORTE.map(([valor, titulo, texto]) => (
              <label key={valor}>
                <input type="radio" name="ajustes-pasaporte" value={valor} checked={f.pasaporte === valor} onChange={() => onCambio({ pasaporte: valor })} />
                <span>
                  <strong>{titulo}</strong>
                  <small>{texto}</small>
                </span>
              </label>
            ))}
          </fieldset>
        </section>
        <section className="admin-card area-admin-informacion" aria-labelledby="ajustes-informacion">
          <h3 id="ajustes-informacion">Comunicaciones</h3>
          <label className="switch-label">
            <div>
              <strong>Información a los socios</strong>
              <p>Permite escribir a todos los socios vigentes, también a quien no ha marcado en su perfil que quiere recibir novedades.</p>
            </div>
            <input type="checkbox" role="switch" checked={f.informacion} aria-describedby="ajustes-informacion-antes" onChange={(e) => onCambio({ informacion: e.target.checked })} />
          </label>
          <p id="ajustes-informacion-antes" className="area-admin-alerta-bloque">
            <CircleAlert size={16} aria-hidden="true" /> {ANTES_DE_INFORMAR}
          </p>
        </section>
      </div>
      <aside className="admin-card publish-card area-admin-estado">
        <h3>Horario de envío</h3>
        <p>
          <Clock size={15} aria-hidden="true" className="area-admin-icono-texto" /> De {a.horario.desde} a {a.horario.hasta}, hora peninsular.
        </p>
        <p>Los recordatorios y el aviso de caducidad salen dentro de ese horario, que no se puede cambiar aquí. Las confirmaciones y los reenvíos salen a cualquier hora.</p>
        <button type="submit" className="button" disabled={enviando}>
          {enviando ? <LoaderCircle className="spin" size={17} aria-hidden="true" /> : <Save size={17} aria-hidden="true" />} {enviando ? 'Guardando…' : 'Guardar cambios'}
        </button>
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
                  <RotateCw size={16} aria-hidden="true" /> Recargar los ajustes
                </button>
              )}
            </div>
          )}
        </div>
      </aside>
    </form>
  );
}

/** Las plantillas, con cuándo sale cada una y su asunto. Solo se consultan (FR-036). */
export function ListaPlantillas({ plantillas }: { plantillas: PlantillaFila[] }) {
  return (
    <div className="admin-table-wrap" role="region" aria-label="Plantillas de los correos" tabIndex={0}>
      <table className="admin-table area-admin-plantillas">
        <thead>
          <tr>
            <th scope="col">Correo</th>
            <th scope="col">Asunto</th>
            <th scope="col">Cuándo se envía</th>
          </tr>
        </thead>
        <tbody>
          {plantillas.map((p) => (
            <tr key={p.nombre}>
              <td>
                <a href={`${RUTA_AJUSTES}/${p.nombre}`} className="area-admin-nombre">
                  <strong>{p.titulo}</strong>
                </a>
              </td>
              <td>{p.asunto}</td>
              <td>{p.cuando}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Plantillas({ onSinSesion }: { onSinSesion: () => void }) {
  const { estado, cargar } = useDatosPanel<{ plantillas: PlantillaFila[] }>('/api/admin/area/plantillas', onSinSesion);
  return (
    <section className="admin-card area-admin-bloque-plantillas" aria-labelledby="plantillas-titulo" aria-busy={estado.tipo === 'carga'}>
      <h3 id="plantillas-titulo">Plantillas de los correos</h3>
      <p className="area-admin-nota-lista">Abre una para ver su texto con datos de ejemplo. No se pueden editar desde el panel.</p>
      {estado.tipo === 'carga' ? (
        <p className="area-admin-cargando" role="status">
          Cargando plantillas…
        </p>
      ) : estado.tipo === 'error' ? (
        <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />
      ) : (
        <ListaPlantillas plantillas={estado.datos.plantillas} />
      )}
    </section>
  );
}

export default function Ajustes({ onSinSesion }: { onSinSesion: () => void }) {
  const { estado, setEstado, cargar } = useDatosPanel<AjustesPanel>('/api/admin/area/ajustes', onSinSesion);
  const [f, setF] = useState<FormularioAjustes | null>(null);
  const [errores, setErrores] = useState<ErroresAjustes>({});
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState<Aviso | null>(null);
  const refAviso = useRef<HTMLDivElement>(null);

  // Cada lectura de la API rellena el formulario; mientras se escribe, `estado` no cambia.
  useEffect(() => {
    if (estado.tipo === 'ok') setF(formularioDeAjustes(estado.datos));
  }, [estado]);

  useEffect(() => {
    if (aviso) refAviso.current?.focus();
  }, [aviso]);

  if (estado.tipo === 'carga') return <Cargando texto="Cargando los ajustes…" />;
  if (estado.tipo === 'error') return <ErrorCarga mensaje={estado.mensaje} onReintentar={cargar} />;
  const actuales = estado.datos;
  const formulario = f ?? formularioDeAjustes(actuales);

  async function guardar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    const encontrados = validarAjustes(formulario);
    setErrores(encontrados);
    setAviso(null);
    if (encontrados.dias || encontrados.horas) {
      document.getElementById(encontrados.dias ? 'ajustes-dias' : 'ajustes-horas')?.focus();
      return;
    }
    setEnviando(true);
    const r = await pedirPanel<AjustesPanel>('/api/admin/area/ajustes', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ dias_aviso: leerDias(formulario.dias), aviso_caducidad: formulario.caducidad, horas_alerta: leerHoras(formulario.horas), pasaporte_acceso: formulario.pasaporte, informacion_a_socios: formulario.informacion, version: actuales.version }),
    });
    setEnviando(false);
    if (r.tipo === 'ok') {
      setEstado({ tipo: 'ok', datos: r.datos });
      setAviso({ tipo: 'ok', texto: AJUSTES_GUARDADOS });
    } else if (r.tipo === 'sin_sesion') onSinSesion();
    else if (r.tipo === 'conflicto') setAviso({ tipo: 'conflicto', texto: CONFLICTO_AJUSTES });
    else setAviso({ tipo: 'error', texto: 'mensaje' in r ? r.mensaje : 'Los ajustes del área no están disponibles.' });
  }

  return (
    <>
      <VistaAjustes
        a={actuales}
        f={formulario}
        errores={errores}
        enviando={enviando}
        aviso={aviso}
        refAviso={refAviso}
        onCambio={(c) => {
          // Al guardar se vuelve a rellenar: lo tecleado entretanto se perdería sin avisar.
          if (enviando) return;
          setF({ ...formulario, ...c });
          if (aviso?.tipo === 'ok') setAviso(null);
        }}
        onGuardar={(e) => void guardar(e)}
        onRecargar={() => {
          setAviso(null);
          setErrores({});
          void cargar();
        }}
      />
      <Plantillas onSinSesion={onSinSesion} />
    </>
  );
}
