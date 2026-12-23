"""Pagos, avisos de Stripe e incidencias del Área Peñasagra.

Feature 015 (data-model.md: `pagos`, `eventos_stripe` e `incidencias_pago`). Nada de esto se
borra nunca (BASE_COMUN §6): la baja de una cuenta conserva su historial económico
(constitución VII). La base es la última garantía contra duplicados aunque la lógica falle
(research R4): un solo pago de cuota abierto por cuenta, referencias de Stripe únicas y un aviso
registrado una sola vez.
"""

from datetime import datetime
from typing import Any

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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

AHORA = func.now()

# Estados del pago (BASE_COMUN §3). Los tres últimos los usa la 016.
ESTADOS_PAGO = (
    "pendiente",
    "procesando",
    "pagado",
    "fallido",
    "expirado",
    "cancelado",
    "reembolsado_parcial",
    "reembolsado",
    "disputado",
)
# `pedido_articulo`, de la 022; `aportacion` queda reservada (BASE_COMUN §3).
FINALIDAD_PEDIDO = "pedido_articulo"
FINALIDADES_CUOTA = ("cuota_alta", "cuota_renovacion")
FINALIDADES = (*FINALIDADES_CUOTA, FINALIDAD_PEDIDO)
RENOVACIONES_PAGO = ("manual", "automatica")
# Un pago con el cobro aplicado: nunca vuelve a un estado sin cobro (FR-020).
ESTADOS_COBRADOS = ("pagado", "reembolsado_parcial", "reembolsado", "disputado")
# Abierto: pendiente de pago en Stripe (data-model «Valores derivados»; FR-030).
ESTADOS_ABIERTOS = ("pendiente", "procesando")
ESTADOS_CERRADOS_SIN_COBRO = ("fallido", "expirado", "cancelado")
IMPORTE_MAXIMO_CENTIMOS = 100_000_000

ESTADOS_EVENTO = ("recibido", "procesado", "ignorado", "error")
ESTADOS_INCIDENCIA = ("abierta", "resuelta")
TIPOS_INCIDENCIA = (
    "importe",
    "moneda",
    "plan",
    "finalidad",
    "titular",
    "sesion",
    "pago_desconocido",
    "entorno",
    "cuenta_no_activa",
    "pago_cerrado",
    "concesion_fallida",
    "duplicado",
    # Feature 016.
    "factura",
    "cobro_fallido",
    "reembolso",
    "disputa",
    "suscripcion",
)


def _lista(valores: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


class Pago(Base):
    """Una operación de cobro de una cuenta (data-model.md `pagos`)."""

    __tablename__ = "pagos"
    __table_args__ = (
        CheckConstraint(f"finalidad IN ({_lista(FINALIDADES)})", name="finalidad_valida"),
        CheckConstraint(f"renovacion IN ({_lista(RENOVACIONES_PAGO)})", name="renovacion_valida"),
        CheckConstraint(f"estado IN ({_lista(ESTADOS_PAGO)})", name="estado_valido"),
        CheckConstraint(
            f"importe_centimos > 0 AND importe_centimos <= {IMPORTE_MAXIMO_CENTIMOS}",
            name="importe_valido",
        ),
        CheckConstraint("moneda = 'EUR'", name="moneda_eur"),
        CheckConstraint("cobrado_centimos IS NULL OR cobrado_centimos >= 0", name="cobrado_valido"),
        CheckConstraint("reembolsado_centimos >= 0", name="reembolsado_no_negativo"),
        CheckConstraint("proveedor = 'stripe'", name="proveedor_stripe"),
        CheckConstraint(
            "checkout_url IS NULL OR checkout_url LIKE 'https://%'", name="checkout_https"
        ),
        CheckConstraint("url_recibo IS NULL OR url_recibo LIKE 'https://%'", name="recibo_https"),
        # Una cuota siempre lleva su modalidad y su renovación.
        CheckConstraint(
            f"finalidad NOT IN ({_lista(FINALIDADES_CUOTA)})"
            " OR (plan_id IS NOT NULL AND renovacion IS NOT NULL)",
            name="cuota_completa",
        ),
        # Feature 016: un cargo automático siempre sale de una suscripción aceptada.
        CheckConstraint(
            "renovacion IS DISTINCT FROM 'automatica' OR suscripcion_id IS NOT NULL",
            name="automatica_con_suscripcion",
        ),
        # Un pago cobrado tiene fecha e importe cobrado.
        CheckConstraint(
            f"estado NOT IN ({_lista(ESTADOS_COBRADOS)})"
            " OR (pagado_en IS NOT NULL AND cobrado_centimos IS NOT NULL)",
            name="cobro_registrado",
        ),
        CheckConstraint(
            "reembolsado_centimos <= COALESCE(cobrado_centimos, 0)", name="reembolso_acotado"
        ),
        # Como mucho un pago de cuota abierto por cuenta (FR-006, FR-007).
        Index(
            "uq_pagos_cuota_abierta",
            "cuenta_id",
            unique=True,
            postgresql_where=text(
                f"estado IN ({_lista(ESTADOS_ABIERTOS)})"
                f" AND finalidad IN ({_lista(FINALIDADES_CUOTA)})"
            ),
        ),
        Index(
            "ix_pagos_cuenta_id_creado_en",
            "cuenta_id",
            text("creado_en DESC"),
            text("id DESC"),
        ),
        Index("ix_pagos_estado_creado_en", "estado", "creado_en"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="RESTRICT"), nullable=False
    )
    # Se rellena al conceder la anualidad.
    socio_id: Mapped[int | None] = mapped_column(ForeignKey("socios.id", ondelete="RESTRICT"))
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("planes_socio.id", ondelete="RESTRICT"))
    # Feature 016: la renovación automática de la que sale el cargo.
    suscripcion_id: Mapped[int | None] = mapped_column(
        ForeignKey("suscripciones.id", ondelete="RESTRICT"), index=True
    )
    finalidad: Mapped[str] = mapped_column(String(20), nullable=False)
    renovacion: Mapped[str | None] = mapped_column(String(10))
    # Importe esperado, copiado del plan al iniciar: un cambio posterior del plan no lo altera.
    importe_centimos: Mapped[int] = mapped_column(Integer, nullable=False)
    moneda: Mapped[str] = mapped_column(String(3), nullable=False, server_default="EUR")
    # Lo que Stripe dice haber cobrado (`amount_total`).
    cobrado_centimos: Mapped[int | None] = mapped_column(Integer)
    reembolsado_centimos: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    estado: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pendiente")
    proveedor: Mapped[str] = mapped_column(String(10), nullable=False, server_default="stripe")
    # Entorno de Stripe al iniciar (research R3).
    modo_real: Mapped[bool] = mapped_column(Boolean, nullable=False)
    stripe_price_id: Mapped[str | None] = mapped_column(String(100))
    stripe_checkout_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    checkout_url: Mapped[str | None] = mapped_column(Text)
    checkout_expira_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    # Feature 016: la factura de un cargo automático. Una factura, un pago (FR-013).
    stripe_invoice_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    # `pago-<uuid>`, generada al insertar y estable en todos los reintentos (research R5).
    clave_idempotencia: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    pagado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    # Resumido y sin secretos (FR-053).
    motivo_fallo: Mapped[str | None] = mapped_column(String(300))
    url_recibo: Mapped[str | None] = mapped_column(Text)
    # Feature 016: el estado de la disputa, tal como lo da Stripe.
    disputa_estado: Mapped[str | None] = mapped_column(String(30))
    # Cuándo se pidió a Stripe el último reembolso o disputa aplicados: uno anterior no lo pisa.
    sincronizado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Última consulta a Stripe desde la página de resultado (research R10).
    consultado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )


class EventoStripe(Base):
    """Registro mínimo de cada aviso, sin el cuerpo, la firma ni datos del medio de pago (FR-015).

    Un aviso repetido no hace nada: `stripe_event_id` es único (FR-019).
    """

    __tablename__ = "eventos_stripe"
    __table_args__ = (
        CheckConstraint(f"estado IN ({_lista(ESTADOS_EVENTO)})", name="estado_valido"),
        CheckConstraint("intentos >= 0", name="intentos_no_negativos"),
        CheckConstraint(
            "estado NOT IN ('procesado', 'ignorado') OR procesado_en IS NOT NULL",
            name="procesado_con_fecha",
        ),
        Index("ix_eventos_stripe_estado_recibido_en", "estado", "recibido_en"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    stripe_event_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    tipo: Mapped[str] = mapped_column(String(100), nullable=False)
    objeto_id: Mapped[str | None] = mapped_column(String(255))
    pago_id: Mapped[int | None] = mapped_column(
        ForeignKey("pagos.id", ondelete="RESTRICT"), index=True
    )
    modo_real: Mapped[bool] = mapped_column(Boolean, nullable=False)
    estado: Mapped[str] = mapped_column(String(12), nullable=False, server_default="recibido")
    intentos: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    ultimo_error: Mapped[str | None] = mapped_column(String(300))
    recibido_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    procesado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IncidenciaPago(Base):
    """Discrepancia que revisa la administración. Resolverla no cambia el pago (FR-044)."""

    __tablename__ = "incidencias_pago"
    __table_args__ = (
        CheckConstraint(f"tipo IN ({_lista(TIPOS_INCIDENCIA)})", name="tipo_valido"),
        CheckConstraint(f"estado IN ({_lista(ESTADOS_INCIDENCIA)})", name="estado_valido"),
        CheckConstraint(
            "nota_resolucion IS NULL OR length(btrim(nota_resolucion)) BETWEEN 3 AND 500",
            name="nota_valida",
        ),
        CheckConstraint(
            "estado = 'abierta' OR (nota_resolucion IS NOT NULL AND resuelta_en IS NOT NULL)",
            name="resolucion_completa",
        ),
        # Un aviso repetido no duplica la incidencia (FR-017).
        Index(
            "uq_incidencias_pago_abierta",
            "pago_id",
            "tipo",
            unique=True,
            postgresql_where=text("estado = 'abierta' AND pago_id IS NOT NULL"),
        ),
        Index("ix_incidencias_pago_estado_creado_en", "estado", "creado_en"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    # Nulo si el aviso no corresponde a ningún pago.
    pago_id: Mapped[int | None] = mapped_column(
        ForeignKey("pagos.id", ondelete="RESTRICT"), index=True
    )
    cuenta_id: Mapped[int | None] = mapped_column(ForeignKey("cuentas.id", ondelete="RESTRICT"))
    evento_id: Mapped[int | None] = mapped_column(
        ForeignKey("eventos_stripe.id", ondelete="RESTRICT")
    )
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    # En español, sin datos personales ni secretos.
    detalle: Mapped[str] = mapped_column(String(500), nullable=False)
    # `esperado` y `recibido`, e identificadores de Stripe.
    datos: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    estado: Mapped[str] = mapped_column(String(10), nullable=False, server_default="abierta")
    nota_resolucion: Mapped[str | None] = mapped_column(String(500))
    resuelta_por: Mapped[int | None] = mapped_column(
        ForeignKey("administradores.id", ondelete="SET NULL")
    )
    resuelta_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
