"""Feature 022 · US3 y US7: solicitar un regalo, seguirlo y anularlo (T014 y T023)."""

from datetime import datetime

import pytest

from app.services import campanas, pedidos
from tests.conftest import consultar, correos_encolados, escribir_cuenta
from tests.encargos import (
    CONDICIONES,
    FECHAS,
    FOTO,
    PEDIDOS,
    RECOGIDA,
    TALLAS,
    en,
)


def _error(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]


# ── Solicitar ────────────────────────────────────────────────────────────────────────────────


def test_un_regalo_queda_confirmado_sin_pagos_ni_pasarela(puesto):
    """US3.1, US3.2 y FR-015: también con los pagos desactivados y sin una sola llamada."""
    puesto.socio()
    a = puesto.articulo(puesto.campana())
    sin_pagos = puesto.cliente("ana", pagos_activos="no")
    r = puesto.pedir(sin_pagos, a)
    assert r.status_code == 201, r.text
    assert r.json()["checkout_url"] is None
    p = r.json()["pedido"]
    assert (p["articulo"], p["modalidad"], p["precio_centimos"], p["pago"]) == (
        "Pulsera ficticia",
        "gratis",
        0,
        None,
    )
    assert (p["estado"], p["estado_texto"], p["anulable"]) == ("reservado", "Reservado", True)
    assert puesto.pasarela.llamadas == []
    assert puesto.contar("pagos") == 0
    fila = puesto.fila(p["id"])
    assert (fila["estado_economico"], fila["estado_logistico"], fila["en_corte"]) == (
        "confirmado",
        "reservado",
        None,
    )
    assert puesto.acciones("pedido.") == [
        ("pedido.solicitado", "cuenta", {"articulo_id": a, "modalidad": "gratis"})
    ]


def test_un_solo_correo_con_lo_pedido_y_la_recogida(puesto):
    puesto.socio()
    a = puesto.articulo(puesto.campana(), variantes=TALLAS)
    n = puesto.pedido("ana", a, variante="M")
    assert puesto.pedir("ana", a, variante="M").status_code == 200
    [correo] = correos_encolados(puesto.base, "pedido_confirmado")
    assert correo["destinatario"] == "ana@example.test"
    datos = correo["datos"]
    assert (datos["pedido"], datos["articulo"], datos["variante"]) == (n, "Pulsera ficticia", "M")
    assert (datos["recogida"], datos["recogida_fechas"]) == (RECOGIDA, FECHAS)


def test_cada_pedido_guarda_lo_que_se_acepto(puesto):
    puesto.socio()
    a = puesto.articulo(puesto.campana(), "Sudadera ficticia", precio=2500, variantes=TALLAS)
    n = puesto.pedido("ana", a, variante="L")
    fila = puesto.fila(n)
    assert {
        k: fila[k]
        for k in ("articulo_nombre", "variante", "modalidad", "precio_centimos", "condiciones")
    } == {
        "articulo_nombre": "Sudadera ficticia",
        "variante": "L",
        "modalidad": "de_pago",
        "precio_centimos": 2500,
        "condiciones": CONDICIONES,
    }


@pytest.mark.parametrize(
    ("variantes", "elegida"),
    [(TALLAS, None), (TALLAS, "  "), (TALLAS, "XL"), (TALLAS, "m"), ([], "M")],
)
def test_la_variante_tiene_que_ser_una_de_las_suyas(puesto, variantes, elegida):
    puesto.socio()
    a = puesto.articulo(puesto.campana(), variantes=variantes)
    assert _error(puesto.pedir("ana", a, variante=elegida)) == (400, pedidos.VARIANTE)
    assert puesto.contar("pedidos") == 0


@pytest.mark.parametrize(
    ("cambios", "etiqueta"),
    [
        ({"acepta_condiciones": False}, "«aceptación de las condiciones»"),
        ({"acepta_condiciones": "true"}, "«aceptación de las condiciones»"),
        ({"acepta_condiciones": None}, "«aceptación de las condiciones»"),
        ({"variante": "x" * 41}, "«variante»"),
        ({"variante": 5}, "«variante»"),
        ({"articulo_id": "1"}, "«artículo»"),
        ({"version": 0}, "«"),
        ({"precio_centimos": 0}, "«precio"),
        ({"modalidad": "gratis"}, "«modalidad»"),
        ({"cuenta_id": 1}, "«cuenta»"),
        ({"cantidad": 2}, "«cantidad»"),
    ],
)
def test_nada_mas_se_admite_en_la_peticion(puesto, cambios, etiqueta):
    """El precio, la modalidad y la persona los decide el servidor (FR-011)."""
    puesto.socio()
    a = puesto.articulo(puesto.campana())
    r = puesto.pedir("ana", a, **cambios)
    assert r.status_code == 400, r.text
    assert puesto.contar("pedidos") == 0
    assert etiqueta in r.json()["error"], r.text


@pytest.mark.parametrize(
    "valores",
    [
        {"estado": "borrador"},
        {"inicio": en(1)},
        {"inicio": en(-9), "fin": en(-1)},
        {"estado": "cerrada"},
    ],
)
def test_solo_en_una_campana_abierta_y_en_plazo(puesto, valores):
    """Fuera del plazo no se admite nada, aunque nadie la haya cerrado (FR-024)."""
    puesto.socio()
    a = puesto.articulo(puesto.campana(**valores))
    assert _error(puesto.pedir("ana", a)) == (404, campanas.YA_NO_SE_OFRECE)
    oculto = puesto.articulo(puesto.campana(), se_ofrece=False)
    assert _error(puesto.pedir("ana", oculto)) == (404, campanas.YA_NO_SE_OFRECE)
    assert puesto.contar("pedidos") == 0


def test_hay_que_ser_socio_y_tener_el_correo_verificado(puesto):
    puesto.cuenta("eva")
    a = puesto.articulo(puesto.campana())
    r = puesto.pedir("eva", a)
    assert r.status_code == 403
    # Lo mismo exista o no el artículo.
    otro = puesto.peticion(a, articulo_id=999)
    assert escribir_cuenta(puesto.clientes["eva"], "POST", PEDIDOS, json=otro).text == r.text
    puesto.socio("leo")
    puesto.cambiar("cuentas", puesto.cuentas["leo"], correo_verificado_en=None)
    assert puesto.pedir("leo", a).status_code == 403
    assert puesto.contar("pedidos") == 0


def test_si_ha_cambiado_desde_que_se_leyo_no_se_crea_nada(puesto):
    """FR-011 y research R11: ni otro precio ni otras condiciones sin haberlas visto."""
    puesto.socio()
    c = puesto.campana()
    a = puesto.articulo(c)
    vieja = puesto.peticion(a)
    puesto.cambiar("articulos", a, version=2, modalidad="de_pago", precio_centimos=900)
    r = escribir_cuenta(puesto.clientes["ana"], "POST", PEDIDOS, json=vieja)
    assert _error(r) == (409, pedidos.HA_CAMBIADO)
    leida = puesto.peticion(a)
    puesto.cambiar("campanas", c, condiciones="Otras.", condiciones_version=2)
    r = escribir_cuenta(puesto.clientes["ana"], "POST", PEDIDOS, json=leida)
    assert _error(r) == (409, pedidos.HA_CAMBIADO)
    # Retocar lo que no se acepta no estorba: el título o la recogida.
    leida = puesto.peticion(a)
    puesto.cambiar("campanas", c, titulo="Otro", recogida="Otro sitio", version=9)
    r = escribir_cuenta(puesto.clientes["ana"], "POST", PEDIDOS, json=leida)
    assert r.status_code == 201, r.text


def test_veinte_a_la_hora_entre_pedir_y_anular(puesto):
    c = puesto.socio()
    a = puesto.articulo(puesto.campana())
    n = puesto.pedido("ana", a)
    for _ in range(18):
        assert puesto.pedir("ana", a).status_code == 200
    assert puesto.anular("ana", n).status_code == 200
    r = puesto.pedir("ana", a)
    assert r.status_code == 429 and "Retry-After" in r.headers
    assert puesto.anular("ana", n).status_code == 429
    assert c.get(PEDIDOS).status_code == 200  # leer no cuenta
    # El límite es de cada cuenta.
    puesto.socio("eva")
    assert puesto.pedir("eva", a).status_code == 201


# ── Mis pedidos ──────────────────────────────────────────────────────────────────────────────


def _textos(pedido: dict) -> list[tuple[str, bool, bool]]:
    return [(x["texto"], x["hecho"], x["actual"]) for x in pedido["pasos"]]


def test_el_progreso_en_cada_paso(puesto):
    """US7.1 y US7.2: la fabricación solo aparece si la campaña la encarga."""
    puesto.socio()
    con = puesto.pedido("ana", puesto.articulo(puesto.campana(fabricacion=True)))
    sin = puesto.pedido("ana", puesto.articulo(puesto.campana()))
    [de_sin, de_con] = puesto.mis_pedidos("ana")
    assert (de_sin["id"], de_con["id"]) == (sin, con)
    assert _textos(de_sin) == [
        ("Reservado", True, True),
        ("Disponible para recogida", False, False),
        ("Entregado", False, False),
    ]
    assert _textos(de_con) == [
        ("Reservado", True, True),
        ("En producción", False, False),
        ("Disponible para recogida", False, False),
        ("Entregado", False, False),
    ]
    for estado in ("en_produccion", "disponible", "entregado"):
        assert puesto.paso(con, estado).status_code == 200
        [_, de_con] = puesto.mis_pedidos("ana")
        assert de_con["estado"] == estado
        assert [x["actual"] for x in de_con["pasos"]].count(True) == 1
        assert de_con["estado_texto"] == next(x["texto"] for x in de_con["pasos"] if x["actual"])
    assert all(x["hecho"] for x in de_con["pasos"])
    assert [bool(x["en"]) for x in de_con["pasos"]] == [True, False, True, True]
    assert (de_con["recogida"], de_con["recogida_fechas"]) == (RECOGIDA, FECHAS)
    # Si después deja de encargar fabricación, el paso en el que está no desaparece.
    puesto.paso(sin, "disponible")
    [de_sin, _] = puesto.mis_pedidos("ana")
    assert _textos(de_sin)[1] == ("Disponible para recogida", True, True)


def test_mis_pedidos_en_paginas_y_solo_los_mios(puesto):
    c = puesto.socio("ana")
    puesto.socio("eva")
    campana = puesto.campana()
    articulos = [puesto.articulo(campana, f"Artículo {n}") for n in range(5)]
    mios = [puesto.pedido("ana", a) for a in articulos]
    puesto.pedido("eva", articulos[0])
    assert [p["id"] for p in puesto.mis_pedidos("ana")] == mios[::-1]
    r = c.get(PEDIDOS, params={"limite": 2, "desplazamiento": 2}).json()
    assert ([p["id"] for p in r["pedidos"]], r["total"]) == ([mios[2], mios[1]], 5)
    assert c.get(PEDIDOS, params={"limite": 101}).status_code == 400
    p = puesto.mis_pedidos("ana")[0]
    assert set(p) == {
        "id",
        "articulo",
        "articulo_id",
        "foto",
        "variante",
        "modalidad",
        "precio_centimos",
        "estado",
        "estado_texto",
        "pasos",
        "campana",
        "recogida",
        "recogida_fechas",
        "condiciones",
        "creado_en",
        "anulable",
        "pago",
    }
    assert (p["foto"], p["condiciones"], p["articulo_id"]) == (FOTO, CONDICIONES, articulos[4])


def test_quien_ya_no_es_socio_ve_los_suyos_y_no_puede_pedir(puesto):
    """US9: también lo que le falta por recoger."""
    puesto.socio()
    campana = puesto.campana()
    n = puesto.pedido("ana", puesto.articulo(campana))
    puesto.paso(n, "disponible")
    consultar(
        puesto.base,
        "UPDATE anualidades SET inicio = inicio - interval '2 years', "
        "fin = fin - interval '2 years'",
    )
    [p] = puesto.mis_pedidos("ana")
    assert (p["id"], p["estado"], p["recogida"]) == (n, "disponible", RECOGIDA)
    assert puesto.pedir("ana", puesto.articulo(campana, "Otro")).status_code == 403
    # Lo suyo también lo puede anular.
    assert puesto.anular("ana", n).status_code == 200


# ── Anular (P39) ─────────────────────────────────────────────────────────────────────────────


def test_anular_un_regalo_en_plazo_y_volver_a_pedirlo(puesto):
    puesto.socio()
    a = puesto.articulo(puesto.campana())
    n = puesto.pedido("ana", a)
    r = puesto.anular("ana", n)
    assert r.status_code == 200, r.text
    p = r.json()
    assert (p["estado"], p["estado_texto"], p["pasos"], p["anulable"]) == (
        "cancelado",
        "Anulado",
        [],
        False,
    )
    assert isinstance(puesto.fila(n)["cancelado_en"], datetime)
    assert puesto.acciones("pedido.anulado") == [("pedido.anulado", "cuenta", {"causa": "socio"})]
    assert _error(puesto.anular("ana", n)) == (409, pedidos.YA_ANULADO)
    otro = puesto.pedido("ana", a)
    assert otro != n
    # Es otro pedido, con su propio correo.
    assert len(correos_encolados(puesto.base, "pedido_confirmado")) == 2


def test_lo_que_no_puede_anular(puesto):
    puesto.socio()
    campana = puesto.campana()
    regalo = puesto.pedido("ana", puesto.articulo(campana))
    compra = puesto.articulo(campana, "Sudadera ficticia", precio=2500)
    n = puesto.pedido("ana", compra)
    assert _error(puesto.anular("ana", n)) == (409, pedidos.SIN_PAGAR)
    puesto.pagar(n)
    assert _error(puesto.anular("ana", n)) == (409, pedidos.ES_PAGADO)
    assert [p["anulable"] for p in puesto.mis_pedidos("ana")] == [False, True]
    # Sin plazo o con la campaña cerrada: a la organización.
    puesto.cambiar("campanas", campana, fin=en(-0.5))
    assert _error(puesto.anular("ana", regalo)) == (409, pedidos.FUERA_DE_PLAZO)
    puesto.cambiar("campanas", campana, fin=en(5))
    puesto.paso(regalo, "disponible")
    puesto.paso(regalo, "entregado")
    assert _error(puesto.anular("ana", regalo)) == (409, pedidos.YA_ENTREGADO)
    assert puesto.cerrar(campana).status_code == 200
    puesto.paso(regalo, "disponible", motivo="Era otra persona")
    assert _error(puesto.anular("ana", regalo)) == (409, pedidos.FUERA_DE_PLAZO)
    assert [p["anulable"] for p in puesto.mis_pedidos("ana")] == [False, False]


def test_uno_ajeno_responde_como_si_no_existiera(puesto):
    puesto.socio("ana")
    puesto.socio("eva")
    n = puesto.pedido("ana", puesto.articulo(puesto.campana()))
    assert _error(puesto.anular("eva", n)) == (404, pedidos.NO_ENCONTRADO)
    assert puesto.anular("eva", n).text == puesto.anular("eva", 999_999).text
    assert puesto.fila(n)["estado_economico"] == "confirmado"
