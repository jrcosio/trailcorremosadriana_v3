"""Feature 019 · Quién puede usar el Pasaporte (T007 y T008; FR-001, FR-002, FR-004; R10)."""

import pytest

from tests.conftest import (
    conceder,
    consultar,
    crear_cliente,
    crear_cuenta,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
    pago_pendiente,
)
from tests.corredores import CLASE, abrir, clasificar, vincular

AJUSTES = "/api/admin/area/ajustes"


def _caducar(url: str, anualidad_id: int) -> None:
    consultar(
        url,
        "UPDATE anualidades SET inicio = inicio - interval '2 years', fin = fin - interval"
        " '2 years' WHERE id = :a",
        a=anualidad_id,
    )


def _situar(url: str, cuenta_id: int, caso: str) -> None:
    if caso == "gratuita":
        return
    if caso == "pago_sin_terminar":
        pago_pendiente(url, cuenta_id)
        return
    socio = conceder(url, cuenta_id)
    if caso == "caducada":
        _caducar(url, socio["anualidad_id"])
    elif caso == "suspendida":
        consultar(url, "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba'")


@pytest.mark.parametrize(
    ("acceso", "caso", "consulta", "solicita"),
    [
        ("cerrado", "gratuita", False, False),
        ("cerrado", "socio", False, False),
        ("cuentas", "gratuita", True, True),
        ("cuentas", "socio", True, True),
        ("socios", "gratuita", False, False),
        ("socios", "pago_sin_terminar", False, False),
        ("socios", "socio", True, True),
        ("socios", "caducada", True, False),
        ("socios", "suspendida", True, False),
    ],
)
def test_que_puede_hacer_cada_cuenta(base_importada, acceso, caso, consulta, solicita):
    url = base_importada
    clasificar(url)
    cuenta = crear_cuenta(url)
    vinculo = vincular(url, cuenta, "101")
    _situar(url, cuenta, caso)
    abrir(url, acceso)
    with crear_cliente(url) as c:
        entrar_cuenta(c)
        mio = c.get("/api/area/yo/pasaporte")
        assert mio.status_code == 200
        assert mio.json()["acceso"] == acceso
        assert (mio.json()["disponible"], mio.json()["puede_solicitar"]) == (consulta, solicita)
        # Sin acceso no viaja nada más, ni siquiera vacío (R10).
        assert ("participaciones" in mio.json()) is consulta
        esperado = 200 if consulta else 403
        assert c.get("/api/area/yo/vinculos").status_code == esperado
        assert c.get(f"/api/area/yo/participaciones/{vinculo}/diploma").status_code == esperado
        assert c.get("/api/area/pasaporte/opciones").status_code == (200 if solicita else 403)
        r = escribir_cuenta(
            c, "POST", "/api/area/yo/vinculos", json={"clasificacion": CLASE, "dorsal": "105"}
        )
        # Ya tiene esa prueba: 409 quien puede solicitar, 403 quien no.
        assert r.status_code == (409 if solicita else 403)
        respuesta = escribir_cuenta(
            c, "POST", "/api/area/yo/vinculos/1/respuesta", json={"respuesta": "Sí", "version": 1}
        )
        assert respuesta.status_code == (409 if solicita else 403)


def test_los_mensajes_dicen_por_que(base_importada):
    crear_cuenta(base_importada)
    with crear_cliente(base_importada) as c:
        entrar_cuenta(c)
        cerrado = c.get("/api/area/yo/vinculos")
        assert cerrado.json() == {"error": "El Pasaporte estará disponible próximamente."}
        abrir(base_importada, "socios")
        assert "socios" in c.get("/api/area/yo/vinculos").json()["error"]
        assert "membresía activa" in c.get("/api/area/pasaporte/opciones").json()["error"]


def test_sesion_y_yo_dicen_si_esta_abierto(base_importada):
    crear_cuenta(base_importada)
    with crear_cliente(base_importada) as c:
        assert c.get("/api/area/sesion").json()["modulos"]["pasaporte"] == "cerrado"
        entrar_cuenta(c)
        assert c.get("/api/area/sesion").json()["modulos"]["pasaporte"] == "cerrado"
        assert c.get("/api/area/yo").json()["pasaporte"] == {"abierto": False, "por_responder": 0}
        for acceso in ("cuentas", "socios"):
            abrir(base_importada, acceso)
            assert c.get("/api/area/sesion").json()["modulos"]["pasaporte"] == "abierto"
            assert c.get("/api/area/yo").json()["pasaporte"]["abierto"] is True


def test_por_responder_solo_si_puede_responder(base_importada):
    from app.services import vinculos
    from tests.corredores import admin_de, en_sesion, pedir

    url = base_importada
    clasificar(url)
    solicitud = pedir(url, crear_cuenta(url), "101")
    en_sesion(
        url, lambda db: vinculos.pedir_aclaracion(db, solicitud, 1, admin_de(url), "¿Tu club?", "")
    )
    with crear_cliente(url) as c:
        entrar_cuenta(c)
        for acceso, esperado in (("cerrado", 0), ("cuentas", 1), ("socios", 0)):
            abrir(url, acceso)
            assert c.get("/api/area/yo").json()["pasaporte"]["por_responder"] == esperado


def test_el_ajuste_se_cambia_desde_el_panel(cliente_admin, base_con_admin):
    actual = cliente_admin.get(AJUSTES).json()
    assert actual["pasaporte_acceso"] == "cerrado"
    r = escribir(
        cliente_admin,
        "PATCH",
        AJUSTES,
        json={"pasaporte_acceso": "cuentas", "version": actual["version"]},
    )
    assert r.status_code == 200
    assert r.json()["pasaporte_acceso"] == "cuentas" and r.json()["version"] == 2
    # Los demás ajustes no se tocan y el cambio queda auditado (FR-004).
    assert r.json()["dias_aviso"] == actual["dias_aviso"]
    [(accion, datos)] = consultar(base_con_admin, "SELECT accion, datos FROM auditoria")
    assert accion == "ajustes.modificados"
    assert datos == {"cambios": {"pasaporte_acceso": ["cerrado", "cuentas"]}}
    # La consulta siguiente ya lo ve.
    with crear_cliente(base_con_admin) as c:
        assert c.get("/api/area/sesion").json()["modulos"]["pasaporte"] == "abierto"


@pytest.mark.parametrize("valor", ["abierto", "", None, 1, True])
def test_el_ajuste_rechaza_otros_valores(cliente_admin, valor):
    r = escribir(cliente_admin, "PATCH", AJUSTES, json={"pasaporte_acceso": valor, "version": 1})
    assert r.status_code == 400
    assert r.json() == {"error": "Revisa el campo «acceso al Pasaporte»."}
    assert cliente_admin.get(AJUSTES).json()["version"] == 1
