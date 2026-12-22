"""Renovación automática de la cuota (feature 016, data-model.md).

`suscripciones` guarda una fila por contrato de renovación automática, también las que no se
terminaron o ya acabaron; `aceptaciones_renovacion`, cada consentimiento, y solo se inserta. Nada
se borra (BASE_COMUN §6). La base garantiza que una cuenta tiene como mucho una suscripción vigente
y una pendiente, aunque la lógica falle (FR-006).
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
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

AHORA = func.now()

SITUACIONES = ("pendiente", "vigente", "terminada", "descartada")
# Quién o qué la desactivó (data-model «Motivos»). Solo `persona` se puede deshacer (FR-024).
MOTIVOS_FIN = (
    "persona",
    "suspension",
    "cuenta_suspendida",
    "cambio_cuota",
    "reembolso",
    "revocacion",
    "baja",
    "impago",
    "sustituida",
    "duplicada",
    "stripe",
)
ORIGENES_ACEPTACION = ("web", "portal")


def _lista(valores: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


class Suscripcion(Base):
    """El acuerdo de cargo anual de una cuenta (data-model.md `suscripciones`)."""

    __tablename__ = "suscripciones"
    __table_args__ = (
        CheckConstraint(f"situacion IN ({_lista(SITUACIONES)})", name="situacion_valida"),
        CheckConstraint("importe_centimos > 0", name="importe_positivo"),
        CheckConstraint("moneda = 'EUR'", name="moneda_eur"),
        CheckConstraint(f"motivo_fin IN ({_lista(MOTIVOS_FIN)})", name="motivo_valido"),
        CheckConstraint(
            "checkout_url IS NULL OR checkout_url LIKE 'https://%'", name="checkout_https"
        ),
        CheckConstraint(
            "situacion <> 'vigente' OR stripe_subscription_id IS NOT NULL", name="vigente_vinculada"
        ),
        # Terminada o a punto de terminar: siempre con su motivo y su fecha.
        CheckConstraint(
            "(situacion <> 'terminada' AND NOT cancelar_al_final)"
            " OR (motivo_fin IS NOT NULL AND desactivada_en IS NOT NULL)",
            name="fin_completo",
        ),
        CheckConstraint(
            "NOT cancelacion_pendiente OR situacion = 'terminada'", name="cancelacion_coherente"
        ),
        Index(
            "uq_suscripciones_vigente",
            "cuenta_id",
            unique=True,
            postgresql_where=text("situacion = 'vigente'"),
        ),
        Index(
            "uq_suscripciones_pendiente",
            "cuenta_id",
            unique=True,
            postgresql_where=text("situacion = 'pendiente'"),
        ),
        Index(
            "ix_suscripciones_cancelacion_pendiente",
            "id",
            postgresql_where=text("cancelacion_pendiente"),
        ),
        Index("ix_suscripciones_situacion_periodo_fin", "situacion", "periodo_fin"),
        Index("ix_suscripciones_cuenta_id", "cuenta_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="RESTRICT"), nullable=False
    )
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("planes_socio.id", ondelete="RESTRICT"), nullable=False
    )
    situacion: Mapped[str] = mapped_column(String(12), nullable=False, server_default="pendiente")
    # Lo que la persona aceptó: un cambio posterior del plan no lo altera (P29).
    importe_centimos: Mapped[int] = mapped_column(Integer, nullable=False)
    moneda: Mapped[str] = mapped_column(String(3), nullable=False, server_default="EUR")
    stripe_price_id: Mapped[str] = mapped_column(String(100), nullable=False)
    modo_real: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # `suscripcion-<uuid>`, estable en todos los reintentos con Stripe.
    clave_idempotencia: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    # Fin de lo ya pagado (research R4); nulo si el primer cargo se hace al contratar.
    primer_cargo_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stripe_checkout_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    checkout_url: Mapped[str | None] = mapped_column(Text)
    checkout_expira_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    estado_stripe: Mapped[str | None] = mapped_column(String(30))
    # Fin del periodo que da Stripe: el próximo cargo, si sigue activa.
    periodo_fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelar_al_final: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    proximo_intento_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo_fin: Mapped[str | None] = mapped_column(String(20))
    desactivada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Falta confirmar la cancelación en Stripe: sobrevive a cualquier caída (research R9).
    cancelacion_pendiente: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    ultimo_error: Mapped[str | None] = mapped_column(String(300))
    # Última consulta pedida por la persona (como `pagos.consultado_en`).
    consultado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Cuándo se pidió a Stripe el último estado aplicado: uno anterior no lo pisa (research R5).
    sincronizada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )


class AceptacionRenovacion(Base):
    """Un consentimiento de cargo recurrente. Solo se inserta (FR-004, research R2)."""

    __tablename__ = "aceptaciones_renovacion"
    __table_args__ = (
        CheckConstraint("importe_centimos > 0", name="importe_positivo"),
        CheckConstraint("moneda = 'EUR'", name="moneda_eur"),
        CheckConstraint("periodicidad = 'anual'", name="periodicidad_anual"),
        CheckConstraint(f"origen IN ({_lista(ORIGENES_ACEPTACION)})", name="origen_valido"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    suscripcion_id: Mapped[int] = mapped_column(
        ForeignKey("suscripciones.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("planes_socio.id", ondelete="RESTRICT"), nullable=False
    )
    importe_centimos: Mapped[int] = mapped_column(Integer, nullable=False)
    moneda: Mapped[str] = mapped_column(String(3), nullable=False, server_default="EUR")
    periodicidad: Mapped[str] = mapped_column(String(10), nullable=False, server_default="anual")
    condiciones_version: Mapped[str] = mapped_column(String(40), nullable=False)
    origen: Mapped[str] = mapped_column(String(10), nullable=False, server_default="web")
    aceptada_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
