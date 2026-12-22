"""Feature 019 · US1 y US8: pedir una vinculación y responder a una aclaración (T011 y T041)."""

import pytest

from app.services import vinculos
from tests.conftest import (
    consultar,
    crear_cliente,
    crear_cuenta,
    entrar_cuenta,
    escribir_cuenta,
)
from tests.corredores import (
    CLASE,
    CORREDORES,
    abrir,
    admin_de,
    clasificar,
    en_sesion,
    pedir,
    prueba,
    version_de,
    vincular,
)

RUTA = "/api/area/yo/vinculos"
OPCIONES = "/api/area/pasaporte/opciones"
SECRETO = "Llevaba el chip ficticio 4471"


@pytest.fixture
def base(base_importada):
    clasificar(base_importada)
    abrir(base_importada)
    crear_cuenta(base_importada)
    return base_importada


@pytest.fixture
def ana(base):
    with crear_cliente(base, ip="203.0.113.20") as c:
        assert entrar_cuenta(c).status_code == 200
        yield c


def _pedir(c, dorsal="101", clasificacion=CLASE, **campos):
    datos = {"clasificacion": clasificacion, "dorsal": dorsal, **campos}
    return escribir_cuenta(c, "POST", RUTA, json=datos)


def _error(r, codigo: int, contiene: str) -> None:
    assert r.status_code == codigo, r.text
    assert contiene in r.json()["error"], r.text


# ── Opciones (FR-005) ────────────────────────────────────────────────────────────────────────


def test_opciones_solo_con_clasificacion_publicada(base, ana):
    prueba(base, 2024)
    clasificar(base, anio=2024)
    clasificar(base, slug="speed-14k", publicada=False)
    ediciones = ana.get(OPCIONES).json()["ediciones"]
    assert [e["anio"] for e in ediciones] == ["2026", "2024"]
    assert ediciones[0]["pruebas"] == [
        {"clasificacion": CLASE, "prueba": "Trail Peñasagra", "km": 27.0, "ya_pedida": False}
    ]
    assert _pedir(ana).status_code == 201
    ediciones = ana.get(OPCIONES).json()["ediciones"]
    assert [e["pruebas"][0]["ya_pedida"] for e in ediciones] == [True, False]


def test_sin_clasificaciones_no_hay_opciones(base_con_admin):
    abrir(base_con_admin)
    crear_cuenta(base_con_admin)
    with crear_cliente(base_con_admin) as c:
        entrar_cuenta(c)
        assert c.get(OPCIONES).json() == {"ediciones": []}


# ── Solicitar (FR-006, FR-008, FR-013) ───────────────────────────────────────────────────────


def test_una_solicitud_queda_pendiente_y_no_envia_correos(base, ana):
    correos = consultar(base, "SELECT count(*) FROM correos")
    r = _pedir(ana, comentario=f"  {SECRETO}  ")
    assert r.status_code == 201
    datos = r.json()
    assert datos["estado"] == "pendiente" and datos["version"] == 1
    assert (datos["anio"], datos["prueba"], datos["dorsal"]) == (2026, "Trail Peñasagra", "101")
    assert datos["comentario"] == SECRETO
    assert datos["motivo"] is None and datos["aclaraciones"] == []
    assert ana.get(RUTA).json() == {"solicitudes": [datos]}
    # Pedir no vincula (FR-006) ni avisa por correo (FR-013).
    assert consultar(base, "SELECT count(*) FROM vinculos_resultado") == [(0,)]
    assert consultar(base, "SELECT count(*) FROM correos") == correos
    assert ana.get("/api/area/yo/pasaporte").json()["participaciones"] == []


@pytest.mark.parametrize(
    ("escrito", "oficial"), [("  101 ", "101"), ("a7", "A7"), ("A7", "A7"), ("106", "106")]
)
def test_el_dorsal_se_guarda_como_en_la_clasificacion(ana, escrito, oficial):
    r = _pedir(ana, escrito)
    assert r.status_code == 201 and r.json()["dorsal"] == oficial


@pytest.mark.parametrize("dorsal", ["999", "10", "1011", "%", "_01"])
def test_un_dorsal_que_no_esta(base, ana, dorsal):
    _error(_pedir(ana, dorsal), 400, "Revisa el campo «dorsal»: no está en la clasificación")
    assert consultar(base, "SELECT count(*) FROM solicitudes_vinculo") == [(0,)]


def test_una_clasificacion_sin_publicar_responde_como_una_que_no_existe(base, ana):
    clasificar(base, slug="speed-14k", publicada=False)
    oculta, inventada = _pedir(ana, clasificacion="speed-14k-2026"), _pedir(ana, clasificacion="x")
    _error(oculta, 400, "Revisa el campo «prueba»")
    assert oculta.json() == inventada.json()


@pytest.mark.parametrize(
    ("campos", "etiqueta"),
    [
        ({"dorsal": ""}, "dorsal"),
        ({"dorsal": "   "}, "dorsal"),
        ({"dorsal": "1" * 31}, "dorsal"),
        ({"dorsal": 101}, "dorsal"),
        ({"clasificacion": ""}, "prueba"),
        ({"comentario": "x" * 1001}, "información para la revisión"),
        ({"comentario": None}, "información para la revisión"),
    ],
)
def test_datos_no_validos(ana, campos, etiqueta):
    r = _pedir(ana, **campos)
    assert (r.status_code, r.json()) == (400, {"error": f"Revisa el campo «{etiqueta}»."})


def test_un_campo_de_mas_se_rechaza(ana):
    assert _pedir(ana, cuenta_id=99).status_code == 400


def test_no_se_repite_una_prueba_pedida_o_vinculada(base, ana):
    assert _pedir(ana).status_code == 201
    _error(_pedir(ana), 409, "Ya tienes una solicitud abierta")
    _error(_pedir(ana, "105"), 409, "Ya tienes una solicitud abierta")
    from tests.corredores import aprobar

    aprobar(base, 1, "101")
    _error(_pedir(ana, "105"), 409, "Ya tienes vinculada esa prueba")


def test_tras_un_rechazo_se_puede_volver_a_pedir(base, ana):
    pedida = _pedir(ana).json()["id"]
    en_sesion(
        base, lambda db: vinculos.rechazar(db, pedida, 1, admin_de(base), "No coincide.", None)
    )
    assert _pedir(ana, "102").status_code == 201
    solicitudes = ana.get(RUTA).json()["solicitudes"]
    # Las abiertas, primero; el rechazo conserva su motivo.
    assert [s["estado"] for s in solicitudes] == ["pendiente", "rechazada"]
    assert solicitudes[1]["motivo"] == "No coincide."


def test_como_mucho_diez_sin_resolver(base, ana):
    [(cuenta,)] = consultar(base, "SELECT id FROM cuentas")
    for anio in range(2010, 2010 + vinculos.ABIERTAS_MAX):
        prueba(base, anio)
        clasificar(base, anio=anio)
        pedir(base, cuenta, "101", f"trail-27k-{anio}")
    _error(_pedir(ana), 409, "Tienes 10 solicitudes sin resolver")
    en_sesion(base, lambda db: vinculos.rechazar(db, 1, 1, admin_de(base), "No coincide.", None))
    assert _pedir(ana).status_code == 201


def test_como_mucho_diez_envios_por_hora(base, ana):
    """Cuentan también los que fallan: probar dorsales sin fin no sale gratis (FR-009)."""
    for _ in range(10):
        assert _pedir(ana, "999").status_code == 400
    r = _pedir(ana)
    assert r.status_code == 429 and "Retry-After" in r.headers
    # Leer no cuenta y otra cuenta no paga por esta.
    assert ana.get(RUTA).status_code == 200
    crear_cuenta(base, "eva@example.test")
    with crear_cliente(base, ip="203.0.113.21") as eva:
        entrar_cuenta(eva, "eva@example.test")
        assert _pedir(eva).status_code == 201


def test_no_dice_que_la_fila_es_de_otra_cuenta(base, ana):
    """La respuesta y la lista son las de cualquier otra solicitud (FR-007)."""
    eva = crear_cuenta(base, "eva@example.test", nombre="Eva", apellidos="Secreta")
    vincular(base, eva, "101")
    ocupada = _pedir(ana, "101")
    assert ocupada.status_code == 201 and ocupada.json()["estado"] == "pendiente"
    for r in (ocupada, ana.get(RUTA), ana.get(OPCIONES), ana.get("/api/area/yo/pasaporte")):
        assert "Secreta" not in r.text and "eva@" not in r.text
    assert "vinculado" not in ocupada.text


def test_permisos(base):
    crear_cuenta(base, "sin@example.test", verificada=False)
    cuerpo = {"clasificacion": CLASE, "dorsal": "101"}
    with crear_cliente(base) as c:
        assert c.post(RUTA, json=cuerpo).status_code == 401
        assert c.get(RUTA).status_code == c.get(OPCIONES).status_code == 401
        entrar_cuenta(c, "sin@example.test")
        assert c.get(RUTA).status_code == c.get(OPCIONES).status_code == 403
        assert escribir_cuenta(c, "POST", RUTA, json=cuerpo).status_code == 403
    with crear_cliente(base, ip="203.0.113.22") as c:
        entrar_cuenta(c)
        assert c.post(RUTA, json=cuerpo).status_code == 403  # sin CSRF
        ajeno = {"Origin": "https://otro.example"}
        assert escribir_cuenta(c, "POST", RUTA, json=cuerpo, headers=ajeno).status_code == 403
    assert consultar(base, "SELECT count(*) FROM solicitudes_vinculo") == [(0,)]


def test_el_corredor_no_recibe_lo_del_panel(base, ana):
    pedida = _pedir(ana).json()["id"]
    en_sesion(
        base,
        lambda db: vinculos.rechazar(
            db, pedida, 1, admin_de(base), "No coincide.", "Nota solo para la organización"
        ),
    )
    r = ana.get(RUTA)
    assert "Nota solo" not in r.text
    assert set(r.json()["solicitudes"][0]) == {
        "id",
        "anio",
        "prueba",
        "dorsal",
        "comentario",
        "estado",
        "en_revision",
        "motivo",
        "aclaraciones",
        "creado_en",
        "resuelta_en",
        "version",
    }


# ── Responder (US8) ──────────────────────────────────────────────────────────────────────────


def _preguntar(url: str, solicitud: int, pregunta: str = "¿Con qué club corriste?") -> None:
    version = version_de(url, solicitud)
    en_sesion(
        url,
        lambda db: vinculos.pedir_aclaracion(
            db, solicitud, version, admin_de(url), pregunta, "Nota interna"
        ),
    )


def _responder(c, solicitud: int, version: int, respuesta: str = "Con el Club ficticio"):
    datos = {"respuesta": respuesta, "version": version}
    return escribir_cuenta(c, "POST", f"{RUTA}/{solicitud}/respuesta", json=datos)


def test_responder_la_devuelve_a_la_cola_y_admite_mas_rondas(base, ana):
    pedida = _pedir(ana).json()["id"]
    _preguntar(base, pedida)
    [actual] = ana.get(RUTA).json()["solicitudes"]
    assert actual["estado"] == "requiere_informacion" and actual["version"] == 2
    [aclaracion] = actual["aclaraciones"]
    assert aclaracion["pregunta"] == "¿Con qué club corriste?" and aclaracion["respuesta"] is None
    assert set(aclaracion) == {"pregunta", "pedida_en", "respuesta", "respondida_en"}
    r = _responder(ana, pedida, 2)
    assert r.status_code == 200
    assert r.json()["estado"] == "pendiente" and r.json()["version"] == 3
    _preguntar(base, pedida, "¿Y tu categoría?")
    ultima = _responder(ana, pedida, 4, "Senior").json()
    assert [a["respuesta"] for a in ultima["aclaraciones"]] == ["Con el Club ficticio", "Senior"]
    assert ana.get("/api/area/yo").json()["pasaporte"]["por_responder"] == 0


def test_no_se_responde_a_lo_que_no_se_ha_preguntado(base, ana):
    pedida = _pedir(ana).json()["id"]
    _error(_responder(ana, pedida, 1), 409, "ya no espera tu respuesta")
    _preguntar(base, pedida)
    _error(_responder(ana, pedida, 1), 409, "ya no espera tu respuesta")
    assert _responder(ana, pedida, 2).status_code == 200
    _error(_responder(ana, pedida, 2), 409, "ya no espera tu respuesta")
    _error(_responder(ana, pedida, 3), 409, "ya no espera tu respuesta")
    assert consultar(base, "SELECT count(*) FROM aclaraciones_vinculo") == [(1,)]


@pytest.mark.parametrize("respuesta", ["", "   ", "x" * 1001, None, 5])
def test_respuestas_no_validas(base, ana, respuesta):
    pedida = _pedir(ana).json()["id"]
    _preguntar(base, pedida)
    r = _responder(ana, pedida, 2, respuesta)
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «respuesta»."})


def test_la_de_otra_cuenta_no_existe(base, ana):
    eva = crear_cuenta(base, "eva@example.test")
    ajena = pedir(base, eva, "105")
    _preguntar(base, ajena)
    inventada = _responder(ana, 9999, 2)
    de_otra = _responder(ana, ajena, 2)
    assert de_otra.status_code == inventada.status_code == 404
    assert de_otra.json() == inventada.json() == {"error": "La solicitud no existe."}
    assert version_de(base, ajena) == 2


def test_responder_y_solicitar_comparten_el_limite(base, ana):
    pedida = _pedir(ana).json()["id"]
    for _ in range(9):
        assert _responder(ana, pedida, 1).status_code == 409
    assert _responder(ana, pedida, 1).status_code == 429
    assert _pedir(ana, "105").status_code == 429


def test_los_datos_de_prueba_no_repiten_dorsal():
    assert len({c[0] for c in CORREDORES}) == len(CORREDORES)
