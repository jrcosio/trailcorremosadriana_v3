"""Contrato de la pasarela de pago (feature 015, research R2; ampliado en la 016, R3–R17).

Los servicios hablan con Stripe solo a través de este contrato y de sus tipos propios: ningún
objeto del SDK sale de `app/pagos/stripe.py`. Así las pruebas inyectan un doble
(`tests/pasarela_simulada.py`, fuera de `app`, FR-052) y la 022 podrá reutilizar la misma
interfaz para los pedidos (BASE_COMUN §7).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol

LONGITUD_ERROR = 300
# Claves y secretos de Stripe con cualquier prefijo (secreta, restringida, publicable, avisos),
# también enmascarados («sk_test_****abcd»): nunca llegan a un registro ni a la base (FR-053).
_CLAVES = re.compile(r"\b(?:sk|rk|pk|whsec)_[A-Za-z0-9_*]+")


def resumir_error(exc: BaseException, *, ocultar: Iterable[str] = ()) -> str:
    """Tipo y mensaje corto de un error, sin secretos, a 300 caracteres como máximo.

    Es lo que se guarda en `pagos.motivo_fallo`, `eventos_stripe.ultimo_error` y el registro de
    la API (data-model, research R6 y R21). Nunca la respuesta completa ni las cabeceras.
    """
    texto = " ".join(str(exc).split())
    for secreto in ocultar:
        if secreto:
            texto = texto.replace(secreto, "[oculto]")
    texto = _CLAVES.sub("[oculto]", texto)
    resumen = f"{type(exc).__name__}: {texto}" if texto else type(exc).__name__
    return resumen[:LONGITUD_ERROR]


# Estados de una sesión de Checkout y de su cobro, tal como los da Stripe.
SESION_ABIERTA = "open"
SESION_COMPLETADA = "complete"
SESION_CADUCADA = "expired"
COBRO_PAGADO = "paid"
COBRO_SIN_PAGAR = "unpaid"
MODO_PAGO = "payment"
MODO_SUSCRIPCION = "subscription"

# Estados de una suscripción y de una factura, tal como los da Stripe (feature 016).
SUSCRIPCION_ACTIVA = "active"
SUSCRIPCION_CANCELADA = "canceled"
SUSCRIPCION_SIN_PAGAR = "unpaid"
# Hay una factura sin cobrar: Stripe lo reintenta o ya se ha rendido.
SUSCRIPCION_CON_IMPAGO = ("past_due", SUSCRIPCION_SIN_PAGAR)
# Checkout aún no la ha completado, o no llegó a cobrar el primer pago: no es un acuerdo.
SUSCRIPCION_INCOMPLETA = ("incomplete", "incomplete_expired")
FACTURA_PAGADA = "paid"
FACTURA_ABIERTA = "open"
FACTURA_INCOBRABLE = "uncollectible"
FACTURA_DE_ALTA = "subscription_create"
DISPUTA_GANADA = ("won", "warning_closed", "prevented")
DISPUTA_PERDIDA = "lost"

# Tipos de aviso que se procesan; cualquier otro se registra como ignorado (FR-021 de la 015).
AVISO_SESION_COMPLETADA = "checkout.session.completed"
AVISO_SESION_CADUCADA = "checkout.session.expired"
# Feature 016 (research R5): de estos solo se usan el tipo y los identificadores.
AVISOS_FACTURA = ("invoice.paid", "invoice.payment_failed")
AVISOS_SUSCRIPCION = (
    "customer.subscription.created",
    "customer.subscription.updated",
    "customer.subscription.deleted",
)
AVISOS_COBRO = (
    "charge.refunded",
    "refund.updated",
    "refund.failed",
    "charge.dispute.created",
    "charge.dispute.updated",
    "charge.dispute.closed",
)


@dataclass(frozen=True)
class PrecioEnLinea:
    """Nombre e importe de lo que se cobra, sin crear antes su precio en Stripe (022, R2)."""

    nombre: str
    importe_centimos: int


@dataclass(frozen=True)
class SesionPago:
    """Una sesión de Checkout, reducida a lo que necesita la 015 (sin datos de tarjeta)."""

    id: str
    url: str | None
    estado: str | None
    estado_cobro: str | None
    importe_centimos: int | None
    moneda: str | None
    cliente: str | None
    referencia: str | None
    metadatos: dict[str, str] = field(default_factory=dict)
    modo_real: bool = False
    payment_intent: str | None = None
    expira_en: datetime | None = None
    url_recibo: str | None = None
    # Feature 016: una sesión de suscripción no trae el cobro, sino estas dos referencias (R3).
    modo: str = MODO_PAGO
    suscripcion: str | None = None
    factura: str | None = None


def _ahora() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class SuscripcionPasarela:
    """El estado de una suscripción en Stripe (feature 016)."""

    id: str
    estado: str
    cliente: str | None
    precio: str | None
    periodo_fin: datetime | None
    # Se detendrá: al final del periodo o en una fecha fijada.
    cancelar_al_final: bool = False
    # `cancellation_requested`, `payment_failed`…
    motivo_cancelacion: str | None = None
    metadatos: dict[str, str] = field(default_factory=dict)
    ultima_factura: str | None = None
    modo_real: bool = False
    # Cuándo se pidió: un estado más antiguo que el aplicado se descarta (research R5).
    consultada_en: datetime = field(default_factory=_ahora)

    @property
    def cancelada(self) -> bool:
        return self.estado == SUSCRIPCION_CANCELADA


@dataclass(frozen=True)
class LineaFactura:
    precio: str | None
    cantidad: int | None
    inicio: datetime
    fin: datetime
    prorrateo: bool = False


@dataclass(frozen=True)
class FacturaPasarela:
    """Una factura de una suscripción: lo cobrado y el periodo de servicio de cada línea (R6)."""

    id: str
    estado: str
    motivo: str | None
    cliente: str | None
    suscripcion: str | None
    moneda: str | None
    total_centimos: int
    cobrado_centimos: int
    lineas: tuple[LineaFactura, ...] = ()
    metadatos: dict[str, str] = field(default_factory=dict)
    intentos: int = 0
    proximo_intento_en: datetime | None = None
    payment_intent: str | None = None
    modo_real: bool = False


@dataclass(frozen=True)
class CobroPasarela:
    """Un cobro: su recibo, lo reembolsado de verdad y si tiene una disputa (R16, R17)."""

    payment_intent: str
    cliente: str | None
    cobrado_centimos: int
    reembolsado_centimos: int = 0
    disputa: str | None = None  # estado de la disputa que manda, o nulo
    disputado_centimos: int = 0
    url_recibo: str | None = None
    modo_real: bool = False
    consultado_en: datetime = field(default_factory=_ahora)


@dataclass(frozen=True)
class PortalPasarela:
    """El portal de un cliente. `no_admitido`: opciones que la aplicación no soporta (R14)."""

    url: str
    no_admitido: tuple[str, ...] = ()


@dataclass(frozen=True)
class PrecioPasarela:
    """Un precio de Stripe, para comprobarlo al guardar el plan (research R14)."""

    id: str
    activo: bool
    tipo: str
    moneda: str
    importe_centimos: int | None
    modo_real: bool
    # Solo en los recurrentes (feature 016, research R19).
    intervalo: str | None = None
    cada: int | None = None


@dataclass(frozen=True)
class AvisoPasarela:
    """Un aviso (webhook) con la firma ya verificada. `sesion` solo en los de Checkout.

    `payment_intent`: el cobro al que se refiere un aviso de reembolso o de disputa (016).
    """

    id: str
    tipo: str
    modo_real: bool
    objeto_id: str | None
    sesion: SesionPago | None = None
    payment_intent: str | None = None


class ErrorPasarela(Exception):
    """Base de los errores propios. El mensaje ya va resumido y sin secretos (FR-053)."""


class PasarelaNoDisponible(ErrorPasarela):
    """No hay clave o secreto de avisos configurados."""


class PasarelaCaida(ErrorPasarela):
    """Fallo transitorio: red, tiempo de espera, 5xx o límite de Stripe. Se puede reintentar."""


class OperacionRechazada(ErrorPasarela):
    """Stripe rechaza la petición (clave revocada, precio archivado…): no se arregla repitiendo."""


class SesionNoCaducable(OperacionRechazada):
    """La sesión ya no está abierta: se ha completado o ya había caducado."""


class PrecioInexistente(OperacionRechazada):
    """El precio no existe en la cuenta de Stripe configurada."""


class ObjetoInexistente(OperacionRechazada):
    """La suscripción, la factura o el cobro no existen en la cuenta de Stripe configurada."""


class FirmaInvalida(ErrorPasarela):
    """El aviso no viene firmado con el secreto configurado, está alterado o es antiguo."""


class Pasarela(Protocol):
    """Lo que los servicios de pagos piden a la pasarela. Nunca la construyen: la reciben."""

    def crear_cliente(self, *, clave_idempotencia: str, metadatos: dict[str, str]) -> str:
        """Crea el cliente de Stripe de una cuenta, sin correo ni nombre (research R5)."""
        ...

    def crear_sesion(
        self,
        *,
        precio: str | PrecioEnLinea,
        cliente: str,
        referencia: str,
        metadatos: dict[str, str],
        url_exito: str,
        url_cancelacion: str,
        clave_idempotencia: str,
    ) -> SesionPago:
        """Crea la sesión de Checkout de un pago único con tarjeta (P25)."""
        ...

    def obtener_sesion(self, sesion_id: str, *, con_recibo: bool = False) -> SesionPago:
        """Consulta una sesión; con `con_recibo`, también la página de recibo del cobro."""
        ...

    def caducar_sesion(self, sesion_id: str) -> SesionPago:
        """Cierra en Stripe una sesión abierta (P26). `SesionNoCaducable` si ya no lo está."""
        ...

    def obtener_precio(self, precio_id: str) -> PrecioPasarela:
        """Consulta un precio. `PrecioInexistente` si no existe."""
        ...

    # Feature 016 ---------------------------------------------------------------------------

    def crear_sesion_suscripcion(
        self,
        *,
        precio: str,
        cliente: str,
        referencia: str,
        metadatos: dict[str, str],
        url_exito: str,
        url_cancelacion: str,
        clave_idempotencia: str,
        primer_cargo_en: datetime | None = None,
        aviso: str | None = None,
    ) -> SesionPago:
        """Crea la sesión de Checkout de una suscripción anual con tarjeta (research R3 y R4).

        Con `primer_cargo_en`, hoy no se cobra nada y el ciclo empieza en ese instante; `aviso`
        es el texto que se ve junto al botón de Stripe.
        """
        ...

    def obtener_suscripcion(self, suscripcion_id: str) -> SuscripcionPasarela:
        """Consulta una suscripción. `ObjetoInexistente` si no existe."""
        ...

    def listar_suscripciones(self, cliente: str) -> list[SuscripcionPasarela]:
        """Las suscripciones de un cliente, en cualquier estado, de la más reciente."""
        ...

    def cambiar_cancelacion(self, suscripcion_id: str, *, cancelar: bool) -> SuscripcionPasarela:
        """Detiene la renovación al final del periodo, o lo deshace."""
        ...

    def cancelar_suscripcion(self, suscripcion_id: str) -> SuscripcionPasarela:
        """La cancela al instante, sin prorrateo. No falla si ya estaba cancelada."""
        ...

    def obtener_factura(self, factura_id: str) -> FacturaPasarela:
        """Consulta una factura con sus cobros. `ObjetoInexistente` si no existe."""
        ...

    def listar_facturas(
        self, suscripcion_id: str, *, estado: str | None = None
    ) -> list[FacturaPasarela]:
        """Las facturas de una suscripción, de la más antigua a la más reciente."""
        ...

    def anular_factura(self, factura_id: str) -> None:
        """Anula una factura abierta, para que Stripe deje de intentar cobrarla."""
        ...

    def obtener_cobro(self, payment_intent: str) -> CobroPasarela:
        """El cobro de un PaymentIntent, con lo reembolsado y sus disputas."""
        ...

    def cobros_con_cambios(self, desde: datetime) -> list[str]:
        """Los PaymentIntent con reembolsos o disputas creados desde esa fecha (R18)."""
        ...

    def abrir_portal(self, *, cliente: str, url_vuelta: str) -> PortalPasarela:
        """Abre el portal de un cliente y dice qué opciones suyas no se admiten (R14)."""
        ...

    def verificar_aviso(self, cuerpo: bytes, firma: str | None) -> AvisoPasarela:
        """Verifica la firma sobre el cuerpo en bruto y lo traduce. `FirmaInvalida` si falla."""
        ...
