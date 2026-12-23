"""Feature 021 · US3 y US4: usar una ruta en una quedada, y su enlace (T019 y T022)."""

import threading
from datetime import datetime

import pytest

from app.services import rutas
from app.services.auditoria import Actor
from app.services.fechas import hora_peninsular
from app.storage import AlmacenamientoNoDisponible
from app.storage.local import AlmacenamientoLocal
from tests.biblioteca import (
    OTRO_TRACK,
    PANEL_RUTAS,
    RUTAS,
    TRACK,
    editar,
    estado,
    ordenar,
    ruta,
    ruta_con_track,
)
from tests.conftest import consultar, crear_cuenta, escribir, escribir_cuenta
from tests.salidas import (
    ORG,
    PANEL,
    QUEDADAS,
    acciones,
    caducar,
    con_plaza,
    cuerpo,
    organizador,
    quedada,
    sesion,
    socio,
    subir_track,
)
from tests.test_ventajas_concurrencia import _a_la_vez

ANA = "ana@example.test"
OTRA = "otra@example.test"
NO_DISPONIBLE = {
    "error": "Revisa el campo «ruta de la biblioteca»: ya no está disponible. Elige otra o quítala."
}
SIN_TRACK = {"error": "Esta ruta no tiene track, o ya no está disponible. Vuelve a elegirla."}


@pytest.fixture
def base(base_con_admin):
    organizador(base_con_admin)
    return base_con_admin


@pytest.fixture
def olga(base, tmp_path):
    with sesion(base, ORG, media_dir=str(tmp_path)) as c:
        yield c


def _copiar(c, ruta_id: int, panel: bool = False):
    raiz, enviar = (PANEL_RUTAS, escribir) if panel else (RUTAS, escribir_cuenta)
    return enviar(c, "POST", f"{raiz}/{ruta_id}/copiar-track")


def _publicar(c, **cambios):
    r = escribir_cuenta(c, "POST", QUEDADAS, json=cuerpo(**cambios))
    assert r.status_code == 201, r.text
    return r.json()


def _editar_quedada(c, f: dict, **cambios):
    datos = {k: f[k] for k in cuerpo() if k not in ("gpx_id", "ruta_id", "inicio")}
    return escribir_cuenta(
        c,
        "PATCH",
        f"{QUEDADAS}/{f['id']}",
        json={
            **datos,
            "inicio": hora_peninsular(datetime.fromisoformat(f["inicio"])),
            "gpx_id": f["gpx"]["id"] if f["gpx"] else None,
            "ruta_id": f["ruta"]["id"] if f["ruta"] else None,
            "version": f["version"],
            **cambios,
        },
    )


# ── La quedada es independiente de la ruta (SC-003) ──────────────────────────────────────────


def test_cambiar_y_retirar_la_ruta_no_toca_la_quedada(olga, base, tmp_path):
    r = ruta_con_track(base, tmp_path, descripcion="Descripción original")
    copia = _copiar(olga, r["id"])
    assert copia.status_code == 201, copia.text
    assert copia.json()["id"] != r["gpx"]["id"]
    assert (copia.json()["nombre"], copia.json()["tamano"]) == ("vuelta.gpx", len(TRACK))
    antes = _publicar(
        olga,
        recorrido=r["descripcion"],
        distancia_km=r["distancia_km"],
        desnivel_m=r["desnivel_m"],
        dificultad=r["dificultad"],
        gpx_id=copia.json()["id"],
        ruta_id=r["id"],
    )
    assert antes["ruta"] == {"id": r["id"], "titulo": r["titulo"], "disponible": True}

    def igual(**distinto):
        ahora = olga.get(f"{QUEDADAS}/{antes['id']}").json()
        assert ahora == {**antes, "ruta": {**antes["ruta"], **distinto}}
        assert olga.get(f"/api/area/archivos/{antes['gpx']['id']}").content == TRACK

    nuevo = subir_track(olga, OTRO_TRACK, para="ruta").json()["id"]
    r = editar(
        olga,
        r,
        titulo="Otro título",
        descripcion="Otra",
        punto_salida="Otro sitio",
        distancia_km=5,
        desnivel_m=100,
        dificultad="baja",
        gpx_id=nuevo,
    ).json()
    igual(titulo="Otro título")
    r = ordenar(olga, r["id"], "retirar", r["version"]).json()
    igual(titulo="Otro título", disponible=False)
    r = ordenar(olga, r["id"], "publicar", r["version"]).json()
    r = editar(olga, r, gpx_id=None).json()
    igual(titulo="Otro título")


def test_cambiar_la_quedada_no_toca_la_ruta(olga, base, tmp_path):
    r = ruta_con_track(base, tmp_path)
    f = _publicar(olga, gpx_id=_copiar(olga, r["id"]).json()["id"], ruta_id=r["id"])
    otro = subir_track(olga, OTRO_TRACK).json()["id"]
    f = _editar_quedada(olga, f, distancia_km=3, gpx_id=otro).json()
    f = _editar_quedada(olga, f, gpx_id=None).json()
    assert (f["gpx"], f["ruta"]["id"]) == (None, r["id"])
    ahora = olga.get(f"{RUTAS}/{r['id']}").json()
    assert {**ahora, "quedadas": [], "total_quedadas": 0} == r
    assert ahora["total_quedadas"] == 1
    assert olga.get(f"/api/area/archivos/{r['gpx']['id']}").content == TRACK


# ── Qué ruta se puede elegir (FR-019) ────────────────────────────────────────────────────────


def test_solo_se_elige_una_publicada(olga, base, cliente_admin):
    retirada = ruta(base)
    estado(base, retirada, "retirada")
    for i in (retirada, 999):
        for enviar, c, raiz in (
            (escribir_cuenta, olga, QUEDADAS),
            (escribir, cliente_admin, PANEL),
        ):
            r = enviar(c, "POST", raiz, json=cuerpo(ruta_id=i))
            assert (r.status_code, r.json()) == (400, NO_DISPONIBLE)
    assert consultar(base, "SELECT count(*) FROM quedadas") == [(0,)]


def test_conserva_la_suya_aunque_se_retire(olga, base):
    r, otra, retirada = ruta(base), ruta(base, titulo="Otra"), ruta(base, titulo="Retirada")
    f = _publicar(olga, ruta_id=r)
    for i in (r, retirada):
        estado(base, i, "retirada")
    f = _editar_quedada(olga, f, titulo="Sigue con ella").json()
    assert f["ruta"] == {"id": r, "titulo": "Ruta ficticia", "disponible": False}
    assert _editar_quedada(olga, f, ruta_id=retirada).json() == NO_DISPONIBLE
    f = _editar_quedada(olga, f, ruta_id=otra).json()
    assert f["ruta"] == {"id": otra, "titulo": "Otra", "disponible": True}
    assert acciones(base)[-1][3] == {"campos": ["ruta_id"]}
    # Ya no es la suya: no puede volver a ella mientras siga retirada.
    assert _editar_quedada(olga, f, ruta_id=r).json() == NO_DISPONIBLE
    # Quitar el enlace conserva los datos.
    sin = _editar_quedada(olga, f, ruta_id=None).json()
    assert sin == {**f, "ruta": None, "version": f["version"] + 1}


# ── Copiar el track (FR-018, FR-020) ─────────────────────────────────────────────────────────


def test_la_copia_es_de_quien_la_pide_y_esta_suelta(base, tmp_path):
    r = ruta_con_track(base, tmp_path)
    otra = organizador(base, OTRA)
    with sesion(base, OTRA, media_dir=str(tmp_path)) as c:
        copia = _copiar(c, r["id"]).json()["id"]
        # Hasta que se adjunta, no la descarga nadie, y el original sigue siendo de la ruta.
        assert c.get(f"/api/area/archivos/{copia}").status_code == 404
        assert c.get(f"/api/area/archivos/{r['gpx']['id']}").content == TRACK
        assert consultar(
            base,
            "SELECT recurso_tipo, recurso_id, subido_por_cuenta, analisis FROM archivos_privados "
            "WHERE id = :i",
            i=copia,
        ) == [("quedada", None, otra, None)]
        f = _publicar(c, gpx_id=copia, ruta_id=r["id"])
        assert c.get(f"/api/area/archivos/{copia}").content == TRACK
        assert f["gpx"]["id"] == copia


def test_lo_que_no_se_puede_copiar(olga, base, tmp_path):
    sin_track = ruta(base)
    retirada = ruta_con_track(base, tmp_path)["id"]
    estado(base, retirada, "retirada")
    assert (_copiar(olga, sin_track).status_code, _copiar(olga, sin_track).json()) == (
        404,
        SIN_TRACK,
    )
    for i in (retirada, 999):
        r = _copiar(olga, i)
        assert (r.status_code, r.json()) == (404, {"error": "La ruta no existe."})
    # Con el archivo perdido se dice lo mismo que sin track.
    estado(base, retirada, "publicada")
    for p in (tmp_path / "privado").rglob("*.gpx"):
        p.unlink()
    assert _copiar(olga, retirada).json() == SIN_TRACK
    socio(base, ANA)
    with sesion(base, ANA) as c:
        assert _copiar(c, retirada).status_code == 403
    assert consultar(base, "SELECT count(*) FROM archivos_privados") == [(1,)]


def test_cuenta_como_una_subida(olga, base, tmp_path, cliente_admin):
    r = ruta_con_track(base, tmp_path)["id"]  # una subida
    for _ in range(9):
        assert subir_track(olga).status_code == 201
        assert _copiar(olga, r).status_code == 201
    assert _copiar(olga, r).status_code == 201
    assert (_copiar(olga, r).status_code, subir_track(olga).status_code) == (429, 429)


def test_el_panel_copia_sin_limite(base_con_admin, cliente_admin):
    archivo = subir_track(cliente_admin, TRACK, panel=True, para="ruta").json()["id"]
    r = ruta(base_con_admin, gpx_id=archivo)
    copias = [_copiar(cliente_admin, r, panel=True) for _ in range(21)]
    assert {c.status_code for c in copias} == {201}
    q = escribir(
        cliente_admin, "POST", PANEL, json=cuerpo(gpx_id=copias[0].json()["id"], ruta_id=r)
    ).json()
    assert q["ruta"] == {"id": r, "titulo": "Ruta ficticia", "disponible": True}
    assert cliente_admin.get(f"/api/admin/area/archivos/{q['gpx']['id']}").content == TRACK


def test_con_el_almacenamiento_caido(olga, base, tmp_path):
    class Caido(AlmacenamientoLocal):
        def leer(self, clave: str) -> bytes | None:
            raise AlmacenamientoNoDisponible("caído")

    r = ruta_con_track(base, tmp_path)["id"]
    olga.app.state.almacenamiento = Caido(str(tmp_path))
    assert _copiar(olga, r).status_code == 503
    assert consultar(base, "SELECT count(*) FROM archivos_privados") == [(1,)]


def test_copiar_a_la_vez_que_se_sustituye(base, tmp_path):
    """La ruta retenida impide borrar el track a mitad de la copia (R8)."""
    r = ruta_con_track(base, tmp_path)
    olga = Actor("cuenta", consultar(base, "SELECT id FROM cuentas")[0][0])
    leyendo, seguir = threading.Event(), threading.Event()

    class Lento(AlmacenamientoLocal):
        def leer(self, clave: str) -> bytes | None:
            leyendo.set()
            assert not seguir.wait(0.5), "la edición no ha esperado a la copia"
            return super().leer(clave)

    def copiar(db):
        rutas.copiar_track(db, Lento(str(tmp_path)), olga, r["id"])

    def quitar(db):
        assert leyendo.wait(5)
        from app.schemas.area_rutas import RutaEntrada
        from tests.biblioteca import cuerpo_ruta

        rutas.editar(db, olga, r["id"], 1, RutaEntrada(**cuerpo_ruta()).datos())
        seguir.set()

    assert _a_la_vez(base, copiar, quitar) == [None, None]
    assert consultar(base, "SELECT gpx_id FROM rutas") == [(None,)]
    assert consultar(
        base, "SELECT recurso_tipo, recurso_id FROM archivos_privados ORDER BY id"
    ) == [("ruta", None), ("quedada", None)]


# ── El enlace en la ficha de la quedada (US4, FR-028) ────────────────────────────────────────


def test_a_quien_se_le_dice_de_que_ruta_viene(base):
    olga = consultar(base, "SELECT id FROM cuentas WHERE correo = :c", c=ORG)[0][0]
    r = ruta(base)
    q = quedada(base, olga, ruta_id=r, audiencia="cuentas")
    socio(base, ANA)
    organizador(base, OTRA)
    crear_cuenta(base, "cuenta@example.test")
    antigua = socio(base, "antigua@example.test")
    con_plaza(base, q, antigua)
    caducar(base, antigua)

    def quien_la_ve() -> dict[str, dict | None]:
        vista = {}
        for correo in (ORG, OTRA, ANA, "cuenta@example.test", "antigua@example.test"):
            with sesion(base, correo) as c:
                respuesta = c.get(f"{QUEDADAS}/{q}")
                assert respuesta.status_code == 200
                vista[correo] = respuesta.json()["ruta"]
                # A quien no puede verla tampoco se le cuela por otro campo.
                if vista[correo] is None:
                    assert "Ruta ficticia" not in respuesta.text
        return vista

    enlace = {"id": r, "titulo": "Ruta ficticia", "disponible": True}
    sin = {"cuenta@example.test": None, "antigua@example.test": None}
    assert quien_la_ve() == {ORG: enlace, OTRA: enlace, ANA: enlace, **sin}
    # Retirada: solo quien organiza la quedada sabe que la suya lo está.
    estado(base, r, "retirada")
    assert quien_la_ve() == {ORG: {**enlace, "disponible": False}, OTRA: None, ANA: None, **sin}


def test_una_quedada_sin_ruta(olga):
    assert _publicar(olga)["ruta"] is None
