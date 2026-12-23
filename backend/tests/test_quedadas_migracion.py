"""Feature 020 · Migración 0018: subida y bajada sobre una base poblada y restricciones (T006)."""

import pytest
from sqlalchemy.exc import IntegrityError

from tests.conftest import aplicar_migraciones, consultar, crear_admin, crear_cuenta, importar_datos
from tests.salidas import con_plaza, designar, organizador, quedada
from tests.test_pagos_migracion import _bajar, _cuenta, _socio_con_anualidad, _tablas

NUEVAS = {
    "archivos_privados",
    "designaciones_organizador",
    "quedadas",
    "inscripciones_quedada",
}
ANTERIORES = ("archivos", "carreras_edicion", "cuentas", "socios", "ajustes_area", "correos")
CLAVE = "privado/" + "a" * 32 + ".gpx"


def test_sube_y_baja_sobre_base_poblada_sin_tocar_los_datos(base_temporal):
    url = base_temporal
    aplicar_migraciones(url, "0017_pasaporte")
    importar_datos(url)
    _socio_con_anualidad(url, _cuenta(url, "ana@example.test"))
    antes = {t: consultar(url, f"SELECT * FROM {t} ORDER BY 1") for t in ANTERIORES}
    existentes = _tablas(url)

    aplicar_migraciones(url, "0018_quedadas")
    assert _tablas(url) - existentes == NUEVAS
    for tabla in NUEVAS:  # nada sembrado (FR-051)
        assert consultar(url, f"SELECT count(*) FROM {tabla}") == [(0,)]

    # Las quedadas se crean con el servicio de hoy, que necesita las columnas posteriores.
    aplicar_migraciones(url)
    crear_admin(url)
    olga = organizador(url)
    con_plaza(url, quedada(url, olga), olga)
    _bajar(url, "0017_pasaporte")
    assert _tablas(url) == existentes
    consultar(url, "DELETE FROM cuentas WHERE id = :o", o=olga)
    for tabla, filas in antes.items():
        assert consultar(url, f"SELECT * FROM {tabla} ORDER BY 1") == filas, tabla
    aplicar_migraciones(url)
    assert NUEVAS <= _tablas(url)


@pytest.fixture
def base(base_con_admin):
    olga = organizador(base_con_admin)
    con_plaza(base_con_admin, quedada(base_con_admin, olga), olga)
    return base_con_admin


@pytest.mark.parametrize(
    ("cambio", "restriccion"),
    [
        ("titulo = ''", "titulo_no_vacio"),
        ("responsable = ''", "responsable_no_vacio"),
        ("punto_encuentro = ''", "punto_encuentro_no_vacio"),
        ("recorrido = ''", "recorrido_no_vacio"),
        ("ritmo = ''", "ritmo_no_vacio"),
        ("limite_inscripcion = inicio + interval '1 second'", "limite_antes_de_salir"),
        ("distancia_km = 0", "distancia_valida"),
        ("distancia_km = 300.01", "distancia_valida"),
        ("desnivel_m = -1", "desnivel_valido"),
        ("desnivel_m = 20001", "desnivel_valido"),
        ("dificultad = 'extrema'", "dificultad_valida"),
        ("aforo = 0", "aforo_valido"),
        ("aforo = 501", "aforo_valido"),
        ("audiencia = 'todos'", "audiencia_valida"),
        ("estado = 'borrador'", "estado_valido"),
        ("estado = 'cancelada'", "cancelada_con_motivo_y_fecha"),
        ("estado = 'cancelada', cancelada_en = now()", "cancelada_con_motivo_y_fecha"),
        ("motivo_cancelacion = 'Lluvia'", "cancelada_con_motivo_y_fecha"),
    ],
)
def test_restricciones_de_la_quedada(base, cambio, restriccion):
    with pytest.raises(IntegrityError, match=f"ck_quedadas_{restriccion}"):
        consultar(base, f"UPDATE quedadas SET {cambio}")


@pytest.mark.parametrize(
    ("cambio", "restriccion"),
    [
        ("estado = 'en_espera'", "estado_valido"),
        ("estado = 'cancelada'", "cancelada_con_fecha"),
        ("cancelada_en = now()", "cancelada_con_fecha"),
    ],
)
def test_restricciones_de_la_inscripcion(base, cambio, restriccion):
    with pytest.raises(IntegrityError, match=f"ck_inscripciones_quedada_{restriccion}"):
        consultar(base, f"UPDATE inscripciones_quedada SET {cambio}")


def test_una_inscripcion_por_persona_y_quedada(base):
    with pytest.raises(IntegrityError, match="uq_inscripciones_quedada_persona"):
        consultar(
            base,
            "INSERT INTO inscripciones_quedada (quedada_id, cuenta_id) "
            "SELECT quedada_id, cuenta_id FROM inscripciones_quedada",
        )


def test_una_designacion_vigente_por_cuenta(base):
    [(olga,)] = consultar(base, "SELECT cuenta_id FROM designaciones_organizador")
    with pytest.raises(IntegrityError, match="uq_designaciones_organizador_vigente"):
        designar(base, olga)
    for cambio in ("revocada_en = now()", "motivo = 'Fin'"):
        with pytest.raises(IntegrityError, match="revocada_con_motivo_y_fecha"):
            consultar(base, f"UPDATE designaciones_organizador SET {cambio}")
    consultar(base, "UPDATE designaciones_organizador SET revocada_en = now(), motivo = 'Fin'")
    designar(base, olga)


ALTA = (
    "INSERT INTO archivos_privados (clave, tipo, tamano, sha256, recurso_tipo, subido_por_cuenta, "
    "subido_por_admin) VALUES (:clave, :tipo, :tamano, '', :recurso, :cuenta, :admin)"
)
VALIDO = {
    "clave": CLAVE,
    "tipo": "application/gpx+xml",
    "tamano": 1,
    "recurso": "quedada",
    "cuenta": None,
    "admin": None,
}


@pytest.mark.parametrize(
    ("cambio", "restriccion"),
    [
        ({"clave": "a" * 32 + ".gpx"}, "clave_formato"),
        ({"clave": "privado/../" + "a" * 32 + ".gpx"}, "clave_formato"),
        ({"tipo": "text/html"}, "tipo_admitido"),
        ({"tamano": 0}, "tamano_positivo"),
        ({"recurso": "noticia"}, "recurso_valido"),
    ],
)
def test_restricciones_del_archivo(base, cambio, restriccion):
    with pytest.raises(IntegrityError, match=f"ck_archivos_privados_{restriccion}"):
        consultar(base, ALTA, **{**VALIDO, **cambio})


def test_el_archivo_tiene_un_solo_autor_y_una_sola_quedada(base):
    cuenta = crear_cuenta(base, "eva@example.test")
    [(admin,)] = consultar(base, "SELECT id FROM administradores")
    with pytest.raises(IntegrityError, match="un_solo_autor"):
        consultar(base, ALTA, **{**VALIDO, "cuenta": cuenta, "admin": admin})
    consultar(base, ALTA, **VALIDO)
    with pytest.raises(IntegrityError, match="uq_archivos_privados_clave"):
        consultar(base, ALTA, **VALIDO)
    quedada(base)
    with pytest.raises(IntegrityError, match="uq_quedadas_gpx_id"):
        consultar(base, "UPDATE quedadas SET gpx_id = (SELECT id FROM archivos_privados)")
