"""Feature 019 · Migración 0017: subida y bajada sobre una base poblada y restricciones (T006)."""

import pytest
from sqlalchemy.exc import IntegrityError

from tests.conftest import aplicar_migraciones, consultar, crear_admin, crear_cuenta, importar_datos
from tests.corredores import CLASE, clasificar, en_sesion, fila_de, pedir, vincular
from tests.test_pagos_migracion import _bajar, _cuenta, _socio_con_anualidad, _tablas

NUEVAS = {"solicitudes_vinculo", "aclaraciones_vinculo", "vinculos_resultado"}
ANTERIORES = ("clasificaciones", "resultados", "carreras_edicion", "cuentas", "socios", "ventajas")
AJUSTES = "SELECT id, dias_aviso, aviso_caducidad, horas_alerta, version FROM ajustes_area"


def test_sube_y_baja_sobre_base_poblada_sin_tocar_los_datos(base_temporal):
    url = base_temporal
    aplicar_migraciones(url, "0016_ventajas")
    importar_datos(url)
    consultar(
        url,
        "INSERT INTO clasificaciones (identificador, carrera_edicion_id, titulo, archivo_origen,"
        " importada_en, participantes) SELECT 'ficticia', id, 'Ficticia', 'f.csv', now(), 1"
        " FROM carreras_edicion LIMIT 1",
    )
    consultar(
        url,
        "INSERT INTO resultados (clasificacion_id, orden, posicion, dorsal, nombre, tiempo,"
        " busqueda) SELECT id, 0, 1, '1', 'Ficticio', '01:00:00', '' FROM clasificaciones",
    )
    _socio_con_anualidad(url, _cuenta(url, "ana@example.test"))
    antes = {t: consultar(url, f"SELECT * FROM {t} ORDER BY 1") for t in ANTERIORES}
    ajustes, existentes = consultar(url, AJUSTES), _tablas(url)

    aplicar_migraciones(url, "0017_pasaporte")
    assert _tablas(url) - existentes == NUEVAS
    for tabla, filas in antes.items():
        assert consultar(url, f"SELECT * FROM {tabla} ORDER BY 1") == filas, tabla
    assert consultar(url, AJUSTES) == ajustes
    # Nada sembrado y el Pasaporte, cerrado (FR-001, FR-048).
    for tabla in NUEVAS:
        assert consultar(url, f"SELECT count(*) FROM {tabla}") == [(0,)]
    assert consultar(url, "SELECT pasaporte_acceso FROM ajustes_area") == [("cerrado",)]

    crear_admin(url)
    consultar(url, "UPDATE clasificaciones SET publicada = true")
    vincular(url, _cuenta(url, "eva@example.test"), "1", "ficticia")
    _bajar(url, "0016_ventajas")
    assert _tablas(url) == existentes
    assert consultar(url, AJUSTES) == ajustes
    assert consultar(url, "SELECT count(*) FROM resultados") == [(1,)]
    aplicar_migraciones(url)
    assert NUEVAS <= _tablas(url)


@pytest.fixture
def expediente(base_importada):
    """Una cuenta con una vinculación vigente y otra con una solicitud pendiente."""
    clasificar(base_importada)
    ana = crear_cuenta(base_importada)
    eva = crear_cuenta(base_importada, "eva@example.test")
    vincular(base_importada, ana, "101")
    pedir(base_importada, eva, "105")
    return base_importada


@pytest.mark.parametrize(
    ("cambio", "restriccion"),
    [
        ("estado = 'archivada'", "estado_valido"),
        ("dorsal = ''", "dorsal_no_vacio"),
        ("prueba = ''", "prueba_no_vacia"),
        ("estado = 'aprobada'", "resuelta_con_fecha"),
        ("resuelta_en = now()", "resuelta_con_fecha"),
        ("estado = 'rechazada', resuelta_en = now()", "rechazo_con_motivo"),
        (
            "estado = 'rechazada', resuelta_en = now(), motivo_resolucion = ''",
            "rechazo_con_motivo",
        ),
    ],
)
def test_restricciones_de_la_solicitud(expediente, cambio, restriccion):
    with pytest.raises(IntegrityError, match=f"ck_solicitudes_vinculo_{restriccion}"):
        consultar(expediente, f"UPDATE solicitudes_vinculo SET {cambio} WHERE estado = 'pendiente'")


@pytest.mark.parametrize(
    ("valores", "restriccion"),
    [
        ("'', NULL, NULL", "pregunta_no_vacia"),
        ("'¿?', 'Sí', NULL", "respuesta_completa"),
        ("'¿?', NULL, now()", "respuesta_completa"),
        ("'¿?', '', now()", "respuesta_completa"),
    ],
)
def test_restricciones_de_la_aclaracion(expediente, valores, restriccion):
    with pytest.raises(IntegrityError, match=f"ck_aclaraciones_vinculo_{restriccion}"):
        consultar(
            expediente,
            "INSERT INTO aclaraciones_vinculo (solicitud_id, pregunta, respuesta, respondida_en) "
            f"SELECT max(id), {valores} FROM solicitudes_vinculo",
        )


def test_una_sola_aclaracion_sin_responder(expediente):
    alta = (
        "INSERT INTO aclaraciones_vinculo (solicitud_id, pregunta) "
        "SELECT max(id), '¿?' FROM solicitudes_vinculo"
    )
    consultar(expediente, alta)
    with pytest.raises(IntegrityError, match="uq_aclaraciones_vinculo_sin_responder"):
        consultar(expediente, alta)


@pytest.mark.parametrize(
    ("cambio", "restriccion"),
    [
        ("estado = 'dudoso', resultado_id = NULL", "estado_valido"),
        ("estado = 'dudoso'", "en_revision_sin_fila"),
        ("estado = 'en_revision', en_revision_desde = now()", "en_revision_sin_fila"),
        ("estado = 'en_revision', resultado_id = NULL", "en_revision_con_fecha"),
        ("en_revision_desde = now()", "en_revision_con_fecha"),
    ],
)
def test_restricciones_de_la_vinculacion(expediente, cambio, restriccion):
    with pytest.raises(IntegrityError, match=f"ck_vinculos_resultado_{restriccion}"):
        consultar(expediente, f"UPDATE vinculos_resultado SET {cambio}")


def _otra_vinculacion(url: str, dorsal: str, cuenta: str) -> None:
    """Por SQL, saltándose el servicio: las garantías son de la base (R3)."""
    consultar(
        url,
        "INSERT INTO vinculos_resultado (cuenta_id, carrera_edicion_id, resultado_id,"
        " solicitud_id, dorsal, nombre_oficial, importada_en_origen, aprobado_en)"
        " SELECT c.id, s.carrera_edicion_id, :r, s.id, s.dorsal, 'x', now(), now()"
        " FROM solicitudes_vinculo s, cuentas c WHERE s.estado = 'pendiente' AND c.correo = :c",
        r=fila_de(url, dorsal),
        c=cuenta,
    )


def test_una_fila_es_de_una_cuenta(expediente):
    with pytest.raises(IntegrityError, match="uq_vinculos_resultado_fila"):
        _otra_vinculacion(expediente, "101", "eva@example.test")


def test_una_vinculacion_por_cuenta_y_prueba(expediente):
    with pytest.raises(IntegrityError, match="uq_vinculos_resultado_cuenta_prueba"):
        _otra_vinculacion(expediente, "105", "ana@example.test")


def test_una_solicitud_abierta_por_cuenta_y_prueba(expediente):
    with pytest.raises(IntegrityError, match="uq_solicitudes_vinculo_abierta"):
        consultar(
            expediente,
            "INSERT INTO solicitudes_vinculo (cuenta_id, carrera_edicion_id, edicion_anio, prueba,"
            " dorsal) SELECT cuenta_id, carrera_edicion_id, 2026, 'x', '9'"
            " FROM solicitudes_vinculo WHERE estado = 'pendiente'",
        )


def test_borrar_la_prueba_conserva_el_expediente(expediente):
    """Con la clasificación borrada se puede borrar la prueba: queda la copia (R1)."""
    from app.services import clasificaciones

    [(version,)] = consultar(expediente, "SELECT version FROM clasificaciones")
    en_sesion(expediente, lambda db: clasificaciones.borrar(db, CLASE, version))
    consultar(expediente, "DELETE FROM carreras WHERE slug = 'trail-27k'")
    assert consultar(
        expediente,
        "SELECT carrera_edicion_id, edicion_anio, prueba, dorsal FROM solicitudes_vinculo"
        " ORDER BY id",
    ) == [(None, 2026, "Trail Peñasagra", "101"), (None, 2026, "Trail Peñasagra", "105")]
    assert consultar(
        expediente, "SELECT estado, carrera_edicion_id, dorsal FROM vinculos_resultado"
    ) == [("en_revision", None, "101")]


def test_el_acceso_solo_admite_sus_tres_valores(base_migrada):
    with pytest.raises(IntegrityError, match="ck_ajustes_area_pasaporte_acceso_valido"):
        consultar(base_migrada, "UPDATE ajustes_area SET pasaporte_acceso = 'todos'")
