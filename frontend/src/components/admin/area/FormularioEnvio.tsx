/**
 * Lo que se escribe y a quién (feature 024 · US1, US2 y US8; FR-002, FR-003, FR-007 a FR-009, FR-012
 * y FR-032). Para guardar un borrador basta el asunto; mientras se elige, dice a cuántos llegaría.
 */
import { useCallback, useEffect, useState, type ReactNode } from 'react';
import Campo, { AreaTexto, Ayuda, Selector } from '@/area/componentes/Campo';
import { PieEnvio, useEnvio, type PropsEnvio } from '@/area/componentes/envio';
import { pedirPanel, type PlanPanel } from './lib/api';
import { audienciasDe, AUDIENCIAS, campoDe, CAMPOS_ENVIO, CATEGORIAS, conCategoria, enlazable, envioDe, EXPLICA_AUDIENCIA, EXPLICA_CATEGORIA, LIMITES, PUBLICACION_SOLO_SOCIOS, publicadas, RUTA_COMUNICACIONES, urlDePrevision, validar, type Audiencia, type Categoria, type CuerpoEnvio, type DatosEnvio, type PublicacionEnlazada } from './lib/envios';
import { fechaDia, type PublicacionFila } from './lib/publicaciones';
import { Cargando, ErrorCarga } from './comun';
import Recuento, { usePrevision } from './Recuento';

export type Modalidad = Pick<PlanPanel, 'id' | 'nombre'>;
export type Opcion = { id: number; texto: string; audiencia: PublicacionEnlazada['audiencia'] };
export type Listas = { modalidades: Modalidad[]; publicaciones: PublicacionFila[] };

/**
 * Las modalidades y las publicaciones que se pueden elegir. Se piden antes de enseñar el formulario:
 * así un fallo aquí no se lleva por delante nada escrito.
 */
export function ConListas({ onSinSesion, children }: { onSinSesion: () => void; children: (listas: Listas) => ReactNode }) {
  const [listas, setListas] = useState<Listas | null>(null);
  const [fallo, setFallo] = useState('');
  const cargar = useCallback(async () => {
    setFallo('');
    const [planes, publicaciones] = await Promise.all([pedirPanel<{ planes: Modalidad[] }>('/api/admin/area/planes'), publicadas()]);
    if (planes.tipo === 'ok' && publicaciones.tipo === 'ok') return setListas({ modalidades: planes.datos.planes, publicaciones: publicaciones.datos });
    if (planes.tipo === 'sin_sesion' || publicaciones.tipo === 'sin_sesion') return onSinSesion();
    const malo = planes.tipo === 'ok' ? publicaciones : planes;
    setFallo('mensaje' in malo ? malo.mensaje : 'No se han podido cargar los datos.');
    // Sin `onSinSesion`: es otra función en cada render y repetiría la carga.
  }, []);
  useEffect(() => void cargar(), [cargar]);
  if (listas) return children(listas);
  return fallo ? <ErrorCarga mensaje={fallo} onReintentar={() => void cargar()} /> : <Cargando texto="Cargando el formulario…" />;
}

/** Las publicadas y, si la enlazada ya no lo está, también ella: se ve qué hay y se puede quitar. */
export function opcionesPublicacion(publicaciones: PublicacionFila[], actual?: PublicacionEnlazada | null): Opcion[] {
  const opciones = publicaciones.map((p) => ({ id: p.id, audiencia: p.audiencia, texto: [p.titulo, fechaDia(p.fecha), p.audiencia === 'socios' && 'solo socios'].filter(Boolean).join(' · ') }));
  if (!actual || opciones.some((o) => o.id === actual.id)) return opciones;
  return [{ id: actual.id, audiencia: actual.audiencia, texto: `${actual.titulo} · ya no está publicada` }, ...opciones];
}

type Props = Omit<PropsEnvio<DatosEnvio, CuerpoEnvio>, 'volver' | 'acceso'> & { modalidades: Modalidad[]; publicaciones: Opcion[] };

export default function FormularioEnvio({ modalidades, publicaciones, ...props }: Props) {
  const { datos, errores, fallo, enviando, ocupado, texto, cambiar, rellenar, alEnviar } = useEnvio(
    // Si la sesión caduca, se entra en otra pestaña y no se pierde lo escrito.
    { ...props, volver: RUTA_COMUNICACIONES, acceso: '/admin' },
    { id: (c) => (c === 'categoria' ? 'envio-categoria-novedades' : `envio-${c}`), campos: CAMPOS_ENVIO, validar, cuerpo: envioDe, campoDe },
  );
  const url = urlDePrevision(datos);
  const { r, repetir } = usePrevision(url);
  const elegida = publicaciones.find((p) => String(p.id) === datos.publicacion_id);
  return (
    <form className="admin-card area-admin-formulario" noValidate onSubmit={alEnviar} aria-busy={enviando || undefined} aria-labelledby="envio-datos">
      <h3 id="envio-datos">Contenido y destinatarios</h3>
      <Campo etiqueta="Asunto" required maxLength={LIMITES.asunto} ayuda="Es lo primero que se lee en el buzón." {...texto('asunto')} />
      <AreaTexto
        etiqueta="Texto"
        rows={12}
        maxLength={LIMITES.cuerpo}
        ayuda="Empieza por lo que quieres contar: el saludo con el nombre y el pie se añaden solos. Deja una línea en blanco entre los párrafos. Las direcciones que empiecen por https:// se podrán pulsar."
        {...texto('cuerpo')}
      />
      <fieldset className="area-admin-reenviables area-admin-acceso area-admin-tipo-envio">
        <legend>Tipo de envío</legend>
        {(Object.keys(CATEGORIAS) as Categoria[]).map((c) => (
          <label key={c}>
            <input
              id={`envio-categoria-${c}`}
              type="radio"
              name="envio-categoria"
              value={c}
              checked={datos.categoria === c}
              aria-describedby={errores.categoria ? 'envio-categoria-error' : undefined}
              onChange={() => rellenar((d) => conCategoria(d, c), ['categoria', 'audiencia', 'plan_id'])}
            />
            <span>
              <strong>{CATEGORIAS[c]}</strong>
              <small>{EXPLICA_CATEGORIA[c]}</small>
            </span>
          </label>
        ))}
        <Ayuda id="envio-categoria" error={errores.categoria} />
      </fieldset>
      <div className="area-pareja">
        <Selector id="envio-audiencia" etiqueta="Destinatarios" value={datos.audiencia} error={errores.audiencia} ayuda={EXPLICA_AUDIENCIA[datos.audiencia]} onChange={(e) => rellenar((d) => ({ ...d, audiencia: e.target.value as Audiencia }), ['audiencia', 'plan_id'])}>
          {audienciasDe(datos.categoria).map((a) => (
            <option key={a} value={a}>
              {AUDIENCIAS[a]}
            </option>
          ))}
        </Selector>
        {datos.audiencia === 'modalidad' && (
          <Selector id="envio-plan_id" etiqueta="Modalidad" value={datos.plan_id} error={errores.plan_id} onChange={(e) => rellenar((d) => ({ ...d, plan_id: e.target.value }), ['plan_id'])}>
            <option value="">Elige una modalidad</option>
            {modalidades.map((m) => (
              <option key={m.id} value={m.id}>
                {m.nombre}
              </option>
            ))}
          </Selector>
        )}
      </div>
      {url && <Recuento r={r} onReintentar={repetir} />}
      <Selector
        id="envio-publicacion_id"
        etiqueta="Publicación enlazada"
        opcional
        value={datos.publicacion_id}
        error={errores.publicacion_id ?? (elegida && !enlazable(elegida, datos.audiencia) ? PUBLICACION_SOLO_SOCIOS : undefined)}
        ayuda={publicaciones.length ? 'El correo llevará su título y un enlace; para leerla hay que entrar en el área.' : 'Todavía no hay ninguna publicación publicada en Asociación.'}
        onChange={(e) => cambiar('publicacion_id', e.target.value)}
      >
        <option value="">Ninguna</option>
        {publicaciones.map((p) => (
          <option key={p.id} value={p.id}>
            {p.texto}
          </option>
        ))}
      </Selector>
      <PieEnvio fallo={fallo} enviando={enviando} ocupado={ocupado} boton={props.nueva ? 'Guardar borrador' : 'Guardar los cambios'} volver={RUTA_COMUNICACIONES} acceso="/admin" onRecargar={props.onRecargar} />
    </form>
  );
}
