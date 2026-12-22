"""Suscripciones y aceptaciones de la renovación automática (feature 016).

Crea dos tablas y amplía dos de la 015 sin modificar datos (data-model.md):

- `pagos`: `suscripcion_id`, `disputa_estado` y `sincronizado_en`, las tres anulables, y la CHECK
  que exige suscripción en un cargo automático (en la 015 todos los pagos eran manuales);
- `incidencias_pago`: cinco tipos más.

El `downgrade` es completo. La CHECK anterior de los tipos vuelve como `NOT VALID`: las
incidencias de los tipos nuevos que ya existan se conservan, porque el historial no se borra.

Revision ID: 0014_suscripciones
Revises: 0013_pagos
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014_suscripciones"
down_revision: str | Sequence[str] | None = "0013_pagos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AHORA = sa.text("now()")
MOTIVOS_FIN = (
    "'persona', 'suspension', 'cuenta_suspendida', 'cambio_cuota', 'reembolso', 'revocacion', "
    "'baja', 'impago', 'sustituida', 'duplicada', 'stripe'"
)
TIPOS_015 = (
    "'importe', 'moneda', 'plan', 'finalidad', 'titular', 'sesion', 'pago_desconocido', "
    "'entorno', 'cuenta_no_activa', 'pago_cerrado', 'concesion_fallida', 'duplicado'"
)
TIPOS_016 = f"{TIPOS_015}, 'factura', 'cobro_fallido', 'reembolso', 'disputa', 'suscripcion'"


def _fecha(nombre: str, nula: bool = True, **kw) -> sa.Column:
    return sa.Column(nombre, sa.DateTime(timezone=True), nullable=nula, **kw)


def _ajena(tabla: str, columna: str, destino: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [columna],
        [f"{destino}.id"],
        name=op.f(f"fk_{tabla}_{columna}_{destino}"),
        ondelete="RESTRICT",
    )


def upgrade() -> None:
    op.create_table(
        "suscripciones",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("cuenta_id", sa.Integer(), nullable=False),
        sa.Column("plan_id", sa.Integer(), nullable=False),
        sa.Column("situacion", sa.String(length=12), server_default="pendiente", nullable=False),
        sa.Column("importe_centimos", sa.Integer(), nullable=False),
        sa.Column("moneda", sa.String(length=3), server_default="EUR", nullable=False),
        sa.Column("stripe_price_id", sa.String(length=100), nullable=False),
        sa.Column("modo_real", sa.Boolean(), nullable=False),
        sa.Column("clave_idempotencia", sa.String(length=100), nullable=False),
        _fecha("primer_cargo_en"),
        sa.Column("stripe_checkout_id", sa.String(length=255), nullable=True),
        sa.Column("checkout_url", sa.Text(), nullable=True),
        _fecha("checkout_expira_en"),
        sa.Column("stripe_subscription_id", sa.String(length=255), nullable=True),
        sa.Column("estado_stripe", sa.String(length=30), nullable=True),
        _fecha("periodo_fin"),
        sa.Column("cancelar_al_final", sa.Boolean(), server_default="false", nullable=False),
        _fecha("proximo_intento_en"),
        sa.Column("motivo_fin", sa.String(length=20), nullable=True),
        _fecha("desactivada_en"),
        sa.Column("cancelacion_pendiente", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("ultimo_error", sa.String(length=300), nullable=True),
        _fecha("consultado_en"),
        _fecha("sincronizada_en"),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        _fecha("creado_en", False, server_default=AHORA),
        _fecha("actualizado_en", False, server_default=AHORA),
        sa.CheckConstraint(
            "situacion IN ('pendiente', 'vigente', 'terminada', 'descartada')",
            name=op.f("ck_suscripciones_situacion_valida"),
        ),
        sa.CheckConstraint("importe_centimos > 0", name=op.f("ck_suscripciones_importe_positivo")),
        sa.CheckConstraint("moneda = 'EUR'", name=op.f("ck_suscripciones_moneda_eur")),
        sa.CheckConstraint(
            f"motivo_fin IN ({MOTIVOS_FIN})", name=op.f("ck_suscripciones_motivo_valido")
        ),
        sa.CheckConstraint(
            "checkout_url IS NULL OR checkout_url LIKE 'https://%'",
            name=op.f("ck_suscripciones_checkout_https"),
        ),
        sa.CheckConstraint(
            "situacion <> 'vigente' OR stripe_subscription_id IS NOT NULL",
            name=op.f("ck_suscripciones_vigente_vinculada"),
        ),
        sa.CheckConstraint(
            "(situacion <> 'terminada' AND NOT cancelar_al_final)"
            " OR (motivo_fin IS NOT NULL AND desactivada_en IS NOT NULL)",
            name=op.f("ck_suscripciones_fin_completo"),
        ),
        sa.CheckConstraint(
            "NOT cancelacion_pendiente OR situacion = 'terminada'",
            name=op.f("ck_suscripciones_cancelacion_coherente"),
        ),
        _ajena("suscripciones", "cuenta_id", "cuentas"),
        _ajena("suscripciones", "plan_id", "planes_socio"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_suscripciones")),
        sa.UniqueConstraint("clave_idempotencia", name=op.f("uq_suscripciones_clave_idempotencia")),
        sa.UniqueConstraint("stripe_checkout_id", name=op.f("uq_suscripciones_stripe_checkout_id")),
        sa.UniqueConstraint(
            "stripe_subscription_id", name=op.f("uq_suscripciones_stripe_subscription_id")
        ),
    )
    # Como mucho una vigente y una sin terminar por cuenta (FR-006).
    for situacion in ("vigente", "pendiente"):
        op.create_index(
            f"uq_suscripciones_{situacion}",
            "suscripciones",
            ["cuenta_id"],
            unique=True,
            postgresql_where=sa.text(f"situacion = '{situacion}'"),
        )
    op.create_index(
        "ix_suscripciones_cancelacion_pendiente",
        "suscripciones",
        ["id"],
        postgresql_where=sa.text("cancelacion_pendiente"),
    )
    op.create_index(
        "ix_suscripciones_situacion_periodo_fin", "suscripciones", ["situacion", "periodo_fin"]
    )
    op.create_index("ix_suscripciones_cuenta_id", "suscripciones", ["cuenta_id"])

    op.create_table(
        "aceptaciones_renovacion",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("cuenta_id", sa.Integer(), nullable=False),
        sa.Column("suscripcion_id", sa.BigInteger(), nullable=False),
        sa.Column("plan_id", sa.Integer(), nullable=False),
        sa.Column("importe_centimos", sa.Integer(), nullable=False),
        sa.Column("moneda", sa.String(length=3), server_default="EUR", nullable=False),
        sa.Column("periodicidad", sa.String(length=10), server_default="anual", nullable=False),
        sa.Column("condiciones_version", sa.String(length=40), nullable=False),
        sa.Column("origen", sa.String(length=10), server_default="web", nullable=False),
        _fecha("aceptada_en", False, server_default=AHORA),
        sa.CheckConstraint(
            "importe_centimos > 0", name=op.f("ck_aceptaciones_renovacion_importe_positivo")
        ),
        sa.CheckConstraint("moneda = 'EUR'", name=op.f("ck_aceptaciones_renovacion_moneda_eur")),
        sa.CheckConstraint(
            "periodicidad = 'anual'", name=op.f("ck_aceptaciones_renovacion_periodicidad_anual")
        ),
        sa.CheckConstraint(
            "origen IN ('web', 'portal')", name=op.f("ck_aceptaciones_renovacion_origen_valido")
        ),
        _ajena("aceptaciones_renovacion", "cuenta_id", "cuentas"),
        _ajena("aceptaciones_renovacion", "suscripcion_id", "suscripciones"),
        _ajena("aceptaciones_renovacion", "plan_id", "planes_socio"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_aceptaciones_renovacion")),
    )
    for columna in ("cuenta_id", "suscripcion_id"):
        op.create_index(
            op.f(f"ix_aceptaciones_renovacion_{columna}"), "aceptaciones_renovacion", [columna]
        )

    op.add_column("pagos", sa.Column("suscripcion_id", sa.BigInteger(), nullable=True))
    op.add_column("pagos", sa.Column("disputa_estado", sa.String(length=30), nullable=True))
    op.add_column("pagos", _fecha("sincronizado_en"))
    op.create_foreign_key(
        op.f("fk_pagos_suscripcion_id_suscripciones"),
        "pagos",
        "suscripciones",
        ["suscripcion_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(op.f("ix_pagos_suscripcion_id"), "pagos", ["suscripcion_id"])
    op.create_check_constraint(
        op.f("ck_pagos_automatica_con_suscripcion"),
        "pagos",
        "renovacion IS DISTINCT FROM 'automatica' OR suscripcion_id IS NOT NULL",
    )
    op.drop_constraint(op.f("ck_incidencias_pago_tipo_valido"), "incidencias_pago", type_="check")
    op.create_check_constraint(
        op.f("ck_incidencias_pago_tipo_valido"), "incidencias_pago", f"tipo IN ({TIPOS_016})"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_incidencias_pago_tipo_valido"), "incidencias_pago", type_="check")
    op.create_check_constraint(
        op.f("ck_incidencias_pago_tipo_valido"),
        "incidencias_pago",
        f"tipo IN ({TIPOS_015})",
        postgresql_not_valid=True,
    )
    op.drop_constraint(op.f("ck_pagos_automatica_con_suscripcion"), "pagos", type_="check")
    op.drop_index(op.f("ix_pagos_suscripcion_id"), table_name="pagos")
    op.drop_constraint(op.f("fk_pagos_suscripcion_id_suscripciones"), "pagos", type_="foreignkey")
    for columna in ("sincronizado_en", "disputa_estado", "suscripcion_id"):
        op.drop_column("pagos", columna)
    op.drop_table("aceptaciones_renovacion")
    op.drop_table("suscripciones")
