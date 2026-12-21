"""Feature 013 · Gestión de cuentas desde el panel (US8, R17, FR-033–FR-038).

Lista paginada y búsqueda, ficha sin secretos, suspender y reactivar con motivo, reenviar la
verificación, resumen del área y registro de auditoría. Lecturas con la sesión del panel y
escrituras con Origin → sesión → CSRF; una cookie de corredor no abre nada de aquí.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from tests.conftest import (
    CORREO_CUENTA,
    consultar,
    correos_encolados,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
)

BASE = "/api/admin/area"
CUENTAS = f"{BASE}/cuentas"
CONFLICTO = {"error": "Otra persona ha modificado estos datos. Recarga la página antes de guardar."}
SIN_SESION = {"error": "Sesión no válida o caducada."}
NO_EXISTE = {"error": "La cuenta no existe."}
MOTIVO = "Uso indebido del formulario"


@pytest.fixture
def base(base_migrada: str) -> str:
    """Una base con un administrador y la cuenta verificada de Ana."""
    crear_admin(base_migrada)
    crear_cuenta(base_migrada)
    return base_migrada


@pytest.fixture
def admin(base: str) -> Iterator[TestClient]:
    with crear_cliente(base) as c:
        assert entrar(c).status_code == 200
        yield c


def id_de(base: str, correo: str = CORREO_CUENTA) -> int:
    return consultar(base, "SELECT id FROM cuentas WHERE correo = :c", c=correo)[0][0]


def accion(c: TestClient, cuenta_id: int, que: str, motivo: str = MOTIVO, version: int = 1):
    return escribir(
        c, "POST", f"{CUENTAS}/{cuenta_id}/{que}", json={"motivo": motivo, "version": version}
    )


def auditorias(base: str, accion_: str) -> list[tuple]:
    return [
        tuple(f)
        for f in consultar(
            base,
            "SELECT actor_tipo, entidad, entidad_id, motivo FROM auditoria WHERE accion = :a "
            "ORDER BY id",
            a=accion_,
        )
    ]


# ── Listado y búsqueda ─────────────────────────────────────────────────────────────────────


def test_el_listado_pagina_con_total_y_orden_estable(base, admin):
    crear_cuenta(base, correo="bea@example.test", nombre="Bea", apellidos="Gómez")
    crear_cuenta(base, correo="carlos@example.test", nombre="Carlos", apellidos="Ruiz")
    # Mismo instante de alta para las tres: el desempate por id fija el orden.
    consultar(base, "UPDATE cuentas SET creado_en = '2026-12-01T10:00:00+00'")
    ids = [f[0] for f in consultar(base, "SELECT id FROM cuentas ORDER BY id DESC")]

    r = admin.get(CUENTAS, params={"limite": 2})
    assert r.status_code == 200, r.text
    pagina = r.json()
    assert (pagina["total"], pagina["limite"], pagina["desplazamiento"]) == (3, 2, 0)
    assert [e["id"] for e in pagina["elementos"]] == ids[:2]

    siguiente = admin.get(CUENTAS, params={"limite": 2, "desplazamiento": 2}).json()
    assert [e["id"] for e in siguiente["elementos"]] == ids[2:]
    assert siguiente["total"] == 3

    elemento = pagina["elementos"][0]
    assert set(elemento) == {
        "id",
        "nombre",
        "apellidos",
        "correo",
        "estado",
        "verificada",
        "creado_en",
        "ultimo_acceso_en",
        # Feature 014 · US10 (contracts/admin-socios.openapi.yaml): campo aditivo.
        "invitacion_pendiente",
    }


def test_el_listado_va_de_la_cuenta_mas_reciente_a_la_mas_antigua(base, admin):
    crear_cuenta(base, correo="bea@example.test", nombre="Bea")
    consultar(
        base,
        "UPDATE cuentas SET creado_en = now() - interval '2 days' WHERE correo = :c",
        c="bea@example.test",
    )
    correos = [e["correo"] for e in admin.get(CUENTAS).json()["elementos"]]
    assert correos == [CORREO_CUENTA, "bea@example.test"]


@pytest.mark.parametrize(
    ("parametros", "etiqueta"),
    [
        ({"limite": 0}, "resultados por página"),
        ({"limite": 101}, "resultados por página"),
        ({"desplazamiento": -1}, "página"),
        ({"estado": "borrada"}, "estado"),
        ({"verificada": "quizá"}, "verificación"),
        ({"q": "x" * 101}, "búsqueda"),
    ],
)
def test_un_parametro_del_listado_fuera_de_rango_da_400(admin, parametros, etiqueta):
    r = admin.get(CUENTAS, params=parametros)
    assert r.status_code == 400
    assert r.json()["error"].startswith("Revisa el campo «")
    assert etiqueta in r.json()["error"]


def test_la_busqueda_mira_nombre_apellidos_y_correo_sin_distinguir_mayusculas(base, admin):
    crear_cuenta(base, correo="bea@example.test", nombre="Beatriz", apellidos="Gómez Cosío")
    crear_cuenta(base, correo="carlos@example.test", nombre="Carlos", apellidos="Ruiz")

    def buscar(q: str) -> list[str]:
        return [e["correo"] for e in admin.get(CUENTAS, params={"q": q}).json()["elementos"]]

    assert buscar("BEATRIZ") == ["bea@example.test"]
    assert buscar("cosío") == ["bea@example.test"]
    assert buscar("PEÑASAGRA") == [CORREO_CUENTA]
    assert buscar("CARLOS@EXAMPLE") == ["carlos@example.test"]
    assert buscar("  ruiz  ") == ["carlos@example.test"]
    assert sorted(buscar("example.test")) == sorted(
        [CORREO_CUENTA, "bea@example.test", "carlos@example.test"]
    )
    # Los comodines de LIKE se buscan como texto.
    assert buscar("%") == []
    assert buscar("_") == []


def test_los_filtros_de_estado_y_verificacion(base, admin):
    crear_cuenta(base, correo="bea@example.test", verificada=False)
    crear_cuenta(base, correo="carlos@example.test", estado="suspendida")

    def correos(**params) -> list[str]:
        return sorted(e["correo"] for e in admin.get(CUENTAS, params=params).json()["elementos"])

    assert correos(estado="suspendida") == ["carlos@example.test"]
    assert correos(estado="activa") == sorted([CORREO_CUENTA, "bea@example.test"])
    assert correos(verificada="false") == ["bea@example.test"]
    assert correos(verificada="true", estado="activa") == [CORREO_CUENTA]
    assert admin.get(CUENTAS, params={"estado": "baja"}).json()["total"] == 0


# ── Ficha ──────────────────────────────────────────────────────────────────────────────────


def test_la_ficha_no_lleva_secretos_y_cuenta_las_sesiones_activas(base, admin):
    cuenta_id = id_de(base)
    with crear_cliente(base, ip="203.0.113.21") as corredor:
        assert entrar_cuenta(corredor).status_code == 200
        with crear_cliente(base, ip="203.0.113.22") as otro:
            assert entrar_cuenta(otro).status_code == 200

            r = admin.get(f"{CUENTAS}/{cuenta_id}")
    assert r.status_code == 200, r.text
    ficha = r.json()
    assert ficha["sesiones_activas"] == 2
    assert ficha["correo"] == CORREO_CUENTA
    assert ficha["version"] == 1
    assert ficha["ultimas_acciones"] == []
    texto = r.text.lower()
    for secreto in ("hash", "argon", "token", "huella", "password"):
        assert secreto not in texto, secreto


def test_una_cuenta_que_no_existe_da_404(admin):
    assert (lambda r: (r.status_code, r.json()))(admin.get(f"{CUENTAS}/999999")) == (
        404,
        NO_EXISTE,
    )
    r = accion(admin, 999999, "suspender")
    assert (r.status_code, r.json()) == (404, NO_EXISTE)
    r = escribir(admin, "POST", f"{CUENTAS}/999999/reenviar-verificacion")
    assert (r.status_code, r.json()) == (404, NO_EXISTE)


# ── Suspender y reactivar ──────────────────────────────────────────────────────────────────


def test_suspender_corta_la_sesion_del_corredor_y_queda_auditado(base, admin):
    cuenta_id = id_de(base)
    with crear_cliente(base, ip="203.0.113.21") as corredor:
        assert entrar_cuenta(corredor).status_code == 200
        assert corredor.get("/api/area/yo").status_code == 200

        r = accion(admin, cuenta_id, "suspender", motivo=f"  {MOTIVO}  ")
        assert r.status_code == 200, r.text
        ficha = r.json()
        assert ficha["estado"] == "suspendida"
        assert ficha["motivo_suspension"] == MOTIVO
        assert ficha["suspendida_en"] is not None
        assert ficha["version"] == 2
        assert ficha["sesiones_activas"] == 0
        assert [(a["accion"], a["actor"], a["motivo"]) for a in ficha["ultimas_acciones"]] == [
            ("cuenta.suspendida", "admin", MOTIVO)
        ]

        # La siguiente petición del corredor ya no tiene sesión.
        assert corredor.get("/api/area/yo").status_code == 401
        assert entrar_cuenta(corredor).status_code == 403

    assert auditorias(base, "cuenta.suspendida") == [
        ("administrador", "cuenta", str(cuenta_id), MOTIVO)
    ]


def test_reactivar_limpia_la_suspension_y_deja_entrar(base, admin):
    cuenta_id = id_de(base)
    assert accion(admin, cuenta_id, "suspender").status_code == 200

    r = accion(admin, cuenta_id, "reactivar", motivo="Aclarado con la persona", version=2)
    assert r.status_code == 200, r.text
    ficha = r.json()
    assert (ficha["estado"], ficha["suspendida_en"], ficha["motivo_suspension"]) == (
        "activa",
        None,
        None,
    )
    assert ficha["version"] == 3
    assert [a["accion"] for a in ficha["ultimas_acciones"]] == [
        "cuenta.reactivada",
        "cuenta.suspendida",
    ]
    assert auditorias(base, "cuenta.reactivada") == [
        ("administrador", "cuenta", str(cuenta_id), "Aclarado con la persona")
    ]
    with crear_cliente(base, ip="203.0.113.21") as corredor:
        assert entrar_cuenta(corredor).status_code == 200


@pytest.mark.parametrize("motivo", ["", "  ", "ab", "x" * 501])
def test_el_motivo_debe_tener_entre_3_y_500_caracteres(base, admin, motivo):
    r = accion(admin, id_de(base), "suspender", motivo=motivo)
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «motivo»."})
    assert consultar(base, "SELECT estado FROM cuentas")[0][0] == "activa"
    assert auditorias(base, "cuenta.suspendida") == []


def test_sin_version_o_sin_motivo_da_400(base, admin):
    r = escribir(admin, "POST", f"{CUENTAS}/{id_de(base)}/suspender", json={"motivo": MOTIVO})
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «versión»."})
    r = escribir(admin, "POST", f"{CUENTAS}/{id_de(base)}/suspender", json={"version": 1})
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «motivo»."})


def test_una_version_vieja_da_409_sin_cambiar_nada(base, admin):
    cuenta_id = id_de(base)
    assert accion(admin, cuenta_id, "suspender").status_code == 200
    # Otra pestaña con la ficha anterior intenta reactivar con la versión 1.
    r = accion(admin, cuenta_id, "reactivar", version=1)
    assert (r.status_code, r.json()) == (409, CONFLICTO)
    assert consultar(base, "SELECT estado, version FROM cuentas")[0] == ("suspendida", 2)
    assert auditorias(base, "cuenta.reactivada") == []


def test_estados_incompatibles_dan_409(base, admin):
    cuenta_id = id_de(base)
    r = accion(admin, cuenta_id, "reactivar")
    assert (r.status_code, r.json()) == (409, {"error": "La cuenta ya está activa."})

    assert accion(admin, cuenta_id, "suspender").status_code == 200
    r = accion(admin, cuenta_id, "suspender", version=2)
    assert (r.status_code, r.json()) == (409, {"error": "La cuenta ya está suspendida."})

    baja_id = crear_cuenta(base, correo="baja@example.test", estado="baja")
    for que in ("suspender", "reactivar"):
        r = accion(admin, baja_id, que)
        assert (r.status_code, r.json()) == (409, {"error": "La cuenta está dada de baja."})


# ── Reenviar la verificación ───────────────────────────────────────────────────────────────


def test_reenviar_la_verificacion_a_una_cuenta_sin_verificar(base, admin):
    cuenta_id = crear_cuenta(base, correo="bea@example.test", verificada=False)
    r = escribir(admin, "POST", f"{CUENTAS}/{cuenta_id}/reenviar-verificacion")
    assert (r.status_code, r.json()) == (200, {"ok": True})
    filas = correos_encolados(base, "verificar_correo")
    assert [(f["destinatario"], f["cuenta_id"]) for f in filas] == [("bea@example.test", cuenta_id)]
    assert auditorias(base, "cuenta.verificacion_reenviada") == [
        ("administrador", "cuenta", str(cuenta_id), None)
    ]


def test_no_se_reenvia_a_una_cuenta_verificada_ni_a_una_que_no_esta_activa(base, admin):
    r = escribir(admin, "POST", f"{CUENTAS}/{id_de(base)}/reenviar-verificacion")
    assert (r.status_code, r.json()) == (409, {"error": "La cuenta ya ha confirmado su correo."})

    suspendida = crear_cuenta(
        base, correo="bea@example.test", verificada=False, estado="suspendida"
    )
    r = escribir(admin, "POST", f"{CUENTAS}/{suspendida}/reenviar-verificacion")
    assert (r.status_code, r.json()) == (409, {"error": "La cuenta no está activa."})
    assert correos_encolados(base) == []
    assert auditorias(base, "cuenta.verificacion_reenviada") == []


# ── Resumen ────────────────────────────────────────────────────────────────────────────────


def test_el_resumen_cuenta_cuentas_correos_y_estado_del_worker(base, admin):
    crear_cuenta(base, correo="bea@example.test", verificada=False)
    crear_cuenta(base, correo="carlos@example.test", estado="suspendida")
    crear_cuenta(base, correo="baja@example.test", estado="baja")
    consultar(
        base,
        "INSERT INTO correos (destinatario, plantilla, datos, estado) VALUES "
        "('a@example.test', 'prueba', '{}', 'pendiente'), "
        "('b@example.test', 'prueba', '{}', 'enviando'), "
        "('c@example.test', 'prueba', '{}', 'fallido'), "
        "('d@example.test', 'prueba', '{}', 'enviado')",
    )
    r = admin.get(f"{BASE}/resumen")
    assert r.status_code == 200, r.text
    resumen = r.json()
    assert resumen["cuentas"] == {
        "total": 4,
        "verificadas": 2,
        "activas": 2,
        "suspendidas": 1,
        "bajas": 1,
    }
    assert resumen["correos"] == {"pendientes": 2, "fallidos": 1}
    assert resumen["worker"] == {
        "ultimo_intento_en": None,
        "ultimo_exito_en": None,
        "ultimo_envio_en": None,
        "ultimo_error": None,
    }


def test_el_resumen_muestra_el_ultimo_paso_del_worker(base, admin):
    enviado = datetime(2026, 12, 20, 9, 30, tzinfo=UTC)
    consultar(
        base,
        "INSERT INTO procesos (nombre, ultimo_intento_en, ultimo_exito_en, ultimo_error, detalle) "
        "VALUES ('correos', :i, :e, 'SMTP caído', CAST(:d AS jsonb))",
        i=enviado + timedelta(minutes=5),
        e=enviado,
        d='{"ultimo_envio_en": "' + enviado.isoformat() + '"}',
    )
    worker = admin.get(f"{BASE}/resumen").json()["worker"]
    assert worker["ultimo_envio_en"] == worker["ultimo_exito_en"]
    assert worker["ultimo_envio_en"].startswith("2026-12-20T09:30:00")
    assert worker["ultimo_intento_en"].startswith("2026-12-20T09:35:00")
    assert worker["ultimo_error"] == "SMTP caído"


# ── Auditoría ──────────────────────────────────────────────────────────────────────────────


def test_la_auditoria_filtra_por_entidad_actor_y_fechas(base, admin):
    ana = id_de(base)
    bea = crear_cuenta(base, correo="bea@example.test")
    assert accion(admin, ana, "suspender").status_code == 200
    assert accion(admin, bea, "suspender").status_code == 200
    consultar(
        base,
        "INSERT INTO auditoria (actor_tipo, actor_id, accion, entidad, entidad_id, datos, "
        "creado_en) VALUES ('cuenta', :i, 'cuenta.perfil', 'cuenta', :t, '{}', "
        "'2026-11-30T23:30:00+00')",
        i=bea,
        t=str(bea),
    )

    def pagina(**params) -> dict:
        r = admin.get(f"{BASE}/auditoria", params=params)
        assert r.status_code == 200, r.text
        return r.json()

    todo = pagina()
    assert todo["total"] == 3
    assert [e["accion"] for e in todo["elementos"]] == [
        "cuenta.suspendida",
        "cuenta.suspendida",
        "cuenta.perfil",
    ]
    assert todo["elementos"][0]["actor"] == "admin"
    assert todo["elementos"][2]["actor"] == f"Cuenta n.º {bea}"

    assert [
        e["entidad_id"] for e in pagina(entidad="cuenta", entidad_id=str(ana))["elementos"]
    ] == [str(ana)]
    assert pagina(actor_tipo="cuenta")["total"] == 1
    assert pagina(actor_tipo="sistema")["total"] == 0
    # 23:30 UTC del 30 de noviembre es ya el 1 de diciembre en la Península.
    assert pagina(desde="2026-12-01", hasta="2026-12-01")["total"] == 1
    assert pagina(hasta="2026-11-30")["total"] == 0
    assert pagina(limite=1, desplazamiento=1)["elementos"][0]["accion"] == "cuenta.suspendida"


@pytest.mark.parametrize(
    ("parametros", "error"),
    [
        ({"desde": "2026-12-02", "hasta": "2026-12-01"}, "posterior"),
        ({"desde": "ayer"}, "Revisa el campo «desde»."),
        ({"actor_tipo": "robot"}, "Revisa el campo «actor»."),
        ({"limite": 0}, "Revisa el campo «resultados por página»."),
        ({"entidad_id": "9" * 41}, "Revisa el campo «identificador»."),
    ],
)
def test_un_filtro_de_auditoria_no_valido_da_400(admin, parametros, error):
    r = admin.get(f"{BASE}/auditoria", params=parametros)
    assert r.status_code == 400
    assert error in r.json()["error"]


# ── Aislamiento y área apagada ─────────────────────────────────────────────────────────────

RUTAS = [
    ("GET", f"{BASE}/resumen"),
    ("GET", CUENTAS),
    ("GET", f"{CUENTAS}/1"),
    ("POST", f"{CUENTAS}/1/suspender"),
    ("POST", f"{CUENTAS}/1/reactivar"),
    ("POST", f"{CUENTAS}/1/reenviar-verificacion"),
    ("GET", f"{BASE}/auditoria"),
]


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS)
def test_una_cookie_de_corredor_no_abre_el_panel_del_area(base, metodo, ruta):
    with crear_cliente(base, ip="203.0.113.21") as corredor:
        assert entrar_cuenta(corredor).status_code == 200
        r = corredor.request(metodo, ruta, json={"motivo": MOTIVO, "version": 1})
    assert (r.status_code, r.json()) == (401, SIN_SESION)


@pytest.mark.parametrize("ruta", [r for m, r in RUTAS if m == "POST"])
def test_escribir_sin_csrf_o_sin_origin_da_403(base, admin, ruta):
    r = admin.post(ruta, json={"motivo": MOTIVO, "version": 1})
    assert r.status_code == 403
    r = escribir(admin, "POST", ruta, json={"motivo": MOTIVO, "version": 1}, headers={"Origin": ""})
    assert r.status_code == 403
    assert consultar(base, "SELECT estado, version FROM cuentas")[0] == ("activa", 1)


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS)
def test_con_el_area_apagada_las_rutas_del_panel_dan_404(base, metodo, ruta):
    with crear_cliente(base, area_activa="no") as c:
        assert entrar(c).status_code == 200
        assert c.get("/api/session").json()["area"] is False
        r = escribir(c, metodo, ruta, json={"motivo": MOTIVO, "version": 1})
    assert r.status_code == 404


def test_con_el_area_encendida_la_sesion_del_panel_lo_indica(admin):
    assert admin.get("/api/session").json()["area"] is True
