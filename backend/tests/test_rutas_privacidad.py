"""Feature 021 · quién ve qué, aislamiento y baja (T015, T031; SC-004, SC-008 y SC-009)."""

import logging

import pytest

from tests.biblioteca import (
    PANEL_RUTAS,
    RUTAS,
    TRACK,
    crear,
    cuerpo_ruta,
    editar,
    estado,
    ordenar,
    ruta,
    ruta_con_track,
)
from tests.conftest import (
    PASSWORD_CUENTA,
    consultar,
    crear_cliente,
    crear_cuenta,
    csrf,
    csrf_cuenta,
    entrar,
    entrar_cuenta,
    escribir_cuenta,
)
from tests.salidas import (
    ORG,
    QUEDADAS,
    caducar,
    cuerpo,
    organizador,
    quedada,
    sesion,
    socio,
    subir_track,
)

ANA = "ana@example.test"
OTRA = "otra@example.test"
ARCHIVOS = "/api/area/archivos"
REVOCAR = "UPDATE designaciones_organizador SET revocada_en = now(), motivo = 'Fin'"
PERSONAS = {
    "nadie": None,
    "sin_verificar": "sin-verificar@example.test",
    "cuenta": "cuenta@example.test",
    "antigua": "antigua@example.test",
    "socia": ANA,
    "autora": ORG,
    "otra_organizadora": OTRA,
    "revocada": "revocada@example.test",
}


@pytest.fixture
def personas(base_con_admin):
    url = base_con_admin
    crear_cuenta(url, PERSONAS["sin_verificar"], verificada=False)
    crear_cuenta(url, PERSONAS["cuenta"])
    caducar(url, socio(url, PERSONAS["antigua"]))
    socio(url, ANA)
    revocada = organizador(url, PERSONAS["revocada"])
    consultar(url, REVOCAR)
    organizador(url)
    organizador(url, OTRA)
    return url, revocada


# ── Quién ve la ficha y el track (SC-004) ────────────────────────────────────────────────────


def test_la_tabla_completa(personas, tmp_path):
    """Ocho personas por tres rutas: publicada, retirada e inexistente."""
    url, revocada = personas
    publicada = ruta_con_track(url, tmp_path)
    retirada = ruta_con_track(url, tmp_path)
    # La de quien perdió la designación: tampoco la ve por haberla creado.
    suya = ruta_con_track(url, tmp_path)
    consultar(url, "UPDATE rutas SET autor_cuenta_id = :c WHERE id = :r", c=revocada, r=suya["id"])
    for f in (retirada, suya):
        estado(url, f["id"], "retirada")
    casos = {
        "publicada": (publicada["id"], publicada["gpx"]["id"]),
        "retirada": (retirada["id"], retirada["gpx"]["id"]),
        "suya_retirada": (suya["id"], suya["gpx"]["id"]),
        "inexistente": (999, 999),
    }
    ve, no_hay, vetada = (200, 200), (404, 404), (403, 404)
    quien_ve = {"publicada": ve, "retirada": no_hay, "suya_retirada": no_hay, "inexistente": no_hay}
    esperado = {
        "nadie": dict.fromkeys(casos, (401, 401)),
        "sin_verificar": dict.fromkeys(casos, (403, 403)),
        "cuenta": dict.fromkeys(casos, vetada),
        "antigua": dict.fromkeys(casos, vetada),
        "revocada": dict.fromkeys(casos, vetada),
        "socia": quien_ve,
        "otra_organizadora": quien_ve,
        "autora": {**quien_ve, "retirada": ve},
    }
    real = {}
    for persona, correo in PERSONAS.items():
        with crear_cliente(url, media_dir=str(tmp_path)) as c:
            if correo:
                assert entrar_cuenta(c, correo).status_code == 200
            real[persona] = {}
            for caso, (r, a) in casos.items():
                fichas, archivo = c.get(f"{RUTAS}/{r}"), c.get(f"{ARCHIVOS}/{a}")
                real[persona][caso] = (fichas.status_code, archivo.status_code)
                assert c.head(f"{ARCHIVOS}/{a}").status_code == archivo.status_code
                assert (archivo.content == TRACK) is (archivo.status_code == 200)
                # Lo que no puede ver no se distingue de lo que no existe.
                if archivo.status_code == 404:
                    assert archivo.json() == {"error": "No encontrado."}
    assert real == esperado


def test_se_mira_en_cada_peticion(personas, tmp_path):
    """Con la sesión abierta: la cuota que caduca y la designación que se revoca."""
    url, _ = personas
    f = ruta_con_track(url, tmp_path)
    direcciones = (RUTAS, f"{RUTAS}/{f['id']}", f"{ARCHIVOS}/{f['gpx']['id']}")
    ana = consultar(url, "SELECT id FROM cuentas WHERE correo = :c", c=ANA)[0][0]
    for correo, perder in (
        (ANA, lambda: caducar(url, ana)),
        (OTRA, lambda: consultar(url, REVOCAR)),
    ):
        with sesion(url, correo, media_dir=str(tmp_path)) as c:
            assert [c.get(d).status_code for d in direcciones] == [200, 200, 200]
            perder()
            assert [c.get(d).status_code for d in direcciones] == [403, 403, 404]


def test_un_track_soltado_o_de_otra_ruta_no_se_descarga(personas, tmp_path):
    """Los dos enlaces, el del archivo y el de la ruta, tienen que coincidir."""
    url, _ = personas
    f, g = ruta_con_track(url, tmp_path), ruta_con_track(url, tmp_path)
    consultar(url, "UPDATE archivos_privados SET recurso_id = :r", r=g["id"])
    with sesion(url, ANA, media_dir=str(tmp_path)) as c:
        assert c.get(f"{ARCHIVOS}/{f['gpx']['id']}").status_code == 404
        assert c.get(f"{ARCHIVOS}/{g['gpx']['id']}").status_code == 200


def test_el_track_se_entrega_como_los_de_las_quedadas(personas, tmp_path):
    url, _ = personas
    f = ruta_con_track(url, tmp_path)
    [(clave,)] = consultar(url, "SELECT clave FROM archivos_privados")
    with sesion(url, ANA, media_dir=str(tmp_path)) as c:
        r = c.get(f"{ARCHIVOS}/{f['gpx']['id']}")
        assert r.content == TRACK
        assert r.headers["cache-control"] == "private, no-store"
        assert r.headers["content-disposition"] == 'attachment; filename="vuelta.gpx"'
        assert r.headers["content-type"] == "application/gpx+xml"
        assert r.headers["x-content-type-options"] == "nosniff" and "etag" not in r.headers
        for direccion in (clave, clave.removeprefix("privado/"), clave.replace("/", "%2F")):
            assert c.get(f"/media/{direccion}").status_code == 404


# ── Lo que nunca sale (FR-007, FR-032) ───────────────────────────────────────────────────────


def test_ninguna_respuesta_lleva_datos_de_quien_la_creo(personas, tmp_path):
    """SC-009: ni con consentimiento salen el apellido entero, el correo ni su identificador."""
    url, _ = personas
    f = ruta_con_track(url, tmp_path)
    q = quedada(url, ruta_id=f["id"], responsable="Persona inventada")
    for acepta in (False, True):
        consultar(
            url,
            "UPDATE cuentas SET visible_en_listados = :v, visible_en_listados_en = now() "
            "WHERE correo = :c",
            v=acepta,
            c=ORG,
        )
        with sesion(url, ANA, media_dir=str(tmp_path)) as c:
            respuestas = [
                c.get(RUTAS),
                c.get(RUTAS, params={"mias": True}),
                c.get(f"{RUTAS}/{f['id']}"),
                c.get(f"{QUEDADAS}/{q}"),
                editar(c, {**f, "version": 1}),
            ]
        for r in respuestas:
            for dato in ("Ficticia Ruiz", "Ruiz", "@example", "cuenta_id", "autor_", "privado/"):
                assert dato not in r.text, (r.url, dato)
            assert ("Olga" in r.text) is (
                acepta and r.url.path == f"{RUTAS}/{f['id']}" and r.request.method == "GET"
            )


def test_el_perfil_no_lleva_coordenadas(personas, tmp_path):
    """FR-027: kilómetros y metros; la latitud y la longitud solo están en el track."""
    f = ruta_con_track(personas[0], tmp_path)
    assert f["perfil"].keys() == {"minima", "maxima", "puntos"}
    assert all(len(p) == 2 and 0 <= p[0] <= 12.4 and p[1] >= 200 for p in f["perfil"]["puntos"])


def test_la_web_publica_no_cambia(base_importada, admin_importado, tmp_path):
    """SC-008 y FR-034: la biblioteca no se mezcla con los recorridos de la carrera."""
    url = base_importada
    antes = admin_importado.get("/api/content")
    completo = admin_importado.get("/api/content", params={"admin": 1})
    organizador(url)
    f = ruta_con_track(url, tmp_path, titulo="RUTA-RESERVADA")
    quedada(url, ruta_id=f["id"])
    for referencia, params in ((antes, {}), (completo, {"admin": 1})):
        despues = admin_importado.get("/api/content", params=params)
        assert (despues.status_code, despues.content) == (200, referencia.content)
        assert "RUTA-RESERVADA" not in despues.text


# ── Baja de quien la creó (FR-035, R16) ──────────────────────────────────────────────────────


def test_la_baja_conserva_sus_rutas_sin_su_nombre(cliente_admin, personas, tmp_path):
    url, _ = personas
    f = ruta_con_track(url, tmp_path)
    consultar(url, "UPDATE cuentas SET visible_en_listados = true, visible_en_listados_en = now()")
    with sesion(url, ORG, media_dir=str(tmp_path)) as c:
        r = escribir_cuenta(c, "POST", "/api/area/yo/baja", json={"password": PASSWORD_CUENTA})
        assert r.status_code == 200, r.text
    with sesion(url, ANA, media_dir=str(tmp_path)) as c:
        ahora = c.get(f"{RUTAS}/{f['id']}").json()
        assert ahora["autor"] == "Organización" and "Olga" not in str(ahora)
        assert c.get(f"{ARCHIVOS}/{f['gpx']['id']}").content == TRACK
    panel = cliente_admin.get(f"{PANEL_RUTAS}/{f['id']}").json()
    assert (panel["autor"]["nombre"], panel["autor"]["vigente"]) == (
        "Cuenta dada de baja",
        False,
    )
    r = ordenar(cliente_admin, f["id"], "retirar", panel["version"], panel=True)
    assert r.json()["estado"] == "retirada"


# ── Permisos de cada ruta de la API (FR-031) ─────────────────────────────────────────────────

CORREDOR = [
    ("GET", RUTAS),
    ("POST", RUTAS),
    ("GET", f"{RUTAS}/1"),
    ("PATCH", f"{RUTAS}/1"),
    ("POST", f"{RUTAS}/1/retirar"),
    ("POST", f"{RUTAS}/1/publicar"),
    ("POST", f"{RUTAS}/1/copiar-track"),
]
DEL_PANEL = [(metodo, r.replace("/api/area", "/api/admin/area")) for metodo, r in CORREDOR]


def _llamar(c, metodo: str, direccion: str, token: str | None = None, **cabeceras):
    if metodo == "GET":
        return c.get(direccion)
    cabeceras |= {"X-CSRF-Token": token} if token else {}
    return c.request(metodo, direccion, headers=cabeceras, json={})


def test_todas_las_rutas_estan_en_la_prueba(base_con_admin):
    with crear_cliente(base_con_admin) as c:
        caminos = c.app.openapi()["paths"]
    reales = {
        (m.upper(), camino.replace("{ruta_id}", "1"))
        for camino, metodos in caminos.items()
        for m in metodos
        if "/area/rutas" in camino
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
        for metodo, d in CORREDOR:
            assert _llamar(nadie, metodo, d).status_code == 401, d
            assert _llamar(admin, metodo, d, csrf(admin)).status_code == 401, d
            r = _llamar(sin_verificar, metodo, d, csrf_cuenta(sin_verificar))
            assert r.status_code == 403, d
        for metodo, d in DEL_PANEL:
            assert _llamar(nadie, metodo, d).status_code == 401, d
            assert _llamar(olga, metodo, d, csrf_cuenta(olga)).status_code == 401, d
        for c, direcciones, token in (
            (olga, CORREDOR, csrf_cuenta(olga)),
            (admin, DEL_PANEL, csrf(admin)),
        ):
            for metodo, d in direcciones:
                if metodo == "GET":
                    continue
                assert _llamar(c, metodo, d).status_code == 403, d  # sin CSRF
                r = _llamar(c, metodo, d, token, Origin="https://otro.example")
                assert r.status_code == 403, d
    with crear_cliente(url, area_activa="no") as apagada:
        entrar(apagada)
        for metodo, d in CORREDOR + DEL_PANEL:
            r = _llamar(apagada, metodo, d, csrf(apagada))
            assert r.status_code == 404, (metodo, d)


def test_nada_privado_en_los_registros_ni_en_los_errores(
    base_con_admin, tmp_path, caplog, monkeypatch
):
    for nombre in list(logging.root.manager.loggerDict):
        if nombre.startswith("app"):
            monkeypatch.setattr(logging.getLogger(nombre), "disabled", False)
    organizador(base_con_admin)
    caplog.set_level(logging.DEBUG)
    f = ruta_con_track(base_con_admin, tmp_path, descripcion="TEXTO-RESERVADO")
    ruta(base_con_admin)
    [(clave,)] = consultar(base_con_admin, "SELECT clave FROM archivos_privados")
    with sesion(base_con_admin, ORG, media_dir=str(tmp_path)) as c:
        errores = [
            editar(c, f, titulo="x"),
            editar(c, f, gpx_id=999),
            crear(c, wikiloc_url="https://otro.example/RESERVADO"),
            escribir_cuenta(c, "POST", QUEDADAS, json=cuerpo(ruta_id=999)),
            escribir_cuenta(c, "POST", f"{RUTAS}/2/copiar-track"),
            c.get(f"{RUTAS}/999"),
        ]
        assert all(r.status_code in (400, 404) for r in errores)
        assert subir_track(c, para="ruta").status_code == 201
        assert editar(c, f, descripcion="OTRO-RESERVADO", gpx_id=None).status_code == 200
    datos = str(consultar(base_con_admin, "SELECT motivo, datos FROM auditoria"))
    textos = caplog.text + datos + "".join(r.text for r in errores)
    for dato in (clave, "vuelta.gpx", "RESERVADO", ORG, "Ficticia Ruiz", str(cuerpo_ruta())):
        assert dato not in textos, dato
