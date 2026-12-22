"""Feature 020 · US7, baja y aislamiento (T036, T047 y T048; FR-029, FR-031, FR-048 a FR-050)."""

import logging

import pytest

from tests.conftest import (
    PASSWORD_CUENTA,
    consultar,
    crear_cliente,
    crear_cuenta,
    csrf,
    csrf_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
)
from tests.salidas import (
    ORG,
    PANEL,
    QUEDADAS,
    acciones,
    con_plaza,
    confirmadas,
    cuerpo,
    mover,
    organizador,
    quedada,
    sesion,
    socio,
)
from tests.test_archivos_privados import _con_track

ANA = "ana@example.test"
ARCHIVOS = "/api/area/archivos"


def _consentir(url: str, *correos: str, valor: bool = True) -> None:
    for correo in correos:
        consultar(
            url,
            "UPDATE cuentas SET visible_en_listados = :v, visible_en_listados_en = now() "
            "WHERE correo = :c",
            v=valor,
            c=correo,
        )


@pytest.fixture
def salida(base_con_admin) -> int:
    """Cuatro plazas: Bea y Carlos consienten; Dora no; Eva consintió y la canceló."""
    url = base_con_admin
    q = quedada(url, organizador(url))
    socio(url, ANA)
    for correo, nombre, apellidos in (
        ("bea@example.test", "Bea", "Reservada Uno"),
        ("carlos@example.test", "Carlos", "de la Reserva"),
        ("dora@example.test", "Dora", "Oculta Dos"),
    ):
        con_plaza(url, q, socio(url, correo, nombre, apellidos))
    con_plaza(url, q, socio(url, "eva@example.test", "Eva", "Ausente"), "cancelada")
    _consentir(url, "bea@example.test", "carlos@example.test", "eva@example.test")
    return q


# ── Quién va (US7) ───────────────────────────────────────────────────────────────────────────


def test_solo_los_nombres_con_consentimiento(base_con_admin, salida):
    with sesion(base_con_admin, ANA) as c:
        r = c.get(f"{QUEDADAS}/{salida}/inscritos")
        assert r.json() == {
            "inscritos": 3,
            "nombres": ["Bea R.", "Carlos D."],
            "sin_nombre": 1,
            "total": 2,
        }
        una = c.get(
            f"{QUEDADAS}/{salida}/inscritos", params={"limite": 1, "desplazamiento": 1}
        ).json()
        assert (una["nombres"], una["total"], una["sin_nombre"]) == (["Carlos D."], 2, 1)
        # Retirarlo vale desde la siguiente consulta.
        _consentir(base_con_admin, "bea@example.test", valor=False)
        assert c.get(f"{QUEDADAS}/{salida}/inscritos").json()["nombres"] == ["Carlos D."]


def test_quien_puede_ver_los_nombres(base_con_admin, salida):
    organizador(base_con_admin, "otro@example.test")
    crear_cuenta(base_con_admin, "cuenta@example.test")
    ruta = f"{QUEDADAS}/{salida}/inscritos"
    for correo, codigo in ((ORG, 200), ("otro@example.test", 404), ("cuenta@example.test", 404)):
        with sesion(base_con_admin, correo) as c:
            assert c.get(ruta).status_code == codigo, correo
    consultar(base_con_admin, "UPDATE quedadas SET audiencia = 'cuentas'")
    with sesion(base_con_admin, "cuenta@example.test") as c:
        assert c.get(ruta).json()["nombres"] == ["Bea R.", "Carlos D."]


def test_ninguna_respuesta_del_corredor_lleva_datos_de_otros(base_con_admin, salida, tmp_path):
    """SC-005: ni apellidos completos, ni correos, ni identificadores, ni quien no consiente."""
    q, archivo = _con_track(base_con_admin, str(tmp_path), titulo="Con track")
    with sesion(base_con_admin, ANA, media_dir=str(tmp_path)) as c:
        respuestas = [
            c.get(QUEDADAS),
            c.get(QUEDADAS, params={"pasadas": True}),
            c.get(f"{QUEDADAS}/{salida}"),
            c.get(f"{QUEDADAS}/{q}"),
            c.get(f"{QUEDADAS}/{salida}/inscritos"),
            c.get(f"{QUEDADAS}/{salida}/participantes"),
            escribir_cuenta(c, "PUT", f"{QUEDADAS}/{salida}/yo"),
            escribir_cuenta(c, "DELETE", f"{QUEDADAS}/{salida}/yo"),
            c.get(f"{ARCHIVOS}/{archivo}"),
        ]
    for r in respuestas:
        for dato in ("Reservada", "Reserva", "Oculta", "Dora", "Eva", "@example", "cuenta_id"):
            assert dato not in r.text, (r.url, dato)
        assert "organizador_id" not in r.text and "privado/" not in r.text


# ── Baja de la cuenta (FR-050, R15) ──────────────────────────────────────────────────────────


def _darse_de_baja(url: str, correo: str) -> None:
    with sesion(url, correo) as c:
        r = escribir_cuenta(c, "POST", "/api/area/yo/baja", json={"password": PASSWORD_CUENTA})
        assert r.status_code == 200, r.text


def test_baja_de_una_persona_apuntada(cliente_admin, base_con_admin, salida):
    url = base_con_admin
    [(bea,)] = consultar(url, "SELECT id FROM cuentas WHERE correo = 'bea@example.test'")
    pasada, cancelada = quedada(url), quedada(url)
    for q in (pasada, cancelada):
        con_plaza(url, q, bea)
    mover(url, pasada)
    r = escribir(
        cliente_admin,
        "POST",
        f"{PANEL}/{cancelada}/cancelar",
        json={"motivo": "Lluvia prevista", "version": 1},
    )
    assert r.status_code == 200
    _darse_de_baja(url, "bea@example.test")
    # Libera la próxima; la pasada y la cancelada conservan la plaza, ya sin nombre.
    assert [confirmadas(url, q) for q in (salida, pasada, cancelada)] == [2, 1, 1]
    for q in (pasada, cancelada):
        [p] = cliente_admin.get(f"{PANEL}/{q}/participantes").json()["elementos"]
        assert (p["nombre"], p["estado"]) == ("Cuenta dada de baja", "confirmada")
    with sesion(url, ANA) as c:
        assert c.get(f"{QUEDADAS}/{pasada}/inscritos").json() == {
            "inscritos": 1,
            "nombres": [],
            "sin_nombre": 1,
            "total": 0,
        }
    assert consultar(
        url, "SELECT count(*) FROM correos WHERE cuenta_id = :c AND datos <> '{}'", c=bea
    ) == [(0,)]


def test_baja_de_quien_organiza(cliente_admin, base_con_admin, salida):
    url = base_con_admin
    _darse_de_baja(url, ORG)
    q = cliente_admin.get(f"{PANEL}/{salida}").json()
    assert (q["responsable"], q["situacion"], q["inscritos"]) == ("Trail Peñasagra", "abierta", 3)
    assert q["organizador"]["nombre"] == "Cuenta dada de baja"
    assert q["organizador"]["vigente"] is False
    [d] = cliente_admin.get("/api/admin/area/organizadores?estado=revocadas").json()["elementos"]
    assert d["cuenta"]["nombre"] == "" and "olga" not in str(d).lower()
    assert "Olga" not in str(consultar(url, "SELECT * FROM quedadas"))
    # Un formulario abierto antes de la baja no puede devolver el nombre.
    r = escribir(cliente_admin, "PATCH", f"{PANEL}/{salida}", json=cuerpo(version=1))
    assert r.status_code == 409
    with sesion(url, ANA) as c:
        assert c.get(f"{QUEDADAS}/{salida}").json()["responsable"] == "Trail Peñasagra"


# ── La web pública (FR-049, SC-008) ──────────────────────────────────────────────────────────


def test_la_web_publica_no_cambia(base_importada, admin_importado, tmp_path):
    url = base_importada

    def publico() -> list:
        with crear_cliente(url, ip="203.0.113.30") as visitante:
            return [
                visitante.get("/api/content").json(),
                admin_importado.get("/api/content", params={"admin": 1}).json(),
                visitante.get("/api/health").json(),
                visitante.get("/api/ready").json(),
            ]

    antes = publico()
    organizador(url)
    q, _ = _con_track(url, str(tmp_path), titulo="SOLO-SOCIOS", audiencia="cuentas")
    con_plaza(url, q, socio(url, ANA))
    assert publico() == antes and "SOLO-SOCIOS" not in str(antes)


# ── Permisos de cada ruta (FR-048) ───────────────────────────────────────────────────────────

CORREDOR = [
    ("GET", QUEDADAS),
    ("POST", QUEDADAS),
    ("GET", f"{QUEDADAS}/1"),
    ("PATCH", f"{QUEDADAS}/1"),
    ("POST", f"{QUEDADAS}/1/cancelar"),
    ("PUT", f"{QUEDADAS}/1/yo"),
    ("DELETE", f"{QUEDADAS}/1/yo"),
    ("GET", f"{QUEDADAS}/1/inscritos"),
    ("GET", f"{QUEDADAS}/1/participantes"),
    ("POST", ARCHIVOS),
    ("GET", f"{ARCHIVOS}/1"),
]
DEL_PANEL = [
    ("GET", PANEL),
    ("POST", PANEL),
    ("GET", f"{PANEL}/1"),
    ("PATCH", f"{PANEL}/1"),
    ("POST", f"{PANEL}/1/cancelar"),
    ("GET", f"{PANEL}/1/participantes"),
    ("POST", f"{PANEL}/1/participantes/1/liberar"),
    ("GET", "/api/admin/area/organizadores"),
    ("POST", "/api/admin/area/organizadores"),
    ("POST", "/api/admin/area/organizadores/1/revocar"),
    ("POST", "/api/admin/area/archivos"),
    ("GET", "/api/admin/area/archivos/1"),
]


def _llamar(c, metodo: str, ruta: str, token: str | None = None, **kw):
    cabeceras = {"X-CSRF-Token": token} if token else {}
    cabeceras |= kw.pop("headers", {})
    if metodo == "GET":
        return c.get(ruta)
    if ruta.endswith("archivos"):
        return c.request(metodo, ruta, headers=cabeceras, files={"file": ("a.gpx", b"<gpx/>")})
    return c.request(metodo, ruta, headers=cabeceras, json={})


def test_todas_las_rutas_estan_en_la_prueba(base_con_admin):
    """Una ruta nueva de esta feature no puede quedarse sin su comprobación de permisos."""
    with crear_cliente(base_con_admin) as c:
        rutas = c.app.openapi()["paths"]
    reales = {
        (m.upper(), r.replace("{quedada_id}", "1").replace("{inscripcion_id}", "1"))
        for r, metodos in rutas.items()
        for m in metodos
        if ("quedadas" in r or "organizadores" in r or "/area/archivos" in r) and m != "head"
    }
    reales = {
        (m, r.replace("{archivo_id}", "1").replace("{designacion_id}", "1")) for m, r in reales
    }
    assert reales == set(CORREDOR + DEL_PANEL)


def test_permisos_de_cada_ruta(base_con_admin):
    url = base_con_admin
    crear_cuenta(url, "sin-verificar@example.test", verificada=False)
    organizador(url)
    with (
        crear_cliente(url, ip="203.0.113.1") as nadie,
        crear_cliente(url, ip="203.0.113.2") as admin,
        crear_cliente(url, ip="203.0.113.3") as sin_verificar,
        crear_cliente(url, ip="203.0.113.4") as olga,
    ):
        entrar(admin)
        entrar_cuenta(sin_verificar, "sin-verificar@example.test")
        entrar_cuenta(olga, ORG)
        for metodo, ruta in CORREDOR:
            assert _llamar(nadie, metodo, ruta).status_code == 401, ruta
            assert _llamar(admin, metodo, ruta, csrf(admin)).status_code == 401, ruta
            r = _llamar(sin_verificar, metodo, ruta, csrf_cuenta(sin_verificar))
            assert r.status_code == 403, ruta
        for metodo, ruta in DEL_PANEL:
            assert _llamar(nadie, metodo, ruta).status_code == 401, ruta
            assert _llamar(olga, metodo, ruta, csrf_cuenta(olga)).status_code == 401, ruta
        for c, rutas, token in (
            (olga, CORREDOR, csrf_cuenta(olga)),
            (admin, DEL_PANEL, csrf(admin)),
        ):
            for metodo, ruta in rutas:
                if metodo == "GET":
                    continue
                assert _llamar(c, metodo, ruta).status_code == 403, ruta  # sin CSRF
                ajeno = {"Origin": "https://otro.example"}
                r = _llamar(c, metodo, ruta, token, headers=ajeno)
                assert r.status_code == 403, ruta
    with crear_cliente(url, area_activa="no") as apagada:
        entrar(apagada)
        for metodo, ruta in CORREDOR + DEL_PANEL:
            r = _llamar(apagada, metodo, ruta, csrf(apagada))
            assert r.status_code == 404, (metodo, ruta)


def test_nada_privado_en_los_registros_ni_en_los_errores(
    base_con_admin, salida, tmp_path, caplog, monkeypatch
):
    for nombre in list(logging.root.manager.loggerDict):
        if nombre.startswith("app"):
            monkeypatch.setattr(logging.getLogger(nombre), "disabled", False)
    caplog.set_level(logging.DEBUG)
    q, archivo = _con_track(base_con_admin, str(tmp_path))
    [(clave,)] = consultar(base_con_admin, "SELECT clave FROM archivos_privados")
    with sesion(base_con_admin, ORG, media_dir=str(tmp_path)) as c:
        c.get(f"{ARCHIVOS}/{archivo}")
        escribir_cuenta(
            c,
            "POST",
            f"{QUEDADAS}/{salida}/cancelar",
            json={"motivo": "MOTIVO-RESERVADO", "version": 1},
        )
        errores = c.get(f"{ARCHIVOS}/999").text + c.get(f"{QUEDADAS}/999").text
    datos = consultar(base_con_admin, "SELECT datos FROM auditoria")
    for dato in (clave, "vuelta.gpx", "MOTIVO-RESERVADO", "bea@example.test", "Reservada"):
        assert dato not in caplog.text and dato not in errores and dato not in str(datos)
    assert acciones(base_con_admin)[-1][0] == "quedada.cancelada"
    assert q
