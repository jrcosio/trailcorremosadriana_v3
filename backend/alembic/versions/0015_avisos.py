"""Avisos de la cuota y ajustes del área (feature 017).

Crea dos tablas, sin tocar ninguna existente (data-model.md):

- `avisos`: el histórico de lo que se comunica a cada persona sobre su cuota;
- `ajustes_area`: una sola fila, con los días de aviso que eligió el propietario (P31).

Los correos enviados antes de esta migración no se incorporan al histórico (spec, «Assumptions»).

Revision ID: 0015_avisos
Revises: 0014_suscripciones
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0015_avisos"
down_revision: str | Sequence[str] | None = "0014_suscripciones"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AHORA = sa.text("now()")
TIPOS = (
    "'alta', 'renovacion', 'vencimiento', 'proximo_cargo', 'caducada', 'cobro_fallido', "
    "'renovacion_activada', 'renovacion_desactivada', 'cuota_cambiada'"
)
MOTIVOS = (
    "'renovada', 'renovacion_desactivada', 'renovacion_activada', 'suspendido', "
    "'cuenta_no_activa', 'anualidad_revocada', 'cobro_resuelto', 'pago_en_revision', 'atrasado'"
)
RESTRICCIONES = {
    "tipo_valido": f"tipo IN ({TIPOS})",
    "estado_valido": "estado IN ('pendiente', 'enviado', 'fallido', 'omitido')",
    "motivo_valido": f"motivo_omision IN ({MOTIVOS})",
    "omision_completa": "(estado = 'omitido') = (motivo_omision IS NOT NULL)",
    "resolucion_completa": "(estado = 'pendiente') = (resuelto_en IS NULL)",
    "clave_o_reenvio": "reenvio = (clave IS NULL)",
    "dias_en_recordatorio": "(tipo IN ('vencimiento', 'proximo_cargo')) = (dias IS NOT NULL)",
    "dias_validos": "dias BETWEEN 0 AND 366",
    "referencia_presente": "num_nonnulls(anualidad_id, pago_id, suscripcion_id) > 0",
}


def _fecha(nombre: str, nula: bool = True, **kw) -> sa.Column:
    return sa.Column(nombre, sa.DateTime(timezone=True), nullable=nula, **kw)


def _ajena(columna: str, destino: str, al_borrar: str = "RESTRICT") -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [columna],
        [f"{destino}.id"],
        name=op.f(f"fk_avisos_{columna}_{destino}"),
        ondelete=al_borrar,
    )


def upgrade() -> None:
    op.create_table(
        "avisos",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("cuenta_id", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=25), nullable=False),
        sa.Column("dias", sa.SmallInteger(), nullable=True),
        sa.Column("anualidad_id", sa.Integer(), nullable=True),
        sa.Column("pago_id", sa.BigInteger(), nullable=True),
        sa.Column("suscripcion_id", sa.BigInteger(), nullable=True),
        sa.Column("clave", sa.String(length=120), nullable=True),
        sa.Column("reenvio", sa.Boolean(), server_default="false", nullable=False),
        _fecha("debido_en", False),
        sa.Column("estado", sa.String(length=10), server_default="pendiente", nullable=False),
        sa.Column("motivo_omision", sa.String(length=25), nullable=True),
        sa.Column("correo_id", sa.BigInteger(), nullable=True),
        _fecha("creado_en", False, server_default=AHORA),
        _fecha("resuelto_en"),
        *(
            sa.CheckConstraint(condicion, name=op.f(f"ck_avisos_{nombre}"))
            for nombre, condicion in RESTRICCIONES.items()
        ),
        _ajena("cuenta_id", "cuentas"),
        _ajena("anualidad_id", "anualidades"),
        _ajena("pago_id", "pagos"),
        _ajena("suscripcion_id", "suscripciones"),
        _ajena("correo_id", "correos", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_avisos")),
        sa.UniqueConstraint("clave", name=op.f("uq_avisos_clave")),
        sa.UniqueConstraint("correo_id", name=op.f("uq_avisos_correo_id")),
    )
    op.create_index("ix_avisos_estado_debido_en", "avisos", ["estado", "debido_en", "id"])
    for columna in ("cuenta_id", "anualidad_id"):
        op.create_index(op.f(f"ix_avisos_{columna}"), "avisos", [columna])

    op.create_table(
        "ajustes_area",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column(
            "dias_aviso",
            postgresql.ARRAY(sa.SmallInteger()),
            server_default=sa.text("'{30,7,1}'"),
            nullable=False,
        ),
        sa.Column("aviso_caducidad", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("horas_alerta", sa.SmallInteger(), server_default="3", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        _fecha("actualizado_en", False, server_default=AHORA),
        sa.CheckConstraint("id = 1", name=op.f("ck_ajustes_area_fila_unica")),
        sa.CheckConstraint(
            "cardinality(dias_aviso) <= 5 AND 1 <= ALL (dias_aviso) AND 90 >= ALL (dias_aviso)"
            " AND array_position(dias_aviso, NULL) IS NULL",
            name=op.f("ck_ajustes_area_dias_validos"),
        ),
        sa.CheckConstraint(
            "horas_alerta BETWEEN 2 AND 72", name=op.f("ck_ajustes_area_horas_validas")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ajustes_area")),
    )
    op.execute("INSERT INTO ajustes_area (id) VALUES (1)")


def downgrade() -> None:
    op.drop_table("ajustes_area")
    op.drop_table("avisos")
