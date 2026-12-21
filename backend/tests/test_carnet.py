"""Feature 014 · El carnet en el área del corredor (US2, FR-017–FR-023, research R8 y R11).

`GET /api/area/yo` lleva la membresía calculada en la petición; `GET /api/area/yo/carnet` solo
responde al socio vigente y devuelve el QR como trazado SVG, que codifica únicamente la dirección
del verificador. `GET /api/area/planes` enseña las modalidades sin referencias de precio y sin
ningún importe inventado. La cookie del panel no abre ninguna de estas rutas.
"""

import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.services.carnets import derivar_token, trazado_qr, url_verificador
from app.services.fechas import a_iso
from tests.conftest import (
    CORREO_CUENTA,
    ORIGEN,
    conceder,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    secreto_de_pruebas,
    socio_vigente,
    token_carnet,
)

CARNET = "/api/area/yo/carnet"
PLANES = "/api/area/planes"
SIN_MEMBRESIA = {"error": "No tienes una membresía activa."}
OTRO_SECRETO = "otra-clave-del-carnet-de-pruebas-de-32-caracteres"
CLAVES_CARNET = {
    "numero",
    "nombre",
    "apellidos",
    "plan",
    "estado",
    "vigente_hasta",
    "emitido_en",
    "qr",
}
CLAVES_PLAN = {
    "codigo",
    "nombre",
    "descripcion",
    "importe_centimos",
    "moneda",
    "renovacion_manual",
    "renovacion_automatica",
    "contratable",
    "motivo_no_contratable",
}


@pytest.fixture
def corredor(base_migrada: str) -> Iterator[Callable[..., TestClient]]:
    """Abre clientes con la sesión de corredor iniciada y los cierra al terminar la prueba."""
    with ExitStack() as pila:

        def abrir(correo: str = CORREO_CUENTA, **ajustes) -> TestClient:
            c = pila.enter_context(crear_cliente(base_migrada, ip="203.0.113.20", **ajustes))
            r = entrar_cuenta(c, correo)
            assert r.status_code == 200, r.text
            return c

        yield abrir


def fin_de(base: str, anualidad_id: int) -> datetime:
    return consultar(base, "SELECT fin FROM anualidades WHERE id = :a", a=anualidad_id)[0][0]


# ── GET /api/area/yo: el bloque membresia ────────────────────────────────────────────────


def test_yo_de_socio_vigente(base_migrada: str, corredor: Callable[..., TestClient]) -> None:
    s = socio_vigente(base_migrada, origen="manual")
    c = corredor()
    m = c.get("/api/area/yo").json()["membresia"]
    assert m == {
        "estado": "activa",
        "numero": s["numero"],
        "plan": {"codigo": "base", "nombre": "Base"},
        "renovacion": "manual",
        "vigente_hasta": a_iso(fin_de(base_migrada, s["anualidad_id"])),
        "caducada_en": None,
        "pago_abierto_id": None,
    }


def test_yo_con_renovacion_encadenada_muestra_el_fin_de_la_cadena(
    base_migrada: str, corredor: Callable[..., TestClient]
) -> None:
    s = socio_vigente(base_migrada)
    segunda = conceder(base_migrada, s["cuenta_id"], plan="colaborador")
    c = corredor()
    m = c.get("/api/area/yo").json()["membresia"]
    assert m["estado"] == "activa"
    # La modalidad es la de la anualidad vigente, no la de la próxima (FR-018).
    assert m["plan"] == {"codigo": "base", "nombre": "Base"}
    assert m["vigente_hasta"] == a_iso(fin_de(base_migrada, segunda["anualidad_id"]))


def test_yo_de_membresia_caducada(base_migrada: str, corredor: Callable[..., TestClient]) -> None:
    hace = datetime.now(UTC) - timedelta(days=400)
    s = socio_vigente(base_migrada, ahora=hace)
    c = corredor()
    m = c.get("/api/area/yo").json()["membresia"]
    assert m["estado"] == "caducada"
    assert m["numero"] == s["numero"]
    assert m["vigente_hasta"] is None
    assert m["caducada_en"] == a_iso(fin_de(base_migrada, s["anualidad_id"]))


def test_yo_de_membresia_suspendida(base_migrada: str, corredor: Callable[..., TestClient]) -> None:
    s = socio_vigente(base_migrada)
    consultar(
        base_migrada,
        "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba' WHERE id = :s",
        s=s["socio_id"],
    )
    c = corredor()
    m = c.get("/api/area/yo").json()["membresia"]
    assert m["estado"] == "suspendida"
    assert m["caducada_en"] is None


# ── GET /api/area/yo/carnet ──────────────────────────────────────────────────────────────


def test_carnet_del_socio_vigente(base_migrada: str, corredor: Callable[..., TestClient]) -> None:
    s = socio_vigente(base_migrada, nombre="Ana", apellidos="Vega Ruiz")
    c = corredor()
    r = c.get(CARNET)
    assert r.status_code == 200, r.text
    carnet = r.json()
    assert set(carnet) == CLAVES_CARNET
    assert carnet["numero"] == s["numero"]
    assert (carnet["nombre"], carnet["apellidos"]) == ("Ana", "Vega Ruiz")
    assert carnet["plan"] == {"codigo": "base", "nombre": "Base"}
    assert carnet["estado"] == "activa"
    assert carnet["vigente_hasta"] == a_iso(fin_de(base_migrada, s["anualidad_id"]))
    assert carnet["emitido_en"]
    # El QR codifica solo la dirección del verificador con el token (FR-019, R11).
    token = token_carnet(base_migrada, s["socio_id"])
    ajustes = Settings(database_url=base_migrada, public_origin=ORIGEN)
    assert carnet["qr"] == trazado_qr(url_verificador(ajustes, token))
    assert url_verificador(ajustes, token) == f"{ORIGEN}/verificar/{token}"
    # Ni el correo ni el token viajan fuera del QR.
    assert CORREO_CUENTA not in r.text
    assert token not in r.text


def test_mismo_qr_en_dos_peticiones_y_dos_dispositivos(
    base_migrada: str, corredor: Callable[..., TestClient]
) -> None:
    socio_vigente(base_migrada)
    movil, ordenador = corredor(), corredor()
    primero = movil.get(CARNET).json()["qr"]
    assert movil.get(CARNET).json()["qr"] == primero
    assert ordenador.get(CARNET).json()["qr"] == primero
    assert consultar(base_migrada, "SELECT count(*) FROM carnets")[0][0] == 1


def test_carnet_sin_correo_confirmado(
    base_migrada: str, corredor: Callable[..., TestClient]
) -> None:
    """Por P22, la confirmación del correo no condiciona ser socio."""
    cuenta_id = crear_cuenta(base_migrada, verificada=False)
    conceder(base_migrada, cuenta_id)
    c = corredor()
    assert c.get(CARNET).status_code == 200


def test_carnet_403_sin_membresia(base_migrada: str, corredor: Callable[..., TestClient]) -> None:
    crear_cuenta(base_migrada)
    c = corredor()
    r = c.get(CARNET)
    assert (r.status_code, r.json()) == (403, SIN_MEMBRESIA)


def test_carnet_403_con_membresia_caducada(
    base_migrada: str, corredor: Callable[..., TestClient]
) -> None:
    socio_vigente(base_migrada, ahora=datetime.now(UTC) - timedelta(days=400))
    c = corredor()
    r = c.get(CARNET)
    assert (r.status_code, r.json()) == (403, SIN_MEMBRESIA)


def test_carnet_403_con_membresia_suspendida(
    base_migrada: str, corredor: Callable[..., TestClient]
) -> None:
    s = socio_vigente(base_migrada)
    consultar(
        base_migrada,
        "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba' WHERE id = :s",
        s=s["socio_id"],
    )
    c = corredor()
    r = c.get(CARNET)
    assert (r.status_code, r.json()) == (403, SIN_MEMBRESIA)


def test_otra_clave_regenera_el_carnet_como_accion_del_sistema(
    base_migrada: str, corredor: Callable[..., TestClient]
) -> None:
    s = socio_vigente(base_migrada)
    anterior = consultar(
        base_migrada, "SELECT id FROM carnets WHERE socio_id = :s", s=s["socio_id"]
    )
    c = corredor(carnet_secreto=OTRO_SECRETO)
    r = c.get(CARNET)
    assert r.status_code == 200, r.text
    filas = consultar(
        base_migrada,
        "SELECT id, revocado_en FROM carnets WHERE socio_id = :s ORDER BY id",
        s=s["socio_id"],
    )
    assert len(filas) == 2
    assert filas[0].id == anterior[0].id and filas[0].revocado_en is not None
    assert filas[1].revocado_en is None
    # El QR nuevo es el del token derivado con la clave nueva.
    ajustes = Settings(database_url=base_migrada, public_origin=ORIGEN)
    nuevo = derivar_token(OTRO_SECRETO, filas[1].id)
    assert r.json()["qr"] == trazado_qr(url_verificador(ajustes, nuevo))
    auditoria = consultar(
        base_migrada,
        "SELECT actor_tipo, actor_id, entidad, entidad_id, datos FROM auditoria "
        "WHERE accion = 'carnet.regenerado'",
    )
    assert len(auditoria) == 1
    a = auditoria[0]
    assert (a.actor_tipo, a.actor_id, a.entidad) == ("sistema", None, "socio")
    assert a.entidad_id == str(s["socio_id"])
    assert a.datos == {
        "carnet_anterior": filas[0].id,
        "carnet_nuevo": filas[1].id,
        "causa": "secreto",
    }
    # Una segunda petición con la misma clave ya no regenera nada.
    assert c.get(CARNET).json()["qr"] == r.json()["qr"]
    assert consultar(base_migrada, "SELECT count(*) FROM carnets")[0][0] == 2


def test_socio_vigente_sin_carnet_recibe_uno(
    base_migrada: str, corredor: Callable[..., TestClient]
) -> None:
    s = socio_vigente(base_migrada)
    consultar(
        base_migrada, "UPDATE carnets SET revocado_en = now() WHERE socio_id = :s", s=s["socio_id"]
    )
    c = corredor()
    assert c.get(CARNET).status_code == 200
    vigentes = consultar(
        base_migrada,
        "SELECT count(*) FROM carnets WHERE socio_id = :s AND revocado_en IS NULL",
        s=s["socio_id"],
    )
    assert vigentes[0][0] == 1


def test_la_clave_de_pruebas_es_la_de_desarrollo(base_migrada: str) -> None:
    assert secreto_de_pruebas(base_migrada) == Settings(database_url=base_migrada).secreto_carnet


def test_vence_en_el_instante_exacto_sin_ningun_proceso(
    base_migrada: str, corredor: Callable[..., TestClient]
) -> None:
    """US4 · SC-003: con el fin a dos segundos, todo cambia al pasar el fin; nada lo ejecuta."""
    s = socio_vigente(base_migrada)
    token = token_carnet(base_migrada, s["socio_id"])
    fin = consultar(
        base_migrada,
        "UPDATE anualidades SET fin = now() + interval '2 seconds' WHERE id = :a RETURNING fin",
        a=s["anualidad_id"],
    )[0][0]
    c = corredor()
    verificador = "/api/area/verificar/" + token
    assert c.get("/api/area/yo").json()["membresia"]["estado"] == "activa"
    assert c.get(CARNET).status_code == 200
    assert c.get(verificador).json()["resultado"] == "activo"

    time.sleep(max(0.0, (fin - datetime.now(UTC)).total_seconds()) + 0.05)
    m = c.get("/api/area/yo").json()["membresia"]
    assert (m["estado"], m["caducada_en"]) == ("caducada", a_iso(fin))
    assert (c.get(CARNET).status_code, c.get(CARNET).json()) == (403, SIN_MEMBRESIA)
    assert c.get(verificador).json() == {"resultado": "no_activo"}
    # Todo se comprobó dentro del segundo siguiente al vencimiento.
    assert datetime.now(UTC) - fin < timedelta(seconds=1)


# ── GET /api/area/planes ─────────────────────────────────────────────────────────────────


def test_planes_sin_importe_ni_referencias_de_precio(
    base_migrada: str, corredor: Callable[..., TestClient]
) -> None:
    crear_cuenta(base_migrada)
    c = corredor()
    r = c.get(PLANES)
    assert r.status_code == 200, r.text
    planes = r.json()["planes"]
    assert [p["codigo"] for p in planes] == ["base", "colaborador"]
    for p in planes:
        assert set(p) == CLAVES_PLAN
        assert p["importe_centimos"] is None
        assert p["moneda"] == "EUR"
        assert p["contratable"] is False
        assert p["motivo_no_contratable"] == "Importe pendiente de aprobación."
    assert "stripe" not in r.text


def test_planes_con_importe_siguen_sin_contratarse(
    base_migrada: str, corredor: Callable[..., TestClient]
) -> None:
    crear_cuenta(base_migrada)
    consultar(base_migrada, "UPDATE planes_socio SET importe_centimos = 2000 WHERE codigo = 'base'")
    consultar(base_migrada, "UPDATE planes_socio SET visible = false WHERE codigo = 'colaborador'")
    c = corredor()
    planes = c.get(PLANES).json()["planes"]
    assert [p["codigo"] for p in planes] == ["base"]
    assert planes[0]["importe_centimos"] == 2000
    assert planes[0]["contratable"] is False
    # Sin pagos configurados (feature 015, R14).
    assert planes[0]["motivo_no_contratable"] == "El alta en línea está temporalmente indisponible."


# ── Aislamiento y área apagada ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("ruta", [CARNET, PLANES])
def test_la_cookie_del_panel_no_abre_las_rutas(base_migrada: str, ruta: str) -> None:
    crear_admin(base_migrada)
    with crear_cliente(base_migrada) as panel:
        assert entrar(panel).status_code == 200
        assert panel.get(ruta).status_code == 401


@pytest.mark.parametrize("ruta", [CARNET, PLANES])
def test_sin_sesion_401(base_migrada: str, ruta: str) -> None:
    with crear_cliente(base_migrada) as c:
        assert c.get(ruta).status_code == 401


@pytest.mark.parametrize("ruta", [CARNET, PLANES])
def test_area_apagada_404(base_migrada: str, ruta: str) -> None:
    socio_vigente(base_migrada)
    with crear_cliente(base_migrada, area_activa="no") as c:
        assert c.get(ruta).status_code == 404
