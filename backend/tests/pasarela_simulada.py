"""Doble de la pasarela de pago para las pruebas (feature 015, research R2).

Vive fuera de `app`, así que no viaja en la imagen de producción ni lo puede activar ninguna
variable (FR-052). Las pruebas lo inyectan con `app.dependency_overrides[obtener_pasarela]` o
como argumento de los servicios.

Guarda en memoria clientes, sesiones y precios, y anota cada llamada con sus argumentos para
inspeccionar los metadatos y las claves de idempotencia. La verificación de avisos delega en la
implementación real con el secreto de pruebas: la firma se prueba de verdad.
"""

from __future__ import annotations

import itertools
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from pydantic import SecretStr

from app.core.config import Settings
from app.pagos.pasarela import (
    SESION_ABIERTA,
    SESION_CADUCADA,
    SESION_COMPLETADA,
    AvisoPasarela,
    OperacionRechazada,
    PrecioInexistente,
    PrecioPasarela,
    SesionNoCaducable,
    SesionPago,
)
from app.pagos.stripe import PasarelaStripe

CLAVE_PRUEBAS = "sk_test_pruebas_015"
SECRETO_AVISOS_PRUEBAS = "whsec_pruebas_015_firma_de_avisos"


class PasarelaSimulada:
    def __init__(
        self, *, secreto_avisos: str = SECRETO_AVISOS_PRUEBAS, modo_real: bool = False
    ) -> None:
        self.modo_real = modo_real
        self.clientes: dict[str, dict[str, str]] = {}
        self.sesiones: dict[str, SesionPago] = {}
        self.precios: dict[str, PrecioPasarela] = {}
        self.llamadas: list[tuple[str, dict]] = []
        self._por_clave: dict[str, str] = {}
        self._fallos: dict[str, list[Exception]] = {}
        self._numeros = itertools.count(1)
        self._real = PasarelaStripe(
            Settings(
                stripe_secret_key=SecretStr(CLAVE_PRUEBAS),
                stripe_webhook_secret=SecretStr(secreto_avisos),
            )
        )

    # Preparación de los casos --------------------------------------------------------------

    def fallar(self, metodo: str, error: Exception, veces: int = 1) -> None:
        """Programa que las próximas `veces` llamadas a `metodo` lancen `error`."""
        self._fallos.setdefault(metodo, []).extend([error] * veces)

    def precio(
        self,
        precio_id: str,
        importe: int | None = 2000,
        *,
        moneda: str = "eur",
        activo: bool = True,
        tipo: str = "one_time",
        modo_real: bool | None = None,
    ) -> PrecioPasarela:
        p = PrecioPasarela(
            id=precio_id,
            activo=activo,
            tipo=tipo,
            moneda=moneda,
            importe_centimos=importe,
            modo_real=self.modo_real if modo_real is None else modo_real,
        )
        self.precios[precio_id] = p
        return p

    def anadir_sesion(self, sesion_id: str, **campos) -> SesionPago:
        """Registra una sesión creada fuera del doble (un pago sembrado por SQL)."""
        base = {
            "url": f"https://checkout.stripe.com/c/pay/{sesion_id}",
            "estado": SESION_ABIERTA,
            "estado_cobro": "unpaid",
            "importe_centimos": 2000,
            "moneda": "eur",
            "cliente": None,
            "referencia": None,
            "metadatos": {},
            "modo_real": self.modo_real,
            "expira_en": datetime.now(UTC) + timedelta(hours=24),
        }
        base.update(campos)
        sesion = SesionPago(id=sesion_id, **base)
        self.sesiones[sesion_id] = sesion
        return sesion

    def completar(
        self,
        sesion_id: str,
        *,
        estado_cobro: str = "paid",
        url_recibo: str | None = None,
        **campos,
    ) -> SesionPago:
        """La persona paga en Stripe: la sesión pasa a `complete` con su cobro."""
        sesion = self.sesiones[sesion_id]
        numero = sesion_id.rsplit("_", 1)[-1]
        sesion = replace(
            sesion,
            estado=SESION_COMPLETADA,
            estado_cobro=estado_cobro,
            payment_intent=campos.pop("payment_intent", f"pi_test_{numero}"),
            url_recibo=url_recibo or f"https://pay.stripe.com/receipts/prueba/{numero}",
            **campos,
        )
        self.sesiones[sesion_id] = sesion
        return sesion

    def caducar(self, sesion_id: str) -> SesionPago:
        """Stripe caduca la sesión por su cuenta."""
        sesion = replace(self.sesiones[sesion_id], estado=SESION_CADUCADA, url=None)
        self.sesiones[sesion_id] = sesion
        return sesion

    def llamadas_a(self, metodo: str) -> list[dict]:
        return [args for nombre, args in self.llamadas if nombre == metodo]

    # Contrato de la pasarela ---------------------------------------------------------------

    def _anotar(self, metodo: str, **args) -> None:
        self.llamadas.append((metodo, args))
        pendientes = self._fallos.get(metodo)
        if pendientes:
            raise pendientes.pop(0)

    def crear_cliente(self, *, clave_idempotencia: str, metadatos: dict[str, str]) -> str:
        self._anotar("crear_cliente", clave_idempotencia=clave_idempotencia, metadatos=metadatos)
        if clave_idempotencia in self._por_clave:
            return self._por_clave[clave_idempotencia]
        cliente_id = f"cus_test_{next(self._numeros)}"
        self.clientes[cliente_id] = dict(metadatos)
        self._por_clave[clave_idempotencia] = cliente_id
        return cliente_id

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
        self._anotar(
            "crear_sesion",
            precio=precio,
            cliente=cliente,
            referencia=referencia,
            metadatos=metadatos,
            url_exito=url_exito,
            url_cancelacion=url_cancelacion,
            clave_idempotencia=clave_idempotencia,
        )
        # La misma clave de idempotencia devuelve la misma sesión, como en Stripe.
        if clave_idempotencia in self._por_clave:
            return self.sesiones[self._por_clave[clave_idempotencia]]
        if precio not in self.precios:
            raise OperacionRechazada("InvalidRequestError: No such price")
        sesion = self.anadir_sesion(
            f"cs_test_{next(self._numeros)}",
            importe_centimos=self.precios[precio].importe_centimos,
            moneda=self.precios[precio].moneda,
            cliente=cliente,
            referencia=referencia,
            metadatos=dict(metadatos),
        )
        self._por_clave[clave_idempotencia] = sesion.id
        return sesion

    def obtener_sesion(self, sesion_id: str, *, con_recibo: bool = False) -> SesionPago:
        self._anotar("obtener_sesion", sesion_id=sesion_id, con_recibo=con_recibo)
        if sesion_id not in self.sesiones:
            raise OperacionRechazada("InvalidRequestError: No such checkout.session")
        sesion = self.sesiones[sesion_id]
        return sesion if con_recibo else replace(sesion, url_recibo=None)

    def caducar_sesion(self, sesion_id: str) -> SesionPago:
        self._anotar("caducar_sesion", sesion_id=sesion_id)
        if sesion_id not in self.sesiones:
            raise OperacionRechazada("InvalidRequestError: No such checkout.session")
        if self.sesiones[sesion_id].estado != SESION_ABIERTA:
            raise SesionNoCaducable("InvalidRequestError: la sesión no está abierta")
        return self.caducar(sesion_id)

    def obtener_precio(self, precio_id: str) -> PrecioPasarela:
        self._anotar("obtener_precio", precio_id=precio_id)
        if precio_id not in self.precios:
            raise PrecioInexistente("InvalidRequestError: No such price")
        return self.precios[precio_id]

    def verificar_aviso(self, cuerpo: bytes, firma: str | None) -> AvisoPasarela:
        self._anotar("verificar_aviso")
        return self._real.verificar_aviso(cuerpo, firma)
