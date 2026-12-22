"""Resincronizar un socio y conciliar con Stripe (feature 016, US8 y US9, research R18).

Las dos aplican el estado actual de Stripe con las mismas funciones que los avisos, así que se
pueden repetir o coincidir con ellos sin duplicar nada (FR-047, FR-050). Ninguna cobra ni
reembolsa. Las llamadas a Stripe van siempre fuera de las transacciones.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import and_, exists, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.correo.plantillas import importe_en_euros
from app.models import Anualidad, Cuenta, IncidenciaPago, Pago, Proceso, Socio, Suscripcion
from app.models.pagos import ESTADOS_COBRADOS
from app.pagos.pasarela import (
    DISPUTA_GANADA,
    DISPUTA_PERDIDA,
    SUSCRIPCION_ACTIVA,
    ErrorPasarela,
    Pasarela,
)
from app.services import auditoria, economia, membresia, pagos, renovacion
from app.services.errores import Conflicto, NoEncontrado
from app.services.fechas import MADRID

registro = logging.getLogger(__name__)

PROCESO = "conciliar-pagos"
# Reembolsos, disputas y renovaciones terminadas que se vuelven a mirar (FR-049).
DIAS = timedelta(days=30)
SOCIO_NO_EXISTE = "El socio no existe."
STRIPE_NO_RESPONDE = "Stripe no responde. Inténtalo de nuevo en unos minutos."


class StripeNoResponde(Exception):
    """La resincronización no se ha podido completar (503). Lo ya aplicado es correcto."""


# ── Resincronizar un socio (US8, FR-047) ─────────────────────────────────────────────────────


@dataclass
class _Foto:
    """Lo que puede cambiar una resincronización, para contar las diferencias."""

    pagos: dict[int, tuple[str, int, str, int]] = field(default_factory=dict)
    anualidades: dict[int, tuple[datetime, datetime, bool]] = field(default_factory=dict)
    incidencias: dict[int, tuple[str, str]] = field(default_factory=dict)
    renovacion: tuple[str, datetime | None, str | None] = ("ninguna", None, None)
    por_cancelar: int = 0


def _dia(instante: datetime) -> str:
    return instante.astimezone(MADRID).strftime("%d/%m/%Y")


def _foto(db: Session, cuenta_id: int, ahora: datetime) -> _Foto:
    db.expire_all()
    foto = _Foto()
    filas = list(db.scalars(select(Pago).where(Pago.cuenta_id == cuenta_id).order_by(Pago.id)))
    vistas = pagos.vistas(db, filas)
    for p in filas:
        importe = p.importe_centimos if p.cobrado_centimos is None else p.cobrado_centimos
        foto.pagos[p.id] = (vistas[p.id].texto(p), p.reembolsado_centimos, p.estado, importe)
    for a in db.scalars(
        select(Anualidad)
        .join(Socio, Socio.id == Anualidad.socio_id)
        .where(Socio.cuenta_id == cuenta_id)
        .order_by(Anualidad.id)
    ):
        foto.anualidades[a.id] = (a.inicio, a.fin, a.revocada_en is not None)
    for i in db.scalars(select(IncidenciaPago).where(IncidenciaPago.cuenta_id == cuenta_id)):
        foto.incidencias[i.id] = (pagos.TEXTOS_INCIDENCIA.get(i.tipo, i.tipo), i.estado)
    cuenta = db.get_one(Cuenta, cuenta_id)
    e = membresia.estado(db, cuenta_id, ahora)
    r = renovacion.estado_renovacion(db, cuenta, e, ahora)
    foto.renovacion = (r.estado, r.proximo_cargo_en, r.motivo_panel)
    foto.por_cancelar = len(
        db.scalars(
            select(Suscripcion.id).where(
                Suscripcion.cuenta_id == cuenta_id, Suscripcion.cancelacion_pendiente
            )
        ).all()
    )
    return foto


def _cambios(antes: _Foto, despues: _Foto) -> list[str]:
    """Las diferencias, en frases para el panel."""
    cambios = []
    for pago_id, (texto, devuelto, _, importe) in despues.pagos.items():
        previo = antes.pagos.get(pago_id)
        if previo is None:
            cambios.append(f"Nuevo pago n.º {pago_id} de {importe_en_euros(importe)}: «{texto}».")
            continue
        if previo[0] != texto:
            cambios.append(f"El pago n.º {pago_id} pasa de «{previo[0]}» a «{texto}».")
        if previo[1] != devuelto:
            cambios.append(f"Pago n.º {pago_id}: constan devueltos {importe_en_euros(devuelto)}.")
    for anualidad_id, (inicio, fin, revocada) in despues.anualidades.items():
        periodo = f"del {_dia(inicio)} al {_dia(fin)}"
        previa = antes.anualidades.get(anualidad_id)
        if previa is None:
            cambios.append(f"Anualidad concedida {periodo}.")
        elif revocada and not previa[2]:
            cambios.append(f"Anualidad revocada: la {periodo}.")
    estado, proximo, motivo = despues.renovacion
    if estado != antes.renovacion[0]:
        previo_texto = renovacion.ESTADOS_TEXTO[antes.renovacion[0]]
        nuevo_texto = renovacion.ESTADOS_TEXTO[estado]
        cambio = f"La renovación pasa de «{previo_texto}» a «{nuevo_texto}»."
        cambios.append(f"{cambio} {motivo}" if motivo else cambio)
    if proximo is not None and proximo != antes.renovacion[1]:
        cambios.append(f"Próximo cargo: {_dia(proximo)}.")
    if despues.por_cancelar < antes.por_cancelar:
        cambios.append("Se ha completado en Stripe la cancelación que estaba pendiente.")
    for incidencia_id, (texto, estado_inc) in despues.incidencias.items():
        previa_inc = antes.incidencias.get(incidencia_id)
        if previa_inc is None and estado_inc == "abierta":
            cambios.append(f"Se ha abierto una incidencia: «{texto}».")
        elif previa_inc is not None and previa_inc[1] == "abierta" and estado_inc == "resuelta":
            cambios.append(f"Se ha resuelto la incidencia «{texto}».")
    return cambios


def resincronizar(
    db: Session,
    socio_id: int,
    admin_id: int,
    pasarela: Pasarela | None,
    ajustes: Settings,
    ahora: datetime | None = None,
) -> list[str]:
    """Aplica el estado de Stripe a la cuenta de un socio y dice qué ha cambiado. Hace `commit`."""
    ahora = ahora or membresia.ahora_utc()
    cuenta_id = db.scalar(select(Socio.cuenta_id).where(Socio.id == socio_id))
    if cuenta_id is None:
        raise NoEncontrado(SOCIO_NO_EXISTE)
    if pasarela is None:
        raise Conflicto(pagos.PAGOS_NO_CONFIGURADOS)
    antes = _foto(db, cuenta_id, ahora)
    db.commit()
    try:
        _aplicar_cuenta(db, cuenta_id, pasarela, ajustes, ahora)
    except ErrorPasarela as exc:
        db.rollback()
        registro.warning(
            "Stripe no respondió al resincronizar el socio %s: %s",
            socio_id,
            pagos.resumir_error(exc),
        )
        raise StripeNoResponde from None
    cambios = _cambios(antes, _foto(db, cuenta_id, ahora))
    auditoria.registrar(
        db,
        "administrador",
        admin_id,
        "socio.resincronizado",
        "socio",
        socio_id,
        datos={"cambios": cambios},
    )
    db.commit()
    return cambios


def _aplicar_cuenta(
    db: Session, cuenta_id: int, pasarela: Pasarela, ajustes: Settings, ahora: datetime
) -> None:
    abierto_id = db.scalar(
        select(Pago.id).where(Pago.cuenta_id == cuenta_id, Pago.estado.in_(pagos.ESTADOS_ABIERTOS))
    )
    if abierto_id is not None:
        pagos.revisar_pago(db, pasarela, ajustes, abierto_id, ahora)
    s = renovacion.pendiente(db, cuenta_id)
    if s is not None and s.stripe_checkout_id is not None:
        renovacion.revisar(db, s, pasarela, ajustes, ahora)
    renovacion.completar_de_cuenta(db, cuenta_id, pasarela)
    cliente = db.scalar(select(Cuenta.stripe_customer_id).where(Cuenta.id == cuenta_id))
    db.commit()
    if cliente is None:
        return
    for estado in pasarela.listar_suscripciones(cliente):
        facturas = pasarela.listar_facturas(estado.id)
        local = renovacion.sincronizar_suscripcion(db, estado, ajustes, ahora)
        db.commit()
        if local is None:
            continue
        for factura in facturas:
            renovacion.aplicar_factura(db, factura, ajustes, ahora)
            db.commit()
    # Lo que se haya decidido al sincronizar (otra vigente, cuota cambiada…) también se completa.
    renovacion.completar_de_cuenta(db, cuenta_id, pasarela)
    cobros = db.scalars(
        select(Pago.stripe_payment_intent_id).where(
            Pago.cuenta_id == cuenta_id,
            Pago.estado.in_(ESTADOS_COBRADOS),
            Pago.stripe_payment_intent_id.is_not(None),
        )
    ).all()
    db.commit()
    for intento in cobros:
        _aplicar_cobro(db, intento or "", pasarela, ajustes, ahora)


def _aplicar_cobro(
    db: Session, intento: str, pasarela: Pasarela, ajustes: Settings, ahora: datetime
) -> bool:
    """Reembolsos y disputas de un cobro. Devuelve si ha cambiado algo."""
    campos = (Pago.estado, Pago.reembolsado_centimos, Pago.disputa_estado)
    consulta = select(*campos).where(Pago.stripe_payment_intent_id == intento)
    antes = db.execute(consulta).first()
    db.commit()
    economia.aplicar(db, pasarela.obtener_cobro(intento), ajustes, ahora)
    db.commit()
    despues = db.execute(consulta).first()
    db.commit()
    return antes != despues


# ── Conciliar: la orden `conciliar-pagos` (US9, FR-049 y FR-050) ─────────────────────────────


@dataclass
class Conciliacion:
    """Resumen de una vuelta, sin datos personales: solo cuántas operaciones en cada caso."""

    revisados: int = 0
    confirmados: int = 0
    caducados: int = 0
    fallidos: int = 0
    recibos: int = 0
    cancelaciones: int = 0
    activaciones: int = 0
    renovaciones: int = 0
    cobros: int = 0
    cobros_cambiados: int = 0
    errores: int = 0


def _por_revisar(ahora: datetime) -> Iterable:
    """Renovaciones con algo que mirar en Stripe; las que están al día no se consultan."""
    # El último periodo que da Stripe no está cubierto: puede faltar una factura pagada.
    cubierta = exists().where(
        Socio.cuenta_id == Suscripcion.cuenta_id,
        Anualidad.socio_id == Socio.id,
        Anualidad.fin >= Suscripcion.periodo_fin - renovacion.TOLERANCIA,
    )
    return (
        Suscripcion.stripe_subscription_id.is_not(None),
        or_(
            and_(
                Suscripcion.situacion == "vigente",
                or_(
                    Suscripcion.periodo_fin.is_(None),
                    Suscripcion.periodo_fin <= ahora,
                    Suscripcion.estado_stripe.is_distinct_from(SUSCRIPCION_ACTIVA),
                    ~cubierta,
                ),
            ),
            and_(
                Suscripcion.situacion == "terminada",
                Suscripcion.desactivada_en >= ahora - DIAS,
                ~cubierta,
            ),
        ),
    )


def _cobros_por_revisar(db: Session, pasarela: Pasarela, ahora: datetime) -> list[str]:
    """Los nuestros con reembolsos o disputas recientes, más las disputas que sigan abiertas."""
    recientes = pasarela.cobros_con_cambios(ahora - DIAS)
    cerradas = (*DISPUTA_GANADA, DISPUTA_PERDIDA)
    return [
        i
        for i in db.scalars(
            select(Pago.stripe_payment_intent_id)
            .where(
                Pago.estado.in_(ESTADOS_COBRADOS),
                Pago.stripe_payment_intent_id.is_not(None),
                or_(
                    Pago.stripe_payment_intent_id.in_(recientes),
                    and_(Pago.disputa_estado.is_not(None), Pago.disputa_estado.not_in(cerradas)),
                ),
            )
            .order_by(Pago.id)
        )
        if i
    ]


def conciliar(
    fabrica: Callable[[], Session],
    pasarela: Pasarela,
    ajustes: Settings,
    horas: float = 24,
    ahora: datetime | None = None,
) -> Conciliacion:
    """Recupera lo que se haya perdido, consultando solo lo que tiene algo pendiente.

    Cada operación en su transacción: un fallo no impide las demás y se cuenta (FR-050).
    """
    ahora = ahora or membresia.ahora_utc()
    r = Conciliacion()

    def intentar(que: str, hacer: Callable[[Session], None]) -> bool:
        with fabrica() as db:
            try:
                hacer(db)
                return True
            except Exception as exc:
                db.rollback()
                r.errores += 1
                registro.warning("No se ha podido conciliar %s: %s", que, pagos.resumir_error(exc))
                return False

    revision = pagos.revisar_pendientes(fabrica, pasarela, ajustes, horas, ahora)
    r.revisados, r.confirmados = revision.revisados, revision.confirmados
    r.caducados, r.fallidos = revision.caducados, revision.fallidos
    r.recibos, r.errores = revision.recibos, revision.errores

    with fabrica() as db:
        sin_terminar = db.scalars(
            select(Suscripcion.id)
            .where(
                Suscripcion.situacion == "pendiente",
                Suscripcion.primer_cargo_en.is_not(None),
                Suscripcion.stripe_checkout_id.is_not(None),
                Suscripcion.creado_en <= ahora - timedelta(hours=horas),
            )
            .order_by(Suscripcion.id)
        ).all()
        por_revisar = db.scalars(
            select(Suscripcion.id).where(*_por_revisar(ahora)).order_by(Suscripcion.id)
        ).all()

    def revisar(suscripcion_id: int) -> Callable[[Session], None]:
        def hacer(db: Session) -> None:
            s = db.get_one(Suscripcion, suscripcion_id)
            renovacion.revisar(db, s, pasarela, ajustes, ahora)

        return hacer

    for suscripcion_id in sin_terminar:
        r.activaciones += intentar(f"la activación {suscripcion_id}", revisar(suscripcion_id))
    for suscripcion_id in por_revisar:
        r.renovaciones += intentar(f"la renovación {suscripcion_id}", revisar(suscripcion_id))

    # Después de revisar, para incluir lo que se acabe de decidir.
    r.cancelaciones, sin_cancelar = renovacion.completar_cancelaciones(fabrica, pasarela)

    cobros: list[str] = []
    intentar(
        "los reembolsos y disputas recientes",
        lambda db: cobros.extend(_cobros_por_revisar(db, pasarela, ahora)),
    )

    def cobro(intento: str) -> Callable[[Session], None]:
        def hacer(db: Session) -> None:
            r.cobros_cambiados += _aplicar_cobro(db, intento, pasarela, ajustes, ahora)

        return hacer

    for intento in cobros:
        r.cobros += intentar("un cobro", cobro(intento))
    # Un reembolso total desactiva la renovación: su cancelación también se completa.
    if r.cobros_cambiados:
        hechas, sin_cancelar = renovacion.completar_cancelaciones(fabrica, pasarela)
        r.cancelaciones += hechas
    r.errores += sin_cancelar

    with fabrica() as db:
        _registrar(db, ahora, r)
    return r


def _registrar(db: Session, ahora: datetime, r: Conciliacion) -> None:
    db.execute(
        insert(Proceso)
        .values(nombre=PROCESO, detalle={})
        .on_conflict_do_nothing(index_elements=[Proceso.nombre])
    )
    fila = db.get_one(Proceso, PROCESO, with_for_update=True, populate_existing=True)
    fila.detalle = asdict(r)
    fila.ultimo_intento_en = ahora
    if r.errores:
        plural = "operación" if r.errores == 1 else "operaciones"
        fila.ultimo_error = f"{r.errores} {plural} sin completar"
    else:
        fila.ultimo_exito_en = ahora
    db.commit()
