"""Feature 019 · US9 y privacidad: la web no cambia y nada sale de su cuenta (T045)."""

import logging

import pytest

from app.services import vinculos
from tests.conftest import (
    consultar,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
)
from tests.corredores import CLASE, abrir, admin_de, clasificar, en_sesion, fila_de, pedir, vincular

COMENTARIO = "COMENTARIO-RESERVADO"
RESPUESTA = "RESPUESTA-RESERVADA"
PREGUNTA = "PREGUNTA-RESERVADA"
NOTA = "NOTA-RESERVADA"
MOTIVO = "MOTIVO-RESERVADO"
TEXTOS = (COMENTARIO, RESPUESTA, PREGUNTA, NOTA, MOTIVO)

CORREDOR = [
    ("GET", "/api/area/pasaporte/opciones", None),
    ("GET", "/api/area/yo/pasaporte", None),
    ("GET", "/api/area/yo/vinculos", None),
    ("POST", "/api/area/yo/vinculos", {"clasificacion": CLASE, "dorsal": "101"}),
    ("POST", "/api/area/yo/vinculos/1/respuesta", {"respuesta": "x", "version": 1}),
    ("GET", "/api/area/yo/participaciones/1/diploma", None),
]
PANEL = [
    ("GET", "/api/admin/area/vinculos", None),
    ("GET", "/api/admin/area/vinculos/1", None),
    ("GET", "/api/admin/area/vinculos/1/filas?q=a", None),
    (
        "PATCH",
        "/api/admin/area/vinculos/1",
        {"decision": "rechazar", "motivo": "No.", "version": 1},
    ),
    ("GET", "/api/admin/area/vinculos-resultado", None),
    (
        "POST",
        "/api/admin/area/vinculos-resultado/1/confirmar",
        {"resultado_id": 1, "evidencia": True, "version": 1},
    ),
    ("POST", "/api/admin/area/vinculos-resultado/1/retirar", {"motivo": "No.", "version": 1}),
]


@pytest.fixture
def base(base_importada):
    clasificar(base_importada)
    abrir(base_importada)
    return base_importada


@pytest.fixture
def expediente(base) -> str:
    """De Eva: una vinculación (1) y una solicitud con aclaración, respuesta y nota (2)."""
    eva = crear_cuenta(base, "eva@example.test", nombre="Eva", apellidos="Reservada")
    vincular(base, eva, "101")
    otra = clasificar(base, slug="speed-14k")
    pedida, admin = pedir(base, eva, "102", otra, COMENTARIO), admin_de(base)
    en_sesion(base, lambda db: vinculos.pedir_aclaracion(db, pedida, 1, admin, PREGUNTA, NOTA))
    en_sesion(base, lambda db: vinculos.responder(db, eva, pedida, RESPUESTA, 2))
    return base


def _enviar(c, escribir_con, peticion):
    metodo, ruta, cuerpo = peticion
    return c.get(ruta) if metodo == "GET" else escribir_con(c, metodo, ruta, json=cuerpo)


def _sin_datos(texto: str) -> None:
    for dato in (*TEXTOS, "Reservada", "eva@example.test"):
        assert dato not in texto


# ── La web pública (FR-042, SC-008) ──────────────────────────────────────────────────────────


def _publico(c) -> dict[str, dict]:
    rutas = (
        "/api/content",
        "/api/content?admin=1",
        f"/api/clasificaciones/{CLASE}/participantes",
        f"/api/clasificaciones/{CLASE}/participantes?q=ana&categoria=Senior",
    )
    return {ruta: c.get(ruta).json() for ruta in rutas}


def test_la_web_no_cambia_con_vinculaciones(base, admin_importado):
    ana = crear_cuenta(base)
    with crear_cliente(base, ip="203.0.113.30") as visitante:
        antes, antes_panel = _publico(visitante), _publico(admin_importado)
        pedida = pedir(base, ana, "101", comentario=COMENTARIO)
        assert (_publico(visitante), _publico(admin_importado)) == (antes, antes_panel)
        r = escribir(
            admin_importado,
            "PATCH",
            f"/api/admin/area/vinculos/{pedida}",
            json={
                "decision": "aprobar",
                "resultado_id": fila_de(base, "101"),
                "evidencia": True,
                "version": 1,
            },
        )
        assert r.status_code == 200
        assert (_publico(visitante), _publico(admin_importado)) == (antes, antes_panel)
        r = escribir(
            admin_importado,
            "POST",
            "/api/admin/area/vinculos-resultado/1/retirar",
            json={"motivo": MOTIVO, "version": 1},
        )
        assert r.status_code == 200
        assert (_publico(visitante), _publico(admin_importado)) == (antes, antes_panel)


# ── Otra cuenta, sin sesión o con la equivocada (FR-044, SC-007) ─────────────────────────────


def test_otra_cuenta_no_ve_nada_suyo(expediente):
    crear_cuenta(expediente)
    with crear_cliente(expediente, ip="203.0.113.20") as c:
        assert entrar_cuenta(c).status_code == 200
        for peticion in CORREDOR:
            _sin_datos(_enviar(c, escribir_cuenta, peticion).text)
        for solicitud in (1, 2):
            r = escribir_cuenta(
                c,
                "POST",
                f"/api/area/yo/vinculos/{solicitud}/respuesta",
                json={"respuesta": "Hola", "version": 3},
            )
            assert r.status_code == 404
        assert c.get("/api/area/yo/participaciones/1/diploma").status_code == 404


@pytest.mark.parametrize("sesion", ["ninguna", "panel"])
def test_las_rutas_del_corredor_solo_con_su_sesion(expediente, sesion):
    with crear_cliente(expediente, ip="203.0.113.31") as c:
        if sesion == "panel":
            assert entrar(c).status_code == 200
        for peticion in CORREDOR:
            r = _enviar(c, escribir, peticion)
            assert r.status_code == 401, peticion
            _sin_datos(r.text)


@pytest.mark.parametrize("sesion", ["ninguna", "corredor"])
def test_las_rutas_del_panel_solo_con_la_suya(expediente, sesion):
    with crear_cliente(expediente, ip="203.0.113.32") as c:
        if sesion == "corredor":
            # Ni siquiera la persona dueña del expediente.
            assert entrar_cuenta(c, "eva@example.test").status_code == 200
        for peticion in PANEL:
            r = _enviar(c, escribir_cuenta, peticion)
            assert r.status_code == 401, peticion
            _sin_datos(r.text)
    assert consultar(expediente, "SELECT count(*) FROM vinculos_resultado") == [(1,)]


def test_con_el_area_apagada_no_existe_nada(expediente):
    with crear_cliente(expediente) as c:
        entrar(c)
        entrar_cuenta(c, "eva@example.test")
        cookies = dict(c.cookies)
    with crear_cliente(expediente, area_activa="no") as c:
        c.cookies.update(cookies)
        for peticion in CORREDOR:
            assert _enviar(c, escribir_cuenta, peticion).status_code == 404, peticion
        for peticion in PANEL:
            assert _enviar(c, escribir, peticion).status_code == 404, peticion


def test_nada_se_guarda_en_caches(expediente):
    with crear_cliente(expediente) as c:
        entrar(c)
        entrar_cuenta(c, "eva@example.test")
        for metodo, ruta, _ in CORREDOR + PANEL:
            if metodo == "GET":
                r = c.get(ruta)
                assert r.status_code == 200, ruta
                assert "no-store" in r.headers["cache-control"], ruta


# ── Registros, auditoría y errores (FR-045) ──────────────────────────────────────────────────


def test_los_textos_privados_no_salen_de_su_sitio(base, admin_importado, caplog):
    caplog.set_level(logging.DEBUG)
    crear_cuenta(base)
    solicitud = "/api/admin/area/vinculos/1"
    with crear_cliente(base, ip="203.0.113.20") as c:
        entrar_cuenta(c)
        cuerpo = {"clasificacion": CLASE, "dorsal": "101", "comentario": COMENTARIO}
        respuestas = [
            escribir_cuenta(c, "POST", "/api/area/yo/vinculos", json={**cuerpo, "dorsal": "999"}),
            escribir_cuenta(
                c, "POST", "/api/area/yo/vinculos", json={**cuerpo, "comentario": COMENTARIO * 99}
            ),
        ]
        creada = escribir_cuenta(c, "POST", "/api/area/yo/vinculos", json=cuerpo)
        assert creada.status_code == 201
        respuestas.append(escribir_cuenta(c, "POST", "/api/area/yo/vinculos", json=cuerpo))
        decision = {"decision": "pedir_aclaracion", "motivo": PREGUNTA, "nota_interna": NOTA}
        for version, esperado in ((9, 409), (1, 200), (1, 409)):
            r = escribir(admin_importado, "PATCH", solicitud, json={**decision, "version": version})
            assert r.status_code == esperado
            if esperado != 200:
                respuestas.append(r)
        ruta = "/api/area/yo/vinculos/1/respuesta"
        for version, esperado in ((1, 409), (2, 200)):
            r = escribir_cuenta(c, "POST", ruta, json={"respuesta": RESPUESTA, "version": version})
            assert r.status_code == esperado
            if esperado != 200:
                respuestas.append(r)
        r = escribir(
            admin_importado,
            "PATCH",
            solicitud,
            json={"decision": "rechazar", "motivo": MOTIVO, "version": 3},
        )
        assert r.status_code == 200
        # Al corredor le llegan los suyos y los que se le escriben, nunca la nota.
        mio = c.get("/api/area/yo/vinculos").text
        assert all(t in mio for t in (COMENTARIO, RESPUESTA, PREGUNTA, MOTIVO)) and NOTA not in mio
    auditoria = str(consultar(base, "SELECT accion, datos::text FROM auditoria"))
    assert "vinculo.rechazado" in auditoria
    for texto in (auditoria, caplog.text, *(r.text for r in respuestas)):
        for dato in TEXTOS:
            assert dato not in texto
    assert '"101"' not in auditoria and "'101'" not in auditoria
