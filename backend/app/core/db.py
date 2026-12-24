"""Conexión a PostgreSQL con SQLAlchemy (síncrono, psycopg 3)."""

from collections.abc import Iterator
from functools import lru_cache

import psycopg
from fastapi import Request
from sqlalchemy import Engine, ExceptionContext, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def _sin_datos(contexto: ExceptionContext) -> None:
    """Un error de la base no lleva lo que se estaba guardando (feature 025, FR-015).

    El registro del servidor escribe el error entero: PostgreSQL añade la fila («DETAIL: Failing
    row contains…») y SQLAlchemy, los parámetros, con direcciones y enlaces de un solo uso. Quedan
    el motivo, la restricción y la sentencia. `diag` sigue teniéndolo todo para quien lo necesite.
    """
    original = contexto.original_exception
    if not isinstance(original, psycopg.Error) or original.diag.message_primary is None:
        return
    original.args = (original.diag.message_primary,)
    if contexto.sqlalchemy_exception is not None:
        tipo = f"{type(original).__module__}.{type(original).__qualname__}"
        contexto.sqlalchemy_exception.args = (f"({tipo}) {original.diag.message_primary}",)


def crear_engine(database_url: str, connect_timeout: int = 3) -> Engine:
    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args={"connect_timeout": connect_timeout},
        hide_parameters=True,
    )
    event.listen(engine, "handle_error", _sin_datos)
    return engine


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    return crear_engine(settings.database_url, settings.db_connect_timeout)


def get_db(request: Request) -> Iterator[Session]:
    """Sesión de base de datos ligada al engine de la aplicación (no conecta hasta usarse)."""
    fabrica = sessionmaker(bind=request.app.state.engine, expire_on_commit=False)
    with fabrica() as db:
        yield db
