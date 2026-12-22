"""Feature 016 · US1: la renovación automática de cada plan en el panel (T014, R19, FR-048)."""

from dataclasses import dataclass

import pytest

from app.models import PlanSocio
from app.pagos.pasarela import PasarelaCaida
from app.services.planes import (
    ALTA_INDISPONIBLE,
    AUTOMATICA_NO_DISPONIBLE,
    IMPORTE_PENDIENTE,
    MODALIDAD_NO_DISPONIBLE,
    contratable,
    en_linea,
    renovaciones,
)
from tests.automatica import Caso, ajustes
from tests.conftest import cliente_pagos, crear_admin, entrar, escribir

PLANES = "/api/admin/area/planes"


@dataclass
class Panel:
    caso: Caso
    cliente: object

    def plan(self) -> dict:
        return self.caso.filas("SELECT * FROM planes_socio WHERE codigo = 'base'")[0]

    def guardar(self, **cambios):
        p = self.plan()
        cuerpo = {"version": p["version"], **cambios}
        return escribir(self.cliente, "PATCH", f"{PLANES}/{p['id']}", json=cuerpo)

    def consultados(self) -> list[str]:
        return [a["precio_id"] for a in self.caso.pasarela.llamadas_a("obtener_precio")]


@pytest.fixture
def panel(caso: Caso):
    crear_admin(caso.base)
    with cliente_pagos(caso.base, caso.pasarela, ip="203.0.113.80") as c:
        entrar(c)
        yield Panel(caso, c)


@pytest.mark.parametrize(
    ("precio", "mensaje"),
    [
        ({"activo": False}, "El precio recurrente está archivado en Stripe."),
        (
            {"tipo": "one_time", "intervalo": None, "cada": None},
            "Es un precio de pago único: aquí va uno recurrente.",
        ),
        ({"intervalo": "month"}, "El precio recurrente no es anual."),
        ({"cada": 2}, "El precio recurrente no es anual."),
        ({"moneda": "usd"}, "El precio recurrente no está en euros."),
        (
            {"modo_real": True},
            "El precio recurrente es del modo real y los pagos están en modo de pruebas.",
        ),
        ({"importe": 2500}, "El precio recurrente cobra 25,00 € y el plan, 20,00 €."),
        ({"importe": None}, "El precio recurrente no tiene un importe fijo."),
    ],
)
def test_cada_comprobacion_del_precio_recurrente(panel: Panel, precio, mensaje):
    panel.caso.pasarela.precio_anual("price_otroanual", **precio)
    antes = panel.plan()
    r = panel.guardar(stripe_price_recurrente="price_otroanual")
    assert (r.status_code, r.json()) == (409, {"error": mensaje})
    assert panel.plan() == antes and panel.consultados() == ["price_otroanual"]


def test_un_precio_que_no_existe_y_stripe_caido(panel: Panel):
    r = panel.guardar(stripe_price_recurrente="price_noexiste")
    assert (r.status_code, r.json()["error"]) == (
        409,
        "No existe ese precio recurrente en Stripe.",
    )
    panel.caso.pasarela.precio_anual("price_otroanual")
    panel.caso.pasarela.fallar("obtener_precio", PasarelaCaida("sin respuesta"))
    assert panel.guardar(stripe_price_recurrente="price_otroanual").status_code == 503
    r = panel.guardar(stripe_price_recurrente="precio-cualquiera")
    assert r.status_code == 400 and "precio recurrente" in r.json()["error"]


def test_al_cambiar_la_cuota_se_comprueban_los_dos_precios(panel: Panel):
    panel.caso.pasarela.precio("price_nuevo", 2500)
    r = panel.guardar(importe_centimos=2500, stripe_price_unico="price_nuevo")
    assert r.status_code == 409 and "El precio recurrente cobra 20,00 €" in r.json()["error"]
    panel.caso.pasarela.precio_anual("price_nuevoanual", 2500)
    r = panel.guardar(
        importe_centimos=2500,
        stripe_price_unico="price_nuevo",
        stripe_price_recurrente="price_nuevoanual",
    )
    assert r.status_code == 200, r.text
    assert (r.json()["stripe_price_recurrente"], r.json()["renovacion_automatica"]) == (
        "price_nuevoanual",
        True,
    )


def test_apagar_la_automatica_no_consulta_ni_afecta_a_las_que_hay(panel: Panel):
    sus = panel.caso.activar()
    r = panel.guardar(renovacion_automatica=False)
    assert r.status_code == 200 and panel.consultados() == []
    assert not panel.caso.pasarela.suscripciones[sus].cancelada
    planes = {p["codigo"]: p for p in panel.caso.membresia()["planes"]}
    assert planes["base"]["renovaciones"] == ["manual"]
    [fila] = panel.caso.auditoria("plan.actualizado")
    assert fila["datos"]["cambios"] == {"renovacion_automatica": [True, False]}


def _plan(**cambios) -> PlanSocio:
    valores = {
        "codigo": "base",
        "nombre": "Base",
        "importe_centimos": 2000,
        "visible": True,
        "renovacion_manual": True,
        "renovacion_automatica": True,
        "stripe_price_unico": "price_unico",
        "stripe_price_recurrente": "price_anual",
    }
    return PlanSocio(**{**valores, **cambios})


@pytest.mark.parametrize(
    ("cambios", "manual", "automatica"),
    [
        ({}, None, None),
        ({"importe_centimos": None}, IMPORTE_PENDIENTE, IMPORTE_PENDIENTE),
        ({"visible": False}, MODALIDAD_NO_DISPONIBLE, MODALIDAD_NO_DISPONIBLE),
        ({"renovacion_automatica": False}, None, AUTOMATICA_NO_DISPONIBLE),
        ({"stripe_price_recurrente": None}, None, ALTA_INDISPONIBLE),
        ({"renovacion_manual": False}, MODALIDAD_NO_DISPONIBLE, None),
        ({"stripe_price_unico": None}, ALTA_INDISPONIBLE, None),
    ],
)
def test_las_dos_formas_de_pagar_son_independientes(cambios, manual, automatica):
    plan = _plan(**cambios)
    assert contratable(plan, ajustes()) == (manual is None, manual)
    assert contratable(plan, ajustes(), "automatica") == (automatica is None, automatica)
    esperadas = [r for r, m in (("manual", manual), ("automatica", automatica)) if m is None]
    assert renovaciones(plan, ajustes()) == esperadas
    assert en_linea(plan, ajustes())[0] == bool(esperadas)


def test_con_los_pagos_apagados_no_hay_ninguna():
    assert renovaciones(_plan(), ajustes(pagos_activos="no")) == []
