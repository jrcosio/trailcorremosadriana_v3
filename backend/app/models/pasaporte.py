"""Pasaporte: solicitudes de vinculación y resultados vinculados (feature 019, data-model.md).

El expediente apunta a la **prueba de una edición** (`carreras_edicion`), no a su clasificación: una
clasificación borrada y vuelta a subir es otra fila (research R1). Nada de esto sale por la API
pública (FR-045).
"""

from datetime import datetime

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
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

AHORA = func.now()

ABIERTAS = ("pendiente", "requiere_informacion")


class SolicitudVinculo(Base):
    """Quién pide qué resultado y cómo se resolvió. Se conserva hasta la baja de la cuenta."""

    __tablename__ = "solicitudes_vinculo"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('pendiente', 'requiere_informacion', 'aprobada', 'rechazada')",
            name="estado_valido",
        ),
        CheckConstraint("length(dorsal) >= 1", name="dorsal_no_vacio"),
        CheckConstraint("length(prueba) >= 1", name="prueba_no_vacia"),
        CheckConstraint(
            "(estado IN ('aprobada', 'rechazada')) = (resuelta_en IS NOT NULL)",
            name="resuelta_con_fecha",
        ),
        CheckConstraint(
            "estado <> 'rechazada' OR coalesce(length(motivo_resolucion), 0) >= 1",
            name="rechazo_con_motivo",
        ),
        Index("ix_solicitudes_vinculo_estado_creado_en", "estado", "creado_en"),
        # Una sola abierta por cuenta y prueba de una edición (FR-008).
        Index(
            "uq_solicitudes_vinculo_abierta",
            "cuenta_id",
            "carrera_edicion_id",
            unique=True,
            postgresql_where=text("estado IN ('pendiente', 'requiere_informacion')"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    carrera_edicion_id: Mapped[int | None] = mapped_column(
        ForeignKey("carreras_edicion.id", ondelete="SET NULL"), index=True
    )
    # Copia: el expediente se entiende aunque se borre la prueba.
    edicion_anio: Mapped[int] = mapped_column(Integer, nullable=False)
    prueba: Mapped[str] = mapped_column(String(150), nullable=False)
    dorsal: Mapped[str] = mapped_column(String(30), nullable=False)
    # Solo para el solicitante y la administración (FR-011).
    comentario_privado: Mapped[str] = mapped_column(String(1000), nullable=False, server_default="")
    estado: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pendiente")
    # Solo para la administración (FR-018).
    nota_interna: Mapped[str | None] = mapped_column(String(500))
    # Lo lee el solicitante.
    motivo_resolucion: Mapped[str | None] = mapped_column(String(500))
    resuelta_por: Mapped[int | None] = mapped_column(
        ForeignKey("administradores.id", ondelete="SET NULL")
    )
    resuelta_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )


class AclaracionVinculo(Base):
    """Una pregunta del revisor y su respuesta. Puede haber varias por solicitud (R2)."""

    __tablename__ = "aclaraciones_vinculo"
    __table_args__ = (
        CheckConstraint("length(pregunta) >= 1", name="pregunta_no_vacia"),
        CheckConstraint(
            "(respuesta IS NULL) = (respondida_en IS NULL) AND coalesce(length(respuesta), 1) >= 1",
            name="respuesta_completa",
        ),
        Index("ix_aclaraciones_vinculo_solicitud_id", "solicitud_id"),
        Index(
            "uq_aclaraciones_vinculo_sin_responder",
            "solicitud_id",
            unique=True,
            postgresql_where=text("respondida_en IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    solicitud_id: Mapped[int] = mapped_column(
        ForeignKey("solicitudes_vinculo.id", ondelete="CASCADE"), nullable=False
    )
    pregunta: Mapped[str] = mapped_column(String(500), nullable=False)
    pedida_por: Mapped[int | None] = mapped_column(
        ForeignKey("administradores.id", ondelete="SET NULL")
    )
    pedida_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    respuesta: Mapped[str | None] = mapped_column(String(1000))
    respondida_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VinculoResultado(Base):
    """La adjudicación de una fila oficial a una cuenta, tras una decisión humana.

    Los `id` de `resultados` cambian en cada importación: en revisión no retiene ninguna fila, y
    queda la copia de lo que se contrastó (FR-021, FR-037).
    """

    __tablename__ = "vinculos_resultado"
    __table_args__ = (
        CheckConstraint("estado IN ('vigente', 'en_revision')", name="estado_valido"),
        CheckConstraint("estado = 'vigente' OR resultado_id IS NULL", name="en_revision_sin_fila"),
        CheckConstraint(
            "(estado = 'en_revision') = (en_revision_desde IS NOT NULL)",
            name="en_revision_con_fecha",
        ),
        # Una fila, una cuenta (FR-020).
        Index(
            "uq_vinculos_resultado_fila",
            "resultado_id",
            unique=True,
            postgresql_where=text("resultado_id IS NOT NULL"),
        ),
        Index(
            "uq_vinculos_resultado_cuenta_prueba", "cuenta_id", "carrera_edicion_id", unique=True
        ),
        Index("ix_vinculos_resultado_estado", "estado", "en_revision_desde"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="RESTRICT"), nullable=False
    )
    carrera_edicion_id: Mapped[int | None] = mapped_column(
        ForeignKey("carreras_edicion.id", ondelete="SET NULL"), index=True
    )
    resultado_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("resultados.id", ondelete="SET NULL")
    )
    solicitud_id: Mapped[int] = mapped_column(
        ForeignKey("solicitudes_vinculo.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    estado: Mapped[str] = mapped_column(String(12), nullable=False, server_default="vigente")
    dorsal: Mapped[str] = mapped_column(String(30), nullable=False)
    nombre_oficial: Mapped[str] = mapped_column(String(200), nullable=False)
    tiempo: Mapped[str] = mapped_column(String(60), nullable=False, server_default="")
    posicion: Mapped[int | None] = mapped_column(Integer)
    categoria: Mapped[str] = mapped_column(String(150), nullable=False, server_default="")
    estado_deportivo: Mapped[str] = mapped_column(String(60), nullable=False, server_default="")
    importada_en_origen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    aprobado_por: Mapped[int | None] = mapped_column(
        ForeignKey("administradores.id", ondelete="SET NULL")
    )
    aprobado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    en_revision_desde: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )
