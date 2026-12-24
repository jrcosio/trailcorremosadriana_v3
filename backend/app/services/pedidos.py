"""Pedidos de artículos exclusivos: pedir, cobrar, preparar, entregar y anular (feature 022).

Un socio, una unidad de cada artículo (decisión P42): `pedir` devuelve el pedido vivo que ya haya.
El dinero lo lleva `pagos`, que llama aquí al cobrar (`concluir_cobro`) y al cerrarse un pago sin
cobro (`soltar`); `economia`, al devolverse (`por_reembolso`). Nada de esto toca la membresía
(FR-018).

Orden de bloqueo: cuenta → pago → campaña → pedido (research R7).
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Articulo, Auditoria, Campana, Cuenta, Pago, Pedido, Socio
from app.models.articulos import ESTADOS_VIVOS
from app.models.pagos import ESTADOS_CERRADOS_SIN_COBRO, ESTADOS_COBRADOS, FINALIDAD_PEDIDO
from app.pagos.pasarela import ErrorPasarela, Pasarela, PrecioEnLinea, SesionPago
from app.services import auditoria, campanas, correo, membresia, pagos
from app.services.cuentas import enlace, obtener_cuenta
from app.services.errores import Conflicto, NoEncontrado
from app.services.membresia import DatoInvalido, ahora_utc, con_bloqueo, validar_motivo

registro = logging.getLogger(__name__)

LIMITE_MAX = 100
ID_CIFRAS_MAX = 18
HISTORIAL_MAX = 50

NO_ENCONTRADO = "No encontramos ese pedido."
NO_EXISTE = "El pedido no existe."
HA_CAMBIADO = "Este artículo o sus condiciones han cambiado. Revísalos antes de confirmar."
OTRA_VARIANTE = (
    "Ya tienes un pedido de este artículo con otra variante. Consulta Mis pedidos para cambiarlo."
)
VARIANTE = "Revisa el campo «variante»."
COMPRAS_NO_DISPONIBLES = (
    "Ahora no se pueden hacer compras en línea. Inténtalo más tarde o escribe a la organización."
)
YA_ANULADO = "Este pedido ya no está activo."
ES_PAGADO = (
    "Un pedido pagado no se puede anular desde la web. Escribe a la organización y te ayudará."
)
SIN_PAGAR = "Este pedido está pendiente de pago: para anularlo, anula su pago."
YA_ENTREGADO = "Este pedido ya se ha entregado."
FUERA_DE_PLAZO = "El plazo de la campaña ha terminado: escribe a la organización para anularlo."
PASO_NO_VALIDO = "Ese paso no es posible desde el estado actual del pedido. Recarga la página."
NO_FABRICA = "Esta campaña no encarga fabricación."
NO_ANULABLE = "Este pedido no se puede anular. Si está pagado, devuelve el dinero en Stripe."
NO_ADMISIBLE = "Solo se puede admitir un pedido sin confirmar que esté cobrado."
YA_HAY_OTRO = (
    "Esta persona ya tiene otro pedido vivo de este artículo. Devuelve el dinero en Stripe."
)

# Estado en palabras, igual en el área y en el panel (data-model.md).
ESTADOS_TEXTO = {
    "pendiente_pago": "Pendiente de pago",
    "en_revision": "En revisión",
    "reservado": "Reservado",
    "en_produccion": "En producción",
    "disponible": "Disponible para recogida",
    "entregado": "Entregado",
    "expirado": "Caducado",
    "cancelado": "Anulado",
}
# Pasos de preparación (research R14). El último solo deshace una entrega.
SIGUIENTES = {
    "reservado": ("en_produccion", "disponible"),
    "en_produccion": ("disponible",),
    "disponible": ("entregado",),
    "entregado": ("disponible",),
}
POR_ENTREGAR = ("reservado", "en_produccion", "disponible")
AJUSTE_ADMITIDO = "Admitido tras el corte"
AJUSTE_ANULADO = "Anulado tras el corte"
# Un cobro que aún tiene dinero que responder: la devolución total anula el pedido por sí sola.
ADMISIBLES = ("pagado", "reembolsado_parcial")

# Lo que dice la incidencia `pago_cerrado` de un pedido (R5): qué ha pasado y qué hacer.
COBRO_TARDIO = "El cobro ha llegado cuando el pago ya estaba anulado o caducado. "
TARDIO_CONFIRMADO = (
    COBRO_TARDIO + "El pedido n.º {id} se ha confirmado: su campaña sigue sin cerrar."
)
TARDIO_CERRADA = (
    COBRO_TARDIO
    + "La campaña ya está cerrada: admite el pedido n.º {id} o devuelve el dinero en Stripe."
)
TARDIO_OTRO = (
    COBRO_TARDIO + "Ya hay otro pedido del mismo artículo: devuelve en Stripe el del n.º {id}."
)
TARDIO_SIN_CONFIRMAR = COBRO_TARDIO + "El pedido n.º {id} no se ha confirmado."
SIN_PEDIDO = "El pago no tiene ningún pedido."


class SinMembresia(Exception):
    """Quien pide no es socio vigente: 403, sin decir si el artículo existe (FR-007)."""


@dataclass(frozen=True)
class Peticion:
    """Lo único que decide quien pide; el precio y la modalidad los pone el servidor (FR-011)."""

    articulo_id: int
    variante: str | None
    version: int
    condiciones_version: int


@dataclass(frozen=True)
class Resultado:
    pedido_id: int
    creado: bool
    checkout_url: str | None


@dataclass(frozen=True)
class Vista:
    """Un pedido con lo que hace falta para presentarlo, en el área y en el panel."""

    pedido: Pedido
    articulo: Articulo
    campana: Campana
    pago: Pago | None
    en_revision: bool
    cuenta: Cuenta | None = None
    numero_socio: int | None = None

    @property
    def estado(self) -> str:
        """El de preparación si está confirmado; si no, el económico o «en revisión»."""
        if self.pedido.estado_logistico is not None:
            return self.pedido.estado_logistico
        return "en_revision" if self.en_revision else self.pedido.estado_economico

    @property
    def estado_texto(self) -> str:
        return ESTADOS_TEXTO[self.estado]

    @property
    def siguientes(self) -> list[str]:
        """Los pasos válidos ahora; la pantalla solo ofrece estos (R14)."""
        return pasos_de(self.pedido, self.campana)

    @property
    def ajuste(self) -> str | None:
        """Si cambió después de fijarse el corte (FR-026)."""
        if self.pedido.en_corte is None:
            return None
        confirmado = self.pedido.estado_economico == "confirmado"
        if confirmado == self.pedido.en_corte:
            return None
        return AJUSTE_ADMITIDO if confirmado else AJUSTE_ANULADO

    @property
    def anulable(self) -> bool:
        """Por la administración (FR-023)."""
        return _anulable_en_panel(self.pedido, self.pago)

    @property
    def admisible(self) -> bool:
        return _admisible(self.pedido, self.pago)

    def anulable_por_el_socio(self, ahora: datetime) -> bool:
        """Un regalo sin entregar, con la campaña abierta y en plazo (P39, FR-021)."""
        return _es_regalo_sin_entregar(self.pedido) and campanas.en_plazo(self.campana, ahora)


@dataclass(frozen=True)
class FiltrosPedidos:
    q: str | None = None
    campana: int | None = None
    articulo: int | None = None
    cuenta: int | None = None
    estado: str | None = None


def pasos_de(pedido: Pedido, campana: Campana) -> list[str]:
    pasos = SIGUIENTES.get(pedido.estado_logistico or "", ())
    return [p for p in pasos if p != "en_produccion" or campana.fabricacion]


def _es_regalo_sin_entregar(pedido: Pedido) -> bool:
    return (
        pedido.modalidad == "gratis"
        and pedido.estado_economico == "confirmado"
        and pedido.estado_logistico != "entregado"
    )


def _anulable_en_panel(pedido: Pedido, pago: Pago | None) -> bool:
    if pago is None:
        return _es_regalo_sin_entregar(pedido)
    sin_decidir = pedido.estado_economico in ("pendiente_pago", "expirado")
    return sin_decidir and pago.estado in ESTADOS_COBRADOS


def _admisible(pedido: Pedido, pago: Pago | None) -> bool:
    return (
        pago is not None and pago.estado in ADMISIBLES and pedido.estado_economico != "confirmado"
    )


def en_revision_sql() -> ColumnElement[bool]:
    """Cobrado y sin confirmar, a la espera de una persona (R6). Con `Pago` ya en la consulta.

    Uno que sigue pendiente ocupa la unidad del socio hasta que se admite o se anula, aunque su
    incidencia ya esté resuelta. Uno caducado o anulado deja de estarlo cuando se resuelve.
    """
    return func.coalesce(
        or_(
            and_(Pedido.estado_economico == "pendiente_pago", Pago.estado.in_(ESTADOS_COBRADOS)),
            and_(
                Pedido.estado_economico.in_(("expirado", "cancelado")),
                Pago.estado == "pagado",
                or_(pagos.con_incidencias(True), ~pagos.con_incidencias(False)),
            ),
        ),
        False,
    )


# ── Cambios de un pedido ─────────────────────────────────────────────────────────────────────


def _auditar(
    db: Session,
    actor: tuple[str, int | None],
    accion: str,
    pedido: Pedido,
    motivo: str | None = None,
    **datos: Any,
) -> None:
    auditoria.registrar(
        db, actor[0], actor[1], f"pedido.{accion}", "pedido", pedido.id, motivo, datos
    )


def _avisar(
    db: Session, s: Settings, plantilla: str, pedido: Pedido, campana: Campana, cuenta: Cuenta
) -> None:
    """Un correo de cada tipo por pedido como mucho; a una cuenta de baja no se le escribe (R12)."""
    if cuenta.estado == "baja":
        return
    correo.encolar(
        db,
        cuenta.correo,
        plantilla,
        {
            "nombre": cuenta.nombre,
            "pedido": pedido.id,
            "articulo": pedido.articulo_nombre,
            "variante": pedido.variante,
            "precio_centimos": pedido.precio_centimos,
            "recogida": campana.recogida,
            "recogida_fechas": campana.recogida_fechas,
            "pedidos": enlace(s, "pedidos"),
            "area": enlace(s, ""),
        },
        cuenta_id=cuenta.id,
        clave_unica=f"pedido:{pedido.id}:{plantilla.removeprefix('pedido_')}",
    )


def _confirmar(
    db: Session, s: Settings, pedido: Pedido, campana: Campana, cuenta: Cuenta, ahora: datetime
) -> None:
    pedido.estado_economico = "confirmado"
    pedido.estado_logistico = "reservado"
    pedido.confirmado_en = ahora
    # Admitido tras una devolución que falló: la preparación empieza de nuevo.
    pedido.disponible_en = pedido.cancelado_en = None
    pedido.version += 1
    db.flush()
    _avisar(db, s, "pedido_confirmado", pedido, campana, cuenta)


def _cerrar(pedido: Pedido, estado: str, ahora: datetime) -> None:
    pedido.estado_economico = estado
    pedido.estado_logistico = None
    pedido.cancelado_en = ahora
    pedido.version += 1


def _campana_de(db: Session, pedido: Pedido) -> Campana:
    """Con `FOR SHARE`: no puede cerrarse mientras cambia un pedido suyo (R7)."""
    campana_id = db.scalar(select(Articulo.campana_id).where(Articulo.id == pedido.articulo_id))
    return campanas.bloquear(db, campana_id or 0, compartida=True)


def _releer(db: Session, pedido_id: int) -> Pedido:
    return db.scalars(con_bloqueo(select(Pedido).where(Pedido.id == pedido_id))).one()


def _hay_otro_vivo(db: Session, pedido: Pedido) -> bool:
    return (
        db.scalar(
            select(Pedido.id).where(
                Pedido.cuenta_id == pedido.cuenta_id,
                Pedido.articulo_id == pedido.articulo_id,
                Pedido.id != pedido.id,
                Pedido.estado_economico.in_(ESTADOS_VIVOS),
            )
        )
        is not None
    )


# ── Pedir (US3, US4 y US5) ───────────────────────────────────────────────────────────────────


def pedir(
    db: Session,
    cuenta_id: int,
    peticion: Peticion,
    pasarela: Pasarela | None,
    s: Settings,
    ahora: datetime | None = None,
) -> Resultado:
    """Una unidad de un artículo: el regalo queda confirmado; la compra, pendiente de su pago.

    Hace `commit`. `SinMembresia` (403); `NoEncontrado` (404) si no se ofrece ahora; `DatoInvalido`
    (400) por la variante; `Conflicto` (409) por estado; `pagos.PagoNoIniciado` (503) si Stripe
    falla, con el pedido pendiente para volver a intentarlo.
    """
    ahora = ahora or ahora_utc()
    _revisar_vencido(db, cuenta_id, peticion.articulo_id, pasarela, s, ahora)
    pedido, pago, creado = _preparar(db, cuenta_id, peticion, pasarela, s, ahora)
    db.commit()
    if pago is None:
        return Resultado(pedido.id, creado, None)
    if pago.stripe_checkout_id is not None:
        return Resultado(pedido.id, creado, pago.checkout_url if pagos.abierto(pago) else None)
    if pasarela is None:  # pragma: no cover - `_preparar` ya lo ha comprobado
        raise Conflicto(COMPRAS_NO_DISPONIBLES)
    return Resultado(pedido.id, creado, _abrir(db, pedido, pago, pasarela, s))


def _revisar_vencido(
    db: Session,
    cuenta_id: int,
    articulo_id: int,
    pasarela: Pasarela | None,
    s: Settings,
    ahora: datetime,
) -> None:
    """Si la página de pago ya ha vencido, se pone al día antes: ni se ofrece ni estorba."""
    pago_id = db.scalar(
        select(Pago.id)
        .join(Pedido, Pedido.pago_id == Pago.id)
        .where(
            Pedido.cuenta_id == cuenta_id,
            Pedido.articulo_id == articulo_id,
            Pedido.estado_economico == "pendiente_pago",
            Pago.estado.in_(pagos.ESTADOS_ABIERTOS),
            Pago.checkout_expira_en <= ahora,
        )
    )
    db.rollback()
    if pago_id is None:
        return
    if pasarela is None:
        raise Conflicto(COMPRAS_NO_DISPONIBLES)
    try:
        pagos.revisar_pago(db, pasarela, s, pago_id, ahora)
    except ErrorPasarela as exc:
        db.rollback()
        registro.warning(
            "Stripe no respondió sobre el pago vencido %s: %s", pago_id, pagos.resumir_error(exc)
        )
        raise pagos.PagoNoIniciado from None


def _preparar(
    db: Session,
    cuenta_id: int,
    p: Peticion,
    pasarela: Pasarela | None,
    s: Settings,
    ahora: datetime,
) -> tuple[Pedido, Pago | None, bool]:
    """Transacción A: con la cuenta bloqueada, el pedido vivo o uno nuevo, y si se ha creado."""
    obtener_cuenta(db, cuenta_id, bloquear=True)
    if not membresia.socio_vigente(db, cuenta_id, ahora):
        raise SinMembresia
    # El pago se bloquea antes que la campaña (R7). Otra petición del mismo socio espera arriba.
    pago_id = db.scalar(
        select(Pedido.pago_id).where(
            Pedido.cuenta_id == cuenta_id,
            Pedido.articulo_id == p.articulo_id,
            Pedido.estado_economico.in_(ESTADOS_VIVOS),
        )
    )
    pago = pagos.bloquear_pago(db, Pago.id == pago_id) if pago_id is not None else None
    campana_id = db.scalar(select(Articulo.campana_id).where(Articulo.id == p.articulo_id))
    if campana_id is None:
        raise NoEncontrado(campanas.YA_NO_SE_OFRECE)
    campanas.bloquear(db, campana_id, compartida=True)
    oferta = campanas.oferta(db, cuenta_id, p.articulo_id, ahora)
    articulo, campana, previo = oferta.articulo, oferta.campana, oferta.pedido
    sin_abrir = pago is not None and pago.stripe_checkout_id is None
    if previo is not None and not sin_abrir:
        if previo.variante != p.variante:
            raise Conflicto(OTRA_VARIANTE)
        return previo, pago, False
    if (articulo.version, campana.condiciones_version) != (p.version, p.condiciones_version):
        raise Conflicto(HA_CAMBIADO)
    if p.variante not in (articulo.variantes or [None]):
        raise DatoInvalido(VARIANTE)
    de_pago = articulo.modalidad == "de_pago"
    if de_pago and (pasarela is None or not s.pagos_disponibles):
        raise Conflicto(COMPRAS_NO_DISPONIBLES)
    if previo is not None and pago is not None:
        # Stripe no llegó a abrirlo: el mismo pedido, si sigue siendo lo que se pide (R1).
        if _reutilizable(previo, pago, articulo, campana, p.variante, ahora):
            return previo, pago, False
        pagos.cerrar_sin_sesion(db, pago, cuenta_id, ahora)
    pago = _nuevo_pago(db, cuenta_id, articulo, s) if de_pago else None
    return _crear(db, cuenta_id, articulo, campana, p.variante, pago, s, ahora), pago, True


def _reutilizable(
    pedido: Pedido,
    pago: Pago,
    articulo: Articulo,
    campana: Campana,
    variante: str | None,
    ahora: datetime,
) -> bool:
    """Lo mismo que se pidió, con la clave de Stripe todavía válida (015, FR-011)."""
    pedido_era = (
        pedido.articulo_nombre,
        pedido.variante,
        pedido.modalidad,
        pedido.precio_centimos,
        pedido.condiciones,
    )
    pedido_es = (
        articulo.nombre,
        variante,
        articulo.modalidad,
        articulo.precio_centimos,
        campana.condiciones,
    )
    return pedido_era == pedido_es and ahora - pago.creado_en < pagos.REUTILIZABLE


def _nuevo_pago(db: Session, cuenta_id: int, articulo: Articulo, s: Settings) -> Pago:
    pago = Pago(
        cuenta_id=cuenta_id,
        finalidad=FINALIDAD_PEDIDO,
        importe_centimos=articulo.precio_centimos,
        moneda="EUR",
        modo_real=s.stripe_modo_real,
        clave_idempotencia=f"pago-{uuid.uuid4().hex}",
    )
    db.add(pago)
    db.flush()
    auditoria.registrar(
        db,
        "cuenta",
        cuenta_id,
        "pago.iniciado",
        "pago",
        pago.id,
        datos={"finalidad": pago.finalidad, "importe_centimos": pago.importe_centimos},
    )
    return pago


def _crear(
    db: Session,
    cuenta_id: int,
    articulo: Articulo,
    campana: Campana,
    variante: str | None,
    pago: Pago | None,
    s: Settings,
    ahora: datetime,
) -> Pedido:
    """Con copia de lo aceptado (FR-014). Un regalo nace confirmado y con su correo (FR-015)."""
    gratis = pago is None
    pedido = Pedido(
        cuenta_id=cuenta_id,
        articulo_id=articulo.id,
        articulo_nombre=articulo.nombre,
        variante=variante,
        modalidad=articulo.modalidad,
        precio_centimos=articulo.precio_centimos,
        condiciones=campana.condiciones,
        estado_economico="confirmado" if gratis else "pendiente_pago",
        estado_logistico="reservado" if gratis else None,
        confirmado_en=ahora if gratis else None,
        pago_id=pago.id if pago else None,
    )
    db.add(pedido)
    db.flush()
    _auditar(
        db,
        ("cuenta", cuenta_id),
        "solicitado",
        pedido,
        articulo_id=articulo.id,
        modalidad=articulo.modalidad,
    )
    if gratis:
        cuenta = db.get_one(Cuenta, cuenta_id)
        _avisar(db, s, "pedido_confirmado", pedido, campana, cuenta)
    return pedido


def _abrir(db: Session, pedido: Pedido, pago: Pago, pasarela: Pasarela, s: Settings) -> str:
    """La página de Stripe. Solo viajan el artículo, el importe y números internos (FR-043)."""
    linea = PrecioEnLinea(pagos.concepto(None, FINALIDAD_PEDIDO, pedido), pedido.precio_centimos)
    clave = pago.clave_idempotencia
    metadatos = {
        "cuenta_id": str(pedido.cuenta_id),
        "finalidad": FINALIDAD_PEDIDO,
        "pago_id": str(pago.id),
        "pedido_id": str(pedido.id),
    }
    resultado = f"{s.origen_publico}{pagos.RUTA_RESULTADO}?pago={pago.id}"

    def crear(cliente: str) -> SesionPago:
        return pasarela.crear_sesion(
            precio=linea,
            cliente=cliente,
            referencia=metadatos["pago_id"],
            metadatos=metadatos,
            url_exito=resultado,
            url_cancelacion=f"{resultado}&cancelado=1",
            clave_idempotencia=clave,
        )

    return pagos.abrir_en_stripe(db, pasarela, pedido.cuenta_id, pago.id, None, crear)


# ── Del pago al pedido (US4 y US10, R4 y R5) ─────────────────────────────────────────────────


def _del_pago(db: Session, pago_id: int) -> Pedido | None:
    return db.scalar(con_bloqueo(select(Pedido).where(Pedido.pago_id == pago_id)))


def soltar(
    db: Session,
    pago: Pago,
    *,
    caducado: bool = False,
    actor: tuple[str, int | None] = ("sistema", None),
) -> None:
    """El pago se ha cerrado sin cobro: su pedido deja libre la unidad (FR-019).

    La llama `pagos` en la transacción que cierra el pago, con la cuenta y el pago bloqueados.
    """
    pedido = _del_pago(db, pago.id)
    if pedido is None or pedido.estado_economico != "pendiente_pago":
        return
    _cerrar(pedido, "expirado" if caducado else "cancelado", ahora_utc())
    if caducado:
        _auditar(db, ("sistema", None), "expirado", pedido, pago_id=pago.id)
    else:
        _auditar(db, actor, "anulado", pedido, causa="pago", pago_id=pago.id)
    db.flush()


def concluir_cobro(
    db: Session,
    pago: Pago,
    fallos: list[tuple[str, Any, Any]],
    estado_previo: str,
    s: Settings,
    ahora: datetime,
    evento_id: int | None,
    operacion: dict[str, str],
) -> None:
    """Con el dinero ya registrado: confirma el pedido o deja dicho por qué no (R5, FR-035).

    La llama `pagos.aplicar_cobro` con la cuenta y el pago bloqueados. No hace `commit`.
    """
    for tipo, esperado, recibido in fallos:
        pagos.incidencia(db, tipo, pago, evento_id, esperado, recibido, **operacion)
    pedido_id = db.scalar(select(Pedido.id).where(Pedido.pago_id == pago.id))
    if pedido_id is None:
        pagos.incidencia(
            db, "concesion_fallida", pago, evento_id, detalle=SIN_PEDIDO, motivo=SIN_PEDIDO
        )
        return
    campana = _campana_de(db, db.get_one(Pedido, pedido_id))
    pedido = _releer(db, pedido_id)
    cuenta = db.get_one(Cuenta, pago.cuenta_id)
    tardio = estado_previo in ESTADOS_CERRADOS_SIN_COBRO
    detalle = TARDIO_SIN_CONFIRMAR
    confirmado = False
    if not fallos and cuenta.estado != "activa":
        pagos.incidencia(
            db, "cuenta_no_activa", pago, evento_id, "activa", cuenta.estado, **operacion
        )
    elif not fallos and tardio and campana.estado == "cerrada":
        detalle = TARDIO_CERRADA
    elif not fallos and tardio and _hay_otro_vivo(db, pedido):
        detalle = TARDIO_OTRO
    elif not fallos:
        _confirmar(db, s, pedido, campana, cuenta, ahora)
        _auditar(db, ("sistema", None), "confirmado", pedido, pago_id=pago.id)
        detalle, confirmado = TARDIO_CONFIRMADO, True
    if tardio:
        pagos.incidencia(
            db,
            "pago_cerrado",
            pago,
            evento_id,
            estado_previo,
            detalle=detalle.format(id=pedido.id),
            **operacion,
        )
    auditoria.registrar(
        db,
        "sistema",
        None,
        "pago.confirmado",
        "pago",
        pago.id,
        datos={"pedido_id": pedido.id, "en_revision": not confirmado},
    )
    db.flush()


def por_reembolso(db: Session, pago: Pago, ahora: datetime, total: bool) -> str:
    """Qué hace con el pedido una devolución en Stripe, y cómo se cuenta en la incidencia (R15).

    Total y sin entregar: anulado, y deja de contar para el proveedor. Entregado o parcial: no
    cambia (decisión P41).
    """
    pedido = _del_pago(db, pago.id)
    if pedido is None:
        return "No hay ningún pedido de este pago."
    if not total:
        if pedido.estado_economico == "cancelado":
            return f"El pedido n.º {pedido.id} sigue anulado: admítelo si procede."
        return f"El pedido n.º {pedido.id} no ha cambiado."
    if pedido.estado_logistico == "entregado":
        return f"El pedido n.º {pedido.id} ya se había entregado: no ha cambiado."
    if pedido.estado_economico in ESTADOS_VIVOS:
        _cerrar(pedido, "cancelado", ahora)
        _auditar(db, ("sistema", None), "anulado", pedido, causa="reembolso", pago_id=pago.id)
        db.flush()
    return f"El pedido n.º {pedido.id} queda anulado."


# ── Mis pedidos y anular (US7 y US9) ─────────────────────────────────────────────────────────


def _con_todo(*condiciones: ColumnElement[bool]) -> Select:
    """Artículo, campaña, pago y persona de cada pedido, sin una consulta por fila."""
    return (
        select(Pedido, Articulo, Campana, Pago, en_revision_sql(), Cuenta, Socio.numero)
        .select_from(Pedido)
        .join(Articulo, Articulo.id == Pedido.articulo_id)
        .join(Campana, Campana.id == Articulo.campana_id)
        .join(Cuenta, Cuenta.id == Pedido.cuenta_id)
        .outerjoin(Socio, Socio.cuenta_id == Pedido.cuenta_id)
        .outerjoin(Pago, Pago.id == Pedido.pago_id)
        .where(*condiciones)
    )


def _vistas(db: Session, consulta: Select) -> list[Vista]:
    return [Vista(*fila) for fila in db.execute(consulta)]


def mis_pedidos(
    db: Session, cuenta_id: int, limite: int, desplazamiento: int
) -> tuple[list[Vista], int]:
    """Todos los de la cuenta, también sin cuota vigente (FR-038, US9)."""
    propios = Pedido.cuenta_id == cuenta_id
    total = db.scalar(select(func.count()).select_from(Pedido).where(propios)) or 0
    consulta = _con_todo(propios).order_by(Pedido.creado_en.desc(), Pedido.id.desc())
    return _vistas(db, consulta.limit(limite).offset(desplazamiento)), total


def tiene(db: Session, cuenta_id: int) -> bool:
    """Si la cuenta ha pedido algo alguna vez. Feature 025 (FR-024): con los artículos cerrados, lo
    que decide si el inicio sigue ofreciendo «Mis pedidos»."""
    return bool(db.scalar(select(select(Pedido.id).where(Pedido.cuenta_id == cuenta_id).exists())))


def mio(db: Session, cuenta_id: int, pedido_id: int) -> Vista:
    vistas = _vistas(db, _con_todo(Pedido.id == pedido_id, Pedido.cuenta_id == cuenta_id))
    if not vistas:
        raise NoEncontrado(NO_ENCONTRADO)
    return vistas[0]


def de_pago(db: Session, pago_id: int) -> Vista | None:
    """El pedido de un pago, para la página de resultado y la ficha del pago (FR-039)."""
    vistas = _vistas(db, _con_todo(Pedido.pago_id == pago_id))
    return vistas[0] if vistas else None


def anular_propio(
    db: Session, cuenta_id: int, pedido_id: int, ahora: datetime | None = None
) -> None:
    """Un regalo sin entregar, con la campaña abierta y en plazo (P39). No hace `commit`.

    Uno ajeno responde lo mismo que uno que no existe (FR-017).
    """
    ahora = ahora or ahora_utc()
    obtener_cuenta(db, cuenta_id, bloquear=True)
    previo = db.scalar(select(Pedido).where(Pedido.id == pedido_id, Pedido.cuenta_id == cuenta_id))
    if previo is None:
        raise NoEncontrado(NO_ENCONTRADO)
    campana = _campana_de(db, previo)
    pedido = _releer(db, pedido_id)
    if pedido.estado_economico not in ESTADOS_VIVOS:
        raise Conflicto(YA_ANULADO)
    if pedido.estado_economico == "pendiente_pago":
        raise Conflicto(SIN_PAGAR)
    if pedido.modalidad == "de_pago":
        raise Conflicto(ES_PAGADO)
    if pedido.estado_logistico == "entregado":
        raise Conflicto(YA_ENTREGADO)
    if not campanas.en_plazo(campana, ahora):
        raise Conflicto(FUERA_DE_PLAZO)
    _cerrar(pedido, "cancelado", ahora)
    _auditar(db, ("cuenta", cuenta_id), "anulado", pedido, causa="socio")
    db.flush()


def por_baja(db: Session, cuenta_id: int, ahora: datetime) -> None:
    """Anula sus regalos sin entregar de campañas sin cerrar (FR-046, R18).

    Quien llama ya tiene la cuenta bloqueada. Lo pagado y lo ya encargado se conserva, sin nombre;
    los pagos sin terminar los cierra `pagos.anular_por_baja` tras el `commit`.
    """
    regalos = (
        Pedido.cuenta_id == cuenta_id,
        Pedido.modalidad == "gratis",
        Pedido.estado_economico == "confirmado",
        Pedido.estado_logistico != "entregado",
    )
    de_sus_regalos = select(Articulo.campana_id).join(Pedido, Pedido.articulo_id == Articulo.id)
    sin_cerrar = db.scalars(
        select(Campana)
        .where(Campana.id.in_(de_sus_regalos.where(*regalos)))
        .order_by(Campana.id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    ).all()
    abiertas = [c.id for c in sin_cerrar if c.estado != "cerrada"]
    if not abiertas:
        return
    suyos = select(Articulo.id).where(Articulo.campana_id.in_(abiertas))
    for pedido in db.scalars(
        con_bloqueo(select(Pedido).where(*regalos, Pedido.articulo_id.in_(suyos)))
    ):
        _cerrar(pedido, "cancelado", ahora)
        _auditar(db, ("sistema", None), "anulado", pedido, causa="baja")
    db.flush()


# ── Panel: listado y ficha (US8, FR-032) ─────────────────────────────────────────────────────


def _condicion_estado(estado: str) -> ColumnElement[bool]:
    """Lo mismo que dice «Estado en palabras»: nada sale en dos filtros."""
    if estado == "en_revision":
        return en_revision_sql()
    if estado == "por_entregar":
        return Pedido.estado_logistico.in_(POR_ENTREGAR)
    if estado in SIGUIENTES:
        return Pedido.estado_logistico == estado
    return and_(Pedido.estado_economico == estado, ~en_revision_sql())


def _condiciones(f: FiltrosPedidos) -> list[ColumnElement[bool]]:
    condiciones: list[ColumnElement[bool]] = []
    texto = (f.q or "").strip().lower()[: membresia.BUSQUEDA_MAX]
    if texto:
        # La misma expresión que el índice trigrama de la 013; `%`, `_` y `\` como texto.
        escapado = texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        persona = func.lower(Cuenta.nombre + " " + Cuenta.apellidos + " " + Cuenta.correo)
        por_texto = persona.like(f"%{escapado}%", escape="\\")
        if texto.isascii() and texto.isdigit() and len(texto) <= ID_CIFRAS_MAX:
            por_texto = or_(por_texto, Pedido.id == int(texto))
            if len(texto) <= membresia.NUMERO_CIFRAS_MAX:
                por_texto = or_(por_texto, Socio.numero == int(texto))
        condiciones.append(por_texto)
    if f.campana:
        condiciones.append(Campana.id == f.campana)
    if f.articulo:
        condiciones.append(Pedido.articulo_id == f.articulo)
    if f.cuenta:
        condiciones.append(Pedido.cuenta_id == f.cuenta)
    if f.estado:
        condiciones.append(_condicion_estado(f.estado))
    return condiciones


def listar(
    db: Session, filtros: FiltrosPedidos, limite: int = 25, desplazamiento: int = 0
) -> tuple[list[Vista], int]:
    """Los filtros se suman; del más reciente al más antiguo."""
    consulta = _con_todo(*_condiciones(filtros))
    total = db.scalar(
        select(func.count()).select_from(consulta.with_only_columns(Pedido.id).subquery())
    )
    pagina = consulta.order_by(Pedido.creado_en.desc(), Pedido.id.desc())
    return _vistas(db, pagina.limit(limite).offset(desplazamiento)), total or 0


def ver(db: Session, pedido_id: int) -> Vista:
    vistas = _vistas(db, _con_todo(Pedido.id == pedido_id))
    if not vistas:
        raise NoEncontrado(NO_EXISTE)
    return vistas[0]


def historial(db: Session, pedido_id: int) -> tuple[Sequence[Auditoria], dict[int, str]]:
    """Quién hizo cada cambio, cuándo y por qué, de la auditoría (R13)."""
    filas = auditoria.ultimas_de(db, "pedido", pedido_id, HISTORIAL_MAX)
    return filas, auditoria.nombres_administradores(db, filas)


# ── Panel: pasos, entrega, anular y admitir (US8 y US10) ─────────────────────────────────────


def _para_gestionar(
    db: Session, pedido_id: int, version: int
) -> tuple[Pedido, Campana, Pago | None, Cuenta]:
    previo = db.get(Pedido, pedido_id)
    if previo is None:
        raise NoEncontrado(NO_EXISTE)
    cuenta = obtener_cuenta(db, previo.cuenta_id, bloquear=True)
    pago = None
    if previo.pago_id is not None:
        pago = pagos.bloquear_pago(db, Pago.id == previo.pago_id)
    campana = _campana_de(db, previo)
    pedido = _releer(db, pedido_id)
    if pedido.version != version:
        raise Conflicto()
    return pedido, campana, pago, cuenta


def _dar_paso(
    db: Session,
    s: Settings,
    admin_id: int,
    pedido: Pedido,
    campana: Campana,
    cuenta: Cuenta,
    estado: str,
    ahora: datetime,
    motivo: str | None = None,
) -> None:
    antes = pedido.estado_logistico
    pedido.estado_logistico = estado
    if estado == "entregado":
        pedido.entregado_en = ahora
    elif antes == "entregado":
        pedido.entregado_en = None  # se deshace: vuelve a estar disponible desde cuando lo estaba
    elif estado == "disponible":
        pedido.disponible_en = ahora
    pedido.version += 1
    _auditar(db, ("administrador", admin_id), "estado", pedido, motivo, antes=antes, estado=estado)
    if estado == "disponible":
        _avisar(db, s, "pedido_disponible", pedido, campana, cuenta)


def cambiar_paso(
    db: Session,
    s: Settings,
    admin_id: int,
    pedido_id: int,
    version: int,
    estado: str,
    motivo: str | None = None,
    ahora: datetime | None = None,
) -> None:
    """Un pedido a su siguiente paso. Deshacer una entrega exige un motivo (FR-029)."""
    pedido, campana, _, cuenta = _para_gestionar(db, pedido_id, version)
    if estado not in pasos_de(pedido, campana):
        raise Conflicto(PASO_NO_VALIDO)
    deshace = pedido.estado_logistico == "entregado"
    motivo_n = validar_motivo(motivo or "") if deshace else None
    _dar_paso(db, s, admin_id, pedido, campana, cuenta, estado, ahora or ahora_utc(), motivo_n)
    db.flush()


def avanzar(
    db: Session,
    s: Settings,
    admin_id: int,
    campana_id: int,
    estado: str,
    articulo_id: int | None = None,
    ahora: datetime | None = None,
) -> int:
    """Da el paso a todos los pedidos para los que sea válido y dice a cuántos (FR-030).

    Nunca a `entregado`, que es de uno en uno. Las cuentas se bloquean antes y por orden, para no
    cruzarse con una baja ni con un pedido suyo (R7 y R14).
    """
    ahora = ahora or ahora_utc()
    if db.get(Campana, campana_id) is None:
        raise NoEncontrado(campanas.NO_EXISTE)
    suyos = select(Articulo.id).where(Articulo.campana_id == campana_id)
    if articulo_id is not None:
        suyos = suyos.where(Articulo.id == articulo_id)
        if db.scalar(suyos) is None:
            raise NoEncontrado(campanas.ARTICULO_NO_EXISTE)
    desde = [e for e in POR_ENTREGAR if estado in SIGUIENTES[e]]
    afectados = (Pedido.articulo_id.in_(suyos), Pedido.estado_logistico.in_(desde))
    cuentas = {
        c.id: c
        for c in db.scalars(
            select(Cuenta)
            .where(Cuenta.id.in_(select(Pedido.cuenta_id).where(*afectados)))
            .order_by(Cuenta.id)
            .with_for_update(read=True, key_share=True)
            .execution_options(populate_existing=True)
        )
    }
    campana = campanas.bloquear(db, campana_id, compartida=True)
    if estado == "en_produccion" and not campana.fabricacion:
        raise Conflicto(NO_FABRICA)
    pedidos = db.scalars(
        con_bloqueo(
            select(Pedido).where(*afectados, Pedido.cuenta_id.in_(cuentas)).order_by(Pedido.id)
        )
    ).all()
    for pedido in pedidos:
        _dar_paso(db, s, admin_id, pedido, campana, cuentas[pedido.cuenta_id], estado, ahora)
    db.flush()
    return len(pedidos)


def anular(
    db: Session,
    admin_id: int,
    pedido_id: int,
    version: int,
    motivo: str,
    ahora: datetime | None = None,
) -> None:
    """Un regalo sin entregar o un cobro en revisión (FR-023). No devuelve dinero."""
    motivo_n = validar_motivo(motivo)
    pedido, _, pago, _ = _para_gestionar(db, pedido_id, version)
    if not _anulable_en_panel(pedido, pago):
        raise Conflicto(NO_ANULABLE)
    _cerrar(pedido, "cancelado", ahora or ahora_utc())
    _auditar(db, ("administrador", admin_id), "anulado", pedido, motivo_n, causa="administracion")
    db.flush()


def admitir(
    db: Session,
    s: Settings,
    admin_id: int,
    pedido_id: int,
    version: int,
    motivo: str,
    ahora: datetime | None = None,
) -> None:
    """Confirma un pedido cobrado que esperaba una decisión (FR-036).

    Con la campaña cerrada consta como ajuste. No resuelve la incidencia: eso lleva su propia nota.
    """
    motivo_n = validar_motivo(motivo)
    pedido, campana, pago, cuenta = _para_gestionar(db, pedido_id, version)
    if not _admisible(pedido, pago):
        raise Conflicto(NO_ADMISIBLE)
    if _hay_otro_vivo(db, pedido):
        raise Conflicto(YA_HAY_OTRO)
    _confirmar(db, s, pedido, campana, cuenta, ahora or ahora_utc())
    ajuste = campana.estado == "cerrada"
    _auditar(db, ("administrador", admin_id), "admitido", pedido, motivo_n, ajuste=ajuste)
    db.flush()
