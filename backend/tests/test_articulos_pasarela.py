"""Feature 022 · Lo que recibe Stripe de un artículo y de una cuota (T007, research R2 y R3)."""

from types import SimpleNamespace

import pytest

from app.pagos.pasarela import OperacionRechazada, PrecioEnLinea
from app.pagos.stripe import PasarelaStripe
from tests.pasarela_simulada import PasarelaSimulada
from tests.test_pagos_pasarela import ajustes

COMUN = {
    "cliente": "cus_1",
    "referencia": "7",
    "metadatos": {"cuenta_id": "3", "pago_id": "7"},
    "url_exito": "https://ejemplo.test/ok",
    "url_cancelacion": "https://ejemplo.test/no",
    "clave_idempotencia": "pago-1",
}


def _lineas(precio) -> list[dict]:
    """`line_items` de la petición que hace la pasarela real."""
    peticiones = []

    def crear(params, options):
        peticiones.append(params)
        return SimpleNamespace(to_dict=lambda: {"id": "cs_1", "url": "https://x.test"})

    pasarela = PasarelaStripe(ajustes())
    sesiones = SimpleNamespace(create=crear)
    pasarela._cliente = SimpleNamespace(
        v1=SimpleNamespace(checkout=SimpleNamespace(sessions=sesiones))
    )
    pasarela.crear_sesion(precio=precio, **COMUN)
    [peticion] = peticiones
    assert peticion["mode"] == "payment"
    assert peticion["allowed_payment_method_types"] == ["card"]
    assert peticion["metadata"] == peticion["payment_intent_data"]["metadata"] == COMUN["metadatos"]
    return peticion["line_items"]


def test_un_articulo_lleva_su_nombre_y_su_importe():
    assert _lineas(PrecioEnLinea("Sudadera · Talla M", 2500)) == [
        {
            "price_data": {
                "currency": "eur",
                "unit_amount": 2500,
                "product_data": {"name": "Sudadera · Talla M"},
            },
            "quantity": 1,
        }
    ]


def test_una_cuota_sigue_llevando_su_precio():
    assert _lineas("price_1") == [{"price": "price_1", "quantity": 1}]


def test_el_doble_cobra_el_importe_en_linea_y_rechaza_menos_del_minimo():
    pasarela = PasarelaSimulada()
    sesion = pasarela.crear_sesion(precio=PrecioEnLinea("Pulsera", 50), **COMUN)
    assert (sesion.importe_centimos, sesion.moneda) == (50, "eur")
    otra = {**COMUN, "clave_idempotencia": "pago-2"}
    with pytest.raises(OperacionRechazada):
        pasarela.crear_sesion(precio=PrecioEnLinea("Pulsera", 49), **otra)
