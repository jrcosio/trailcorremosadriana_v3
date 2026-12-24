"""Una copia de seguridad de verdad para las pruebas: otra base con lo que había en ese momento."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.services import situacion
from tests.conftest import _engine_admin, consultar


@contextmanager
def copia_de(url: str) -> Iterator[str]:
    """La URL de la copia; se borra al salir. Cierra las conexiones que hubiera con la original."""
    origen, nombre = make_url(url).database, f"trail_test_{uuid.uuid4().hex[:12]}"
    engine = _engine_admin()
    with engine.connect() as conn:
        conn.execute(
            text("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = :b"),
            {"b": origen},
        )
        conn.execute(text(f'CREATE DATABASE "{nombre}" TEMPLATE "{origen}"'))
    try:
        yield make_url(url).set(database=nombre).render_as_string(hide_password=False)
    finally:
        with engine.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{nombre}" WITH (FORCE)'))
        engine.dispose()


def situacion_de(original: str, copia: str | None) -> situacion.Situacion:
    """Como `tras-restaurar --sustituida`: lo que consta en la base que la copia sustituye."""
    ultima = 0
    if copia:
        [(ultima,)] = consultar(copia, "SELECT coalesce(max(id), 0) FROM auditoria")
    engine = create_engine(original)
    try:
        with engine.connect() as conexion:
            return situacion.leer(conexion, ultima)
    finally:
        engine.dispose()
