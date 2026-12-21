"""Pagos, avisos de Stripe e incidencias; cliente de Stripe de la cuenta (feature 015).

Crea tres tablas y amplía dos de features anteriores sin modificar datos (data-model.md):

- `cuentas`: `stripe_customer_id`, única y anulable;
- `anualidades`: la clave ajena `pago_id → pagos.id`. La columna, su unicidad y la CHECK
  `origen_coherente` ya existen desde la 0012; ninguna anualidad `stripe` existía antes.

El `downgrade` es completo: quita la clave ajena, la columna y las tres tablas. No hay datos que
transformar (research R4).

Revision ID: 0013_pagos
Revises: 0012_membresia
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0013_pagos"
down_revision: str | Sequence[str] | None = "0012_membresia"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AHORA = sa.text("now()")
ESTADOS_PAGO = (
    "'pendiente', 'procesando', 'pagado', 'fallido', 'expirado', 'cancelado', "
    "'reembolsado_parcial', 'reembolsado', 'disputado'"
)
FINALIDADES = "'cuota_alta', 'cuota_renovacion', 'pedido_articulo'"
FINALIDADES_CUOTA = "'cuota_alta', 'cuota_renovacion'"
COBRADOS = "'pagado', 'reembolsado_parcial', 'reembolsado', 'disputado'"
TIPOS_INCIDENCIA = (
    "'importe', 'moneda', 'plan', 'finalidad', 'titular', 'sesion', 'pago_desconocido', "
    "'entorno', 'cuenta_no_activa', 'pago_cerrado', 'concesion_fallida', 'duplicado'"
)


def _fecha(nombre: str, nula: bool = True, **kw) -> sa.Column:
    return sa.Column(nombre, sa.DateTime(timezone=True), nullable=nula, **kw)


def upgrade() -> None:
    op.create_table(
        "pagos",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("cuenta_id", sa.Integer(), nullable=False),
        sa.Column("socio_id", sa.Integer(), nullable=True),
        sa.Column("plan_id", sa.Integer(), nullable=True),
        sa.Column("finalidad", sa.String(length=20), nullable=False),
        sa.Column("renovacion", sa.String(length=10), nullable=True),
        sa.Column("importe_centimos", sa.Integer(), nullable=False),
        sa.Column("moneda", sa.String(length=3), server_default="EUR", nullable=False),
        sa.Column("cobrado_centimos", sa.Integer(), nullable=True),
        sa.Column("reembolsado_centimos", sa.Integer(), server_default="0", nullable=False),
        sa.Column("estado", sa.String(length=20), server_default="pendiente", nullable=False),
        sa.Column("proveedor", sa.String(length=10), server_default="stripe", nullable=False),
        sa.Column("modo_real", sa.Boolean(), nullable=False),
        sa.Column("stripe_price_id", sa.String(length=100), nullable=True),
        sa.Column("stripe_checkout_id", sa.String(length=255), nullable=True),
        sa.Column("checkout_url", sa.Text(), nullable=True),
        _fecha("checkout_expira_en"),
        sa.Column("stripe_payment_intent_id", sa.String(length=255), nullable=True),
        sa.Column("stripe_invoice_id", sa.String(length=255), nullable=True),
        sa.Column("clave_idempotencia", sa.String(length=100), nullable=False),
        _fecha("pagado_en"),
        sa.Column("motivo_fallo", sa.String(length=300), nullable=True),
        sa.Column("url_recibo", sa.Text(), nullable=True),
        _fecha("consultado_en"),
        _fecha("creado_en", False, server_default=AHORA),
        _fecha("actualizado_en", False, server_default=AHORA),
        sa.CheckConstraint(f"finalidad IN ({FINALIDADES})", name=op.f("ck_pagos_finalidad_valida")),
        sa.CheckConstraint(
            "renovacion IN ('manual', 'automatica')", name=op.f("ck_pagos_renovacion_valida")
        ),
        sa.CheckConstraint(f"estado IN ({ESTADOS_PAGO})", name=op.f("ck_pagos_estado_valido")),
        sa.CheckConstraint(
            "importe_centimos > 0 AND importe_centimos <= 100000000",
            name=op.f("ck_pagos_importe_valido"),
        ),
        sa.CheckConstraint("moneda = 'EUR'", name=op.f("ck_pagos_moneda_eur")),
        sa.CheckConstraint(
            "cobrado_centimos IS NULL OR cobrado_centimos >= 0",
            name=op.f("ck_pagos_cobrado_valido"),
        ),
        sa.CheckConstraint(
            "reembolsado_centimos >= 0", name=op.f("ck_pagos_reembolsado_no_negativo")
        ),
        sa.CheckConstraint("proveedor = 'stripe'", name=op.f("ck_pagos_proveedor_stripe")),
        sa.CheckConstraint(
            "checkout_url IS NULL OR checkout_url LIKE 'https://%'",
            name=op.f("ck_pagos_checkout_https"),
        ),
        sa.CheckConstraint(
            "url_recibo IS NULL OR url_recibo LIKE 'https://%'", name=op.f("ck_pagos_recibo_https")
        ),
        sa.CheckConstraint(
            f"finalidad NOT IN ({FINALIDADES_CUOTA})"
            " OR (plan_id IS NOT NULL AND renovacion IS NOT NULL)",
            name=op.f("ck_pagos_cuota_completa"),
        ),
        sa.CheckConstraint(
            f"estado NOT IN ({COBRADOS})"
            " OR (pagado_en IS NOT NULL AND cobrado_centimos IS NOT NULL)",
            name=op.f("ck_pagos_cobro_registrado"),
        ),
        sa.CheckConstraint(
            "reembolsado_centimos <= COALESCE(cobrado_centimos, 0)",
            name=op.f("ck_pagos_reembolso_acotado"),
        ),
        sa.ForeignKeyConstraint(
            ["cuenta_id"],
            ["cuentas.id"],
            name=op.f("fk_pagos_cuenta_id_cuentas"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["socio_id"], ["socios.id"], name=op.f("fk_pagos_socio_id_socios"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["planes_socio.id"],
            name=op.f("fk_pagos_plan_id_planes_socio"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pagos")),
        sa.UniqueConstraint("stripe_checkout_id", name=op.f("uq_pagos_stripe_checkout_id")),
        sa.UniqueConstraint(
            "stripe_payment_intent_id", name=op.f("uq_pagos_stripe_payment_intent_id")
        ),
        sa.UniqueConstraint("stripe_invoice_id", name=op.f("uq_pagos_stripe_invoice_id")),
        sa.UniqueConstraint("clave_idempotencia", name=op.f("uq_pagos_clave_idempotencia")),
    )
    # Como mucho un pago de cuota abierto por cuenta (FR-006, FR-007).
    op.create_index(
        "uq_pagos_cuota_abierta",
        "pagos",
        ["cuenta_id"],
        unique=True,
        postgresql_where=sa.text(
            f"estado IN ('pendiente', 'procesando') AND finalidad IN ({FINALIDADES_CUOTA})"
        ),
    )
    op.create_index(
        "ix_pagos_cuenta_id_creado_en",
        "pagos",
        ["cuenta_id", sa.text("creado_en DESC"), sa.text("id DESC")],
    )
    op.create_index("ix_pagos_estado_creado_en", "pagos", ["estado", "creado_en"])
    op.create_index(op.f("ix_pagos_pagado_en"), "pagos", ["pagado_en"])

    op.create_table(
        "eventos_stripe",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("stripe_event_id", sa.String(length=255), nullable=False),
        sa.Column("tipo", sa.String(length=100), nullable=False),
        sa.Column("objeto_id", sa.String(length=255), nullable=True),
        sa.Column("pago_id", sa.BigInteger(), nullable=True),
        sa.Column("modo_real", sa.Boolean(), nullable=False),
        sa.Column("estado", sa.String(length=12), server_default="recibido", nullable=False),
        sa.Column("intentos", sa.Integer(), server_default="0", nullable=False),
        sa.Column("ultimo_error", sa.String(length=300), nullable=True),
        _fecha("recibido_en", False, server_default=AHORA),
        _fecha("procesado_en"),
        sa.CheckConstraint(
            "estado IN ('recibido', 'procesado', 'ignorado', 'error')",
            name=op.f("ck_eventos_stripe_estado_valido"),
        ),
        sa.CheckConstraint("intentos >= 0", name=op.f("ck_eventos_stripe_intentos_no_negativos")),
        sa.CheckConstraint(
            "estado NOT IN ('procesado', 'ignorado') OR procesado_en IS NOT NULL",
            name=op.f("ck_eventos_stripe_procesado_con_fecha"),
        ),
        sa.ForeignKeyConstraint(
            ["pago_id"],
            ["pagos.id"],
            name=op.f("fk_eventos_stripe_pago_id_pagos"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eventos_stripe")),
        sa.UniqueConstraint("stripe_event_id", name=op.f("uq_eventos_stripe_stripe_event_id")),
    )
    op.create_index(op.f("ix_eventos_stripe_pago_id"), "eventos_stripe", ["pago_id"])
    op.create_index(
        "ix_eventos_stripe_estado_recibido_en", "eventos_stripe", ["estado", "recibido_en"]
    )

    op.create_table(
        "incidencias_pago",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("pago_id", sa.BigInteger(), nullable=True),
        sa.Column("cuenta_id", sa.Integer(), nullable=True),
        sa.Column("evento_id", sa.BigInteger(), nullable=True),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("detalle", sa.String(length=500), nullable=False),
        sa.Column(
            "datos",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("estado", sa.String(length=10), server_default="abierta", nullable=False),
        sa.Column("nota_resolucion", sa.String(length=500), nullable=True),
        sa.Column("resuelta_por", sa.Integer(), nullable=True),
        _fecha("resuelta_en"),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        _fecha("creado_en", False, server_default=AHORA),
        sa.CheckConstraint(
            f"tipo IN ({TIPOS_INCIDENCIA})", name=op.f("ck_incidencias_pago_tipo_valido")
        ),
        sa.CheckConstraint(
            "estado IN ('abierta', 'resuelta')", name=op.f("ck_incidencias_pago_estado_valido")
        ),
        sa.CheckConstraint(
            "nota_resolucion IS NULL OR length(btrim(nota_resolucion)) BETWEEN 3 AND 500",
            name=op.f("ck_incidencias_pago_nota_valida"),
        ),
        sa.CheckConstraint(
            "estado = 'abierta' OR (nota_resolucion IS NOT NULL AND resuelta_en IS NOT NULL)",
            name=op.f("ck_incidencias_pago_resolucion_completa"),
        ),
        sa.ForeignKeyConstraint(
            ["pago_id"],
            ["pagos.id"],
            name=op.f("fk_incidencias_pago_pago_id_pagos"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["cuenta_id"],
            ["cuentas.id"],
            name=op.f("fk_incidencias_pago_cuenta_id_cuentas"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["evento_id"],
            ["eventos_stripe.id"],
            name=op.f("fk_incidencias_pago_evento_id_eventos_stripe"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["resuelta_por"],
            ["administradores.id"],
            name=op.f("fk_incidencias_pago_resuelta_por_administradores"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_incidencias_pago")),
    )
    op.create_index(op.f("ix_incidencias_pago_pago_id"), "incidencias_pago", ["pago_id"])
    # Un aviso repetido no duplica la incidencia (FR-017).
    op.create_index(
        "uq_incidencias_pago_abierta",
        "incidencias_pago",
        ["pago_id", "tipo"],
        unique=True,
        postgresql_where=sa.text("estado = 'abierta' AND pago_id IS NOT NULL"),
    )
    op.create_index(
        "ix_incidencias_pago_estado_creado_en", "incidencias_pago", ["estado", "creado_en"]
    )

    op.add_column("cuentas", sa.Column("stripe_customer_id", sa.String(length=255), nullable=True))
    op.create_unique_constraint(
        op.f("uq_cuentas_stripe_customer_id"), "cuentas", ["stripe_customer_id"]
    )
    # Con la clave ajena, una anualidad `stripe` siempre apunta a un pago real (FR-026).
    op.create_foreign_key(
        op.f("fk_anualidades_pago_id_pagos"),
        "anualidades",
        "pagos",
        ["pago_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_anualidades_pago_id_pagos"), "anualidades", type_="foreignkey")
    op.drop_constraint(op.f("uq_cuentas_stripe_customer_id"), "cuentas", type_="unique")
    op.drop_column("cuentas", "stripe_customer_id")
    op.drop_index("ix_incidencias_pago_estado_creado_en", table_name="incidencias_pago")
    op.drop_index("uq_incidencias_pago_abierta", table_name="incidencias_pago")
    op.drop_index(op.f("ix_incidencias_pago_pago_id"), table_name="incidencias_pago")
    op.drop_table("incidencias_pago")
    op.drop_index("ix_eventos_stripe_estado_recibido_en", table_name="eventos_stripe")
    op.drop_index(op.f("ix_eventos_stripe_pago_id"), table_name="eventos_stripe")
    op.drop_table("eventos_stripe")
    op.drop_index(op.f("ix_pagos_pagado_en"), table_name="pagos")
    op.drop_index("ix_pagos_estado_creado_en", table_name="pagos")
    op.drop_index("ix_pagos_cuenta_id_creado_en", table_name="pagos")
    op.drop_index("uq_pagos_cuota_abierta", table_name="pagos")
    op.drop_table("pagos")
