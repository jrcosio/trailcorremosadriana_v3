"""Auditoría de acciones sensibles del área (feature 013, research R16, FR-046).

`registrar` añade la fila a la transacción en curso: si la operación se deshace, el registro
tampoco queda. Los datos son mínimos y nunca llevan correos, contraseñas, huellas ni enlaces.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Administrador, Auditoria
from app.services.fechas import inicio_de_dia

# Quién consta en el panel cuando no lo hizo una persona (feature 016): «Resuelta por el sistema».
EL_SISTEMA = "el sistema"


@dataclass(frozen=True)
class Actor:
    """Quién hace algo que pueden hacer un corredor y la administración (feature 020)."""

    tipo: Literal["cuenta", "administrador"]
    id: int


def registrar(
    db: Session,
    actor_tipo: str,
    actor_id: int | None,
    accion: str,
    entidad: str,
    entidad_id: int | str,
    motivo: str | None = None,
    datos: dict[str, Any] | None = None,
) -> None:
    db.add(
        Auditoria(
            actor_tipo=actor_tipo,
            actor_id=actor_id,
            accion=accion,
            entidad=entidad,
            entidad_id=str(entidad_id),
            motivo=motivo,
            datos=datos or {},
        )
    )


def listar(
    db: Session,
    *,
    entidad: str | None = None,
    entidad_id: str | None = None,
    actor_tipo: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    limite: int = 25,
    desplazamiento: int = 0,
) -> tuple[list[Auditoria], int]:
    """Página de registros, del más reciente al más antiguo, y el total con los filtros.

    `desde` y `hasta` son días en hora peninsular, ambos incluidos (research R17).
    """
    condiciones = []
    if entidad:
        condiciones.append(Auditoria.entidad == entidad)
    if entidad_id:
        condiciones.append(Auditoria.entidad_id == entidad_id)
    if actor_tipo:
        condiciones.append(Auditoria.actor_tipo == actor_tipo)
    if desde:
        condiciones.append(Auditoria.creado_en >= inicio_de_dia(desde))
    if hasta:
        condiciones.append(Auditoria.creado_en < inicio_de_dia(hasta + timedelta(days=1)))
    total = db.scalar(select(func.count()).select_from(Auditoria).where(*condiciones)) or 0
    filas = db.scalars(
        select(Auditoria)
        .where(*condiciones)
        .order_by(Auditoria.creado_en.desc(), Auditoria.id.desc())
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    return list(filas), total


def ultimas_de(db: Session, entidad: str, entidad_id: int | str, n: int = 10) -> list[Auditoria]:
    return list(
        db.scalars(
            select(Auditoria)
            .where(Auditoria.entidad == entidad, Auditoria.entidad_id == str(entidad_id))
            .order_by(Auditoria.creado_en.desc(), Auditoria.id.desc())
            .limit(n)
        ).all()
    )


def nombres_administradores(db: Session, filas: list[Auditoria]) -> dict[int, str]:
    """Usuario del panel de cada administrador que aparece como actor en `filas`."""
    ids = {f.actor_id for f in filas if f.actor_tipo == "administrador" and f.actor_id is not None}
    if not ids:
        return {}
    consulta = select(Administrador.id, Administrador.usuario).where(Administrador.id.in_(ids))
    return {i: u for i, u in db.execute(consulta).all()}
