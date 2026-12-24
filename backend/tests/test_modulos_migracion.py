"""Feature 025 · Migración 0023: módulos al instalar y al actualizar, y restricciones (T006)."""

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError

from app.models import Base
from app.models.avisos import ESTADOS_MODULO
from tests.conftest import aplicar_migraciones, consultar, importar_datos
from tests.test_pagos_migracion import _bajar, _cuenta, _socio_con_anualidad, _tablas

ANTERIOR = "0022_envios"
AL_INSTALAR = {
    "registro_estado": "abierto",
    "cuota_estado": "abierto",
    "ventajas_estado": "abierto",
    "entrenamientos_estado": "cerrado",
    "articulos_estado": "cerrado",
    "asociacion_estado": "cerrado",
    "pasaporte_en_pausa": False,
}
# Lo mínimo para que exista una fila de cada tabla, siempre sin publicar cuando se puede.
CONTENIDO = {
    "quedadas": (
        "INSERT INTO quedadas (titulo, inicio, punto_encuentro, responsable, recorrido,"
        " distancia_km, desnivel_m, dificultad, ritmo)"
        " VALUES ('Ficticia', now(), 'x', 'x', 'x', 5, 100, 'baja', 'x')",
        "entrenamientos_estado",
    ),
    "rutas": (
        "INSERT INTO rutas (titulo, descripcion, punto_salida, distancia_km, desnivel_m,"
        " dificultad) VALUES ('Ficticia', 'x', 'x', 5, 100, 'baja')",
        "entrenamientos_estado",
    ),
    "campanas": ("INSERT INTO campanas (titulo) VALUES ('Ficticia')", "articulos_estado"),
    "publicaciones": (
        "INSERT INTO publicaciones (tipo, titulo, fecha)"
        " VALUES ('boletin', 'Ficticia', '2026-01-02')",
        "asociacion_estado",
    ),
}


def _modulos(url: str) -> dict:
    [fila] = consultar(url, f"SELECT {', '.join(AL_INSTALAR)} FROM ajustes_area")  # noqa: S608
    return dict(fila._mapping)


def test_al_instalar_solo_lo_necesario_para_la_cuota(base_temporal):
    aplicar_migraciones(base_temporal)
    assert _modulos(base_temporal) == AL_INSTALAR
    assert consultar(base_temporal, "SELECT pasaporte_acceso FROM ajustes_area") == [("cerrado",)]


@pytest.mark.parametrize("tabla", CONTENIDO)
def test_al_actualizar_lo_que_ya_se_usa_sigue_abierto(base_temporal, tabla):
    """También si todavía es un borrador, y sin abrir nada más (FR-019)."""
    sql, columna = CONTENIDO[tabla]
    aplicar_migraciones(base_temporal, ANTERIOR)
    consultar(base_temporal, sql)
    consultar(base_temporal, "UPDATE ajustes_area SET pasaporte_acceso = 'socios'")
    aplicar_migraciones(base_temporal, "0023_modulos")
    assert _modulos(base_temporal) == {**AL_INSTALAR, columna: "abierto"}
    assert consultar(base_temporal, "SELECT pasaporte_acceso FROM ajustes_area") == [("socios",)]


def test_sube_y_baja_sobre_base_poblada_sin_tocar_los_datos(base_temporal):
    url = base_temporal
    aplicar_migraciones(url, ANTERIOR)
    importar_datos(url)
    _socio_con_anualidad(url, _cuenta(url, "ana@example.test"))
    consultar(url, "INSERT INTO correos (destinatario, plantilla) VALUES ('a@example.test', 'x')")
    consultar(
        url,
        "INSERT INTO avisos (cuenta_id, tipo, anualidad_id, clave, debido_en, estado,"
        " motivo_omision, resuelto_en) SELECT s.cuenta_id, 'caducada', a.id, 'x', now(), 'omitido',"
        " 'atrasado', now() FROM anualidades a JOIN socios s ON s.id = a.socio_id",
    )

    def filas(tabla: str) -> list:
        return consultar(url, f"SELECT * FROM {tabla} ORDER BY 1")  # noqa: S608

    tablas = _tablas(url)
    antes = {t: filas(t) for t in tablas - {"alembic_version"}}
    aplicar_migraciones(url, "0023_modulos")
    assert _tablas(url) == tablas
    for tabla, previas in antes.items():
        ahora = [tuple(f)[: len(previas[0])] for f in filas(tabla)] if previas else []
        assert ahora == [tuple(f) for f in previas], tabla

    consultar(url, "UPDATE avisos SET motivo_omision = 'copia_restaurada'")
    _bajar(url, ANTERIOR)
    for tabla, previas in antes.items():
        assert filas(tabla) == previas, tabla
    aplicar_migraciones(url)
    assert _modulos(url) == AL_INSTALAR


def test_los_modelos_y_la_migracion_dicen_lo_mismo(base_migrada):
    motor = create_engine(base_migrada)
    with motor.connect() as conexion:
        diferencias = compare_metadata(MigrationContext.configure(conexion), Base.metadata)
        escritos = {
            nombre: definicion
            for nombre, definicion in conexion.exec_driver_sql(
                "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE contype = 'c'"
            )
        }
    motor.dispose()
    tablas = ("ajustes_area", "avisos", "correos")
    assert [d for d in diferencias if any(t in str(d) for t in tablas)] == []
    # `compare_metadata` no compara los CHECK: su nombre y sus valores, sí.
    for columna, valores in ESTADOS_MODULO.items():
        definicion = escritos[f"ck_ajustes_area_{columna}_valido"]
        assert {v for v in ("abierto", "pausa", "cerrado") if f"'{v}'" in definicion} == {*valores}


@pytest.mark.parametrize(
    ("tabla", "cambio", "restriccion"),
    [
        *(("ajustes_area", f"{c} = 'otro'", f"{c}_valido") for c in ESTADOS_MODULO),
        *(
            ("ajustes_area", f"{c} = 'pausa'", f"{c}_valido")
            for c, valores in ESTADOS_MODULO.items()
            if "pausa" not in valores
        ),
        ("correos", "destinatario = ''", "direccion_en_cola"),
        ("correos", "destinatario = '', estado = 'enviando'", "direccion_en_cola"),
    ],
)
def test_restricciones(base_migrada, tabla, cambio, restriccion):
    consultar(
        base_migrada,
        "INSERT INTO correos (destinatario, plantilla) VALUES ('a@example.test', 'x')",
    )
    with pytest.raises(IntegrityError, match=f"ck_{tabla}_{restriccion}"):
        consultar(base_migrada, f"UPDATE {tabla} SET {cambio}")  # noqa: S608


@pytest.mark.parametrize("estado", ["enviado", "fallido", "cancelado"])
def test_un_correo_cerrado_puede_quedarse_sin_direccion(base_migrada, estado):
    consultar(
        base_migrada,
        "INSERT INTO correos (destinatario, plantilla, estado) VALUES ('', 'x', :e)",
        e=estado,
    )


@pytest.mark.parametrize("estado", ["pendiente", "enviando"])
def test_un_correo_de_un_envio_nunca_lleva_direccion(base_migrada, estado):
    """Se lee de la cuenta al entregarlo (024, R8): la restricción nueva no puede frenarlo."""
    consultar(
        base_migrada,
        "WITH e AS (INSERT INTO envios (asunto) VALUES ('Ficticio') RETURNING id) "
        "INSERT INTO correos (destinatario, plantilla, estado, envio_id) "
        "SELECT '', 'envio', :e, id FROM e",
        e=estado,
    )
