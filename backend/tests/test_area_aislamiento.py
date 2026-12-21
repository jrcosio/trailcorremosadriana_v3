"""Feature 013 · Conmutador del área, campo `area` del panel y configuración de producción."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from tests.conftest import (
    CORREO_CUENTA,
    PASSWORD_CUENTA,
    consultar,
    crear_cliente,
    crear_cuenta,
    csrf,
    entrar,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
)

URL = "postgresql+psycopg://trail:clave@127.0.0.1:1/trail"
PRODUCCION = {
    "database_url": URL,
    "entorno": "produccion",
    "public_origin": "https://xn--trailpeasagra-okb.com",
}
CORREO_COMPLETO = {
    "correo_transporte": "smtp",
    "smtp_host": "smtp.example.test",
    "smtp_password": "secreto-que-no-se-imprime",
    "correo_remitente": "Trail Peñasagra <no-responder@example.test>",
    "condiciones_version": "2027-01",
    # Feature 014 (FR-051): 32 caracteres o más.
    "carnet_secreto": "c" * 32,
}


@pytest.mark.parametrize(("valor", "esperado"), [("si", True), ("no", False)])
def test_session_del_panel_informa_del_area(valor, esperado):
    with crear_cliente(URL, area_activa=valor) as c:
        assert c.get("/api/session").json()["area"] is esperado


def test_produccion_con_area_apagada_no_exige_correo():
    assert Settings(**PRODUCCION).area_encendida is False


@pytest.mark.parametrize("falta", ["smtp_host", "correo_remitente", "condiciones_version"])
def test_produccion_con_area_encendida_exige_correo_y_condiciones(falta):
    ajustes = {**PRODUCCION, **CORREO_COMPLETO, "area_activa": "si"}
    ajustes[falta] = ""
    with pytest.raises(ValidationError) as error:
        Settings(**ajustes)
    texto = str(error.value)
    assert "AREA_ACTIVA=si" in texto
    # El error no muestra los valores de la configuración (contraseñas incluidas).
    assert "secreto-que-no-se-imprime" not in texto and URL not in texto


def test_produccion_con_todo_configurado_arranca():
    s = Settings(**PRODUCCION, **CORREO_COMPLETO, area_activa="si")
    assert s.area_encendida


# --- Feature 014 (T006): clave del carnet en producción (FR-051, research R21) -----------------


@pytest.mark.parametrize("secreto", ["", "c" * 31])
def test_produccion_con_area_encendida_exige_carnet_secreto_de_32(secreto):
    ajustes = {**PRODUCCION, **CORREO_COMPLETO, "area_activa": "si", "carnet_secreto": secreto}
    with pytest.raises(ValidationError) as error:
        Settings(**ajustes)
    texto = str(error.value)
    assert "CARNET_SECRETO de 32 caracteres o más" in texto
    assert secreto == "" or secreto not in texto  # sin el valor


def test_produccion_con_carnet_secreto_de_32_arranca_y_lo_usa():
    s = Settings(**PRODUCCION, **CORREO_COMPLETO, area_activa="si")
    assert s.secreto_carnet == "c" * 32


def test_produccion_con_area_apagada_no_exige_carnet_secreto_ni_usa_el_de_desarrollo():
    s = Settings(**PRODUCCION)
    assert not s.area_encendida
    with pytest.raises(RuntimeError):
        s.secreto_carnet  # noqa: B018 - la propiedad es la que falla


def test_fuera_de_produccion_sin_clave_usa_la_de_desarrollo():
    from app.core.config import SECRETO_CARNET_DESARROLLO

    assert Settings(database_url=URL).secreto_carnet == SECRETO_CARNET_DESARROLLO
    assert Settings(database_url=URL, carnet_secreto="otra").secreto_carnet == "otra"


# --- US3 (T049): sesiones de corredor y de panel separadas (FR-012, FR-013, R1) ---------------

NO_ENCONTRADO = {"error": "No encontrado."}
SIN_SESION = {"error": "Sesión no válida o caducada."}


def test_la_cookie_del_corredor_no_abre_el_panel(cliente_cuenta):
    assert "penasagra_admin" not in cliente_cuenta.cookies
    for ruta in ("/api/admin/evento", "/api/admin/inscripciones"):
        r = cliente_cuenta.get(ruta)
        assert (r.status_code, r.json()) == (401, SIN_SESION), ruta
    assert cliente_cuenta.get("/api/session").json()["authenticated"] is False
    # Con la cookie del corredor copiada en la del panel tampoco: son tablas distintas.
    cliente_cuenta.cookies.set("penasagra_admin", cliente_cuenta.cookies["penasagra_socio"])
    assert cliente_cuenta.get("/api/admin/evento").status_code == 401


def test_la_cookie_del_panel_no_abre_el_area(base_con_admin):
    with crear_cliente(base_con_admin) as c:
        assert entrar(c).status_code == 200
        r = c.get("/api/area/yo")
        assert (r.status_code, r.json()) == (401, SIN_SESION)
        assert c.get("/api/area/sesion").json()["autenticada"] is False
        c.cookies.set("penasagra_socio", c.cookies["penasagra_admin"])
        assert c.get("/api/area/yo").status_code == 401


def test_las_dos_sesiones_conviven_y_cerrar_una_conserva_la_otra(base_con_admin):
    crear_cuenta(base_con_admin)
    with crear_cliente(base_con_admin) as c:
        assert entrar(c).status_code == 200
        assert entrar_cuenta(c).status_code == 200
        assert c.get("/api/admin/evento").status_code == 200
        assert c.get("/api/area/yo").status_code == 200

        assert escribir_cuenta(c, "POST", "/api/area/sesion/cerrar").status_code == 200
        assert c.get("/api/area/yo").status_code == 401
        assert c.get("/api/admin/evento").status_code == 200

        assert entrar_cuenta(c).status_code == 200
        assert escribir(c, "POST", "/api/logout").status_code == 200
        assert c.get("/api/admin/evento").status_code == 401
        assert c.get("/api/area/yo").status_code == 200


def test_el_csrf_de_una_sesion_no_sirve_para_la_otra(base_con_admin):
    crear_cuenta(base_con_admin)
    with crear_cliente(base_con_admin) as c:
        entrar(c)
        entrar_cuenta(c)
        r = c.post("/api/area/sesion/cerrar", headers={"X-CSRF-Token": csrf(c)})
        assert r.status_code == 403
        assert c.get("/api/area/yo").status_code == 200


@pytest.mark.parametrize(
    ("ruta", "cuerpo"),
    [
        ("/api/area/sesion", {"correo": CORREO_CUENTA, "password": PASSWORD_CUENTA}),
        ("/api/area/sesion/cerrar", None),
        ("/api/area/cuentas", {}),
        ("/api/area/correo/verificar", {"token": "x"}),
        ("/api/area/correo/reenviar", {"correo": CORREO_CUENTA}),
    ],
)
@pytest.mark.parametrize("origen", [None, "https://otro.example"])
def test_las_escrituras_del_area_exigen_origin(base_con_cuenta, ruta, cuerpo, origen):
    with crear_cliente(base_con_cuenta) as c:
        cabeceras = {"Origin": origen} if origen else {}
        if origen is None:
            c.headers.pop("Origin")
        r = c.post(ruta, json=cuerpo, headers=cabeceras)
    assert (r.status_code, r.json()) == (403, {"error": "Origen no permitido."})
    assert not consultar(base_con_cuenta, "SELECT 1 FROM sesiones_cuenta")


def test_cerrar_sesion_con_csrf_equivocado_da_403(cliente_cuenta):
    r = cliente_cuenta.post("/api/area/sesion/cerrar", headers={"X-CSRF-Token": "otro"})
    assert r.status_code == 403
    assert cliente_cuenta.get("/api/area/yo").status_code == 200


def test_el_contenido_publico_y_del_panel_no_llevan_datos_del_area(base_con_admin):
    crear_cuenta(base_con_admin, correo="privado@example.test", nombre="Nombreprivado")
    with crear_cliente(base_con_admin) as c:
        entrar(c)
        for ruta in ("/api/content", "/api/content?admin=1"):
            texto = c.get(ruta).text
            for dato in ("privado@example.test", "Nombreprivado", "cuentas", "penasagra_socio"):
                assert dato not in texto, (ruta, dato)


RUTAS_AREA = [
    ("GET", "/api/area/sesion"),
    ("POST", "/api/area/sesion"),
    ("POST", "/api/area/sesion/cerrar"),
    ("GET", "/api/area/yo"),
    ("POST", "/api/area/cuentas"),
    ("POST", "/api/area/correo/verificar"),
    ("POST", "/api/area/correo/reenviar"),
    ("GET", "/api/area/ruta-que-no-existe"),
    ("GET", "/api/admin/area/cuentas"),
    ("GET", "/api/admin/area/resumen"),
]


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS_AREA)
def test_con_el_area_apagada_todo_da_404_json(base_con_cuenta, metodo, ruta):
    with crear_cliente(base_con_cuenta, area_activa="no") as c:
        r = c.request(metodo, ruta, json={})
    assert (r.status_code, r.json()) == (404, NO_ENCONTRADO)
    assert "set-cookie" not in r.headers
