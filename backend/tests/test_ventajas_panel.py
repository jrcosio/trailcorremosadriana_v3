"""Feature 018 · US2: crear, previsualizar, publicar y despublicar una ventaja (T018)."""

import pytest

from app.services import ventajas
from tests.avisador import madrid
from tests.conftest import PDF, PNG, consultar, escribir, subir
from tests.escaparate import CODIGO, CONDICIONES, archivar, empresa, ventaja

RUTA = "/api/admin/area/ventajas"
AHORA = madrid(2026, 6, 15, 12)
MINIMA = {
    "titulo": "Diez por ciento ficticio",
    "tipo_beneficio": "porcentaje",
    "valor": "10 % en toda la compra",
    "condiciones": CONDICIONES,
    "desde": "2026-06-01",
}


@pytest.fixture(autouse=True)
def reloj(monkeypatch):
    monkeypatch.setattr(ventajas.membresia, "ahora_utc", lambda: AHORA)


def _crear(c, ficha: int, **datos):
    return escribir(c, "POST", RUTA, json={"empresa_id": ficha, **MINIMA, **datos})


def _cambiar(c, v: dict, **cambios):
    return escribir(c, "PATCH", f"{RUTA}/{v['id']}", json={"version": v["version"], **cambios})


def _ver(c, identificador: int) -> dict:
    r = c.get(f"{RUTA}/{identificador}")
    assert r.status_code == 200, r.text
    return r.json()


def test_nace_en_borrador_con_lo_minimo(base_con_admin, cliente_admin):
    ficha = empresa(base_con_admin)
    r = _crear(cliente_admin, ficha)
    assert r.status_code == 201, r.text
    v = r.json()
    assert v == {
        **MINIMA,
        "id": v["id"],
        "empresa": {"id": ficha, "nombre": "Tienda ficticia"},
        "tipo_texto": "Descuento porcentual",
        "modalidad": None,
        "hasta": None,
        "estado": "borrador",
        "estado_texto": "Borrador",
        "motivo": "Aún no está publicada.",
        "con_codigo": False,
        "orden": 1,
        "descripcion": "",
        "codigo": None,
        "ambito": None,
        "imagen": None,
        "publicada": False,
        "version": 1,
    }
    # La siguiente va detrás; el 0 queda para ponerla delante.
    assert _crear(cliente_admin, ficha, titulo="Segunda").json()["orden"] == 2
    assert _crear(cliente_admin, ficha, orden=0).json()["orden"] == 0


def test_con_todos_sus_datos(base_con_admin, cliente_admin):
    imagen = subir(cliente_admin, PNG).json()["url"]
    datos = {
        "titulo": "Café ficticio",
        "descripcion": "Con dos\nlíneas.",
        "tipo_beneficio": "regalo",
        "valor": "Un café",
        "condiciones": "Una vez al mes.",
        "codigo": CODIGO,
        "ambito": "Solo en la barra",
        "imagen": imagen,
        "modalidad": "colaborador",
        "desde": "2026-06-15",
        "hasta": "2026-06-15",
        "orden": 4,
    }
    r = _crear(cliente_admin, empresa(base_con_admin), **datos)
    assert r.status_code == 201, r.text
    v = r.json()
    modalidad = {"codigo": "colaborador", "nombre": "Colaborador"}
    assert {c: v[c] for c in datos} == {**datos, "modalidad": modalidad}
    assert (v["con_codigo"], v["tipo_texto"]) == (True, "Regalo")
    # Vaciar lo opcional lo quita.
    v = _cambiar(
        cliente_admin, v, codigo=" ", ambito="", imagen=None, modalidad=None, hasta=None
    ).json()
    assert [v[c] for c in ("codigo", "ambito", "imagen", "modalidad", "hasta")] == [None] * 5


@pytest.mark.parametrize("tipo", list(ventajas.TIPOS_TEXTO))
def test_ningun_tipo_pide_un_numero(base_con_admin, cliente_admin, tipo):
    r = _crear(cliente_admin, empresa(base_con_admin), tipo_beneficio=tipo, valor="A convenir")
    assert (r.status_code, r.json()["valor"]) == (201, "A convenir")


INVALIDAS = [
    ({"titulo": ""}, "título"),
    ({"titulo": "x" * 121}, "título"),
    ({"titulo": "Dos\nlíneas"}, "título"),
    ({"tipo_beneficio": "sorteo"}, "tipo de beneficio"),
    ({"valor": " "}, "beneficio"),
    ({"valor": "x" * 81}, "beneficio"),
    ({"condiciones": ""}, "condiciones"),
    ({"condiciones": "x" * 2001}, "condiciones"),
    ({"condiciones": "Nulo \x00"}, "condiciones"),
    ({"descripcion": "x" * 1001}, "descripción"),
    ({"codigo": "x" * 61}, "código"),
    ({"ambito": "x" * 121}, "dónde se aplica"),
    ({"modalidad": "oro"}, "modalidad"),
    ({"desde": "01/06/2026"}, "primer día"),
    ({"desde": "2026-02-30"}, "primer día"),
    ({"desde": "1999-12-31"}, "primer día"),
    ({"desde": 1780000000}, "primer día"),
    ({"desde": None}, "primer día"),
    ({"hasta": "2101-01-01"}, "último día"),
    ({"hasta": "2026-06-20T10:00:00"}, "último día"),
    ({"orden": 1.5}, "orden"),
    ({"imagen": "https://e.test/foto.png"}, "imagen"),
    ({"imagen": "/reused/logo.png"}, "imagen"),
    ({"imagen": "/media/" + "a" * 32 + ".gpx"}, "imagen"),
]


@pytest.mark.parametrize(("cambio", "campo"), INVALIDAS)
def test_datos_no_validos(base_con_admin, cliente_admin, cambio, campo):
    """Lo mismo al crear que al editar, con el nombre del campo y sin guardar nada."""
    ficha = empresa(base_con_admin)
    v = _ver(cliente_admin, ventaja(base_con_admin, ficha))
    for r in (_crear(cliente_admin, ficha, **cambio), _cambiar(cliente_admin, v, **cambio)):
        assert r.status_code == 400, r.text
        assert r.json() == {"error": f"Revisa el campo «{campo}»."}
    assert _ver(cliente_admin, v["id"]) == v
    assert consultar(base_con_admin, "SELECT count(*) FROM ventajas") == [(1,)]


def test_un_pdf_no_sirve_de_imagen(base_con_admin, cliente_admin):
    pdf = subir(cliente_admin, PDF, "foto.png").json()["url"]
    assert _crear(cliente_admin, empresa(base_con_admin), imagen=pdf).status_code == 400


def test_el_ultimo_dia_no_puede_ser_anterior(base_con_admin, cliente_admin):
    ficha = empresa(base_con_admin)
    error = {"error": "Revisa el campo «último día»: no puede ser anterior al primero."}
    r = _crear(cliente_admin, ficha, desde="2026-06-10", hasta="2026-06-09")
    assert (r.status_code, r.json()) == (400, error)
    v = _crear(cliente_admin, ficha, desde="2026-06-10", hasta="2026-06-12").json()
    # También al cambiar solo una de las dos fechas.
    for cambio in ({"desde": "2026-06-13"}, {"hasta": "2026-06-09"}):
        r = _cambiar(cliente_admin, v, titulo="No se guarda", **cambio)
        assert (r.status_code, r.json()) == (400, error)
    assert _ver(cliente_admin, v["id"]) == v
    assert _cambiar(cliente_admin, v, desde="2026-06-13", hasta=None).status_code == 200


def test_publicar_y_despublicar_las_veces_que_haga_falta(base_con_admin, cliente_admin):
    v = _crear(cliente_admin, empresa(base_con_admin), codigo=CODIGO).json()
    for vuelta in range(2):
        v = _cambiar(cliente_admin, v, publicada=True).json()
        assert (v["publicada"], v["estado"], v["motivo"]) == (True, "visible", None)
        v = _cambiar(cliente_admin, v, publicada=False).json()
        assert (v["publicada"], v["estado"], v["version"]) == (False, "borrador", 3 + 2 * vuelta)
    # Repetir lo mismo no cambia nada.
    assert _cambiar(cliente_admin, v, publicada=False, titulo=v["titulo"]).json() == v
    acciones = consultar(base_con_admin, "SELECT accion FROM auditoria ORDER BY id")
    assert [a for (a,) in acciones] == [
        "ventaja.creada",
        *["ventaja.publicada", "ventaja.despublicada"] * 2,
    ]
    # Publicar no avisa a nadie (FR-034).
    assert consultar(base_con_admin, "SELECT count(*) FROM correos") == [(0,)]
    assert consultar(base_con_admin, "SELECT count(*) FROM avisos") == [(0,)]


def test_guardar_y_publicar_a_la_vez(base_con_admin, cliente_admin):
    v = _crear(cliente_admin, empresa(base_con_admin)).json()
    v = _cambiar(cliente_admin, v, valor="15 %", publicada=True).json()
    assert (v["valor"], v["estado"], v["version"]) == ("15 %", "visible", 2)


def test_publicada_pero_sin_verse(base_con_admin, cliente_admin):
    """US2.6: el panel dice que no se ve y por qué."""
    ficha = empresa(base_con_admin, habilitada=False)
    v = _ver(cliente_admin, ventaja(base_con_admin, ficha))
    assert (v["publicada"], v["estado"], v["estado_texto"]) == (True, "oculta", "No se ve")
    assert v["motivo"] == "La empresa no está habilitada en el área."


def test_dos_ediciones_con_la_misma_version(base_con_admin, cliente_admin):
    v = _ver(cliente_admin, ventaja(base_con_admin, empresa(base_con_admin)))
    assert _cambiar(cliente_admin, v, titulo="La primera").status_code == 200
    r = _cambiar(cliente_admin, v, titulo="La segunda", publicada=False)
    assert r.status_code == 409
    ahora = _ver(cliente_admin, v["id"])
    assert (ahora["titulo"], ahora["publicada"], ahora["version"]) == ("La primera", True, 2)


def test_la_empresa_de_una_ventaja_no_cambia(base_con_admin, cliente_admin):
    v = _ver(cliente_admin, ventaja(base_con_admin, empresa(base_con_admin)))
    otra = empresa(base_con_admin, "Otra ficticia")
    assert _cambiar(cliente_admin, v, empresa_id=otra).status_code == 400
    assert _ver(cliente_admin, v["id"]) == v
    assert escribir(cliente_admin, "DELETE", f"{RUTA}/{v['id']}").status_code == 405


def test_empresa_archivada_o_inexistente(base_con_admin, cliente_admin):
    ficha = empresa(base_con_admin)
    v = _ver(cliente_admin, ventaja(base_con_admin, ficha))
    archivar(base_con_admin, ficha, AHORA)
    r = _crear(cliente_admin, ficha)
    assert (r.status_code, "Recupérala" in r.json()["error"]) == (409, True)
    # Las que ya tenía se pueden seguir corrigiendo.
    assert _cambiar(cliente_admin, v, titulo="Corregida").status_code == 200
    r = _crear(cliente_admin, 99)
    assert (r.status_code, r.json()) == (404, {"error": "La empresa no existe."})
    for ruta in (f"{RUTA}/99", f"{RUTA}/99/vista-previa"):
        assert cliente_admin.get(ruta).json() == {"error": "La ventaja no existe."}


def test_la_vista_previa_es_lo_que_recibira_el_socio(base_con_admin, cliente_admin):
    ficha = empresa(
        base_con_admin,
        descripcion="Tienda inventada.",
        direccion="Calle Ficticia, 1",
        contacto_correo="hola@tienda.test",
    )
    otra = ventaja(base_con_admin, ficha, "Otra de la misma empresa")
    v = _crear(cliente_admin, ficha, codigo=CODIGO, modalidad="base", hasta="2026-06-30").json()
    r = cliente_admin.get(f"{RUTA}/{v['id']}/vista-previa").json()
    [grupo] = r["directorio"]["empresas"]
    assert (grupo["direccion"], grupo["correo"], grupo["telefono"]) == (
        "Calle Ficticia, 1",
        "hola@tienda.test",
        None,
    )
    [suya] = grupo["ventajas"]
    assert suya["id"] == v["id"] != otra
    assert (suya["codigo"], suya["desde"], suya["hasta"]) == (CODIGO, "2026-06-01", "2026-06-30")
    assert "estado" not in suya and "version" not in suya
    assert {c: r[c] for c in ("estado", "estado_texto", "motivo", "modalidad")} == {
        "estado": "borrador",
        "estado_texto": "Borrador",
        "motivo": "Aún no está publicada.",
        "modalidad": {"codigo": "base", "nombre": "Base"},
    }
    # Mirarla no la publica.
    assert _ver(cliente_admin, v["id"]) == v


def test_el_codigo_no_sale_de_su_editor(base_con_admin, cliente_admin):
    """FR-028 y FR-036: ni en los listados ni en la auditoría."""
    v = _crear(cliente_admin, empresa(base_con_admin), codigo=CODIGO).json()
    _cambiar(cliente_admin, v, codigo="FICTICIO-20", valor="20 %")
    listado = cliente_admin.get(RUTA)
    assert "FICTICIO" not in listado.text and listado.json()["elementos"][0]["con_codigo"] is True
    assert cliente_admin.get(RUTA, params={"q": "ficticio-20"}).json()["total"] == 0
    datos = consultar(base_con_admin, "SELECT accion, datos FROM auditoria ORDER BY id")
    assert "FICTICIO" not in str(datos)
    assert datos[1].datos == {
        "empresa": v["empresa"]["id"],
        "campos": ["valor", "codigo"],
    }
