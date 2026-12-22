"""Feature 020 · US1: designar y revocar organizadores (T011; FR-001 a FR-005)."""

import pytest

from app.services.designaciones import SIN_DESIGNACION
from tests.conftest import (
    consultar,
    crear_cliente,
    crear_cuenta,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
)
from tests.salidas import QUEDADAS, acciones, cuerpo, organizador, quedada, sesion, socio
from tests.test_ventajas_concurrencia import _a_la_vez, _uno_solo

RUTA = "/api/admin/area/organizadores"


def _designar(cliente, cuenta_id):
    return escribir(cliente, "POST", RUTA, json={"cuenta_id": cuenta_id})


def _revocar(cliente, designacion_id, motivo="Ya no sale con nosotros"):
    return escribir(cliente, "POST", f"{RUTA}/{designacion_id}/revocar", json={"motivo": motivo})


@pytest.mark.parametrize("es_socia", [True, False])
def test_designar_a_una_cuenta_activa_y_verificada(cliente_admin, base_con_admin, es_socia):
    """La cuota no cuenta (FR-003)."""
    ana = (socio if es_socia else crear_cuenta)(base_con_admin, "ana@example.test")
    with sesion(base_con_admin, "ana@example.test") as c:
        assert c.get("/api/area/yo").json()["organizador"] is False
        r = _designar(cliente_admin, ana)
        assert r.status_code == 201, r.text
        assert c.get("/api/area/yo").json()["organizador"] is True
        assert c.get(QUEDADAS).json()["organizador"] is True
    d = r.json()
    assert d["cuenta"]["id"] == ana and d["cuenta"]["correo"] == "ana@example.test"
    assert (d["concedida_por"], d["revocada_en"], d["motivo"]) == ("admin", None, None)
    assert acciones(base_con_admin) == [("organizador.designado", "administrador", None, {})]
    assert consultar(base_con_admin, "SELECT count(*) FROM correos") == [(0,)]  # FR-005


def test_no_se_designa_dos_veces(cliente_admin, base_con_admin):
    ana = crear_cuenta(base_con_admin)
    assert _designar(cliente_admin, ana).status_code == 201
    r = _designar(cliente_admin, ana)
    assert (r.status_code, r.json()) == (409, {"error": "Esa cuenta ya puede organizar quedadas."})
    assert consultar(base_con_admin, "SELECT count(*) FROM designaciones_organizador") == [(1,)]


@pytest.mark.parametrize(
    ("cuenta", "mensaje"),
    [
        ({"verificada": False}, "Esa cuenta aún no ha confirmado su correo."),
        ({"estado": "suspendida"}, "Solo se puede designar a una cuenta activa."),
        ({"estado": "baja"}, "Solo se puede designar a una cuenta activa."),
    ],
)
def test_a_quien_no_se_puede_designar(cliente_admin, base_con_admin, cuenta, mensaje):
    r = _designar(cliente_admin, crear_cuenta(base_con_admin, **cuenta))
    assert (r.status_code, r.json()) == (409, {"error": mensaje})
    assert acciones(base_con_admin) == []


def test_cuenta_invitada_o_inexistente(cliente_admin, base_con_admin):
    r = escribir(
        cliente_admin,
        "POST",
        "/api/admin/area/cuentas/invitar",
        json={"nombre": "Eva", "apellidos": "Ficticia", "correo": "eva@example.test"},
    )
    assert r.status_code == 201, r.text
    [(eva,)] = consultar(base_con_admin, "SELECT id FROM cuentas")
    assert _designar(cliente_admin, eva).status_code == 409
    assert _designar(cliente_admin, 999).status_code == 404
    r = _designar(cliente_admin, "1")
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «cuenta»."})


def test_revocar_surte_efecto_en_la_siguiente_peticion(cliente_admin, base_con_admin):
    """Sin cerrar la sesión; sus quedadas siguen publicadas (FR-003, FR-004)."""
    olga = organizador(base_con_admin)
    q = quedada(base_con_admin, olga)
    [d] = cliente_admin.get(RUTA).json()["elementos"]
    assert d["proximas"] == 1
    with sesion(base_con_admin, "olga@example.test") as c:
        assert c.get(f"{QUEDADAS}/{q}").json()["organizo"] is True
        r = _revocar(cliente_admin, d["id"])
        assert r.status_code == 200, r.text
        assert c.get("/api/area/yo").json()["organizador"] is False
        assert c.get(f"{QUEDADAS}/{q}").status_code == 404  # no es socia
        r = escribir_cuenta(c, "POST", QUEDADAS, json=cuerpo())
        assert (r.status_code, r.json()) == (403, {"error": SIN_DESIGNACION})
    assert consultar(base_con_admin, "SELECT estado, version FROM quedadas") == [("publicada", 1)]
    assert acciones(base_con_admin)[-1] == (
        "organizador.revocado",
        "administrador",
        "Ya no sale con nosotros",
        {},
    )
    r = _revocar(cliente_admin, d["id"])
    assert r.status_code == 409


@pytest.mark.parametrize("motivo", ["", "  no ", "x" * 501, None])
def test_revocar_exige_un_motivo(cliente_admin, base_con_admin, motivo):
    organizador(base_con_admin)
    [d] = cliente_admin.get(RUTA).json()["elementos"]
    r = _revocar(cliente_admin, d["id"], motivo)
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «motivo»."})
    assert cliente_admin.get(RUTA).json()["total"] == 1
    assert _revocar(cliente_admin, 999).status_code == 404


def test_historial_y_volver_a_designar(cliente_admin, base_con_admin):
    olga = organizador(base_con_admin)
    q = quedada(base_con_admin, olga)
    [d] = cliente_admin.get(RUTA).json()["elementos"]
    _revocar(cliente_admin, d["id"], "Un descanso")
    assert cliente_admin.get(RUTA).json()["elementos"] == []
    [vieja] = cliente_admin.get(RUTA, params={"estado": "revocadas"}).json()["elementos"]
    assert (vieja["revocada_por"], vieja["motivo"]) == ("admin", "Un descanso")
    assert _designar(cliente_admin, olga).status_code == 201
    with sesion(base_con_admin, "olga@example.test") as c:  # recupera lo que creó (US1.6)
        assert c.get(f"{QUEDADAS}/{q}").json()["editable"] is True
    pagina = cliente_admin.get(RUTA, params={"estado": "revocadas", "limite": 1}).json()
    assert (pagina["total"], len(pagina["elementos"])) == (1, 1)
    assert cliente_admin.get(RUTA, params={"estado": "otras"}).status_code == 400


def test_con_la_cuenta_suspendida_deja_de_organizar(cliente_admin, base_con_admin):
    """Sigue designada, pero sus quedadas necesitan al panel (R5)."""
    olga = organizador(base_con_admin)
    quedada(base_con_admin, olga)
    consultar(base_con_admin, "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now()")
    [d] = cliente_admin.get(RUTA).json()["elementos"]
    assert d["cuenta"]["estado"] == "suspendida"
    [q] = cliente_admin.get("/api/admin/area/quedadas").json()["elementos"]
    assert q["organizador"]["vigente"] is False


def test_dos_designaciones_y_dos_revocaciones_a_la_vez(base_con_admin):
    from app.services import designaciones

    ana = crear_cuenta(base_con_admin)
    [(admin,)] = consultar(base_con_admin, "SELECT id FROM administradores")
    for _ in range(5):
        _uno_solo(
            _a_la_vez(base_con_admin, *[lambda db: designaciones.designar(db, ana, admin)] * 2)
        )
        [(d,)] = consultar(
            base_con_admin,
            "SELECT id FROM designaciones_organizador WHERE revocada_en IS NULL",
        )
        _uno_solo(
            _a_la_vez(
                base_con_admin,
                *[lambda db, d=d: designaciones.revocar(db, d, admin, "Fin de la prueba")] * 2,
            )
        )


def test_permisos(cliente_admin, base_con_admin):
    crear_cuenta(base_con_admin)
    sin_csrf = cliente_admin.post(RUTA, json={"cuenta_id": 1})
    assert sin_csrf.status_code == 403
    with crear_cliente(base_con_admin) as c:
        assert c.get(RUTA).status_code == 401
        entrar_cuenta(c)
        assert c.get(RUTA).status_code == 401  # la sesión de corredor no abre el panel
    with crear_cliente(base_con_admin, area_activa="no") as c:
        assert c.get(RUTA).status_code == 404
