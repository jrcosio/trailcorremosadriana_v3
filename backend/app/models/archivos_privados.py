"""Archivos reservados: tracks y, más adelante, documentos (feature 020, data-model.md).

Van aparte de `archivos`: `/media` solo sirve lo que está allí. El permiso de lectura no se guarda
aquí: lo decide en cada descarga el recurso del que cuelga el archivo (research R2).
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

from app.models.archivos import TIPOS
from app.models.base import Base

PATRON_CLAVE_PRIVADA = r"^privado/[0-9a-f]{32}\.(jpg|png|webp|pdf|gpx)$"
RECURSOS = ("quedada", "ruta", "publicacion")


def _lista(valores: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


class ArchivoPrivado(Base):
    __tablename__ = "archivos_privados"
    __table_args__ = (
        CheckConstraint(f"clave ~ '{PATRON_CLAVE_PRIVADA}'", name="clave_formato"),
        CheckConstraint(f"tipo IN ({_lista(TIPOS)})", name="tipo_admitido"),
        CheckConstraint("tamano > 0", name="tamano_positivo"),
        CheckConstraint(f"recurso_tipo IN ({_lista(RECURSOS)})", name="recurso_valido"),
        CheckConstraint(
            "subido_por_cuenta IS NULL OR subido_por_admin IS NULL", name="un_solo_autor"
        ),
        Index("ix_archivos_privados_recurso", "recurso_tipo", "recurso_id"),
        Index(
            "ix_archivos_privados_sueltos",
            "creado_en",
            postgresql_where=text("recurso_id IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    clave: Mapped[str] = mapped_column(String(72), unique=True, nullable=False)
    tipo: Mapped[str] = mapped_column(String(64), nullable=False)
    tamano: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    nombre_original: Mapped[str | None] = mapped_column(String(255))
    # Distancia, desnivel y perfil del track de una ruta (feature 021, R4). Se calcula al subirlo.
    analisis: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    recurso_tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    # Nulo hasta que se guarda el recurso, y otra vez al sustituirlo: nadie puede descargarlo.
    recurso_id: Mapped[int | None] = mapped_column(Integer)
    subido_por_cuenta: Mapped[int | None] = mapped_column(
        ForeignKey("cuentas.id", ondelete="SET NULL")
    )
    subido_por_admin: Mapped[int | None] = mapped_column(
        ForeignKey("administradores.id", ondelete="SET NULL")
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
