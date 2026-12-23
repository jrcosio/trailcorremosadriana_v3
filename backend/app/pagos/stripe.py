"""Implementación de la pasarela con el SDK oficial de Stripe (feature 015, research R1, R2 y R21;
suscripciones, facturas, cobros y portal, de la 016).

Es el único módulo que importa `stripe`. Traduce cada respuesta a los tipos propios de
`pasarela.py` y cada error del SDK a los errores propios, con el mensaje resumido y sin la clave,
el secreto, las cabeceras ni el cuerpo (FR-053). Del cobro solo se toma la página de recibo:
nunca la marca, las últimas cifras ni la caducidad de la tarjeta (FR-054).
"""

from __future__ import annotations

import logging
import math
from datetime import UTC, datetime
from typing import Any

import stripe

from app.core.config import Settings
from app.pagos.pasarela import (
    AVISOS_COBRO,
    DISPUTA_GANADA,
    FACTURA_ABIERTA,
    MODO_PAGO,
    SUSCRIPCION_CANCELADA,
    AvisoPasarela,
    CobroPasarela,
    FacturaPasarela,
    FirmaInvalida,
    LineaFactura,
    ObjetoInexistente,
    OperacionRechazada,
    PasarelaCaida,
    PasarelaNoDisponible,
    PortalPasarela,
    PrecioEnLinea,
    PrecioInexistente,
    PrecioPasarela,
    SesionNoCaducable,
    SesionPago,
    SuscripcionPasarela,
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


def _instante(valor: Any) -> datetime | None:
    return datetime.fromtimestamp(valor, UTC) if isinstance(valor, int) else None


def _metadatos(datos: dict[str, Any]) -> dict[str, str]:
    return {str(k): str(v) for k, v in (datos.get("metadata") or {}).items()}


def _elementos(datos: dict[str, Any], clave: str) -> list[dict[str, Any]]:
    """Los elementos de una lista incluida en un objeto (`{"data": […]}`)."""
    return list((datos.get(clave) or {}).get("data") or [])


def sesion_de(datos: dict[str, Any]) -> SesionPago:
    """Convierte una sesión de Checkout (ya como `dict`) al tipo propio."""
    intento = datos.get("payment_intent")
    url_recibo = None
    if isinstance(intento, dict):
        cobro = intento.get("latest_charge")
        if isinstance(cobro, dict):
            # Solo la página de recibo; nada del medio de pago (FR-054).
            url_recibo = _https(cobro.get("receipt_url"))
    return SesionPago(
        id=str(datos["id"]),
        url=_https(datos.get("url")),
        estado=datos.get("status"),
        estado_cobro=datos.get("payment_status"),
        importe_centimos=datos.get("amount_total"),
        moneda=datos.get("currency"),
        cliente=_identificador(datos.get("customer")),
        referencia=datos.get("client_reference_id"),
        metadatos=_metadatos(datos),
        modo_real=bool(datos.get("livemode")),
        payment_intent=_identificador(intento),
        expira_en=_instante(datos.get("expires_at")),
        url_recibo=url_recibo,
        modo=str(datos.get("mode") or MODO_PAGO),
        suscripcion=_identificador(datos.get("subscription")),
        factura=_identificador(datos.get("invoice")),
    )


def suscripcion_de(datos: dict[str, Any], consultada_en: datetime) -> SuscripcionPasarela:
    """Convierte una suscripción. El periodo y el precio van en su única línea (API fijada)."""
    lineas = _elementos(datos, "items")
    linea = lineas[0] if lineas else {}
    detalle = datos.get("cancellation_details") or {}
    return SuscripcionPasarela(
        id=str(datos["id"]),
        estado=str(datos.get("status") or ""),
        cliente=_identificador(datos.get("customer")),
        precio=_identificador(linea.get("price")),
        periodo_fin=_instante(linea.get("current_period_end")),
        cancelar_al_final=bool(datos.get("cancel_at_period_end") or datos.get("cancel_at")),
        motivo_cancelacion=detalle.get("reason"),
        metadatos=_metadatos(datos),
        ultima_factura=_identificador(datos.get("latest_invoice")),
        modo_real=bool(datos.get("livemode")),
        consultada_en=consultada_en,
    )


def _linea_de(datos: dict[str, Any]) -> LineaFactura:
    """El periodo de servicio es el de la línea: el de la factura es otra cosa (research R6)."""
    periodo = datos.get("period") or {}
    precio = ((datos.get("pricing") or {}).get("price_details") or {}).get("price")
    padre = datos.get("parent") or {}
    detalle = padre.get("subscription_item_details") or padre.get("invoice_item_details") or {}
    return LineaFactura(
        precio=_identificador(precio),
        cantidad=datos.get("quantity"),
        inicio=datetime.fromtimestamp(int(periodo["start"]), UTC),
        fin=datetime.fromtimestamp(int(periodo["end"]), UTC),
        prorrateo=bool(detalle.get("proration")),
    )


def _intento_de(datos: dict[str, Any]) -> str | None:
    """El PaymentIntent que pagó la factura o, si aún no se ha pagado, el que lo intenta."""
    pagos = _elementos(datos, "payments")
    pagos.sort(key=lambda p: (p.get("status") != "paid", not p.get("is_default")))
    for pago in pagos:
        intento = _identificador((pago.get("payment") or {}).get("payment_intent"))
        if intento:
            return intento
    return None


def factura_de(datos: dict[str, Any]) -> FacturaPasarela:
    detalle = (datos.get("parent") or {}).get("subscription_details") or {}
    return FacturaPasarela(
        id=str(datos["id"]),
        estado=str(datos.get("status") or ""),
        motivo=datos.get("billing_reason"),
        cliente=_identificador(datos.get("customer")),
        suscripcion=_identificador(detalle.get("subscription")),
        moneda=datos.get("currency"),
        total_centimos=int(datos.get("total") or 0),
        cobrado_centimos=int(datos.get("amount_paid") or 0),
        lineas=tuple(_linea_de(linea) for linea in _elementos(datos, "lines")),
        metadatos=_metadatos(detalle),
        intentos=int(datos.get("attempt_count") or 0),
        proximo_intento_en=_instante(datos.get("next_payment_attempt")),
        payment_intent=_intento_de(datos),
        modo_real=bool(datos.get("livemode")),
    )


def cobro_de(
    datos: dict[str, Any], disputas: list[dict[str, Any]], consultado_en: datetime
) -> CobroPasarela:
    """Del cobro solo se toman importes y la página de recibo; nada de la tarjeta (FR-054)."""
    cobro = datos.get("latest_charge")
    cobro = cobro if isinstance(cobro, dict) else {}
    # Si hubo varias, manda la que sigue abierta o se perdió; entre iguales, la más reciente.
    disputas = sorted(
        disputas, key=lambda d: (d.get("status") in DISPUTA_GANADA, -int(d.get("created") or 0))
    )
    disputa = disputas[0] if disputas else {}
    return CobroPasarela(
        payment_intent=str(datos["id"]),
        cliente=_identificador(datos.get("customer")),
        cobrado_centimos=int(cobro.get("amount_captured") or 0),
        reembolsado_centimos=int(cobro.get("amount_refunded") or 0),
        disputa=disputa.get("status"),
        disputado_centimos=int(disputa.get("amount") or 0),
        url_recibo=_https(cobro.get("receipt_url")),
        modo_real=bool(datos.get("livemode")),
        consultado_en=consultado_en,
    )


def _linea(precio: str | PrecioEnLinea) -> dict[str, Any]:
    """Lo que se cobra: un precio ya creado en Stripe o su nombre e importe (022, R2)."""
    if isinstance(precio, str):
        return {"price": precio}
    return {
        "price_data": {
            "currency": "eur",
            "unit_amount": precio.importe_centimos,
            "product_data": {"name": precio.nombre},
        }
    }


def _no_admitido(configuracion: Any) -> tuple[str, ...]:
    """Opciones del portal que la aplicación no soporta (FR-025, research R14)."""
    if not isinstance(configuracion, dict):
        return ("configuración desconocida",)
    opciones = configuracion.get("features") or {}
    problemas = []
    if (opciones.get("subscription_update") or {}).get("enabled"):
        problemas.append("cambiar de plan o de cantidad")
    if (opciones.get("subscription_pause") or {}).get("enabled"):
        problemas.append("pausar la suscripción")
    cancelar = opciones.get("subscription_cancel") or {}
    if cancelar.get("enabled") and cancelar.get("mode") != "at_period_end":
        problemas.append("cancelar al instante")
    return tuple(problemas)


def precio_de(datos: dict[str, Any]) -> PrecioPasarela:
    recurrente = datos.get("recurring") or {}
    return PrecioPasarela(
        id=str(datos["id"]),
        activo=bool(datos.get("active")),
        tipo=str(datos.get("type") or ""),
        moneda=str(datos.get("currency") or ""),
        importe_centimos=datos.get("unit_amount"),
        modo_real=bool(datos.get("livemode")),
        intervalo=recurrente.get("interval"),
        cada=recurrente.get("interval_count"),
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
            if contexto == "objeto" and exc.code == "resource_missing":
                return ObjetoInexistente(mensaje)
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
        precio: str | PrecioEnLinea,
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
            "line_items": [{**_linea(precio), "quantity": 1}],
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

    # Suscripciones, facturas y portal (feature 016) ------------------------------------------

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
        acuerdo: dict[str, Any] = {"metadata": metadatos}
        if primer_cargo_en is not None:
            # Hoy no se cobra nada: el ciclo empieza al terminar lo ya pagado (research R4). Al
            # segundo siguiente, porque Stripe no guarda fracciones y antes habría solape.
            acuerdo["billing_cycle_anchor"] = math.ceil(primer_cargo_en.timestamp())
            acuerdo["proration_behavior"] = "none"
        parametros: dict[str, Any] = {
            "mode": "subscription",
            "allowed_payment_method_types": ["card"],
            "locale": "es",
            "line_items": [{"price": precio, "quantity": 1}],
            "customer": cliente,
            "client_reference_id": referencia,
            "metadata": metadatos,
            "subscription_data": acuerdo,
            "success_url": url_exito,
            "cancel_url": url_cancelacion,
        }
        if aviso:
            parametros["custom_text"] = {"submit": {"message": aviso}}
        sesion = self._llamar(
            lambda: self._cliente.v1.checkout.sessions.create(
                params=parametros,  # type: ignore[arg-type]
                options={"idempotency_key": clave_idempotencia},
            )
        )
        return sesion_de(sesion.to_dict())

    def obtener_suscripcion(self, suscripcion_id: str) -> SuscripcionPasarela:
        ahora = datetime.now(UTC)
        objeto = self._llamar(
            lambda: self._cliente.v1.subscriptions.retrieve(suscripcion_id), contexto="objeto"
        )
        return suscripcion_de(objeto.to_dict(), ahora)

    def listar_suscripciones(self, cliente: str) -> list[SuscripcionPasarela]:
        ahora = datetime.now(UTC)
        lista = self._llamar(
            lambda: self._cliente.v1.subscriptions.list(
                params={"customer": cliente, "status": "all", "limit": 100}
            )
        )
        return [suscripcion_de(s, ahora) for s in lista.to_dict().get("data") or []]

    # Lo que se lee vale para cuando se pidió; lo que se escribe, para cuando Stripe responde. Así
    # una lectura hecha mientras se aplicaba el cambio no parece más reciente (016, research R5).

    def cambiar_cancelacion(self, suscripcion_id: str, *, cancelar: bool) -> SuscripcionPasarela:
        objeto = self._llamar(
            lambda: self._cliente.v1.subscriptions.update(
                suscripcion_id, params={"cancel_at_period_end": cancelar}
            ),
            contexto="objeto",
        )
        return suscripcion_de(objeto.to_dict(), datetime.now(UTC))

    def cancelar_suscripcion(self, suscripcion_id: str) -> SuscripcionPasarela:
        try:
            objeto = self._llamar(
                lambda: self._cliente.v1.subscriptions.cancel(
                    suscripcion_id, params={"prorate": False, "invoice_now": False}
                ),
                contexto="objeto",
            )
        except ObjetoInexistente:
            # Stripe responde lo mismo si ya estaba cancelada: decide su estado (research R9).
            actual = self.obtener_suscripcion(suscripcion_id)
            if actual.estado != SUSCRIPCION_CANCELADA:
                raise
            return actual
        return suscripcion_de(objeto.to_dict(), datetime.now(UTC))

    def obtener_factura(self, factura_id: str) -> FacturaPasarela:
        objeto = self._llamar(
            lambda: self._cliente.v1.invoices.retrieve(factura_id, params={"expand": ["payments"]}),
            contexto="objeto",
        )
        return factura_de(objeto.to_dict())

    def listar_facturas(
        self, suscripcion_id: str, *, estado: str | None = None
    ) -> list[FacturaPasarela]:
        parametros: dict[str, Any] = {
            "subscription": suscripcion_id,
            "limit": 100,
            "expand": ["data.payments"],
        }
        if estado:
            parametros["status"] = estado
        lista = self._llamar(
            lambda: self._cliente.v1.invoices.list(params=parametros)  # type: ignore[arg-type]
        )
        # Stripe da primero la más reciente; se aplican en el orden en que se cobraron.
        return [factura_de(f) for f in reversed(lista.to_dict().get("data") or [])]

    def anular_factura(self, factura_id: str) -> None:
        try:
            self._llamar(
                lambda: self._cliente.v1.invoices.void_invoice(factura_id), contexto="objeto"
            )
        except OperacionRechazada:
            # Ya no estaba abierta (se pagó o se anuló entre medias): no queda nada que detener.
            if self.obtener_factura(factura_id).estado == FACTURA_ABIERTA:
                raise

    def obtener_cobro(self, payment_intent: str) -> CobroPasarela:
        ahora = datetime.now(UTC)
        intento = self._llamar(
            lambda: self._cliente.v1.payment_intents.retrieve(
                payment_intent, params={"expand": ["latest_charge"]}
            ),
            contexto="objeto",
        )
        datos = intento.to_dict()
        cobro = datos.get("latest_charge")
        disputas: list[dict[str, Any]] = []
        if isinstance(cobro, dict) and cobro.get("disputed"):
            lista = self._llamar(
                lambda: self._cliente.v1.disputes.list(params={"payment_intent": payment_intent})
            )
            disputas = lista.to_dict().get("data") or []
        return cobro_de(datos, disputas, ahora)

    def cobros_con_cambios(self, desde: datetime) -> list[str]:
        parametros: dict[str, Any] = {"created": {"gte": int(desde.timestamp())}, "limit": 100}

        def recorrer() -> list[str]:
            encontrados: dict[str, None] = {}
            for lista in (self._cliente.v1.refunds, self._cliente.v1.disputes):
                for objeto in lista.list(params=parametros).auto_paging_iter():
                    intento = _identificador(objeto.to_dict().get("payment_intent"))
                    if intento:
                        encontrados[intento] = None
            return list(encontrados)

        return self._llamar(recorrer)

    def abrir_portal(self, *, cliente: str, url_vuelta: str) -> PortalPasarela:
        portal = self._llamar(
            lambda: self._cliente.v1.billing_portal.sessions.create(
                params={
                    "customer": cliente,
                    "return_url": url_vuelta,
                    "locale": "es",
                    "expand": ["configuration"],
                }
            )
        )
        datos = portal.to_dict()
        url = _https(datos.get("url"))
        if url is None:
            raise OperacionRechazada("Stripe no ha devuelto la dirección del portal.")
        return PortalPasarela(url=url, no_admitido=_no_admitido(datos.get("configuration")))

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
            tipo = str(datos["type"])
            intento = objeto.get("payment_intent") if tipo in AVISOS_COBRO else None
            return AvisoPasarela(
                id=str(datos["id"]),
                tipo=tipo,
                modo_real=bool(datos.get("livemode")),
                objeto_id=_identificador(objeto.get("id")),
                sesion=sesion,
                payment_intent=_identificador(intento),
            )
        except stripe.SignatureVerificationError:
            raise FirmaInvalida("Firma no válida.") from None
        except (ValueError, KeyError, TypeError, AttributeError):
            # Firmado pero no es un evento de Stripe (JSON inválido o sin identificador).
            raise FirmaInvalida("Aviso no válido.") from None
