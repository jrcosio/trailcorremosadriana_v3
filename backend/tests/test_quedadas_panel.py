"""Feature 020 · US10: las quedadas en el panel y sus tiempos (T044 y T049; FR-035 a FR-039)."""

import time

import pytest

from tests.conftest import consultar, correos_encolados, entrar, escribir
from tests.conftest import crear_cliente as cliente_nuevo
from tests.salidas import (
    PANEL,
    QUEDADAS,
    acciones,
    con_plaza,
    confirmadas,
    cuerpo,
    en_dias,
    mover,
    organizador,
    quedada,
    sesion,
    socio,
    subir_track,
)

SITUACIONES = ("proximas", "pasadas", "canceladas", "sin_organizador", "todas")


def _listar(c, **filtros) -> dict:
    r = c.get(PANEL, params=filtros)
    assert r.status_code == 200, r.text
    return r.json()


def _titulos(c, **filtros) -> list[str]:
    return [q["titulo"] for q in _listar(c, **filtros)["elementos"]]


@pytest.fixture
def varias(base_con_admin) -> dict[str, int]:
    url = base_con_admin
    olga, eva = organizador(url), organizador(url, "eva@example.test")
    q = {
        "vigente": quedada(url, olga, titulo="Vigente", inicio=en_dias(9)),
        "revocada": quedada(url, eva, titulo="De quien ya no organiza", inicio=en_dias(5)),
        "panel": quedada(url, titulo="Del panel", punto_encuentro="El 100 % del prado"),
        "pasada": quedada(url, eva, titulo="Pasada"),
        "cancelada": quedada(url, eva, titulo="Cancelada"),
        "cancelada_pasada": quedada(url, titulo="Cancelada y pasada"),
    }
    consultar(
        url,
        "UPDATE designaciones_organizador SET revocada_en = now(), motivo = 'Fin' "
        "WHERE cuenta_id = :c",
        c=eva,
    )
    consultar(
        url,
        "UPDATE quedadas SET estado = 'cancelada', cancelada_en = now(), "
        "motivo_cancelacion = 'Lluvia' WHERE titulo LIKE 'Cancelada%'",
    )
    mover(url, q["pasada"])
    mover(url, q["cancelada_pasada"], "now() - interval '3 days'")
    return q


def test_filtros_que_no_se_solapan(cliente_admin, varias):
    """Próximas, pasadas y canceladas suman todas (SC-010)."""
    assert _titulos(cliente_admin) == ["De quien ya no organiza", "Vigente", "Del panel"]
    assert _titulos(cliente_admin, situacion="pasadas") == ["Pasada"]
    assert set(_titulos(cliente_admin, situacion="canceladas")) == {
        "Cancelada",
        "Cancelada y pasada",
    }
    # Solo las próximas cuyo organizador ya no lo es; las del panel no lo esperan.
    assert _titulos(cliente_admin, situacion="sin_organizador") == ["De quien ya no organiza"]
    totales = {s: _listar(cliente_admin, situacion=s)["total"] for s in SITUACIONES}
    assert totales["proximas"] + totales["pasadas"] + totales["canceladas"] == totales["todas"] == 6
    assert cliente_admin.get(PANEL, params={"situacion": "otra"}).status_code == 400


def test_busqueda_y_paginas(cliente_admin, varias):
    assert _titulos(cliente_admin, q="  VIGENTE ") == ["Vigente"]
    assert _titulos(cliente_admin, q="100 %") == ["Del panel"]  # el comodín es texto
    assert _titulos(cliente_admin, q="%") == ["Del panel"]
    assert _titulos(cliente_admin, q="olga ficticia", situacion="pasadas") == ["Pasada"]
    assert _titulos(cliente_admin, q="nada que ver") == []
    vistas = []
    for desde in range(0, 6, 2):
        pagina = _listar(cliente_admin, situacion="todas", limite=2, desplazamiento=desde)
        assert pagina["total"] == 6
        vistas += [q["id"] for q in pagina["elementos"]]
    assert sorted(vistas) == sorted(varias.values())


def test_el_resumen_cuadra_con_el_listado(cliente_admin, varias):
    bloque = cliente_admin.get("/api/admin/area/resumen").json()["quedadas"]
    assert set(bloque) == {"proximas", "sin_organizador"}
    for indicador in bloque.values():
        assert indicador["listado"] == "quedadas"
        assert indicador["total"] == _listar(cliente_admin, **indicador["filtro"])["total"] > 0


def test_ficha_del_panel(cliente_admin, base_con_admin, varias):
    f = cliente_admin.get(f"{PANEL}/{varias['revocada']}").json()
    assert (f["organizador"]["nombre"], f["organizador"]["vigente"]) == (
        "Olga Ficticia Ruiz",
        False,
    )
    assert (f["editable"], f["version"], f["cancelada_en"]) == (True, 1, None)
    f = cliente_admin.get(f"{PANEL}/{varias['panel']}").json()
    assert f["organizador"] is None
    assert cliente_admin.get(f"{PANEL}/999").status_code == 404


def test_el_panel_crea_edita_y_cancela_con_las_mismas_reglas(base_con_admin, tmp_path):
    """FR-036: también la de una persona que ya no organiza."""
    url = base_con_admin
    ana = socio(url, "ana@example.test")
    with cliente_nuevo(url, media_dir=str(tmp_path)) as c:
        entrar(c)
        track = subir_track(c, panel=True).json()
        r = escribir(c, "POST", PANEL, json=cuerpo(gpx_id=track["id"]))
        assert r.status_code == 201, r.text
        q = r.json()
        assert (q["organizador"], q["gpx"], q["version"]) == (None, track, 1)
        assert escribir(c, "POST", PANEL, json=cuerpo(inicio=en_dias(-1))).status_code == 400
        for n in ("eva@example.test", "luis@example.test"):
            con_plaza(url, q["id"], socio(url, n))
        ruta = f"{PANEL}/{q['id']}"
        r = escribir(c, "PATCH", ruta, json=cuerpo(aforo=1, gpx_id=track["id"], version=1))
        assert r.status_code == 409 and "2 personas" in r.json()["error"]
        r = escribir(c, "PATCH", ruta, json=cuerpo(aforo=2, gpx_id=track["id"], version=1))
        assert (r.json()["situacion"], r.json()["version"]) == ("completa", 2)
        cancelar = {"motivo": "Lluvia prevista", "version": 1}
        assert escribir(c, "POST", f"{ruta}/cancelar", json=cancelar).status_code == 409
        r = escribir(c, "POST", f"{ruta}/cancelar", json={**cancelar, "version": 2})
        assert (r.json()["situacion"], r.json()["editable"]) == ("cancelada", False)
        assert r.json()["gpx"] == track  # la administración lo conserva
    assert len(correos_encolados(url, "quedada_cancelada")) == 2
    assert [a[:2] for a in acciones(url)] == [
        ("quedada.creada", "administrador"),
        ("quedada.editada", "administrador"),
        ("quedada.cancelada", "administrador"),
    ]
    with sesion(url, "ana@example.test") as c:
        assert c.get(QUEDADAS).json()["elementos"][0]["situacion"] == "cancelada"
    assert ana


def _liberar(c, q: int, plaza: int, motivo="No puede entrar en su cuenta"):
    return escribir(
        c, "POST", f"{PANEL}/{q}/participantes/{plaza}/liberar", json={"motivo": motivo}
    )


def test_liberar_una_plaza(cliente_admin, base_con_admin):
    """FR-037: la de quien no puede hacerlo; no avisa y queda en la auditoría sin su nombre."""
    url = base_con_admin
    q, otra = quedada(url, aforo=1), quedada(url)
    ana = socio(url, "ana@example.test")
    plaza = con_plaza(url, q, ana)
    assert _liberar(cliente_admin, otra, plaza).status_code == 404
    assert _liberar(cliente_admin, q, 999).status_code == 404
    r = _liberar(cliente_admin, q, plaza, "no")
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «motivo»."})
    r = _liberar(cliente_admin, q, plaza)
    assert (r.status_code, r.json()["inscritos"], r.json()["situacion"]) == (200, 0, "abierta")
    assert _liberar(cliente_admin, q, plaza).status_code == 409
    assert acciones(url)[-1] == (
        "quedada.plaza_liberada",
        "administrador",
        "No puede entrar en su cuenta",
        {"inscripcion": plaza},
    )
    assert correos_encolados(url) == []
    # La persona puede volver a apuntarse.
    with sesion(url, "ana@example.test") as c:
        assert c.get(f"{QUEDADAS}/{q}").json()["puede_apuntarse"] is True


def test_ni_en_una_pasada_ni_en_una_cancelada_se_libera(cliente_admin, base_con_admin):
    url = base_con_admin
    ana = socio(url, "ana@example.test")
    pasada, cancelada = quedada(url), quedada(url)
    plazas = [con_plaza(url, q, ana) for q in (pasada, cancelada)]
    mover(url, pasada)
    escribir(
        cliente_admin,
        "POST",
        f"{PANEL}/{cancelada}/cancelar",
        json={"motivo": "Lluvia prevista", "version": 1},
    )
    for q, plaza in zip((pasada, cancelada), plazas, strict=True):
        assert _liberar(cliente_admin, q, plaza).status_code == 409
        assert confirmadas(url, q) == 1


def test_tiempos_con_500_quedadas_y_10000_inscripciones(base_con_admin):
    """SC-009: menos de un segundo cada consulta."""
    url = base_con_admin
    ana = socio(url, "ana@example.test")
    consultar(
        url,
        "INSERT INTO cuentas (correo, hash_password, nombre, apellidos, estado,"
        " condiciones_version, correo_verificado_en, visible_en_listados)"
        " SELECT 'p' || n || '@example.test', 'x', 'Persona', 'ficticia ' || n, 'activa',"
        " 'ficticia', now(), n % 2 = 0 FROM generate_series(1, 200) n",
    )
    primera = quedada(url, titulo="La más concurrida", inicio=en_dias(1), aforo=None)
    consultar(
        url,
        "INSERT INTO quedadas (titulo, descripcion, inicio, punto_encuentro, responsable,"
        " recorrido, distancia_km, desnivel_m, dificultad, ritmo, recomendaciones, audiencia)"
        " SELECT 'Vuelta ' || n, '', now() + (n - 250) * interval '1 day' + interval '1 hour',"
        " 'Plaza', 'Nadie', 'Uno', 10, 100, 'baja', 'Suave', '', 'socios'"
        " FROM generate_series(1, 499) n",
    )
    consultar(
        url,
        "INSERT INTO inscripciones_quedada (quedada_id, cuenta_id)"
        " SELECT q.id, c.id FROM quedadas q CROSS JOIN cuentas c"
        " WHERE c.id <> :ana AND (q.id = :p OR (c.id + q.id) % 10 = 0)",
        ana=ana,
        p=primera,
    )
    [(inscripciones,)] = consultar(url, "SELECT count(*) FROM inscripciones_quedada")
    assert inscripciones >= 10_000
    medidas = {}
    with sesion(url, "ana@example.test") as c, cliente_nuevo(url) as panel:
        entrar(panel)
        for nombre, cliente, ruta in (
            ("agenda", c, QUEDADAS),
            ("pasadas", c, f"{QUEDADAS}?pasadas=1&limite=100&desplazamiento=100"),
            ("ficha", c, f"{QUEDADAS}/{primera}"),
            ("nombres", c, f"{QUEDADAS}/{primera}/inscritos?limite=100"),
            ("listado", panel, f"{PANEL}?situacion=todas&limite=100"),
            ("búsqueda", panel, f"{PANEL}?situacion=todas&q=vuelta"),
            ("participantes", panel, f"{PANEL}/{primera}/participantes?limite=100"),
            ("resumen", panel, "/api/admin/area/resumen"),
        ):
            inicio = time.perf_counter()
            r = cliente.get(ruta)
            medidas[nombre] = round(time.perf_counter() - inicio, 3)
            assert r.status_code == 200, r.text
        assert c.get(f"{QUEDADAS}/{primera}").json()["inscritos"] == 200
    print("SC-009", medidas)
    assert max(medidas.values()) < 1, medidas
