"""Cuentas de corredor, sus sesiones y sus enlaces de un solo uso.

Feature 013 (data-model.md: `cuentas`, `sesiones_cuenta` y `tokens_cuenta`). Son independientes
de las cuentas del panel (`administradores`): un registro público nunca crea un administrador.
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

AHORA = func.now()
TALLAS = ("XS", "S", "M", "L", "XL", "XXL")
ESTADOS_CUENTA = ("activa", "suspendida", "baja")
# `invitacion`: cuenta creada desde el panel (feature 014, decisión P22, research R12).
PROPOSITOS = ("verificar_correo", "restablecer", "cambiar_correo", "invitacion")


def _lista(valores: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


class Cuenta(Base):
    __tablename__ = "cuentas"
    # El índice GIN de búsqueda (pg_trgm) solo está en la migración 0011: es una expresión.
    __table_args__ = (
        CheckConstraint("correo = lower(correo)", name="correo_minusculas"),
        CheckConstraint("correo = btrim(correo)", name="correo_sin_espacios"),
        CheckConstraint(f"talla_camiseta IN ({_lista(TALLAS)})", name="talla_camiseta_valida"),
        CheckConstraint(f"talla_sudadera IN ({_lista(TALLAS)})", name="talla_sudadera_valida"),
        CheckConstraint(f"estado IN ({_lista(ESTADOS_CUENTA)})", name="estado_valido"),
        CheckConstraint(
            "estado = 'baja' OR (length(btrim(nombre)) > 0 AND length(btrim(apellidos)) > 0)",
            name="nombre_obligatorio",
        ),
        CheckConstraint(
            "estado <> 'suspendida' OR suspendida_en IS NOT NULL", name="suspension_fechada"
        ),
        # Feature 014 (R12): las condiciones solo faltan en una cuenta invitada sin activar, que
        # no ha aceptado nada todavía.
        CheckConstraint(
            "(condiciones_version IS NULL) = (condiciones_aceptadas_en IS NULL)",
            name="condiciones_completas",
        ),
        CheckConstraint(
            "condiciones_aceptadas_en IS NOT NULL OR invitada_en IS NOT NULL",
            name="condiciones_o_invitada",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    correo: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    correo_verificado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hash_password: Mapped[str] = mapped_column(String(255), nullable=False)
    nombre: Mapped[str] = mapped_column(String(80), nullable=False)
    apellidos: Mapped[str] = mapped_column(String(120), nullable=False)
    telefono: Mapped[str | None] = mapped_column(String(25))
    talla_camiseta: Mapped[str | None] = mapped_column(String(3))
    talla_sudadera: Mapped[str | None] = mapped_column(String(3))
    acepta_comunicaciones: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    acepta_comunicaciones_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    visible_en_listados: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    visible_en_listados_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    condiciones_version: Mapped[str | None] = mapped_column(String(40))
    condiciones_aceptadas_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=AHORA
    )
    estado: Mapped[str] = mapped_column(String(12), nullable=False, server_default="activa")
    suspendida_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo_suspension: Mapped[str | None] = mapped_column(String(500))
    baja_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_cambiada_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    ultimo_acceso_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, index=True
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )
    # Feature 014 (P22): cuenta creada desde el panel para una persona que no se registra sola.
    invitada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invitada_por: Mapped[int | None] = mapped_column(
        ForeignKey("administradores.id", ondelete="SET NULL")
    )
    # Feature 015 (data-model `cuentas.stripe_customer_id`): cliente de Stripe creado la primera
    # vez que paga, sin datos personales en Stripe (research R5). La baja no lo borra.
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), unique=True)

    @property
    def verificada(self) -> bool:
        return self.correo_verificado_en is not None

    @property
    def invitacion_pendiente(self) -> bool:
        """Invitada y sin activar: no ha fijado contraseña ni aceptado las condiciones (R12)."""
        return self.condiciones_aceptadas_en is None


class SesionCuenta(Base):
    """Sesión de corredor: caducidad absoluta de 30 días (P19); solo se guardan huellas."""

    __tablename__ = "sesiones_cuenta"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    csrf_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    creada_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    expira_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    revocada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ultimo_uso_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )


class TokenCuenta(Base):
    """Enlace de un solo uso (research R5): verificación, restablecimiento o cambio de correo."""

    __tablename__ = "tokens_cuenta"
    __table_args__ = (
        CheckConstraint(f"proposito IN ({_lista(PROPOSITOS)})", name="proposito_valido"),
        CheckConstraint(
            "proposito <> 'cambiar_correo' OR dato IS NOT NULL", name="cambio_con_correo"
        ),
        Index("ix_tokens_cuenta_cuenta_proposito", "cuenta_id", "proposito"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="CASCADE"), nullable=False
    )
    proposito: Mapped[str] = mapped_column(String(20), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    dato: Mapped[str | None] = mapped_column(String(254))
    expira_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    usado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
