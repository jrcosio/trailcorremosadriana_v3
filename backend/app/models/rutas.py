"""Biblioteca de rutas: recorridos que se reutilizan (feature 021, data-model.md).

No tienen que ver con las pruebas de la carrera que publica la web (FR-034). Una quedada creada con
una ruta recuerda cuál (`quedadas.ruta_id`), pero sus datos y su track son suyos (research R1 y R7).
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

AHORA = func.now()
# Solo el dominio: el resto de la dirección lo comprueba el esquema (research R6).
CHECK_WIKILOC = r"wikiloc_url ~* '^https://([a-z0-9-]+\.)*wikiloc\.com([/?#]|$)'"


class Ruta(Base):
    __tablename__ = "rutas"
    __table_args__ = (
        CheckConstraint("autor_cuenta_id IS NULL OR autor_admin_id IS NULL", name="un_solo_autor"),
        CheckConstraint("length(titulo) >= 1", name="titulo_no_vacio"),
        CheckConstraint("length(descripcion) >= 1", name="descripcion_no_vacia"),
        CheckConstraint("length(punto_salida) >= 1", name="punto_salida_no_vacio"),
        CheckConstraint("distancia_km > 0 AND distancia_km <= 300", name="distancia_valida"),
        CheckConstraint("desnivel_m BETWEEN 0 AND 20000", name="desnivel_valido"),
        CheckConstraint("dificultad IN ('baja', 'media', 'alta')", name="dificultad_valida"),
        CheckConstraint(CHECK_WIKILOC, name="wikiloc_valido"),
        CheckConstraint("estado IN ('publicada', 'retirada')", name="estado_valido"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    # Nulo si la creó el panel. La baja no lo borra: la cuenta queda sin nombre (R16).
    autor_cuenta_id: Mapped[int | None] = mapped_column(
        ForeignKey("cuentas.id", ondelete="SET NULL"), index=True
    )
    autor_admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("administradores.id", ondelete="SET NULL")
    )
    titulo: Mapped[str] = mapped_column(String(120), nullable=False)
    # Lo que pasa al recorrido de una quedada: su mismo máximo.
    descripcion: Mapped[str] = mapped_column(String(1000), nullable=False)
    punto_salida: Mapped[str] = mapped_column(String(200), nullable=False)
    distancia_km: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    desnivel_m: Mapped[int] = mapped_column(Integer, nullable=False)
    dificultad: Mapped[str] = mapped_column(String(10), nullable=False)
    wikiloc_url: Mapped[str | None] = mapped_column(String(300))
    gpx_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("archivos_privados.id", ondelete="SET NULL"), unique=True
    )
    estado: Mapped[str] = mapped_column(String(10), nullable=False, server_default="publicada")
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )
