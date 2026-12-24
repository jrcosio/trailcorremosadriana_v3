"""Una copia de seguridad de verdad para las pruebas: otra base con lo que había en ese momento."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.engine import make_url

from tests.conftest import _engine_admin, consultar

# Lo mismo que pide `infra/scripts/restore.sh` a la base que se va a sustituir.
SITUACIONES = (
    "SELECT id || '|' || creado_en || '|' || CASE WHEN estado = 'baja' THEN 't' ELSE 'f' END"
    " || '|' || CASE WHEN acepta_comunicaciones THEN 't' ELSE 'f' END"
    " || '|' || CASE WHEN visible_en_listados THEN 't' ELSE 'f' END FROM cuentas ORDER BY id"
)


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


def situaciones(url: str) -> list[str]:
    return [fila[0] for fila in consultar(url, SITUACIONES)]
