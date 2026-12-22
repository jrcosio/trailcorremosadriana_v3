"""Feature 017 · Migración 0015: subida y bajada sobre una base poblada y restricciones (T006)."""

import pytest
from sqlalchemy.exc import IntegrityError

from tests.conftest import aplicar_migraciones, consultar, crear_admin, importar_datos
from tests.test_pagos_migracion import _bajar, _cuenta, _socio_con_anualidad, _tablas
from tests.test_renovacion_migracion import _insertar

NUEVAS = {"avisos", "ajustes_area"}
ANTERIORES = (
    "cuentas",
    "socios",
    "anualidades",
    "planes_socio",
    "correos",
    "procesos",
    "ediciones",
)


def test_sube_y_baja_sobre_base_poblada_sin_tocar_los_datos(base_temporal):
    url = base_temporal
    aplicar_migraciones(url, "0014_suscripciones")
    importar_datos(url)
    ana = _cuenta(url, "ana@example.test")
    _socio_con_anualidad(url, ana)
    _insertar(url, "correos", cuenta_id=ana, destinatario="ana@example.test", plantilla="prueba")
    consultar(url, "INSERT INTO procesos (nombre) VALUES ('correos')")
    antes = {t: consultar(url, f"SELECT * FROM {t} ORDER BY 1") for t in ANTERIORES}  # noqa: S608
    existentes = _tablas(url)

    aplicar_migraciones(url, "0015_avisos")
    assert _tablas(url) - existentes == NUEVAS
    for tabla, filas in antes.items():
        assert consultar(url, f"SELECT * FROM {tabla} ORDER BY 1") == filas, tabla  # noqa: S608
    # Los valores que eligió el propietario (P31), y ningún aviso de lo ya enviado.
    [fila] = consultar(url, "SELECT * FROM ajustes_area")
    assert (fila.id, fila.dias_aviso, fila.aviso_caducidad, fila.horas_alerta, fila.version) == (
        1,
        [30, 7, 1],
        True,
        3,
        1,
    )
    assert consultar(url, "SELECT count(*) FROM avisos") == [(0,)]

    _bajar(url, "0014_suscripciones")
    assert _tablas(url) == existentes
    for tabla, filas in antes.items():
        assert consultar(url, f"SELECT * FROM {tabla} ORDER BY 1") == filas, tabla  # noqa: S608
    aplicar_migraciones(url)
    assert NUEVAS <= _tablas(url)


@pytest.fixture
def base(base_migrada):
    crear_admin(base_migrada)
    ana = _cuenta(base_migrada, "ana@example.test")
    _socio_con_anualidad(base_migrada, ana)
    [(anualidad,)] = consultar(base_migrada, "SELECT id FROM anualidades")
    return {"url": base_migrada, "cuenta": ana, "anualidad": anualidad}


def _aviso(b: dict, **valores) -> int:
    fila = {
        "cuenta_id": b["cuenta"],
        "tipo": "vencimiento",
        "dias": 7,
        "anualidad_id": b["anualidad"],
        "clave": "anualidad-1-vencimiento-7",
        "debido_en": "2027-12-25T08:00:00Z",
        **valores,
    }
    return _insertar(b["url"], "avisos", **fila)


RESUELTO = {"resuelto_en": "2027-12-25T08:05:00Z"}


def test_un_aviso_automatico_no_se_repite_y_los_reenvios_si(base):
    _aviso(base)
    with pytest.raises(IntegrityError, match="uq_avisos_clave"):
        _aviso(base)
    _aviso(base, dias=1, clave="anualidad-1-vencimiento-1")
    for _ in range(2):
        _aviso(base, clave=None, reenvio=True)


@pytest.mark.parametrize(
    "valores",
    [
        {"tipo": "otro"},
        {"estado": "otro"},
        {"estado": "omitido", **RESUELTO},  # sin motivo
        {"estado": "omitido", "motivo_omision": "otro", **RESUELTO},
        {"motivo_omision": "atrasado"},  # en cola y con motivo
        {"estado": "enviado"},  # sin fecha
        {**RESUELTO},  # en cola y con fecha
        {"clave": None},  # sin clave y sin ser un reenvío
        {"reenvio": True},  # con clave y reenvío
        {"dias": None},
        {"dias": -1},
        {"dias": 367},
        {"tipo": "caducada"},  # con días
        {"anualidad_id": None},  # no se refiere a nada
        {"cuenta_id": 999_999},
        {"anualidad_id": 999_999},
    ],
)
def test_la_base_rechaza_avisos_incoherentes(base, valores):
    with pytest.raises(IntegrityError):
        _aviso(base, **valores)


def test_un_correo_lleva_un_solo_aviso_y_lo_enviado_se_conserva(base):
    c = _insertar(base["url"], "correos", destinatario="ana@example.test", plantilla="prueba")
    aviso = _aviso(base, correo_id=c)
    with pytest.raises(IntegrityError, match="uq_avisos_correo_id"):
        _aviso(base, dias=1, clave="otra", correo_id=c)
    consultar(base["url"], "DELETE FROM correos WHERE id = :c", c=c)
    assert consultar(base["url"], "SELECT id, correo_id FROM avisos") == [(aviso, None)]
    # El historial no se borra con lo que lo causó (BASE_COMUN §6).
    with pytest.raises(IntegrityError):
        consultar(base["url"], "DELETE FROM anualidades")


@pytest.mark.parametrize(
    "cambio",
    [
        "dias_aviso = '{0}'",
        "dias_aviso = '{91}'",
        "dias_aviso = '{6,5,4,3,2,1}'",
        "dias_aviso = '{7,NULL}'",
        "horas_alerta = 1",
        "horas_alerta = 73",
        "id = 2",
    ],
)
def test_la_base_rechaza_ajustes_fuera_de_limite(base_migrada, cambio):
    with pytest.raises(IntegrityError):
        consultar(base_migrada, f"UPDATE ajustes_area SET {cambio}")  # noqa: S608


def test_los_limites_de_los_ajustes_se_aceptan(base_migrada):
    for cambio in ("dias_aviso = '{}'", "dias_aviso = '{90,60,30,7,1}'", "horas_alerta = 72"):
        consultar(base_migrada, f"UPDATE ajustes_area SET {cambio}")  # noqa: S608
    with pytest.raises(IntegrityError):
        consultar(base_migrada, "INSERT INTO ajustes_area (id) VALUES (1)")
