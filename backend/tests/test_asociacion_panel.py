"""Feature 023 · el listado del panel y la vista previa (T011; FR-013 y FR-032)."""

import pytest

from tests.publicado import (
    MOTIVO,
    PANEL,
    SECCION,
    alta,
    entrada,
    hacer,
    panel,
    publicacion,
    subir_foto,
    subir_pdf,
)
from tests.salidas import sesion, socio

ANA = "ana@example.test"
VEINTISEIS = [
    ("boletin", "publicada", {"titulo": "Entrada de ENERO", "fecha": "2026-01-10"}),
    ("boletin", "borrador", {"titulo": "Entrada de enero de 2025", "ejercicio": 2025}),
    ("documento", "retirada", {"titulo": "Acta 100 % leída", "ejercicio": 2024}),
    ("documento", "publicada", {"titulo": "Estatutos", "categoria": "estatutos"}),
    ("resumen_economico", "publicada", {"fecha": "2026-12-31"}),
]


@pytest.fixture
def c(base_con_admin, tmp_path):
    with panel(base_con_admin, media_dir=str(tmp_path)) as cliente:
        yield cliente


@pytest.fixture
def varias(base_con_admin):
    return [publicacion(base_con_admin, t, e, **c) for t, e, c in VEINTISEIS]


def test_sin_publicaciones(c):
    assert c.get(PANEL).json() == {"publicaciones": [], "total": 0, "ejercicios": []}


def test_por_fecha_y_con_los_ejercicios_que_hay(c, varias):
    r = c.get(PANEL).json()
    enero, borrador, acta, estatutos, cuentas = varias
    assert [p["id"] for p in r["publicaciones"]] == [cuentas, estatutos, acta, borrador, enero]
    assert (r["total"], r["ejercicios"]) == (5, [2026, 2025, 2024])
    assert r["publicaciones"][1] == {
        "id": estatutos,
        "tipo": "documento",
        "categoria": "estatutos",
        "titulo": "Estatutos",
        "fecha": "2026-03-01",
        "ejercicio": None,
        "audiencia": "socios",
        "estado": "publicada",
    }


@pytest.mark.parametrize(
    "filtros, cuales",
    [
        ({"tipo": "documento"}, [3, 2]),
        ({"estado": "publicada"}, [4, 3, 0]),
        ({"estado": "borrador"}, [1]),
        ({"ejercicio": 2024}, [2]),
        ({"q": " enero "}, [1, 0]),
        ({"q": "%"}, [2]),
        ({"q": "_"}, []),
        ({"tipo": "boletin", "estado": "publicada"}, [0]),
        ({"tipo": "boletin", "estado": "publicada", "ejercicio": 2025}, []),
        ({"q": "enero", "ejercicio": 2025, "estado": "borrador"}, [1]),
        ({"limite": 2}, [4, 3]),
        ({"limite": 2, "desplazamiento": 4}, [0]),
    ],
)
def test_los_filtros_se_suman(c, varias, filtros, cuales):
    r = c.get(PANEL, params=filtros).json()
    assert [p["id"] for p in r["publicaciones"]] == [varias[n] for n in cuales]
    assert r["total"] == (5 if "limite" in filtros else len(cuales))
    assert r["ejercicios"] == [2026, 2025, 2024]


@pytest.mark.parametrize(
    "malo",
    [
        {"tipo": "noticia"},
        {"estado": "todas"},
        {"ejercicio": 1999},
        {"limite": 0},
        {"limite": 101},
        {"desplazamiento": -1},
        {"q": "a" * 101},
    ],
)
def test_un_filtro_no_valido_es_400(c, malo):
    assert c.get(PANEL, params=malo).status_code == 400


@pytest.mark.parametrize("tipo", ["boletin", "documento", "resumen_economico"])
@pytest.mark.parametrize("estado", ["borrador", "publicada", "retirada"])
def test_la_vista_previa_es_lo_que_recibe_el_socio(c, base_con_admin, tmp_path, tipo, estado):
    """FR-013: la misma salida, byte a byte, y en cualquier estado."""
    extra = {"adjunto_id": subir_pdf(c), "extracto": "Un resumen."}
    if tipo == "boletin":
        extra |= {"foto_id": subir_foto(c), "foto_alt": "Una foto"}
    f = alta(c, tipo, **extra)
    if estado != "borrador":
        f = hacer(c, f, "publicar").json()
    previa = c.get(f"{PANEL}/{f['id']}/vista-previa")
    assert previa.status_code == 200
    if estado == "retirada":
        assert hacer(c, f, "retirar", motivo=MOTIVO).status_code == 200
        assert c.get(f"{PANEL}/{f['id']}/vista-previa").content == previa.content
    socio(base_con_admin, ANA)
    with sesion(base_con_admin, ANA, media_dir=str(tmp_path)) as ana:
        r = ana.get(f"{SECCION}/{f['id']}")
        if estado == "publicada":
            assert r.content == previa.content
        else:
            assert r.status_code == 404
    esperado = entrada(tipo)
    assert previa.json()["cuerpo"] == esperado.get("cuerpo", "")
    assert previa.json()["tiene_texto"] is bool(esperado.get("cuerpo"))
