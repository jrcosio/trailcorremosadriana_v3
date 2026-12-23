"""Quedadas, sus inscripciones y quién puede organizarlas (feature 020, data-model.md).

«Completa», «plazo terminado» y «realizada» no se guardan: se deducen en cada consulta (research
R8). El recuento de plazas tampoco: se cuenta con la quedada bloqueada (R6).
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

AHORA = func.now()


class DesignacionOrganizador(Base):
    """A quién ha autorizado la asociación a convocar. Una vigente por cuenta; el resto, historial.

    No depende de la cuota (FR-003).
    """

    __tablename__ = "designaciones_organizador"
    __table_args__ = (
        CheckConstraint(
            "(revocada_en IS NULL) = (motivo IS NULL)", name="revocada_con_motivo_y_fecha"
        ),
        Index("ix_designaciones_organizador_cuenta_id", "cuenta_id"),
        Index(
            "uq_designaciones_organizador_vigente",
            "cuenta_id",
            unique=True,
            postgresql_where=text("revocada_en IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="RESTRICT"), nullable=False
    )
    concedida_por: Mapped[int | None] = mapped_column(
        ForeignKey("administradores.id", ondelete="SET NULL")
    )
    concedida_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    # Nulo también si la cerró la baja de la cuenta.
    revocada_por: Mapped[int | None] = mapped_column(
        ForeignKey("administradores.id", ondelete="SET NULL")
    )
    revocada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo: Mapped[str | None] = mapped_column(String(500))


class Quedada(Base):
    __tablename__ = "quedadas"
    __table_args__ = (
        CheckConstraint("length(titulo) >= 1", name="titulo_no_vacio"),
        CheckConstraint("length(responsable) >= 1", name="responsable_no_vacio"),
        CheckConstraint("length(punto_encuentro) >= 1", name="punto_encuentro_no_vacio"),
        CheckConstraint("length(recorrido) >= 1", name="recorrido_no_vacio"),
        CheckConstraint("length(ritmo) >= 1", name="ritmo_no_vacio"),
        CheckConstraint("limite_inscripcion <= inicio", name="limite_antes_de_salir"),
        CheckConstraint("distancia_km > 0 AND distancia_km <= 300", name="distancia_valida"),
        CheckConstraint("desnivel_m BETWEEN 0 AND 20000", name="desnivel_valido"),
        CheckConstraint("dificultad IN ('baja', 'media', 'alta')", name="dificultad_valida"),
        CheckConstraint("aforo BETWEEN 1 AND 500", name="aforo_valido"),
        CheckConstraint("audiencia IN ('socios', 'cuentas')", name="audiencia_valida"),
        CheckConstraint("estado IN ('publicada', 'cancelada')", name="estado_valido"),
        CheckConstraint(
            "(estado = 'cancelada') = (cancelada_en IS NOT NULL)"
            " AND (estado = 'cancelada') = (motivo_cancelacion IS NOT NULL)",
            name="cancelada_con_motivo_y_fecha",
        ),
        Index("ix_quedadas_inicio_id", "inicio", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    # Nulo si la creó el panel. La baja no lo borra: así se sabe que se quedó sin él (R15).
    organizador_id: Mapped[int | None] = mapped_column(
        ForeignKey("cuentas.id", ondelete="SET NULL"), index=True
    )
    responsable: Mapped[str] = mapped_column(String(120), nullable=False)
    titulo: Mapped[str] = mapped_column(String(120), nullable=False)
    descripcion: Mapped[str] = mapped_column(String(2000), nullable=False, server_default="")
    inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Nulo: se admiten altas hasta la salida (FR-015).
    limite_inscripcion: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    punto_encuentro: Mapped[str] = mapped_column(String(200), nullable=False)
    recorrido: Mapped[str] = mapped_column(String(1000), nullable=False)
    distancia_km: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    desnivel_m: Mapped[int] = mapped_column(Integer, nullable=False)
    dificultad: Mapped[str] = mapped_column(String(10), nullable=False)
    ritmo: Mapped[str] = mapped_column(String(120), nullable=False)
    recomendaciones: Mapped[str] = mapped_column(String(1000), nullable=False, server_default="")
    # Nulo: sin límite de plazas.
    aforo: Mapped[int | None] = mapped_column(Integer)
    gpx_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("archivos_privados.id", ondelete="SET NULL"), unique=True
    )
    # De qué ruta de la biblioteca partió (feature 021). Sus datos y su track no dependen de ella.
    ruta_id: Mapped[int | None] = mapped_column(
        ForeignKey("rutas.id", ondelete="SET NULL"), index=True
    )
    audiencia: Mapped[str] = mapped_column(String(10), nullable=False, server_default="socios")
    estado: Mapped[str] = mapped_column(String(10), nullable=False, server_default="publicada")
    motivo_cancelacion: Mapped[str | None] = mapped_column(String(500))
    cancelada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )


class InscripcionQuedada(Base):
    """La plaza de una cuenta. Es siempre la misma fila, también si se vuelve a apuntar (FR-014)."""

    __tablename__ = "inscripciones_quedada"
    __table_args__ = (
        CheckConstraint("estado IN ('confirmada', 'cancelada')", name="estado_valido"),
        CheckConstraint(
            "(estado = 'cancelada') = (cancelada_en IS NOT NULL)", name="cancelada_con_fecha"
        ),
        Index("uq_inscripciones_quedada_persona", "quedada_id", "cuenta_id", unique=True),
        Index(
            "ix_inscripciones_quedada_confirmadas",
            "quedada_id",
            postgresql_where=text("estado = 'confirmada'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    quedada_id: Mapped[int] = mapped_column(
        ForeignKey("quedadas.id", ondelete="RESTRICT"), nullable=False
    )
    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    estado: Mapped[str] = mapped_column(String(10), nullable=False, server_default="confirmada")
    creada_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    cancelada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
