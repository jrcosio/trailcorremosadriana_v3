"""Feature 018 · US1: empresas del área, su alta y sus dos interruptores (T011)."""

import pytest

from tests.conftest import (
    GPX,
    PNG,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    subir,
)
from tests.escaparate import LOGO, colaborador, empresa, ventaja

RUTA = "/api/admin/area/empresas"


def _alta(c, **datos):
    return escribir(c, "POST", RUTA, json=datos)


def _cambiar(c, e: dict, **cambios):
    cuerpo = {"version": e["version"], "version_web": e["version_web"], **cambios}
    return escribir(c, "PATCH", f"{RUTA}/{e['id']}", json=cuerpo)


def _ver(c, identificador: int) -> dict:
    r = c.get(f"{RUTA}/{identificador}")
    assert r.status_code == 200, r.text
    return r.json()


def _web(c) -> list[dict]:
    """Los colaboradores que ve un visitante; sin datos importados no saldría ninguno."""
    return c.get("/api/content").json()["data"]["collaborators"]


def _auditoria(url: str) -> list[tuple]:
    return [
        tuple(f) for f in consultar(url, "SELECT accion, entidad, datos FROM auditoria ORDER BY id")
    ]


# ── Alta (FR-001, FR-002, FR-006) ────────────────────────────────────────────────────────────


def test_un_colaborador_de_la_web_gana_su_ficha_sin_duplicarse(base_importada, admin_importado):
    entidad = colaborador(base_importada, "Mesón Ficticio", web="https://e.test", publicada=True)
    antes = _web(admin_importado)
    r = admin_importado.get(f"{RUTA}/disponibles")
    assert r.json() == {
        "elementos": [
            {"entidad_id": entidad, "nombre": "Mesón Ficticio", "logo": LOGO, "publicada_web": True}
        ],
        "total": 1,
    }
    r = _alta(admin_importado, entidad_id=entidad)
    assert r.status_code == 201, r.text
    e = r.json()
    assert (e["nombre"], e["logo"], e["web"]) == ("Mesón Ficticio", LOGO, "https://e.test")
    assert (e["estado"], e["publicada_web"], e["version"], e["version_web"]) == (
        "deshabilitada",
        True,
        1,
        1,
    )
    assert (e["ventajas_total"], e["ventajas_visibles"], e["archivada_en"]) == (0, 0, None)
    # La web no cambia y ya no se ofrece para otra alta.
    assert _web(admin_importado) == antes
    assert admin_importado.get(f"{RUTA}/disponibles").json()["total"] == 0
    cuantos = "SELECT count(*) FROM entidades WHERE tipo = 'colaborador'"
    assert consultar(base_importada, cuantos) == [(1,)]
    repetida = _alta(admin_importado, entidad_id=entidad)
    assert repetida.status_code == 409
    assert "ya está en el área" in repetida.json()["error"]


def test_una_empresa_nueva_nace_sin_publicar_y_sin_habilitar(base_importada, admin_importado):
    colaborador(base_importada, "Otra ficticia", orden=7, publicada=True)
    antes = _web(admin_importado)
    r = _alta(admin_importado, nombre="  Peña Ñoña S. L. ", logo=LOGO, web="https://nona.test/")
    assert r.status_code == 201, r.text
    e = r.json()
    assert (e["nombre"], e["estado"], e["publicada_web"]) == (
        "Peña Ñoña S. L.",
        "deshabilitada",
        False,
    )
    assert _web(admin_importado) == antes
    fila = consultar(
        base_importada,
        "SELECT tipo, slug, orden FROM entidades WHERE tipo = 'colaborador' AND orden = 8",
    )
    assert [tuple(f) for f in fila] == [("colaborador", "pena-nona-s-l", 8)]
    # Con el mismo nombre, otra identidad; un nombre sin letras latinas también vale.
    for nombre, slug in (("Peña Ñoña S.L.", "pena-nona-s-l-2"), ("山", "empresa")):
        assert _alta(admin_importado, nombre=nombre, logo=LOGO).status_code == 201
        [(ultimo,)] = consultar(
            base_importada, "SELECT slug FROM entidades ORDER BY id DESC LIMIT 1"
        )
        assert ultimo == slug
    assert [e["orden"] for e in admin_importado.get(RUTA).json()["elementos"]] == [1, 2, 3]


def test_un_patrocinador_no_tiene_ficha(base_con_admin, cliente_admin):
    patrocinador = colaborador(base_con_admin, "Patrocinio ficticio", tipo="patrocinador")
    assert cliente_admin.get(f"{RUTA}/disponibles").json() == {"elementos": [], "total": 0}
    r = _alta(cliente_admin, entidad_id=patrocinador)
    assert (r.status_code, r.json()) == (404, {"error": "El colaborador no existe."})
    assert consultar(base_con_admin, "SELECT count(*) FROM fichas_colaborador") == [(0,)]


@pytest.mark.parametrize(
    ("datos", "campo"),
    [
        ({"logo": LOGO}, "nombre"),
        ({"nombre": "Ficticia"}, "logotipo"),
        ({"nombre": " ", "logo": LOGO}, "nombre"),
        ({"nombre": "x" * 151, "logo": LOGO}, "nombre"),
        ({"nombre": "Dos\nlíneas", "logo": LOGO}, "nombre"),
        ({"nombre": "Nulo\x00", "logo": LOGO}, "nombre"),
        ({"nombre": "Ficticia", "logo": ""}, "logotipo"),
        ({"nombre": "Ficticia", "logo": "/media/" + "a" * 32 + ".pdf"}, "logotipo"),
        ({"nombre": "Ficticia", "logo": "https://e.test/logo.PDF"}, "logotipo"),
        ({"nombre": "Ficticia", "logo": "http://e.test/logo.png"}, "logotipo"),
        ({"nombre": "Ficticia", "logo": LOGO, "web": "e.test"}, "enlace web"),
        ({"nombre": "Ficticia", "logo": LOGO, "web": "javascript:alert(1)"}, "enlace web"),
        ({"entidad_id": "1"}, "colaborador"),
        # Las dos formas a la vez.
        ({"entidad_id": 1, "nombre": "Ficticia", "logo": LOGO}, "nombre"),
    ],
)
def test_alta_no_valida(base_con_admin, cliente_admin, datos, campo):
    r = _alta(cliente_admin, **datos)
    assert r.status_code == 400
    assert r.json() == {"error": f"Revisa el campo «{campo}»."}
    assert consultar(base_con_admin, "SELECT count(*) FROM entidades") == [(0,)]


def test_un_archivo_que_no_es_imagen_no_sirve_de_logotipo(cliente_admin):
    """El tipo sale del contenido real del archivo, no de su nombre (FR-033)."""
    imagen = subir(cliente_admin, PNG, "logo.gpx").json()["url"]
    track = subir(cliente_admin, GPX, "logo.png").json()["url"]
    assert _alta(cliente_admin, nombre="Ficticia", logo=imagen).status_code == 201
    assert _alta(cliente_admin, nombre="Ficticia", logo=track).status_code == 400


# ── Edición y los dos interruptores (FR-003 a FR-005, FR-007) ────────────────────────────────


def test_habilitar_y_publicar_son_independientes(base_importada, admin_importado):
    entidad = colaborador(base_importada, "Ficticia", publicada=False)
    e = _alta(admin_importado, entidad_id=entidad).json()
    assert _web(admin_importado) == []
    r = _cambiar(admin_importado, e, habilitada=True)
    assert r.status_code == 200, r.text
    e = r.json()
    assert (e["estado"], e["publicada_web"], _web(admin_importado)) == ("habilitada", False, [])
    # La versión de la web no se mueve al habilitar, ni la de la ficha al publicar el logotipo.
    assert (e["version"], e["version_web"]) == (2, 1)
    e = _cambiar(admin_importado, e, publicada_web=True).json()
    assert (e["estado"], e["publicada_web"]) == ("habilitada", True)
    assert (e["version"], e["version_web"]) == (2, 2)
    assert [c["name"] for c in _web(admin_importado)] == ["Ficticia"]
    e = _cambiar(admin_importado, e, habilitada=False).json()
    assert (e["estado"], len(_web(admin_importado))) == ("deshabilitada", 1)


def test_editar_la_ficha_completa(base_importada, admin_importado):
    e = _ver(admin_importado, empresa(base_importada))
    datos = {
        "nombre": "Tienda renombrada",
        "web": "https://tienda.test",
        "descripcion": "Primera línea.\r\nSegunda línea.",
        "direccion": "Calle Ficticia, 1",
        "correo": "Hola@Tienda.TEST",
        "telefono": " 942 00 00 00 ",
        "orden": 5,
    }
    r = _cambiar(admin_importado, e, **datos)
    assert r.status_code == 200, r.text
    nueva = r.json()
    assert {c: nueva[c] for c in datos} == {
        **datos,
        "descripcion": "Primera línea.\nSegunda línea.",
        "correo": "hola@tienda.test",
        "telefono": "942 00 00 00",
    }
    assert (nueva["version"], nueva["version_web"]) == (e["version"] + 1, e["version_web"] + 1)
    # El cambio se ve en «Colaboradores»: es el mismo dato, sin copia (FR-004).
    panel = admin_importado.get("/api/content?admin=1").json()["data"]["collaborators"]
    assert [(c["name"], c["url"]) for c in panel] == [("Tienda renombrada", "https://tienda.test")]
    # Vaciar el contacto lo quita.
    vacia = _cambiar(admin_importado, nueva, correo="", telefono=None).json()
    assert (vacia["correo"], vacia["telefono"]) == (None, None)


@pytest.mark.parametrize(
    ("cambios", "campo"),
    [
        ({"nombre": None}, "nombre"),
        ({"logo": ""}, "logotipo"),
        ({"web": "ftp://e.test"}, "enlace web"),
        ({"descripcion": "x" * 1001}, "descripción"),
        ({"direccion": "x" * 201}, "dirección"),
        ({"direccion": None}, "dirección"),
        ({"correo": "sin-arroba"}, "correo de contacto"),
        ({"telefono": "123"}, "teléfono de contacto"),
        ({"orden": -1}, "orden"),
        ({"orden": 10_000}, "orden"),
        ({"orden": "3"}, "orden"),
        ({"habilitada": "sí"}, "habilitada en el área"),
        ({"publicada_web": None}, "logotipo en la web pública"),
        ({"version": 0}, "versión"),
        ({"nombre": "Otro", "version_web": None}, "versión"),
    ],
)
def test_edicion_no_valida_no_guarda_nada(base_con_admin, cliente_admin, cambios, campo):
    e = _ver(cliente_admin, empresa(base_con_admin))
    r = _cambiar(cliente_admin, e, **{"descripcion": "Cambio a medias", **cambios})
    assert r.status_code == 400, r.text
    assert r.json() == {"error": f"Revisa el campo «{campo}»."}
    assert _ver(cliente_admin, e["id"]) == e


def test_cambiar_la_web_exige_haber_visto_su_version(base_con_admin, cliente_admin):
    e = _ver(cliente_admin, empresa(base_con_admin))
    r = escribir(cliente_admin, "PATCH", f"{RUTA}/{e['id']}", json={"version": 1, "nombre": "Otra"})
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «versión»."})
    # Lo que solo es de la ficha no la necesita.
    r = escribir(cliente_admin, "PATCH", f"{RUTA}/{e['id']}", json={"version": 1, "orden": 3})
    assert (r.status_code, r.json()["orden"]) == (200, 3)


def test_dos_personas_con_la_misma_ficha_abierta(base_importada, admin_importado):
    """El segundo en guardar recibe el aviso, también si el primero tocó solo la web (US1.5)."""
    abierta = _ver(admin_importado, empresa(base_importada))
    assert _cambiar(admin_importado, abierta, nombre="La primera").status_code == 200
    r = _cambiar(admin_importado, abierta, direccion="Calle de la segunda", nombre="La segunda")
    assert r.status_code == 409
    assert "Otra persona ha modificado" in r.json()["error"]
    ahora = _ver(admin_importado, abierta["id"])
    assert (ahora["nombre"], ahora["direccion"]) == ("La primera", "")
    # Y al revés: una edición desde «Colaboradores» también cuenta.
    c = admin_importado.get("/api/content?admin=1").json()["data"]["collaborators"][0]
    r = escribir(
        admin_importado,
        "PUT",
        f"/api/admin/entidades/colaboradores/{c['id']}",
        json={**c, "name": "Desde Colaboradores"},
    )
    assert r.status_code == 200, r.text
    assert _cambiar(admin_importado, ahora, direccion="Otra").status_code == 409


def test_guardar_sin_cambios_no_sube_la_version_ni_se_audita(base_con_admin, cliente_admin):
    e = _ver(cliente_admin, empresa(base_con_admin))
    igual = {c: e[c] for c in ("nombre", "web", "descripcion", "correo", "orden", "publicada_web")}
    r = _cambiar(cliente_admin, e, **igual, habilitada=True, archivada=False)
    assert (r.status_code, r.json()) == (200, e)
    assert _auditoria(base_con_admin) == []


def test_auditoria_con_los_campos_y_sin_sus_valores(base_con_admin, cliente_admin):
    """FR-030: consta quién y qué campos cambió; nunca el contacto."""
    e = _alta(cliente_admin, nombre="Ficticia", logo=LOGO).json()
    _cambiar(
        cliente_admin,
        e,
        nombre="Otra",
        correo="hola@tienda.test",
        telefono="942000000",
        habilitada=True,
    )
    filas = _auditoria(base_con_admin)
    assert [f[:2] for f in filas] == [
        ("empresa.creada", "empresa"),
        ("empresa.actualizada", "empresa"),
        ("empresa.habilitada", "empresa"),
    ]
    assert filas[1][2] == {"campos": ["nombre", "correo", "telefono"]}
    assert "tienda.test" not in str(filas) and "942000000" not in str(filas)
    actores = consultar(base_con_admin, "SELECT DISTINCT actor_tipo, actor_id FROM auditoria")
    assert [tuple(a) for a in actores] == [("administrador", 1)]


# ── Permisos (FR-031) ────────────────────────────────────────────────────────────────────────

RUTAS = [
    ("GET", "/empresas"),
    ("GET", "/empresas/disponibles"),
    ("POST", "/empresas"),
    ("GET", "/empresas/1"),
    ("PATCH", "/empresas/1"),
    ("GET", "/ventajas"),
    ("POST", "/ventajas"),
    ("GET", "/ventajas/1"),
    ("PATCH", "/ventajas/1"),
    ("GET", "/ventajas/1/vista-previa"),
]


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS)
def test_permisos(base_migrada, metodo, ruta):
    crear_admin(base_migrada)
    crear_cuenta(base_migrada)
    ventaja(base_migrada, empresa(base_migrada))
    url = f"/api/admin/area{ruta}"
    cuerpo = {} if metodo == "GET" else {"json": {"version": 1}}
    with crear_cliente(base_migrada) as c:
        assert c.request(metodo, url, **cuerpo).status_code == 401
        # La sesión de un corredor no abre el panel.
        assert entrar_cuenta(c).status_code == 200
        assert c.request(metodo, url, **cuerpo).status_code == 401
        assert entrar(c).status_code == 200
        if metodo != "GET":
            assert c.request(metodo, url, **cuerpo).status_code == 403  # sin CSRF
            ajeno = escribir(c, metodo, url, headers={"Origin": "https://otra.test"}, **cuerpo)
            assert ajeno.status_code == 403
        else:
            assert c.get(url).status_code == 200
    with crear_cliente(base_migrada, area_activa="no") as c:
        assert entrar(c).status_code == 200
        assert escribir(c, metodo, url, **cuerpo).status_code == 404


def test_lo_que_no_existe(cliente_admin):
    assert cliente_admin.get(f"{RUTA}/99").json() == {"error": "La empresa no existe."}
    r = escribir(cliente_admin, "PATCH", f"{RUTA}/99", json={"version": 1})
    assert (r.status_code, r.json()) == (404, {"error": "La empresa no existe."})
    assert escribir(cliente_admin, "DELETE", f"{RUTA}/1").status_code == 405
