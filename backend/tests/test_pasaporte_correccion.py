"""Feature 019 · US6: corregir una clasificación sin perder el expediente (T034)."""

import io

import pytest

from app import cli
from app.services import cuentas
from app.services.clasificaciones import ClasificacionRechazada
from tests.conftest import (
    PASSWORD_CUENTA,
    consultar,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
)
from tests.corredores import (
    CLASE,
    abrir,
    clasificar,
    en_sesion,
    estados,
    fila_de,
    pedir,
    prueba,
    vincular,
)
from tests.test_clasificaciones import MAPEO1, _guardar, _previa

CSV_OTRA_PERSONA = "pos;dorsal;nombre;tiempo\n1;101;Otra Persona Ficticia;02:20:00\n"
CSV_IGUAL = "pos;dorsal;nombre;tiempo\n1;101;Ana Ficticia Peña;02:30:00\n"


@pytest.fixture
def base(base_importada):
    clasificar(base_importada)
    abrir(base_importada)
    return base_importada


@pytest.fixture
def ana(base) -> int:
    return crear_cuenta(base)


@pytest.fixture
def vinculadas(base, ana) -> list[int]:
    """Tres vinculaciones de tres cuentas en la misma clasificación."""
    eva = crear_cuenta(base, "eva@example.test")
    luis = crear_cuenta(base, "luis@example.test")
    return [vincular(base, c, d) for c, d in ((ana, "101"), (eva, "105"), (luis, "102"))]


def _version(url: str) -> int:
    return consultar(url, "SELECT version FROM clasificaciones WHERE identificador = :c", c=CLASE)[
        0
    ][0]


def _expedientes(url: str) -> list[tuple]:
    return [
        tuple(f)
        for f in consultar(
            url,
            "SELECT id, solicitud_id, cuenta_id, dorsal, nombre_oficial, tiempo, posicion,"
            " categoria, estado_deportivo, importada_en_origen, aprobado_por, aprobado_en"
            " FROM vinculos_resultado ORDER BY id",
        )
    ]


def _en_revision(url: str, causa: str, antes: list[tuple]) -> None:
    """Todas, en revisión, sin fila, con su copia intacta y una entrada del sistema (SC-005)."""
    assert estados(url) == [("en_revision", None, 2)] * len(antes)
    assert _expedientes(url) == antes
    assert consultar(
        url, "SELECT count(*) FROM vinculos_resultado WHERE en_revision_desde IS NULL"
    ) == [(0,)]
    filas = consultar(
        url,
        "SELECT actor_tipo, actor_id, entidad, datos FROM auditoria"
        " WHERE accion = 'vinculos.en_revision'",
    )
    assert [tuple(f) for f in filas] == [
        (
            "sistema",
            None,
            "clasificacion",
            {"clasificacion": CLASE, "causa": causa, "vinculos": len(antes)},
        )
    ]


@pytest.mark.parametrize("csv", [CSV_OTRA_PERSONA, CSV_IGUAL])
def test_sustituir_desde_el_panel(base, vinculadas, admin_importado, csv):
    """Ni el mismo dorsal ni el mismo nombre confirman nada solos (FR-037)."""
    antes = _expedientes(base)
    token = _previa(admin_importado, csv, MAPEO1, id=CLASE).json()["token"]
    r = _guardar(admin_importado, CLASE, token, _version(base))
    assert r.status_code == 200, r.text
    _en_revision(base, "sustituida", antes)


def test_sustituir_con_la_orden_del_operador(base, vinculadas):
    antes = _expedientes(base)
    codigo = cli.main(
        [
            "importar-clasificacion",
            "--carrera=trail-27k",
            "--edicion=2026",
            "--titulo=Ficticia",
            "--publicar",
            "--sustituir",
        ],
        database_url=base,
        entrada=io.StringIO(CSV_OTRA_PERSONA),
        salida=io.StringIO(),
    )
    assert codigo == 0
    _en_revision(base, "sustituida", antes)


def test_borrar_la_clasificacion(base, vinculadas, admin_importado):
    antes = _expedientes(base)
    r = escribir(
        admin_importado,
        "DELETE",
        f"/api/admin/clasificaciones/{CLASE}?version={_version(base)}",
    )
    assert r.status_code in (200, 204), r.text
    _en_revision(base, "borrada", antes)
    # Sin clasificación no hay fila que confirmar; al volver, se puede.
    ficha = admin_importado.get("/api/admin/area/vinculos/1").json()
    assert ficha["clasificacion"] is None and ficha["candidata"] is None
    clasificar(base)
    r = escribir(
        admin_importado,
        "POST",
        f"/api/admin/area/vinculos-resultado/{vinculadas[0]}/confirmar",
        json={"resultado_id": fila_de(base, "101"), "evidencia": True, "version": 2},
    )
    assert r.status_code == 200


def test_con_la_prueba_borrada_queda_el_expediente(base, vinculadas, admin_importado):
    """Conserva edición y nombre; ya solo se puede retirar o rechazar (R1)."""
    abierta = pedir(base, crear_cuenta(base, "otra@example.test"), "104")
    fila = fila_de(base, "101")
    borrado = f"/api/admin/clasificaciones/{CLASE}?version={_version(base)}"
    assert escribir(admin_importado, "DELETE", borrado).status_code == 200
    consultar(base, "DELETE FROM carreras WHERE slug = 'trail-27k'")

    ficha = admin_importado.get("/api/admin/area/vinculos/1").json()
    assert (ficha["anio"], ficha["prueba"]) == (2026, "Trail Peñasagra")
    assert ficha["clasificacion"] is None and ficha["candidata"] is None and ficha["otras"] == []
    assert admin_importado.get("/api/admin/area/vinculos").json()["total"] == 4
    with crear_cliente(base) as c:
        assert entrar_cuenta(c).status_code == 200
        [pausa] = c.get("/api/area/yo/pasaporte").json()["en_pausa"]
        assert (pausa["anio"], pausa["prueba"], pausa["dorsal"]) == (2026, "Trail Peñasagra", "101")

    vinculo = f"/api/admin/area/vinculos-resultado/{vinculadas[0]}"
    solicitud = f"/api/admin/area/vinculos/{abierta}"
    elegida = {"resultado_id": fila, "evidencia": True}
    for metodo, ruta, datos, estado in (
        ("POST", f"{vinculo}/confirmar", {**elegida, "version": 2}, 409),
        ("PATCH", solicitud, {"decision": "aprobar", **elegida, "version": 1}, 409),
        ("POST", f"{vinculo}/retirar", {"motivo": "Prueba retirada.", "version": 2}, 200),
        ("PATCH", solicitud, {"decision": "rechazar", "motivo": "No está.", "version": 1}, 200),
    ):
        r = escribir(admin_importado, metodo, ruta, json=datos)
        assert r.status_code == estado, (ruta, r.text)
    assert consultar(
        base, "SELECT id FROM solicitudes_vinculo WHERE estado = 'rechazada' ORDER BY id"
    ) == [(1,), (abierta,)]


@pytest.mark.parametrize("destino", [{"raceId": "speed-14k"}, {"year": "2024"}])
def test_cambiar_de_prueba_o_de_edicion(base, vinculadas, admin_importado, destino):
    prueba(base, 2024)
    antes = _expedientes(base)
    r = _guardar(admin_importado, CLASE, None, _version(base), **destino)
    assert r.status_code == 200, r.text
    _en_revision(base, "cambiada_de_prueba", antes)


def test_cambiar_el_titulo_o_la_publicacion_no_afecta(base, ana, admin_importado):
    vincular(base, ana, "101")
    antes = estados(base)
    with crear_cliente(base, ip="203.0.113.20") as c:
        entrar_cuenta(c)
        for publicada, visibles, en_pausa in ((True, 1, 0), (False, 0, 1), (True, 1, 0)):
            r = _guardar(
                admin_importado,
                CLASE,
                None,
                _version(base),
                title="Otro título",
                published=publicada,
            )
            assert r.status_code == 200, r.text
            assert estados(base) == antes
            mio = c.get("/api/area/yo/pasaporte").json()
            # Al volver a publicarla, vuelve a contar sin revisarla otra vez (FR-040).
            assert (len(mio["participaciones"]), len(mio["en_pausa"])) == (visibles, en_pausa)
            assert mio["resumen"]["pruebas"] == visibles
    assert consultar(
        base, "SELECT count(*) FROM auditoria WHERE accion = 'vinculos.en_revision'"
    ) == [(0,)]


def test_una_importacion_que_falla_no_toca_nada(base, vinculadas, admin_importado):
    antes = estados(base)
    repetidos = [
        ("9", "Una", 1, "01:00:00", "", "", ""),
        ("9", "Otra", 2, "01:00:00", "", "", ""),
    ]
    with pytest.raises(ClasificacionRechazada):
        clasificar(base, repetidos)
    # Con una versión anterior tampoco.
    token = _previa(admin_importado, CSV_IGUAL, MAPEO1, id=CLASE).json()["token"]
    assert _guardar(admin_importado, CLASE, token, 99).status_code == 409
    r = escribir(admin_importado, "DELETE", f"/api/admin/clasificaciones/{CLASE}?version=99")
    assert r.status_code == 409
    assert estados(base) == antes


def test_otra_clasificacion_no_se_ve_afectada(base, vinculadas):
    antes = estados(base)
    clasificar(base, slug="speed-14k")
    clasificar(base, slug="speed-14k")
    assert estados(base) == antes


def test_un_dorsal_reutilizado_nunca_se_revincula_solo(base, ana):
    """El caso de la ficha: el 101 pasa a ser de otra persona (SC-005, FR-037)."""
    vincular(base, ana, "101")
    clasificar(base, [("101", "Otra Persona Ficticia", 1, "02:20:00", "Senior", "F", "")])
    with crear_cliente(base, ip="203.0.113.20") as c:
        entrar_cuenta(c)
        mio = c.get("/api/area/yo/pasaporte")
        assert "Otra Persona" not in mio.text and "02:20:00" not in mio.text
        assert mio.json()["participaciones"] == [] and mio.json()["resumen"]["pruebas"] == 0
        assert c.get("/api/area/yo/participaciones/1/diploma").status_code == 409
        [solicitud] = c.get("/api/area/yo/vinculos").json()["solicitudes"]
        assert solicitud["estado"] == "aprobada" and solicitud["en_revision"] is True


def test_dos_correcciones_seguidas(base, ana):
    vincular(base, ana, "101")
    clasificar(base)
    [(desde,)] = consultar(base, "SELECT en_revision_desde FROM vinculos_resultado")
    clasificar(base)
    # La segunda no la cambia: sigue esperando desde la primera.
    assert estados(base) == [("en_revision", None, 2)]
    assert consultar(base, "SELECT en_revision_desde FROM vinculos_resultado") == [(desde,)]


def test_con_el_area_apagada_tambien(base, vinculadas):
    antes = _expedientes(base)
    with crear_cliente(base, area_activa="no") as c:
        assert entrar(c).status_code == 200
        token = _previa(c, CSV_OTRA_PERSONA, MAPEO1, id=CLASE).json()["token"]
        assert _guardar(c, CLASE, token, _version(base)).status_code == 200
    _en_revision(base, "sustituida", antes)


def test_el_aviso_de_clasificaciones_cuadra(base, vinculadas, admin_importado):
    ruta = "/api/admin/area/vinculos-resultado"
    assert admin_importado.get(ruta).json() == {"en_revision": 0, "vigentes": {CLASE: 3}}
    clasificar(base)
    assert admin_importado.get(ruta).json() == {"en_revision": 3, "vigentes": {}}
    listado = admin_importado.get("/api/admin/area/vinculos?situacion=en_revision").json()
    assert listado["total"] == 3


def test_la_baja_de_la_cuenta_borra_su_pasaporte(base, ana):
    from app.models import Cuenta

    vinculo = vincular(base, ana, "101")
    otra = clasificar(base, slug="speed-14k")
    pedir(base, ana, "101", otra, "Texto privado")
    eva = crear_cuenta(base, "eva@example.test")
    suyo = vincular(base, eva, "105")
    resultados = consultar(base, "SELECT * FROM resultados ORDER BY id")
    en_sesion(base, lambda db: cuentas.dar_de_baja(db, db.get_one(Cuenta, ana), PASSWORD_CUENTA))
    assert consultar(base, "SELECT id FROM vinculos_resultado") == [(suyo,)]
    assert consultar(base, "SELECT count(*) FROM solicitudes_vinculo") == [(1,)]
    assert consultar(base, "SELECT * FROM resultados ORDER BY id") == resultados
    # La fila queda libre para quien la contraste.
    assert vincular(base, crear_cuenta(base, "nueva@example.test"), "101") != vinculo
