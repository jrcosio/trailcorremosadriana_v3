"""Feature 015 · Privacidad de los pagos (T092; SC-011, FR-053, FR-054, FR-056, FR-061).

El recorrido usa la pasarela **real** (`PasarelaStripe` con el SDK oficial) y sustituye solo el
cliente HTTP por uno falso que responde como Stripe sin salir del equipo. Así se registra todo lo
que el SDK escribe en el registrador `stripe` a nivel DEBUG (peticiones, cuerpos y respuestas),
además de los registros de la aplicación, y se comprueba que no aparecen la clave ni el secreto
de los avisos. Lo que viaja a «Stripe» no lleva el correo ni el nombre de la persona, la
auditoría de los pagos no guarda correos, secretos ni datos de tarjeta, y `/api/content` no dice
nada de pagos.
"""

import json
import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, urlsplit

import pytest
import stripe

from app.pagos import obtener_pasarela
from app.pagos import stripe as modulo
from app.pagos.pasarela import SesionPago
from app.pagos.stripe import PasarelaStripe
from tests.conftest import (
    CORREO_CUENTA,
    aviso_sesion,
    cliente_pagos,
    consultar,
    crear_admin,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
    plan_con_precio,
)
from tests.pasarela_simulada import CLAVE_PRUEBAS, SECRETO_AVISOS_PRUEBAS
from tests.test_pagos_webhook import enviar

NOMBRE = "Ana"
APELLIDOS = "Prueba Peñasagra"
CLIENTE = "cus_test_privacidad"
PRECIO = "price_pruebasbase"
# Datos de tarjeta que Stripe sí devuelve al expandir el cobro: no deben salir de la pasarela.
TARJETA = {"brand": "visa", "last4": "4242", "exp_month": 12, "exp_year": 2034}


class StripeFalso(stripe.HTTPClient):
    """Cliente HTTP del SDK que responde como la API de Stripe, sin red.

    Guarda cada petición (método, ruta y cuerpo) y el estado de las sesiones de Checkout.
    `rechazar` hace que la siguiente petición responda 401 con la clave en el mensaje, como
    Stripe cuando la clave no vale.
    """

    name = "falso"

    def __init__(self) -> None:
        super().__init__()
        self.peticiones: list[tuple[str, str, str]] = []
        self.sesiones: dict[str, dict] = {}
        self.rechazar = 0

    def request(self, method, url, headers, post_data=None, *, _usage=None):
        ruta = urlsplit(url).path
        cuerpo = post_data.decode() if isinstance(post_data, bytes) else (post_data or "")
        self.peticiones.append((method.upper(), ruta, cuerpo))
        estado, respuesta = self._responder(method.upper(), ruta, dict(parse_qsl(cuerpo)))
        return json.dumps(respuesta), estado, {"request-id": "req_test_privacidad"}

    def close(self) -> None:
        pass

    def _responder(self, metodo: str, ruta: str, datos: dict[str, str]) -> tuple[int, dict]:
        if self.rechazar:
            self.rechazar -= 1
            mensaje = f"Invalid API Key provided: {CLAVE_PRUEBAS}"
            return 401, {"error": {"message": mensaje, "type": "invalid_request_error"}}
        if (metodo, ruta) == ("POST", "/v1/customers"):
            return 200, {"id": CLIENTE, "object": "customer", "livemode": False}
        if (metodo, ruta) == ("POST", "/v1/checkout/sessions"):
            sesion_id = f"cs_test_privacidad_{len(self.sesiones) + 1}"
            metadatos = {
                c[len("metadata[") : -1]: v for c, v in datos.items() if c.startswith("metadata[")
            }
            self.sesiones[sesion_id] = {
                "id": sesion_id,
                "object": "checkout.session",
                "url": f"https://checkout.stripe.com/c/pay/{sesion_id}",
                "status": "open",
                "payment_status": "unpaid",
                "amount_total": 2000,
                "currency": "eur",
                "customer": datos.get("customer"),
                "client_reference_id": datos.get("client_reference_id"),
                "metadata": metadatos,
                "livemode": False,
                "payment_intent": None,
                "expires_at": int((datetime.now(UTC) + timedelta(hours=23)).timestamp()),
            }
            return 200, self.sesiones[sesion_id]
        if ruta.startswith("/v1/checkout/sessions/"):
            partes = ruta.split("/")
            sesion = self.sesiones[partes[4]]
            if metodo == "POST" and partes[-1] == "expire":
                sesion.update(status="expired", url=None)
            return 200, sesion
        if (metodo, ruta) == ("GET", f"/v1/prices/{PRECIO}"):
            return 200, {
                "id": PRECIO,
                "object": "price",
                "active": True,
                "type": "one_time",
                "currency": "eur",
                "unit_amount": 2000,
                "livemode": False,
            }
        return 404, {"error": {"message": "No such object", "type": "invalid_request_error"}}

    def completar(self, sesion_id: str) -> SesionPago:
        """Simula el pago en la página de Stripe; la sesión expandida trae el cobro con tarjeta."""
        sesion = self.sesiones[sesion_id]
        intento = f"pi_test_{sesion_id[-1]}"
        sesion.update(
            status="complete",
            payment_status="paid",
            url=None,
            payment_intent={
                "id": intento,
                "object": "payment_intent",
                "latest_charge": {
                    "id": f"ch_test_{sesion_id[-1]}",
                    "object": "charge",
                    "receipt_url": f"https://pay.stripe.com/receipts/{sesion_id}",
                    "billing_details": {"email": CORREO_CUENTA, "name": f"{NOMBRE} {APELLIDOS}"},
                    "payment_method_details": {"type": "card", "card": TARJETA},
                },
            },
        )
        return SesionPago(
            id=sesion_id,
            url=None,
            estado="complete",
            estado_cobro="paid",
            importe_centimos=2000,
            moneda="eur",
            cliente=CLIENTE,
            referencia=sesion["client_reference_id"],
            metadatos=dict(sesion["metadata"]),
            payment_intent=intento,
            expira_en=None,
        )


@pytest.fixture
def stripe_falso(monkeypatch) -> StripeFalso:
    falso = StripeFalso()
    # La pasarela construye su `RequestsClient`; aquí recibe el falso.
    monkeypatch.setattr(modulo.stripe, "RequestsClient", lambda **_kw: falso)
    return falso


@pytest.fixture
def base(base_migrada: str) -> str:
    crear_admin(base_migrada)
    plan_con_precio(base_migrada, "base", 2000, price=PRECIO)
    return base_migrada


def cliente_real(base: str, ip: str):
    """Cliente con los pagos activos y la pasarela real (con el HTTP falso)."""
    c = cliente_pagos(base, None, ip=ip)  # type: ignore[arg-type]
    pasarela = PasarelaStripe(c.app.state.settings)
    c.app.dependency_overrides[obtener_pasarela] = lambda: pasarela
    return c


def iniciar(c):
    return escribir_cuenta(
        c, "POST", "/api/area/yo/checkout", json={"plan": "base", "renovacion": "manual"}
    )


def registro_completo(caplog, monkeypatch) -> None:
    """El registro raíz a DEBUG, con los registradores de la aplicación y de Stripe activos.

    Al migrar la base de pruebas, alembic configura el registro con `fileConfig`, que desactiva
    los registradores ya creados (`stripe` y los de `app`). En producción las migraciones van en
    otro proceso; aquí se reactivan para que la comprobación no pase en vacío. El nivel propio
    del registrador `stripe` no se toca: es lo que se comprueba.
    """
    for nombre in ["stripe", *logging.root.manager.loggerDict]:
        if nombre == "stripe" or nombre.startswith(("stripe.", "app")):
            monkeypatch.setattr(logging.getLogger(nombre), "disabled", False)
    caplog.set_level(logging.DEBUG)


def test_un_recorrido_completo_no_deja_secretos_ni_datos_personales(
    base, stripe_falso, caplog, monkeypatch
):
    registro_completo(caplog, monkeypatch)
    cuenta = crear_cuenta(base, nombre=NOMBRE, apellidos=APELLIDOS)
    with cliente_real(base, "203.0.113.170") as c:
        assert entrar_cuenta(c).status_code == 200
        # Alta: cliente de Stripe, sesión de Checkout, consulta, aviso y recibo.
        r = iniciar(c)
        assert r.status_code == 201, r.text
        pago_id = r.json()["pago_id"]
        assert c.get(f"/api/area/yo/pagos/{pago_id}").status_code == 200
        [sesion_id] = stripe_falso.sesiones
        assert (
            enviar(
                c, aviso_sesion("checkout.session.completed", stripe_falso.completar(sesion_id))
            ).status_code
            == 200
        )
        pago = c.get(f"/api/area/yo/pagos/{pago_id}").json()
        assert pago["estado"] == "pagado"
        # Renovación que se anula en Stripe (P26).
        r = iniciar(c)
        assert r.status_code == 201, r.text
        otro = r.json()["pago_id"]
        r = escribir_cuenta(c, "POST", f"/api/area/yo/pagos/{otro}/anular")
        assert r.status_code == 200, r.text
        # Errores de la pasarela: Stripe rechaza la clave (y la repite en su mensaje).
        stripe_falso.rechazar = 1
        assert iniciar(c).status_code == 503
        # Un aviso con la firma mal hecha.
        cuerpo = aviso_sesion("checkout.session.completed", stripe_falso.completar(sesion_id))
        assert enviar(c, cuerpo, firma="t=1,v1=00").status_code == 400
    with cliente_real(base, "203.0.113.171") as admin:
        assert entrar(admin).status_code == 200
        plan = consultar(base, "SELECT id, version FROM planes_socio WHERE codigo = 'base'")[0]
        stripe_falso.rechazar = 1
        r = escribir(
            admin,
            "PATCH",
            f"/api/admin/area/planes/{plan[0]}",
            json={"importe_centimos": 2500, "version": plan[1]},
        )
        assert r.status_code == 409
        assert "Revisa la clave" in r.json()["error"]

    # El SDK ha escrito en su registrador (peticiones y respuestas) y nada lleva secretos.
    # Con el registro raíz en DEBUG, el SDK no escribe sus peticiones ni sus respuestas (que
    # llevan el titular y la tarjeta): su registrador está fijo en WARNING (R21, ajuste T092).
    assert logging.getLogger("stripe").level == logging.WARNING
    assert stripe.log is None  # ni a la salida de error, fuera del registro
    assert not [r for r in caplog.records if r.name.startswith("stripe")]
    # La aplicación sí ha escrito, sin secretos: el rechazo de la clave al iniciar el pago.
    avisos = [r.getMessage() for r in caplog.records if r.name.startswith("app")]
    assert any("[oculto]" in m for m in avisos), avisos
    assert len(stripe_falso.peticiones) >= 6
    registros = caplog.text + "\n".join(
        f"{r.name} {r.getMessage()} {r.args!r} {r.exc_text or ''}" for r in caplog.records
    )
    for secreto in (CLAVE_PRUEBAS, SECRETO_AVISOS_PRUEBAS):
        assert secreto not in registros
    # Ni el medio de pago ni los datos de la persona en los registros de la aplicación.
    for dato in (CORREO_CUENTA, APELLIDOS, "4242", "last4"):
        assert dato not in registros

    # Lo enviado a Stripe: metadatos técnicos, sin correo ni nombre (FR-056).
    enviado = "\n".join(c for _, _, c in stripe_falso.peticiones)
    for dato in (CORREO_CUENTA, "ana%40example.test", NOMBRE, APELLIDOS, "Pe%C3%B1asagra"):
        assert dato not in enviado
    metadatos = {
        k
        for _, ruta, c in stripe_falso.peticiones
        if ruta in ("/v1/customers", "/v1/checkout/sessions")
        for k, _ in parse_qsl(c)
        if k.startswith("metadata[")
    }
    tecnicos = {f"metadata[{k}]" for k in ("cuenta_id", "pago_id", "finalidad", "plan")}
    assert metadatos == tecnicos, metadatos

    # Lo guardado: el recibo es la página de Stripe; nada de la tarjeta ni del titular.
    filas = consultar(
        base, "SELECT row_to_json(p)::text FROM pagos p WHERE cuenta_id = :c", c=cuenta
    )
    guardado = "\n".join(f[0] for f in filas) + "\n".join(
        f[0] for f in consultar(base, "SELECT row_to_json(e)::text FROM eventos_stripe e")
    )
    assert "https://pay.stripe.com/receipts/" in guardado
    for dato in ("4242", "last4", "visa", "exp_month", CORREO_CUENTA, APELLIDOS):
        assert dato not in guardado

    # La auditoría de los pagos, sin correos, secretos ni datos de tarjeta (FR-061).
    auditoria = [
        (accion, datos)
        for accion, datos in consultar(
            base,
            "SELECT accion, coalesce(datos::text, '') FROM auditoria "
            "WHERE entidad IN ('pago', 'incidencia', 'plan') OR accion LIKE 'pago%' ORDER BY id",
        )
    ]
    acciones = {a for a, _ in auditoria}
    assert {"pago.iniciado", "pago.confirmado", "pago.anulado"} <= acciones, acciones
    texto = "\n".join(d for _, d in auditoria)
    for dato in (
        CORREO_CUENTA,
        "@",
        NOMBRE,
        APELLIDOS,
        CLAVE_PRUEBAS,
        SECRETO_AVISOS_PRUEBAS,
        "4242",
        "last4",
        "exp_month",
    ):
        assert dato not in texto


def test_api_content_no_dice_nada_de_pagos(base, stripe_falso):
    cuenta = crear_cuenta(base)
    with cliente_real(base, "203.0.113.172") as c:
        assert entrar_cuenta(c).status_code == 200
        r = iniciar(c)
        assert r.status_code == 201, r.text
        [sesion_id] = stripe_falso.sesiones
        enviar(c, aviso_sesion("checkout.session.completed", stripe_falso.completar(sesion_id)))
        publico = c.get("/api/content")
    with cliente_real(base, "203.0.113.173") as admin:
        assert entrar(admin).status_code == 200
        panel = admin.get("/api/content?admin=1")
    assert consultar(base, "SELECT estado FROM pagos WHERE cuenta_id = :c", c=cuenta)[0][0] == (
        "pagado"
    )
    for r in (publico, panel):
        assert r.status_code == 200, r.text
        datos = r.json()
        assert not {k for k in datos if "pago" in k.lower() or "stripe" in k.lower()}
        for dato in ("cs_test_", CLIENTE, "pi_test_", PRECIO, "price_", "receipts", CORREO_CUENTA):
            assert dato not in r.text
