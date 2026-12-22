"""Contrato de la pasarela de pago (feature 015, research R2).

Los servicios hablan con Stripe solo a través de este contrato y de sus tipos propios: ningún
objeto del SDK sale de `app/pagos/stripe.py`. Así las pruebas inyectan un doble
(`tests/pasarela_simulada.py`, fuera de `app`, FR-052) y la 022 podrá reutilizar la misma
interfaz para los pedidos (BASE_COMUN §7).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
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

# Tipos de aviso que la 015 procesa; cualquier otro se registra como ignorado (FR-021).
AVISO_SESION_COMPLETADA = "checkout.session.completed"
AVISO_SESION_CADUCADA = "checkout.session.expired"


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


@dataclass(frozen=True)
class PrecioPasarela:
    """Un precio de Stripe, para comprobarlo al guardar el plan (research R14)."""

    id: str
    activo: bool
    tipo: str
    moneda: str
    importe_centimos: int | None
    modo_real: bool


@dataclass(frozen=True)
class AvisoPasarela:
    """Un aviso (webhook) con la firma ya verificada. `sesion` solo en los de Checkout."""

    id: str
    tipo: str
    modo_real: bool
    objeto_id: str | None
    sesion: SesionPago | None = None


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
        precio: str,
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

    def verificar_aviso(self, cuerpo: bytes, firma: str | None) -> AvisoPasarela:
        """Verifica la firma sobre el cuerpo en bruto y lo traduce. `FirmaInvalida` si falla."""
        ...
