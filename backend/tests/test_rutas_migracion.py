"""Feature 021 · Migración 0019: subida y bajada sobre una base poblada y restricciones (T006)."""

import pytest
from sqlalchemy.exc import IntegrityError

from tests.conftest import aplicar_migraciones, consultar, crear_admin, crear_cuenta, importar_datos
from tests.test_pagos_migracion import _bajar, _cuenta, _socio_con_anualidad, _tablas

ANTERIORES = ("archivos", "carreras_edicion", "cuentas", "socios", "correos")
QUEDADA = (
    "INSERT INTO quedadas (responsable, titulo, inicio, punto_encuentro, recorrido, distancia_km,"
    " desnivel_m, dificultad, ritmo, gpx_id) VALUES ('Olga', 'Vuelta ficticia', now(), 'Plaza',"
    " 'Ida y vuelta', 10, 300, 'baja', 'Suave', :gpx) RETURNING id"
)
ARCHIVO = (
    "INSERT INTO archivos_privados (clave, tipo, tamano, sha256, recurso_tipo, recurso_id)"
    " VALUES ('privado/' || repeat(:letra, 32) || '.gpx', 'application/gpx+xml', 1, '', :tipo, 1)"
    " RETURNING id"
)
RUTA = (
    "INSERT INTO rutas (titulo, descripcion, punto_salida, distancia_km, desnivel_m, dificultad)"
    " VALUES ('Ruta ficticia', 'Ida y vuelta', 'Plaza', 10, 300, 'baja') RETURNING id"
)


def _filas(url: str, tabla: str) -> list:
    return consultar(url, f"SELECT * FROM {tabla} ORDER BY 1")  # noqa: S608


def test_sube_y_baja_sobre_base_poblada_sin_tocar_los_datos(base_temporal):
    url = base_temporal
    aplicar_migraciones(url, "0018_quedadas")
    importar_datos(url)
    _socio_con_anualidad(url, _cuenta(url, "ana@example.test"))
    [(gpx,)] = consultar(url, ARCHIVO, letra="a", tipo="quedada")
    [(salida,)] = consultar(url, QUEDADA, gpx=gpx)
    tablas = (*ANTERIORES, "quedadas", "archivos_privados")
    antes = {t: _filas(url, t) for t in tablas}
    existentes = _tablas(url)

    aplicar_migraciones(url, "0019_rutas")
    assert _tablas(url) - existentes == {"rutas"}
    assert _filas(url, "rutas") == []  # nada sembrado (FR-033)
    assert consultar(url, "SELECT ruta_id FROM quedadas") == [(None,)]
    assert consultar(url, "SELECT analisis FROM archivos_privados") == [(None,)]

    [(ruta,)] = consultar(url, RUTA)
    [(track,)] = consultar(url, ARCHIVO, letra="b", tipo="ruta")
    consultar(url, "UPDATE rutas SET gpx_id = :g", g=track)
    consultar(url, "UPDATE quedadas SET ruta_id = :r", r=ruta)
    _bajar(url, "0018_quedadas")
    assert _tablas(url) == existentes
    # El track de la ruta queda suelto: lo borra `limpiar-privados`, con su objeto.
    sueltos = consultar(url, "SELECT id FROM archivos_privados WHERE recurso_id IS NULL")
    assert sueltos == [(track,)]
    consultar(url, "DELETE FROM archivos_privados WHERE id = :g", g=track)
    for tabla, filas in antes.items():
        assert _filas(url, tabla) == filas, tabla
    assert consultar(url, "SELECT id, gpx_id FROM quedadas") == [(salida, gpx)]
    aplicar_migraciones(url)
    assert "rutas" in _tablas(url)


@pytest.fixture
def base(base_migrada):
    consultar(base_migrada, RUTA)
    return base_migrada


@pytest.mark.parametrize(
    ("cambio", "restriccion"),
    [
        ("titulo = ''", "titulo_no_vacio"),
        ("descripcion = ''", "descripcion_no_vacia"),
        ("punto_salida = ''", "punto_salida_no_vacio"),
        ("distancia_km = 0", "distancia_valida"),
        ("distancia_km = 300.01", "distancia_valida"),
        ("desnivel_m = -1", "desnivel_valido"),
        ("desnivel_m = 20001", "desnivel_valido"),
        ("dificultad = 'extrema'", "dificultad_valida"),
        ("estado = 'borrador'", "estado_valido"),
        ("wikiloc_url = 'http://wikiloc.com/x'", "wikiloc_valido"),
        ("wikiloc_url = 'https://wikiloc.com.otro.example/x'", "wikiloc_valido"),
        ("wikiloc_url = 'https://nowikiloc.com/x'", "wikiloc_valido"),
        ("wikiloc_url = 'https://wikiloc.com@otro.example'", "wikiloc_valido"),
        ("wikiloc_url = ''", "wikiloc_valido"),
    ],
)
def test_restricciones_de_la_ruta(base, cambio, restriccion):
    with pytest.raises(IntegrityError, match=f"ck_rutas_{restriccion}"):
        consultar(base, f"UPDATE rutas SET {cambio}")


@pytest.mark.parametrize(
    "direccion",
    ["https://wikiloc.com", "https://es.wikiloc.com/rutas/x-1", "https://wikiloc.com?a"],
)
def test_direcciones_de_wikiloc_admitidas(base, direccion):
    consultar(base, "UPDATE rutas SET wikiloc_url = :d", d=direccion)


def test_un_solo_autor_y_un_track_por_ruta(base):
    crear_admin(base)
    cuenta = crear_cuenta(base, "eva@example.test")
    consultar(base, "UPDATE rutas SET autor_cuenta_id = :c", c=cuenta)
    with pytest.raises(IntegrityError, match="ck_rutas_un_solo_autor"):
        consultar(base, "UPDATE rutas SET autor_admin_id = (SELECT id FROM administradores)")
    [(track,)] = consultar(base, ARCHIVO, letra="c", tipo="ruta")
    consultar(base, RUTA)
    with pytest.raises(IntegrityError, match="uq_rutas_gpx_id"):
        consultar(base, "UPDATE rutas SET gpx_id = :g", g=track)


def test_borrar_la_ruta_deja_la_quedada_sin_enlace(base):
    """SET NULL: la quedada sigue entera."""
    [(salida,)] = consultar(base, QUEDADA, gpx=None)
    consultar(base, "UPDATE quedadas SET ruta_id = (SELECT id FROM rutas)")
    consultar(base, "DELETE FROM rutas")
    assert consultar(base, "SELECT id, ruta_id, distancia_km FROM quedadas") == [(salida, None, 10)]
