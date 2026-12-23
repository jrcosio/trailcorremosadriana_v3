"""Feature 018 · US7: los dos listados, el resumen y el borrado con ficha (T037)."""

import time

import pytest

from app.services import entidades, ventajas
from tests.avisador import madrid
from tests.conftest import consultar, crear_cliente, entrar_cuenta, escribir, socio_vigente
from tests.escaparate import CODIGO, archivar, colaborador, empresa, ventaja

AHORA = madrid(2026, 6, 15, 12)
EMPRESAS = "/api/admin/area/empresas"
VENTAJAS = "/api/admin/area/ventajas"


@pytest.fixture(autouse=True)
def reloj(monkeypatch):
    monkeypatch.setattr(ventajas.membresia, "ahora_utc", lambda: AHORA)


def _pedir(c, ruta: str, **filtros) -> dict:
    r = c.get(ruta, params=filtros)
    assert r.status_code == 200, r.text
    return r.json()


def _nombres(pagina: dict) -> list[str]:
    return [e["nombre"] for e in pagina["elementos"]]


def _titulos(pagina: dict) -> list[str]:
    return [v["titulo"] for v in pagina["elementos"]]


def test_filtros_de_las_empresas(base_con_admin, cliente_admin):
    c = cliente_admin
    assert _pedir(c, EMPRESAS) == {"elementos": [], "total": 0, "limite": 25, "desplazamiento": 0}
    empresa(base_con_admin, "Habilitada", orden=1)
    empresa(base_con_admin, "Deshabilitada", orden=2, habilitada=False)
    archivar(base_con_admin, empresa(base_con_admin, "Archivada", orden=3), AHORA)
    for estado, nombres in (
        (None, ["Habilitada", "Deshabilitada"]),
        ("habilitada", ["Habilitada"]),
        ("deshabilitada", ["Deshabilitada"]),
        ("archivada", ["Archivada"]),
        ("todas", ["Habilitada", "Deshabilitada", "Archivada"]),
    ):
        pagina = _pedir(c, EMPRESAS, **({"estado": estado} if estado else {}))
        assert (_nombres(pagina), pagina["total"]) == (nombres, len(nombres))
    r = c.get(EMPRESAS, params={"estado": "otra"})
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «estado»."})


def test_a_igual_orden_van_por_nombre_como_en_espanol(base_con_admin, cliente_admin):
    """Ni las tildes ni la «ñ» mandan una empresa al final (corregido en la 021)."""
    en_orden = ["Abedul", "Ángulo", "nogal", "Ñandú", "Óptica", "zarza"]
    for nombre in reversed(en_orden):
        ventaja(base_con_admin, empresa(base_con_admin, nombre, orden=1), "Descuento")
        colaborador(base_con_admin, nombre)
    assert _nombres(_pedir(cliente_admin, EMPRESAS)) == en_orden
    libres = cliente_admin.get(f"{EMPRESAS}/disponibles").json()
    assert [e["nombre"] for e in libres["elementos"]] == en_orden
    socio_vigente(base_con_admin, ahora=AHORA)
    with crear_cliente(base_con_admin, ip="203.0.113.23") as area:
        assert entrar_cuenta(area).status_code == 200
        assert _nombres({"elementos": area.get("/api/area/yo/ventajas").json()["empresas"]}) == (
            en_orden
        )


def test_se_busca_por_el_nombre_y_el_titulo_nunca_por_el_codigo(base_con_admin, cliente_admin):
    c = cliente_admin
    cafe = empresa(base_con_admin, "Café 100%_real", orden=1)
    otra = empresa(base_con_admin, "Otra ficticia", orden=2)
    ventaja(base_con_admin, cafe, "Merienda", codigo=CODIGO)
    ventaja(base_con_admin, otra, "Descuento de CAFÉ")
    ventaja(base_con_admin, otra, "Sin relación")
    assert _nombres(_pedir(c, EMPRESAS, q="  CAFÉ ")) == ["Café 100%_real"]
    assert _titulos(_pedir(c, VENTAJAS, q="café")) == ["Merienda", "Descuento de CAFÉ"]
    # Los comodines de SQL se buscan tal cual.
    assert _nombres(_pedir(c, EMPRESAS, q="0%_r")) == ["Café 100%_real"]
    assert _pedir(c, EMPRESAS, q="0_%r")["total"] == 0
    assert _pedir(c, EMPRESAS, q="\\")["total"] == 0
    for q in (CODIGO, CODIGO.lower()):
        assert _pedir(c, VENTAJAS, q=q)["total"] == 0
    assert _pedir(c, VENTAJAS, q="   ")["total"] == 3


def test_filtros_y_paginas_de_las_ventajas(base_con_admin, cliente_admin):
    c = cliente_admin
    una, otra = (empresa(base_con_admin, n, orden=i) for i, n in enumerate(("Una", "Otra"), 1))
    for i in range(5):
        ventaja(base_con_admin, una, f"U{i}", orden=i, publicada=i > 1, codigo=CODIGO)
    ventaja(base_con_admin, otra, "O")
    todas = _pedir(c, VENTAJAS)
    assert _titulos(todas) == ["U0", "U1", "U2", "U3", "U4", "O"]
    assert CODIGO not in str(todas)
    assert [v["con_codigo"] for v in todas["elementos"]] == [True] * 5 + [False]
    assert _titulos(_pedir(c, VENTAJAS, empresa=una, estado="borrador")) == ["U0", "U1"]
    paginas = [_pedir(c, VENTAJAS, limite=4, desplazamiento=d) for d in (0, 4, 8)]
    assert [_titulos(p) for p in paginas] == [["U0", "U1", "U2", "U3"], ["U4", "O"], []]
    assert {p["total"] for p in paginas} == {6}
    for malo in ({"limite": 101}, {"desplazamiento": -1}, {"estado": "archivada"}, {"empresa": 0}):
        assert c.get(VENTAJAS, params=malo).status_code == 400


def test_el_resumen_cuenta_lo_mismo_que_sus_listados(base_con_admin, cliente_admin):
    """SC-009: cada número, con el filtro que lo reproduce."""
    c = cliente_admin
    habilitada = empresa(base_con_admin, "Habilitada")
    empresa(base_con_admin, "También habilitada")
    archivada = empresa(base_con_admin, "Archivada")
    ventaja(base_con_admin, habilitada)
    ventaja(base_con_admin, habilitada, modalidad="colaborador")
    ventaja(base_con_admin, habilitada, publicada=False)
    ventaja(base_con_admin, archivada)
    archivar(base_con_admin, archivada, AHORA)
    bloque = _pedir(c, "/api/admin/area/resumen")["ventajas"]
    assert {k: v["total"] for k, v in bloque.items()} == {"empresas_habilitadas": 2, "visibles": 2}
    for indicador in bloque.values():
        assert indicador["listado"] == "ventajas"
        filtro = dict(indicador["filtro"])
        ruta = VENTAJAS if filtro.pop("vista", None) == "ventajas" else EMPRESAS
        assert _pedir(c, ruta, **filtro)["total"] == indicador["total"]


def test_un_colaborador_con_ficha_no_se_borra(base_con_admin, cliente_admin):
    """FR-009: se explica qué hacer; sin ficha, se borra como siempre."""
    empresa(base_con_admin)
    colaborador(base_con_admin, "Sin ficha", slug="sin-ficha")
    [(slug,)] = consultar(base_con_admin, "SELECT slug FROM entidades WHERE slug <> 'sin-ficha'")

    def borrar(cual: str):
        ruta = f"/api/admin/entidades/colaboradores/{cual}"
        return escribir(cliente_admin, "DELETE", ruta, params={"version": 1})

    r = borrar(slug)
    assert (r.status_code, r.json()) == (409, {"error": entidades.CON_FICHA_EN_EL_AREA})
    assert borrar("sin-ficha").status_code == 200
    assert consultar(base_con_admin, "SELECT slug FROM entidades")[0][0] == slug


def test_cien_empresas_y_quinientas_ventajas_en_menos_de_un_segundo(base_con_admin, cliente_admin):
    """SC-008, con el directorio entero en una sola respuesta."""
    consultar(
        base_con_admin,
        "INSERT INTO entidades (tipo, slug, nombre, logo) SELECT 'colaborador', 'e-' || i, "
        "'Ficticia ' || i, '/media/x.png' FROM generate_series(1, 100) i",
    )
    consultar(
        base_con_admin,
        "INSERT INTO fichas_colaborador (entidad_id, habilitada, orden) "
        "SELECT id, true, 1 FROM entidades",
    )
    consultar(
        base_con_admin,
        "INSERT INTO ventajas (ficha_id, titulo, tipo_beneficio, valor, condiciones, inicio, "
        "publicada) SELECT f.id, 'Ficticia ' || i, 'regalo', 'Un café', repeat('x', 2000), "
        "'2026-01-01', true FROM fichas_colaborador f, generate_series(1, 5) i",
    )
    socio_vigente(base_con_admin, ahora=AHORA)
    with crear_cliente(base_con_admin, ip="203.0.113.22") as area:
        assert entrar_cuenta(area).status_code == 200
        for c, ruta in (
            (area, "/api/area/yo/ventajas"),
            (cliente_admin, f"{EMPRESAS}?limite=100"),
            (cliente_admin, f"{VENTAJAS}?limite=100&estado=visible&q=ficticia"),
            (cliente_admin, "/api/admin/area/resumen"),
        ):
            inicio = time.perf_counter()
            r = c.get(ruta)
            tardanza = time.perf_counter() - inicio
            assert r.status_code == 200, r.text
            assert tardanza < 1, f"{ruta}: {tardanza:.2f} s"
        directorio = area.get("/api/area/yo/ventajas").json()["empresas"]
    assert (len(directorio), sum(len(e["ventajas"]) for e in directorio)) == (100, 500)
