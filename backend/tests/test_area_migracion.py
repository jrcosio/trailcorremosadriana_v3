"""Feature 013 · Migración 0011: subida y bajada sobre una base poblada y restricciones."""

import pytest
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from alembic import command
from tests.conftest import RAIZ, aplicar_migraciones, consultar, importar_datos

NUEVAS = {"cuentas", "sesiones_cuenta", "tokens_cuenta", "correos", "procesos", "auditoria"}


def _tablas(url: str) -> set[str]:
    filas = consultar(url, "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    return {f[0] for f in filas}


def _recuento(url: str) -> dict[str, int]:
    return {
        t: consultar(url, f"SELECT count(*) FROM {t}")[0][0]  # noqa: S608 - nombres fijos
        for t in ("ediciones", "carreras", "carreras_edicion", "configuracion")
    }


def test_sube_y_baja_sobre_base_poblada(base_temporal):
    aplicar_migraciones(base_temporal, "0010_reglamento_contacto")
    importar_datos(base_temporal)
    antes = _recuento(base_temporal)
    assert antes["ediciones"] > 0
    existentes = _tablas(base_temporal)

    aplicar_migraciones(base_temporal)
    assert NUEVAS <= _tablas(base_temporal)
    assert _recuento(base_temporal) == antes

    cfg = Config(str(RAIZ / "alembic.ini"))
    cfg.attributes["database_url"] = base_temporal
    command.downgrade(cfg, "0010_reglamento_contacto")
    assert _tablas(base_temporal) == existentes
    assert _recuento(base_temporal) == antes
    # La extensión se conserva: puede usarla otra cosa y no estorba.
    assert consultar(base_temporal, "SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'")

    aplicar_migraciones(base_temporal)
    assert NUEVAS <= _tablas(base_temporal)


def _cuenta(url: str, **valores) -> None:
    fila = {
        "correo": "ana@example.test",
        "hash_password": "x",
        "nombre": "Ana",
        "apellidos": "Prueba",
        "condiciones_version": "pendiente",
        **valores,
    }
    columnas = ", ".join(fila)
    marcas = ", ".join(f":{c}" for c in fila)
    consultar(url, f"INSERT INTO cuentas ({columnas}) VALUES ({marcas})", **fila)  # noqa: S608


@pytest.mark.parametrize(
    "valores",
    [
        {"correo": "Ana@example.test"},
        {"correo": " ana@example.test"},
        {"estado": "borrada"},
        {"talla_camiseta": "ZZ"},
        {"talla_sudadera": "XXX"},
        {"nombre": "  "},
        {"apellidos": ""},
        {"estado": "suspendida"},
    ],
)
def test_cuentas_rechaza_datos_no_validos(base_migrada, valores):
    with pytest.raises(IntegrityError):
        _cuenta(base_migrada, **valores)


def test_cuentas_admite_baja_sin_nombre_y_correo_unico(base_migrada):
    _cuenta(base_migrada, correo="baja-1-0@baja.invalid", nombre="", apellidos="", estado="baja")
    _cuenta(base_migrada)
    with pytest.raises(IntegrityError):
        _cuenta(base_migrada)


def test_tokens_correos_y_auditoria_rechazan_datos_no_validos(base_migrada):
    _cuenta(base_migrada)
    [(cuenta_id,)] = consultar(base_migrada, "SELECT id FROM cuentas")
    token = (
        "INSERT INTO tokens_cuenta (cuenta_id, proposito, token_hash, dato, expira_en) "
        "VALUES (:c, :p, :h, :d, now())"
    )
    with pytest.raises(IntegrityError):
        consultar(base_migrada, token, c=cuenta_id, p="cambiar_correo", h="a" * 64, d=None)
    with pytest.raises(IntegrityError):
        consultar(base_migrada, token, c=cuenta_id, p="otro", h="b" * 64, d=None)
    consultar(base_migrada, token, c=cuenta_id, p="cambiar_correo", h="c" * 64, d="n@example.test")

    correo = (
        "INSERT INTO correos (destinatario, plantilla, estado, intentos) VALUES (:d, :p, :e, :i)"
    )
    with pytest.raises(IntegrityError):
        consultar(base_migrada, correo, d="a@example.test", p="prueba", e="raro", i=0)
    with pytest.raises(IntegrityError):
        consultar(base_migrada, correo, d="a@example.test", p="prueba", e="pendiente", i=-1)

    with pytest.raises(IntegrityError):
        consultar(
            base_migrada,
            "INSERT INTO auditoria (actor_tipo, accion, entidad, entidad_id) "
            "VALUES ('robot', 'x', 'cuenta', '1')",
        )


def test_borrar_cuenta_borra_sesiones_y_tokens_y_conserva_correos(base_migrada):
    _cuenta(base_migrada)
    [(cuenta_id,)] = consultar(base_migrada, "SELECT id FROM cuentas")
    consultar(
        base_migrada,
        "INSERT INTO sesiones_cuenta (cuenta_id, token_hash, csrf_hash, expira_en) "
        "VALUES (:c, :t, :t, now())",
        c=cuenta_id,
        t="d" * 64,
    )
    consultar(
        base_migrada,
        "INSERT INTO correos (cuenta_id, destinatario, plantilla) "
        "VALUES (:c, 'a@example.test', 'prueba')",
        c=cuenta_id,
    )
    consultar(base_migrada, "DELETE FROM cuentas")
    assert consultar(base_migrada, "SELECT count(*) FROM sesiones_cuenta")[0][0] == 0
    assert consultar(base_migrada, "SELECT cuenta_id FROM correos") == [(None,)]
