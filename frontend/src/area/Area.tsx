/**
 * Área Peñasagra (feature 013, R18). Se carga bajo demanda desde `Site.tsx`, dentro de la cabecera
 * y el pie reales, y despacha por el segundo segmento de la ruta. Cada pantalla resuelve sus cinco
 * estados (FR-030). `GET /api/area/sesion` decide si el área está encendida (404 → apagada) y qué
 * módulos están abiertos, en pausa o cerrados (feature 025, R5).
 */
import { useCallback, useEffect, useState, type ReactNode } from 'react';
import '@/styles/area.css';
import Estado from './componentes/Estado';
import { ConModulos } from './componentes/Modulo';
import { CuerpoArea } from './componentes/Pagina';
import Acceso from './pantallas/Acceso';
import Articulos from './pantallas/Articulos';
import Asociacion from './pantallas/Asociacion';
import BajaComunicaciones from './pantallas/BajaComunicaciones';
import EditorQuedada from './pantallas/EditorQuedada';
import EditorRuta from './pantallas/EditorRuta';
import FichaArticulo from './pantallas/FichaArticulo';
import FichaPublicacion from './pantallas/FichaPublicacion';
import FichaQuedada from './pantallas/FichaQuedada';
import FichaRuta from './pantallas/FichaRuta';
import Inicio from './pantallas/Inicio';
import Invitacion from './pantallas/Invitacion';
import Membresia from './pantallas/Membresia';
import MisPagos from './pantallas/MisPagos';
import MisPedidos from './pantallas/MisPedidos';
import { AltaEnPausa, ModuloCerrado } from './pantallas/ModuloSinAbrir';
import Pasaporte from './pantallas/Pasaporte';
import Perfil from './pantallas/Perfil';
import Quedadas from './pantallas/Quedadas';
import Recuperar from './pantallas/Recuperar';
import Registro from './pantallas/Registro';
import ResultadoPago from './pantallas/ResultadoPago';
import Rutas from './pantallas/Rutas';
import Verificacion from './pantallas/Verificacion';
import VincularParticipacion from './pantallas/VincularParticipacion';
import { destinoSeguro, INICIO_AREA, rutaAcceso } from './lib/destino';
import { consultarSesion, pistaInicial, type EstadoSesion } from './lib/sesion';
import { TEXTOS } from './lib/textos';
import type { ModuloConAltas, ModuloConPantallas } from './lib/textosModulos';

export type SesionArea = { estado: EstadoSesion | null | 'cargando'; teniaSesion: boolean; recargar: () => void };

/**
 * Estado de la sesión del área; `null` si el servidor no respondió. `teniaSesion` dice si la
 * pista de la visita anterior la daba por abierta: así una página privada distingue «tu sesión ha
 * caducado» de «todavía no has entrado».
 */
export function useSesionArea(): SesionArea {
  const [teniaSesion] = useState(() => pistaInicial()?.autenticada ?? false);
  const [estado, setEstado] = useState<EstadoSesion | null | 'cargando'>('cargando');
  const recargar = useCallback(() => {
    setEstado('cargando');
    void consultarSesion().then(setEstado);
  }, []);
  useEffect(() => {
    recargar();
  }, [recargar]);
  return { estado, teniaSesion, recargar };
}

/** Sin sesión en una página privada: a la de acceso, que devolverá aquí al entrar (FR-015). */
function IrAAcceso({ destino }: { destino: string }) {
  const href = rutaAcceso(destino);
  useEffect(() => window.location.replace(href), [href]);
  return (
    <CuerpoArea>
      <Estado tipo="carga" titulo={TEXTOS.llevandoAcceso}>
        <a className="text-link" href={href}>
          {TEXTOS.acceder}
        </a>
      </Estado>
    </CuerpoArea>
  );
}

/** Página privada abierta por una cuenta sin verificar (FR-010): acceso denegado con salida. */
export function ConfirmaAntes() {
  return (
    <CuerpoArea>
      <Estado tipo="denegado" titulo={TEXTOS.confirmaCorreo} mensaje={TEXTOS.confirmaParaSeguir}>
        <a className="button" href={INICIO_AREA}>
          {TEXTOS.irAMiArea}
        </a>
      </Estado>
    </CuerpoArea>
  );
}

/** Ruta del área desconocida: la misma respuesta que el resto de la web (Caddy ya da 404). */
function NoEncontrada() {
  return (
    <CuerpoArea>
      <Estado tipo="vacio" titulo="Este sendero no está en el mapa." mensaje="La página no existe o todavía no está publicada.">
        <a className="button" href="/">
          Volver al inicio
        </a>
      </Estado>
    </CuerpoArea>
  );
}


/**
 * Pantallas del área. `privada`: exige sesión (si no, a la página de acceso con el destino);
 * `verificada`: exige además el correo confirmado (si no, acceso denegado con salida al inicio).
 * `modulo`: de cuál es; cerrado, se explica en su lugar. `alta`: solo sirve para crear o cambiar
 * algo de ese módulo, así que en pausa tampoco se abre (feature 025, FR-020 y FR-021).
 */
type DeModulo = { modulo?: ModuloConPantallas; alta?: false } | { modulo: ModuloConAltas; alta: true };
export type Pantalla = { privada?: boolean; verificada?: boolean; mostrar: (sesion: EstadoSesion) => ReactNode } & DeModulo;

/** `?destino=` de la página de acceso, validado (solo páginas del área). */
function destinoDeLaUrl(): string {
  return destinoSeguro(typeof window === 'undefined' ? null : new URLSearchParams(window.location.search).get('destino'));
}

export const PANTALLAS: Record<string, Pantalla> = {
  '': { mostrar: (sesion) => <Inicio sesion={sesion} /> },
  acceso: { mostrar: (sesion) => <Acceso destino={destinoDeLaUrl()} sesion={sesion} /> },
  registro: { mostrar: (sesion) => <Registro condicionesPendientes={sesion.condicionesPendientes} /> },
  verificacion: { mostrar: (sesion) => <Verificacion sesion={sesion} /> },
  recuperar: { mostrar: () => <Recuperar /> },
  // Feature 014 · US10 (P22): activar la cuenta creada desde el panel.
  invitacion: { mostrar: (sesion) => <Invitacion condicionesPendientes={sesion.condicionesPendientes} /> },
  // Feature 024: sin sesión, porque se llega desde un correo.
  'comunicaciones/baja': { mostrar: () => <BajaComunicaciones /> },
  // El perfil atiende él mismo a la cuenta sin verificar: puede cambiar el correo o darse de baja.
  perfil: { privada: true, mostrar: () => <Perfil /> },
  // Feature 015 (research R17): Mi membresía, Mis pagos y el resultado del pago. Las tres se
  // abren también sin verificar: cada una explica lo que esa cuenta puede hacer.
  membresia: { privada: true, mostrar: () => <Membresia /> },
  pagos: { privada: true, mostrar: () => <MisPagos /> },
  'pagos/resultado': { privada: true, mostrar: () => <ResultadoPago /> },
  // Feature 019.
  pasaporte: { privada: true, verificada: true, modulo: 'pasaporte', mostrar: () => <Pasaporte /> },
  'pasaporte/vincular': { privada: true, verificada: true, modulo: 'pasaporte', alta: true, mostrar: () => <VincularParticipacion /> },
  // Feature 020: la agenda y el alta; la ficha y el editor van por identificador (`conQuedada`).
  entrenamientos: { privada: true, verificada: true, modulo: 'entrenamientos', mostrar: () => <Quedadas /> },
  'entrenamientos/nueva': { privada: true, verificada: true, modulo: 'entrenamientos', alta: true, mostrar: () => <EditorQuedada id={null} /> },
  // Feature 021: la biblioteca. Crear una ruta y cada ficha van en `conRuta`, por su tercer segmento.
  'entrenamientos/rutas': { privada: true, verificada: true, modulo: 'entrenamientos', mostrar: () => <Rutas /> },
  // Feature 022: el catálogo es para socios y lo dice; Mis pedidos se abre también sin cuota (US9) y
  // con cualquier estado del módulo (025, FR-024).
  'articulos-exclusivos': { privada: true, verificada: true, modulo: 'articulos', mostrar: () => <Articulos /> },
  pedidos: { privada: true, verificada: true, mostrar: () => <MisPedidos /> },
  // Feature 023: cada persona ve lo que su cuenta permite; lo decide el servidor.
  asociacion: { privada: true, verificada: true, modulo: 'asociacion', mostrar: () => <Asociacion /> },
};

/** `/entrenamientos/{id}` y `/entrenamientos/{id}/editar`: las mismas formas que admite Caddy (R17). */
const CON_QUEDADA = /^\/area-penasagra\/entrenamientos\/([1-9][0-9]{0,9})(\/editar)?\/?$/;

export function conQuedada(path: string): { id: string; editar: boolean } | null {
  const partes = CON_QUEDADA.exec(path);
  return partes ? { id: partes[1], editar: Boolean(partes[2]) } : null;
}

/** `/entrenamientos/rutas/nueva`, `/rutas/{id}` y `/rutas/{id}/editar` (feature 021, R13). */
const CON_RUTA = /^\/area-penasagra\/entrenamientos\/rutas\/(?:(nueva)|([1-9][0-9]{0,9})(\/editar)?)\/?$/;

/** `id` nulo: crear una ruta. */
export function conRuta(path: string): { id: string | null; editar: boolean } | null {
  const partes = CON_RUTA.exec(path);
  if (!partes) return null;
  return partes[1] ? { id: null, editar: true } : { id: partes[2], editar: Boolean(partes[3]) };
}

/** `/articulos-exclusivos/{id}` (feature 022). */
const CON_ARTICULO = /^\/area-penasagra\/articulos-exclusivos\/([1-9][0-9]{0,9})\/?$/;

export function conArticulo(path: string): string | null {
  return CON_ARTICULO.exec(path)?.[1] ?? null;
}

/** `/asociacion/{id}` (feature 023). */
const CON_PUBLICACION = /^\/area-penasagra\/asociacion\/([1-9][0-9]{0,9})\/?$/;

export function conPublicacion(path: string): string | null {
  return CON_PUBLICACION.exec(path)?.[1] ?? null;
}

/** Clave de `PANTALLAS`: el resto de la ruta tras `/area-penasagra`, de uno o dos segmentos. */
export function clavePantalla(path: string): string | undefined {
  const segmentos = path.replace(/\/+$/, '').split('/');
  return segmentos.length <= 4 ? segmentos.slice(2).join('/') : undefined;
}

/** Destino de vuelta tras entrar: la ruta y, solo si `destinoSeguro` la admite, su consulta. */
function rutaDeVuelta(path: string): string {
  const ruta = path.replace(/\/+$/, '') || INICIO_AREA;
  const consulta = typeof window === 'undefined' ? '' : window.location.search;
  return consulta && destinoSeguro(ruta + consulta) === ruta + consulta ? ruta + consulta : ruta;
}

export function pantallaDe(path: string): Pantalla | undefined {
  const quedada = conQuedada(path);
  if (quedada?.editar) return { privada: true, verificada: true, modulo: 'entrenamientos', alta: true, mostrar: () => <EditorQuedada id={quedada.id} /> };
  if (quedada) return { privada: true, verificada: true, modulo: 'entrenamientos', mostrar: () => <FichaQuedada id={quedada.id} /> };
  const ruta = conRuta(path);
  if (ruta?.id && !ruta.editar) return { privada: true, verificada: true, modulo: 'entrenamientos', mostrar: () => <FichaRuta id={ruta.id as string} /> };
  if (ruta) return { privada: true, verificada: true, modulo: 'entrenamientos', alta: true, mostrar: () => <EditorRuta id={ruta.id} /> };
  const articulo = conArticulo(path);
  if (articulo) return { privada: true, verificada: true, modulo: 'articulos', mostrar: () => <FichaArticulo id={articulo} /> };
  const publicacion = conPublicacion(path);
  if (publicacion) return { privada: true, verificada: true, modulo: 'asociacion', mostrar: () => <FichaPublicacion id={publicacion} /> };
  const clave = clavePantalla(path);
  // `Object.hasOwn`: «constructor» o «__proto__» no son pantallas.
  return clave !== undefined && Object.hasOwn(PANTALLAS, clave) ? PANTALLAS[clave] : undefined;
}

type PropsDespacho = { path: string; pantalla: Pantalla; estado: EstadoSesion; teniaSesion?: boolean };

/** Con el área encendida, qué ve esta persona en esta dirección. */
export function Despacho({ path, pantalla, estado, teniaSesion = false }: PropsDespacho) {
  // Antes de pedir que entre: cerrado, no hay nada que ver tampoco con sesión.
  const estadoModulo = pantalla.modulo ? estado.modulos[pantalla.modulo] : 'abierto';
  if (pantalla.modulo && estadoModulo === 'cerrado') return <ModuloCerrado clave={pantalla.modulo} />;
  if (pantalla.alta && estadoModulo === 'pausa') return <AltaEnPausa clave={pantalla.modulo} />;
  const ruta = rutaDeVuelta(path);
  if (pantalla.privada && !estado.autenticada)
    return teniaSesion ? (
      <CuerpoArea>
        <Estado tipo="sesion_caducada" destino={ruta} />
      </CuerpoArea>
    ) : (
      <IrAAcceso destino={ruta} />
    );
  if (pantalla.verificada && !estado.cuenta?.verificada) return <ConfirmaAntes />;
  return (
    <ConModulos modulos={estado.modulos} pantalla={pantalla.modulo}>
      {pantalla.mostrar(estado)}
    </ConModulos>
  );
}

export default function Area({ path }: { path: string }) {
  const pantalla = pantallaDe(path);
  const { estado, teniaSesion, recargar } = useSesionArea();
  if (!pantalla) return <NoEncontrada />;
  if (estado === 'cargando')
    return (
      <CuerpoArea>
        <Estado tipo="carga" />
      </CuerpoArea>
    );
  if (estado === null)
    return (
      <CuerpoArea>
        <Estado tipo="error" mensaje="No se ha podido conectar con el servidor. Comprueba tu conexión y vuelve a intentarlo." onReintentar={recargar} />
      </CuerpoArea>
    );
  if (!estado.activa) return <NoEncontrada />;
  return <Despacho path={path} pantalla={pantalla} estado={estado} teniaSesion={teniaSesion} />;
}
