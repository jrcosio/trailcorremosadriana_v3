"""Registro de acciones sensibles del área (feature 013, data-model.md `auditoria`, R16).

Sin claves ajenas: el historial sobrevive a cualquier cambio del actor o de la entidad. No se
edita ni se borra desde la aplicación, salvo el texto del motivo de quien se da de baja (feature
025, `services/huella.py`).
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Identity,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

ACTORES = ("administrador", "cuenta", "sistema")


class Auditoria(Base):
    __tablename__ = "auditoria"
    __table_args__ = (
        CheckConstraint(
            "actor_tipo IN ('administrador', 'cuenta', 'sistema')", name="actor_tipo_valido"
        ),
        Index("ix_auditoria_entidad", "entidad", "entidad_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    actor_tipo: Mapped[str] = mapped_column(String(15), nullable=False)
    actor_id: Mapped[int | None] = mapped_column(Integer)
    accion: Mapped[str] = mapped_column(String(60), nullable=False)
    entidad: Mapped[str] = mapped_column(String(40), nullable=False)
    entidad_id: Mapped[str] = mapped_column(String(40), nullable=False)
    motivo: Mapped[str | None] = mapped_column(String(500))
    datos: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
