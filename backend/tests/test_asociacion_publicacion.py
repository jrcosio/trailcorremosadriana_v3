"""Feature 023 · US2, US6 y US8: publicar, corregir, retirar y borrar (T012)."""

import pytest

from app.services import publicaciones
from app.services.errores import Conflicto
from app.storage import AlmacenamientoNoDisponible
from tests.conftest import consultar, escribir
from tests.corredores import admin_de
from tests.publicado import (
    ARCHIVOS_PANEL,
    MOTIVO,
    PANEL,
    acciones,
    alta,
    cambiar,
    hacer,
    panel,
    publicacion,
    subir_foto,
    subir_pdf,
)
from tests.test_ventajas_concurrencia import _a_la_vez

TIPOS = ("boletin", "documento", "resumen_economico")
CONFIRMA = {"error": publicaciones.SIN_CONFIRMAR}


@pytest.fixture
def c(base_con_admin, tmp_path):
    with panel(base_con_admin, media_dir=str(tmp_path)) as cliente:
        yield cliente


def _ver(c, f: dict) -> dict:
    return c.get(f"{PANEL}/{f['id']}").json()


# ── Publicar ─────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "tipo, vacio, falta, mensaje",
    [
        (
            "boletin",
            {"ejercicio": None, "cuerpo": ""},
            ["el ejercicio", "el texto"],
            "el ejercicio y el texto",
        ),
        ("boletin", {"cuerpo": ""}, ["el texto"], "el texto"),
        (
            "documento",
            {"categoria": None, "cuerpo": ""},
            ["la categoría", "un archivo PDF o un texto"],
            "la categoría y un archivo PDF o un texto",
        ),
        (
            "resumen_economico",
            {"ejercicio": None, "partidas": []},
            ["el ejercicio", "al menos un concepto"],
            "el ejercicio y al menos un concepto",
        ),
    ],
)
def test_no_se_publica_incompleta(c, base_con_admin, tipo, vacio, falta, mensaje):
    """FR-012: dice todo lo que falta, y no solo lo primero."""
    f = alta(c, tipo, **vacio)
    assert f["falta"] == falta
    r = hacer(c, f, "publicar")
    assert (r.status_code, r.json()) == (409, {"error": f"Antes de publicar falta: {mensaje}."})
    assert _ver(c, f) == f
    assert [a[0] for a in acciones(base_con_admin)] == ["publicacion.creada"]


@pytest.mark.parametrize("tipo", TIPOS)
def test_publicar(c, base_con_admin, tipo):
    f = alta(c, tipo)
    assert f["falta"] == []
    r = hacer(c, f, "publicar")
    assert r.status_code == 200, r.text
    g = r.json()
    assert (g["estado"], g["version"], g["retirada_en"]) == ("publicada", 2, None)
    assert g["publicada_en"]
    assert acciones(base_con_admin)[-1] == ("publicacion.publicada", None, {"audiencia": "socios"})
    # Dos veces, no.
    r = hacer(c, g, "publicar")
    assert (r.status_code, r.json()) == (409, {"error": publicaciones.YA_PUBLICADA})


def test_a_un_documento_le_basta_su_archivo(c):
    f = alta(c, "documento", cuerpo="", adjunto_id=subir_pdf(c))
    assert f["falta"] == [] and hacer(c, f, "publicar").status_code == 200


def test_para_todas_las_cuentas_hay_que_confirmarlo(c, base_con_admin):
    """FR-016, al publicar."""
    f = alta(c, "documento", audiencia="cuentas")
    for datos in ({}, {"confirma_audiencia": False}):
        r = hacer(c, f, "publicar", **datos)
        assert (r.status_code, r.json()) == (400, CONFIRMA)
    assert _ver(c, f)["estado"] == "borrador"
    assert hacer(c, f, "publicar", confirma_audiencia=True).status_code == 200
    assert acciones(base_con_admin)[-1][2] == {"audiencia": "cuentas"}


def test_una_version_anticuada_no_publica_ni_retira(c):
    f = alta(c)
    cambiar(c, f, titulo="Otro título")
    assert hacer(c, f, "publicar").json() == {"error": Conflicto().mensaje}
    f = hacer(c, _ver(c, f), "publicar").json()
    assert hacer(c, {**f, "version": 1}, "retirar", motivo=MOTIVO).status_code == 409
    assert _ver(c, f)["estado"] == "publicada"


# ── Corregir lo ya publicado (FR-015 y FR-016) ───────────────────────────────────────────────


@pytest.mark.parametrize(
    "tipo, vacio, falta",
    [
        ("boletin", {"cuerpo": ""}, "el texto"),
        ("boletin", {"cuerpo": "", "ejercicio": None}, "el ejercicio ni el texto"),
        ("documento", {"categoria": None}, "la categoría"),
        ("documento", {"cuerpo": ""}, "un archivo PDF o un texto"),
        ("resumen_economico", {"partidas": []}, "al menos un concepto"),
        ("resumen_economico", {"ejercicio": None}, "el ejercicio"),
    ],
)
def test_una_publicada_no_puede_quedar_incompleta(c, tipo, vacio, falta):
    f = hacer(c, alta(c, tipo), "publicar").json()
    r = cambiar(c, f, titulo="Otro título", **vacio)
    assert r.status_code == 400
    assert r.json() == {"error": f"Está publicada y no puede quedarse sin {falta}. Retírala antes."}
    assert _ver(c, f) == f
    # Retirada, sí.
    f = hacer(c, f, "retirar", motivo=MOTIVO).json()
    assert cambiar(c, f, **vacio).status_code == 200


def test_quitarle_el_archivo_a_un_documento_publicado(c):
    f = hacer(c, alta(c, "documento", cuerpo="", adjunto_id=(pdf := subir_pdf(c))), "publicar")
    f = f.json()
    assert cambiar(c, f, adjunto_id=None).status_code == 400
    assert c.get(f"{ARCHIVOS_PANEL}/{pdf}").status_code == 200
    f = cambiar(c, f, adjunto_id=None, cuerpo="Ahora va escrito.").json()
    assert f["archivo"] is None and c.get(f"{ARCHIVOS_PANEL}/{pdf}").status_code == 404


def test_corregir_una_publicada_no_la_vuelve_a_publicar(c, base_con_admin):
    f = hacer(c, alta(c), "publicar").json()
    g = cambiar(c, f, titulo="Sin la errata").json()
    assert (g["estado"], g["publicada_en"], g["version"]) == ("publicada", f["publicada_en"], 3)
    assert acciones(base_con_admin)[-1] == ("publicacion.editada", None, {"campos": ["titulo"]})


def test_ampliar_quien_la_ve_exige_confirmarlo(c, base_con_admin):
    """FR-016, al editar: solo cuando empieza a verla cualquier cuenta."""
    f = hacer(c, alta(c), "publicar").json()
    for datos in ({}, {"confirma_audiencia": False}):
        r = cambiar(c, f, audiencia="cuentas", **datos)
        assert (r.status_code, r.json()) == (400, CONFIRMA)
    f = cambiar(c, f, audiencia="cuentas", confirma_audiencia=True).json()
    assert f["audiencia"] == "cuentas"
    assert acciones(base_con_admin)[-1][2] == {"audiencia": "cuentas", "campos": ["audiencia"]}
    # Ya la veían todas: otra corrección no lo pregunta. Reducirla, tampoco.
    f = cambiar(c, f, titulo="Sin la errata", audiencia="cuentas").json()
    f = cambiar(c, f, audiencia="socios").json()
    assert (f["audiencia"], f["version"]) == ("socios", 5)
    # En borrador no la ve nadie: se pregunta al publicar.
    assert cambiar(c, alta(c), audiencia="cuentas").status_code == 200


# ── Retirar y volver a publicar (FR-017 y FR-018) ────────────────────────────────────────────


@pytest.mark.parametrize("motivo", ["", "  ab ", "a" * 501, "a" * 2001, None, 5])
def test_retirar_pide_un_motivo(c, motivo):
    f = hacer(c, alta(c), "publicar").json()
    r = hacer(c, f, "retirar", motivo=motivo)
    assert r.status_code == 400 and "«motivo»" in r.json()["error"]
    assert _ver(c, f) == f


def test_retirar_y_volver_a_publicar(c, base_con_admin):
    f = hacer(c, alta(c), "publicar").json()
    g = hacer(c, f, "retirar", motivo=f"  {MOTIVO} ").json()
    assert (g["estado"], g["motivo_retirada"], g["publicada_en"]) == (
        "retirada",
        MOTIVO,
        f["publicada_en"],
    )
    assert g["retirada_en"]
    assert acciones(base_con_admin)[-1] == ("publicacion.retirada", MOTIVO, {})
    h = hacer(c, g, "publicar").json()
    assert (h["estado"], h["motivo_retirada"], h["retirada_en"], h["version"]) == (
        "publicada",
        None,
        None,
        4,
    )
    assert h["publicada_en"] > f["publicada_en"]


@pytest.mark.parametrize("estado", ["borrador", "retirada"])
def test_solo_se_retira_lo_publicado(c, base_con_admin, estado):
    i = publicacion(base_con_admin, estado=estado)
    f = _ver(c, {"id": i})
    r = hacer(c, f, "retirar", motivo=MOTIVO)
    assert (r.status_code, r.json()) == (409, {"error": publicaciones.NO_PUBLICADA})


# ── Un resumen publicado por ejercicio (FR-029) ──────────────────────────────────────────────


def test_un_solo_resumen_publicado_por_ejercicio(c):
    uno = hacer(c, alta(c, "resumen_economico", titulo="El primero"), "publicar").json()
    dos = alta(c, "resumen_economico", titulo="El segundo")
    error = {
        "error": "Ya hay un resumen publicado de 2026, «El primero». "
        "Retíralo antes de publicar otro."
    }
    r = hacer(c, dos, "publicar")
    assert (r.status_code, r.json()) == (409, error)
    # Otro ejercicio no estorba, pero no se puede pasar después al que ya tiene el suyo.
    dos = cambiar(c, dos, ejercicio=2025).json()
    dos = hacer(c, dos, "publicar").json()
    r = cambiar(c, dos, ejercicio=2026)
    assert (r.status_code, r.json()) == (409, error)
    assert _ver(c, dos)["ejercicio"] == 2025
    # Retirado el primero, sí; y entonces es él quien no puede volver.
    uno = hacer(c, uno, "retirar", motivo=MOTIVO).json()
    assert cambiar(c, dos, ejercicio=2026).status_code == 200
    r = hacer(c, uno, "publicar")
    assert r.status_code == 409 and "«El segundo»" in r.json()["error"]


def test_del_boletin_y_los_documentos_caben_varios(c):
    for tipo in ("boletin", "documento"):
        for _ in range(2):
            assert hacer(c, alta(c, tipo, ejercicio=2026), "publicar").status_code == 200


def test_dos_resumenes_del_mismo_ejercicio_a_la_vez(base_con_admin):
    """R8: aunque las dos personas pasen la comprobación, la base solo admite uno."""
    url, admin = base_con_admin, admin_de(base_con_admin)
    for anio in range(2030, 2036):
        uno, dos = (
            publicacion(url, "resumen_economico", "borrador", ejercicio=anio) for _ in range(2)
        )
        errores = _a_la_vez(
            url,
            *(
                lambda db, i=i: publicaciones.publicar(db, i, 1, admin)  # type: ignore[misc]
                for i in (uno, dos)
            ),
        )
        assert sorted(type(e).__name__ for e in errores) == ["Conflicto", "NoneType"], errores
        [fallo] = [e for e in errores if e]
        assert fallo.mensaje.startswith(f"Ya hay un resumen publicado de {anio}")
        assert consultar(
            url,
            "SELECT count(*) FROM publicaciones WHERE ejercicio = :a AND estado = 'publicada'",
            a=anio,
        ) == [(1,)]


def test_el_mensaje_del_indice_unico(base_con_admin, monkeypatch):
    """La carrera, sin depender del momento: la comprobación previa no ve al otro."""
    url, admin = base_con_admin, admin_de(base_con_admin)
    publicacion(url, "resumen_economico")
    dos = publicacion(url, "resumen_economico", "borrador")
    monkeypatch.setattr(publicaciones, "_sin_otro_resumen", lambda db, p: None)
    [error] = _a_la_vez(url, lambda db: publicaciones.publicar(db, dos, 1, admin))
    assert isinstance(error, Conflicto)
    assert error.mensaje == (
        "Ya hay un resumen publicado de 2026. Retíralo antes de publicar otro."
    )


# ── Borrar (FR-019) ──────────────────────────────────────────────────────────────────────────


def _borrar(c, f: dict, version: int | None = None):
    return escribir(c, "DELETE", f"{PANEL}/{f['id']}?version={version or f['version']}")


@pytest.mark.parametrize("estado", ["borrador", "retirada"])
def test_borrar_se_lleva_los_archivos_y_los_conceptos(c, base_con_admin, tmp_path, estado):
    f = alta(c, adjunto_id=subir_pdf(c), foto_id=subir_foto(c), foto_alt="Una foto")
    if estado == "retirada":
        f = hacer(c, f, "publicar").json()
        f = hacer(c, f, "retirar", motivo=MOTIVO).json()
    assert _borrar(c, f, 99).status_code == 409
    r = _borrar(c, f)
    assert (r.status_code, r.content) == (204, b"")
    assert c.get(f"{PANEL}/{f['id']}").status_code == 404
    assert _borrar(c, f).status_code == 404
    assert consultar(base_con_admin, "SELECT count(*) FROM archivos_privados") == [(0,)]
    assert [p for p in (tmp_path / "privado").rglob("*") if p.is_file()] == []
    assert acciones(base_con_admin)[-1] == (
        "publicacion.borrada",
        None,
        {"tipo": "boletin", "titulo": "Entrada inventada"},
    )
    assert _borrar(c, alta(c, "resumen_economico")).status_code == 204
    assert consultar(base_con_admin, "SELECT count(*) FROM partidas_ejercicio") == [(0,)]


def test_una_publicada_no_se_borra(c):
    f = hacer(c, alta(c), "publicar").json()
    r = _borrar(c, f)
    assert (r.status_code, r.json()) == (409, {"error": publicaciones.NO_SE_BORRA})
    assert _ver(c, f) == f


def test_con_el_almacenamiento_caido_se_borra_y_el_archivo_queda_suelto(
    c, base_con_admin, monkeypatch
):
    """R5: nadie puede descargarlo, y `limpiar-privados` lo recogerá."""
    f = alta(c, adjunto_id=(pdf := subir_pdf(c)))

    def falla(*_):
        raise AlmacenamientoNoDisponible()

    monkeypatch.setattr(type(c.app.state.almacenamiento), "borrar", falla)
    assert _borrar(c, f).status_code == 204
    assert consultar(base_con_admin, "SELECT id, recurso_id FROM archivos_privados") == [
        (pdf, None)
    ]
    assert c.get(f"{ARCHIVOS_PANEL}/{pdf}").status_code == 404
