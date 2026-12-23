"""Feature 023 · Migración 0021: subida y bajada sobre una base poblada y restricciones (T006)."""

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError

from app.models import Base
from tests.conftest import aplicar_migraciones, consultar, importar_datos
from tests.test_pagos_migracion import _bajar, _cuenta, _socio_con_anualidad, _tablas

ANTERIORES = ("archivos", "noticias", "cuentas", "socios", "rutas", "archivos_privados")
ARCHIVO = (
    "INSERT INTO archivos_privados (clave, tipo, tamano, sha256, recurso_tipo, recurso_id)"
    " VALUES ('privado/' || repeat(:letra, 32) || '.pdf', 'application/pdf', 1, '', :tipo, 1)"
    " RETURNING id"
)
PUBLICACION = (
    "INSERT INTO publicaciones (tipo, titulo, fecha) VALUES (:tipo, 'Ficticia', '2026-01-02')"
    " RETURNING id"
)
PARTIDA = (
    "INSERT INTO partidas_ejercicio (publicacion_id, concepto, importe_centimos, orden)"
    " VALUES (:p, :concepto, :importe, :orden)"
)


def _filas(url: str, tabla: str) -> list:
    return consultar(url, f"SELECT * FROM {tabla} ORDER BY 1")  # noqa: S608


def test_sube_y_baja_sobre_base_poblada_sin_tocar_los_datos(base_temporal):
    url = base_temporal
    aplicar_migraciones(url, "0020_articulos")
    importar_datos(url)
    _socio_con_anualidad(url, _cuenta(url, "ana@example.test"))
    consultar(url, ARCHIVO, letra="a", tipo="ruta")
    antes = {t: _filas(url, t) for t in ANTERIORES}
    existentes = _tablas(url)

    aplicar_migraciones(url, "0021_asociacion")
    assert _tablas(url) - existentes == {"publicaciones", "partidas_ejercicio"}
    assert _filas(url, "publicaciones") == _filas(url, "partidas_ejercicio") == []  # FR-036
    for tabla, filas in antes.items():
        assert _filas(url, tabla) == filas, tabla

    [(p,)] = consultar(url, PUBLICACION, tipo="resumen_economico")
    consultar(url, PARTIDA, p=p, concepto="Concepto ficticio", importe=1, orden=0)
    [(pdf,)] = consultar(url, ARCHIVO, letra="b", tipo="publicacion")
    consultar(url, "UPDATE publicaciones SET adjunto_id = :a", a=pdf)
    _bajar(url, "0020_articulos")
    assert _tablas(url) == existentes
    # El acta queda suelta: la borra `limpiar-privados`, con su objeto.
    sueltos = consultar(url, "SELECT id FROM archivos_privados WHERE recurso_id IS NULL")
    assert sueltos == [(pdf,)]
    consultar(url, "DELETE FROM archivos_privados WHERE id = :a", a=pdf)
    for tabla, filas in antes.items():
        assert _filas(url, tabla) == filas, tabla
    aplicar_migraciones(url)
    assert "publicaciones" in _tablas(url)


def test_los_modelos_y_la_migracion_dicen_lo_mismo(base_migrada):
    motor = create_engine(base_migrada)
    with motor.connect() as conexion:
        contexto = MigrationContext.configure(conexion)
        diferencias = compare_metadata(contexto, Base.metadata)
    motor.dispose()
    mias = [d for d in diferencias if "publicacion" in str(d) or "partida" in str(d)]
    assert mias == []


@pytest.fixture
def base(base_migrada):
    for tipo in ("boletin", "documento", "resumen_economico"):
        consultar(base_migrada, PUBLICACION, tipo=tipo)
    return base_migrada


def test_nace_en_borrador_y_para_socios(base):
    assert consultar(
        base, "SELECT DISTINCT estado, audiencia, version, extracto, cuerpo FROM publicaciones"
    ) == [("borrador", "socios", 1, "", "")]


@pytest.mark.parametrize(
    ("tipo", "cambio", "restriccion"),
    [
        ("boletin", "tipo = 'noticia'", "tipo_valido"),
        ("documento", "categoria = 'factura'", "categoria_valida"),
        ("boletin", "categoria = 'acta'", "categoria_valida"),
        ("documento", "ejercicio = 1999", "ejercicio_valido"),
        ("documento", "ejercicio = 2101", "ejercicio_valido"),
        ("documento", "titulo = ''", "titulo_no_vacio"),
        ("documento", "cuerpo = repeat('a', 50001)", "cuerpo_maximo"),
        ("documento", "audiencia = 'todos'", "audiencia_valida"),
        ("documento", "estado = 'programada', publicada_en = now()", "estado_valido"),
        ("documento", "publicada_en = now()", "publicada_con_fecha"),
        ("documento", "estado = 'publicada', categoria = 'acta'", "publicada_con_fecha"),
        ("documento", "retirada_en = now(), motivo_retirada = 'x'", "retirada_con_motivo"),
        ("documento", "estado = 'retirada', publicada_en = now()", "retirada_con_motivo"),
        (
            "documento",
            "estado = 'retirada', publicada_en = now(), retirada_en = now()",
            "retirada_con_motivo",
        ),
        ("documento", "estado = 'publicada', publicada_en = now()", "completa"),
        ("boletin", "estado = 'publicada', publicada_en = now(), cuerpo = 'x'", "completa"),
        ("boletin", "estado = 'publicada', publicada_en = now(), ejercicio = 2026", "completa"),
        ("resumen_economico", "estado = 'publicada', publicada_en = now()", "completa"),
    ],
)
def test_restricciones_de_la_publicacion(base, tipo, cambio, restriccion):
    with pytest.raises(IntegrityError, match=f"ck_publicaciones_{restriccion}"):
        consultar(base, f"UPDATE publicaciones SET {cambio} WHERE tipo = :t", t=tipo)


def test_la_foto_solo_en_el_boletin_y_cada_archivo_en_una(base):
    [(archivo,)] = consultar(base, ARCHIVO, letra="c", tipo="publicacion")
    consultar(base, "UPDATE publicaciones SET foto_id = :a WHERE tipo = 'boletin'", a=archivo)
    with pytest.raises(IntegrityError, match="ck_publicaciones_foto_en_boletin"):
        consultar(base, "UPDATE publicaciones SET foto_id = :a WHERE tipo = 'documento'", a=archivo)
    with pytest.raises(IntegrityError, match="uq_publicaciones_adjunto_id"):
        consultar(base, "UPDATE publicaciones SET adjunto_id = :a", a=archivo)
    consultar(base, "DELETE FROM archivos_privados WHERE id = :a", a=archivo)
    assert consultar(base, "SELECT foto_id FROM publicaciones WHERE tipo = 'boletin'") == [(None,)]


PUBLICAR = (
    "UPDATE publicaciones SET estado = 'publicada', publicada_en = now(), ejercicio = 2026"
    " WHERE id = :p"
)


def test_un_solo_resumen_publicado_por_ejercicio(base):
    [(uno,)] = consultar(base, "SELECT id FROM publicaciones WHERE tipo = 'resumen_economico'")
    [(otro,)] = consultar(base, PUBLICACION, tipo="resumen_economico")
    consultar(base, PUBLICAR, p=uno)
    consultar(base, "UPDATE publicaciones SET ejercicio = 2026 WHERE id = :p", p=otro)  # borrador
    with pytest.raises(IntegrityError, match="uq_publicaciones_resumen_publicado"):
        consultar(base, PUBLICAR, p=otro)
    consultar(
        base,
        "UPDATE publicaciones SET estado = 'retirada', retirada_en = now(), motivo_retirada = 'x'"
        " WHERE id = :p",
        p=uno,
    )
    consultar(base, PUBLICAR, p=otro)


def test_partidas(base):
    [(p,)] = consultar(base, "SELECT id FROM publicaciones WHERE tipo = 'resumen_economico'")
    consultar(base, PARTIDA, p=p, concepto="Uno", importe=1_000_000_000, orden=0)
    for concepto, importe, orden, restriccion in (
        ("", 0, 1, "ck_partidas_ejercicio_concepto_no_vacio"),
        ("Dos", -1, 1, "ck_partidas_ejercicio_importe_valido"),
        ("Dos", 1_000_000_001, 1, "ck_partidas_ejercicio_importe_valido"),
        ("Dos", 0, -1, "ck_partidas_ejercicio_orden_no_negativo"),
        ("Dos", 0, 0, "uq_partidas_ejercicio_orden"),
    ):
        with pytest.raises(IntegrityError, match=restriccion):
            consultar(base, PARTIDA, p=p, concepto=concepto, importe=importe, orden=orden)
    consultar(base, "DELETE FROM publicaciones WHERE id = :p", p=p)
    assert consultar(base, "SELECT count(*) FROM partidas_ejercicio") == [(0,)]
