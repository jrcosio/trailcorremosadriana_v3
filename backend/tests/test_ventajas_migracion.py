"""Feature 018 · Migración 0016: subida y bajada sobre una base poblada y restricciones (T006)."""

import pytest
from sqlalchemy.exc import IntegrityError

from tests.conftest import aplicar_migraciones, consultar, importar_datos
from tests.escaparate import colaborador, empresa, ventaja
from tests.test_pagos_migracion import _bajar, _cuenta, _socio_con_anualidad, _tablas

NUEVAS = {"fichas_colaborador", "ventajas"}
ANTERIORES = ("entidades", "planes_socio", "socios", "anualidades", "cuentas", "ajustes_area")


def test_sube_y_baja_sobre_base_poblada_sin_tocar_los_datos(base_temporal):
    url = base_temporal
    aplicar_migraciones(url, "0015_avisos")
    importar_datos(url)
    colaborador(url, publicada=True)
    _socio_con_anualidad(url, _cuenta(url, "ana@example.test"))
    antes = {t: consultar(url, f"SELECT * FROM {t} ORDER BY 1") for t in ANTERIORES}
    existentes = _tablas(url)

    aplicar_migraciones(url, "0016_ventajas")
    assert _tablas(url) - existentes == NUEVAS
    for tabla, filas in antes.items():
        assert consultar(url, f"SELECT * FROM {tabla} ORDER BY 1") == filas, tabla
    # Ninguna empresa ni ventaja sembrada, aunque ya hubiera colaboradores (FR-035).
    for tabla in NUEVAS:
        assert consultar(url, f"SELECT count(*) FROM {tabla}") == [(0,)]

    ventaja(url, empresa(url, "Otra tienda ficticia"))
    _bajar(url, "0015_avisos")
    assert _tablas(url) == existentes
    aplicar_migraciones(url)
    assert NUEVAS <= _tablas(url)


@pytest.mark.parametrize(
    ("valores", "restriccion"),
    [
        ({"orden": -1}, "orden_no_negativo"),
        ({"archivada_en": "2026-06-01T10:00:00Z"}, "archivada_sin_habilitar"),
    ],
)
def test_restricciones_de_la_ficha(base_migrada, valores, restriccion):
    with pytest.raises(IntegrityError, match=restriccion):
        empresa(base_migrada, **valores)


def test_una_ficha_por_colaborador_y_no_se_queda_sin_el(base_migrada):
    ficha = empresa(base_migrada)
    [(entidad,)] = consultar(base_migrada, "SELECT entidad_id FROM fichas_colaborador")
    with pytest.raises(IntegrityError, match="uq_fichas_colaborador_entidad_id"):
        consultar(
            base_migrada, "INSERT INTO fichas_colaborador (entidad_id) VALUES (:e)", e=entidad
        )
    with pytest.raises(IntegrityError, match="fk_fichas_colaborador_entidad_id"):
        consultar(base_migrada, "DELETE FROM entidades WHERE id = :e", e=entidad)
    ventaja(base_migrada, ficha)
    with pytest.raises(IntegrityError, match="fk_ventajas_ficha_id"):
        consultar(base_migrada, "DELETE FROM fichas_colaborador")


@pytest.mark.parametrize(
    ("valores", "restriccion"),
    [
        ({"tipo_beneficio": "sorteo"}, "tipo_beneficio_valido"),
        ({"titulo": ""}, "titulo_obligatorio"),
        ({"valor": ""}, "valor_obligatorio"),
        ({"condiciones": ""}, "condiciones_obligatorias"),
        ({"codigo": ""}, "codigo_no_vacio"),
        ({"inicio": "2026-06-01T00:00Z", "fin": "2026-06-01T00:00Z"}, "fin_posterior"),
        ({"orden": -1}, "orden_no_negativo"),
    ],
)
def test_restricciones_de_la_ventaja(base_migrada, valores, restriccion):
    ficha = empresa(base_migrada)
    with pytest.raises(IntegrityError, match=f"ck_ventajas_{restriccion}"):
        ventaja(base_migrada, ficha, **valores)


def test_valores_por_defecto(base_migrada):
    """Una ficha nace sin habilitar y una ventaja, sin publicar (FR-003, FR-014)."""
    ficha = consultar(
        base_migrada,
        "INSERT INTO fichas_colaborador (entidad_id) VALUES (:e)"
        " RETURNING id, habilitada, archivada_en, orden, version, descripcion, direccion",
        e=colaborador(base_migrada),
    )[0]
    assert tuple(ficha)[1:] == (False, None, 0, 1, "", "")
    fila = consultar(
        base_migrada,
        "INSERT INTO ventajas (ficha_id, titulo, tipo_beneficio, valor, condiciones, inicio)"
        " VALUES (:f, 'Regalo ficticio', 'regalo', 'Un café', 'Una vez', now())"
        " RETURNING publicada, fin, plan_id, codigo, ambito, imagen, orden, version",
        f=ficha.id,
    )[0]
    assert tuple(fila) == (False, None, None, None, None, None, 0, 1)
