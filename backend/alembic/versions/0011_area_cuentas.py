"""Cuentas de corredor, sesiones, enlaces, cola de correo, procesos y auditoría (feature 013).

Solo aditiva: no toca ninguna tabla existente. El `downgrade` borra las seis tablas nuevas y
conserva la extensión `pg_trgm`, que no estorba y puede usarla otra cosa (data-model.md).

Revision ID: 0011_area_cuentas
Revises: 0010_reglamento_contacto
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0011_area_cuentas"
down_revision: str | Sequence[str] | None = "0010_reglamento_contacto"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AHORA = sa.text("now()")
JSON_VACIO = sa.text("'{}'::jsonb")
TALLAS = "'XS', 'S', 'M', 'L', 'XL', 'XXL'"


def upgrade() -> None:
    # Extensión de confianza en PostgreSQL 13+: la crea el dueño de la base (research R17).
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "cuentas",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("correo", sa.String(length=254), nullable=False),
        sa.Column("correo_verificado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hash_password", sa.String(length=255), nullable=False),
        sa.Column("nombre", sa.String(length=80), nullable=False),
        sa.Column("apellidos", sa.String(length=120), nullable=False),
        sa.Column("telefono", sa.String(length=25), nullable=True),
        sa.Column("talla_camiseta", sa.String(length=3), nullable=True),
        sa.Column("talla_sudadera", sa.String(length=3), nullable=True),
        sa.Column("acepta_comunicaciones", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("acepta_comunicaciones_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("visible_en_listados", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("visible_en_listados_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("condiciones_version", sa.String(length=40), nullable=False),
        sa.Column(
            "condiciones_aceptadas_en",
            sa.DateTime(timezone=True),
            server_default=AHORA,
            nullable=False,
        ),
        sa.Column("estado", sa.String(length=12), server_default="activa", nullable=False),
        sa.Column("suspendida_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motivo_suspension", sa.String(length=500), nullable=True),
        sa.Column("baja_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "password_cambiada_en", sa.DateTime(timezone=True), server_default=AHORA, nullable=False
        ),
        sa.Column("ultimo_acceso_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=AHORA, nullable=False),
        sa.Column(
            "actualizado_en", sa.DateTime(timezone=True), server_default=AHORA, nullable=False
        ),
        sa.CheckConstraint("correo = lower(correo)", name=op.f("ck_cuentas_correo_minusculas")),
        sa.CheckConstraint("correo = btrim(correo)", name=op.f("ck_cuentas_correo_sin_espacios")),
        sa.CheckConstraint(
            f"talla_camiseta IN ({TALLAS})", name=op.f("ck_cuentas_talla_camiseta_valida")
        ),
        sa.CheckConstraint(
            f"talla_sudadera IN ({TALLAS})", name=op.f("ck_cuentas_talla_sudadera_valida")
        ),
        sa.CheckConstraint(
            "estado IN ('activa', 'suspendida', 'baja')", name=op.f("ck_cuentas_estado_valido")
        ),
        sa.CheckConstraint(
            "estado = 'baja' OR (length(btrim(nombre)) > 0 AND length(btrim(apellidos)) > 0)",
            name=op.f("ck_cuentas_nombre_obligatorio"),
        ),
        sa.CheckConstraint(
            "estado <> 'suspendida' OR suspendida_en IS NOT NULL",
            name=op.f("ck_cuentas_suspension_fechada"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cuentas")),
        sa.UniqueConstraint("correo", name=op.f("uq_cuentas_correo")),
    )
    op.create_index(op.f("ix_cuentas_creado_en"), "cuentas", ["creado_en"])
    # Búsqueda del panel por nombre, apellidos o correo (FR-034, research R17).
    op.execute(
        "CREATE INDEX ix_cuentas_busqueda ON cuentas USING gin "
        "(lower(nombre || ' ' || apellidos || ' ' || correo) gin_trgm_ops)"
    )

    op.create_table(
        "sesiones_cuenta",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("cuenta_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("csrf_hash", sa.String(length=64), nullable=False),
        sa.Column("creada_en", sa.DateTime(timezone=True), server_default=AHORA, nullable=False),
        sa.Column("expira_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revocada_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "ultimo_uso_en", sa.DateTime(timezone=True), server_default=AHORA, nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["cuenta_id"],
            ["cuentas.id"],
            name=op.f("fk_sesiones_cuenta_cuenta_id_cuentas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sesiones_cuenta")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_sesiones_cuenta_token_hash")),
    )
    op.create_index(op.f("ix_sesiones_cuenta_cuenta_id"), "sesiones_cuenta", ["cuenta_id"])
    op.create_index(op.f("ix_sesiones_cuenta_expira_en"), "sesiones_cuenta", ["expira_en"])

    op.create_table(
        "tokens_cuenta",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("cuenta_id", sa.Integer(), nullable=False),
        sa.Column("proposito", sa.String(length=20), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("dato", sa.String(length=254), nullable=True),
        sa.Column("expira_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("usado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=AHORA, nullable=False),
        sa.CheckConstraint(
            "proposito IN ('verificar_correo', 'restablecer', 'cambiar_correo')",
            name=op.f("ck_tokens_cuenta_proposito_valido"),
        ),
        sa.CheckConstraint(
            "proposito <> 'cambiar_correo' OR dato IS NOT NULL",
            name=op.f("ck_tokens_cuenta_cambio_con_correo"),
        ),
        sa.ForeignKeyConstraint(
            ["cuenta_id"],
            ["cuentas.id"],
            name=op.f("fk_tokens_cuenta_cuenta_id_cuentas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tokens_cuenta")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_tokens_cuenta_token_hash")),
    )
    op.create_index(
        "ix_tokens_cuenta_cuenta_proposito", "tokens_cuenta", ["cuenta_id", "proposito"]
    )

    op.create_table(
        "correos",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("cuenta_id", sa.Integer(), nullable=True),
        sa.Column("destinatario", sa.String(length=254), nullable=False),
        sa.Column("plantilla", sa.String(length=40), nullable=False),
        sa.Column("datos", JSONB(), server_default=JSON_VACIO, nullable=False),
        sa.Column("clave_unica", sa.String(length=120), nullable=True),
        sa.Column("estado", sa.String(length=10), server_default="pendiente", nullable=False),
        sa.Column("intentos", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "disponible_en", sa.DateTime(timezone=True), server_default=AHORA, nullable=False
        ),
        sa.Column("reclamado_hasta", sa.DateTime(timezone=True), nullable=True),
        sa.Column("enviado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ultimo_error", sa.String(length=500), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=AHORA, nullable=False),
        sa.CheckConstraint(
            "estado IN ('pendiente', 'enviando', 'enviado', 'fallido', 'cancelado')",
            name=op.f("ck_correos_estado_valido"),
        ),
        sa.CheckConstraint("intentos >= 0", name=op.f("ck_correos_intentos_no_negativos")),
        sa.ForeignKeyConstraint(
            ["cuenta_id"],
            ["cuentas.id"],
            name=op.f("fk_correos_cuenta_id_cuentas"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_correos")),
        sa.UniqueConstraint("clave_unica", name=op.f("uq_correos_clave_unica")),
    )
    op.create_index(op.f("ix_correos_cuenta_id"), "correos", ["cuenta_id"])
    op.create_index(
        "ix_correos_pendientes",
        "correos",
        ["disponible_en"],
        postgresql_where=sa.text("estado = 'pendiente'"),
    )
    op.create_index(
        "ix_correos_enviando",
        "correos",
        ["reclamado_hasta"],
        postgresql_where=sa.text("estado = 'enviando'"),
    )

    op.create_table(
        "procesos",
        sa.Column("nombre", sa.String(length=40), nullable=False),
        sa.Column("ultimo_intento_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ultimo_exito_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ultimo_error", sa.String(length=500), nullable=True),
        sa.Column("detalle", JSONB(), server_default=JSON_VACIO, nullable=False),
        sa.PrimaryKeyConstraint("nombre", name=op.f("pk_procesos")),
    )

    op.create_table(
        "auditoria",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=AHORA, nullable=False),
        sa.Column("actor_tipo", sa.String(length=15), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("accion", sa.String(length=60), nullable=False),
        sa.Column("entidad", sa.String(length=40), nullable=False),
        sa.Column("entidad_id", sa.String(length=40), nullable=False),
        sa.Column("motivo", sa.String(length=500), nullable=True),
        sa.Column("datos", JSONB(), server_default=JSON_VACIO, nullable=False),
        sa.CheckConstraint(
            "actor_tipo IN ('administrador', 'cuenta', 'sistema')",
            name=op.f("ck_auditoria_actor_tipo_valido"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auditoria")),
    )
    op.create_index(op.f("ix_auditoria_creado_en"), "auditoria", ["creado_en"])
    op.create_index("ix_auditoria_entidad", "auditoria", ["entidad", "entidad_id"])


def downgrade() -> None:
    op.drop_table("auditoria")
    op.drop_table("procesos")
    op.drop_table("correos")
    op.drop_table("tokens_cuenta")
    op.drop_table("sesiones_cuenta")
    op.drop_table("cuentas")
