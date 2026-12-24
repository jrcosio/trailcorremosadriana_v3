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
# Feature 024: por qué no salió un correo de un envío masivo.
MOTIVOS_ENVIO = (
    "cuenta_no_activa",
    "sin_verificar",
    "fuera_de_audiencia",
    "sin_consentimiento",
    "detenido",
)


class Correo(Base):
    __tablename__ = "correos"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('pendiente', 'enviando', 'enviado', 'fallido', 'cancelado')",
            name="estado_valido",
        ),
        CheckConstraint("intentos >= 0", name="intentos_no_negativos"),
        CheckConstraint(
            f"motivo_omision IN ({', '.join(repr(m) for m in MOTIVOS_ENVIO)})",
            name="motivo_valido",
        ),
        CheckConstraint(
            "(motivo_omision IS NOT NULL) = (envio_id IS NOT NULL AND estado = 'cancelado')",
            name="omision_completa",
        ),
        # Feature 025 (R10): pasado su plazo se olvida la dirección, y sin ella no puede salir. Los
        # de un envío masivo nunca la llevan: se lee de la cuenta al entregarlos (024, R8).
        CheckConstraint(
            "destinatario <> '' OR envio_id IS NOT NULL "
            "OR estado IN ('enviado', 'fallido', 'cancelado')",
            name="direccion_en_cola",
        ),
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
        Index(
            "ix_correos_envio_id_estado",
            "envio_id",
            "estado",
            postgresql_where=text("envio_id IS NOT NULL"),
        ),
        Index(
            "ix_correos_intentado_en",
            "intentado_en",
            postgresql_where=text("intentado_en IS NOT NULL"),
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
    # Feature 024 (research R1 y R6): el envío masivo al que pertenece, por qué se omitió y cuándo
    # se intentó entregar por última vez, que es lo que cuenta para el ritmo.
    envio_id: Mapped[int | None] = mapped_column(ForeignKey("envios.id", ondelete="RESTRICT"))
    motivo_omision: Mapped[str | None] = mapped_column(String(20))
    intentado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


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
