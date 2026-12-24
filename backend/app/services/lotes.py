"""Órdenes periódicas del área: una a la vez y con su resultado a la vista (feature 017).

Las lanza la tarea del servidor (`infra/scripts/tareas.sh`). Aquí está lo común: que dos iguales no
trabajen a la vez (research R11) y lo que queda en `procesos` de cada ejecución (FR-021).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Engine, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Proceso
from app.services.fechas import MADRID

AVISOS = "avisos"
CORREOS = "correos"
CONCILIACION = "conciliar-pagos"
LIMPIEZA = "limpieza"  # feature 025

TITULOS = {
    AVISOS: "Avisos de la cuota",
    CORREOS: "Envío de correo",
    CONCILIACION: "Conciliación con Stripe",
    LIMPIEZA: "Limpieza diaria de datos",
}
QUE_HACER = {
    AVISOS: "No se crean avisos nuevos. Comprueba en el servidor la tarea programada.",
    CORREOS: "Los correos se quedan en la cola. Comprueba en el servidor el servicio «worker».",
    CONCILIACION: "Los cobros que no llegaron no se recuperan solos. Comprueba en el servidor la "
    "tarea programada.",
    LIMPIEZA: "Los datos que ya no hacen falta no se borran. Comprueba en el servidor la tarea "
    "programada.",
}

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


# ── Salud (US8, FR-037, FR-038, research R13) ────────────────────────────────────────────────


@dataclass(frozen=True)
class Salud:
    nombre: str
    titulo: str
    ultimo_exito_en: datetime | None
    # Solo si es posterior al último éxito: el de antes ya está resuelto.
    ultimo_error: str | None
    # Desde cuándo no termina bien y qué hacer; `None` si va al día.
    alerta: str | None


def _alerta(nombre: str, exito: datetime | None) -> str:
    if exito is None:
        desde = "Todavía no se ha ejecutado bien ninguna vez."
    else:
        local = exito.astimezone(MADRID)
        desde = f"No se ejecuta bien desde el {local:%d/%m/%Y} a las {local:%H:%M}."
    return f"{desde} {QUE_HACER[nombre]}"


def salud(db: Session, horas: int, ajustes: Settings, ahora: datetime) -> list[Salud]:
    """Los cuatro procesos y si llevan más de la cuenta sin terminar bien.

    La conciliación y la limpieza son diarias: se les suma un día. Sin Stripe configurado nadie
    programa la conciliación.
    """
    diario = timedelta(hours=24 + horas)
    plazos: dict[str, timedelta | None] = {
        AVISOS: timedelta(hours=horas),
        CORREOS: timedelta(hours=horas),
        CONCILIACION: diario if ajustes.pagos_configurados else None,
        LIMPIEZA: diario,
    }
    estados = []
    for nombre, plazo in plazos.items():
        fila = db.get(Proceso, nombre)
        exito = fila.ultimo_exito_en if fila else None
        intento = fila.ultimo_intento_en if fila else None
        ha_fallado = intento is not None and (exito is None or intento > exito)
        retrasado = plazo is not None and (exito is None or exito < ahora - plazo)
        estados.append(
            Salud(
                nombre,
                TITULOS[nombre],
                exito,
                fila.ultimo_error if fila and ha_fallado else None,
                _alerta(nombre, exito) if retrasado else None,
            )
        )
    return estados
