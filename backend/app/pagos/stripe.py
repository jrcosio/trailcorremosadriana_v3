"""Implementación de la pasarela con el SDK oficial de Stripe (feature 015, research R1, R2 y R21).

Es el único módulo que importa `stripe`. Traduce cada respuesta a los tipos propios de
`pasarela.py` y cada error del SDK a los errores propios, con el mensaje resumido y sin la clave,
el secreto, las cabeceras ni el cuerpo (FR-053). Del cobro solo se toma la página de recibo:
nunca la marca, las últimas cifras ni la caducidad de la tarjeta (FR-054).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import stripe

from app.core.config import Settings
from app.pagos.pasarela import (
    AvisoPasarela,
    FirmaInvalida,
    OperacionRechazada,
    PasarelaCaida,
    PasarelaNoDisponible,
    PrecioInexistente,
    PrecioPasarela,
    SesionNoCaducable,
    SesionPago,
    resumir_error,
)

# Versión de API del paquete 17.2.0, fijada para que un cambio en la cuenta de Stripe no altere
# los objetos recibidos (R1). Se confirma en la validación en modo de pruebas (R24).
VERSION_API = "2026-12-16.endive"
# Diez segundos por llamada, frente a los 80 por defecto: una caída de Stripe no bloquea la API.
TIEMPO_ESPERA = 10
# El SDK repite los fallos de red con la misma clave de idempotencia.
REINTENTOS = 2
# Antigüedad máxima de un aviso firmado (FR-014).
TOLERANCIA_AVISOS = 300

# El SDK escribe en INFO y DEBUG cada petición y cada respuesta enteras: cuerpos con el correo y
# el nombre del titular del cobro, la marca y las últimas cifras de la tarjeta, y los mensajes de
# error de Stripe. Su registrador queda fijo en WARNING para que subir el nivel del registro
# raíz no los recoja (FR-053, FR-054; T092). Lo que hace falta ver de una llamada está en el
# panel de Stripe, por su `request-id`.
logging.getLogger("stripe").setLevel(logging.WARNING)


def _https(valor: Any) -> str | None:
    """Solo se aceptan direcciones seguras; cualquier otra cosa se descarta."""
    return valor if isinstance(valor, str) and valor.startswith("https://") else None


def _identificador(valor: Any) -> str | None:
    """Un campo que Stripe da como identificador o, expandido, como objeto."""
    if isinstance(valor, dict):
        valor = valor.get("id")
    return valor if isinstance(valor, str) and valor else None


def sesion_de(datos: dict[str, Any]) -> SesionPago:
    """Convierte una sesión de Checkout (ya como `dict`) al tipo propio."""
    intento = datos.get("payment_intent")
    url_recibo = None
    if isinstance(intento, dict):
        cobro = intento.get("latest_charge")
        if isinstance(cobro, dict):
            # Solo la página de recibo; nada del medio de pago (FR-054).
            url_recibo = _https(cobro.get("receipt_url"))
    expira = datos.get("expires_at")
    metadatos = datos.get("metadata") or {}
    return SesionPago(
        id=str(datos["id"]),
        url=_https(datos.get("url")),
        estado=datos.get("status"),
        estado_cobro=datos.get("payment_status"),
        importe_centimos=datos.get("amount_total"),
        moneda=datos.get("currency"),
        cliente=_identificador(datos.get("customer")),
        referencia=datos.get("client_reference_id"),
        metadatos={str(k): str(v) for k, v in metadatos.items()},
        modo_real=bool(datos.get("livemode")),
        payment_intent=_identificador(intento),
        expira_en=datetime.fromtimestamp(expira, UTC) if isinstance(expira, int) else None,
        url_recibo=url_recibo,
    )


def precio_de(datos: dict[str, Any]) -> PrecioPasarela:
    return PrecioPasarela(
        id=str(datos["id"]),
        activo=bool(datos.get("active")),
        tipo=str(datos.get("type") or ""),
        moneda=str(datos.get("currency") or ""),
        importe_centimos=datos.get("unit_amount"),
        modo_real=bool(datos.get("livemode")),
    )


class PasarelaStripe:
    """La pasarela real. Se construye por petición u orden, nunca con la API global."""

    def __init__(self, ajustes: Settings) -> None:
        clave = ajustes.stripe_secret_key.get_secret_value()
        secreto = ajustes.stripe_webhook_secret.get_secret_value()
        if not clave or not secreto:
            raise PasarelaNoDisponible("Los pagos no están configurados.")
        self._secreto_avisos = secreto
        self._ocultar = (clave, secreto)
        self._cliente = stripe.StripeClient(
            clave,
            stripe_version=VERSION_API,
            http_client=stripe.RequestsClient(timeout=TIEMPO_ESPERA),
            max_network_retries=REINTENTOS,
        )

    def __repr__(self) -> str:
        return "PasarelaStripe()"

    # Traducción de errores -----------------------------------------------------------------

    def _traducir(self, exc: stripe.StripeError, contexto: str = "") -> Exception:
        mensaje = resumir_error(exc, ocultar=self._ocultar)
        estado = exc.http_status or 0
        if isinstance(
            exc, (stripe.APIConnectionError, stripe.RateLimitError, stripe.IdempotencyError)
        ):
            # La idempotencia en conflicto es una petición igual aún en curso: se reintenta (R5).
            return PasarelaCaida(mensaje)
        if isinstance(exc, stripe.APIError) or estado >= 500:
            return PasarelaCaida(mensaje)
        if isinstance(exc, stripe.InvalidRequestError):
            if contexto == "precio" and exc.code == "resource_missing":
                return PrecioInexistente(mensaje)
            if contexto == "caducar" and exc.code != "resource_missing":
                # Stripe solo caduca sesiones abiertas: ya se completó o ya había caducado.
                return SesionNoCaducable(mensaje)
        # Clave revocada o sin permiso, petición rechazada: no se arregla repitiendo.
        return OperacionRechazada(mensaje)

    def _llamar(self, funcion, contexto: str = ""):
        try:
            return funcion()
        except stripe.StripeError as exc:
            # `from None`: el error original lleva la respuesta y las cabeceras (FR-053).
            raise self._traducir(exc, contexto) from None

    # Operaciones ---------------------------------------------------------------------------

    def crear_cliente(self, *, clave_idempotencia: str, metadatos: dict[str, str]) -> str:
        cliente = self._llamar(
            lambda: self._cliente.v1.customers.create(
                params={"metadata": metadatos},
                options={"idempotency_key": clave_idempotencia},
            )
        )
        return str(cliente.id)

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
        parametros: dict[str, Any] = {
            "mode": "payment",
            # Solo tarjeta: sin métodos de pago diferidos (P25). Con la API fijada (R1), Stripe ya
            # no admite `payment_method_types` al crear la sesión (validación en modo de
            # pruebas, T102).
            "allowed_payment_method_types": ["card"],
            "locale": "es",
            "line_items": [{"price": precio, "quantity": 1}],
            "customer": cliente,
            "client_reference_id": referencia,
            "metadata": metadatos,
            "payment_intent_data": {"metadata": metadatos},
            "success_url": url_exito,
            "cancel_url": url_cancelacion,
        }
        sesion = self._llamar(
            lambda: self._cliente.v1.checkout.sessions.create(
                params=parametros,  # type: ignore[arg-type]
                options={"idempotency_key": clave_idempotencia},
            )
        )
        return sesion_de(sesion.to_dict())

    def obtener_sesion(self, sesion_id: str, *, con_recibo: bool = False) -> SesionPago:
        parametros = {"expand": ["payment_intent.latest_charge"]} if con_recibo else None
        sesion = self._llamar(
            lambda: self._cliente.v1.checkout.sessions.retrieve(sesion_id, params=parametros)
        )
        return sesion_de(sesion.to_dict())

    def caducar_sesion(self, sesion_id: str) -> SesionPago:
        sesion = self._llamar(
            lambda: self._cliente.v1.checkout.sessions.expire(sesion_id), contexto="caducar"
        )
        return sesion_de(sesion.to_dict())

    def obtener_precio(self, precio_id: str) -> PrecioPasarela:
        precio = self._llamar(
            lambda: self._cliente.v1.prices.retrieve(precio_id), contexto="precio"
        )
        return precio_de(precio.to_dict())

    def verificar_aviso(self, cuerpo: bytes, firma: str | None) -> AvisoPasarela:
        if not firma:
            raise FirmaInvalida("Falta la firma del aviso.")
        try:
            evento = self._cliente.construct_event(
                cuerpo, firma, self._secreto_avisos, tolerance=TOLERANCIA_AVISOS
            )
            datos = evento.to_dict()
            objeto = (datos.get("data") or {}).get("object") or {}
            sesion = sesion_de(objeto) if objeto.get("object") == "checkout.session" else None
            return AvisoPasarela(
                id=str(datos["id"]),
                tipo=str(datos["type"]),
                modo_real=bool(datos.get("livemode")),
                objeto_id=_identificador(objeto.get("id")),
                sesion=sesion,
            )
        except stripe.SignatureVerificationError:
            raise FirmaInvalida("Firma no válida.") from None
        except (ValueError, KeyError, TypeError, AttributeError):
            # Firmado pero no es un evento de Stripe (JSON inválido o sin identificador).
            raise FirmaInvalida("Aviso no válido.") from None
