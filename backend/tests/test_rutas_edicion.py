"""Feature 021 · US1 y US5: crear, editar, retirar y volver a publicar rutas (T010 y T026)."""

import pytest

from app.schemas.area_rutas import RutaEntrada
from app.services import rutas
from app.services.auditoria import Actor
from app.services.errores import Conflicto
from app.storage.local import AlmacenamientoLocal
from tests.biblioteca import (
    OTRO_TRACK,
    RUTAS,
    TRACK,
    WIKILOC,
    acciones_ruta,
    crear,
    cuerpo_ruta,
    editar,
    ordenar,
    ruta,
    ruta_con_track,
)
from tests.conftest import consultar, crear_cuenta, escribir_cuenta
from tests.salidas import ORG, organizador, sesion, subir_track
from tests.test_archivos_privados import _Averiado, _privados
from tests.test_ventajas_concurrencia import _a_la_vez

TRACK_MALO = {"error": "Revisa el campo «track GPX»: vuelve a elegir el archivo."}
OTRA = "otra@example.test"


@pytest.fixture
def base(base_con_admin):
    organizador(base_con_admin)
    return base_con_admin


@pytest.fixture
def olga(base, tmp_path):
    with sesion(base, ORG, media_dir=str(tmp_path)) as c:
        yield c


# ── Crear (US1) ──────────────────────────────────────────────────────────────────────────────


def test_crear_con_todo(olga, base):
    track = subir_track(olga, TRACK, para="ruta").json()
    r = crear(olga, gpx_id=track["id"], wikiloc_url=f"  {WIKILOC} ")
    assert r.status_code == 201, r.text
    f = r.json()
    esperado = cuerpo_ruta(wikiloc_url=WIKILOC)
    for campo in set(esperado) - {"gpx_id"}:
        assert f[campo] == esperado[campo], campo
    analisis = track.pop("analisis")
    assert (f["gpx"], f["perfil"], f["tiene_track"]) == (track, analisis["perfil"], True)
    assert (f["estado"], f["editable"], f["organizador"], f["version"]) == (
        "publicada",
        True,
        True,
        1,
    )
    # No acepta figurar en los listados: ni a sí misma se le muestra de otra forma.
    assert (f["autor"], f["quedadas"], f["total_quedadas"]) == ("Organización", [], 0)
    assert acciones_ruta(base) == [("ruta.creada", "cuenta", None, {})]
    assert consultar(base, "SELECT count(*) FROM correos") == [(0,)]


def test_crear_con_lo_minimo(olga):
    datos = cuerpo_ruta(desnivel_m=0)
    del datos["wikiloc_url"], datos["gpx_id"]
    r = escribir_cuenta(olga, "POST", RUTAS, json=datos)
    assert r.status_code == 201, r.text
    f = r.json()
    assert (f["wikiloc_url"], f["gpx"], f["perfil"], f["tiene_track"]) == (None, None, None, False)
    assert crear(olga, wikiloc_url="  ").json()["wikiloc_url"] is None


@pytest.mark.parametrize(
    ("campo", "valor", "etiqueta"),
    [
        ("titulo", " ab ", "título"),
        ("titulo", "x" * 121, "título"),
        ("titulo", "Dos\nlíneas", "título"),
        ("titulo", "Con\x00nulo", "título"),
        ("titulo", None, "título"),
        ("descripcion", "ab", "descripción del recorrido"),
        ("descripcion", "x" * 1001, "descripción del recorrido"),
        ("descripcion", None, "descripción del recorrido"),
        ("punto_salida", "ab", "punto de salida"),
        ("punto_salida", "x" * 201, "punto de salida"),
        ("punto_salida", "Dos\nlíneas", "punto de salida"),
        ("distancia_km", 0, "distancia"),
        ("distancia_km", 300.01, "distancia"),
        ("distancia_km", 1.234, "distancia"),
        ("distancia_km", "12", "distancia"),
        ("distancia_km", True, "distancia"),
        ("desnivel_m", -1, "desnivel"),
        ("desnivel_m", 20001, "desnivel"),
        ("desnivel_m", 1.5, "desnivel"),
        ("dificultad", "extrema", "dificultad"),
        ("dificultad", None, "dificultad"),
        ("gpx_id", 0, "track GPX"),
        ("gpx_id", 999, "track GPX"),
        ("autor_cuenta_id", 1, "autor_cuenta_id"),
        ("estado", "retirada", "estado"),
    ],
)
def test_cada_limite_de_cada_campo(olga, base, campo, valor, etiqueta):
    r = crear(olga, **{campo: valor})
    assert r.status_code == 400, r.text
    assert r.json()["error"].startswith(f"Revisa el campo «{etiqueta}»")
    assert consultar(base, "SELECT count(*) FROM rutas") == [(0,)]


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("titulo", "x" * 120),
        ("titulo", "abc"),
        ("descripcion", "x" * 1000),
        ("descripcion", "Primero.\n\nDespués."),
        ("punto_salida", "x" * 200),
        ("distancia_km", 0.01),
        ("distancia_km", 300),
        ("desnivel_m", 0),
        ("desnivel_m", 20000),
        ("wikiloc_url", "https://wikiloc.com"),
        ("wikiloc_url", "https://www.wikiloc.com/"),
        ("wikiloc_url", "HTTPS://ES.Wikiloc.com/rutas?a=1#mapa"),
        ("wikiloc_url", "https://ca.m.wikiloc.com/peñasagra"),
        ("wikiloc_url", ("https://wikiloc.com/" + "x" * 300)[:300]),
    ],
)
def test_lo_que_cabe(olga, campo, valor):
    r = crear(olga, **{campo: valor})
    assert r.status_code == 201, r.text
    assert r.json()[campo] == valor


@pytest.mark.parametrize(
    "direccion",
    [
        "http://www.wikiloc.com/ruta",
        "//www.wikiloc.com/ruta",
        "www.wikiloc.com/ruta",
        "javascript:alert(1)//wikiloc.com",
        "https://wikiloc.com.otro.example/ruta",
        "https://falsowikiloc.com/ruta",
        "https://otro.example/wikiloc.com",
        "https://otro.example/?https://wikiloc.com/",
        "https://wikiloc.com@otro.example/",
        "https://persona:clave@wikiloc.com/",
        "https://wikiloc.com:8443/ruta",
        "https://otro.example\\.wikiloc.com/",
        "https://wikiloc.com\\@otro.example/",
        "https://wikiloc.com/a b",
        "https://wikiloc.com/a\nb",
        "https://wi\u212ailoc.com/ruta",
        "https://.wikiloc.com/ruta",
        "https://wikiloc.es/ruta",
        "https://wikiloc.com/" + "x" * 281,
    ],
)
def test_direcciones_que_imitan_a_wikiloc(olga, direccion):
    r = crear(olga, wikiloc_url=direccion)
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «enlace a Wikiloc»."})


def test_el_texto_se_guarda_tal_cual(olga):
    raro = "<b>Sube</b> & baja <script>alert(1)</script>"
    assert crear(olga, descripcion=raro).json()["descripcion"] == raro


def test_el_track_tiene_que_ser_suyo_suelto_y_de_ruta(olga, base, tmp_path):
    organizador(base, OTRA)
    with sesion(base, OTRA, media_dir=str(tmp_path)) as c:
        ajeno = subir_track(c, TRACK, para="ruta").json()["id"]
    de_quedada = subir_track(olga, TRACK).json()["id"]
    propio = subir_track(olga, TRACK, para="ruta").json()["id"]
    for archivo in (ajeno, de_quedada, 999):
        r = crear(olga, gpx_id=archivo)
        assert (r.status_code, r.json()) == (400, TRACK_MALO), archivo
    assert crear(olga, gpx_id=propio).status_code == 201
    r = crear(olga, gpx_id=propio)  # ya cuelga de otra
    assert (r.status_code, r.json()) == (400, TRACK_MALO)
    assert consultar(base, "SELECT count(*) FROM rutas") == [(1,)]


def test_sin_designacion_no_se_crea(base):
    crear_cuenta(base, "cuenta@example.test")
    with sesion(base, "cuenta@example.test") as c:
        r = crear(c)
        assert r.status_code == 403 and "organizar" in r.json()["error"]
        assert subir_track(c, TRACK, para="ruta").status_code == 403


# ── Editar (US5) ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("titulo", "Otro título"),
        ("descripcion", "Otra descripción"),
        ("punto_salida", "Otra fuente"),
        ("distancia_km", 9.87),
        ("desnivel_m", 321),
        ("dificultad", "alta"),
        ("wikiloc_url", WIKILOC),
    ],
)
def test_editar_cada_campo(olga, base, campo, valor):
    f = crear(olga).json()
    r = editar(olga, f, **{campo: valor})
    assert r.status_code == 200, r.text
    assert (r.json()[campo], r.json()["version"]) == (valor, 2)
    assert {k: v for k, v in r.json().items() if k not in (campo, "version")} == {
        k: v for k, v in f.items() if k not in (campo, "version")
    }
    # La auditoría dice qué campo cambia, no su valor (FR-022).
    assert acciones_ruta(base)[-1] == ("ruta.editada", "cuenta", None, {"campos": [campo]})


def test_editar_sin_cambios_no_hace_nada(olga, base):
    f = crear(olga).json()
    assert editar(olga, f).json() == f
    assert [a[0] for a in acciones_ruta(base)] == ["ruta.creada"]


@pytest.mark.parametrize("campo", [*cuerpo_ruta(), "version"])
def test_la_edicion_exige_el_formulario_entero(olga, campo):
    """Un campo que falte no puede vaciar un dato ni quitar el track."""
    f = crear(olga, wikiloc_url=WIKILOC).json()
    datos = {**cuerpo_ruta(wikiloc_url=WIKILOC), "version": 1}
    del datos[campo]
    r = escribir_cuenta(olga, "PATCH", f"{RUTAS}/{f['id']}", json=datos)
    assert r.status_code == 400, r.text
    assert olga.get(f"{RUTAS}/{f['id']}").json() == f


def test_sustituir_y_quitar_el_track(olga, base, tmp_path):
    f = ruta_con_track(base, tmp_path)
    perfil = f["perfil"]
    nuevo = subir_track(olga, OTRO_TRACK, "nuevo.gpx", para="ruta").json()
    viejo = f["gpx"]["id"]
    f = editar(olga, f, gpx_id=nuevo["id"]).json()
    # El perfil es siempre el del track vigente (FR-027) y el que sobra deja de existir.
    assert f["gpx"]["nombre"] == "nuevo.gpx"
    assert f["perfil"] == nuevo["analisis"]["perfil"] != perfil
    assert olga.get(f"/api/area/archivos/{viejo}").status_code == 404
    assert olga.get(f"/api/area/archivos/{nuevo['id']}").content == OTRO_TRACK
    assert len(_privados(str(tmp_path))) == 1
    f = editar(olga, f, gpx_id=None).json()
    assert (f["gpx"], f["perfil"], f["tiene_track"]) == (None, None, False)
    assert _privados(str(tmp_path)) == []
    assert consultar(base, "SELECT count(*) FROM archivos_privados") == [(0,)]


def test_sustituir_con_el_almacenamiento_averiado(base, tmp_path):
    """La edición vale; el archivo que sobra queda suelto, sin que nadie pueda descargarlo."""
    f = ruta_con_track(base, tmp_path)
    with sesion(base, ORG, media_dir=str(tmp_path)) as c:
        c.app.state.almacenamiento = _Averiado(str(tmp_path))
        r = editar(c, f, gpx_id=None)
        assert (r.status_code, r.json()["gpx"]) == (200, None)
        c.app.state.almacenamiento = AlmacenamientoLocal(str(tmp_path))
        assert c.get(f"/api/area/archivos/{f['gpx']['id']}").status_code == 404
    assert consultar(base, "SELECT recurso_tipo, recurso_id FROM archivos_privados") == [
        ("ruta", None)
    ]


def test_un_track_que_no_vale_no_cambia_nada(olga, base, tmp_path):
    f = ruta_con_track(base, tmp_path)
    r = editar(olga, f, titulo="No se guarda", gpx_id=999)
    assert (r.status_code, r.json()) == (400, TRACK_MALO)
    assert olga.get(f"{RUTAS}/{f['id']}").json() == f


# ── Conflictos, retirar y volver a publicar (US5) ────────────────────────────────────────────


def test_datos_anticuados(olga):
    f = crear(olga).json()
    assert editar(olga, f, titulo="Primera").status_code == 200
    for r in (
        editar(olga, f, titulo="Segunda"),
        ordenar(olga, f["id"], "retirar", 1),
        ordenar(olga, f["id"], "publicar", 1),
    ):
        assert r.status_code == 409
    final = olga.get(f"{RUTAS}/{f['id']}").json()
    assert (final["titulo"], final["estado"], final["version"]) == ("Primera", "publicada", 2)


def test_dos_ediciones_a_la_vez(base):
    autor = Actor("cuenta", consultar(base, "SELECT id FROM cuentas")[0][0])
    r = ruta(base, autor.id)

    def cambiar(titulo: str):
        datos = RutaEntrada(**cuerpo_ruta(titulo=titulo)).datos()
        return lambda db: rutas.editar(db, autor, r, 1, datos)

    errores = _a_la_vez(base, cambiar("Una"), cambiar("Otra"), cambiar("Tercera"))
    assert [type(e) for e in errores if e] == [Conflicto, Conflicto]
    assert consultar(base, "SELECT version FROM rutas") == [(2,)]


def test_retirar_y_volver_a_publicar(olga, base):
    f = crear(olga).json()
    r = ordenar(olga, f["id"], "retirar", 1)
    assert r.status_code == 200, r.text
    assert (r.json()["estado"], r.json()["editable"], r.json()["version"]) == ("retirada", True, 2)
    repetida = ordenar(olga, f["id"], "retirar", 2)
    assert (repetida.status_code, repetida.json()) == (
        409,
        {"error": "Esta ruta ya está retirada. Recarga la página."},
    )
    assert olga.get(RUTAS).json()["total"] == 0
    # Se corrige retirada y se vuelve a publicar.
    corregida = editar(olga, r.json(), titulo="Corregida").json()
    assert (corregida["estado"], corregida["version"]) == ("retirada", 3)
    r = ordenar(olga, f["id"], "publicar", 3)
    assert (r.json()["estado"], r.json()["titulo"]) == ("publicada", "Corregida")
    repetida = ordenar(olga, f["id"], "publicar", 4)
    assert (repetida.status_code, repetida.json()) == (
        409,
        {"error": "Esta ruta ya está publicada. Recarga la página."},
    )
    assert [a[0] for a in acciones_ruta(base)] == [
        "ruta.creada",
        "ruta.retirada",
        "ruta.editada",
        "ruta.publicada",
    ]
    assert all(a[1:3] == ("cuenta", None) for a in acciones_ruta(base))


@pytest.mark.parametrize("version", [None, 0, "1", 1.5, True])
def test_la_version_es_obligatoria(olga, version):
    f = crear(olga).json()
    for accion in ("retirar", "publicar"):
        r = ordenar(olga, f["id"], accion, version)
        assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «versión»."})


def test_quien_puede_gestionarla(olga, base, tmp_path):
    """Otro organizador y quien perdió la designación reciben lo mismo que si no existiera."""
    f = ruta_con_track(base, tmp_path)
    organizador(base, OTRA)

    def nadie(c):
        for r in (
            editar(c, f, titulo="Ajena"),
            ordenar(c, f["id"], "retirar", 1),
            ordenar(c, f["id"], "publicar", 1),
            editar(c, {**f, "id": 999}),
        ):
            assert (r.status_code, r.json()) == (404, {"error": "La ruta no existe."})

    with sesion(base, OTRA) as c:
        ajena = c.get(f"{RUTAS}/{f['id']}").json()
        assert (ajena["editable"], ajena["version"], ajena["titulo"]) == (False, None, f["titulo"])
        nadie(c)
    consultar(base, "UPDATE designaciones_organizador SET revocada_en = now(), motivo = 'Fin'")
    nadie(olga)
    assert olga.get(f"{RUTAS}/{f['id']}").status_code == 403
    # Suspendida, ni siquiera tiene sesión.
    consultar(base, "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now()")
    assert editar(olga, f).status_code == 401
    assert consultar(base, "SELECT version, estado FROM rutas") == [(1, "publicada")]


def test_la_del_panel_no_es_de_ningun_organizador(olga, base):
    r = ruta(base)
    f = olga.get(f"{RUTAS}/{r}").json()
    assert (f["autor"], f["editable"]) == ("Organización", False)
    assert ordenar(olga, r, "retirar", 1).status_code == 404
