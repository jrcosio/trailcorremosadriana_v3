"""Feature 014 · US7: configurar los planes desde el panel (FR-037–FR-040, research R14).

Exactamente dos planes, Base y Colaborador, sin alta ni borrado. El PATCH edita nombre,
descripción, importe, visibilidad y renovación manual con control de versión (409); la
renovación automática, la moneda, el código y el precio recurrente no se aceptan (400 nombrando
el campo). El precio de pago único se edita desde la 015 con su formato y su comprobación en
Stripe (US9, research R14; las pruebas de la comprobación están en `test_pagos_configuracion`).
Cambiar el importe no toca las anualidades ya registradas. Sin pagos configurados ningún plan es
contratable en línea; las reglas de la 015 (R14) dan el motivo.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.services.errores import CONFLICTO_VERSION
from tests.conftest import (
    conceder,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
)

PLANES = "/api/admin/area/planes"
SIN_SESION = {"error": "Sesión no válida o caducada."}


@pytest.fixture
def base(base_migrada: str) -> str:
    crear_admin(base_migrada)
    crear_cuenta(base_migrada)
    return base_migrada


@pytest.fixture
def admin(base: str) -> Iterator[TestClient]:
    with crear_cliente(base) as c:
        assert entrar(c).status_code == 200
        yield c


def plan_id(base: str, codigo: str = "base") -> int:
    return consultar(base, "SELECT id FROM planes_socio WHERE codigo = :c", c=codigo)[0][0]


def guardar(admin: TestClient, pid: int, **cambios):
    return escribir(admin, "PATCH", f"{PLANES}/{pid}", json=cambios)


def auditorias(base: str) -> list[tuple]:
    return consultar(
        base,
        "SELECT actor_tipo, entidad, entidad_id, datos FROM auditoria "
        "WHERE accion = 'plan.actualizado' ORDER BY id",
    )


# ── Lectura ──────────────────────────────────────────────────────────────────────────────


def test_hay_exactamente_dos_planes_en_orden(admin):
    r = admin.get(PLANES)
    assert r.status_code == 200, r.text
    planes = r.json()["planes"]
    assert [(p["codigo"], p["nombre"]) for p in planes] == [
        ("base", "Base"),
        ("colaborador", "Colaborador"),
    ]
    for p in planes:
        assert p["importe_centimos"] is None
        assert p["moneda"] == "EUR"
        assert (p["visible"], p["renovacion_manual"], p["renovacion_automatica"]) == (
            True,
            True,
            False,
        )
        assert (p["stripe_price_unico"], p["stripe_price_recurrente"]) == (None, None)
        assert (p["contratable"], p["motivo_no_contratable"]) == (
            False,
            "Importe pendiente de aprobación.",
        )
        assert p["version"] == 1


def test_un_plan_por_su_id(base, admin):
    pid = plan_id(base, "colaborador")
    r = admin.get(f"{PLANES}/{pid}")
    assert (r.status_code, r.json()["codigo"]) == (200, "colaborador")
    r = admin.get(f"{PLANES}/999999")
    assert (r.status_code, r.json()) == (404, {"error": "El plan no existe."})


@pytest.mark.parametrize("metodo", ["POST", "DELETE", "PUT"])
def test_no_se_crean_ni_se_borran_planes(base, admin, metodo):
    ruta = PLANES if metodo == "POST" else f"{PLANES}/{plan_id(base)}"
    r = escribir(admin, metodo, ruta, json={"codigo": "otro", "nombre": "Otro"})
    assert r.status_code == 405
    assert consultar(base, "SELECT count(*) FROM planes_socio")[0][0] == 2


# ── Edición ──────────────────────────────────────────────────────────────────────────────


def test_guardar_cambia_el_plan_sube_la_version_y_audita_los_cambios(base, admin):
    pid = plan_id(base)
    r = guardar(
        admin,
        pid,
        nombre="  Base anual  ",
        descripcion="Cuota básica de la asociación.",
        importe_centimos=2000,
        visible=True,
        renovacion_manual=False,
        version=1,
    )
    assert r.status_code == 200, r.text
    plan = r.json()
    assert (plan["nombre"], plan["descripcion"], plan["importe_centimos"]) == (
        "Base anual",
        "Cuota básica de la asociación.",
        2000,
    )
    assert (plan["renovacion_manual"], plan["version"]) == (False, 2)
    # Sin renovación manual la modalidad no se puede contratar (feature 015, R14).
    assert (plan["contratable"], plan["motivo_no_contratable"]) == (
        False,
        "Esta modalidad no está disponible.",
    )
    assert admin.get(f"{PLANES}/{pid}").json()["version"] == 2
    [(actor, entidad, entidad_id, datos)] = auditorias(base)
    assert (actor, entidad, entidad_id) == ("administrador", "plan", str(pid))
    # Solo lo que cambió, con el valor anterior y el nuevo; `visible` no cambió.
    assert datos == {
        "codigo": "base",
        "cambios": {
            "nombre": ["Base", "Base anual"],
            "descripcion": ["", "Cuota básica de la asociación."],
            "importe_centimos": [None, 2000],
            "renovacion_manual": [True, False],
        },
    }


def test_guardar_solo_algunos_campos_y_volver_a_sin_importe(base, admin):
    pid = plan_id(base)
    assert guardar(admin, pid, importe_centimos=3000, version=1).json()["importe_centimos"] == 3000
    r = guardar(admin, pid, importe_centimos=None, version=2)
    assert r.status_code == 200, r.text
    assert (r.json()["importe_centimos"], r.json()["nombre"], r.json()["version"]) == (
        None,
        "Base",
        3,
    )
    assert r.json()["motivo_no_contratable"] == "Importe pendiente de aprobación."


def test_guardar_sin_cambios_no_sube_la_version_ni_audita(base, admin):
    pid = plan_id(base)
    r = guardar(admin, pid, nombre="Base", visible=True, version=1)
    assert (r.status_code, r.json()["version"]) == (200, 1)
    assert auditorias(base) == []


def test_una_version_vieja_da_409_sin_sobrescribir(base, admin):
    pid = plan_id(base)
    assert guardar(admin, pid, importe_centimos=2000, version=1).status_code == 200
    r = guardar(admin, pid, importe_centimos=9900, nombre="Pisado", version=1)
    assert (r.status_code, r.json()) == (409, {"error": CONFLICTO_VERSION})
    fila = consultar(
        base, "SELECT importe_centimos, nombre, version FROM planes_socio WHERE id = :i", i=pid
    )
    assert fila == [(2000, "Base", 2)]
    assert len(auditorias(base)) == 1


@pytest.mark.parametrize(
    ("cambios", "campo"),
    [
        # Campos que no se editan (FR-038).
        ({"codigo": "otro"}, "código"),
        ({"moneda": "USD"}, "moneda"),
        # La automática y su precio se editan desde la 016, con su tipo y su formato.
        ({"renovacion_automatica": "sí"}, "renovación automática"),
        ({"stripe_price_recurrente": "prod_y"}, "referencia de precio recurrente"),
        # El precio único sí se edita desde la 015 (US9, R14), pero con su formato.
        ({"stripe_price_unico": "prod_x"}, "referencia de precio único"),
        ({"stripe_price_unico": "price_x "}, "referencia de precio único"),
        ({"stripe_price_unico": "price_"}, "referencia de precio único"),
        ({"stripe_price_unico": 7}, "referencia de precio único"),
        # Importe: nulo o entero de 1 a 100 000 000 céntimos.
        ({"importe_centimos": -100}, "importe"),
        ({"importe_centimos": 0}, "importe"),
        ({"importe_centimos": 12.5}, "importe"),
        ({"importe_centimos": "2000"}, "importe"),
        ({"importe_centimos": 100_000_001}, "importe"),
        ({"importe_centimos": True}, "importe"),
        # Textos y casillas.
        ({"nombre": ""}, "nombre"),
        ({"nombre": "   "}, "nombre"),
        ({"nombre": "x" * 61}, "nombre"),
        ({"nombre": None}, "nombre"),
        ({"descripcion": "x" * 1001}, "descripción"),
        ({"descripcion": None}, "descripción"),
        ({"visible": None}, "visibilidad"),
        ({"visible": "si"}, "visibilidad"),
        ({"renovacion_manual": 1}, "renovación manual"),
    ],
)
def test_un_dato_no_valido_da_400_nombrando_el_campo(base, admin, cambios, campo):
    pid = plan_id(base)
    r = guardar(admin, pid, version=1, **cambios)
    assert (r.status_code, r.json()) == (400, {"error": f"Revisa el campo «{campo}»."})
    fila = consultar(base, "SELECT nombre, version FROM planes_socio WHERE id = :i", i=pid)
    assert fila == [("Base", 1)]


def test_sin_version_da_400(base, admin):
    r = guardar(admin, plan_id(base), importe_centimos=2000)
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «versión»."})


def test_un_plan_que_no_existe_da_404(admin):
    r = guardar(admin, 999999, importe_centimos=2000, version=1)
    assert (r.status_code, r.json()) == (404, {"error": "El plan no existe."})


def test_guardar_sin_csrf_o_sin_origin_da_403(base, admin):
    pid = plan_id(base)
    r = admin.patch(f"{PLANES}/{pid}", json={"importe_centimos": 2000, "version": 1})
    assert r.status_code == 403
    r = escribir(
        admin,
        "PATCH",
        f"{PLANES}/{pid}",
        json={"importe_centimos": 2000, "version": 1},
        headers={"Origin": ""},
    )
    assert r.status_code == 403
    assert consultar(base, "SELECT version FROM planes_socio WHERE id = :i", i=pid) == [(1,)]


# ── Efectos fuera del plan ───────────────────────────────────────────────────────────────


def test_cambiar_el_importe_no_toca_las_anualidades(base, admin):
    cuenta = consultar(base, "SELECT id FROM cuentas")[0][0]
    conceder(base, cuenta, origen="manual", importe_centimos=1500)
    assert guardar(admin, plan_id(base), importe_centimos=4000, version=1).status_code == 200
    assert consultar(base, "SELECT importe_centimos FROM anualidades") == [(1500,)]


def test_un_plan_oculto_desaparece_del_area(base, admin):
    assert guardar(admin, plan_id(base, "colaborador"), visible=False, version=1).status_code == 200
    with crear_cliente(base, ip="203.0.113.31") as corredor:
        assert entrar_cuenta(corredor).status_code == 200
        planes = corredor.get("/api/area/planes").json()["planes"]
    assert [p["codigo"] for p in planes] == ["base"]
    # En el panel sigue estando, oculto.
    assert [p["visible"] for p in admin.get(PLANES).json()["planes"]] == [True, False]


def test_el_area_muestra_el_importe_sin_dejar_contratar(base, admin):
    guardar(admin, plan_id(base), importe_centimos=2000, descripcion="Cuota anual.", version=1)
    with crear_cliente(base, ip="203.0.113.32") as corredor:
        assert entrar_cuenta(corredor).status_code == 200
        base_area = corredor.get("/api/area/planes").json()["planes"][0]
    assert (base_area["importe_centimos"], base_area["descripcion"]) == (2000, "Cuota anual.")
    # Sin pagos configurados (feature 015, R14).
    assert (base_area["contratable"], base_area["motivo_no_contratable"]) == (
        False,
        "El alta en línea está temporalmente indisponible.",
    )


# ── Aislamiento y área apagada ───────────────────────────────────────────────────────────

RUTAS = [("GET", PLANES), ("GET", f"{PLANES}/1"), ("PATCH", f"{PLANES}/1")]


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS)
def test_una_cookie_de_corredor_no_abre_los_planes(base, metodo, ruta):
    with crear_cliente(base, ip="203.0.113.33") as corredor:
        assert entrar_cuenta(corredor).status_code == 200
        r = corredor.request(metodo, ruta, json={"importe_centimos": 2000, "version": 1})
    assert (r.status_code, r.json()) == (401, SIN_SESION)


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS)
def test_con_el_area_apagada_los_planes_dan_404(base, metodo, ruta):
    with crear_cliente(base, area_activa="no") as c:
        assert entrar(c).status_code == 200
        r = escribir(c, metodo, ruta, json={"importe_centimos": 2000, "version": 1})
    assert r.status_code == 404
