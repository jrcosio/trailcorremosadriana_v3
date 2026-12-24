/**
 * Inicio del área (feature 013, US3, FR-027 y FR-028).
 * - Sin sesión: qué es el área, «Acceder» y «Crear cuenta», y los cinco destinos.
 * - Con sesión: saludo, aviso «Confirma tu correo» si procede (con «Reenviar» y «Usar otro
 *   correo»), resumen del perfil, el bloque de membresía, los cinco destinos y «Cerrar sesión».
 * Los datos salen de `GET /api/area/yo`; la pantalla resuelve sus cinco estados (FR-030).
 *
 * Feature 014 · US2 (FR-022, research R19): el bloque de membresía depende de `yo.membresia`:
 * carnet y hueco de ventajas (activa), «Hazte socio» con las modalidades (sin membresía),
 * «Renovar» (caducada) o un aviso sin carnet (suspendida). El carnet y las modalidades se piden
 * aparte, cada uno con sus cinco variantes de carga y error (FR-052).
 *
 * Feature 015 · US1 (research R17, SC-001): «Hazte socio» y «Renovar» llevan a Mi membresía,
 * donde se elige la modalidad y se paga. US3 (FR-030): con un pago sin terminar, también al
 * renovar, «Consultar el estado» abre el resultado de ese pago (`yo.membresia.pago_abierto_id`).
 * US6 (US6.1, P26): ese bloque carga el pago y muestra su modalidad e importe, con «Continuar el
 * pago» y «Anularlo»; tras anular se anuncia el resultado.
 *
 * Feature 016 (FR-021): si hay renovación automática, su próximo cargo, hasta cuándo es socio si la
 * desactivó, o el aviso de un cobro fallido, con el enlace a Mi membresía.
 *
 * Feature 018: bajo el carnet, las ventajas que puede usar (US3), pedidas aparte; quien no es socio
 * ve en su lugar una invitación (US5).
 *
 * Feature 019: avisa si una solicitud del Pasaporte espera respuesta (FR-012), y su destino es un
 * enlace cuando está abierto.
 *
 * Feature 025 (US6): cada destino depende de su módulo; con las ventajas cerradas no se anuncian, y
 * con los artículos cerrados quien tiene pedidos los encuentra aquí.
 */
import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { MailWarning, MessageCircleQuestionMark } from 'lucide-react';
import Carnet from '../componentes/Carnet';
import Destinos from '../componentes/Destinos';
import Estado from '../componentes/Estado';
import { useModulos } from '../componentes/Modulo';
import AccionesPagoAbierto, { AvisoAnulacion, avisoAnulacion } from '../componentes/PagoAbierto';
import { CabeceraArea, CuerpoArea, ErrorFormulario } from '../componentes/Pagina';
import Reenvio from '../componentes/Reenvio';
import Ventajas from '../componentes/Ventajas';
import { enviar, pedir, MENSAJE_RED, type Resultado } from '../lib/api';
import { RUTA_PEDIDOS, TEXTOS_ARTICULOS } from '../lib/articulos';
import { INICIO_AREA } from '../lib/destino';
import type { Carnet as DatosCarnet, CuentaYo, Membresia, PlanArea } from '../lib/cuenta';
import { euros, fechaHoraPeninsular, numeroSocio } from '../lib/formato';
import { pago as pedirPago, RUTA_MIS_PAGOS, rutaResultado, type PagoCorredor, type PagoResultado } from '../lib/pagos';
import { RUTA_MEMBRESIA, TEXTOS_RENOVACION, textoIntento, type Renovacion } from '../lib/renovacion';
import { almacenLocal, guardarPista, type EstadoSesion } from '../lib/sesion';
import { RUTA_PASAPORTE, TEXTOS_PASAPORTE } from '../lib/pasaporte';
import { destinosCon, TEXTOS } from '../lib/textos';
import type { Directorio } from '../lib/ventajas';

export type { CuentaYo };

export function InicioSinSesion() {
  const modulos = useModulos();
  return (
    <>
      <CabeceraArea titulo={TEXTOS.area} descripcion={TEXTOS.presentacion} />
      <CuerpoArea>
        <div className="area-formulario area-bienvenida">
          <h2>{TEXTOS.tuCuenta}</h2>
          <p>{TEXTOS.presentacionCuenta}</p>
          <div className="area-enlaces">
            <a className="button" href="/area-penasagra/acceso">
              {TEXTOS.acceder}
            </a>
            {modulos.registro === 'abierto' && (
              <a className="button secondary" href="/area-penasagra/registro">
                {TEXTOS.crearCuenta}
              </a>
            )}
          </div>
        </div>
        <h2 className="area-subtitulo">{TEXTOS.queEncontraras}</h2>
        <Destinos destinos={destinosCon(modulos)} />
      </CuerpoArea>
    </>
  );
}

/** «Confirma tu correo»: reenviar el enlace o corregir la dirección (FR-010, US2 escenario 6). */
export function AvisoVerificacion() {
  return (
    <section className="area-formulario area-verificacion" aria-labelledby="aviso-verificacion">
      <MailWarning className="area-icono" aria-hidden="true" />
      <h2 id="aviso-verificacion">{TEXTOS.confirmaCorreo}</h2>
      <p>{TEXTOS.confirmaCorreoTexto}</p>
      <Reenvio conSesion sinTitulo />
      <p className="area-enlaces">
        <a className="text-link" href="/area-penasagra/perfil#correo">
          {TEXTOS.usarOtroCorreo}
        </a>
      </p>
    </section>
  );
}

/** Una solicitud del Pasaporte espera su respuesta (feature 019, FR-012). No se envía correo. */
export function AvisoPasaporte({ porResponder }: { porResponder: number }) {
  if (porResponder === 0) return null;
  return (
    <div className="info-bar area-aviso">
      <MessageCircleQuestionMark aria-hidden="true" />
      <p>
        {porResponder === 1 ? TEXTOS_PASAPORTE.esperaTuRespuesta : TEXTOS_PASAPORTE.esperanTuRespuesta}{' '}
        <a className="text-link" href={`${RUTA_PASAPORTE}#solicitudes`}>
          {TEXTOS_PASAPORTE.irAlPasaporte}
        </a>
      </p>
    </div>
  );
}

function ResumenPerfil({ yo }: { yo: CuentaYo }) {
  const { articulos } = useModulos();
  const talla = (t: string | null) => t ?? TEXTOS.sinTalla;
  return (
    <section className="area-formulario area-resumen" aria-labelledby="resumen-perfil">
      <h2 id="resumen-perfil">{TEXTOS.tuPerfil}</h2>
      <dl>
        <dt>Nombre</dt>
        <dd>{`${yo.nombre} ${yo.apellidos}`.trim()}</dd>
        <dt>Correo</dt>
        <dd>
          {yo.correo}
          {!yo.verificada && <span className="area-etiqueta">{TEXTOS.sinConfirmar}</span>}
        </dd>
        <dt>Teléfono</dt>
        <dd>{yo.perfil.telefono || TEXTOS.sinIndicar}</dd>
        <dt>Tallas</dt>
        <dd>{`Camiseta: ${talla(yo.perfil.talla_camiseta)} · Sudadera: ${talla(yo.perfil.talla_sudadera)}`}</dd>
        <dt>Comunicaciones</dt>
        <dd>{yo.perfil.acepta_comunicaciones ? TEXTOS.si : TEXTOS.no}</dd>
      </dl>
      {/* Feature 015 · US5 (R17): Mis pagos, también sin verificar y para quien ya no es socio. */}
      <div className="area-enlaces area-resumen-enlaces">
        {yo.verificada && (
          <a className="text-link" href="/area-penasagra/perfil">
            {TEXTOS.editarPerfil}
          </a>
        )}
        <a className="text-link" href={RUTA_MIS_PAGOS}>
          {TEXTOS.misPagos}
        </a>
        {/* Con el catálogo cerrado no hay otra forma de llegar a lo ya pedido (025, FR-024). */}
        {yo.tiene_pedidos && articulos === 'cerrado' && (
          <a className="text-link" href={RUTA_PEDIDOS}>
            {TEXTOS_ARTICULOS.misPedidos}
          </a>
        )}
      </div>
    </section>
  );
}

/**
 * Las cinco variantes de una petición del bloque de membresía (FR-052): carga, error con
 * «Reintentar», sesión caducada, acceso denegado y no disponible. `null` si hay datos.
 */
export function VarianteCarga<T>({ resultado, cargando, onReintentar }: { resultado: Resultado<T> | null; cargando: string; onReintentar?: () => void }): ReactNode {
  if (resultado === null) return <Estado tipo="carga" titulo={cargando} />;
  switch (resultado.tipo) {
    case 'ok':
      return null;
    case 'sin_sesion':
      return <Estado tipo="sesion_caducada" destino={INICIO_AREA} />;
    case 'denegado':
      return <Estado tipo="denegado" mensaje={resultado.mensaje} />;
    case 'no_disponible':
      return <Estado tipo="vacio" titulo={TEXTOS.noDisponible} />;
    default:
      return <Estado tipo="error" mensaje={'mensaje' in resultado ? resultado.mensaje : MENSAJE_RED} onReintentar={onReintentar} />;
  }
}

/** Mi membresía: elegir la modalidad y pagar la cuota (feature 015, US1). */
function EnlaceMembresia({ texto }: { texto: string }) {
  return (
    <a className="button area-ir-membresia" href={RUTA_MEMBRESIA}>
      {texto}
    </a>
  );
}

/** La cuota también se puede registrar a mano (FR-022, P15). */
function CuotaAMano() {
  return (
    <>
      <p>{TEXTOS.cuotaAMano}</p>
      <a className="text-link" href="/contacto">
        {TEXTOS.contactarAsociacion}
      </a>
    </>
  );
}

/** Una modalidad: nombre, descripción e importe, o «Importe pendiente de aprobación» (FR-023). */
function Modalidad({ plan }: { plan: PlanArea }) {
  const importe = plan.importe_centimos === null ? TEXTOS.importePendiente : euros(plan.importe_centimos);
  // Sin importe, el motivo es el mismo «Importe pendiente de aprobación»: no se repite.
  const motivo = !plan.contratable && plan.importe_centimos !== null ? plan.motivo_no_contratable : null;
  return (
    <li className="area-modalidad">
      <h3>{plan.nombre}</h3>
      {plan.descripcion && <p>{plan.descripcion}</p>}
      <p className="area-modalidad-importe">{importe}</p>
      {motivo && <p className="form-help">{motivo}</p>}
    </li>
  );
}

/** «Hazte socio»: qué habilita la cuota y las modalidades visibles, sin importes inventados. */
export function HazteSocio({ planes, onReintentar }: { planes: Resultado<{ planes: PlanArea[] }> | null; onReintentar?: () => void }) {
  const variante = VarianteCarga({ resultado: planes, cargando: TEXTOS.cargandoModalidades, onReintentar });
  return (
    <section className="area-formulario area-socio" aria-labelledby="hazte-socio">
      <h2 id="hazte-socio">{TEXTOS.hazteSocio}</h2>
      <p>{TEXTOS.hazteSocioTexto}</p>
      {variante ??
        (planes?.tipo === 'ok' && planes.datos.planes.length > 0 ? (
          <ul className="area-modalidades">
            {planes.datos.planes.map((p) => (
              <Modalidad key={p.codigo} plan={p} />
            ))}
          </ul>
        ) : (
          <p className="form-help">{TEXTOS.sinModalidades}</p>
        ))}
      <EnlaceMembresia texto={TEXTOS.irAMiMembresia} />
      <CuotaAMano />
    </section>
  );
}

/**
 * «Renovar»: la fecha en que caducó y cómo renovar sin pago en línea (FR-022). Con un cobro
 * automático en marcha o fallido no se ofrece pagar de otra forma: se rechazaría (016, FR-030).
 */
export function Renovar({ membresia, enCobro = false }: { membresia: Membresia; enCobro?: boolean }) {
  return (
    <section className="area-formulario area-socio" aria-labelledby="renovar">
      <h2 id="renovar">{TEXTOS.renovar}</h2>
      <p>
        {/* US9: si se revocó la anualidad en vigor y queda otra futura, no hay fecha de caducidad. */}
        {membresia.caducada_en && (
          <>
            <strong>
              {TEXTOS.caducoEl} {fechaHoraPeninsular(membresia.caducada_en)}.
            </strong>{' '}
          </>
        )}
        {TEXTOS.carnetNoValido}
      </p>
      {membresia.numero !== null && <p>{`${TEXTOS.conservasNumero}, ${numeroSocio(membresia.numero)}.`}</p>}
      {!enCobro && (
        <>
          <EnlaceMembresia texto={TEXTOS.renovarMiCuota} />
          <CuotaAMano />
        </>
      )}
    </section>
  );
}

/** La renovación automática en una línea: el próximo cargo, el fin de lo pagado o el fallo (016, FR-021). */
export function lineaRenovacion(renovacion: Renovacion, membresia: Membresia): string {
  const importe = renovacion.importe_centimos === null ? '' : euros(renovacion.importe_centimos);
  const T = TEXTOS_RENOVACION;
  switch (renovacion.estado) {
    case 'activa':
      return `${T.proximoCargo}: ${importe}, el ${fechaHoraPeninsular(renovacion.proximo_cargo_en)}.`;
    case 'cobro_fallido':
      return `${importe} · ${textoIntento(renovacion.proximo_intento_en)}`;
    case 'cobrando':
      return T.cobrandoTexto;
    case 'sin_terminar':
      return T.sinTerminarTexto;
    default:
      return membresia.vigente_hasta ? `${T.sinMasCargos} ${T.finDeTuAnualidad} el ${fechaHoraPeninsular(membresia.vigente_hasta)}.` : [T.sinMasCargos, renovacion.motivo_texto].filter(Boolean).join(' ');
  }
}

export function AvisoRenovacion({ renovacion, membresia }: { renovacion: Renovacion; membresia: Membresia }) {
  const T = TEXTOS_RENOVACION;
  const titulos = { activa: T.renovacionAutomatica, desactivada: T.desactivada, cobro_fallido: T.cobroFallido, cobrando: T.cobrando, sin_terminar: T.sinTerminar, ninguna: T.renovacion };
  const fallo = renovacion.estado === 'cobro_fallido';
  return (
    <section className={`area-formulario area-renovacion${fallo ? ' area-pago-aviso' : ''}`} aria-labelledby="mi-renovacion">
      <h2 id="mi-renovacion">{titulos[renovacion.estado]}</h2>
      <p>{lineaRenovacion(renovacion, membresia)}</p>
      <a className={fallo ? 'button' : 'text-link'} href={RUTA_MEMBRESIA}>
        {T.verRenovacion}
      </a>
    </section>
  );
}

/** Membresía suspendida: un aviso, sin carnet (FR-022). */
export function AvisoSuspension() {
  return (
    <section className="area-formulario area-socio area-suspension" aria-labelledby="suspendida">
      <h2 id="suspendida">{TEXTOS.membresiaSuspendida}</h2>
      <p>{TEXTOS.suspendidaTexto}</p>
      <p>{TEXTOS.suspendidaError}</p>
      <a className="text-link" href="/contacto">
        {TEXTOS.contactarAsociacion}
      </a>
    </section>
  );
}

/**
 * Las ventajas del socio (feature 018 · US3, FR-019 y FR-022), con sus propias variantes de carga y
 * error: si fallan, el carnet se sigue viendo.
 */
export function VentajasDelSocio({ ventajas, onReintentar }: { ventajas: Resultado<Directorio> | null; onReintentar?: () => void }) {
  const variante = VarianteCarga({ resultado: ventajas, cargando: TEXTOS.cargandoVentajas, onReintentar });
  const empresas = ventajas?.tipo === 'ok' ? ventajas.datos.empresas : [];
  return (
    <section className="area-formulario area-ventajas" aria-labelledby="ventajas">
      <h2 id="ventajas">{TEXTOS.ventajas}</h2>
      {variante ??
        (empresas.length ? (
          <>
            <p>{TEXTOS.ventajasTexto}</p>
            <Ventajas empresas={empresas} />
          </>
        ) : (
          <p>{TEXTOS.sinVentajas}</p>
        ))}
    </section>
  );
}

/**
 * Lo que ve quien no es socio en lugar de las ventajas (feature 018 · US5, FR-023 y FR-024). Es un
 * texto fijo: no se pide nada al servidor. Con un pago o un cobro en marcha no se ofrece otro, y
 * con la membresía suspendida no aparece: su aviso ya remite a la asociación.
 */
export function InvitacionVentajas({ membresia, enCobro = false }: { membresia: Membresia; enCobro?: boolean }) {
  if (membresia.estado === 'activa' || membresia.estado === 'suspendida') return null;
  const pagando = enCobro || membresia.pago_abierto_id !== null || membresia.estado === 'pendiente';
  const texto = pagando ? TEXTOS.ventajasTrasElPago : membresia.estado === 'caducada' ? TEXTOS.ventajasAlRenovar : TEXTOS.ventajasParaSocios;
  return (
    <section className="area-formulario area-ventajas" aria-labelledby="ventajas">
      <h2 id="ventajas">{TEXTOS.ventajas}</h2>
      <p>{texto}</p>
      {!pagando && (
        <a className="text-link" href={RUTA_MEMBRESIA}>
          {TEXTOS.irAMiMembresiaEnlace}
        </a>
      )}
    </section>
  );
}

type PropsCarnet = {
  carnet: Resultado<DatosCarnet> | null;
  onReintentar?: () => void;
  /** Sin definir: las ventajas están cerradas y no se nombran (feature 025). */
  ventajas?: Resultado<Directorio> | null;
  onReintentarVentajas?: () => void;
};

/** Carnet del socio vigente con sus variantes de carga y error, y debajo, las ventajas. */
export function CarnetDelSocio({ carnet, onReintentar, ventajas, onReintentarVentajas }: PropsCarnet) {
  const variante = VarianteCarga({ resultado: carnet, cargando: TEXTOS.cargandoCarnet, onReintentar });
  return (
    <div className="area-membresia">
      {variante ?? (carnet?.tipo === 'ok' && <Carnet carnet={carnet.datos} />)}
      {ventajas !== undefined && <VentajasDelSocio ventajas={ventajas} onReintentar={onReintentarVentajas} />}
    </div>
  );
}

/** Pide lo que necesita el estado de la membresía: el carnet o las modalidades. */
function usePeticion<T>(url: string | null): [Resultado<T> | null, () => void] {
  const [resultado, setResultado] = useState<Resultado<T> | null>(null);
  const cargar = useCallback(() => {
    if (url === null) return;
    setResultado(null);
    void pedir<T>(url).then(setResultado);
  }, [url]);
  useEffect(cargar, [cargar]);
  return [resultado, cargar];
}

function BloqueActiva() {
  const [carnet, recargar] = usePeticion<DatosCarnet>('/api/area/yo/carnet');
  const hay = useModulos().ventajas !== 'cerrado';
  const [ventajas, recargarVentajas] = usePeticion<Directorio>(hay ? '/api/area/yo/ventajas' : null);
  return <CarnetDelSocio carnet={carnet} onReintentar={recargar} ventajas={hay ? ventajas : undefined} onReintentarVentajas={recargarVentajas} />;
}

function BloqueSinMembresia() {
  const [planes, recargar] = usePeticion<{ planes: PlanArea[] }>('/api/area/planes');
  return <HazteSocio planes={planes} onReintentar={recargar} />;
}

type PropsPagoPendiente = {
  pagoId: number | null;
  /** El pago, cuando ya se ha cargado y sigue abierto. */
  pago?: PagoCorredor | null;
  /** El resultado de anularlo, ya anunciado. */
  aviso?: string;
  onAnulado?: (pago: PagoResultado | null) => void;
};

/**
 * Pago de la cuota sin terminar (feature 015 · US3 y US6, FR-030, P26), sin efectos. Mientras el
 * pago no se ha cargado (o si falla la carga), «Consultar el estado» y «Ir a Mi membresía»;
 * cargado, su modalidad e importe con «Continuar el pago» y «Anularlo» (US6.1).
 */
export function VistaPagoPendiente({ pagoId, pago = null, aviso = '', onAnulado = () => undefined }: PropsPagoPendiente) {
  if (aviso)
    return (
      <section className="area-formulario area-socio area-pago-aviso" aria-labelledby="pago-pendiente">
        <h2 id="pago-pendiente">{TEXTOS.pagoDeLaCuota}</h2>
        <AvisoAnulacion aviso={aviso} />
        <div className="area-enlaces">
          <a className="button" href={RUTA_MEMBRESIA}>
            {TEXTOS.irAMiMembresiaEnlace}
          </a>
          {pagoId !== null && (
            <a className="text-link" href={rutaResultado(pagoId)}>
              {TEXTOS.verResultado}
            </a>
          )}
        </div>
      </section>
    );
  const abierto = pago !== null && pago.abierto ? pago : null;
  return (
    <section className="area-formulario area-socio area-pago-aviso" aria-labelledby="pago-pendiente">
      <h2 id="pago-pendiente">{TEXTOS.pagoSinTerminar}</h2>
      <p>
        {abierto && `${abierto.concepto} · ${euros(abierto.importe_centimos)} · ${abierto.estado_texto}. `}
        {TEXTOS.pagoSinTerminarTexto}
      </p>
      {abierto && <AccionesPagoAbierto pago={abierto} onResultado={onAnulado} />}
      <div className="area-enlaces">
        <a className={abierto ? 'text-link' : 'button'} href={pagoId === null ? RUTA_MEMBRESIA : rutaResultado(pagoId)}>
          {TEXTOS.consultarEstado}
        </a>
        {pagoId !== null && (
          <a className="text-link" href={RUTA_MEMBRESIA}>
            {TEXTOS.irAMiMembresiaEnlace}
          </a>
        )}
      </div>
    </section>
  );
}

/** Carga el pago abierto para mostrar sus datos y sus acciones (US6.1). */
export function PagoPendiente({ pagoId }: { pagoId: number | null }) {
  const [pago, setPago] = useState<PagoCorredor | null>(null);
  const [aviso, setAviso] = useState('');
  useEffect(() => {
    if (pagoId === null) return;
    let vivo = true;
    void pedirPago(pagoId).then((r) => {
      if (vivo && r.tipo === 'ok') setPago(r.datos);
    });
    return () => {
      vivo = false;
    };
  }, [pagoId]);
  function alAnular(anulado: PagoResultado | null) {
    // `null`: ya no estaba abierto; se recarga el inicio para ver su estado real.
    if (anulado === null) return window.location.reload();
    setPago(anulado);
    setAviso(avisoAnulacion(anulado));
  }
  return <VistaPagoPendiente pagoId={pagoId} pago={pago} aviso={aviso} onAnulado={alAnular} />;
}

/** El bloque según `yo.membresia.estado` (research R19; `pendiente`, feature 015 R9). */
function BloqueSegunEstado({ membresia, enCobro = false }: { membresia: Membresia; enCobro?: boolean }) {
  const { ventajas } = useModulos();
  if (membresia.estado === 'activa') return <BloqueActiva />;
  if (membresia.estado === 'suspendida') return <AvisoSuspension />;
  return (
    <div className="area-membresia">
      {membresia.estado === 'caducada' ? <Renovar membresia={membresia} enCobro={enCobro} /> : membresia.estado === 'pendiente' ? <PagoPendiente pagoId={membresia.pago_abierto_id} /> : <BloqueSinMembresia />}
      {ventajas !== 'cerrado' && <InvitacionVentajas membresia={membresia} enCobro={enCobro} />}
    </div>
  );
}

/**
 * Con una renovación sin terminar (activa, caducada o suspendida), el aviso del pago va antes del
 * bloque de siempre, para «Consultar el estado» también al renovar (feature 015 · US3, FR-030; la
 * suspendida, convergencia T107).
 */
export function BloqueMembresia({ membresia, renovacion = null }: { membresia: Membresia; renovacion?: Renovacion | null }) {
  const enCobro = renovacion?.estado === 'cobrando' || renovacion?.estado === 'cobro_fallido';
  const renovando = membresia.pago_abierto_id !== null && (membresia.estado === 'activa' || membresia.estado === 'caducada' || membresia.estado === 'suspendida');
  if (!renovando && renovacion === null) return <BloqueSegunEstado membresia={membresia} />;
  return (
    <div className="area-membresia">
      {renovando && <PagoPendiente pagoId={membresia.pago_abierto_id} />}
      {/* Un cobro fallido o en marcha explica por qué no hay carnet: va antes. */}
      {renovacion && enCobro && <AvisoRenovacion renovacion={renovacion} membresia={membresia} />}
      <BloqueSegunEstado membresia={membresia} enCobro={enCobro} />
      {renovacion && !enCobro && <AvisoRenovacion renovacion={renovacion} membresia={membresia} />}
    </div>
  );
}

/** Marcado del inicio con sesión, sin efectos (se prueba con `renderToStaticMarkup`). */
export function InicioConSesion({ yo, onCerrar, cerrando = false, error = '' }: { yo: CuentaYo; onCerrar?: () => void; cerrando?: boolean; error?: string }) {
  const modulos = useModulos();
  return (
    <>
      <CabeceraArea titulo={`Hola, ${yo.nombre}`} descripcion={TEXTOS.presentacion} />
      <CuerpoArea>
        <div className="area-barra-sesion">
          <p>
            {TEXTOS.sesionIniciada} <strong>{yo.correo}</strong>
          </p>
          <button type="button" className="button secondary" onClick={onCerrar} disabled={cerrando}>
            {cerrando ? TEXTOS.cerrandoSesion : TEXTOS.cerrarSesion}
          </button>
        </div>
        <ErrorFormulario mensaje={error} />
        {!yo.verificada && <AvisoVerificacion />}
        {/* En pausa no se puede responder: se avisa cuando se pueda. */}
        <AvisoPasaporte porResponder={modulos.pasaporte === 'abierto' ? yo.pasaporte.por_responder : 0} />
        <div className="area-rejilla">
          <ResumenPerfil yo={yo} />
          <BloqueMembresia membresia={yo.membresia} renovacion={yo.renovacion} />
        </div>
        <h2 className="area-subtitulo">{TEXTOS.seccionesArea}</h2>
        <Destinos destinos={destinosCon(modulos)} />
      </CuerpoArea>
    </>
  );
}

/** Cierra la sesión del corredor; la del panel, si la hay, sigue abierta (FR-013). */
export async function cerrarSesion(): Promise<Resultado<{ ok: boolean }>> {
  const r = await enviar<{ ok: boolean }>('/api/area/sesion/cerrar', 'POST');
  if (r.tipo === 'ok') guardarPista(almacenLocal(), { activa: true, autenticada: false });
  return r;
}

function InicioConCuenta() {
  const [resultado, setResultado] = useState<Resultado<CuentaYo> | null>(null);
  const [cerrando, setCerrando] = useState(false);
  const [error, setError] = useState('');

  const cargar = useCallback(() => {
    setResultado(null);
    void pedir<CuentaYo>('/api/area/yo').then(setResultado);
  }, []);
  useEffect(cargar, [cargar]);

  async function alCerrar() {
    if (cerrando) return;
    setCerrando(true);
    setError('');
    const r = await cerrarSesion();
    if (r.tipo === 'ok') return window.location.assign(INICIO_AREA);
    setCerrando(false);
    setError('mensaje' in r ? r.mensaje : MENSAJE_RED);
  }

  if (resultado === null)
    return (
      <CuerpoArea>
        <Estado tipo="carga" />
      </CuerpoArea>
    );
  if (resultado.tipo === 'ok') return <InicioConSesion yo={resultado.datos} onCerrar={alCerrar} cerrando={cerrando} error={error} />;
  let estado;
  if (resultado.tipo === 'sin_sesion') estado = <Estado tipo="sesion_caducada" destino={INICIO_AREA} />;
  else if (resultado.tipo === 'denegado') estado = <Estado tipo="denegado" mensaje={resultado.mensaje} />;
  else if (resultado.tipo === 'no_disponible') estado = <Estado tipo="vacio" titulo={TEXTOS.noDisponible} />;
  else estado = <Estado tipo="error" mensaje={'mensaje' in resultado ? resultado.mensaje : MENSAJE_RED} onReintentar={cargar} />;
  return (
    <>
      <CabeceraArea titulo={TEXTOS.area} />
      <CuerpoArea>{estado}</CuerpoArea>
    </>
  );
}

export default function Inicio({ sesion }: { sesion: Pick<EstadoSesion, 'autenticada'> }) {
  return sesion.autenticada ? <InicioConCuenta /> : <InicioSinSesion />;
}
