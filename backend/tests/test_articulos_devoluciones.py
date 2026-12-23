"""Feature 022 · US10: cobros tardíos, devoluciones y admitir (T030; FR-033 a FR-037, P41)."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.services import conciliacion, pagos, pedidos
from tests.conftest import consultar, correos_encolados, escribir, plan_con_precio
from tests.encargos import PAGOS, TALLAS, ajustes

PANEL_PAGOS = "/api/admin/area/pagos"
INCIDENCIAS = "/api/admin/area/incidencias"


def _error(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]


@pytest.fixture
def sudadera(puesto) -> int:
    puesto.socio()
    return puesto.articulo(puesto.campana(), "Sudadera ficticia", precio=2500, variantes=TALLAS)


def _campana(puesto) -> int:
    return consultar(puesto.base, "SELECT min(id) FROM campanas")[0][0]


def _resolver(puesto) -> None:
    for id_, version in consultar(
        puesto.base, "SELECT id, version FROM incidencias_pago WHERE estado = 'abierta'"
    ):
        r = puesto.en_panel(
            "POST", f"{INCIDENCIAS}/{id_}/resolver", nota="Revisado en Stripe", version=version
        )
        assert r.status_code == 200, r.text


def _conciliar(puesto):
    engine = create_engine(puesto.base)
    try:
        return conciliacion.conciliar(
            sessionmaker(engine), puesto.pasarela, ajustes(puesto.base), horas=0
        )
    finally:
        engine.dispose()


# ── Cobros que llegan tarde (R5) ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize("como", ["caducado", "anulado"])
def test_tarde_y_sin_cerrar_se_confirma_y_se_avisa(puesto, sudadera, como):
    """US10.1."""
    n = puesto.pedido("ana", sudadera, variante="M")
    if como == "caducado":
        puesto.caducar(n)
    else:
        consultar(puesto.base, "UPDATE pagos SET estado = 'cancelado'")
        consultar(
            puesto.base, "UPDATE pedidos SET estado_economico = 'cancelado', cancelado_en = now()"
        )
    puesto.pagar(n)
    fila = puesto.fila(n)
    assert (fila["estado_economico"], fila["estado_logistico"], fila["cancelado_en"]) == (
        "confirmado",
        "reservado",
        None,
    )
    [incidencia] = puesto.incidencias()
    assert (incidencia["tipo"], incidencia["detalle"]) == (
        "pago_cerrado",
        pedidos.TARDIO_CONFIRMADO.format(id=n),
    )
    assert len(correos_encolados(puesto.base, "pedido_confirmado")) == 1
    # No está en revisión: el socio lo ve reservado y la campaña se puede cerrar.
    assert puesto.mis_pedidos("ana")[0]["estado"] == "reservado"
    assert puesto.cerrar(_campana(puesto)).status_code == 200


def test_tarde_y_con_la_campana_cerrada_decide_una_persona(puesto, sudadera):
    """US10.2 y US10.3."""
    n = puesto.pedido("ana", sudadera, variante="M")
    assert puesto.cerrar(_campana(puesto)).status_code == 200
    assert puesto.pagar(n).status_code == 200
    assert puesto.estados() == [("cancelado", None)]
    assert puesto.pago(n)["estado"] == "pagado"
    [incidencia] = puesto.incidencias()
    assert incidencia["detalle"] == pedidos.TARDIO_CERRADA.format(id=n)
    [p] = puesto.mis_pedidos("ana")
    assert (p["estado"], p["estado_texto"]) == ("en_revision", "En revisión")
    r = puesto.clientes["ana"].get(f"{PAGOS}/{puesto.fila(n)['pago_id']}").json()
    assert (r["en_revision"], r["pedido"]["estado"]) == (True, "en_revision")
    assert correos_encolados(puesto.base) == []

    ficha = puesto.panel.get(f"/api/admin/area/pedidos/{n}").json()
    assert (ficha["admisible"], ficha["anulable"]) == (True, False)
    assert puesto.gestionar(n, "admitir", motivo="").status_code == 400
    r = puesto.gestionar(n, "admitir", motivo="El proveedor admite una más")
    assert r.status_code == 200, r.text
    assert (r.json()["estado"], r.json()["ajuste"], r.json()["admisible"]) == (
        "reservado",
        pedidos.AJUSTE_ADMITIDO,
        False,
    )
    assert puesto.acciones("pedido.admitido") == [
        ("pedido.admitido", "administrador", {"ajuste": True})
    ]
    assert len(correos_encolados(puesto.base, "pedido_confirmado")) == 1
    # Admitir no resuelve la incidencia: lleva su propia nota.
    assert len(puesto.incidencias()) == 1
    assert _error(puesto.gestionar(n, "admitir", motivo="Otra vez")) == (409, pedidos.NO_ADMISIBLE)


def test_dos_cobros_del_mismo_articulo_solo_cuenta_uno(puesto, sudadera):
    caducado = puesto.pedido("ana", sudadera, variante="M")
    puesto.caducar(caducado)
    bueno = puesto.comprado("ana", sudadera, variante="L")
    puesto.pagar(caducado)
    assert puesto.estados() == [("expirado", None), ("confirmado", "reservado")]
    [incidencia] = puesto.incidencias()
    assert incidencia["detalle"] == pedidos.TARDIO_OTRO.format(id=caducado)
    assert _error(puesto.gestionar(caducado, "admitir", motivo="Que cuenten los dos")) == (
        409,
        pedidos.YA_HAY_OTRO,
    )
    # En Mis pedidos: uno en revisión y el bueno.
    assert [(p["id"], p["estado"]) for p in puesto.mis_pedidos("ana")] == [
        (bueno, "reservado"),
        (caducado, "en_revision"),
    ]
    puesto.devolver(caducado, 2500)
    assert puesto.fila(bueno)["estado_economico"] == "confirmado"
    assert puesto.mis_pedidos("ana")[1]["estado"] == "expirado"


@pytest.mark.parametrize("estado", ["suspendida", "baja"])
def test_un_cobro_de_una_cuenta_que_no_esta_activa(puesto, sudadera, estado):
    n = puesto.pedido("ana", sudadera, variante="M")
    marcas = {"suspendida": "suspendida_en", "baja": "baja_en"}
    consultar(puesto.base, f"UPDATE cuentas SET estado = '{estado}', {marcas[estado]} = now()")
    puesto.pagar(n)
    assert puesto.estados() == [("pendiente_pago", None)]
    assert [i["tipo"] for i in puesto.incidencias()] == ["cuenta_no_activa"]
    assert correos_encolados(puesto.base) == []
    # Admitirlo es decisión de la asociación; a una cuenta de baja no se le escribe.
    assert puesto.gestionar(n, "admitir", motivo="Lo recoge su familia").status_code == 200
    assert len(correos_encolados(puesto.base)) == (0 if estado == "baja" else 1)


def test_uno_en_revision_se_puede_anular_sin_devolver_nada(puesto, sudadera):
    """FR-023: anular libera la unidad; el dinero se devuelve en Stripe."""
    n = puesto.pedido("ana", sudadera, variante="M")
    puesto.pagar(n, importe_centimos=100)
    r = puesto.gestionar(n, "anular", motivo="Se devuelve en Stripe")
    assert (r.status_code, r.json()["estado"]) == (200, "en_revision")
    assert puesto.pago(n)["reembolsado_centimos"] == 0
    assert puesto.fila(n)["estado_economico"] == "cancelado"
    # Sigue en revisión hasta que se resuelve su incidencia.
    assert puesto.cerrar(_campana(puesto)).status_code == 409
    _resolver(puesto)
    assert puesto.mis_pedidos("ana")[0]["estado"] == "cancelado"
    assert puesto.pedir("ana", sudadera, variante="L").status_code == 201


def test_resolver_la_incidencia_no_libera_un_pedido_cobrado(puesto, sudadera):
    """Sigue ocupando la unidad y sin poderse cerrar la campaña hasta que se decide."""
    n = puesto.pedido("ana", sudadera, variante="M")
    puesto.pagar(n, importe_centimos=100)
    _resolver(puesto)
    assert puesto.mis_pedidos("ana")[0]["estado"] == "en_revision"
    assert puesto.cerrar(_campana(puesto)).status_code == 409
    assert puesto.gestionar(n, "admitir", motivo="Era correcto").status_code == 200
    assert puesto.cerrar(_campana(puesto)).status_code == 200


# ── Devoluciones y disputas (R15, P41) ───────────────────────────────────────────────────────


@pytest.mark.parametrize("paso", ["reservado", "disponible"])
def test_una_devolucion_total_anula_lo_no_entregado(puesto, sudadera, paso):
    """FR-033."""
    n = puesto.comprado("ana", sudadera, variante="M")
    if paso == "disponible":
        puesto.paso(n, paso)
    for _ in range(2):  # el aviso repetido no cambia nada
        intento = puesto.pago(n)["stripe_payment_intent_id"]
        if puesto.pago(n)["estado"] == "pagado":
            puesto.devolver(n, 2500)
        else:
            puesto.avisar_cobro(intento)
    assert puesto.estados() == [("cancelado", None)]
    assert puesto.pago(n)["estado"] == "reembolsado"
    [incidencia] = puesto.incidencias()
    assert incidencia["tipo"] == "reembolso"
    assert incidencia["detalle"] == (
        f"Se ha reembolsado todo el importe (25,00 €). El pedido n.º {n} queda anulado."
    )
    assert puesto.acciones("pedido.anulado") == [
        ("pedido.anulado", "sistema", {"causa": "reembolso", "pago_id": puesto.fila(n)["pago_id"]})
    ]
    assert puesto.ficha(_campana(puesto))["unidades"] == 0
    # Lo devuelto no está en revisión ni se puede admitir.
    [p] = puesto.mis_pedidos("ana")
    assert p["estado"] == "cancelado"
    assert _error(puesto.gestionar(n, "admitir", motivo="Quizá")) == (409, pedidos.NO_ADMISIBLE)


def test_entregado_o_parcial_solo_abre_incidencia(puesto, sudadera):
    """FR-034."""
    n = puesto.comprado("ana", sudadera, variante="M")
    puesto.devolver(n, 500)
    [incidencia] = puesto.incidencias()
    assert incidencia["detalle"] == (
        f"Se han reembolsado 5,00 € de 25,00 €. El pedido n.º {n} no ha cambiado."
    )
    puesto.paso(n, "disponible")
    puesto.paso(n, "entregado")
    puesto.devolver(n, 2000)
    assert puesto.estados() == [("confirmado", "entregado")]
    [incidencia] = puesto.incidencias()
    assert incidencia["detalle"].endswith(
        f"El pedido n.º {n} ya se había entregado: no ha cambiado."
    )


def test_una_disputa_no_cambia_el_pedido(puesto, sudadera):
    n = puesto.comprado("ana", sudadera, variante="M")
    intento = puesto.pago(n)["stripe_payment_intent_id"]
    puesto.pasarela.disputar(intento)
    puesto.avisar_cobro(intento, "charge.dispute.created")
    assert puesto.estados() == [("confirmado", "reservado")]
    [incidencia] = puesto.incidencias()
    assert incidencia["tipo"] == "disputa" and "el pedido no ha cambiado" in incidencia["detalle"]
    puesto.pasarela.disputar(intento, "lost")
    puesto.avisar_cobro(intento, "charge.dispute.closed")
    assert puesto.estados() == [("confirmado", "reservado")]
    assert "decide con la persona" in puesto.incidencias()[0]["detalle"]


def test_una_devolucion_que_falla_despues_queda_en_revision(puesto, sudadera):
    """El pedido anulado no revive solo."""
    n = puesto.comprado("ana", sudadera, variante="M")
    assert puesto.paso(n, "disponible").status_code == 200
    puesto.devolver(n, 2500)
    puesto.devolver(n, -2500)
    assert puesto.estados() == [("cancelado", None)]
    [incidencia] = puesto.incidencias()
    assert incidencia["detalle"] == (
        "Un reembolso no ha llegado a hacerse: ahora constan devueltos 0,00 € de 25,00 €. "
        f"El pedido n.º {n} sigue anulado: admítelo si procede."
    )
    assert puesto.mis_pedidos("ana")[0]["estado"] == "en_revision"
    assert puesto.gestionar(n, "admitir", motivo="No se devolvió").status_code == 200
    assert puesto.estados() == [("confirmado", "reservado")]
    # Vuelve a empezar: sin la fecha en que estuvo disponible antes de devolverse.
    assert puesto.fila(n)["disponible_en"] is None


def test_devolver_uno_en_revision_lo_deja_anulado(puesto, sudadera):
    """US10.4."""
    n = puesto.pedido("ana", sudadera, variante="M")
    puesto.pagar(n, importe_centimos=100)
    puesto.devolver(n, 100)
    assert puesto.estados() == [("cancelado", None)]
    assert puesto.mis_pedidos("ana")[0]["estado"] == "cancelado"
    assert puesto.cerrar(_campana(puesto)).status_code == 200


# ── Conciliar y resincronizar (FR-037) ───────────────────────────────────────────────────────


def test_conciliar_recupera_cobros_y_devoluciones_sin_aviso(puesto, sudadera):
    n = puesto.pedido("ana", sudadera, variante="M")
    puesto.completar(n)
    assert _conciliar(puesto).confirmados == 1
    assert puesto.estados() == [("confirmado", "reservado")]
    puesto.pasarela.reembolsar(puesto.pago(n)["stripe_payment_intent_id"], 2500)
    r = _conciliar(puesto)
    assert (r.cobros_cambiados, r.errores) == (1, 0)
    assert puesto.estados() == [("cancelado", None)]


def test_resincronizar_a_un_socio_con_varios_pagos_abiertos(puesto, sudadera):
    otra = puesto.articulo(_campana(puesto), "Vaso ficticio", precio=900)
    plan_con_precio(puesto.base)
    uno, dos = puesto.pedido("ana", sudadera, variante="M"), puesto.pedido("ana", otra)
    puesto.completar(uno)
    puesto.pasarela.caducar(puesto.sesion(dos))
    [(socio,)] = consultar(puesto.base, "SELECT id FROM socios")
    r = escribir(puesto.panel, "POST", f"/api/admin/area/socios/{socio}/resincronizar", json={})
    assert r.status_code == 200, r.text
    pago_uno, pago_dos = puesto.fila(uno)["pago_id"], puesto.fila(dos)["pago_id"]
    assert r.json()["cambios"] == [
        f"El pago n.º {pago_uno} pasa de «Pendiente de pago» a «Pagado».",
        f"El pago n.º {pago_dos} pasa de «Pendiente de pago» a «Caducado».",
    ]
    assert puesto.estados() == [("confirmado", "reservado"), ("expirado", None)]


def test_la_revision_de_pagos_sigue_a_varios_del_mismo_socio(puesto, sudadera):
    otra = puesto.articulo(_campana(puesto), "Vaso ficticio", precio=900)
    puesto.completar(puesto.pedido("ana", sudadera, variante="M"))
    puesto.pasarela.caducar(puesto.sesion(puesto.pedido("ana", otra)))
    engine = create_engine(puesto.base)
    r = pagos.revisar_pendientes(sessionmaker(engine), puesto.pasarela, ajustes(puesto.base), 0)
    engine.dispose()
    assert (r.confirmados, r.caducados) == (1, 1)
    d = puesto.panel.get(PANEL_PAGOS, params={"finalidad": "pedido_articulo"}).json()
    assert [p["estado_texto"] for p in d["pagos"]] == ["Caducado", "Pagado"]
