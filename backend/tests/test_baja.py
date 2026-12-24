"""Feature 024 · Baja de las novedades sin iniciar sesión (T009, US4; FR-028 a FR-031, FR-037)."""

import logging
import threading

import pytest

from app.core.config import Settings
from app.core.registros import OcultarTokens, ocultar
from app.services import baja, carnets
from tests.conftest import (
    consultar,
    crear_cliente,
    crear_cuenta,
    entrar_cuenta,
    escribir_cuenta,
)
from tests.oficina import BAJA, persona
from tests.test_area_perfil import perfil

NO_VALE = {"error": "Este enlace no es válido."}
ENMASCARADA = "a***@e***.test"


@pytest.fixture
def ajustes(base_migrada) -> Settings:
    return Settings(database_url=base_migrada)


@pytest.fixture
def ana(base_migrada) -> int:
    return persona(base_migrada, "ana@example.test")


@pytest.fixture
def sin_origen(cliente):
    """Como llama un proveedor de correo: sin Origin, sin cookies y sin CSRF."""
    del cliente.headers["Origin"]
    return cliente


def _cuenta(url: str, i: int) -> tuple:
    return tuple(
        consultar(
            url,
            "SELECT acepta_comunicaciones, acepta_comunicaciones_en, version FROM cuentas"
            " WHERE id = :i",
            i=i,
        )[0]
    )


def _auditoria(url: str) -> list[tuple]:
    return [
        tuple(f)
        for f in consultar(
            url,
            "SELECT actor_tipo, actor_id, accion, entidad_id, datos FROM auditoria ORDER BY id",
        )
    ]


def test_abrir_el_enlace_no_cambia_nada(base_migrada, cliente, ajustes, ana):
    antes = _cuenta(base_migrada, ana)
    for _ in range(2):
        r = cliente.get(BAJA, params={"token": baja.codigo(ajustes, ana)})
        assert (r.status_code, r.json()) == (200, {"correo": ENMASCARADA, "recibe": True})
        assert r.headers["cache-control"] == "no-store"
    assert _cuenta(base_migrada, ana) == antes and _auditoria(base_migrada) == []


@pytest.mark.parametrize("ruta", [BAJA, f"{BAJA}/un-clic"])
def test_confirmar_la_baja_y_repetirla(base_migrada, sin_origen, ajustes, ana, ruta):
    codigo = {"token": baja.codigo(ajustes, ana)}
    # El cuerpo que manda un programa de correo (RFC 8058).
    un_clic = {"List-Unsubscribe": "One-Click"}
    r = sin_origen.post(ruta, params=codigo, data=un_clic)
    assert (r.status_code, r.json()) == (200, {"correo": ENMASCARADA, "recibe": False})
    acepta, cuando, version = _cuenta(base_migrada, ana)
    assert (acepta, version) == (False, 2) and cuando.year >= 2026
    datos = {"consentimiento": "comunicaciones", "valor": False, "origen": "enlace"}
    esperada = [("cuenta", ana, "cuenta.consentimiento", str(ana), datos)]
    assert _auditoria(base_migrada) == esperada

    for respuesta in (
        sin_origen.post(ruta, params=codigo),
        sin_origen.post(BAJA, params=codigo, data=un_clic),
        sin_origen.get(BAJA, params=codigo),
    ):
        assert respuesta.json() == {"correo": ENMASCARADA, "recibe": False}
    assert _cuenta(base_migrada, ana) == (acepta, cuando, version)
    assert _auditoria(base_migrada) == esperada


def test_el_programa_que_abre_la_cabecera_llega_a_la_pagina(cliente, ajustes, ana, base_migrada):
    codigo = baja.codigo(ajustes, ana)
    r = cliente.get(f"{BAJA}/un-clic", params={"token": codigo}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["location"] == baja.enlace(ajustes, codigo)
    assert _cuenta(base_migrada, ana)[0] is True
    # Lo que venga en el código no puede llevar a otro sitio.
    raro = cliente.get(
        f"{BAJA}/un-clic", params={"token": "x&y=//malo.test"}, follow_redirects=False
    )
    assert raro.headers["location"].endswith("/comunicaciones/baja?token=x%26y%3D%2F%2Fmalo.test")


def _codigos_malos(s: Settings, i: int) -> list[str]:
    bueno = baja.codigo(s, i)
    firma = bueno.partition(".")[2]
    otro = baja.codigo(s, i + 1).partition(".")[2]
    return [
        "prueba",
        "x",
        firma,
        f"{i}",
        f"{i}.",
        f"{i}.{otro}",  # la firma de otra cuenta
        f"{i + 1}.{firma}",
        f"0{bueno}",
        f"-{bueno}",
        f"{bueno}A",
        f" {bueno}",
        f"{bueno[:-1]}{'A' if bueno[-1] != 'A' else 'B'}",
        f"{i}.{carnets.derivar_token(s.secreto_carnet, i)}",  # el QR del carnet no vale aquí
        f"99999999999.{firma}",
        baja.codigo(s, i).replace(".", "%2E"),
    ]


def test_un_enlace_alterado_se_rechaza_sin_mirar_la_base(base_migrada, cliente, ajustes, ana):
    for codigo in _codigos_malos(ajustes, ana):
        for r in (
            cliente.get(BAJA, params={"token": codigo}),
            cliente.post(BAJA, params={"token": codigo}),
            cliente.post(f"{BAJA}/un-clic", params={"token": codigo}),
        ):
            assert (r.status_code, r.json()) == (404, NO_VALE), codigo
    assert _cuenta(base_migrada, ana)[0] is True
    for malo in ({}, {"token": "x" * 101}):
        r = cliente.post(BAJA, params=malo)
        assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «enlace»."})


def test_con_otra_clave_los_enlaces_anteriores_no_valen(base_migrada, ajustes, ana):
    codigo = baja.codigo(ajustes, ana)
    with crear_cliente(base_migrada, carnet_secreto="otra-clave-de-pruebas-de-32-caracteres") as c:
        assert c.get(BAJA, params={"token": codigo}).status_code == 404


def test_el_codigo_de_baja_no_vale_como_carnet(cliente, ajustes, ana):
    firma = baja.codigo(ajustes, ana).partition(".")[2]
    assert cliente.get(f"/api/area/verificar/{firma}").json()["resultado"] == "no_activo"


def test_una_cuenta_que_ya_no_existe_no_dice_nada(base_migrada, cliente, ajustes, ana):
    nunca = {"token": baja.codigo(ajustes, 999_999)}
    consultar(
        base_migrada,
        "UPDATE cuentas SET estado = 'baja', nombre = '', apellidos = '', baja_en = now()",
    )
    for codigo in ({"token": baja.codigo(ajustes, ana)}, nunca):
        for r in (cliente.get(BAJA, params=codigo), cliente.post(BAJA, params=codigo)):
            assert (r.status_code, r.json()) == (200, {"correo": None, "recibe": False})
    assert _auditoria(base_migrada) == []


@pytest.mark.parametrize("situacion", [{"estado": "suspendida"}, {"verificada": False}])
def test_tambien_sin_poder_entrar(base_migrada, cliente, ajustes, situacion):
    i = persona(base_migrada, "ana@example.test", **situacion)
    r = cliente.post(BAJA, params={"token": baja.codigo(ajustes, i)})
    assert r.json() == {"correo": ENMASCARADA, "recibe": False}
    assert _cuenta(base_migrada, i)[0] is False


def test_una_pestana_del_perfil_de_antes_no_la_deshace(base_migrada, ajustes):
    i = crear_cuenta(base_migrada)
    with crear_cliente(base_migrada) as c:
        assert entrar_cuenta(c).status_code == 200
        marcar = perfil(acepta_comunicaciones=True)
        r = escribir_cuenta(c, "PATCH", "/api/area/yo/perfil", json=marcar)
        assert r.json()["perfil"]["version"] == 2
        c.post(BAJA, params={"token": baja.codigo(ajustes, i)})
        # La pestaña sigue con la casilla marcada y la versión 2.
        r = escribir_cuenta(c, "PATCH", "/api/area/yo/perfil", json={**marcar, "version": 2})
        assert r.status_code == 409
        assert _cuenta(base_migrada, i)[0] is False
        # Y sigue siendo su decisión: puede volver a marcarla.
        r = escribir_cuenta(c, "PATCH", "/api/area/yo/perfil", json={**marcar, "version": 3})
        assert r.status_code == 200
        assert c.get(BAJA, params={"token": baja.codigo(ajustes, i)}).json()["recibe"] is True


def test_dos_bajas_a_la_vez(base_migrada, ajustes, ana):
    codigo = {"token": baja.codigo(ajustes, ana)}
    respuestas = []
    with crear_cliente(base_migrada) as c:
        hilos = [
            threading.Thread(target=lambda: respuestas.append(c.post(BAJA, params=codigo)))
            for _ in range(4)
        ]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
    assert [r.status_code for r in respuestas] == [200] * 4
    assert _cuenta(base_migrada, ana)[2] == 2 and len(_auditoria(base_migrada)) == 1


def test_con_el_area_apagada_no_existe(base_migrada, ajustes, ana):
    codigo = {"token": baja.codigo(ajustes, ana)}
    with crear_cliente(base_migrada, area_activa="no") as c:
        for r in (
            c.get(BAJA, params=codigo),
            c.post(BAJA, params=codigo),
            c.get(f"{BAJA}/un-clic", params=codigo, follow_redirects=False),
            c.post(f"{BAJA}/un-clic", params=codigo),
        ):
            assert (r.status_code, r.json()) == (404, {"error": "No encontrado."})


@pytest.mark.parametrize(
    ("correo", "visible"),
    [
        ("ana@example.test", "a***@e***.test"),
        ("a@b.es", "a***@b***.es"),
        ("ana.garcia+x@correo.ejemplo.com", "a***@c***.com"),
        ("ñu@xn--trailpeasagra-okb.com", "ñ***@x***.com"),
    ],
)
def test_direccion_enmascarada(correo, visible):
    assert baja.enmascarar(correo) == visible


def test_el_codigo_no_llega_a_ningun_registro(ajustes, ana):
    codigo = baja.codigo(ajustes, ana)
    linea = f'"POST {BAJA}/un-clic?token={codigo} HTTP/1.1" 200'
    assert ocultar(linea) == f'"POST {BAJA}/un-clic?token=… HTTP/1.1" 200'
    assert ocultar(f"/x?a=1&token={codigo}&q=ana@example.test&b=2") == "/x?a=1&token=…&q=…&b=2"
    # Como lo escribe uvicorn, con la dirección en los argumentos.
    registro = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s"', ("x", "POST", linea), None
    )
    assert OcultarTokens().filter(registro) is True
    assert codigo not in registro.getMessage()


def test_los_enlaces_usan_el_dominio_publico(base_migrada):
    s = Settings(database_url=base_migrada, public_origin="https://trailpeñasagra.com")
    codigo = baja.codigo(s, 7)
    base = "https://xn--trailpeasagra-okb.com"
    assert baja.enlace(s, codigo) == f"{base}/area-penasagra/comunicaciones/baja?token={codigo}"
    assert baja.enlace_un_clic(s, codigo) == f"{base}{BAJA}/un-clic?token={codigo}"
    assert baja.enlace_un_clic(s, codigo).isascii()
