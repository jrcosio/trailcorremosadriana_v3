"""La implementación de Stripe, sin red (feature 015, research R1, R2 y R21; FR-014, FR-052–FR-054).

La firma de los avisos se comprueba con el SDK real. Los errores del SDK se construyen a mano y
se lanzan desde un cliente sustituido, para ver cómo se traducen y qué mensaje queda.
"""

import importlib.util
import json
import re
import time
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
import stripe
from pydantic import SecretStr

from app.core.config import Settings
from app.pagos import obtener_pasarela, pasarela_de
from app.pagos import stripe as modulo
from app.pagos.pasarela import (
    FirmaInvalida,
    OperacionRechazada,
    PasarelaCaida,
    PasarelaNoDisponible,
    PrecioInexistente,
    SesionNoCaducable,
    SesionPago,
    resumir_error,
)
from app.pagos.stripe import PasarelaStripe, sesion_de
from tests.conftest import (
    CLAVE_PRUEBAS,
    RAIZ,
    SECRETO_AVISOS_PRUEBAS,
    aviso_sesion,
    firmar_aviso,
)


def ajustes(**kw) -> Settings:
    kw.setdefault("stripe_secret_key", SecretStr(CLAVE_PRUEBAS))
    kw.setdefault("stripe_webhook_secret", SecretStr(SECRETO_AVISOS_PRUEBAS))
    return Settings(**kw)


def sesion_ejemplo(**kw) -> SesionPago:
    datos = {
        "id": "cs_test_ejemplo",
        "url": None,
        "estado": "complete",
        "estado_cobro": "paid",
        "importe_centimos": 2000,
        "moneda": "eur",
        "cliente": "cus_test_1",
        "referencia": "7",
        "metadatos": {"pago_id": "7", "cuenta_id": "3", "finalidad": "cuota_alta", "plan": "base"},
        "payment_intent": "pi_test_1",
        "expira_en": datetime(2027, 1, 1, tzinfo=UTC),
    }
    datos.update(kw)
    return SesionPago(**datos)


# ── Avisos firmados ────────────────────────────────────────────────────────────────────────


def test_aviso_bien_firmado_se_traduce():
    cuerpo = aviso_sesion("checkout.session.completed", sesion_ejemplo(), id="evt_test_1")
    aviso = PasarelaStripe(ajustes()).verificar_aviso(cuerpo, firmar_aviso(cuerpo))
    assert aviso.id == "evt_test_1"
    assert aviso.tipo == "checkout.session.completed"
    assert aviso.modo_real is False
    assert aviso.objeto_id == "cs_test_ejemplo"
    s = aviso.sesion
    assert s is not None
    assert (s.estado, s.estado_cobro, s.importe_centimos, s.moneda) == (
        "complete",
        "paid",
        2000,
        "eur",
    )
    assert s.metadatos == {
        "pago_id": "7",
        "cuenta_id": "3",
        "finalidad": "cuota_alta",
        "plan": "base",
    }
    assert (s.cliente, s.referencia, s.payment_intent) == ("cus_test_1", "7", "pi_test_1")
    assert s.expira_en == datetime(2027, 1, 1, tzinfo=UTC)
    assert s.url_recibo is None


def test_aviso_de_otro_tipo_no_trae_sesion():
    cuerpo = json.dumps(
        {
            "id": "evt_test_2",
            "object": "event",
            "type": "customer.created",
            "livemode": True,
            "data": {"object": {"id": "cus_1", "object": "customer"}},
        }
    ).encode()
    aviso = PasarelaStripe(ajustes()).verificar_aviso(cuerpo, firmar_aviso(cuerpo))
    assert (aviso.tipo, aviso.modo_real, aviso.objeto_id, aviso.sesion) == (
        "customer.created",
        True,
        "cus_1",
        None,
    )


@pytest.mark.parametrize(
    "caso",
    [
        "sin_firma",
        "firma_vacia",
        "otra_firma",
        "cuerpo_alterado",
        "otro_secreto",
        "antigua",
        "basura",
    ],
)
def test_aviso_mal_firmado_se_rechaza(caso):
    cuerpo = aviso_sesion("checkout.session.completed", sesion_ejemplo())
    firma = {
        "sin_firma": None,
        "firma_vacia": "",
        "otra_firma": f"t={int(time.time())},v1={'0' * 64}",
        "cuerpo_alterado": firmar_aviso(cuerpo),
        "otro_secreto": firmar_aviso(cuerpo, secreto="whsec_otro_secreto"),
        "antigua": firmar_aviso(cuerpo, t=int(time.time()) - 301),
        "basura": "esto no es una firma",
    }[caso]
    if caso == "cuerpo_alterado":
        cuerpo = cuerpo.replace(b'"amount_total": 2000', b'"amount_total": 1')
    with pytest.raises(FirmaInvalida):
        PasarelaStripe(ajustes()).verificar_aviso(cuerpo, firma)


def test_aviso_dentro_de_la_tolerancia_se_acepta():
    cuerpo = aviso_sesion("checkout.session.expired", sesion_ejemplo(estado="expired"))
    firma = firmar_aviso(cuerpo, t=int(time.time()) - 290)
    assert (
        PasarelaStripe(ajustes()).verificar_aviso(cuerpo, firma).tipo == "checkout.session.expired"
    )


@pytest.mark.parametrize("cuerpo", [b"no es json", b'{"object": "event"}', b"[]"])
def test_aviso_firmado_pero_no_valido_se_rechaza(cuerpo):
    with pytest.raises(FirmaInvalida):
        PasarelaStripe(ajustes()).verificar_aviso(cuerpo, firmar_aviso(cuerpo))


# ── Traducción de errores ──────────────────────────────────────────────────────────────────


def pasarela_que_falla(error: Exception) -> PasarelaStripe:
    """Una pasarela real cuyo cliente lanza `error` en cualquier llamada."""

    def lanzar(*_a, **_k):
        raise error

    pasarela = PasarelaStripe(ajustes())
    pasarela._cliente = SimpleNamespace(
        v1=SimpleNamespace(
            checkout=SimpleNamespace(
                sessions=SimpleNamespace(create=lanzar, retrieve=lanzar, expire=lanzar)
            ),
            customers=SimpleNamespace(create=lanzar),
            prices=SimpleNamespace(retrieve=lanzar),
        )
    )
    return pasarela


def llamar(pasarela: PasarelaStripe, metodo: str):
    llamadas = {
        "crear_cliente": lambda: pasarela.crear_cliente(clave_idempotencia="k", metadatos={}),
        "crear_sesion": lambda: pasarela.crear_sesion(
            precio="price_1",
            cliente="cus_1",
            referencia="1",
            metadatos={},
            url_exito="https://x.example/ok",
            url_cancelacion="https://x.example/no",
            clave_idempotencia="pago-1",
        ),
        "obtener_sesion": lambda: pasarela.obtener_sesion("cs_1", con_recibo=True),
        "caducar_sesion": lambda: pasarela.caducar_sesion("cs_1"),
        "obtener_precio": lambda: pasarela.obtener_precio("price_1"),
    }
    return llamadas[metodo]()


CLAVE_EN_MENSAJE = f"Invalid API Key provided: {CLAVE_PRUEBAS}"

CASOS = [
    (stripe.APIConnectionError("Network error"), "crear_sesion", PasarelaCaida),
    (stripe.RateLimitError("Too many requests", http_status=429), "crear_sesion", PasarelaCaida),
    (stripe.APIError("Server error", http_status=500), "obtener_sesion", PasarelaCaida),
    (
        stripe.IdempotencyError("Request in progress", http_status=409),
        "crear_sesion",
        PasarelaCaida,
    ),
    (stripe.StripeError("Bad gateway", http_status=502), "crear_cliente", PasarelaCaida),
    (
        stripe.AuthenticationError(CLAVE_EN_MENSAJE, http_status=401),
        "crear_sesion",
        OperacionRechazada,
    ),
    (stripe.PermissionError("Sin permiso", http_status=403), "obtener_precio", OperacionRechazada),
    (
        stripe.InvalidRequestError(
            "No such price: 'price_1'", "price", code="resource_missing", http_status=404
        ),
        "obtener_precio",
        PrecioInexistente,
    ),
    (
        stripe.InvalidRequestError("Price is archived", "line_items", http_status=400),
        "crear_sesion",
        OperacionRechazada,
    ),
    (
        stripe.InvalidRequestError("Only open sessions can be expired", None, http_status=400),
        "caducar_sesion",
        SesionNoCaducable,
    ),
    (
        stripe.InvalidRequestError(
            "No such checkout session", "session", code="resource_missing", http_status=404
        ),
        "caducar_sesion",
        OperacionRechazada,
    ),
]


@pytest.mark.parametrize(("error", "metodo", "esperado"), CASOS)
def test_errores_del_sdk_se_traducen(error, metodo, esperado):
    with pytest.raises(esperado) as info:
        llamar(pasarela_que_falla(error), metodo)
    assert type(info.value) is esperado
    # Sin el error original encadenado: lleva la respuesta y las cabeceras (FR-053).
    assert info.value.__cause__ is None and info.value.__suppress_context__
    mensaje = str(info.value)
    assert mensaje.startswith(type(error).__name__)
    assert CLAVE_PRUEBAS not in mensaje and SECRETO_AVISOS_PRUEBAS not in mensaje
    assert not re.search(r"\b(sk|rk|whsec)_", mensaje)
    assert len(mensaje) <= 300


def test_mensaje_sin_cabeceras_ni_cuerpo_y_recortado():
    error = stripe.APIError(
        "x" * 1000 + f" {CLAVE_PRUEBAS}",
        http_body='{"error": {"message": "cuerpo"}}',
        http_status=500,
        json_body={"error": {"message": "cuerpo"}},
        headers={"Authorization": f"Bearer {CLAVE_PRUEBAS}", "Request-Id": "req_1"},
    )
    with pytest.raises(PasarelaCaida) as info:
        llamar(pasarela_que_falla(error), "crear_sesion")
    mensaje = str(info.value)
    assert len(mensaje) == 300
    assert "Bearer" not in mensaje and "cuerpo" not in mensaje and CLAVE_PRUEBAS not in mensaje


def test_resumir_error_oculta_claves_enmascaradas_y_secretos_dados():
    exc = RuntimeError(
        "Clave sk_live_****abcd, restringida rk_test_x, aviso whsec_abc y secreto-propio"
    )
    texto = resumir_error(exc, ocultar=["secreto-propio"])
    assert texto.startswith("RuntimeError: ")
    for fragmento in ("sk_live", "rk_test", "whsec_", "secreto-propio"):
        assert fragmento not in texto
    assert resumir_error(ValueError()) == "ValueError"


# ── Cliente y conversión ───────────────────────────────────────────────────────────────────


def test_cliente_con_version_tiempo_y_reintentos_fijados(monkeypatch):
    recibido = {}

    def cliente_falso(clave, **kw):
        recibido.update(clave=clave, **kw)
        return SimpleNamespace()

    def http_falso(**kw):
        recibido["http"] = kw
        return "http"

    monkeypatch.setattr(modulo.stripe, "StripeClient", cliente_falso)
    monkeypatch.setattr(modulo.stripe, "RequestsClient", http_falso)
    pasarela = PasarelaStripe(ajustes())
    assert recibido == {
        "clave": CLAVE_PRUEBAS,
        "stripe_version": "2026-12-16.endive",
        "http_client": "http",
        "max_network_retries": 2,
        "http": {"timeout": 10},
    }
    # Nunca la API global ni la clave en la representación.
    assert stripe.api_key is None
    assert CLAVE_PRUEBAS not in repr(pasarela)


def test_parametros_de_la_sesion_de_checkout():
    """Pago único con tarjeta (P25), en español, metadatos repetidos y clave de idempotencia."""
    llamadas = []

    def crear(params=None, options=None):
        llamadas.append((params, options))
        return stripe.checkout.Session.construct_from(
            {
                "id": "cs_test_9",
                "url": "https://checkout.stripe.com/c/pay/cs_test_9",
                "status": "open",
            },
            "k",
        )

    pasarela = PasarelaStripe(ajustes())
    pasarela._cliente = SimpleNamespace(
        v1=SimpleNamespace(checkout=SimpleNamespace(sessions=SimpleNamespace(create=crear)))
    )
    metadatos = {"pago_id": "9", "cuenta_id": "4", "finalidad": "cuota_alta", "plan": "base"}
    sesion = pasarela.crear_sesion(
        precio="price_9",
        cliente="cus_9",
        referencia="9",
        metadatos=metadatos,
        url_exito="https://web.example/area-penasagra/pagos/resultado?pago=9",
        url_cancelacion="https://web.example/area-penasagra/pagos/resultado?pago=9&cancelado=1",
        clave_idempotencia="pago-abc",
    )
    assert (sesion.id, sesion.url, sesion.estado) == (
        "cs_test_9",
        "https://checkout.stripe.com/c/pay/cs_test_9",
        "open",
    )
    [(params, options)] = llamadas
    assert options == {"idempotency_key": "pago-abc"}
    assert params == {
        "mode": "payment",
        "allowed_payment_method_types": ["card"],
        "locale": "es",
        "line_items": [{"price": "price_9", "quantity": 1}],
        "customer": "cus_9",
        "client_reference_id": "9",
        "metadata": metadatos,
        "payment_intent_data": {"metadata": metadatos},
        "success_url": "https://web.example/area-penasagra/pagos/resultado?pago=9",
        "cancel_url": "https://web.example/area-penasagra/pagos/resultado?pago=9&cancelado=1",
    }


def test_del_cobro_solo_se_toma_la_pagina_de_recibo():
    datos = {
        "id": "cs_test_3",
        "status": "complete",
        "payment_status": "paid",
        "customer": {"id": "cus_3", "email": "ana@example.test"},
        "payment_intent": {
            "id": "pi_3",
            "latest_charge": {
                "id": "ch_3",
                "receipt_url": "https://pay.stripe.com/receipts/3",
                "payment_method_details": {
                    "card": {"brand": "visa", "last4": "4242", "exp_month": 12}
                },
            },
        },
        "url": "http://inseguro.example",
    }
    sesion = sesion_de(datos)
    assert (sesion.cliente, sesion.payment_intent) == ("cus_3", "pi_3")
    assert sesion.url_recibo == "https://pay.stripe.com/receipts/3"
    assert sesion.url is None
    texto = repr(sesion)
    for dato in ("visa", "4242", "exp_month", "ana@example.test"):
        assert dato not in texto
    sin_https = sesion_de(
        {**datos, "payment_intent": {"id": "pi_3", "latest_charge": {"receipt_url": "http://x"}}}
    )
    assert sin_https.url_recibo is None


# ── Disponibilidad y aislamiento del doble (FR-052) ────────────────────────────────────────


@pytest.mark.parametrize(
    "kw",
    [
        {"stripe_secret_key": SecretStr(""), "stripe_webhook_secret": SecretStr("")},
        {"stripe_secret_key": SecretStr(CLAVE_PRUEBAS), "stripe_webhook_secret": SecretStr("")},
        {
            "stripe_secret_key": SecretStr(""),
            "stripe_webhook_secret": SecretStr(SECRETO_AVISOS_PRUEBAS),
        },
    ],
)
def test_sin_configuracion_no_hay_pasarela(kw):
    with pytest.raises(PasarelaNoDisponible):
        pasarela_de(Settings(**kw))
    with pytest.raises(PasarelaNoDisponible):
        PasarelaStripe(Settings(**kw))
    peticion = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=Settings(**kw))))
    assert obtener_pasarela(peticion) is None


def test_con_configuracion_la_pasarela_es_la_real():
    assert isinstance(pasarela_de(ajustes()), PasarelaStripe)
    peticion = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=ajustes())))
    assert isinstance(obtener_pasarela(peticion), PasarelaStripe)


def test_el_doble_no_esta_en_la_aplicacion():
    assert importlib.util.find_spec("app.pagos.simulada") is None
    for archivo in (RAIZ / "app").rglob("*.py"):
        texto = archivo.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(from|import)\s+tests\b", texto, re.M), archivo
        assert not re.search(r"^\s*(from|import)\s+\S*pasarela_simulada", texto, re.M), archivo
        # El SDK solo se importa en la implementación real.
        if archivo.name != "stripe.py" or archivo.parent.name != "pagos":
            assert not re.search(r"^\s*(import stripe|from stripe\b)", texto, re.M), archivo


def test_la_imagen_de_produccion_no_lleva_las_pruebas():
    dockerfile = (RAIZ / "Dockerfile").read_text(encoding="utf-8")
    runtime = dockerfile.split("AS runtime", 1)[1]
    copias = re.findall(r"^COPY\s+(\S+)", runtime, re.M)
    assert copias == ["alembic.ini", "alembic", "app", "seed"]
