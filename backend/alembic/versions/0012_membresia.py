"""Planes, socios, anualidades, carnets y contadores; invitación de cuentas (feature 014).

Crea cinco tablas y la extensión `btree_gist`, y amplía dos tablas de la 013 sin modificar sus
datos (data-model.md):

- `tokens_cuenta`: el CHECK de propósito admite `invitacion`;
- `cuentas`: `invitada_en` e `invitada_por`, y las condiciones admiten nulo solo en una cuenta
  invitada sin activar (research R12).

El `downgrade` es completo. Antes de restaurar `NOT NULL` en las condiciones, las cuentas con la
invitación pendiente pasan a `suspendida`: así no pueden entrar ni recuperar la contraseña sin
haber aceptado nada. La extensión `btree_gist` se conserva, como `pg_trgm` en la 0011.

Revision ID: 0012_membresia
Revises: 0011_area_cuentas
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_membresia"
down_revision: str | Sequence[str] | None = "0011_area_cuentas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AHORA = sa.text("now()")
PROPOSITOS_013 = "'verificar_correo', 'restablecer', 'cambiar_correo'"
PROPOSITOS_014 = PROPOSITOS_013 + ", 'invitacion'"
MOTIVO_DOWNGRADE = "Invitación pendiente al deshacer la migración 0012."


def _fecha(nombre: str, nula: bool = True, **kw) -> sa.Column:
    return sa.Column(nombre, sa.DateTime(timezone=True), nullable=nula, **kw)


def upgrade() -> None:
    # Extensión de confianza en PostgreSQL 13+, como `pg_trgm` (research R5).
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    planes = op.create_table(
        "planes_socio",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("nombre", sa.String(length=60), nullable=False),
        sa.Column("descripcion", sa.String(length=1000), server_default="", nullable=False),
        sa.Column("importe_centimos", sa.Integer(), nullable=True),
        sa.Column("moneda", sa.String(length=3), server_default="EUR", nullable=False),
        sa.Column("visible", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("renovacion_manual", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("renovacion_automatica", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("stripe_price_unico", sa.String(length=100), nullable=True),
        sa.Column("stripe_price_recurrente", sa.String(length=100), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        _fecha("creado_en", False, server_default=AHORA),
        _fecha("actualizado_en", False, server_default=AHORA),
        sa.CheckConstraint(
            "codigo IN ('base', 'colaborador')", name=op.f("ck_planes_socio_codigo_valido")
        ),
        sa.CheckConstraint(
            "length(btrim(nombre)) > 0", name=op.f("ck_planes_socio_nombre_obligatorio")
        ),
        sa.CheckConstraint(
            "importe_centimos IS NULL OR importe_centimos > 0",
            name=op.f("ck_planes_socio_importe_positivo"),
        ),
        sa.CheckConstraint("moneda = 'EUR'", name=op.f("ck_planes_socio_moneda_eur")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_planes_socio")),
        sa.UniqueConstraint("codigo", name=op.f("uq_planes_socio_codigo")),
    )
    # Siembra sin importe ni descripción: la asociación los fija desde el panel (FR-037, FR-023).
    op.bulk_insert(
        planes,
        [{"codigo": "base", "nombre": "Base"}, {"codigo": "colaborador", "nombre": "Colaborador"}],
    )

    op.create_table(
        "socios",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("cuenta_id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("plan_id", sa.Integer(), nullable=False),
        sa.Column("renovacion", sa.String(length=10), server_default="manual", nullable=False),
        _fecha("suspendido_en"),
        sa.Column("motivo_suspension", sa.String(length=500), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        _fecha("creado_en", False, server_default=AHORA),
        _fecha("actualizado_en", False, server_default=AHORA),
        sa.CheckConstraint("numero > 0", name=op.f("ck_socios_numero_positivo")),
        sa.CheckConstraint(
            "renovacion IN ('manual', 'automatica')", name=op.f("ck_socios_renovacion_valida")
        ),
        sa.CheckConstraint(
            "(suspendido_en IS NULL) = (motivo_suspension IS NULL)",
            name=op.f("ck_socios_suspension_completa"),
        ),
        sa.ForeignKeyConstraint(
            ["cuenta_id"],
            ["cuentas.id"],
            name=op.f("fk_socios_cuenta_id_cuentas"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["planes_socio.id"],
            name=op.f("fk_socios_plan_id_planes_socio"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_socios")),
        sa.UniqueConstraint("cuenta_id", name=op.f("uq_socios_cuenta_id")),
        sa.UniqueConstraint("numero", name=op.f("uq_socios_numero")),
    )
    op.create_index(op.f("ix_socios_creado_en"), "socios", ["creado_en"])

    op.create_table(
        "anualidades",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("socio_id", sa.Integer(), nullable=False),
        sa.Column("plan_id", sa.Integer(), nullable=False),
        _fecha("inicio", False),
        _fecha("fin", False),
        sa.Column("origen", sa.String(length=10), nullable=False),
        sa.Column("medio", sa.String(length=15), nullable=True),
        sa.Column("importe_centimos", sa.Integer(), nullable=False),
        sa.Column("moneda", sa.String(length=3), server_default="EUR", nullable=False),
        sa.Column("motivo", sa.String(length=500), nullable=True),
        sa.Column("cobrado_el", sa.Date(), nullable=True),
        sa.Column("registrada_por", sa.Integer(), nullable=True),
        sa.Column("pago_id", sa.BigInteger(), nullable=True),
        _fecha("revocada_en"),
        sa.Column("motivo_revocacion", sa.String(length=500), nullable=True),
        sa.Column("revocada_por", sa.Integer(), nullable=True),
        _fecha("creado_en", False, server_default=AHORA),
        sa.CheckConstraint("fin > inicio", name=op.f("ck_anualidades_fin_posterior")),
        sa.CheckConstraint(
            "origen IN ('stripe', 'manual', 'cortesia')", name=op.f("ck_anualidades_origen_valido")
        ),
        sa.CheckConstraint(
            "medio IN ('efectivo', 'bizum', 'transferencia')",
            name=op.f("ck_anualidades_medio_valido"),
        ),
        sa.CheckConstraint(
            "importe_centimos >= 0", name=op.f("ck_anualidades_importe_no_negativo")
        ),
        sa.CheckConstraint("moneda = 'EUR'", name=op.f("ck_anualidades_moneda_eur")),
        # Alta manual o de cortesía (P15, research R16): nunca un pago de Stripe.
        sa.CheckConstraint(
            "(origen = 'manual' AND medio IS NOT NULL AND importe_centimos > 0"
            " AND motivo IS NOT NULL AND pago_id IS NULL)"
            " OR (origen = 'cortesia' AND medio IS NULL AND importe_centimos = 0"
            " AND motivo IS NOT NULL AND cobrado_el IS NULL AND pago_id IS NULL)"
            " OR (origen = 'stripe' AND medio IS NULL AND cobrado_el IS NULL"
            " AND pago_id IS NOT NULL)",
            name=op.f("ck_anualidades_origen_coherente"),
        ),
        sa.CheckConstraint(
            "(revocada_en IS NULL) = (motivo_revocacion IS NULL)",
            name=op.f("ck_anualidades_revocacion_completa"),
        ),
        sa.ForeignKeyConstraint(
            ["socio_id"],
            ["socios.id"],
            name=op.f("fk_anualidades_socio_id_socios"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["planes_socio.id"],
            name=op.f("fk_anualidades_plan_id_planes_socio"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["registrada_por"],
            ["administradores.id"],
            name=op.f("fk_anualidades_registrada_por_administradores"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["revocada_por"],
            ["administradores.id"],
            name=op.f("fk_anualidades_revocada_por_administradores"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_anualidades")),
        sa.UniqueConstraint("pago_id", name=op.f("uq_anualidades_pago_id")),
    )
    # Sin solapes entre las no revocadas de un socio, también con escrituras simultáneas (R5).
    op.execute(
        "ALTER TABLE anualidades ADD CONSTRAINT ex_anualidades_sin_solape "
        "EXCLUDE USING gist (socio_id WITH =, tstzrange(inicio, fin, '[)') WITH &&) "
        "WHERE (revocada_en IS NULL)"
    )
    op.create_index(op.f("ix_anualidades_socio_id"), "anualidades", ["socio_id"])
    op.create_index(op.f("ix_anualidades_creado_en"), "anualidades", ["creado_en"])

    op.create_table(
        "carnets",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("socio_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        _fecha("creado_en", False, server_default=AHORA),
        _fecha("revocado_en"),
        sa.ForeignKeyConstraint(
            ["socio_id"],
            ["socios.id"],
            name=op.f("fk_carnets_socio_id_socios"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_carnets")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_carnets_token_hash")),
    )
    # Como mucho un carnet vigente por socio (FR-017).
    op.create_index(
        "uq_carnets_vigente",
        "carnets",
        ["socio_id"],
        unique=True,
        postgresql_where=sa.text("revocado_en IS NULL"),
    )

    contadores = op.create_table(
        "contadores",
        sa.Column("nombre", sa.String(length=40), nullable=False),
        sa.Column("valor", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint("valor >= 0", name=op.f("ck_contadores_valor_no_negativo")),
        sa.PrimaryKeyConstraint("nombre", name=op.f("pk_contadores")),
    )
    # Numeración desde 0001 sin socios previos (P16).
    op.bulk_insert(contadores, [{"nombre": "socios", "valor": 0}])

    # ── Cambios en tablas de la 013 (sin modificar datos) ─────────────────────────────────
    op.drop_constraint(op.f("ck_tokens_cuenta_proposito_valido"), "tokens_cuenta", type_="check")
    op.create_check_constraint(
        op.f("ck_tokens_cuenta_proposito_valido"),
        "tokens_cuenta",
        f"proposito IN ({PROPOSITOS_014})",
    )

    op.add_column("cuentas", _fecha("invitada_en"))
    op.add_column("cuentas", sa.Column("invitada_por", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_cuentas_invitada_por_administradores"),
        "cuentas",
        "administradores",
        ["invitada_por"],
        ["id"],
        ondelete="SET NULL",
    )
    op.alter_column("cuentas", "condiciones_version", nullable=True)
    op.alter_column("cuentas", "condiciones_aceptadas_en", nullable=True)
    op.create_check_constraint(
        op.f("ck_cuentas_condiciones_completas"),
        "cuentas",
        "(condiciones_version IS NULL) = (condiciones_aceptadas_en IS NULL)",
    )
    op.create_check_constraint(
        op.f("ck_cuentas_condiciones_o_invitada"),
        "cuentas",
        "condiciones_aceptadas_en IS NOT NULL OR invitada_en IS NOT NULL",
    )


def downgrade() -> None:
    # Enlaces de invitación fuera antes de restaurar el CHECK de la 013.
    op.execute("DELETE FROM tokens_cuenta WHERE proposito = 'invitacion'")
    op.drop_constraint(op.f("ck_tokens_cuenta_proposito_valido"), "tokens_cuenta", type_="check")
    op.create_check_constraint(
        op.f("ck_tokens_cuenta_proposito_valido"),
        "tokens_cuenta",
        f"proposito IN ({PROPOSITOS_013})",
    )

    # Invitaciones pendientes: suspendidas, con unas condiciones «pendientes» como las del
    # registro sin versión configurada, para poder restaurar `NOT NULL` (research R12).
    op.execute(
        sa.text(
            "UPDATE cuentas SET "
            "estado = CASE WHEN estado = 'activa' THEN 'suspendida' ELSE estado END, "
            "suspendida_en = CASE WHEN estado = 'activa' THEN now() ELSE suspendida_en END, "
            "motivo_suspension = CASE WHEN estado = 'activa' THEN :motivo "
            "ELSE motivo_suspension END, "
            "condiciones_version = 'pendiente', condiciones_aceptadas_en = creado_en "
            "WHERE condiciones_aceptadas_en IS NULL"
        ).bindparams(motivo=MOTIVO_DOWNGRADE)
    )
    op.drop_constraint(op.f("ck_cuentas_condiciones_o_invitada"), "cuentas", type_="check")
    op.drop_constraint(op.f("ck_cuentas_condiciones_completas"), "cuentas", type_="check")
    op.alter_column("cuentas", "condiciones_aceptadas_en", nullable=False)
    op.alter_column("cuentas", "condiciones_version", nullable=False)
    op.drop_constraint(
        op.f("fk_cuentas_invitada_por_administradores"), "cuentas", type_="foreignkey"
    )
    op.drop_column("cuentas", "invitada_por")
    op.drop_column("cuentas", "invitada_en")

    op.drop_table("contadores")
    op.drop_table("carnets")
    op.drop_table("anualidades")
    op.drop_table("socios")
    op.drop_table("planes_socio")
