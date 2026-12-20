"""Cola de correo transaccional y registro de procesos de fondo.

Feature 013 (data-model.md: `correos` y `procesos`; research R13). La cola vive en PostgreSQL:
un correo se encola en la misma transacción que lo origina y lo envía el servicio `worker`.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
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

AHORA = func.now()
ESTADOS_CORREO = ("pendiente", "enviando", "enviado", "fallido", "cancelado")


class Correo(Base):
    __tablename__ = "correos"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('pendiente', 'enviando', 'enviado', 'fallido', 'cancelado')",
            name="estado_valido",
        ),
        CheckConstraint("intentos >= 0", name="intentos_no_negativos"),
        Index(
            "ix_correos_pendientes",
            "disponible_en",
            postgresql_where=text("estado = 'pendiente'"),
        ),
        Index(
            "ix_correos_enviando",
            "reclamado_hasta",
            postgresql_where=text("estado = 'enviando'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    cuenta_id: Mapped[int | None] = mapped_column(
        ForeignKey("cuentas.id", ondelete="SET NULL"), index=True
    )
    destinatario: Mapped[str] = mapped_column(String(254), nullable=False)
    plantilla: Mapped[str] = mapped_column(String(40), nullable=False)
    datos: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    clave_unica: Mapped[str | None] = mapped_column(String(120), unique=True)
    estado: Mapped[str] = mapped_column(String(10), nullable=False, server_default="pendiente")
    intentos: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    disponible_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    reclamado_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    enviado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ultimo_error: Mapped[str | None] = mapped_column(String(500))
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )


class Proceso(Base):
    """Último intento, éxito y error de cada servicio de fondo (FR-043)."""

    __tablename__ = "procesos"

    nombre: Mapped[str] = mapped_column(String(40), primary_key=True)
    ultimo_intento_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ultimo_exito_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ultimo_error: Mapped[str | None] = mapped_column(String(500))
    detalle: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
