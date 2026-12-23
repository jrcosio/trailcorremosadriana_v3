"""Doble de la pasarela de pago para las pruebas (feature 015, research R2).

Vive fuera de `app`, así que no viaja en la imagen de producción ni lo puede activar ninguna
variable (FR-052). Las pruebas lo inyectan con `app.dependency_overrides[obtener_pasarela]` o
como argumento de los servicios.

Guarda en memoria clientes, sesiones y precios, y anota cada llamada con sus argumentos para
inspeccionar los metadatos y las claves de idempotencia. La verificación de avisos delega en la
implementación real con el secreto de pruebas: la firma se prueba de verdad.

La 016 añade suscripciones, facturas, cobros y el portal, con el comportamiento comprobado en el
entorno de pruebas de Stripe (specs/016-renovacion-automatica/research.md): `completar_suscripcion`,
`renovar`, `pagar_factura`, `reembolsar` y `disputar` hacen lo que haría Stripe por su cuenta.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from pydantic import SecretStr

from app.core.config import Settings
from app.pagos.pasarela import (
    DISPUTA_GANADA,
    MODO_SUSCRIPCION,
    SESION_ABIERTA,
    SESION_CADUCADA,
    SESION_COMPLETADA,
    AvisoPasarela,
    CobroPasarela,
    FacturaPasarela,
    LineaFactura,
    ObjetoInexistente,
    OperacionRechazada,
    PortalPasarela,
    PrecioEnLinea,
    PrecioInexistente,
    PrecioPasarela,
    SesionNoCaducable,
    SesionPago,
    SuscripcionPasarela,
)
from app.pagos.stripe import PasarelaStripe
from app.services.membresia import sumar_meses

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
        # Feature 016.
        self.suscripciones: dict[str, SuscripcionPasarela] = {}
        self.facturas: dict[str, FacturaPasarela] = {}
        self.cobros: dict[str, CobroPasarela] = {}
        self.portal_no_admitido: tuple[str, ...] = ()
        self._anclas: dict[str, tuple[str, datetime | None]] = {}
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
        intervalo: str | None = None,
        cada: int | None = None,
    ) -> PrecioPasarela:
        p = PrecioPasarela(
            id=precio_id,
            activo=activo,
            tipo=tipo,
            moneda=moneda,
            importe_centimos=importe,
            modo_real=self.modo_real if modo_real is None else modo_real,
            intervalo=intervalo,
            cada=cada,
        )
        self.precios[precio_id] = p
        return p

    def precio_anual(self, precio_id: str, importe: int = 2000, **kw) -> PrecioPasarela:
        kw = {"tipo": "recurring", "intervalo": "year", "cada": 1, **kw}
        return self.precio(precio_id, importe, **kw)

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

    # Lo que hace Stripe con las suscripciones (feature 016) --------------------------------

    def _facturar(
        self, suscripcion_id: str, inicio: datetime, motivo: str, *, pagada: bool, **campos
    ) -> FacturaPasarela:
        sus = self.suscripciones[suscripcion_id]
        fin = sumar_meses(inicio, 12)
        n = next(self._numeros)
        importe = self.precios[sus.precio or ""].importe_centimos or 0
        base = {
            "id": f"in_test_{n}",
            "estado": "paid" if pagada else "open",
            "motivo": motivo,
            "cliente": sus.cliente,
            "suscripcion": sus.id,
            "moneda": "eur",
            "total_centimos": importe,
            "cobrado_centimos": importe if pagada else 0,
            "lineas": (LineaFactura(sus.precio, 1, inicio, fin),),
            "metadatos": dict(sus.metadatos),
            "intentos": 1,
            "proximo_intento_en": None if pagada else inicio + timedelta(days=3),
            "payment_intent": f"pi_test_{n}",
            "modo_real": sus.modo_real,
        }
        factura = FacturaPasarela(**{**base, **campos})
        self.facturas[factura.id] = factura
        self.suscripciones[sus.id] = replace(
            sus,
            periodo_fin=fin,
            ultima_factura=factura.id,
            estado="active" if pagada else "past_due",
        )
        if pagada and factura.payment_intent:
            self._cobrar(factura)
        return factura

    def _cobrar(self, factura: FacturaPasarela) -> None:
        intento = factura.payment_intent or ""
        self.cobros[intento] = CobroPasarela(
            payment_intent=intento,
            cliente=factura.cliente,
            cobrado_centimos=factura.cobrado_centimos,
            url_recibo=f"https://pay.stripe.com/receipts/prueba/{intento}",
            modo_real=factura.modo_real,
        )

    def completar_suscripcion(
        self, sesion_id: str, *, ahora: datetime | None = None, **factura
    ) -> SesionPago:
        """La persona termina Checkout: nace la suscripción y, si se cobra hoy, su factura."""
        sesion = self.sesiones[sesion_id]
        precio, ancla = self._anclas[sesion_id]
        inicio = (ahora or datetime.now(UTC)).replace(microsecond=0)
        sus_id = f"sub_test_{next(self._numeros)}"
        self.suscripciones[sus_id] = SuscripcionPasarela(
            id=sus_id,
            estado="active",
            cliente=sesion.cliente,
            precio=precio,
            periodo_fin=ancla,
            metadatos=dict(sesion.metadatos),
            modo_real=sesion.modo_real,
        )
        creada = None
        if ancla is None:
            creada = self._facturar(sus_id, inicio, "subscription_create", pagada=True, **factura)
        self.sesiones[sesion_id] = replace(
            sesion,
            estado=SESION_COMPLETADA,
            estado_cobro="paid" if creada else "no_payment_required",
            suscripcion=sus_id,
            factura=creada.id if creada else None,
        )
        return self.sesiones[sesion_id]

    def renovar(self, suscripcion_id: str, *, pagada: bool = True, **campos) -> FacturaPasarela:
        """Llega el fin del periodo: Stripe factura el año siguiente y lo cobra, o no puede."""
        inicio = self.suscripciones[suscripcion_id].periodo_fin
        assert inicio is not None
        return self._facturar(suscripcion_id, inicio, "subscription_cycle", pagada=pagada, **campos)

    def pagar_factura(self, factura_id: str) -> FacturaPasarela:
        """Un reintento cobra la factura que había fallado."""
        f = self.facturas[factura_id]
        pagada = replace(
            f, estado="paid", cobrado_centimos=f.total_centimos, proximo_intento_en=None
        )
        self.facturas[factura_id] = pagada
        self.cambiar_suscripcion(f.suscripcion or "", estado="active")
        self._cobrar(pagada)
        return pagada

    def cambiar_suscripcion(self, suscripcion_id: str, **campos) -> SuscripcionPasarela:
        """Un cambio hecho en el portal, en el panel de Stripe o por Stripe."""
        self.suscripciones[suscripcion_id] = replace(self.suscripciones[suscripcion_id], **campos)
        return self.suscripciones[suscripcion_id]

    def cobrar_unico(self, sesion_id: str) -> str:
        """Registra el cobro de una sesión de pago único ya completada."""
        sesion = self.sesiones[sesion_id]
        assert sesion.payment_intent is not None
        self.cobros[sesion.payment_intent] = CobroPasarela(
            payment_intent=sesion.payment_intent,
            cliente=sesion.cliente,
            cobrado_centimos=sesion.importe_centimos or 0,
            url_recibo=sesion.url_recibo,
            modo_real=sesion.modo_real,
        )
        return sesion.payment_intent

    def reembolsar(self, payment_intent: str, centimos: int) -> None:
        """Un reembolso más. Con un importe negativo, uno que ha fallado después."""
        cobro = self.cobros[payment_intent]
        self.cobros[payment_intent] = replace(
            cobro, reembolsado_centimos=cobro.reembolsado_centimos + centimos
        )

    def disputar(self, payment_intent: str, estado: str = "needs_response") -> None:
        cobro = self.cobros[payment_intent]
        importe = 0 if estado in DISPUTA_GANADA else cobro.cobrado_centimos
        self.cobros[payment_intent] = replace(cobro, disputa=estado, disputado_centimos=importe)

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
        precio: str | PrecioEnLinea,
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
        if isinstance(precio, PrecioEnLinea):
            if precio.importe_centimos < 50:  # el mínimo de Stripe en euros (022, R2)
                raise OperacionRechazada("InvalidRequestError: Amount too small")
            importe, moneda = precio.importe_centimos, "eur"
        elif precio in self.precios:
            importe, moneda = self.precios[precio].importe_centimos, self.precios[precio].moneda
        else:
            raise OperacionRechazada("InvalidRequestError: No such price")
        sesion = self.anadir_sesion(
            f"cs_test_{next(self._numeros)}",
            importe_centimos=importe,
            moneda=moneda,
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

    # Contrato de la 016 --------------------------------------------------------------------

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
        self._anotar(
            "crear_sesion_suscripcion",
            precio=precio,
            cliente=cliente,
            referencia=referencia,
            metadatos=metadatos,
            url_exito=url_exito,
            url_cancelacion=url_cancelacion,
            clave_idempotencia=clave_idempotencia,
            primer_cargo_en=primer_cargo_en,
            aviso=aviso,
        )
        if clave_idempotencia in self._por_clave:
            return self.sesiones[self._por_clave[clave_idempotencia]]
        if precio not in self.precios:
            raise OperacionRechazada("InvalidRequestError: No such price")
        ancla = None
        if primer_cargo_en is not None:
            ancla = datetime.fromtimestamp(math.ceil(primer_cargo_en.timestamp()), UTC)
        sesion = self.anadir_sesion(
            f"cs_test_{next(self._numeros)}",
            importe_centimos=0 if ancla else self.precios[precio].importe_centimos,
            cliente=cliente,
            referencia=referencia,
            metadatos=dict(metadatos),
            modo=MODO_SUSCRIPCION,
        )
        self._anclas[sesion.id] = (precio, ancla)
        self._por_clave[clave_idempotencia] = sesion.id
        return sesion

    def _suscripcion(self, suscripcion_id: str) -> SuscripcionPasarela:
        if suscripcion_id not in self.suscripciones:
            raise ObjetoInexistente("InvalidRequestError: No such subscription")
        return replace(self.suscripciones[suscripcion_id], consultada_en=datetime.now(UTC))

    def obtener_suscripcion(self, suscripcion_id: str) -> SuscripcionPasarela:
        self._anotar("obtener_suscripcion", suscripcion_id=suscripcion_id)
        return self._suscripcion(suscripcion_id)

    def listar_suscripciones(self, cliente: str) -> list[SuscripcionPasarela]:
        self._anotar("listar_suscripciones", cliente=cliente)
        suyas = [i for i, s in self.suscripciones.items() if s.cliente == cliente]
        return [self._suscripcion(i) for i in reversed(suyas)]

    def cambiar_cancelacion(self, suscripcion_id: str, *, cancelar: bool) -> SuscripcionPasarela:
        self._anotar("cambiar_cancelacion", suscripcion_id=suscripcion_id, cancelar=cancelar)
        if self._suscripcion(suscripcion_id).cancelada:
            raise ObjetoInexistente("InvalidRequestError: No such subscription")
        self.cambiar_suscripcion(suscripcion_id, cancelar_al_final=cancelar)
        return self._suscripcion(suscripcion_id)

    def cancelar_suscripcion(self, suscripcion_id: str) -> SuscripcionPasarela:
        self._anotar("cancelar_suscripcion", suscripcion_id=suscripcion_id)
        self._suscripcion(suscripcion_id)
        self.cambiar_suscripcion(
            suscripcion_id, estado="canceled", motivo_cancelacion="cancellation_requested"
        )
        return self._suscripcion(suscripcion_id)

    def obtener_factura(self, factura_id: str) -> FacturaPasarela:
        self._anotar("obtener_factura", factura_id=factura_id)
        if factura_id not in self.facturas:
            raise ObjetoInexistente("InvalidRequestError: No such invoice")
        return self.facturas[factura_id]

    def listar_facturas(
        self, suscripcion_id: str, *, estado: str | None = None
    ) -> list[FacturaPasarela]:
        self._anotar("listar_facturas", suscripcion_id=suscripcion_id, estado=estado)
        return [
            f
            for f in self.facturas.values()
            if f.suscripcion == suscripcion_id and estado in (None, f.estado)
        ]

    def anular_factura(self, factura_id: str) -> None:
        self._anotar("anular_factura", factura_id=factura_id)
        if self.facturas[factura_id].estado == "open":
            self.facturas[factura_id] = replace(self.facturas[factura_id], estado="void")

    def obtener_cobro(self, payment_intent: str) -> CobroPasarela:
        self._anotar("obtener_cobro", payment_intent=payment_intent)
        if payment_intent not in self.cobros:
            raise ObjetoInexistente("InvalidRequestError: No such payment_intent")
        return replace(self.cobros[payment_intent], consultado_en=datetime.now(UTC))

    def cobros_con_cambios(self, desde: datetime) -> list[str]:
        self._anotar("cobros_con_cambios", desde=desde)
        return [i for i, c in self.cobros.items() if c.reembolsado_centimos or c.disputa]

    def abrir_portal(self, *, cliente: str, url_vuelta: str) -> PortalPasarela:
        self._anotar("abrir_portal", cliente=cliente, url_vuelta=url_vuelta)
        url = f"https://billing.stripe.com/p/session/test_{next(self._numeros)}"
        return PortalPasarela(url, self.portal_no_admitido)

    def verificar_aviso(self, cuerpo: bytes, firma: str | None) -> AvisoPasarela:
        self._anotar("verificar_aviso")
        return self._real.verificar_aviso(cuerpo, firma)
