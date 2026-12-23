"""Feature 024 · US8: el listado, las cifras y los fallidos, y quién puede verlos (T014)."""

import time

import pytest

from tests.conftest import consultar, crear_cliente, escribir
from tests.oficina import PANEL, alta, cuerpo, muchas, panel, persona, recuento, ver

CORREOS = (
    "INSERT INTO correos (cuenta_id, destinatario, plantilla, envio_id, estado, motivo_omision,"
    " ultimo_error, clave_unica) VALUES (:c, '', 'envio', :e, :s, :m, :x, :k)"
)


@pytest.fixture
def c(base_con_admin):
    with panel(base_con_admin) as cliente:
        yield cliente


def _poner(url: str, e: dict, estado: str) -> None:
    fechas = {
        "programado": "programado_para = '2030-01-01T23:00:00Z'",
        "enviando": "programado_para = now(), iniciado_en = now()",
        "enviado": "programado_para = now(), iniciado_en = now(), terminado_en = now()",
    }[estado]
    consultar(url, f"UPDATE envios SET estado = '{estado}', {fechas} WHERE id = :i", i=e["id"])


def _correo(url: str, e: dict, cuenta: int | None, estado: str, motivo=None, error=None) -> None:
    clave = f"envio:{e['id']}:{cuenta}:{estado}:{motivo}"
    consultar(url, CORREOS, c=cuenta, e=e["id"], s=estado, m=motivo, x=error, k=clave)


# ── Listado (FR-033) ─────────────────────────────────────────────────────────────────────────


def test_vacio(c):
    assert c.get(PANEL).json() == {"envios": [], "total": 0}


def test_filtros_que_suman_orden_y_paginas(c, base_con_admin):
    a = alta(c, asunto="Convocatoria inventada")
    b = alta(c, asunto="Quedada INVENTADA", audiencia="cuentas")
    d = alta(c, asunto="Al 100 % de los socios", categoria="informacion")
    _poner(base_con_admin, b, "enviado")
    todos = c.get(PANEL).json()
    assert ([e["id"] for e in todos["envios"]], todos["total"]) == ([d["id"], b["id"], a["id"]], 3)
    assert "cuerpo" not in todos["envios"][0]

    def ids(**filtros):
        r = c.get(PANEL, params=filtros).json()
        assert r["total"] >= len(r["envios"])
        return [e["id"] for e in r["envios"]]

    assert ids(q="inventada") == [b["id"], a["id"]]
    assert ids(q="inventada", estado="borrador") == [a["id"]]
    assert ids(categoria="informacion") == [d["id"]]
    assert ids(categoria="novedades", estado="enviado", q="quedada") == [b["id"]]
    # Lo que se busca es texto, no comodines.
    assert ids(q="%") == [d["id"]] and ids(q="_") == []
    pagina = c.get(PANEL, params={"limite": 2, "desplazamiento": 2}).json()
    assert ([e["id"] for e in pagina["envios"]], pagina["total"]) == ([a["id"]], 3)


@pytest.mark.parametrize(
    "filtro",
    [{"estado": "otro"}, {"categoria": "x"}, {"limite": 0}, {"limite": 101}, {"q": "a" * 101}]
    + [{"desplazamiento": -1}],
)
def test_un_filtro_que_no_vale(c, filtro):
    assert c.get(PANEL, params=filtro).status_code == 400


def test_las_cifras_cuadran(c, base_con_admin):
    cuentas = [persona(base_con_admin, f"p{i}@example.test") for i in range(9)]
    e = alta(c)
    _poner(base_con_admin, e, "enviando")
    estados = ["enviado", "enviado", "fallido", "pendiente", "enviando"]
    for cuenta, estado in zip(cuentas, estados, strict=False):
        _correo(base_con_admin, e, cuenta, estado)
    for cuenta, motivo in zip(
        cuentas[5:],
        ["detenido", "sin_consentimiento", "sin_consentimiento", "cuenta_no_activa"],
        strict=True,
    ):
        _correo(base_con_admin, e, cuenta, "cancelado", motivo)
    f = ver(c, e)
    assert f["cifras"] == {
        "destinatarios": 9,
        "enviados": 2,
        "pendientes": 2,
        "fallidos": 1,
        "omitidos": 4,
    }
    assert f["omitidos"] == [
        {"motivo": "cuenta_no_activa", "cuantos": 1},
        {"motivo": "sin_consentimiento", "cuantos": 2},
        {"motivo": "detenido", "cuantos": 1},
    ]
    [fila] = c.get(PANEL).json()["envios"]
    assert fila == {k: f[k] for k in fila}
    # FR-038: el resumen del área no los cuenta entre sus correos.
    assert c.get("/api/admin/area/resumen").json()["correos"] == {"pendientes": 0, "fallidos": 0}


def test_cuando_saldra(c, base_con_admin):
    e = alta(c)
    _poner(base_con_admin, e, "programado")
    f = ver(c, e)
    # Programado a medianoche: las 9:00 siguientes, que en enero son las 8:00 UTC.
    assert (f["programado_para"], f["sale_en"]) == (
        "2030-01-01T23:00:00.000Z",
        "2030-01-02T08:00:00.000Z",
    )


# ── Fallidos (FR-034) ────────────────────────────────────────────────────────────────────────


def test_quien_ha_fallado_por_su_nombre(c, base_con_admin):
    e = alta(c)
    _poner(base_con_admin, e, "enviado")
    ana = persona(base_con_admin, "ana@example.test")
    ido = persona(base_con_admin, "ido@example.test")
    consultar(
        base_con_admin,
        "UPDATE cuentas SET estado = 'baja', nombre = '', apellidos = '' WHERE id = :i",
        i=ido,
    )
    for cuenta in (ana, ido, None):
        _correo(base_con_admin, e, cuenta, "fallido", error="Error permanente: X (código 550)")
    r = c.get(f"{PANEL}/{e['id']}/fallidos")
    error = "Error permanente: X (código 550)"
    assert r.json() == {
        "fallidos": [
            {"cuenta_id": ana, "nombre": "Ana Ficticia Prueba", "error": error},
            {"cuenta_id": ido, "nombre": "Cuenta dada de baja", "error": error},
            {"cuenta_id": None, "nombre": "Cuenta dada de baja", "error": error},
        ],
        "total": 3,
    }
    assert "example.test" not in r.text
    r = c.get(f"{PANEL}/{e['id']}/fallidos", params={"limite": 1, "desplazamiento": 1}).json()
    assert ([f["cuenta_id"] for f in r["fallidos"]], r["total"]) == ([ido], 3)


# ── Quién puede (FR-036) ─────────────────────────────────────────────────────────────────────

LECTURAS = ["", "/audiencia?categoria=novedades&audiencia=socios", "/1", "/1/vista-previa"]
LECTURAS += ["/1/fallidos"]
ESCRITURAS = [("POST", ""), ("PATCH", "/1"), ("DELETE", "/1?version=1"), ("POST", "/1/prueba")]
ESCRITURAS += [
    ("POST", f"/1/{a}")
    for a in ("enviar", "programar", "borrador", "cancelar", "detener", "reintentar", "duplicar")
]


def test_sin_sesion_de_administrador_no_hay_nada(base_con_admin):
    with crear_cliente(base_con_admin) as c:
        for ruta in LECTURAS:
            assert c.get(f"{PANEL}{ruta}").status_code == 401, ruta
        for metodo, ruta in ESCRITURAS:
            assert c.request(metodo, f"{PANEL}{ruta}", json={}).status_code == 401, ruta


def test_las_escrituras_exigen_csrf_y_origin(c):
    e = alta(c)
    for metodo, ruta in ESCRITURAS:
        assert c.request(metodo, f"{PANEL}{ruta}", json=cuerpo()).status_code == 403, ruta
        otro = {"Origin": "https://otro.test"}
        r = escribir(c, metodo, f"{PANEL}{ruta}", json=cuerpo(), headers=otro)
        assert r.status_code == 403, ruta
    assert ver(c, e) == e


def test_con_el_area_apagada_no_existe(base_con_admin):
    with panel(base_con_admin, area_activa="no") as c:
        for ruta in LECTURAS:
            assert c.get(f"{PANEL}{ruta}").status_code == 404, ruta
        for metodo, ruta in ESCRITURAS:
            assert escribir(c, metodo, f"{PANEL}{ruta}", json={}).status_code == 404, ruta


# ── Volumen (SC-008) ─────────────────────────────────────────────────────────────────────────


def test_con_miles_de_cuentas_y_cientos_de_envios(c, base_con_admin):
    muchas(base_con_admin, 5000)
    consultar(
        base_con_admin,
        "INSERT INTO envios (asunto, cuerpo, estado, programado_para, iniciado_en, terminado_en)"
        " SELECT 'Envío ' || n, 'Texto', 'enviado', now(), now(), now()"
        " FROM generate_series(1, 200) n",
    )
    # Los 25 de la primera página, con todos sus destinatarios.
    consultar(
        base_con_admin,
        "INSERT INTO correos (cuenta_id, destinatario, plantilla, envio_id, estado, clave_unica)"
        " SELECT c.id, '', 'envio', e.id, 'enviado', 'envio:' || e.id || ':' || c.id"
        " FROM cuentas c, (SELECT id FROM envios ORDER BY id DESC LIMIT 25) e",
    )
    consultar(base_con_admin, "ANALYZE")
    ultimo = c.get(PANEL).json()["envios"][0]
    assert ultimo["cifras"]["enviados"] == 5000

    def tarda(pedir) -> float:
        antes = time.perf_counter()
        assert pedir().status_code == 200
        return time.perf_counter() - antes

    for pedir in (
        lambda: c.get(PANEL),
        lambda: c.get(f"{PANEL}/{ultimo['id']}"),
        lambda: recuento(c),
        lambda: recuento(c, audiencia="cuentas"),
    ):
        assert min(tarda(pedir) for _ in range(3)) < 1
