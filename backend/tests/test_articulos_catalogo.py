"""Feature 022 · US2: el catálogo del socio (T011; FR-007 a FR-009)."""

from datetime import timedelta

import pytest

from app.services import campanas
from tests.conftest import consultar, crear_cliente
from tests.corredores import en_sesion
from tests.encargos import (
    ARTICULOS,
    CAMPANAS,
    CONDICIONES,
    FECHAS,
    FOTO,
    RECOGIDA,
    TALLAS,
    en,
)


def _catalogo(c) -> list[dict]:
    r = c.get(CAMPANAS)
    assert r.status_code == 200, r.text
    return r.json()["campanas"]


def test_solo_lo_que_se_ofrece_ahora(puesto):
    c = puesto.socio()
    assert _catalogo(c) == []
    abierta = puesto.campana(titulo="Abierta", fin=en(10))
    visible = puesto.articulo(abierta)
    ocultos = [puesto.articulo(abierta, "Retirado", se_ofrece=False)]
    for valores in (
        {"estado": "borrador"},
        {"inicio": en(1)},
        {"inicio": en(-9), "fin": en(-1)},
        {"estado": "cerrada"},
    ):
        ocultos.append(puesto.articulo(puesto.campana(**valores)))
    [campana] = _catalogo(c)
    assert campana["titulo"] == "Abierta"
    assert campana["articulos"] == [
        {
            "id": visible,
            "nombre": "Pulsera ficticia",
            "foto": FOTO,
            "modalidad": "gratis",
            "precio_centimos": 0,
            "pedido": None,
        }
    ]
    assert c.get(f"{ARTICULOS}/{visible}").status_code == 200
    for oculto in (*ocultos, 999):
        r = c.get(f"{ARTICULOS}/{oculto}")
        assert (r.status_code, r.json()["error"]) == (404, campanas.YA_NO_SE_OFRECE), oculto


def test_el_instante_de_inicio_entra_y_el_de_fin_no(puesto):
    puesto.socio()
    cuenta = puesto.cuentas["ana"]
    inicio, fin = en(-5).replace(microsecond=0), en(5).replace(microsecond=0)
    puesto.articulo(puesto.campana(inicio=inicio, fin=fin))
    micro = timedelta(microseconds=1)
    for ahora, cuantos in (
        (inicio - micro, 0),
        (inicio, 1),
        (fin - micro, 1),
        (fin, 0),
    ):
        ofertas = en_sesion(puesto.base, lambda db, a=ahora: campanas.catalogo(db, cuenta, a))
        assert len(ofertas) == cuantos, ahora


def test_orden_por_fin_del_plazo_y_por_posicion(puesto):
    c = puesto.socio()
    tarde, pronto = (
        puesto.campana(titulo="Tarde", fin=en(9)),
        puesto.campana(titulo="Pronto", fin=en(2)),
    )
    puesto.articulo(tarde, "Uno")
    puesto.articulo(pronto, "Segundo", orden=2)
    puesto.articulo(pronto, "Primero", orden=1, precio=1500)
    puesto.articulo(pronto, "Tercero", orden=2)
    assert [(k["titulo"], [a["nombre"] for a in k["articulos"]]) for k in _catalogo(c)] == [
        ("Pronto", ["Primero", "Segundo", "Tercero"]),
        ("Tarde", ["Uno"]),
    ]


def test_la_ficha_dice_todo_lo_que_se_acepta(puesto):
    c = puesto.socio()
    campana = puesto.campana()
    a = puesto.articulo(
        campana, "Sudadera ficticia", precio=2500, variantes=TALLAS, descripcion="Con capucha."
    )
    d = c.get(f"{ARTICULOS}/{a}").json()
    fin = d["campana"].pop("fin")
    assert fin.endswith("Z")
    assert d == {
        "id": a,
        "nombre": "Sudadera ficticia",
        "foto": FOTO,
        "modalidad": "de_pago",
        "precio_centimos": 2500,
        "pedido": None,
        "descripcion": "Con capucha.",
        "variantes": TALLAS,
        "version": 1,
        "pagos_disponibles": True,
        "campana": {
            "titulo": "Campaña ficticia",
            "recogida": RECOGIDA,
            "recogida_fechas": FECHAS,
            "condiciones": CONDICIONES,
            "condiciones_version": 1,
        },
    }
    sin_pagos = puesto.cliente("ana", pagos_activos="no")
    assert sin_pagos.get(f"{ARTICULOS}/{a}").json()["pagos_disponibles"] is False


def test_mi_pedido_en_el_catalogo_y_el_de_nadie_mas(puesto):
    ana, eva = puesto.socio("ana"), puesto.socio("eva")
    campana = puesto.campana()
    regalo = puesto.articulo(campana)
    compra = puesto.articulo(campana, "Sudadera ficticia", precio=2500, variantes=TALLAS)
    n, m = puesto.pedido("ana", regalo), puesto.pedido("ana", compra, variante="M")

    def mios(c) -> list:
        return [a["pedido"] for a in _catalogo(c)[0]["articulos"]]

    def mio(numero, texto, variante=None):
        return {"id": numero, "estado_texto": texto, "variante": variante, "por_abrir": False}

    assert mios(ana) == [mio(n, "Reservado"), mio(m, "Pendiente de pago", "M")]
    assert ana.get(f"{ARTICULOS}/{compra}").json()["pedido"] == mio(m, "Pendiente de pago", "M")
    assert mios(eva) == [None, None]
    # Anulado o caducado, se puede volver a pedir.
    assert puesto.anular("ana", n).status_code == 200
    assert puesto.caducar(m).status_code == 200
    assert mios(ana) == [None, None]


@pytest.mark.parametrize("existe", [True, False])
def test_quien_no_es_socio_no_sabe_que_hay(puesto, existe):
    """La misma respuesta exista o no el artículo (FR-007)."""
    c = puesto.cuenta("ana")
    a = puesto.articulo(puesto.campana()) if existe else 7
    for ruta in (CAMPANAS, f"{ARTICULOS}/{a}"):
        r = c.get(ruta)
        assert r.status_code == 403
        assert "ficticia" not in r.text
    respuestas = {c.get(f"{ARTICULOS}/{i}").text for i in (a, 999)}
    assert len(respuestas) == 1


def test_la_cuota_se_comprueba_en_cada_peticion(puesto):
    c = puesto.socio()
    a = puesto.articulo(puesto.campana())
    assert c.get(f"{ARTICULOS}/{a}").status_code == 200
    consultar(
        puesto.base,
        "UPDATE anualidades SET inicio = inicio - interval '2 years', "
        "fin = fin - interval '2 years'",
    )
    assert c.get(f"{ARTICULOS}/{a}").status_code == 403
    assert c.get(CAMPANAS).status_code == 403


def test_sin_sesion_y_con_el_area_apagada(puesto):
    a = puesto.articulo(puesto.campana())
    for ruta in (CAMPANAS, f"{ARTICULOS}/{a}"):
        assert puesto.stripe.get(ruta).status_code == 401
        assert puesto.panel.get(ruta).status_code == 401
    with crear_cliente(puesto.base, area_activa="no") as apagada:
        for ruta in (CAMPANAS, f"{ARTICULOS}/{a}"):
            assert apagada.get(ruta).status_code == 404
