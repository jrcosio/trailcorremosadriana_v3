"""Feature 023 · US3 y US7: quién recibe qué (T014; SC-003, SC-004, SC-006, SC-008 y SC-009)."""

import logging

import pytest

from app.services import publicaciones
from tests.conftest import (
    PDF,
    consultar,
    crear_cliente,
    crear_cuenta,
    csrf,
    csrf_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
)
from tests.publicado import (
    ARCHIVOS,
    ARCHIVOS_PANEL,
    MOTIVO,
    PANEL,
    SECCION,
    alta,
    cambiar,
    hacer,
    panel,
    publicacion,
    subir_foto,
    subir_pdf,
)
from tests.salidas import caducar, sesion, socio
from tests.test_fotos import LUGAR, SECRETO, _exif, codificar, imagen

ANA = "ana@example.test"
CUENTA = "cuenta@example.test"
PERSONAS = {
    "nadie": None,
    "sin_verificar": "sin-verificar@example.test",
    "cuenta": CUENTA,
    "antigua": "antigua@example.test",
    "suspendida": "suspendida@example.test",
    "socia": ANA,
}
SUSPENDER = "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now() WHERE correo = :c"


@pytest.fixture
def personas(base_con_admin):
    url = base_con_admin
    crear_cuenta(url, PERSONAS["sin_verificar"], verificada=False)
    crear_cuenta(url, CUENTA)
    caducar(url, socio(url, PERSONAS["antigua"]))
    socio(url, PERSONAS["suspendida"])
    socio(url, ANA)
    return url


@pytest.fixture
def c(personas, tmp_path):
    with panel(personas, media_dir=str(tmp_path)) as cliente:
        yield cliente


def con_archivos(c, estado: str = "publicada", **cambios) -> dict:
    """Una entrada con su PDF y su foto, llevada a ese estado."""
    cambios = {"foto_alt": "Una foto", **cambios}
    f = alta(c, adjunto_id=subir_pdf(c), foto_id=subir_foto(c), **cambios)
    if estado != "borrador":
        f = hacer(c, f, "publicar", confirma_audiencia=True).json()
    if estado == "retirada":
        f = hacer(c, f, "retirar", motivo=MOTIVO).json()
    return f


def direcciones(f: dict) -> list[str]:
    return [
        f"{SECCION}/{f['id']}",
        f"{ARCHIVOS}/{f['archivo']['id']}",
        f"{ARCHIVOS}/{f['foto']['id']}",
    ]


# ── La tabla completa (SC-003) ───────────────────────────────────────────────────────────────


def test_la_tabla_completa(personas, c, tmp_path):
    """Seis personas por seis casos: sección, ejercicios, detalle, PDF y foto."""
    casos = {
        (estado, audiencia): con_archivos(c, estado, audiencia=audiencia, ejercicio=anio)
        for anio, (estado, audiencia) in enumerate(
            ((e, a) for e in ("borrador", "publicada", "retirada") for a in ("socios", "cuentas")),
            start=2001,
        )
    }
    ve = {
        "cuenta": {("publicada", "cuentas")},
        "antigua": {("publicada", "cuentas")},
        "socia": {("publicada", "cuentas"), ("publicada", "socios")},
    }
    negado = {"nadie": 401, "suspendida": 401, "sin_verificar": 403}
    for persona, correo in PERSONAS.items():
        with crear_cliente(personas, media_dir=str(tmp_path)) as x:
            if correo:
                assert entrar_cuenta(x, correo).status_code == 200
            if persona == "suspendida":
                consultar(personas, SUSPENDER, c=correo)
            for caso, f in casos.items():
                esperado = negado.get(persona) or (200 if caso in ve[persona] else 404)
                real = [x.get(d).status_code for d in direcciones(f)]
                assert real == [esperado] * 3, (persona, caso)
                assert [x.head(d).status_code for d in direcciones(f)[1:]] == [esperado] * 2
                if esperado == 404:
                    assert x.get(direcciones(f)[0]).json() == {"error": publicaciones.NO_EXISTE}
                    assert x.get(direcciones(f)[1]).json() == {"error": "No encontrado."}
                lista = x.get(SECCION, params={"ejercicio": f["ejercicio"]})
                mas = x.get(
                    f"{SECCION}/publicaciones",
                    params={"tipo": "boletin", "ejercicio": f["ejercicio"]},
                )
                if persona in negado:
                    assert [lista.status_code, mas.status_code] == [esperado] * 2
                    continue
                s = lista.json()
                assert (f["ejercicio"] in s["ejercicios"]) is (esperado == 200)
                assert (f["titulo"] in str(s["boletin"]) and s["ejercicio"] == f["ejercicio"]) is (
                    esperado == 200
                )
                assert mas.json()["total"] == (1 if esperado == 200 else 0)
                assert s["es_socio"] is (persona == "socia")


def test_se_mira_en_cada_peticion(personas, c, tmp_path):
    """SC-004: retirar o perder la cuota vale desde la siguiente, también con el enlace guardado."""
    de_socios, de_todas = con_archivos(c), con_archivos(c, audiencia="cuentas")
    ana = consultar(personas, "SELECT id FROM cuentas WHERE correo = :c", c=ANA)[0][0]
    with sesion(personas, ANA, media_dir=str(tmp_path)) as x:
        for f in (de_socios, de_todas):
            assert [x.get(d).status_code for d in direcciones(f)] == [200] * 3
        hacer(c, de_todas, "retirar", motivo=MOTIVO)
        assert [x.get(d).status_code for d in direcciones(de_todas)] == [404] * 3
        caducar(personas, ana)
        assert [x.get(d).status_code for d in direcciones(de_socios)] == [404] * 3
        s = x.get(SECCION).json()
        assert (s["es_socio"], s["boletin"]["total"]) == (False, 0)


def test_reducir_la_audiencia_la_quita_en_el_acto(personas, c, tmp_path):
    f = con_archivos(c, audiencia="cuentas")
    with sesion(personas, CUENTA, media_dir=str(tmp_path)) as x:
        assert [x.get(d).status_code for d in direcciones(f)] == [200] * 3
        assert cambiar(c, f, audiencia="socios").status_code == 200
        assert [x.get(d).status_code for d in direcciones(f)] == [404] * 3


def test_un_archivo_sustituido_o_de_otra_publicacion(personas, c, tmp_path):
    """FR-031: el enlace anterior deja de valer, y los dos enlaces tienen que coincidir."""
    f, g = con_archivos(c), con_archivos(c, "borrador")
    with sesion(personas, ANA, media_dir=str(tmp_path)) as x:
        nuevo = cambiar(c, f, adjunto_id=subir_pdf(c)).json()
        assert x.get(f"{ARCHIVOS}/{f['archivo']['id']}").status_code == 404
        assert x.get(f"{ARCHIVOS}/{nuevo['archivo']['id']}").status_code == 200
        # El de un borrador, aunque la fila diga que cuelga de la publicada.
        consultar(
            personas,
            "UPDATE archivos_privados SET recurso_id = :p WHERE id = :a",
            p=f["id"],
            a=g["archivo"]["id"],
        )
        assert x.get(f"{ARCHIVOS}/{g['archivo']['id']}").status_code == 404


# ── Lo reservado no se anuncia (SC-009) ──────────────────────────────────────────────────────


def test_a_quien_no_es_socio_nada_le_dice_que_hay_mas(personas, c, tmp_path):
    """La sección es idéntica, byte a byte, haya o no contenido de socios."""
    alta_y_publica = lambda t, **k: hacer(  # noqa: E731
        c, alta(c, t, **k), "publicar", confirma_audiencia=True
    )
    for tipo in ("boletin", "documento"):
        alta_y_publica(tipo, ejercicio=2024, audiencia="cuentas")
    with sesion(personas, CUENTA, media_dir=str(tmp_path)) as x:

        def respuestas():
            pedir = [None, 2024, 2025, 2026, 2030]
            r = [x.get(SECCION, params={"ejercicio": a} if a else {}) for a in pedir]
            for tipo in ("boletin", "documento"):
                for anio in (2024, 2025):
                    q = {"tipo": tipo, "ejercicio": anio}
                    r.append(x.get(f"{SECCION}/publicaciones", params=q))
            assert all(i.status_code == 200 for i in r)
            return [i.content for i in r]

        antes = respuestas()
        for anio in (2024, 2025, 2030):
            for tipo in ("boletin", "documento", "resumen_economico"):
                assert alta_y_publica(tipo, ejercicio=anio).status_code == 200
        alta_y_publica("documento", ejercicio=None)
        assert respuestas() == antes


def test_el_corredor_no_recibe_nada_de_la_administracion(personas, c, tmp_path):
    """FR-027: ni autor, ni estado, ni audiencia, ni versión, ni dónde está guardado el archivo."""
    f = con_archivos(c)
    resumen = hacer(c, alta(c, "resumen_economico"), "publicar").json()
    with sesion(personas, ANA, media_dir=str(tmp_path)) as x:
        detalle = x.get(f"{SECCION}/{f['id']}")
        textos = detalle.text + x.get(SECCION).text + x.get(f"{SECCION}/{resumen['id']}").text
    assert detalle.json().keys() == {
        *("id", "tipo", "categoria", "titulo", "fecha", "ejercicio", "extracto", "cuerpo"),
        *("tiene_texto", "archivo", "foto", "partidas", "total_centimos"),
    }
    for dato in ("admin", "autor", "estado", "audiencia", "version", "privado/", "publicada"):
        assert f'"{dato}' not in textos and "privado/" not in textos, dato


# ── El archivo y la foto (SC-006, FR-030) ────────────────────────────────────────────────────


def test_como_se_entregan_el_pdf_y_la_foto(personas, c, tmp_path):
    con_datos = codificar(imagen(), exif=_exif(), comment=SECRETO)
    assert SECRETO.encode() in con_datos
    f = hacer(
        c,
        alta(
            c,
            adjunto_id=subir_pdf(c, nombre="Acta «final» 2026.pdf"),
            foto_id=subir_foto(c, con_datos),
            foto_alt="Una foto",
        ),
        "publicar",
    ).json()
    claves = [k for (k,) in consultar(personas, "SELECT clave FROM archivos_privados ORDER BY id")]
    with sesion(personas, ANA, media_dir=str(tmp_path)) as x:
        pdf, foto = (x.get(d) for d in direcciones(f)[1:])
        assert pdf.content == PDF and pdf.headers["content-type"] == "application/pdf"
        assert pdf.headers["content-disposition"].startswith('attachment; filename="Acta')
        assert foto.headers["content-type"] == "image/jpeg"
        assert foto.headers["content-disposition"] == 'attachment; filename="foto.jpg"'
        assert SECRETO.encode() not in foto.content and LUGAR not in foto.content
        assert b"Exif" not in foto.content
        for r in (pdf, foto):
            assert r.headers["cache-control"] == "private, no-store" and "etag" not in r.headers
            assert r.headers["x-content-type-options"] == "nosniff"
        for clave in claves:
            for d in (clave, clave.removeprefix("privado/"), clave.replace("/", "%2F")):
                assert x.get(f"/media/{d}").status_code == 404
    # El panel los ve en cualquier estado, con la misma respuesta.
    hacer(c, f, "retirar", motivo=MOTIVO)
    assert c.get(f"{ARCHIVOS_PANEL}/{f['archivo']['id']}").content == PDF
    assert c.get(f"{ARCHIVOS_PANEL}/{f['foto']['id']}").content == foto.content


# ── La web pública (SC-008, FR-035) ──────────────────────────────────────────────────────────


def test_la_web_publica_no_cambia(base_importada, admin_importado):
    def respuestas():
        return [admin_importado.get("/api/content", params=p).content for p in ({}, {"admin": 1})]

    antes = respuestas()
    for tipo in ("boletin", "documento", "resumen_economico"):
        for audiencia in ("socios", "cuentas"):
            anio = 2026 if audiencia == "socios" else 2025
            publicacion(
                base_importada,
                tipo,
                titulo="TITULO-RESERVADO",
                audiencia=audiencia,
                ejercicio=anio,
            )
    despues = respuestas()
    assert despues == antes and b"RESERVADO" not in b"".join(despues)


# ── Permisos de cada ruta (FR-034) ───────────────────────────────────────────────────────────

CORREDOR = [
    ("GET", SECCION),
    ("GET", f"{SECCION}/publicaciones"),
    ("GET", f"{SECCION}/1"),
]
DEL_PANEL = [
    ("GET", PANEL),
    ("POST", PANEL),
    ("GET", f"{PANEL}/1"),
    ("PATCH", f"{PANEL}/1"),
    ("DELETE", f"{PANEL}/1"),
    ("GET", f"{PANEL}/1/vista-previa"),
    ("POST", f"{PANEL}/1/publicar"),
    ("POST", f"{PANEL}/1/retirar"),
]


def _llamar(c, metodo: str, direccion: str, token: str | None = None, **cabeceras):
    if metodo == "GET":
        return c.get(direccion)
    cabeceras |= {"X-CSRF-Token": token} if token else {}
    cuerpo = {} if metodo == "DELETE" else {"json": {}}
    return c.request(metodo, direccion, headers=cabeceras, **cuerpo)


def test_todas_las_rutas_estan_en_la_prueba(base_con_admin):
    with crear_cliente(base_con_admin) as c:
        caminos = c.app.openapi()["paths"]
    reales = {
        (m.upper(), camino.replace("{publicacion_id}", "1"))
        for camino, metodos in caminos.items()
        for m in metodos
        if "/area/asociacion" in camino or "/area/publicaciones" in camino
    }
    assert reales == set(CORREDOR + DEL_PANEL)


def test_permisos_de_cada_ruta(personas):
    url = personas
    with (
        crear_cliente(url, ip="203.0.113.1") as nadie,
        crear_cliente(url, ip="203.0.113.2") as admin,
        crear_cliente(url, ip="203.0.113.3") as ana,
    ):
        entrar(admin)
        entrar_cuenta(ana, ANA)
        for metodo, d in CORREDOR:
            assert _llamar(nadie, metodo, d).status_code == 401, d
            assert _llamar(admin, metodo, d, csrf(admin)).status_code == 401, d
        for metodo, d in DEL_PANEL:
            assert _llamar(nadie, metodo, d).status_code == 401, d
            assert _llamar(ana, metodo, d, csrf_cuenta(ana)).status_code == 401, d
            if metodo != "GET":
                assert _llamar(admin, metodo, d).status_code == 403, d  # sin CSRF
                r = _llamar(admin, metodo, d, csrf(admin), Origin="https://otro.example")
                assert r.status_code == 403, d
    with crear_cliente(url, area_activa="no") as apagada:
        entrar(apagada)
        for metodo, d in CORREDOR + DEL_PANEL:
            r = _llamar(apagada, metodo, d, csrf(apagada))
            assert r.status_code == 404, (metodo, d)


def test_nada_privado_en_los_registros_ni_en_los_errores(personas, c, caplog, monkeypatch):
    for nombre in list(logging.root.manager.loggerDict):
        if nombre.startswith("app"):
            monkeypatch.setattr(logging.getLogger(nombre), "disabled", False)
    caplog.set_level(logging.DEBUG)
    f = con_archivos(c, cuerpo="TEXTO-RESERVADO", extracto="EXTRACTO-RESERVADO")
    claves = [k for (k,) in consultar(personas, "SELECT clave FROM archivos_privados")]
    resumen = {
        "ejercicio": 2026,
        "partidas": [{"concepto": "CONCEPTO-RESERVADO", "importe_centimos": 765432}],
    }
    hacer(c, alta(c, "resumen_economico", **resumen), "publicar")
    errores = [
        cambiar(c, f, titulo="x"),
        cambiar(c, f, cuerpo=""),
        cambiar(c, f, adjunto_id=999),
        cambiar(c, {**f, "version": 9}, cuerpo="OTRO-RESERVADO"),
        hacer(c, f, "publicar"),
        escribir(c, "DELETE", f"{PANEL}/{f['id']}?version={f['version']}"),
        c.get(f"{ARCHIVOS_PANEL}/999"),
    ]
    assert [r.status_code for r in errores] == [400, 400, 400, 409, 409, 409, 404]
    assert cambiar(c, f, cuerpo="OTRO-RESERVADO", adjunto_id=None).status_code == 200
    auditado = str(consultar(personas, "SELECT datos FROM auditoria"))
    for dato in ("RESERVADO", "765432", "acta.pdf", *claves):
        assert dato not in caplog.text, dato
        assert dato not in "".join(r.text for r in errores), dato
        assert dato not in auditado, dato
