"""Empresas colaboradoras del área y sus ventajas (feature 018).

Crea dos tablas, sin tocar ninguna existente (data-model.md):

- `fichas_colaborador`: lo que el área añade a un colaborador de la web;
- `ventajas`: los beneficios de cada empresa para los socios.

No siembra ninguna empresa ni ventaja: las pone la asociación (FR-035).

Revision ID: 0016_ventajas
Revises: 0015_avisos
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016_ventajas"
down_revision: str | Sequence[str] | None = "0015_avisos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AHORA = sa.text("now()")
RESTRICCIONES = {
    "tipo_beneficio_valido": "tipo_beneficio IN ('porcentaje', 'importe', 'regalo', 'condicion')",
    "titulo_obligatorio": "length(titulo) >= 1",
    "valor_obligatorio": "length(valor) >= 1",
    "condiciones_obligatorias": "length(condiciones) >= 1",
    "codigo_no_vacio": "length(codigo) >= 1",
    "fin_posterior": "fin > inicio",
    "orden_no_negativo": "orden >= 0",
}


def _fecha(nombre: str, nula: bool = False, **kw) -> sa.Column:
    return sa.Column(nombre, sa.DateTime(timezone=True), nullable=nula, **kw)


def _texto(nombre: str, largo: int, nula: bool = False, **kw) -> sa.Column:
    return sa.Column(nombre, sa.String(length=largo), nullable=nula, **kw)


def upgrade() -> None:
    op.create_table(
        "fichas_colaborador",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("entidad_id", sa.Integer(), nullable=False),
        _texto("descripcion", 1000, server_default=""),
        _texto("direccion", 200, server_default=""),
        _texto("contacto_correo", 254, True),
        _texto("contacto_telefono", 25, True),
        sa.Column("orden", sa.Integer(), server_default="0", nullable=False),
        sa.Column("habilitada", sa.Boolean(), server_default="false", nullable=False),
        _fecha("archivada_en", True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        _fecha("creado_en", server_default=AHORA),
        _fecha("actualizado_en", server_default=AHORA),
        sa.CheckConstraint("orden >= 0", name=op.f("ck_fichas_colaborador_orden_no_negativo")),
        sa.CheckConstraint(
            "archivada_en IS NULL OR NOT habilitada",
            name=op.f("ck_fichas_colaborador_archivada_sin_habilitar"),
        ),
        sa.ForeignKeyConstraint(
            ["entidad_id"],
            ["entidades.id"],
            name=op.f("fk_fichas_colaborador_entidad_id_entidades"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fichas_colaborador")),
        sa.UniqueConstraint("entidad_id", name=op.f("uq_fichas_colaborador_entidad_id")),
    )
    op.create_table(
        "ventajas",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("ficha_id", sa.Integer(), nullable=False),
        _texto("titulo", 120),
        _texto("descripcion", 1000, server_default=""),
        _texto("tipo_beneficio", 10),
        _texto("valor", 80),
        _texto("condiciones", 2000),
        _texto("codigo", 60, True),
        _texto("ambito", 120, True),
        _texto("imagen", 2200, True),
        sa.Column("plan_id", sa.Integer(), nullable=True),
        _fecha("inicio"),
        _fecha("fin", True),
        sa.Column("publicada", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("orden", sa.Integer(), server_default="0", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        _fecha("creado_en", server_default=AHORA),
        _fecha("actualizado_en", server_default=AHORA),
        *(
            sa.CheckConstraint(condicion, name=op.f(f"ck_ventajas_{nombre}"))
            for nombre, condicion in RESTRICCIONES.items()
        ),
        sa.ForeignKeyConstraint(
            ["ficha_id"],
            ["fichas_colaborador.id"],
            name=op.f("fk_ventajas_ficha_id_fichas_colaborador"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["planes_socio.id"],
            name=op.f("fk_ventajas_plan_id_planes_socio"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ventajas")),
    )
    op.create_index("ix_ventajas_ficha_id_orden", "ventajas", ["ficha_id", "orden"])


def downgrade() -> None:
    op.drop_table("ventajas")
    op.drop_table("fichas_colaborador")
