"""Estado del esquema: compara la revisión aplicada con la cabeza de Alembic.

Feature 025 (R15): al volver a la versión anterior, la base conserva una revisión más nueva, que
este código no conoce. Las migraciones solo añaden, así que puede usarla: está disponible.
"""

from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

RAIZ = Path(__file__).resolve().parents[2]


class EstadoEsquema(StrEnum):
    DISPONIBLE = "disponible"
    MIGRACIONES_PENDIENTES = "migraciones_pendientes"
    BASE_INACCESIBLE = "base_de_datos_inaccesible"


@lru_cache
def _revisiones() -> tuple[frozenset[str], frozenset[str]]:
    """Las de la cabeza y todas las que trae este código."""
    guiones = ScriptDirectory.from_config(Config(str(RAIZ / "alembic.ini")))
    todas = frozenset(r.revision for r in guiones.walk_revisions())
    return frozenset(guiones.get_heads()), todas


def conocida(revision: str) -> bool:
    return revision in _revisiones()[1]


def estado_esquema(engine: Engine) -> EstadoEsquema:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            actuales = frozenset(MigrationContext.configure(conn).get_current_heads())
    except SQLAlchemyError:
        return EstadoEsquema.BASE_INACCESIBLE
    cabeza, todas = _revisiones()
    if not actuales or (actuales != cabeza and actuales <= todas):
        return EstadoEsquema.MIGRACIONES_PENDIENTES
    return EstadoEsquema.DISPONIBLE
