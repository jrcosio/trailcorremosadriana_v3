"""Feature 016 · La pasarela con el SDK real y un transporte HTTP falso (T011, research R23).

Se comprueban los parámetros exactos que salen hacia Stripe y la traducción de objetos con la
forma vista en el entorno de pruebas con la API `2026-12-16.endive`.
"""

import json
from datetime import UTC, datetime
from urllib.parse import parse_qsl, urlsplit

import pytest
import stripe

from app.pagos import stripe as modulo
from app.pagos.pasarela import ObjetoInexistente, OperacionRechazada, PasarelaCaida
from app.pagos.stripe import PasarelaStripe
from tests.conftest import CLAVE_PRUEBAS, firmar_aviso
from tests.test_pagos_pasarela import ajustes

INICIO, FIN = 1_798_000_000, 1_829_536_000


class Transporte(stripe.HTTPClient):
    """Anota cada petición y devuelve las respuestas preparadas, en orden."""

    name = "falso"

    def __init__(self):
        super().__init__()
        self.peticiones: list[tuple[str, str, dict, dict]] = []
        self.respuestas: list[tuple[int, dict]] = []

    def responder(self, cuerpo: dict, estado: int = 200):
        self.respuestas.append((estado, cuerpo))
        return self

    def request(self, method, url, headers, post_data=None):
        partes = urlsplit(url)
        datos = dict(parse_qsl(post_data or partes.query, keep_blank_values=True))
        self.peticiones.append((method, partes.path, datos, dict(headers)))
        estado, cuerpo = self.respuestas.pop(0)
        return json.dumps(cuerpo), estado, {"request-id": "req_prueba"}

    def close(self):
        pass


@pytest.fixture
def red(monkeypatch):
    transporte = Transporte()
    monkeypatch.setattr(modulo.stripe, "RequestsClient", lambda **_: transporte)
    monkeypatch.setattr(modulo, "REINTENTOS", 0)
    return transporte


def _suscripcion(**kw) -> dict:
    return {
        "id": "sub_1",
        "object": "subscription",
        "status": "active",
        "customer": "cus_1",
        "cancel_at": None,
        "cancel_at_period_end": False,
        "cancellation_details": {"comment": None, "feedback": None, "reason": None},
        "latest_invoice": "in_1",
        "livemode": False,
        "metadata": {"suscripcion_id": "4"},
        "items": {
            "object": "list",
            "data": [
                {
                    "id": "si_1",
                    "object": "subscription_item",
                    "current_period_start": INICIO,
                    "current_period_end": FIN,
                    "price": {"id": "price_anual", "object": "price"},
                }
            ],
        },
        **kw,
    }


def _factura(**kw) -> dict:
    return {
        "id": "in_1",
        "object": "invoice",
        "status": "paid",
        "billing_reason": "subscription_cycle",
        "customer": "cus_1",
        "currency": "eur",
        "total": 1000,
        "amount_paid": 1000,
        "attempt_count": 1,
        "next_payment_attempt": None,
        "livemode": False,
        # El periodo de la factura no es el de servicio.
        "period_start": INICIO,
        "period_end": INICIO,
        "parent": {
            "type": "subscription_details",
            "subscription_details": {"subscription": "sub_1", "metadata": {"suscripcion_id": "4"}},
        },
        "lines": {
            "object": "list",
            "data": [
                {
                    "id": "il_1",
                    "object": "line_item",
                    "quantity": 1,
                    "period": {"start": INICIO, "end": FIN},
                    "pricing": {"price_details": {"price": "price_anual", "product": "prod_1"}},
                    "parent": {
                        "type": "subscription_item_details",
                        "subscription_item_details": {"proration": False},
                    },
                }
            ],
        },
        "payments": {
            "object": "list",
            "data": [
                {
                    "object": "invoice_payment",
                    "status": "paid",
                    "is_default": True,
                    "payment": {"type": "payment_intent", "payment_intent": "pi_1"},
                }
            ],
        },
        **kw,
    }


COMUNES = {
    "precio": "price_anual",
    "cliente": "cus_1",
    "referencia": "7",
    "metadatos": {"cuenta_id": "3"},
    "url_exito": "https://web.test/bien",
    "url_cancelacion": "https://web.test/mal",
    "clave_idempotencia": "suscripcion-abc",
}
SESION = {
    "id": "cs_1",
    "object": "checkout.session",
    "mode": "subscription",
    "status": "open",
    "payment_status": "unpaid",
    "url": "https://checkout.stripe.com/c/pay/cs_1",
}


def test_sesion_de_suscripcion_con_cobro_hoy(red):
    red.responder(SESION)
    sesion = PasarelaStripe(ajustes()).crear_sesion_suscripcion(**COMUNES)
    metodo, ruta, datos, cabeceras = red.peticiones[0]
    assert (metodo, ruta) == ("post", "/v1/checkout/sessions")
    assert datos == {
        "mode": "subscription",
        "allowed_payment_method_types[0]": "card",
        "locale": "es",
        "line_items[0][price]": "price_anual",
        "line_items[0][quantity]": "1",
        "customer": "cus_1",
        "client_reference_id": "7",
        "metadata[cuenta_id]": "3",
        "subscription_data[metadata][cuenta_id]": "3",
        "success_url": "https://web.test/bien",
        "cancel_url": "https://web.test/mal",
    }
    assert cabeceras["Idempotency-Key"] == "suscripcion-abc"
    assert cabeceras["Stripe-Version"] == "2026-12-16.endive"
    assert (sesion.modo, sesion.suscripcion, sesion.factura) == ("subscription", None, None)


def test_sesion_diferida_se_ancla_al_segundo_siguiente_y_sin_prorrateo(red):
    red.responder({**SESION, "status": "complete", "subscription": "sub_1", "invoice": None})
    fin = datetime.fromtimestamp(FIN, UTC).replace(microsecond=250_000)
    sesion = PasarelaStripe(ajustes()).crear_sesion_suscripcion(
        **COMUNES, primer_cargo_en=fin, aviso="Hoy no se cobra nada."
    )
    datos = red.peticiones[0][2]
    assert datos["subscription_data[billing_cycle_anchor]"] == str(FIN + 1)
    assert datos["subscription_data[proration_behavior]"] == "none"
    assert datos["custom_text[submit][message]"] == "Hoy no se cobra nada."
    assert not any("trial" in clave for clave in datos)  # no es una prueba gratuita (R4)
    assert sesion.suscripcion == "sub_1"


def test_suscripcion_traducida(red):
    red.responder(_suscripcion(cancel_at=FIN))
    antes = datetime.now(UTC)
    s = PasarelaStripe(ajustes()).obtener_suscripcion("sub_1")
    assert red.peticiones[0][:2] == ("get", "/v1/subscriptions/sub_1")
    assert (s.estado, s.cliente, s.precio) == ("active", "cus_1", "price_anual")
    assert s.periodo_fin == datetime.fromtimestamp(FIN, UTC)
    assert s.cancelar_al_final is True  # también con una fecha fijada
    assert (s.ultima_factura, s.metadatos) == ("in_1", {"suscripcion_id": "4"})
    assert antes <= s.consultada_en <= datetime.now(UTC)


def test_detener_y_reanudar_la_renovacion(red):
    red.responder(_suscripcion(cancel_at_period_end=True)).responder(_suscripcion())
    p = PasarelaStripe(ajustes())
    assert p.cambiar_cancelacion("sub_1", cancelar=True).cancelar_al_final is True
    assert p.cambiar_cancelacion("sub_1", cancelar=False).cancelar_al_final is False
    assert [(x[0], x[1], x[2]) for x in red.peticiones] == [
        ("post", "/v1/subscriptions/sub_1", {"cancel_at_period_end": "true"}),
        ("post", "/v1/subscriptions/sub_1", {"cancel_at_period_end": "false"}),
    ]


NO_EXISTE = {"error": {"type": "invalid_request_error", "code": "resource_missing", "message": "x"}}


def test_cancelar_al_instante_y_dos_veces(red):
    red.responder(_suscripcion(status="canceled"))
    p = PasarelaStripe(ajustes())
    assert p.cancelar_suscripcion("sub_1").cancelada
    metodo, ruta, datos, _ = red.peticiones[0]
    assert (metodo, ruta) == ("delete", "/v1/subscriptions/sub_1")
    assert datos == {"prorate": "false", "invoice_now": "false"}
    # La segunda vez Stripe dice que no existe, y al consultarla está cancelada.
    red.responder(NO_EXISTE, 404).responder(_suscripcion(status="canceled"))
    assert p.cancelar_suscripcion("sub_1").cancelada
    red.responder(NO_EXISTE, 404).responder(NO_EXISTE, 404)
    with pytest.raises(ObjetoInexistente):
        p.cancelar_suscripcion("sub_otra")


def test_factura_traducida_con_el_periodo_de_su_linea(red):
    red.responder(_factura())
    f = PasarelaStripe(ajustes()).obtener_factura("in_1")
    assert red.peticiones[0][1:3] == ("/v1/invoices/in_1", {"expand[0]": "payments"})
    assert (f.estado, f.motivo, f.suscripcion) == ("paid", "subscription_cycle", "sub_1")
    assert (f.total_centimos, f.cobrado_centimos, f.moneda) == (1000, 1000, "eur")
    assert (f.payment_intent, f.metadatos) == ("pi_1", {"suscripcion_id": "4"})
    [linea] = f.lineas
    assert (linea.precio, linea.cantidad, linea.prorrateo) == ("price_anual", 1, False)
    assert linea.inicio == datetime.fromtimestamp(INICIO, UTC)
    assert linea.fin == datetime.fromtimestamp(FIN, UTC)


def test_factura_con_varios_intentos_usa_el_que_la_pago(red):
    def intento(estado, pi, principal):
        pago = {"type": "payment_intent", "payment_intent": pi}
        return {"status": estado, "is_default": principal, "payment": pago}

    varios = [intento("canceled", "pi_viejo", True), intento("paid", "pi_bueno", False)]
    red.responder(_factura(payments={"data": varios})).responder(_factura(payments={"data": []}))
    p = PasarelaStripe(ajustes())
    assert p.obtener_factura("in_1").payment_intent == "pi_bueno"
    assert p.obtener_factura("in_1").payment_intent is None


def test_facturas_de_la_mas_antigua_a_la_mas_reciente(red):
    red.responder({"object": "list", "data": [_factura(id="in_2"), _factura(id="in_1")]})
    facturas = PasarelaStripe(ajustes()).listar_facturas("sub_1", estado="open")
    assert [f.id for f in facturas] == ["in_1", "in_2"]
    datos = red.peticiones[0][2]
    assert (datos["subscription"], datos["status"]) == ("sub_1", "open")
    assert datos["expand[0]"] == "data.payments"


def test_anular_una_factura_que_ya_no_esta_abierta_no_falla(red):
    rechazo = {"error": {"type": "invalid_request_error", "message": "You can only void…"}}
    p = PasarelaStripe(ajustes())
    red.responder(_factura(status="void"))
    p.anular_factura("in_1")
    assert red.peticiones[0][:2] == ("post", "/v1/invoices/in_1/void")
    red.responder(rechazo, 400).responder(_factura(status="paid"))
    p.anular_factura("in_1")
    red.responder(rechazo, 400).responder(_factura(status="open"))
    with pytest.raises(OperacionRechazada):
        p.anular_factura("in_1")


def _intento(**cobro) -> dict:
    return {
        "id": "pi_1",
        "object": "payment_intent",
        "customer": "cus_1",
        "livemode": False,
        "latest_charge": {
            "id": "ch_1",
            "object": "charge",
            "amount_captured": 1000,
            "amount_refunded": 400,
            "disputed": False,
            "receipt_url": "https://pay.stripe.com/receipts/1",
            "payment_method_details": {"card": {"brand": "visa", "last4": "4242"}},
            **cobro,
        },
    }


def test_cobro_con_lo_reembolsado_y_sin_datos_de_tarjeta(red):
    red.responder(_intento())
    cobro = PasarelaStripe(ajustes()).obtener_cobro("pi_1")
    assert (cobro.cobrado_centimos, cobro.reembolsado_centimos, cobro.disputa) == (1000, 400, None)
    assert cobro.url_recibo == "https://pay.stripe.com/receipts/1"
    assert "4242" not in repr(cobro) and "visa" not in repr(cobro)
    assert len(red.peticiones) == 1  # sin disputa, no se pregunta por ella


def test_cobro_con_varias_disputas_manda_la_abierta(red):
    disputas = [
        {"object": "dispute", "id": "dp_2", "status": "won", "amount": 600, "created": 20},
        {"object": "dispute", "id": "dp_1", "status": "needs_response", "amount": 9, "created": 10},
    ]
    red.responder(_intento(disputed=True)).responder({"object": "list", "data": disputas})
    cobro = PasarelaStripe(ajustes()).obtener_cobro("pi_1")
    assert (cobro.disputa, cobro.disputado_centimos) == ("needs_response", 9)
    assert red.peticiones[1][1:3] == ("/v1/disputes", {"payment_intent": "pi_1"})


def test_cobros_con_cambios_sin_repetir_y_de_todas_las_paginas(red):
    def lista(url, intentos, mas=False):
        datos = [{"id": f"o_{i}", "object": "refund", "payment_intent": i} for i in intentos]
        return {"object": "list", "url": url, "has_more": mas, "data": datos}

    red.responder(lista("/v1/refunds", ["pi_1", "pi_2"], mas=True))
    red.responder(lista("/v1/refunds", ["pi_1", None]))
    red.responder(lista("/v1/disputes", ["pi_3", "pi_2"]))
    desde = datetime.fromtimestamp(INICIO, UTC)
    assert PasarelaStripe(ajustes()).cobros_con_cambios(desde) == ["pi_1", "pi_2", "pi_3"]
    assert [p[1] for p in red.peticiones] == ["/v1/refunds", "/v1/refunds", "/v1/disputes"]
    assert red.peticiones[0][2]["created[gte]"] == str(INICIO)


@pytest.mark.parametrize(
    ("opciones", "problemas"),
    [
        ({"subscription_cancel": {"enabled": True, "mode": "at_period_end"}}, 0),
        ({"subscription_cancel": {"enabled": False, "mode": "immediately"}}, 0),
        ({"subscription_cancel": {"enabled": True, "mode": "immediately"}}, 1),
        ({"subscription_update": {"enabled": True}, "subscription_pause": {"enabled": True}}, 2),
        (None, 1),
    ],
)
def test_portal_y_sus_opciones_no_admitidas(red, opciones, problemas):
    configuracion = {"object": "billing_portal.configuration", "features": opciones}
    red.responder(
        {
            "id": "bps_1",
            "object": "billing_portal.session",
            "url": "https://billing.stripe.com/p/session/x",
            "configuration": configuracion if opciones is not None else "bpc_1",
        }
    )
    portal = PasarelaStripe(ajustes()).abrir_portal(cliente="cus_1", url_vuelta="https://web.test/")
    assert portal.url == "https://billing.stripe.com/p/session/x"
    assert len(portal.no_admitido) == problemas
    assert red.peticiones[0][2] == {
        "customer": "cus_1",
        "return_url": "https://web.test/",
        "locale": "es",
        "expand[0]": "configuration",
    }


def test_precio_recurrente(red):
    red.responder(
        {
            "id": "price_anual",
            "object": "price",
            "active": True,
            "type": "recurring",
            "currency": "eur",
            "unit_amount": 1000,
            "livemode": False,
            "recurring": {"interval": "year", "interval_count": 1},
        }
    )
    precio = PasarelaStripe(ajustes()).obtener_precio("price_anual")
    assert (precio.tipo, precio.intervalo, precio.cada) == ("recurring", "year", 1)


@pytest.mark.parametrize(
    ("estado", "cuerpo", "esperado"),
    [
        (404, NO_EXISTE, ObjetoInexistente),
        (403, {"error": {"type": "invalid_request_error", "message": "x"}}, OperacionRechazada),
        (500, {"error": {"type": "api_error", "message": f"fallo {CLAVE_PRUEBAS}"}}, PasarelaCaida),
    ],
)
def test_errores_traducidos_sin_la_clave(red, estado, cuerpo, esperado):
    red.responder(cuerpo, estado)
    with pytest.raises(esperado) as error:
        PasarelaStripe(ajustes()).obtener_suscripcion("sub_1")
    assert CLAVE_PRUEBAS not in str(error.value)


@pytest.mark.parametrize(
    ("tipo", "objeto", "intento"),
    [
        ("invoice.paid", _factura(), None),
        ("customer.subscription.updated", _suscripcion(), None),
        ("charge.refunded", {"id": "ch_1", "object": "charge", "payment_intent": "pi_1"}, "pi_1"),
        ("refund.failed", {"id": "re_1", "object": "refund", "payment_intent": "pi_1"}, "pi_1"),
        (
            "charge.dispute.closed",
            {"id": "dp_1", "object": "dispute", "payment_intent": {"id": "pi_1"}},
            "pi_1",
        ),
    ],
)
def test_del_aviso_solo_se_toman_identificadores(red, tipo, objeto, intento):
    evento = {
        "id": "evt_1",
        "object": "event",
        "type": tipo,
        "livemode": False,
        "data": {"object": objeto},
    }
    cuerpo = json.dumps(evento).encode()
    aviso = PasarelaStripe(ajustes()).verificar_aviso(cuerpo, firmar_aviso(cuerpo))
    assert (aviso.tipo, aviso.objeto_id, aviso.payment_intent) == (tipo, objeto["id"], intento)
    assert aviso.sesion is None


@pytest.mark.parametrize("cancelar", ["al_final", "ya"])
def test_una_escritura_es_posterior_a_lo_que_se_leyo_mientras(red, monkeypatch, cancelar):
    """Lo leído antes de que Stripe la aplique no puede parecer más reciente (R5)."""
    leidas = []
    responder = red.request

    def con_una_lectura_a_medias(*a, **kw):
        leidas.append(datetime.now(UTC))
        return responder(*a, **kw)

    monkeypatch.setattr(red, "request", con_una_lectura_a_medias)
    red.responder(_suscripcion(cancel_at_period_end=True))
    p = PasarelaStripe(ajustes())
    if cancelar == "ya":
        estado = p.cancelar_suscripcion("sub_1")
    else:
        estado = p.cambiar_cancelacion("sub_1", cancelar=True)
    assert estado.consultada_en >= leidas[0]
