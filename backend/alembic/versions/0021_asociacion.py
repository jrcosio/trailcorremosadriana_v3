"""Boletín, documentos y transparencia de la asociación (feature 023).

Crea `publicaciones` y `partidas_ejercicio` (data-model.md). No cambia ninguna tabla ni fila
existente (`archivos_privados` ya admite el recurso `publicacion` desde la 020) y no siembra ningún
documento ni importe (FR-036).

Revision ID: 0021_asociacion
Revises: 0020_articulos
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021_asociacion"
down_revision: str | Sequence[str] | None = "0020_articulos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AHORA = sa.text("now()")
PUBLICACIONES = {
    "tipo_valido": "tipo IN ('boletin', 'documento', 'resumen_economico')",
    "categoria_valida": (
        "categoria IS NULL OR (tipo = 'documento' AND categoria IN"
        " ('estatutos', 'acta', 'convocatoria', 'memoria', 'otro'))"
    ),
    "ejercicio_valido": "ejercicio BETWEEN 2000 AND 2100",
    "titulo_no_vacio": "length(titulo) >= 1",
    "cuerpo_maximo": "length(cuerpo) <= 50000",
    "foto_en_boletin": "foto_id IS NULL OR tipo = 'boletin'",
    "audiencia_valida": "audiencia IN ('socios', 'cuentas')",
    "estado_valido": "estado IN ('borrador', 'publicada', 'retirada')",
    "publicada_con_fecha": "(estado = 'borrador') = (publicada_en IS NULL)",
    "retirada_con_motivo": (
        "(estado = 'retirada') = (retirada_en IS NOT NULL)"
        " AND (retirada_en IS NULL) = (motivo_retirada IS NULL)"
    ),
    "completa": (
        "estado <> 'publicada'"
        " OR (tipo = 'boletin' AND ejercicio IS NOT NULL AND length(cuerpo) > 0)"
        " OR (tipo = 'documento' AND categoria IS NOT NULL)"
        " OR (tipo = 'resumen_economico' AND ejercicio IS NOT NULL)"
    ),
}
PARTIDAS = {
    "concepto_no_vacio": "length(concepto) >= 1",
    "importe_valido": "importe_centimos BETWEEN 0 AND 1000000000",
    "orden_no_negativo": "orden >= 0",
}


def _fecha(nombre: str, nula: bool = False) -> sa.Column:
    defecto = None if nula else AHORA
    return sa.Column(nombre, sa.DateTime(timezone=True), nullable=nula, server_default=defecto)


def _texto(nombre: str, largo: int | None, nula: bool = False, **kw) -> sa.Column:
    tipo = sa.Text() if largo is None else sa.String(length=largo)
    return sa.Column(nombre, tipo, nullable=nula, **kw)


def _entero(nombre: str, nula: bool = False, **kw) -> sa.Column:
    return sa.Column(nombre, sa.Integer(), nullable=nula, **kw)


def _reglas(tabla: str, reglas: dict[str, str]) -> list[sa.CheckConstraint]:
    return [sa.CheckConstraint(c, name=op.f(f"ck_{tabla}_{n}")) for n, c in reglas.items()]


def _fk(tabla: str, columna: str, destino: str, al_borrar: str) -> sa.ForeignKeyConstraint:
    nombre = op.f(f"fk_{tabla}_{columna}_{destino}")
    return sa.ForeignKeyConstraint([columna], [f"{destino}.id"], name=nombre, ondelete=al_borrar)


def upgrade() -> None:
    op.create_table(
        "publicaciones",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        _texto("tipo", 20),
        _texto("categoria", 20, True),
        _entero("ejercicio", True),
        _texto("titulo", 200),
        sa.Column("fecha", sa.Date(), nullable=False),
        _texto("extracto", 500, server_default=""),
        _texto("cuerpo", None, server_default=""),
        sa.Column("foto_id", sa.BigInteger(), nullable=True),
        _texto("foto_alt", 200, server_default=""),
        sa.Column("adjunto_id", sa.BigInteger(), nullable=True),
        _texto("audiencia", 10, server_default="socios"),
        _texto("estado", 10, server_default="borrador"),
        _fecha("publicada_en", True),
        _fecha("retirada_en", True),
        _texto("motivo_retirada", 500, True),
        _entero("autor_id", True),
        _entero("version", server_default="1"),
        _fecha("creado_en"),
        _fecha("actualizado_en"),
        *_reglas("publicaciones", PUBLICACIONES),
        _fk("publicaciones", "foto_id", "archivos_privados", "SET NULL"),
        _fk("publicaciones", "adjunto_id", "archivos_privados", "SET NULL"),
        _fk("publicaciones", "autor_id", "administradores", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_publicaciones")),
        sa.UniqueConstraint("foto_id", name=op.f("uq_publicaciones_foto_id")),
        sa.UniqueConstraint("adjunto_id", name=op.f("uq_publicaciones_adjunto_id")),
    )
    op.create_index(
        "ix_publicaciones_estado_tipo_fecha", "publicaciones", ["estado", "tipo", "fecha"]
    )
    op.create_index("ix_publicaciones_ejercicio", "publicaciones", ["ejercicio"])
    op.create_index(
        "uq_publicaciones_resumen_publicado",
        "publicaciones",
        ["ejercicio"],
        unique=True,
        postgresql_where=sa.text("tipo = 'resumen_economico' AND estado = 'publicada'"),
    )
    op.create_table(
        "partidas_ejercicio",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        _entero("publicacion_id"),
        _texto("concepto", 120),
        _entero("importe_centimos"),
        _entero("orden"),
        *_reglas("partidas_ejercicio", PARTIDAS),
        _fk("partidas_ejercicio", "publicacion_id", "publicaciones", "CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_partidas_ejercicio")),
        sa.UniqueConstraint("publicacion_id", "orden", name="uq_partidas_ejercicio_orden"),
    )


def downgrade() -> None:
    # Sueltos, `limpiar-privados` los borra con su objeto; borrar aquí la fila lo dejaría perdido.
    op.execute("UPDATE archivos_privados SET recurso_id = NULL WHERE recurso_tipo = 'publicacion'")
    op.drop_table("partidas_ejercicio")
    op.drop_table("publicaciones")
