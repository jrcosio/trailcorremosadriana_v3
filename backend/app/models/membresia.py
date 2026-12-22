"""Planes, socios, anualidades, carnets y contadores del Área Peñasagra.

Feature 014 (data-model.md). El estado de la membresía no se guarda: se calcula en cada
petición a partir de las anualidades no revocadas y de la suspensión del socio (research R1).
"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

AHORA = func.now()
CODIGOS_PLAN = ("base", "colaborador")
RENOVACIONES = ("manual", "automatica")
ORIGENES = ("stripe", "manual", "cortesia")
MEDIOS = ("efectivo", "bizum", "transferencia")


def _lista(valores: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


class PlanSocio(Base):
    """Modalidad de socio (Base o Colaborador). La migración siembra las dos (FR-037)."""

    __tablename__ = "planes_socio"
    __table_args__ = (
        CheckConstraint(f"codigo IN ({_lista(CODIGOS_PLAN)})", name="codigo_valido"),
        CheckConstraint("length(btrim(nombre)) > 0", name="nombre_obligatorio"),
        CheckConstraint(
            "importe_centimos IS NULL OR importe_centimos > 0", name="importe_positivo"
        ),
        CheckConstraint("moneda = 'EUR'", name="moneda_eur"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    nombre: Mapped[str] = mapped_column(String(60), nullable=False)
    descripcion: Mapped[str] = mapped_column(String(1000), nullable=False, server_default="")
    # Nulo = «Importe pendiente de aprobación» (constitución VI: no se inventan cuotas).
    importe_centimos: Mapped[int | None] = mapped_column(Integer)
    moneda: Mapped[str] = mapped_column(String(3), nullable=False, server_default="EUR")
    visible: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    renovacion_manual: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    # No editables hasta las features 015 y 016 (FR-038).
    renovacion_automatica: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    stripe_price_unico: Mapped[str | None] = mapped_column(String(100))
    stripe_price_recurrente: Mapped[str | None] = mapped_column(String(100))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )


class Socio(Base):
    """La condición de socio de una cuenta: nace con su primera anualidad y nunca se borra."""

    __tablename__ = "socios"
    __table_args__ = (
        CheckConstraint("numero > 0", name="numero_positivo"),
        CheckConstraint(f"renovacion IN ({_lista(RENOVACIONES)})", name="renovacion_valida"),
        CheckConstraint(
            "(suspendido_en IS NULL) = (motivo_suspension IS NULL)", name="suspension_completa"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    # Correlativo desde 1 y sin huecos (P16, research R4); nunca se actualiza.
    numero: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    # Modalidad de la última anualidad concedida: la que se propone al renovar.
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("planes_socio.id", ondelete="RESTRICT"), nullable=False
    )
    renovacion: Mapped[str] = mapped_column(String(10), nullable=False, server_default="manual")
    # Suspensión de la membresía, distinta de la de la cuenta (research R6).
    suspendido_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo_suspension: Mapped[str | None] = mapped_column(String(500))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, index=True
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )


class Anualidad(Base):
    """Periodo de doce meses `[inicio, fin)`. Nunca se borra ni se edita: solo se revoca."""

    __tablename__ = "anualidades"
    __table_args__ = (
        CheckConstraint("fin > inicio", name="fin_posterior"),
        CheckConstraint(f"origen IN ({_lista(ORIGENES)})", name="origen_valido"),
        CheckConstraint(f"medio IN ({_lista(MEDIOS)})", name="medio_valido"),
        CheckConstraint("importe_centimos >= 0", name="importe_no_negativo"),
        CheckConstraint("moneda = 'EUR'", name="moneda_eur"),
        # Alta manual o de cortesía (P15): origen propio, nunca un pago de Stripe (R16).
        CheckConstraint(
            "(origen = 'manual' AND medio IS NOT NULL AND importe_centimos > 0"
            " AND motivo IS NOT NULL AND pago_id IS NULL)"
            " OR (origen = 'cortesia' AND medio IS NULL AND importe_centimos = 0"
            " AND motivo IS NOT NULL AND cobrado_el IS NULL AND pago_id IS NULL)"
            " OR (origen = 'stripe' AND medio IS NULL AND cobrado_el IS NULL"
            " AND pago_id IS NOT NULL)",
            name="origen_coherente",
        ),
        CheckConstraint(
            "(revocada_en IS NULL) = (motivo_revocacion IS NULL)", name="revocacion_completa"
        ),
        # Sin solapes entre las no revocadas de un socio, también con escrituras simultáneas (R5).
        ExcludeConstraint(
            ("socio_id", "="),
            (text("tstzrange(inicio, fin, '[)')"), "&&"),
            name="ex_anualidades_sin_solape",
            using="gist",
            where=text("revocada_en IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    socio_id: Mapped[int] = mapped_column(
        ForeignKey("socios.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("planes_socio.id", ondelete="RESTRICT"), nullable=False
    )
    inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fin: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    origen: Mapped[str] = mapped_column(String(10), nullable=False)
    medio: Mapped[str | None] = mapped_column(String(15))
    # Copia del importe cobrado: cambiar el plan no la altera (FR-039).
    importe_centimos: Mapped[int] = mapped_column(Integer, nullable=False)
    moneda: Mapped[str] = mapped_column(String(3), nullable=False, server_default="EUR")
    motivo: Mapped[str | None] = mapped_column(String(500))
    # Fecha real del cobro, solo informativa (P23).
    cobrado_el: Mapped[date | None] = mapped_column(Date)
    registrada_por: Mapped[int | None] = mapped_column(
        ForeignKey("administradores.id", ondelete="SET NULL")
    )
    # Único: un pago no origina dos anualidades (FR-008). Feature 015: clave ajena a `pagos`
    # (data-model `fk_anualidades_pago_id_pagos`, FR-026).
    pago_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("pagos.id", ondelete="RESTRICT"), unique=True
    )
    revocada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo_revocacion: Mapped[str | None] = mapped_column(String(500))
    revocada_por: Mapped[int | None] = mapped_column(
        ForeignKey("administradores.id", ondelete="SET NULL")
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, index=True
    )


class Carnet(Base):
    """Credencial del socio. El token se deriva con HMAC; aquí solo está su huella (R8)."""

    __tablename__ = "carnets"
    __table_args__ = (
        # Como mucho un carnet vigente por socio (FR-017).
        Index(
            "uq_carnets_vigente",
            "socio_id",
            unique=True,
            postgresql_where=text("revocado_en IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    socio_id: Mapped[int] = mapped_column(
        ForeignKey("socios.id", ondelete="RESTRICT"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    revocado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Contador(Base):
    """Último número asignado. Se incrementa en la transacción de la concesión (R4)."""

    __tablename__ = "contadores"
    __table_args__ = (CheckConstraint("valor >= 0", name="valor_no_negativo"),)

    nombre: Mapped[str] = mapped_column(String(40), primary_key=True)
    valor: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
