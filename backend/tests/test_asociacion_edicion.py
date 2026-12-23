"""Feature 023 · US1 y US6: preparar un borrador y cambiarlo (T011)."""

from datetime import UTC, datetime

import pytest

from app.models import Publicacion
from app.schemas.area_asociacion import PublicacionNueva
from app.services import publicaciones
from app.services.errores import Conflicto
from tests.conftest import PDF, consultar, crear_admin, crear_cliente, entrar, escribir
from tests.corredores import admin_de, en_sesion
from tests.publicado import (
    ARCHIVOS_PANEL,
    COMPLETAS,
    PANEL,
    acciones,
    alta,
    cambiar,
    entrada,
    panel,
    publicacion,
    subir_foto,
    subir_pdf,
)
from tests.salidas import subir_track
from tests.test_ventajas_concurrencia import _a_la_vez

TIPOS = tuple(COMPLETAS)
CONCEPTOS = [("Uno", 100), ("Dos", 0), ("Tres", 250)]


def revisa(campo: str) -> dict[str, str]:
    return {"error": f"Revisa el campo «{campo}»."}


def conceptos(*pares: tuple[str, int]) -> list[dict]:
    return [{"concepto": c, "importe_centimos": i} for c, i in pares]


@pytest.fixture
def c(base_con_admin, tmp_path):
    with panel(base_con_admin, media_dir=str(tmp_path)) as cliente:
        yield cliente


# ── Alta ─────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("tipo", TIPOS)
def test_basta_con_el_tipo_y_el_titulo(c, base_con_admin, tipo):
    """FR-010 y FR-011: siempre en borrador, para socios y con fecha de hoy."""
    r = escribir(c, "POST", PANEL, json={"tipo": tipo, "titulo": "  Solo un título  "})
    assert r.status_code == 201, r.text
    f = r.json()
    hoy = datetime.now(UTC).astimezone(publicaciones.MADRID).date().isoformat()
    assert (f["titulo"], f["fecha"], f["estado"], f["audiencia"]) == (
        "Solo un título",
        hoy,
        "borrador",
        "socios",
    )
    assert (f["version"], f["autor"], f["cuerpo"], f["extracto"]) == (1, "admin", "", "")
    assert f["ejercicio"] is f["categoria"] is f["foto"] is f["archivo"] is None
    assert f["publicada_en"] is f["retirada_en"] is f["motivo_retirada"] is None
    assert (f["partidas"], f["total_centimos"]) == ([], 0)
    assert f["falta"]
    assert acciones(base_con_admin) == [("publicacion.creada", None, {"tipo": tipo})]


def test_una_entrada_del_boletin_con_todo(c):
    f = alta(
        c,
        extracto=" Un resumen. ",
        cuerpo="## Título\r\n\r\nUn **texto**.\n",
        audiencia="cuentas",
        adjunto_id=(pdf := subir_pdf(c)),
        foto_id=(foto := subir_foto(c)),
        foto_alt="Dos mitades de color",
    )
    assert (f["extracto"], f["cuerpo"]) == ("Un resumen.", "## Título\n\nUn **texto**.")
    assert f["archivo"] == {"id": pdf, "nombre": "acta.pdf", "tamano": len(PDF)}
    assert f["foto"] == {"id": foto, "alt": "Dos mitades de color", "ancho": 400, "alto": 200}
    assert (f["estado"], f["audiencia"], f["falta"]) == ("borrador", "cuentas", [])


def test_un_resumen_conserva_el_orden_de_los_conceptos(c):
    f = alta(c, "resumen_economico", partidas=conceptos(*CONCEPTOS))
    assert f["partidas"] == conceptos(*CONCEPTOS)
    assert f["total_centimos"] == 350


@pytest.mark.parametrize("categoria", ["estatutos", "acta", "convocatoria", "memoria", "otro"])
def test_un_documento_admite_cada_categoria(c, categoria):
    assert alta(c, "documento", categoria=categoria)["categoria"] == categoria


# ── Límites de cada campo ────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "tipo, campo, valor, etiqueta",
    [
        ("boletin", "tipo", "noticia", "tipo de publicación"),
        ("boletin", "titulo", "ab", "título"),
        ("boletin", "titulo", "a" * 201, "título"),
        ("boletin", "titulo", "Dos\nlíneas", "título"),
        ("boletin", "titulo", None, "título"),
        ("boletin", "fecha", "1999-12-31", "fecha"),
        ("boletin", "fecha", "2101-01-01", "fecha"),
        ("boletin", "fecha", "2026-02-30", "fecha"),
        ("boletin", "fecha", "2026-02-03T10:00", "fecha"),
        ("boletin", "fecha", None, "fecha"),
        ("boletin", "ejercicio", 1999, "ejercicio"),
        ("boletin", "ejercicio", 2101, "ejercicio"),
        ("boletin", "ejercicio", "2026", "ejercicio"),
        ("documento", "categoria", "factura", "categoría"),
        ("boletin", "extracto", "a" * 501, "extracto"),
        ("boletin", "cuerpo", "a" * 50_001, "texto"),
        ("boletin", "cuerpo", "nulo \x00", "texto"),
        ("boletin", "audiencia", "todos", "quién puede verla"),
        ("boletin", "adjunto_id", 0, "archivo PDF"),
        ("boletin", "adjunto_id", "1", "archivo PDF"),
        ("boletin", "foto_id", True, "foto"),
        ("boletin", "foto_alt", "a" * 201, "descripción de la foto"),
        (
            "resumen_economico",
            "partidas",
            conceptos(*((f"C{n}", 1) for n in range(31))),
            "conceptos",
        ),
        ("resumen_economico", "partidas", conceptos(("Uno", 1), ("uno ", 2)), "conceptos"),
        ("resumen_economico", "partidas", None, "conceptos"),
        ("resumen_economico", "partidas", conceptos(("U", 1)), "concepto"),
        ("resumen_economico", "partidas", conceptos(("a" * 121, 1)), "concepto"),
        ("resumen_economico", "partidas", conceptos(("Uno", -1)), "importe"),
        ("resumen_economico", "partidas", conceptos(("Uno", 1_000_000_001)), "importe"),
        ("resumen_economico", "partidas", conceptos(("Uno", 12.5)), "importe"),
        # Lo que no es de ese tipo.
        ("boletin", "categoria", "acta", "categoría"),
        ("resumen_economico", "categoria", "acta", "categoría"),
        ("boletin", "partidas", conceptos(("Uno", 1)), "conceptos"),
        ("documento", "partidas", conceptos(("Uno", 1)), "conceptos"),
        ("documento", "foto_alt", "Una foto", "descripción de la foto"),
    ],
)
def test_cada_limite_dice_su_campo(c, base_con_admin, tipo, campo, valor, etiqueta):
    """Al crear y al editar, con el mismo nombre que ve quien lo rellena."""
    r = escribir(c, "POST", PANEL, json={**entrada(tipo), campo: valor})
    assert r.status_code == 400
    assert r.json()["error"].startswith(f"Revisa el campo «{etiqueta}»"), r.text
    assert consultar(base_con_admin, "SELECT count(*) FROM publicaciones") == [(0,)]
    if campo == "tipo":
        return
    f = alta(c, tipo)
    r = cambiar(c, f, **{campo: valor})
    assert r.status_code == 400
    assert r.json()["error"].startswith(f"Revisa el campo «{etiqueta}»"), r.text
    assert c.get(f"{PANEL}/{f['id']}").json() == f


def test_lo_justo_cabe(c):
    f = alta(
        c, titulo="abc", fecha="2000-01-01", ejercicio=2100, extracto="a" * 500, cuerpo="a" * 50_000
    )
    assert (len(f["cuerpo"]), f["fecha"], f["ejercicio"]) == (50_000, "2000-01-01", 2100)
    treinta = conceptos(*((f"Concepto {n}", 1_000_000_000) for n in range(30)))
    f = alta(c, "resumen_economico", partidas=treinta)
    assert f["total_centimos"] == 30_000_000_000


def test_el_tipo_no_se_cambia_ni_se_admiten_campos_de_mas(c):
    f = alta(c)
    for campos in ({"tipo": "documento"}, {"estado": "publicada"}, {"autor_id": 1}):
        assert cambiar(c, f, **campos).status_code == 400
    for campo in ("estado", "publicada_en", "version"):
        r = escribir(c, "POST", PANEL, json=entrada(**{campo: "publicada"}))
        assert r.status_code == 400
    assert escribir(c, "PATCH", f"{PANEL}/{f['id']}", json={"titulo": "Otro"}).json() == revisa(
        "versión"
    )


# ── Archivos ─────────────────────────────────────────────────────────────────────────────────


def test_solo_vale_un_archivo_propio_suelto_y_de_su_hueco(c, base_con_admin, tmp_path):
    """R2: ni el de otra persona, ni uno usado, ni una foto como PDF, ni un track."""
    pdf, foto = subir_pdf(c), subir_foto(c)
    track = subir_track(c, panel=True).json()["id"]
    usado = subir_pdf(c)
    alta(c, "documento", adjunto_id=usado)
    crear_admin(base_con_admin, "otra")
    with crear_cliente(base_con_admin, media_dir=str(tmp_path)) as otra:
        assert entrar(otra, "otra").status_code == 200
        ajeno = subir_pdf(otra)
    malos = {
        "adjunto_id": (foto, track, usado, ajeno, 9999),
        "foto_id": (pdf, track, usado, 9999),
    }
    f = alta(c)
    for hueco, archivos in malos.items():
        etiqueta = "archivo PDF" if hueco == "adjunto_id" else "foto"
        for archivo in archivos:
            datos = {hueco: archivo, "foto_alt": "Una foto"}
            for r in (
                escribir(c, "POST", PANEL, json=entrada(**datos)),
                cambiar(c, f, **datos),
            ):
                assert r.status_code == 400, (hueco, archivo)
                assert r.json()["error"].startswith(f"Revisa el campo «{etiqueta}»: vuelve")
    sueltos = consultar(
        base_con_admin, "SELECT count(*) FROM archivos_privados WHERE recurso_id IS NULL"
    )
    assert sueltos == [(4,)]


@pytest.mark.parametrize("tipo", ["documento", "resumen_economico"])
def test_la_foto_es_del_boletin(c, tipo):
    r = escribir(c, "POST", PANEL, json=entrada(tipo, foto_id=subir_foto(c), foto_alt="Una"))
    assert r.status_code == 400 and "«foto»" in r.json()["error"]


def test_una_foto_necesita_su_descripcion(c):
    """FR-009: al crear, al ponerla y al quitarle el texto."""
    foto = subir_foto(c)
    error = {"error": publicaciones.FOTO_SIN_DESCRIPCION}
    r = escribir(c, "POST", PANEL, json=entrada(foto_id=foto, foto_alt="  "))
    assert (r.status_code, r.json()) == (400, error)
    f = alta(c)
    assert cambiar(c, f, foto_id=foto).json() == error
    f = cambiar(c, f, foto_id=foto, foto_alt="Una foto").json()
    assert cambiar(c, f, foto_alt="").json() == error
    f = cambiar(c, f, foto_id=None, foto_alt="").json()
    assert f["foto"] is None


def test_sustituir_o_quitar_borra_el_anterior(c, base_con_admin, tmp_path):
    """FR-031: del disco y de la base, y solo después de guardar."""

    def en_disco() -> int:
        return len([p for p in (tmp_path / "privado").rglob("*") if p.is_file()])

    uno, dos, foto = subir_pdf(c), subir_pdf(c), subir_foto(c)
    f = alta(c, adjunto_id=uno, foto_id=foto, foto_alt="Una foto")
    assert en_disco() == 3
    # Rechazada: nada cambia.
    assert cambiar(c, {**f, "version": 7}, adjunto_id=dos).status_code == 409
    assert en_disco() == 3 and c.get(f"{ARCHIVOS_PANEL}/{uno}").status_code == 200
    f = cambiar(c, f, adjunto_id=dos).json()
    assert f["archivo"]["id"] == dos and en_disco() == 2
    assert [c.get(f"{ARCHIVOS_PANEL}/{i}").status_code for i in (uno, dos)] == [404, 200]
    f = cambiar(c, f, adjunto_id=None, foto_id=None).json()
    assert f["archivo"] is f["foto"] is None and en_disco() == 0
    assert consultar(base_con_admin, "SELECT count(*) FROM archivos_privados") == [(0,)]


def test_guardar_el_mismo_archivo_no_lo_toca(c, base_con_admin):
    f = alta(c, adjunto_id=(pdf := subir_pdf(c)))
    g = cambiar(c, f, adjunto_id=pdf, titulo="Otro título").json()
    assert g["archivo"] == f["archivo"] and g["version"] == 2
    assert acciones(base_con_admin)[-1][2] == {"campos": ["titulo"]}


# ── Edición ──────────────────────────────────────────────────────────────────────────────────


def test_solo_cambia_lo_que_llega(c, base_con_admin):
    f = alta(c, extracto="Un resumen.")
    g = cambiar(c, f, titulo="Otro título").json()
    distinto = {k for k in f if f[k] != g[k]}
    assert distinto == {"titulo", "version", "actualizado_en"} and g["version"] == 2
    g = cambiar(c, g, ejercicio=None, extracto="").json()
    assert (g["ejercicio"], g["extracto"], g["version"]) == (None, "", 3)
    # La auditoría dice qué campos, nunca qué ponía (FR-020, FR-035).
    assert [a[2] for a in acciones(base_con_admin)] == [
        {"tipo": "boletin"},
        {"campos": ["titulo"]},
        {"campos": ["ejercicio", "extracto"]},
    ]


def test_guardar_sin_cambios_no_deja_rastro(c, base_con_admin):
    f = alta(c, "resumen_economico")
    iguales = {k: f[k] for k in ("titulo", "fecha", "ejercicio", "partidas", "audiencia")}
    assert cambiar(c, f, **iguales).json() == f
    assert cambiar(c, f).json() == f
    assert len(acciones(base_con_admin)) == 1


def test_los_conceptos_se_sustituyen_enteros(c, base_con_admin):
    """Reordenar, quitar, añadir y corregir a la vez (R9)."""
    f = alta(c, "resumen_economico", partidas=conceptos(*CONCEPTOS))
    nuevos = conceptos(("Tres", 250), ("Uno", 101), ("Cuatro", 5))
    g = cambiar(c, f, partidas=nuevos).json()
    assert g["partidas"] == nuevos and g["total_centimos"] == 356
    al_reves = conceptos(*reversed(CONCEPTOS))
    g = cambiar(c, g, partidas=al_reves).json()
    assert g["partidas"] == al_reves
    assert consultar(
        base_con_admin, "SELECT concepto, orden FROM partidas_ejercicio ORDER BY orden"
    ) == [("Tres", 0), ("Dos", 1), ("Uno", 2)]
    assert cambiar(c, g, partidas=[]).json()["partidas"] == []


def test_una_version_anticuada_no_sobrescribe(c):
    f = alta(c)
    assert cambiar(c, f, titulo="El de otra persona").status_code == 200
    r = cambiar(c, f, titulo="El mío")
    assert (r.status_code, r.json()) == (409, {"error": Conflicto().mensaje})
    assert c.get(f"{PANEL}/{f['id']}").json()["titulo"] == "El de otra persona"


def test_dos_ediciones_a_la_vez(base_con_admin):
    """FR-020: entra una y la otra recibe el conflicto, sin mezclar."""
    url, admin = base_con_admin, admin_de(base_con_admin)

    def editar(titulo: str, ejercicio: int):
        datos = {"titulo": titulo, "ejercicio": ejercicio}
        return lambda db: publicaciones.editar(db, i, 1, datos, admin)

    for _ in range(5):
        i = publicacion(url, estado="borrador")
        errores = _a_la_vez(url, editar("Uno", 2021), editar("Dos", 2022))
        assert sorted(type(e).__name__ for e in errores) == ["Conflicto", "NoneType"]
        final = consultar(url, "SELECT titulo, ejercicio FROM publicaciones WHERE id = :i", i=i)
        assert final in ([("Uno", 2021)], [("Dos", 2022)])


def test_lo_que_no_existe_es_404(c):
    error = {"error": publicaciones.NO_EXISTE}
    f = {"id": 999, "version": 1}
    for r in (
        c.get(f"{PANEL}/999"),
        c.get(f"{PANEL}/999/vista-previa"),
        cambiar(c, f, titulo="Otro"),
        escribir(c, "DELETE", f"{PANEL}/999?version=1"),
    ):
        assert (r.status_code, r.json()) == (404, error)


def test_si_se_borra_a_quien_la_escribio_queda_sin_autor(c, base_con_admin):
    crear_admin(base_con_admin, "otra")
    otra = consultar(base_con_admin, "SELECT id FROM administradores WHERE usuario = 'otra'")[0][0]
    datos = PublicacionNueva(**entrada()).datos()
    i = en_sesion(base_con_admin, lambda db: publicaciones.crear(db, datos, otra))
    assert c.get(f"{PANEL}/{i}").json()["autor"] == "otra"
    consultar(base_con_admin, "DELETE FROM administradores WHERE id = :i", i=otra)
    assert c.get(f"{PANEL}/{i}").json()["autor"] is None
    assert en_sesion(base_con_admin, lambda db: db.get_one(Publicacion, i).autor_id) is None
