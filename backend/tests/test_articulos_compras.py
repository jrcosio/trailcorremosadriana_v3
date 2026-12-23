"""Feature 022 · US4: comprar un artículo con Stripe (T018; FR-016, FR-018, FR-019 y FR-043)."""

import itertools
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.pagos.pasarela import OperacionRechazada, PasarelaCaida, PrecioEnLinea
from app.services import pagos, pedidos
from tests.conftest import (
    aviso_sesion,
    consultar,
    correos_encolados,
    enviar_aviso,
    escribir_cuenta,
    plan_con_precio,
)
from tests.encargos import CADUCADA, COMPLETADA, PAGOS, PEDIDOS, TALLAS, ajustes

MEMBRESIA = "/api/area/yo/membresia"


@pytest.fixture
def sudadera(puesto) -> int:
    puesto.socio()
    return puesto.articulo(puesto.campana(), "Sudadera ficticia", precio=2500, variantes=TALLAS)


def _error(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]


def _resultado(puesto, pedido_id: int, quien: str = "ana") -> dict:
    r = puesto.clientes[quien].get(f"{PAGOS}/{puesto.fila(pedido_id)['pago_id']}")
    assert r.status_code == 200, r.text
    return r.json()


def _revisar(puesto, horas: float = 0) -> pagos.Revision:
    engine = create_engine(puesto.base)
    try:
        return pagos.revisar_pendientes(
            sessionmaker(engine), puesto.pasarela, ajustes(puesto.base), horas
        )
    finally:
        engine.dispose()


def _cuota(puesto) -> list:
    """Todo lo que es de la cuota, tal como está guardado."""
    return [
        [tuple(f) for f in consultar(puesto.base, f"SELECT * FROM {t} ORDER BY id")]
        for t in ("socios", "anualidades", "carnets", "suscripciones", "eventos_vigencia")
        if consultar(puesto.base, "SELECT to_regclass(:t)", t=t)[0][0]
    ]


# ── Reservar y pagar ─────────────────────────────────────────────────────────────────────────


def test_lo_que_se_envia_a_stripe(puesto, sudadera):
    """US4.1 y FR-043: el artículo, la variante, el importe y números. Nada de la persona."""
    r = puesto.pedir("ana", sudadera, variante="M")
    assert r.status_code == 201, r.text
    d = r.json()
    n, pago = d["pedido"]["id"], puesto.pago(d["pedido"]["id"])
    [sesion] = puesto.pasarela.llamadas_a("crear_sesion")
    assert sesion["precio"] == PrecioEnLinea("Sudadera ficticia · M", 2500)
    assert sesion["metadatos"] == {
        "cuenta_id": str(puesto.cuentas["ana"]),
        "finalidad": "pedido_articulo",
        "pago_id": str(pago["id"]),
        "pedido_id": str(n),
    }
    assert sesion["referencia"] == str(pago["id"])
    vuelta = f"http://localhost:8080/area-penasagra/pagos/resultado?pago={pago['id']}"
    assert (sesion["url_exito"], sesion["url_cancelacion"]) == (vuelta, f"{vuelta}&cancelado=1")
    enviado = str(puesto.pasarela.llamadas).lower()
    for personal in ("ana@", "peñasagra", "prueba peñ"):
        assert personal not in enviado
    assert d["checkout_url"] == pago["checkout_url"]
    assert (pago["importe_centimos"], pago["plan_id"], pago["finalidad"]) == (
        2500,
        None,
        "pedido_articulo",
    )


def test_pendiente_hasta_que_el_servidor_verifica_el_cobro(puesto, sudadera):
    n = puesto.pedido("ana", sudadera, variante="M")
    [p] = puesto.mis_pedidos("ana")
    assert (p["estado_texto"], p["pasos"], p["pago"]["abierto"]) == ("Pendiente de pago", [], True)
    assert p["pago"]["checkout_url"].startswith("https://checkout.stripe.com/")
    assert (p["pago"]["estado"], p["pago"]["abierto"]) == ("pendiente", True)
    # Volver sin haber pagado no confirma nada (US4.4).
    r = _resultado(puesto, n)
    assert (r["estado"], r["pedido"]["estado"], r["membresia"]) == (
        "pendiente",
        "pendiente_pago",
        None,
    )
    assert correos_encolados(puesto.base) == []
    assert puesto.pagar(n).status_code == 200
    r = _resultado(puesto, n)
    assert (r["concepto"], r["estado"], r["en_revision"]) == (
        "Sudadera ficticia · M",
        "pagado",
        False,
    )
    assert r["pedido"]["estado"] == "reservado"
    [p] = puesto.mis_pedidos("ana")
    assert (p["pago"]["abierto"], p["pago"]["checkout_url"]) == (False, None)
    assert p["pago"]["estado"] == "pagado"
    assert p["pago"]["url_recibo"].startswith("https://pay.stripe.com/")
    [correo] = correos_encolados(puesto.base)
    assert (correo["plantilla"], correo["datos"]["precio_centimos"]) == ("pedido_confirmado", 2500)


@pytest.mark.parametrize("orden", list(itertools.permutations(["aviso", "consulta", "revision"])))
def test_el_cobro_se_aplica_una_vez_llegue_por_donde_llegue(puesto, sudadera, orden):
    """SC-002: aviso, vuelta a la web y revisión, en cualquier orden y repetidos."""
    n = puesto.pedido("ana", sudadera, variante="S")
    sesion = puesto.completar(n)
    caminos = {
        "aviso": lambda: puesto.avisar(sesion),
        "consulta": lambda: _resultado(puesto, n),
        "revision": lambda: _revisar(puesto),
    }
    for paso in (*orden, *orden):
        caminos[paso]()
    assert puesto.estados() == [("confirmado", "reservado")]
    assert puesto.fila(n)["version"] == 2
    assert len(correos_encolados(puesto.base)) == 1
    assert [a[0] for a in puesto.acciones("pedido.", "pago.confirmado")] == [
        "pedido.solicitado",
        "pedido.confirmado",
        "pago.confirmado",
    ]
    assert puesto.incidencias() == []


@pytest.mark.parametrize(
    ("campos", "tipo"),
    [
        ({"importe_centimos": 100}, "importe"),
        ({"moneda": "usd"}, "moneda"),
        ({"cliente": "cus_de_otra"}, "titular"),
        ({"metadatos": {"finalidad": "cuota_alta"}}, "finalidad"),
    ],
)
def test_un_cobro_que_no_coincide_queda_en_revision(puesto, sudadera, campos, tipo):
    """FR-016: el dinero consta, el pedido no se confirma y nadie pide otro mientras tanto."""
    n = puesto.pedido("ana", sudadera, variante="M")
    if "metadatos" in campos:
        previos = puesto.pasarela.sesiones[puesto.sesion(n)].metadatos
        campos = {"metadatos": {**previos, **campos["metadatos"]}}
    puesto.pagar(n, **campos)
    assert puesto.estados() == [("pendiente_pago", None)]
    assert puesto.pago(n)["estado"] == "pagado"
    assert tipo in [i["tipo"] for i in puesto.incidencias()]
    [p] = puesto.mis_pedidos("ana")
    assert (p["estado"], p["estado_texto"], p["pago"]["abierto"]) == (
        "en_revision",
        "En revisión",
        False,
    )
    assert _resultado(puesto, n)["en_revision"] is True
    r = puesto.pedir("ana", sudadera, variante="M")
    assert (r.status_code, r.json()["checkout_url"]) == (200, None)
    ficha = puesto.clientes["ana"].get(f"/api/area/articulos/{sudadera}").json()
    assert ficha["pedido"]["estado_texto"] == "En revisión"
    assert correos_encolados(puesto.base) == []


# ── Pasarela caída y reintentos ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("donde", ["crear_cliente", "crear_sesion"])
def test_con_la_pasarela_caida_se_puede_reintentar_sin_duplicar(puesto, sudadera, donde):
    """US4.7."""
    puesto.pasarela.fallar(donde, PasarelaCaida("sin respuesta"), veces=2)
    for _ in range(2):
        assert _error(puesto.pedir("ana", sudadera, variante="M")) == (
            503,
            pagos.NO_SE_PUDO_INICIAR,
        )
    ficha = puesto.clientes["ana"].get(f"/api/area/articulos/{sudadera}").json()
    assert ficha["pedido"]["por_abrir"] is True
    [p] = puesto.mis_pedidos("ana")
    assert (p["estado"], p["pago"]["abierto"], p["pago"]["checkout_url"]) == (
        "pendiente_pago",
        False,
        None,
    )
    r = puesto.pedir("ana", sudadera, variante="M")
    assert r.status_code == 200 and r.json()["checkout_url"]
    assert (puesto.contar("pedidos"), puesto.contar("pagos")) == (1, 1)
    claves = {c["clave_idempotencia"] for c in puesto.pasarela.llamadas_a("crear_sesion")}
    assert len(claves) == 1
    puesto.pagar(r.json()["pedido"]["id"])
    assert puesto.estados() == [("confirmado", "reservado")]


def test_si_stripe_lo_rechaza_se_libera_la_unidad(puesto, sudadera):
    puesto.pasarela.fallar("crear_sesion", OperacionRechazada("clave revocada"))
    assert puesto.pedir("ana", sudadera, variante="M").status_code == 503
    assert puesto.estados() == [("cancelado", None)]
    assert puesto.pedir("ana", sudadera, variante="M").status_code == 201


@pytest.mark.parametrize("cambio", ["variante", "precio", "condiciones", "gratis", "horas"])
def test_reintentar_otra_cosa_no_reutiliza_el_pago(puesto, sudadera, cambio):
    """Nunca se abre en Stripe un importe ni un texto que ya no son los que se confirman."""
    puesto.pasarela.fallar("crear_sesion", PasarelaCaida("sin respuesta"))
    puesto.pedir("ana", sudadera, variante="M")
    variante, codigo, importe = "M", 201, 2500
    if cambio == "variante":
        variante = "L"
    elif cambio == "precio":
        importe = 3000
        puesto.cambiar("articulos", sudadera, precio_centimos=3000, version=2)
    elif cambio == "condiciones":
        consultar(puesto.base, "UPDATE campanas SET condiciones = 'X', condiciones_version = 2")
    elif cambio == "gratis":
        importe = 0
        puesto.cambiar("articulos", sudadera, modalidad="gratis", precio_centimos=0, version=2)
    else:
        consultar(puesto.base, "UPDATE pagos SET creado_en = creado_en - interval '23 hours'")
    r = puesto.pedir("ana", sudadera, variante=variante)
    assert r.status_code == codigo, r.text
    p = r.json()["pedido"]
    assert (p["variante"], p["precio_centimos"]) == (variante, importe)
    economicos = [e for e, _ in puesto.estados()]
    assert economicos == ["cancelado", "pendiente_pago" if importe else "confirmado"]
    if importe:
        ultima = puesto.pasarela.llamadas_a("crear_sesion")[-1]
        assert ultima["precio"].importe_centimos == importe


def test_un_pedido_que_no_llego_a_abrirse_se_puede_anular(puesto, sudadera):
    puesto.pasarela.fallar("crear_sesion", PasarelaCaida("sin respuesta"))
    puesto.pedir("ana", sudadera, variante="M")
    n = puesto.mis_pedidos("ana")[0]["id"]
    ruta = f"{PAGOS}/{puesto.fila(n)['pago_id']}/anular"
    assert escribir_cuenta(puesto.clientes["ana"], "POST", ruta).status_code == 200
    assert puesto.estados() == [("cancelado", None)]
    assert puesto.pedir("ana", sudadera, variante="L").status_code == 201


def test_uno_sin_abrir_se_cierra_solo_pasado_su_tiempo(puesto, sudadera):
    puesto.pasarela.fallar("crear_sesion", PasarelaCaida("sin respuesta"))
    puesto.pedir("ana", sudadera, variante="M")
    assert _revisar(puesto).sin_cambios == 1
    consultar(puesto.base, "UPDATE pagos SET creado_en = creado_en - interval '24 hours'")
    assert _revisar(puesto).fallidos == 1
    assert puesto.estados() == [("cancelado", None)]


def test_sin_pagos_en_linea_no_se_puede_comprar(puesto, sudadera):
    """US4.6: y el regalo de la misma campaña sí."""
    sin_pagos = puesto.cliente("ana", pagos_activos="no")
    r = puesto.pedir(sin_pagos, sudadera, variante="M")
    assert _error(r) == (409, pedidos.COMPRAS_NO_DISPONIBLES)
    assert (puesto.contar("pedidos"), puesto.contar("pagos")) == (0, 0)
    [(campana,)] = consultar(puesto.base, "SELECT id FROM campanas")
    assert puesto.pedir(sin_pagos, puesto.articulo(campana)).status_code == 201


# ── Caducar y anular ─────────────────────────────────────────────────────────────────────────


def test_la_pagina_de_pago_caduca(puesto, sudadera):
    """US4.5: por el aviso, o al volver a la ficha antes de que llegue."""
    n = puesto.pedido("ana", sudadera, variante="M")
    puesto.caducar(n)
    assert puesto.estados() == [("expirado", None)]
    assert puesto.mis_pedidos("ana")[0]["estado_texto"] == "Caducado"
    assert puesto.fila(n)["cancelado_en"] is not None
    otro = puesto.pedido("ana", sudadera, variante="L")
    ayer = datetime.now(UTC) - timedelta(hours=1)
    consultar(
        puesto.base, "UPDATE pagos SET checkout_expira_en = :a WHERE estado = 'pendiente'", a=ayer
    )
    puesto.pasarela.caducar(puesto.sesion(otro))
    r = puesto.pedir("ana", sudadera, variante="S")
    assert r.status_code == 201, r.text
    assert [e for e, _ in puesto.estados()] == ["expirado", "expirado", "pendiente_pago"]


def test_una_pagina_vencida_que_se_pago_se_confirma_al_volver(puesto, sudadera):
    n = puesto.pedido("ana", sudadera, variante="M")
    puesto.completar(n)
    consultar(puesto.base, "UPDATE pagos SET checkout_expira_en = now() - interval '1 hour'")
    r = puesto.pedir("ana", sudadera, variante="M")
    assert (r.status_code, r.json()["pedido"]["estado"]) == (200, "reservado")
    assert puesto.contar("pagos") == 1


def test_una_pagina_vencida_con_stripe_caido_no_decide_nada(puesto, sudadera):
    puesto.pedido("ana", sudadera, variante="M")
    consultar(puesto.base, "UPDATE pagos SET checkout_expira_en = now() - interval '1 hour'")
    puesto.pasarela.fallar("obtener_sesion", PasarelaCaida("sin respuesta"))
    assert puesto.pedir("ana", sudadera, variante="M").status_code == 503
    assert puesto.estados() == [("pendiente_pago", None)]


def test_anular_el_pago_anula_el_pedido(puesto, sudadera):
    """FR-022: cerrando antes la página de Stripe; si ya estaba pagado, se confirma."""
    n = puesto.pedido("ana", sudadera, variante="M")
    ruta = f"{PAGOS}/{puesto.fila(n)['pago_id']}/anular"
    puesto.pasarela.fallar("caducar_sesion", PasarelaCaida("sin respuesta"))
    assert escribir_cuenta(puesto.clientes["ana"], "POST", ruta).status_code == 503
    assert puesto.estados() == [("pendiente_pago", None)]
    r = escribir_cuenta(puesto.clientes["ana"], "POST", ruta)
    assert (r.status_code, r.json()["pedido"]["estado"]) == (200, "cancelado")
    assert puesto.pasarela.sesiones[puesto.sesion(n)].estado == "expired"
    assert puesto.acciones("pedido.anulado")[0][1:] == (
        "cuenta",
        {"causa": "pago", "pago_id": puesto.fila(n)["pago_id"]},
    )
    m = puesto.pedido("ana", sudadera, variante="M")
    puesto.completar(m)
    ruta = f"{PAGOS}/{puesto.fila(m)['pago_id']}/anular"
    r = escribir_cuenta(puesto.clientes["ana"], "POST", ruta)
    assert (r.status_code, r.json()["pedido"]["estado"]) == (200, "reservado")


def test_un_aviso_de_caducidad_atrasado_no_toca_lo_cobrado(puesto, sudadera):
    n = puesto.comprado("ana", sudadera, variante="M")
    enviar_aviso(puesto.stripe, aviso_sesion(CADUCADA, puesto.pasarela.sesiones[puesto.sesion(n)]))
    assert puesto.estados() == [("confirmado", "reservado")]


# ── Aparte de la cuota (SC-007) ──────────────────────────────────────────────────────────────


def test_comprar_no_cambia_la_cuota(puesto, sudadera):
    antes = _cuota(puesto)
    membresia = puesto.clientes["ana"].get(MEMBRESIA).json()
    resumen = puesto.panel.get("/api/admin/area/resumen").json()
    n = puesto.pedido("ana", sudadera, variante="M")
    # Mi membresía no ofrece «continuar el pago» de una compra.
    assert puesto.clientes["ana"].get(MEMBRESIA).json() == membresia
    puesto.pagar(n)
    assert _cuota(puesto) == antes
    assert puesto.clientes["ana"].get(MEMBRESIA).json() == membresia
    despues = puesto.panel.get("/api/admin/area/resumen").json()
    assert (despues["cuotas"], despues["socios"]) == (resumen["cuotas"], resumen["socios"])


def test_la_cuota_caduca_entre_reservar_y_pagar(puesto, sudadera):
    """Caso límite: ser socio se comprueba al reservar, así que el cobro confirma el pedido."""
    n = puesto.pedido("ana", sudadera, variante="M")
    consultar(
        puesto.base,
        "UPDATE anualidades SET inicio = inicio - interval '2 years', "
        "fin = fin - interval '2 years'",
    )
    assert puesto.pagar(n).status_code == 200
    assert puesto.estados() == [("confirmado", "reservado")]
    assert puesto.incidencias() == []


def test_una_cuota_y_una_compra_a_la_vez(puesto, sudadera):
    """Cada pago va a lo suyo, y anular uno no toca el otro."""
    plan_con_precio(puesto.base)
    puesto.pasarela.precio("price_pruebasbase", 2000)
    consultar(puesto.base, "UPDATE anualidades SET fin = now() + interval '10 days'")
    ana = puesto.clientes["ana"]
    r = escribir_cuenta(
        ana, "POST", "/api/area/yo/checkout", json={"plan": "base", "renovacion": "manual"}
    )
    assert r.status_code == 201, r.text
    n = puesto.pedido("ana", sudadera, variante="M")
    abiertos = ana.get(PAGOS).json()["pagos"]
    assert [p["concepto"] for p in abiertos] == [
        "Sudadera ficticia · M",
        "Cuota anual de socio · Base · Renovación",
    ]
    assert ana.get(MEMBRESIA).json()["pago_abierto"]["concepto"].startswith("Cuota anual")
    puesto.pagar(n)
    [(cs,)] = consultar(
        puesto.base, "SELECT stripe_checkout_id FROM pagos WHERE finalidad = 'cuota_renovacion'"
    )
    assert puesto.contar("anualidades") == 1
    enviar_aviso(puesto.stripe, aviso_sesion(COMPLETADA, puesto.pasarela.completar(cs)))
    assert puesto.contar("anualidades") == 2
    assert puesto.estados() == [("confirmado", "reservado")]


def test_nada_personal_en_la_auditoria(puesto, sudadera):
    n = puesto.comprado("ana", sudadera, variante="M")
    puesto.devolver(n, 2500)
    puesto.pedido("ana", sudadera, variante="S")
    rastro = str(puesto.acciones("pedido.", "pago.")).lower()
    for dato in ("ana@", "ficticia", "'s'", "'m'"):
        assert dato not in rastro
    r = puesto.clientes["ana"].get(PEDIDOS)
    assert "stripe_" not in r.text and "pi_test" not in r.text
