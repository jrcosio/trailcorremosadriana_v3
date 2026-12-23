"""Feature 021 · US5: las rutas en el panel (T026; FR-030)."""

import pytest

from tests.biblioteca import (
    OTRO_TRACK,
    PANEL_RUTAS,
    TRACK,
    acciones_ruta,
    cuerpo_ruta,
    editar,
    estado,
    ordenar,
    ruta,
    ruta_con_track,
)
from tests.conftest import consultar, escribir
from tests.salidas import ORG, organizador, quedada, subir_track


@pytest.fixture
def olga(base_con_admin) -> int:
    return organizador(base_con_admin)


def _listar(c, **filtros) -> dict:
    r = c.get(PANEL_RUTAS, params=filtros)
    assert r.status_code == 200, r.text
    return r.json()


def _titulos(c, **filtros) -> list[str]:
    return [f["titulo"] for f in _listar(c, **filtros)["elementos"]]


def test_los_estados_suman_todas(cliente_admin, base_con_admin, olga):
    for n in range(5):
        r = ruta(base_con_admin, olga if n % 2 else None, titulo=f"Ruta {n}")
        if n in (1, 2):
            estado(base_con_admin, r, "retirada")
    assert _titulos(cliente_admin) == ["Ruta 0", "Ruta 3", "Ruta 4"]
    assert _titulos(cliente_admin, estado="retiradas") == ["Ruta 1", "Ruta 2"]
    assert _titulos(cliente_admin, estado="todas") == [f"Ruta {n}" for n in range(5)]
    pagina = _listar(cliente_admin, estado="todas", limite=2, desplazamiento=4)
    assert ([f["titulo"] for f in pagina["elementos"]], pagina["total"]) == (["Ruta 4"], 5)
    for malo in ({"estado": "x"}, {"dificultad": "x"}, {"distancia": "x"}, {"q": "x" * 101}):
        assert cliente_admin.get(PANEL_RUTAS, params=malo).status_code == 400, malo


def test_busqueda_y_filtros(cliente_admin, base_con_admin):
    ruta(base_con_admin, titulo="Vuelta al Pico", punto_salida="Ermita", dificultad="alta")
    ruta(base_con_admin, titulo="Por el río", punto_salida="Bajo el pico", distancia_km=5)
    ruta(base_con_admin, titulo="Al 100 % de fuerza", distancia_km=25)
    assert _titulos(cliente_admin, q=" PICO ") == ["Por el río", "Vuelta al Pico"]
    assert _titulos(cliente_admin, q="ermita") == ["Vuelta al Pico"]
    assert _titulos(cliente_admin, q="%") == ["Al 100 % de fuerza"]
    assert _titulos(cliente_admin, q="_") == []
    assert _titulos(cliente_admin, q="pico", dificultad="alta") == ["Vuelta al Pico"]
    assert _titulos(cliente_admin, distancia="hasta-10") == ["Por el río"]
    assert _titulos(cliente_admin, distancia="mas-20", dificultad="alta") == []


def test_quien_la_creo_y_si_sigue_organizando(cliente_admin, base_con_admin, olga):
    ruta(base_con_admin, olga, titulo="De Olga")
    ruta(base_con_admin, titulo="Del panel")

    def autores() -> list:
        return [f["autor"] for f in _listar(cliente_admin)["elementos"]]

    nombre = "Olga Ficticia Ruiz"
    assert autores() == [{"cuenta_id": olga, "nombre": nombre, "vigente": True}, None]
    consultar(
        base_con_admin,
        "UPDATE designaciones_organizador SET revocada_en = now(), motivo = 'Fin'",
    )
    assert autores() == [{"cuenta_id": olga, "nombre": nombre, "vigente": False}, None]


def test_crear_editar_retirar_y_publicar(cliente_admin, base_con_admin):
    archivo = subir_track(cliente_admin, TRACK, panel=True, para="ruta").json()["id"]
    r = escribir(cliente_admin, "POST", PANEL_RUTAS, json=cuerpo_ruta(gpx_id=archivo))
    assert r.status_code == 201, r.text
    f = r.json()
    assert (f["autor"], f["estado"], f["version"], f["gpx"]["id"]) == (
        None,
        "publicada",
        1,
        archivo,
    )
    assert f["perfil"]["puntos"][0][0] == 0
    f = editar(cliente_admin, f, panel=True, titulo="Corregida").json()
    assert (f["titulo"], f["version"]) == ("Corregida", 2)
    f = ordenar(cliente_admin, f["id"], "retirar", 2, panel=True).json()
    assert f["estado"] == "retirada"
    assert ordenar(cliente_admin, f["id"], "retirar", 3, panel=True).status_code == 409
    assert ordenar(cliente_admin, f["id"], "publicar", 2, panel=True).status_code == 409
    f = ordenar(cliente_admin, f["id"], "publicar", 3, panel=True).json()
    assert (f["estado"], f["version"]) == ("publicada", 4)
    assert [a[:2] for a in acciones_ruta(base_con_admin)] == [
        (f"ruta.{a}", "administrador") for a in ("creada", "editada", "retirada", "publicada")
    ]


@pytest.mark.parametrize(
    ("campo", "valor", "etiqueta"),
    [
        ("titulo", "ab", "título"),
        ("descripcion", "ab", "descripción del recorrido"),
        ("punto_salida", "", "punto de salida"),
        ("distancia_km", 0, "distancia"),
        ("wikiloc_url", "https://otro.example/", "enlace a Wikiloc"),
        ("gpx_id", 999, "track GPX"),
    ],
)
def test_las_mismas_reglas_que_su_autor(cliente_admin, campo, valor, etiqueta):
    r = escribir(cliente_admin, "POST", PANEL_RUTAS, json=cuerpo_ruta(**{campo: valor}))
    assert r.status_code == 400
    assert r.json()["error"].startswith(f"Revisa el campo «{etiqueta}»")


def test_edita_la_de_cualquiera(base_con_admin, cliente_admin, olga):
    """También con la designación de su autora revocada: alguien tiene que mantenerla."""
    r = ruta(base_con_admin, olga)
    consultar(
        base_con_admin,
        "UPDATE designaciones_organizador SET revocada_en = now(), motivo = 'Fin'",
    )
    f = cliente_admin.get(f"{PANEL_RUTAS}/{r}").json()
    archivo = subir_track(cliente_admin, OTRO_TRACK, panel=True, para="ruta").json()["id"]
    f = editar(cliente_admin, f, panel=True, dificultad="baja", gpx_id=archivo).json()
    assert (f["dificultad"], f["autor"]["cuenta_id"]) == ("baja", olga)
    assert cliente_admin.get(f"/api/admin/area/archivos/{archivo}").content == OTRO_TRACK


def test_ficha_con_sus_quedadas(cliente_admin, base_con_admin, olga):
    r = ruta(base_con_admin, olga)
    q = quedada(base_con_admin, olga, ruta_id=r)
    f = cliente_admin.get(f"{PANEL_RUTAS}/{r}").json()
    assert ([x["id"] for x in f["quedadas"]], f["total_quedadas"]) == ([q], 1)
    assert cliente_admin.get(f"{PANEL_RUTAS}/999").status_code == 404


def test_un_track_suelto_no_se_descarga(cliente_admin, base_con_admin, olga, tmp_path):
    archivo = subir_track(cliente_admin, TRACK, panel=True, para="ruta").json()["id"]
    assert cliente_admin.get(f"/api/admin/area/archivos/{archivo}").status_code == 404
    ajeno = ruta_con_track(base_con_admin, tmp_path, correo=ORG)
    # Uno que ya cuelga de otra ruta no se puede enlazar a una nueva.
    r = escribir(cliente_admin, "POST", PANEL_RUTAS, json=cuerpo_ruta(gpx_id=ajeno["gpx"]["id"]))
    assert r.status_code == 400
