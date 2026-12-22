"""Feature 019 · US2, US3 y US7: revisar, confirmar y retirar desde el panel (T017 y T038)."""

import pytest

from tests.conftest import consultar, crear_cliente, crear_cuenta, entrar_cuenta, escribir
from tests.corredores import (
    CLASE,
    abrir,
    aprobar,
    clasificar,
    estados,
    fila_de,
    pedir,
    prueba,
    vincular,
)

RUTA = "/api/admin/area/vinculos"
VINCULOS = "/api/admin/area/vinculos-resultado"
TEXTO = "No hemos podido contrastarla."
NOTA = "Nota solo para la organización"


@pytest.fixture
def base(base_importada, admin_importado):
    clasificar(base_importada)
    return base_importada


@pytest.fixture
def ana(base) -> int:
    return crear_cuenta(base, nombre="Ana", apellidos="Prueba Peñasagra")


@pytest.fixture
def eva(base) -> int:
    return crear_cuenta(base, "eva@example.test", nombre="Eva", apellidos="Otra")


def _decidir(c, solicitud: int, decision: str, version: int = 1, **campos):
    datos = {"decision": decision, "version": version, **campos}
    return escribir(c, "PATCH", f"{RUTA}/{solicitud}", json=datos)


def _aprobar(c, solicitud: int, fila: int, version: int = 1, **campos):
    datos = {"resultado_id": fila, "evidencia": True, **campos}
    return _decidir(c, solicitud, "aprobar", version, **datos)


def _error(r, codigo: int, contiene: str) -> None:
    assert r.status_code == codigo, r.text
    assert contiene in r.json()["error"], r.text


# ── Ficha (FR-015) ───────────────────────────────────────────────────────────────────────────


def test_la_ficha_pone_la_fila_oficial_al_lado(base, ana, admin_importado):
    pedida = pedir(base, ana, "a7", comentario="Llevaba camiseta verde")
    f = admin_importado.get(f"{RUTA}/{pedida}").json()
    assert f["situacion"] == f["estado"] == "pendiente"
    assert f["comentario"] == "Llevaba camiseta verde"
    assert f["cuenta"]["correo"] == "ana@example.test"
    assert f["clasificacion"]["id"] == CLASE and f["clasificacion"]["publicada"] is True
    assert f["candidata"] == {
        "id": fila_de(base, "A7"),
        "puesto": 3,
        "dorsal": "A7",
        "nombre": "Eva Supuesta",
        "tiempo": "02:41:33",
        "categoria": "Veterana",
        "club": "Club ficticio",
        "sexo": "F",
        "estado": "Finalizado",
        "vinculada": None,
    }
    assert f["vinculo"] is None and f["otras"] == [] and f["aclaraciones"] == []
    assert admin_importado.get(f"{RUTA}/9999").status_code == 404


def test_la_ficha_dice_de_quien_es_la_fila_y_quien_mas_la_pide(base, ana, eva, admin_importado):
    suya = pedir(base, eva, "101")
    pedida = pedir(base, ana, "101")
    f = admin_importado.get(f"{RUTA}/{pedida}").json()
    assert f["candidata"]["vinculada"] is None
    assert f["otras"] == [{"id": suya, "cuenta": "Eva Otra", "situacion": "pendiente"}]
    aprobar(base, suya, "101")
    f = admin_importado.get(f"{RUTA}/{pedida}").json()
    assert f["candidata"]["vinculada"] == {"solicitud_id": suya, "cuenta": "Eva Otra"}
    assert f["otras"][0]["situacion"] == "aprobada"


def test_buscar_otras_filas(base, ana, admin_importado):
    pedida = pedir(base, ana, "101")
    ruta = f"{RUTA}/{pedida}/filas"
    r = admin_importado.get(ruta, params={"q": "hipotetico"}).json()
    assert r["total"] == 1 and r["filas"][0]["dorsal"] == "106"
    assert admin_importado.get(ruta, params={"q": "A7"}).json()["filas"][0]["nombre"] == (
        "Eva Supuesta"
    )
    assert admin_importado.get(ruta, params={"q": "Club"}).json()["total"] == 7
    assert admin_importado.get(ruta, params={"q": "%"}).json() == {"filas": [], "total": 0}
    assert admin_importado.get(ruta, params={"q": "  "}).json() == {"filas": [], "total": 0}
    assert admin_importado.get(ruta).status_code == 400
    assert admin_importado.get(f"{RUTA}/9999/filas", params={"q": "a"}).status_code == 404


# ── Decidir (FR-016 a FR-023) ────────────────────────────────────────────────────────────────


def test_aprobar_guarda_lo_que_se_contrasto(base, ana, admin_importado):
    pedida = pedir(base, ana, "101")
    r = _aprobar(admin_importado, pedida, fila_de(base, "101"), nota_interna=NOTA)
    assert r.status_code == 200, r.text
    f = r.json()
    assert f["situacion"] == "aprobada" and f["version"] == 2 and f["nota_interna"] == NOTA
    assert f["resuelta_por"] == "admin" and f["resuelta_en"]
    v = f["vinculo"]
    assert v["estado"] == "vigente" and v["version"] == 1 and v["aprobado_por"] == "admin"
    assert v["copia"] == {
        "dorsal": "101",
        "nombre": "Ana Ficticia Peña",
        "tiempo": "02:30:00",
        "puesto": 1,
        "categoria": "Senior",
        "estado": "Finalizado",
    }
    [(origen, importada)] = consultar(
        base,
        "SELECT v.importada_en_origen, c.importada_en FROM vinculos_resultado v, clasificaciones c",
    )
    assert origen == importada


def test_se_puede_aprobar_con_otra_fila_de_la_misma_clasificacion(base, ana, admin_importado):
    """Se equivocó de dorsal: la evidencia manda y la copia es la de la fila elegida."""
    pedida = pedir(base, ana, "102")
    f = _aprobar(admin_importado, pedida, fila_de(base, "101")).json()
    assert f["dorsal"] == "102" and f["vinculo"]["copia"]["dorsal"] == "101"
    assert f["candidata"]["dorsal"] == "101"


@pytest.mark.parametrize(
    ("campos", "mensaje"),
    [
        ({"resultado_id": None}, "Elige la fila de la clasificación"),
        ({"evidencia": None}, "Coincidir en nombre, dorsal o club no basta"),
        ({"evidencia": False}, "Coincidir en nombre, dorsal o club no basta"),
        ({"evidencia": "sí"}, "Revisa el campo «evidencia de la organización»"),
        ({"resultado_id": "1"}, "Revisa el campo «fila de la clasificación»"),
        ({"nota_interna": "x" * 501}, "Revisa el campo «nota interna»"),
        ({"version": 0}, "Revisa el campo"),
        ({"decision": "vincular"}, "Revisa el campo «decisión»"),
    ],
)
def test_aprobar_sin_lo_necesario(base, ana, admin_importado, campos, mensaje):
    pedida = pedir(base, ana, "101")
    datos = {"decision": "aprobar", "resultado_id": fila_de(base, "101"), "evidencia": True}
    r = escribir(
        admin_importado, "PATCH", f"{RUTA}/{pedida}", json={**datos, "version": 1, **campos}
    )
    _error(r, 400, mensaje)
    assert estados(base) == []


def test_la_fila_tiene_que_ser_de_esa_clasificacion(base, ana, admin_importado):
    otra = clasificar(base, slug="speed-14k")
    pedida = pedir(base, ana, "101")
    _error(_aprobar(admin_importado, pedida, fila_de(base, "101", otra)), 409, "ya no está")
    _error(_aprobar(admin_importado, pedida, 99999), 409, "ya no está")
    consultar(base, "UPDATE clasificaciones SET publicada = false")
    _error(_aprobar(admin_importado, pedida, fila_de(base, "101")), 409, "no está publicada")
    assert estados(base) == []


def test_una_fila_de_otra_cuenta_da_conflicto_con_su_nombre(base, ana, eva, admin_importado):
    vincular(base, eva, "101")
    pedida = pedir(base, ana, "101")
    r = _aprobar(admin_importado, pedida, fila_de(base, "101"))
    assert (r.status_code, r.json()) == (
        409,
        {"error": "Ese resultado ya está vinculado a la cuenta de Eva Otra."},
    )
    assert admin_importado.get(f"{RUTA}/{pedida}").json()["estado"] == "pendiente"


@pytest.mark.parametrize("decision", ["pedir_aclaracion", "rechazar"])
@pytest.mark.parametrize("motivo", [None, "", "  ", "no", "x" * 501])
def test_el_solicitante_siempre_recibe_un_texto(base, ana, admin_importado, decision, motivo):
    pedida = pedir(base, ana, "101")
    _error(
        _decidir(admin_importado, pedida, decision, motivo=motivo),
        400,
        "Escribe el texto para el solicitante, de 3 a 500 caracteres.",
    )


def test_rechazar_y_no_volver_a_decidir(base, ana, admin_importado):
    pedida = pedir(base, ana, "101")
    f = _decidir(admin_importado, pedida, "rechazar", motivo=TEXTO, nota_interna=NOTA).json()
    assert f["situacion"] == "rechazada" and f["motivo"] == TEXTO and f["nota_interna"] == NOTA
    fila = fila_de(base, "101")
    for r in (
        _aprobar(admin_importado, pedida, fila, 2),
        _decidir(admin_importado, pedida, "rechazar", 2, motivo=TEXTO),
        _decidir(admin_importado, pedida, "pedir_aclaracion", 2, motivo=TEXTO),
    ):
        _error(r, 409, "ya está resuelta")


def test_pedir_una_aclaracion_y_resolver_sin_respuesta(base, ana, admin_importado):
    pedida = pedir(base, ana, "101")
    f = _decidir(admin_importado, pedida, "pedir_aclaracion", motivo="¿Tu club?").json()
    assert f["situacion"] == "requiere_informacion" and f["motivo"] is None
    [aclaracion] = f["aclaraciones"]
    assert aclaracion["pregunta"] == "¿Tu club?" and aclaracion["pedida_por"] == "admin"
    _error(
        _decidir(admin_importado, pedida, "pedir_aclaracion", 2, motivo="¿Y?…"),
        409,
        "Ya se ha pedido una aclaración",
    )
    assert _aprobar(admin_importado, pedida, fila_de(base, "101"), 2).status_code == 200


@pytest.mark.parametrize(("nueva", "queda"), [(None, NOTA), ("Otra nota", "Otra nota"), ("", None)])
def test_la_nota_interna_se_conserva_se_cambia_o_se_borra(base, ana, admin_importado, nueva, queda):
    pedida = pedir(base, ana, "101")
    _decidir(admin_importado, pedida, "pedir_aclaracion", motivo="¿Tu club?", nota_interna=NOTA)
    campos = {} if nueva is None else {"nota_interna": nueva}
    f = _aprobar(admin_importado, pedida, fila_de(base, "101"), 2, **campos).json()
    assert f["nota_interna"] == queda


def test_con_una_version_anterior_no_se_decide(base, ana, admin_importado):
    pedida = pedir(base, ana, "101")
    _decidir(admin_importado, pedida, "pedir_aclaracion", motivo="¿Tu club?")
    fila = fila_de(base, "101")
    assert _aprobar(admin_importado, pedida, fila, 1).status_code == 409
    assert _decidir(admin_importado, pedida, "rechazar", 1, motivo=TEXTO).status_code == 409
    assert estados(base) == []


def test_ninguna_decision_envia_correos(base, ana, eva, admin_importado):
    antes = consultar(base, "SELECT count(*) FROM correos")
    una, otra = pedir(base, ana, "101"), pedir(base, eva, "105")
    _decidir(admin_importado, una, "pedir_aclaracion", motivo="¿Tu club?")
    _aprobar(admin_importado, una, fila_de(base, "101"), 2)
    _decidir(admin_importado, otra, "rechazar", motivo=TEXTO)
    assert consultar(base, "SELECT count(*) FROM correos") == antes


def test_se_revisa_tambien_con_el_pasaporte_cerrado(base, ana, admin_importado):
    pedida = pedir(base, ana, "101")
    for acceso in ("cerrado", "socios"):
        abrir(base, acceso)
        assert admin_importado.get(RUTA).json()["total"] == 1
        assert admin_importado.get(f"{RUTA}/{pedida}").status_code == 200
    abrir(base, "cerrado")
    assert _aprobar(admin_importado, pedida, fila_de(base, "101")).status_code == 200


def test_la_auditoria_no_lleva_dorsal_ni_textos(base, ana, admin_importado):
    pedida = pedir(base, ana, "101", comentario="Llevaba camiseta verde")
    _decidir(admin_importado, pedida, "pedir_aclaracion", motivo="¿Tu club?", nota_interna=NOTA)
    _aprobar(admin_importado, pedida, fila_de(base, "101"), 2)
    filas = consultar(
        base,
        "SELECT actor_tipo, accion, entidad, entidad_id, datos FROM auditoria"
        " WHERE accion LIKE 'vinculo%' ORDER BY id",
    )
    comun = {"edicion": 2026, "prueba": "Trail Peñasagra"}
    assert [tuple(f) for f in filas] == [
        ("cuenta", "vinculo.solicitado", "solicitud_vinculo", str(pedida), comun),
        ("administrador", "vinculo.aclaracion_pedida", "solicitud_vinculo", str(pedida), comun),
        (
            "administrador",
            "vinculo.aprobado",
            "solicitud_vinculo",
            str(pedida),
            {**comun, "evidencia": True},
        ),
    ]


# ── Listado (FR-014) ─────────────────────────────────────────────────────────────────────────


@pytest.fixture
def varias(base) -> dict[str, int]:
    """Una solicitud en cada situación, de la más antigua a la más reciente."""
    from app.services import vinculos
    from tests.corredores import admin_de, en_sesion

    ids = {}
    for i, situacion in enumerate(
        ("en_revision", "aprobada", "rechazada", "requiere_informacion", "pendiente")
    ):
        cuenta = crear_cuenta(base, f"c{i}@example.test", nombre="Persona", apellidos=situacion)
        clase, dorsal = CLASE, f"{101 + i}" if i != 2 else "A7"
        if situacion == "en_revision":
            prueba(base, 2024)
            clase = clasificar(base, anio=2024)
        ids[situacion] = pedir(base, cuenta, dorsal, clase)
        admin = admin_de(base)
        if situacion in ("en_revision", "aprobada"):
            aprobar(base, ids[situacion], dorsal, clase)
        elif situacion == "rechazada":
            en_sesion(
                base,
                lambda db, s=ids[situacion], a=admin: vinculos.rechazar(db, s, 1, a, TEXTO, None),
            )
        elif situacion == "requiere_informacion":
            en_sesion(
                base,
                lambda db, s=ids[situacion], a=admin: vinculos.pedir_aclaracion(
                    db, s, 1, a, TEXTO, None
                ),
            )
    clasificar(base, anio=2024)
    return ids


def test_filtros_y_cuentas_del_listado(base, varias, admin_importado):
    def ids(**filtros):
        r = admin_importado.get(RUTA, params=filtros).json()
        assert r["total"] == len(r["elementos"])
        return [e["id"] for e in r["elementos"]]

    for situacion, solicitud in varias.items():
        assert ids(situacion=situacion) == [solicitud]
    # Por defecto, lo que espera a la organización; lo más antiguo, primero.
    assert set(ids()) == {varias["en_revision"], varias["pendiente"]}
    assert ids() == ids(situacion="por_atender")
    assert len(ids(situacion="todas")) == 5
    assert ids(situacion="todas", q="aprobada") == [varias["aprobada"]]
    assert ids(situacion="todas", q="C4@EXAMPLE") == [varias["pendiente"]]
    assert ids(situacion="todas", q="a7") == [varias["rechazada"]]
    assert ids(situacion="todas", q="%") == []
    assert ids(q="nadie") == []
    assert admin_importado.get(RUTA, params={"situacion": "otra"}).status_code == 400


def test_el_resumen_cuadra_con_el_listado(varias, admin_importado):
    bloque = admin_importado.get("/api/admin/area/resumen").json()["pasaporte"]
    assert bloque["acceso"] == "cerrado"
    for nombre in ("pendientes", "en_revision"):
        listado = admin_importado.get(RUTA, params=bloque[nombre]["filtro"]).json()
        assert bloque[nombre]["total"] == listado["total"] == 1


def test_una_respondida_se_distingue_en_la_cola(base, varias, admin_importado):
    from app.services import vinculos
    from tests.corredores import en_sesion

    pedida = varias["requiere_informacion"]
    [(cuenta,)] = consultar(
        base, "SELECT cuenta_id FROM solicitudes_vinculo WHERE id = :i", i=pedida
    )
    en_sesion(base, lambda db: vinculos.responder(db, cuenta, pedida, "Con el club", 2))
    filas = admin_importado.get(RUTA, params={"situacion": "pendiente"}).json()["elementos"]
    assert {f["id"]: f["respondida"] for f in filas} == {pedida: True, varias["pendiente"]: False}


def test_paginas_sin_repetir_ni_perder(base, varias, admin_importado):
    vistos = []
    for desde in range(0, 5, 2):
        r = admin_importado.get(
            RUTA, params={"situacion": "todas", "limite": 2, "desplazamiento": desde}
        ).json()
        assert r["total"] == 5
        vistos += [e["id"] for e in r["elementos"]]
    assert sorted(vistos) == sorted(varias.values())


def test_permisos_del_panel(base, ana):
    pedida = pedir(base, ana, "101")
    datos = {"decision": "rechazar", "motivo": TEXTO, "version": 1}
    lecturas = (RUTA, f"{RUTA}/{pedida}", f"{RUTA}/{pedida}/filas?q=a", VINCULOS)
    with crear_cliente(base, ip="203.0.113.31") as c:
        for _ in ("sin sesión", "con la del corredor"):
            assert {c.get(r).status_code for r in lecturas} == {401}
            assert escribir(c, "PATCH", f"{RUTA}/{pedida}", json=datos).status_code == 401
            for accion in ("confirmar", "retirar"):
                assert escribir(c, "POST", f"{VINCULOS}/1/{accion}", json={}).status_code == 401
            entrar_cuenta(c)


def test_decidir_exige_csrf(base, ana, admin_importado):
    pedida = pedir(base, ana, "101")
    datos = {"decision": "rechazar", "motivo": TEXTO, "version": 1}
    assert admin_importado.patch(f"{RUTA}/{pedida}", json=datos).status_code == 403


# ── Tras una corrección (US7) ────────────────────────────────────────────────────────────────


def _confirmar(c, vinculo: int, fila: int, version: int, evidencia: bool = True):
    datos = {"resultado_id": fila, "evidencia": evidencia, "version": version}
    return escribir(c, "POST", f"{VINCULOS}/{vinculo}/confirmar", json=datos)


def _retirar(c, vinculo: int, version: int, motivo: str = TEXTO):
    datos = {"motivo": motivo, "version": version}
    return escribir(c, "POST", f"{VINCULOS}/{vinculo}/retirar", json=datos)


@pytest.fixture
def corregida(base, ana) -> int:
    """La vinculación del 101, en revisión: el 101 es ahora de otra persona y Ana lleva el 108."""
    vinculo = vincular(base, ana, "101")
    clasificar(
        base,
        [
            ("101", "Otra Persona Ficticia", 1, "02:20:00", "Senior", "F", "Finalizado"),
            ("108", "Ana Ficticia Peña", 2, "02:31:00", "Senior", "F", "Finalizado"),
        ],
    )
    return vinculo


def test_confirmar_con_otra_fila_renueva_la_copia(base, corregida, admin_importado):
    antes = admin_importado.get(f"{RUTA}/1").json()
    assert antes["situacion"] == "en_revision" and antes["estado"] == "aprobada"
    # La ficha enseña lo que se aprobó y la fila que lleva ahora ese dorsal, que es otra persona.
    assert antes["vinculo"]["copia"]["nombre"] == "Ana Ficticia Peña"
    assert antes["candidata"]["nombre"] == "Otra Persona Ficticia"
    assert antes["vinculo"]["en_revision_desde"] and antes["vinculo"]["version"] == 2
    r = _confirmar(admin_importado, corregida, fila_de(base, "108"), 2)
    assert r.status_code == 200, r.text
    v = r.json()["vinculo"]
    assert r.json()["situacion"] == "aprobada" and v["estado"] == "vigente" and v["version"] == 3
    assert v["copia"]["dorsal"] == "108" and v["copia"]["tiempo"] == "02:31:00"
    assert v["en_revision_desde"] is None
    [(accion,)] = consultar(base, "SELECT accion FROM auditoria ORDER BY id DESC LIMIT 1")
    assert accion == "vinculo.confirmado"


def test_confirmar_exige_evidencia_fila_y_version(base, corregida, admin_importado, eva):
    fila = fila_de(base, "108")
    _error(_confirmar(admin_importado, corregida, fila, 2, False), 400, "no basta")
    _error(_confirmar(admin_importado, corregida, 99999, 2), 409, "ya no está")
    assert _confirmar(admin_importado, corregida, fila, 1).status_code == 409
    assert _confirmar(admin_importado, 9999, fila, 1).status_code == 404
    vincular(base, eva, "108")
    _error(_confirmar(admin_importado, corregida, fila, 2), 409, "a la cuenta de Eva Otra")
    consultar(base, "UPDATE clasificaciones SET publicada = false")
    _error(_confirmar(admin_importado, corregida, fila, 2), 409, "no está publicada")
    assert estados(base)[0] == ("en_revision", None, 2)


def test_solo_se_confirma_lo_que_esta_en_revision(base, ana, admin_importado):
    vinculo = vincular(base, ana, "101")
    r = _confirmar(admin_importado, vinculo, fila_de(base, "102"), 1)
    _error(r, 409, "ya no está en revisión")


@pytest.mark.parametrize("en_revision", [True, False])
def test_retirar_deja_la_fila_libre_y_permite_volver_a_pedir(
    base, ana, eva, admin_importado, en_revision
):
    vinculo = vincular(base, ana, "101")
    if en_revision:
        clasificar(base)
    version = 2 if en_revision else 1
    assert _retirar(admin_importado, vinculo, version, "no").status_code == 400
    assert _retirar(admin_importado, vinculo, version + 1).status_code == 409
    r = _retirar(admin_importado, vinculo, version)
    assert r.status_code == 200, r.text
    assert r.json()["situacion"] == "rechazada" and r.json()["motivo"] == TEXTO
    assert r.json()["vinculo"] is None and estados(base) == []
    [(datos,)] = consultar(base, "SELECT datos FROM auditoria WHERE accion = 'vinculo.retirado'")
    assert datos["estaba"] == ("en_revision" if en_revision else "vigente")
    # La fila puede ser de otra persona y quien la tenía puede volver a pedir la prueba.
    vincular(base, eva, "101")
    assert pedir(base, ana, "102")
    assert _retirar(admin_importado, vinculo, version).status_code == 404
