"""Biblioteca de rutas (feature 021).

Crea la tabla `rutas` y añade dos columnas anulables a tablas del área (data-model.md):

- `quedadas.ruta_id`: de qué ruta partió una quedada;
- `archivos_privados.analisis`: distancia, desnivel y perfil calculados del track de una ruta.

No siembra nada ni cambia ninguna fila existente (FR-033).

Revision ID: 0019_rutas
Revises: 0018_quedadas
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0019_rutas"
down_revision: str | Sequence[str] | None = "0018_quedadas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AHORA = sa.text("now()")
RUTAS = {
    "un_solo_autor": "autor_cuenta_id IS NULL OR autor_admin_id IS NULL",
    "titulo_no_vacio": "length(titulo) >= 1",
    "descripcion_no_vacia": "length(descripcion) >= 1",
    "punto_salida_no_vacio": "length(punto_salida) >= 1",
    "distancia_valida": "distancia_km > 0 AND distancia_km <= 300",
    "desnivel_valido": "desnivel_m BETWEEN 0 AND 20000",
    "dificultad_valida": "dificultad IN ('baja', 'media', 'alta')",
    "wikiloc_valido": r"wikiloc_url ~* '^https://([a-z0-9-]+\.)*wikiloc\.com([/?#]|$)'",
    "estado_valido": "estado IN ('publicada', 'retirada')",
}


def _fecha(nombre: str) -> sa.Column:
    return sa.Column(nombre, sa.DateTime(timezone=True), nullable=False, server_default=AHORA)


def _texto(nombre: str, largo: int, nula: bool = False, **kw) -> sa.Column:
    return sa.Column(nombre, sa.String(length=largo), nullable=nula, **kw)


def _entero(nombre: str, nula: bool = False, **kw) -> sa.Column:
    return sa.Column(nombre, sa.Integer(), nullable=nula, **kw)


def _fk(columna: str, destino: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [columna],
        [f"{destino}.id"],
        name=op.f(f"fk_rutas_{columna}_{destino}"),
        ondelete="SET NULL",
    )


def upgrade() -> None:
    op.create_table(
        "rutas",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        _entero("autor_cuenta_id", True),
        _entero("autor_admin_id", True),
        _texto("titulo", 120),
        _texto("descripcion", 1000),
        _texto("punto_salida", 200),
        sa.Column("distancia_km", sa.Numeric(precision=5, scale=2), nullable=False),
        _entero("desnivel_m"),
        _texto("dificultad", 10),
        _texto("wikiloc_url", 300, True),
        sa.Column("gpx_id", sa.BigInteger(), nullable=True),
        _texto("estado", 10, server_default="publicada"),
        _entero("version", server_default="1"),
        _fecha("creado_en"),
        _fecha("actualizado_en"),
        *(
            sa.CheckConstraint(condicion, name=op.f(f"ck_rutas_{nombre}"))
            for nombre, condicion in RUTAS.items()
        ),
        _fk("autor_cuenta_id", "cuentas"),
        _fk("autor_admin_id", "administradores"),
        _fk("gpx_id", "archivos_privados"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rutas")),
        sa.UniqueConstraint("gpx_id", name=op.f("uq_rutas_gpx_id")),
    )
    op.create_index(op.f("ix_rutas_autor_cuenta_id"), "rutas", ["autor_cuenta_id"])

    op.add_column("quedadas", _entero("ruta_id", True))
    op.create_foreign_key(
        op.f("fk_quedadas_ruta_id_rutas"),
        "quedadas",
        "rutas",
        ["ruta_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_quedadas_ruta_id"), "quedadas", ["ruta_id"])
    op.add_column("archivos_privados", sa.Column("analisis", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    # Sueltos, `limpiar-privados` los borra con su objeto; borrar aquí la fila lo dejaría perdido.
    op.execute("UPDATE archivos_privados SET recurso_id = NULL WHERE recurso_tipo = 'ruta'")
    op.drop_column("archivos_privados", "analisis")
    op.drop_index(op.f("ix_quedadas_ruta_id"), table_name="quedadas")
    op.drop_constraint(op.f("fk_quedadas_ruta_id_rutas"), "quedadas", type_="foreignkey")
    op.drop_column("quedadas", "ruta_id")
    op.drop_table("rutas")
