"""Feature 022 · quién ve y quién pide, la baja y la web pública (T030; SC-006, SC-010, FR-046)."""

import logging

import pytest

from app.pagos.pasarela import PasarelaCaida
from app.services import campanas, pagos, pedidos
from tests.conftest import (
    PASSWORD_CUENTA,
    aviso_sesion,
    cliente_pagos,
    consultar,
    correos_encolados,
    crear_cliente,
    crear_cuenta,
    csrf_cuenta,
    entrar,
    enviar_aviso,
    escribir_cuenta,
    importar_datos,
)
from tests.encargos import ARTICULOS, CAMPANAS, COMPLETADA, PANEL_PEDIDOS, PEDIDOS, TALLAS, en

SITUACIONES = {
    "borrador": {"estado": "borrador"},
    "programada": {"inicio": en(1)},
    "abierta": {},
    "terminada": {"inicio": en(-9), "fin": en(-1)},
    "cerrada": {"estado": "cerrada"},
}


def test_la_tabla_completa_de_personas_y_situaciones(puesto):
    """SC-006: seis personas por cinco situaciones: solo un socio, y solo la abierta."""
    articulos = {
        s: puesto.articulo(puesto.campana(**valores), f"RESERVADO {s}")
        for s, valores in SITUACIONES.items()
    }
    puesto.cuenta("cuenta")
    puesto.cuenta("sinverificar")
    puesto.cambiar("cuentas", puesto.cuentas["sinverificar"], correo_verificado_en=None)
    puesto.socio("antigua")
    consultar(
        puesto.base,
        "UPDATE anualidades SET inicio = inicio - interval '2 years', "
        "fin = fin - interval '2 years'",
    )
    puesto.socio("suspendida")
    puesto.cambiar(
        "cuentas", puesto.cuentas["suspendida"], estado="suspendida", suspendida_en=en(0)
    )
    puesto.socio("socia")
    esperado = {
        "nadie": (401, 401),
        "sinverificar": (403, 403),
        "cuenta": (403, 403),
        "antigua": (403, 403),
        "suspendida": (401, 401),
    }
    clientes = {**puesto.clientes, "nadie": puesto.stripe}
    for persona, (leer, pedir) in esperado.items():
        c = clientes[persona]
        catalogo = c.get(CAMPANAS)
        assert catalogo.status_code == leer and "RESERVADO" not in catalogo.text, persona
        respuestas = set()
        for situacion, a in articulos.items():
            r = c.get(f"{ARTICULOS}/{a}")
            assert r.status_code == leer, (persona, situacion)
            respuestas.add(r.text)
            r = puesto.pedir(c, a)
            assert r.status_code == pedir, (persona, situacion, r.text)
            respuestas.add(r.text)
        # No se distingue qué hay ni en qué situación está.
        assert len(respuestas) <= 2 and not any("RESERVADO" in t for t in respuestas), persona
    socia = clientes["socia"]
    for situacion, a in articulos.items():
        abierta = situacion == "abierta"
        assert socia.get(f"{ARTICULOS}/{a}").status_code == (200 if abierta else 404)
        assert puesto.pedir(socia, a).status_code == (201 if abierta else 404), situacion
    assert puesto.contar("pedidos") == 1


def test_permisos_de_todas_las_rutas_del_corredor(puesto):
    """FR-041: sesión, CSRF, Origin y área apagada."""
    ana = puesto.socio()
    a = puesto.articulo(puesto.campana())
    n = puesto.pedido("ana", a)
    escrituras = [
        ("POST", PEDIDOS, puesto.peticion(a)),
        ("POST", f"{PEDIDOS}/{n}/anular", None),
    ]
    assert puesto.stripe.get(PEDIDOS).status_code == 401
    assert puesto.panel.get(PEDIDOS).status_code == 401
    for metodo, ruta, datos in escrituras:
        assert puesto.stripe.request(metodo, ruta, json=datos).status_code == 401, ruta
        assert puesto.panel.request(metodo, ruta, json=datos).status_code == 401, ruta
        assert ana.request(metodo, ruta, json=datos).status_code == 403, ruta
        ajeno = {"Origin": "https://otro.example", "X-CSRF-Token": csrf_cuenta(ana)}
        assert ana.request(metodo, ruta, json=datos, headers=ajeno).status_code == 403, ruta
    with crear_cliente(puesto.base, area_activa="no") as apagada:
        assert apagada.get(PEDIDOS).status_code == 404
        for metodo, ruta, datos in escrituras:
            assert apagada.request(metodo, ruta, json=datos).status_code == 404, ruta
    assert puesto.fila(n)["version"] == 1


def test_un_cobro_con_el_area_apagada_no_se_pierde(puesto):
    """El aviso responde 404 (015, FR-057); Stripe lo repite y se aplica al encenderla."""
    puesto.socio()
    n = puesto.pedido("ana", puesto.articulo(puesto.campana(), precio=2500))
    sesion = puesto.completar(n)
    with cliente_pagos(puesto.base, puesto.pasarela, area_activa="no") as apagada:
        assert enviar_aviso(apagada, aviso_sesion(COMPLETADA, sesion)).status_code == 404
    assert puesto.estados() == [("pendiente_pago", None)]
    assert puesto.avisar(sesion).status_code == 200
    assert puesto.estados() == [("confirmado", "reservado")]


def test_la_web_publica_no_cambia(puesto):
    """SC-010 y FR-042."""
    importar_datos(puesto.base)
    rutas = [("/api/content", {}), ("/api/content", {"admin": 1})]
    with cliente_pagos(puesto.base, puesto.pasarela) as panel:
        entrar(panel)
        antes = [panel.get(r, params=p).content for r, p in rutas]
        puesto.socio()
        a = puesto.articulo(puesto.campana(titulo="RESERVADA"), "RESERVADO", precio=2500)
        puesto.comprado("ana", a)
        for (ruta, params), previo in zip(rutas, antes, strict=True):
            r = panel.get(ruta, params=params)
            assert (r.status_code, r.content) == (200, previo)
            assert "RESERVAD" not in r.text


def test_nada_personal_en_los_registros(puesto, caplog, monkeypatch):
    """SC-005: ni al pedir, ni con Stripe caído, ni al cerrar."""
    # Alembic desactiva los registros que ya existían al migrar la base de la prueba.
    for modulo in (campanas, pagos, pedidos):
        monkeypatch.setattr(modulo.registro, "disabled", False)
    caplog.set_level(logging.INFO)
    puesto.socio()
    c = puesto.campana()
    a = puesto.articulo(c, "Sudadera ficticia", precio=2500, variantes=TALLAS)
    puesto.pasarela.fallar("crear_sesion", PasarelaCaida("sin respuesta"))
    puesto.pedir("ana", a, variante="M")
    n = puesto.pedir("ana", a, variante="M").json()["pedido"]["id"]
    puesto.pasarela.fallar("caducar_sesion", PasarelaCaida("sin respuesta"))
    assert puesto.cerrar(c).status_code == 503
    puesto.pagar(n)
    puesto.cerrar(c)
    texto = caplog.text.lower()
    assert "sin respuesta" in texto
    for dato in ("ana@example.test", "prueba peñasagra", "sudadera"):
        assert dato not in texto


# ── Baja (FR-046, R18) ───────────────────────────────────────────────────────────────────────


def _darse_de_baja(puesto, nombre: str = "ana"):
    return escribir_cuenta(
        puesto.clientes[nombre], "POST", "/api/area/yo/baja", json={"password": PASSWORD_CUENTA}
    )


def test_la_baja_anula_lo_que_aun_no_se_ha_encargado(puesto):
    puesto.socio()
    c, cerrada = puesto.campana(), puesto.campana(titulo="Otra")
    regalo = puesto.pedido("ana", puesto.articulo(c))
    entregado = puesto.pedido("ana", puesto.articulo(c, "Ya entregado"))
    puesto.paso(entregado, "disponible")
    puesto.paso(entregado, "entregado")
    pagado = puesto.comprado("ana", puesto.articulo(c, "Pagado", precio=900))
    a_medias = puesto.pedido("ana", puesto.articulo(c, "A medias", precio=900))
    encargado = puesto.pedido("ana", puesto.articulo(cerrada))
    assert puesto.cerrar(cerrada).status_code == 200
    correos = len(correos_encolados(puesto.base))
    assert _darse_de_baja(puesto).status_code == 200
    economicos = {
        n: puesto.fila(n)["estado_economico"]
        for n in (regalo, entregado, pagado, a_medias, encargado)
    }
    assert economicos == {
        regalo: "cancelado",
        entregado: "confirmado",
        pagado: "confirmado",
        a_medias: "cancelado",
        encargado: "confirmado",
    }
    assert puesto.pasarela.sesiones[puesto.sesion(a_medias)].estado == "expired"
    causas = [d.get("causa") for _, _, d in puesto.acciones("pedido.anulado")]
    assert sorted(causas) == ["baja", "pago"]
    assert len(correos_encolados(puesto.base)) - correos <= 1  # solo el de la propia baja
    # Lo que queda, sin su nombre, y se puede seguir entregando sin escribirle.
    ficha = puesto.panel.get(f"{PANEL_PEDIDOS}/{pagado}").json()
    assert ficha["persona"]["nombre"] == "Cuenta dada de baja"
    assert "ana@" not in str(ficha)
    assert puesto.paso(pagado, "disponible").status_code == 200
    assert len(correos_encolados(puesto.base, "pedido_disponible")) == 1  # el de antes de la baja


def test_la_baja_con_stripe_caido_se_completa_igual(puesto):
    """Y si después se cobra, queda en revisión: la cuenta ya no está activa."""
    puesto.socio()
    n = puesto.pedido("ana", puesto.articulo(puesto.campana(), precio=900))
    puesto.pasarela.fallar("caducar_sesion", PasarelaCaida("sin respuesta"))
    assert _darse_de_baja(puesto).status_code == 200
    assert puesto.estados() == [("pendiente_pago", None)]
    puesto.pagar(n)
    assert [i["tipo"] for i in puesto.incidencias()] == ["cuenta_no_activa"]


def test_quien_estrena_el_correo_no_ve_los_pedidos_de_antes(puesto):
    puesto.socio()
    puesto.pedido("ana", puesto.articulo(puesto.campana()))
    assert _darse_de_baja(puesto).status_code == 200
    crear_cuenta(puesto.base, "ana@example.test", nombre="Otra")
    nueva = puesto.cliente("ana")
    assert nueva.get(PEDIDOS).json() == {"total": 0, "pedidos": []}


@pytest.mark.parametrize("ruta", [CAMPANAS, f"{ARTICULOS}/1", PEDIDOS])
def test_ninguna_respuesta_se_guarda_en_cache(puesto, ruta):
    ana = puesto.socio()
    puesto.articulo(puesto.campana())
    r = ana.get(ruta)
    assert r.status_code == 200
    assert "no-store" in r.headers.get("cache-control", "")
