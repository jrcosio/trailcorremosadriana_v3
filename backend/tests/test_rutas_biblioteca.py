"""Feature 021 · US2 y US4: biblioteca, filtros, ficha y próximas quedadas (T015 y T022)."""

import time

import pytest

from tests.biblioteca import RUTAS, estado, ruta
from tests.conftest import consultar, crear_cuenta
from tests.salidas import (
    ORG,
    QUEDADAS,
    caducar,
    con_plaza,
    designar,
    mover,
    organizador,
    quedada,
    sesion,
    socio,
)

ANA = "ana@example.test"
OTRA = "otra@example.test"


@pytest.fixture
def base(base_con_admin):
    organizador(base_con_admin)
    socio(base_con_admin, ANA)
    return base_con_admin


def _olga(url: str) -> int:
    return consultar(url, "SELECT id FROM cuentas WHERE correo = :c", c=ORG)[0][0]


def _titulos(c, **filtros) -> list[str]:
    r = c.get(RUTAS, params=filtros)
    assert r.status_code == 200, r.text
    return [f["titulo"] for f in r.json()["elementos"]]


# ── Biblioteca (FR-003 a FR-005) ─────────────────────────────────────────────────────────────


def test_vacia_para_quien_puede_verla(base):
    """No se siembra ninguna ruta (FR-033)."""
    for correo, organiza in ((ANA, False), (ORG, True)):
        with sesion(base, correo) as c:
            assert c.get(RUTAS).json() == {
                "elementos": [],
                "total": 0,
                "limite": 25,
                "desplazamiento": 0,
                "organizador": organiza,
            }


def test_por_titulo_como_en_espanol(base):
    """Ni las tildes, ni la «ñ», ni las mayúsculas mandan una ruta al final."""
    for titulo in ("Zarzosa", "nogal", "Ándara", "Ñora", "abedules", "Oso", "Brañas"):
        ruta(base, titulo=titulo)
    gemelas = [ruta(base, titulo="Oso", punto_salida=f"Sitio {n}") for n in range(2)]
    with sesion(base, ANA) as c:
        assert _titulos(c) == [
            "abedules",
            "Ándara",
            "Brañas",
            "nogal",
            "Ñora",
            "Oso",
            "Oso",
            "Oso",
            "Zarzosa",
        ]
        ids = [f["id"] for f in c.get(RUTAS).json()["elementos"] if f["titulo"] == "Oso"]
        assert ids[1:] == gemelas


def test_lo_que_se_ve_de_cada_una(base):
    r = ruta(base, _olga(base), distancia_km=8.25)
    with sesion(base, ANA) as c:
        assert c.get(RUTAS).json()["elementos"] == [
            {
                "id": r,
                "titulo": "Ruta ficticia",
                "punto_salida": "Fuente inventada",
                "distancia_km": 8.25,
                "desnivel_m": 630,
                "dificultad": "media",
                "estado": "publicada",
                "tiene_track": False,
            }
        ]


def test_filtros_y_sus_fronteras(base):
    for km, dificultad in (
        (0.01, "baja"),
        (10, "media"),
        (10.01, "baja"),
        (20, "alta"),
        (20.01, "media"),
        (300, "alta"),
    ):
        ruta(base, titulo=f"{km:06.2f} km", distancia_km=km, dificultad=dificultad)
    with sesion(base, ANA) as c:
        tramos = {t: _titulos(c, distancia=t) for t in ("hasta-10", "10-20", "mas-20")}
        assert tramos == {
            "hasta-10": ["000.01 km", "010.00 km"],
            "10-20": ["010.01 km", "020.00 km"],
            "mas-20": ["020.01 km", "300.00 km"],
        }
        assert _titulos(c, dificultad="media") == ["010.00 km", "020.01 km"]
        assert _titulos(c, dificultad="media", distancia="mas-20") == ["020.01 km"]
        assert _titulos(c, dificultad="baja", distancia="mas-20") == []
        for malo in ({"distancia": "5"}, {"dificultad": "x"}, {"limite": 101}, {"limite": 0}):
            assert c.get(RUTAS, params=malo).status_code == 400, malo


def test_por_paginas(base):
    for n in range(5):
        ruta(base, titulo=f"Ruta {n}", dificultad="alta" if n % 2 else "baja")
    with sesion(base, ANA) as c:
        pagina = c.get(RUTAS, params={"limite": 2, "desplazamiento": 2}).json()
        assert [f["titulo"] for f in pagina["elementos"]] == ["Ruta 2", "Ruta 3"]
        assert (pagina["total"], pagina["limite"], pagina["desplazamiento"]) == (5, 2, 2)
        filtrada = c.get(RUTAS, params={"limite": 1, "dificultad": "alta"}).json()
        assert (len(filtrada["elementos"]), filtrada["total"]) == (1, 2)


def test_mis_rutas(base):
    otra = socio(base, OTRA)
    designar(base, otra)
    ruta(base, otra, titulo="De otra")
    propia = ruta(base, _olga(base), titulo="Ruta A")
    retirada = ruta(base, _olga(base), titulo="Ruta B")
    estado(base, retirada, "retirada")
    with sesion(base, ORG) as c:
        filas = c.get(RUTAS, params={"mias": True}).json()["elementos"]
        assert [(f["id"], f["estado"]) for f in filas] == [
            (propia, "publicada"),
            (retirada, "retirada"),
        ]
        assert _titulos(c) == ["De otra", "Ruta A"]
        assert _titulos(c, mias=True, dificultad="baja") == []
    # Sin designación no hay ninguna «mía», aunque la creara.
    consultar(base, "UPDATE designaciones_organizador SET revocada_en = now(), motivo = 'Fin'")
    with sesion(base, OTRA) as c:
        assert _titulos(c, mias=True) == []
        assert _titulos(c) == ["De otra", "Ruta A"]  # sigue siendo socia


# ── Ficha (FR-006, FR-007) ───────────────────────────────────────────────────────────────────


def test_el_autor_solo_si_acepta_figurar(base):
    r = ruta(base, _olga(base))
    del_panel = ruta(base)
    with sesion(base, ANA) as c:

        def autor(i: int = r) -> str:
            return c.get(f"{RUTAS}/{i}").json()["autor"]

        assert (autor(), autor(del_panel)) == ("Organización", "Organización")
        consultar(
            base,
            "UPDATE cuentas SET visible_en_listados = true, visible_en_listados_en = now() "
            "WHERE correo = :c",
            c=ORG,
        )
        assert autor() == "Olga F."
        # Retirarlo vale desde la siguiente consulta.
        consultar(base, "UPDATE cuentas SET visible_en_listados = false")
        assert autor() == "Organización"


def test_sin_permiso_se_explica_exista_o_no(base):
    r = ruta(base)
    crear_cuenta(base, "cuenta@example.test")
    caducar(base, socio(base, "antigua@example.test"))
    explicado = {"error": "La biblioteca de rutas es para los socios con la cuota al día."}
    for correo in ("cuenta@example.test", "antigua@example.test"):
        with sesion(base, correo) as c:
            for direccion in (RUTAS, f"{RUTAS}?mias=true", f"{RUTAS}/{r}", f"{RUTAS}/999"):
                respuesta = c.get(direccion)
                assert (respuesta.status_code, respuesta.json()) == (403, explicado), direccion


# ── Próximas quedadas de la ruta (US4, FR-029) ───────────────────────────────────────────────


def test_las_proximas_quedadas_que_la_usan(base):
    r = ruta(base)
    lejos, cerca = quedada(base, ruta_id=r), quedada(base, ruta_id=r, titulo="Cerca")
    mover(base, cerca, "now() + interval '1 day'")
    pasada, cancelada = quedada(base, ruta_id=r), quedada(base, ruta_id=r)
    mover(base, pasada)
    consultar(
        base,
        "UPDATE quedadas SET estado = 'cancelada', motivo_cancelacion = 'Lluvia', "
        "cancelada_en = now() WHERE id = :q",
        q=cancelada,
    )
    quedada(base)  # con otro recorrido
    with sesion(base, ANA) as c:
        f = c.get(f"{RUTAS}/{r}").json()
        assert [q["id"] for q in f["quedadas"]] == [cerca, lejos]
        assert f["total_quedadas"] == 2
        assert f["quedadas"][0].keys() == {"id", "titulo", "inicio", "punto_encuentro"}
        assert f["quedadas"][0]["inicio"] == c.get(f"{QUEDADAS}/{cerca}").json()["inicio"]


def test_diez_como_mucho_y_cuantas_hay(base):
    r = ruta(base)
    todas = [quedada(base, ruta_id=r) for _ in range(12)]
    with sesion(base, ANA) as c:
        f = c.get(f"{RUTAS}/{r}").json()
        assert ([q["id"] for q in f["quedadas"]], f["total_quedadas"]) == (todas[:10], 12)


def test_solo_las_quedadas_que_puede_ver(base):
    """Quien organiza sin ser socia ve las suyas, las abiertas y aquellas en las que tiene plaza."""
    r = ruta(base)
    otra = organizador(base, OTRA)
    propia = quedada(base, _olga(base), ruta_id=r)
    abierta = quedada(base, otra, ruta_id=r, audiencia="cuentas")
    con_sitio = quedada(base, otra, ruta_id=r)
    con_plaza(base, con_sitio, _olga(base))
    quedada(base, otra, ruta_id=r)  # solo para socios
    with sesion(base, ORG) as c:
        f = c.get(f"{RUTAS}/{r}").json()
        assert ([q["id"] for q in f["quedadas"]], f["total_quedadas"]) == (
            [propia, abierta, con_sitio],
            3,
        )
    with sesion(base, ANA) as c:
        assert c.get(f"{RUTAS}/{r}").json()["total_quedadas"] == 4


def test_con_quinientas_rutas_y_quinientas_quedadas(base, cliente_admin):
    """SC-007: cada pantalla en menos de un segundo."""
    r = ruta(base, titulo="La más usada")
    consultar(
        base,
        "INSERT INTO rutas (titulo, descripcion, punto_salida, distancia_km, desnivel_m, "
        "dificultad) SELECT 'Ruta ' || i, repeat('x', 1000), 'Sitio ' || i, 1 + i % 30, i, "
        "(ARRAY['baja', 'media', 'alta'])[1 + i % 3] FROM generate_series(1, 499) i",
    )
    q = quedada(base, ruta_id=r)
    consultar(
        base,
        "INSERT INTO quedadas (titulo, inicio, punto_encuentro, responsable, recorrido, "
        "distancia_km, desnivel_m, dificultad, ritmo, audiencia, ruta_id) "
        "SELECT titulo || i, inicio + i * interval '1 hour', punto_encuentro, responsable, "
        "recorrido, distancia_km, desnivel_m, dificultad, ritmo, audiencia, ruta_id "
        "FROM quedadas, generate_series(1, 499) i WHERE id = :q",
        q=q,
    )
    with sesion(base, ANA) as area:
        for c, direccion, total in (
            (area, f"{RUTAS}?limite=100", 500),
            (area, f"{RUTAS}?dificultad=alta&distancia=10-20&limite=100", None),
            (area, f"{RUTAS}/{r}", None),
            (area, f"{QUEDADAS}/{q}", None),
            (cliente_admin, "/api/admin/area/rutas?limite=100&estado=todas&q=sitio", 499),
            (cliente_admin, f"/api/admin/area/rutas/{r}", None),
        ):
            inicio = time.perf_counter()
            respuesta = c.get(direccion)
            tardanza = time.perf_counter() - inicio
            assert respuesta.status_code == 200, respuesta.text
            assert tardanza < 1, f"{direccion}: {tardanza:.2f} s"
            assert total is None or respuesta.json()["total"] == total
        assert area.get(f"{RUTAS}/{r}").json()["total_quedadas"] == 500
