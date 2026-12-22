"""Órdenes periódicas del área: una a la vez y con su resultado a la vista (feature 017).

Las lanza la tarea del servidor (`infra/scripts/tareas.sh`). Aquí está lo común: que dos iguales no
trabajen a la vez (research R11) y lo que queda en `procesos` de cada ejecución (FR-021).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from sqlalchemy import Engine, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models import Proceso

AVISOS = "avisos"
CORREOS = "correos"
CONCILIACION = "conciliar-pagos"

# Separa estos bloqueos de cualquier otro que use la aplicación en el futuro.
AMBITO = 17
OCUPADO = "Ya hay otra ejecución en marcha."


@contextmanager
def turno(engine: Engine, nombre: str) -> Iterator[bool]:
    """Reserva la orden mientras dura el bloque; `False` si otra igual está trabajando (FR-020).

    El bloqueo es de la conexión, no de una transacción: PostgreSQL lo suelta al cerrarse, también
    si el proceso muere. No hace falta ningún plazo ni limpiar nada.
    """
    clave = {"ambito": AMBITO, "nombre": nombre}
    with engine.connect() as conexion:
        libre = bool(
            conexion.scalar(text("SELECT pg_try_advisory_lock(:ambito, hashtext(:nombre))"), clave)
        )
        conexion.commit()  # sin una transacción abierta mientras trabaja la orden
        try:
            yield libre
        finally:
            if libre:
                try:
                    conexion.execute(
                        text("SELECT pg_advisory_unlock(:ambito, hashtext(:nombre))"), clave
                    )
                    conexion.commit()
                except DBAPIError:
                    conexion.invalidate()  # se cortó la conexión: el servidor ya lo ha soltado


def sin_completar(errores: int) -> str | None:
    """El error que se guarda cuando algo ha fallado; `None` si todo ha ido bien."""
    if not errores:
        return None
    return f"{errores} {'operación' if errores == 1 else 'operaciones'} sin completar"


def registrar(
    db: Session, nombre: str, ahora: datetime, detalle: dict[str, Any], error: str | None
) -> None:
    """Deja el resultado en `procesos` y confirma. Con un error, no cuenta como éxito (FR-021)."""
    db.execute(
        insert(Proceso)
        .values(nombre=nombre, detalle={})
        .on_conflict_do_nothing(index_elements=[Proceso.nombre])
    )
    fila = db.get_one(Proceso, nombre, with_for_update=True, populate_existing=True)
    fila.detalle = detalle
    fila.ultimo_intento_en = ahora
    if error is None:
        fila.ultimo_exito_en = ahora
    else:
        fila.ultimo_error = error[:500]
    db.commit()
