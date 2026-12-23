"""Artículos exclusivos (feature 022).

Crea `campanas`, `articulos` y `pedidos` (data-model.md). No cambia ninguna tabla ni fila
existente (`pagos` ya admite la finalidad `pedido_articulo` desde la 015) y no siembra ninguna
campaña (FR-045).

Revision ID: 0020_articulos
Revises: 0019_rutas
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0020_articulos"
down_revision: str | Sequence[str] | None = "0019_rutas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AHORA = sa.text("now()")
MODALIDAD = "modalidad IN ('gratis', 'de_pago')"
PRECIO = (
    "(modalidad = 'gratis' AND precio_centimos = 0)"
    " OR (modalidad = 'de_pago' AND precio_centimos BETWEEN 50 AND 999999)"
)
CAMPANAS = {
    "titulo_no_vacio": "length(titulo) >= 1",
    "estado_valido": "estado IN ('borrador', 'abierta', 'cerrada')",
    "plazo_valido": "inicio < fin",
    "completa": (
        "estado = 'borrador' OR (inicio IS NOT NULL AND fin IS NOT NULL"
        " AND length(descripcion) > 0 AND length(recogida) > 0"
        " AND length(recogida_fechas) > 0 AND length(condiciones) > 0)"
    ),
    "cerrada_con_fecha": "(estado = 'cerrada') = (cerrada_en IS NOT NULL)",
}
ARTICULOS = {
    "nombre_no_vacio": "length(nombre) >= 1",
    "foto_subida": "foto LIKE '/media/%'",
    "modalidad_valida": MODALIDAD,
    "precio_valido": PRECIO,
    "variantes_validas": "cardinality(variantes) <= 30",
    "orden_no_negativo": "orden >= 0",
}
PEDIDOS = {
    "articulo_no_vacio": "length(articulo_nombre) >= 1",
    "variante_no_vacia": "length(variante) >= 1",
    "condiciones_no_vacias": "length(condiciones) >= 1",
    "modalidad_valida": MODALIDAD,
    "precio_valido": PRECIO,
    "economico_valido": (
        "estado_economico IN ('pendiente_pago', 'confirmado', 'expirado', 'cancelado')"
    ),
    "logistico_valido": (
        "estado_logistico IN ('reservado', 'en_produccion', 'disponible', 'entregado')"
    ),
    "logistico_si_confirmado": (
        "(estado_economico = 'confirmado') = (estado_logistico IS NOT NULL)"
    ),
    "pago_si_de_pago": "(modalidad = 'gratis') = (pago_id IS NULL)",
    "regalo_sin_espera": "modalidad = 'de_pago' OR estado_economico IN ('confirmado', 'cancelado')",
    "confirmado_con_fecha": "estado_economico <> 'confirmado' OR confirmado_en IS NOT NULL",
    "entregado_con_fecha": (
        "estado_logistico IS DISTINCT FROM 'entregado' OR entregado_en IS NOT NULL"
    ),
}


def _fecha(nombre: str, nula: bool = False) -> sa.Column:
    defecto = None if nula else AHORA
    return sa.Column(nombre, sa.DateTime(timezone=True), nullable=nula, server_default=defecto)


def _texto(nombre: str, largo: int | None, nula: bool = False, **kw) -> sa.Column:
    tipo = sa.Text() if largo is None else sa.String(length=largo)
    return sa.Column(nombre, tipo, nullable=nula, **kw)


def _entero(nombre: str, nula: bool = False, **kw) -> sa.Column:
    return sa.Column(nombre, sa.Integer(), nullable=nula, **kw)


def _si_no(nombre: str, defecto: str) -> sa.Column:
    return sa.Column(nombre, sa.Boolean(), nullable=False, server_default=sa.text(defecto))


def _reglas(tabla: str, reglas: dict[str, str]) -> list[sa.CheckConstraint]:
    return [sa.CheckConstraint(c, name=op.f(f"ck_{tabla}_{n}")) for n, c in reglas.items()]


def _fk(tabla: str, columna: str, destino: str, al_borrar: str) -> sa.ForeignKeyConstraint:
    nombre = op.f(f"fk_{tabla}_{columna}_{destino}")
    return sa.ForeignKeyConstraint([columna], [f"{destino}.id"], name=nombre, ondelete=al_borrar)


def upgrade() -> None:
    op.create_table(
        "campanas",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        _texto("titulo", 120),
        _texto("descripcion", 2000, server_default=""),
        _fecha("inicio", True),
        _fecha("fin", True),
        _texto("recogida", 300, server_default=""),
        _texto("recogida_fechas", 300, server_default=""),
        _texto("condiciones", None, server_default=""),
        _entero("condiciones_version", server_default="1"),
        _si_no("fabricacion", "false"),
        _texto("estado", 10, server_default="borrador"),
        _fecha("cerrada_en", True),
        _entero("cerrada_por", True),
        _entero("version", server_default="1"),
        _fecha("creado_en"),
        _fecha("actualizado_en"),
        *_reglas("campanas", CAMPANAS),
        _fk("campanas", "cerrada_por", "administradores", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_campanas")),
    )
    op.create_table(
        "articulos",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        _entero("campana_id"),
        _texto("nombre", 120),
        _texto("foto", 200),
        _texto("descripcion", 1000, server_default=""),
        _texto("modalidad", 10),
        _entero("precio_centimos", server_default="0"),
        sa.Column(
            "variantes",
            sa.ARRAY(sa.String(length=40)),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        _entero("orden", server_default="0"),
        _si_no("se_ofrece", "true"),
        _entero("version", server_default="1"),
        _fecha("creado_en"),
        _fecha("actualizado_en"),
        *_reglas("articulos", ARTICULOS),
        _fk("articulos", "campana_id", "campanas", "CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_articulos")),
    )
    op.create_index(op.f("ix_articulos_campana_id"), "articulos", ["campana_id"])
    op.create_table(
        "pedidos",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        _entero("cuenta_id"),
        _entero("articulo_id"),
        _texto("articulo_nombre", 120),
        _texto("variante", 40, True),
        _texto("modalidad", 10),
        _entero("precio_centimos"),
        _texto("condiciones", None),
        _texto("estado_economico", 15),
        _texto("estado_logistico", 15, True),
        sa.Column("en_corte", sa.Boolean(), nullable=True),
        sa.Column("pago_id", sa.BigInteger(), nullable=True),
        _fecha("confirmado_en", True),
        _fecha("disponible_en", True),
        _fecha("entregado_en", True),
        _fecha("cancelado_en", True),
        _entero("version", server_default="1"),
        _fecha("creado_en"),
        _fecha("actualizado_en"),
        *_reglas("pedidos", PEDIDOS),
        _fk("pedidos", "cuenta_id", "cuentas", "RESTRICT"),
        _fk("pedidos", "articulo_id", "articulos", "RESTRICT"),
        _fk("pedidos", "pago_id", "pagos", "RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pedidos")),
        sa.UniqueConstraint("pago_id", name=op.f("uq_pedidos_pago_id")),
    )
    op.create_index(
        "uq_pedidos_vivo",
        "pedidos",
        ["cuenta_id", "articulo_id"],
        unique=True,
        postgresql_where=sa.text("estado_economico IN ('pendiente_pago', 'confirmado')"),
    )
    op.create_index(
        "ix_pedidos_cuenta_id_creado_en",
        "pedidos",
        ["cuenta_id", sa.text("creado_en DESC"), sa.text("id DESC")],
    )
    op.create_index(
        "ix_pedidos_articulo_id_estado_economico", "pedidos", ["articulo_id", "estado_economico"]
    )


def downgrade() -> None:
    # Los pagos de pedidos se conservan: son historial económico (constitución VII).
    op.drop_table("pedidos")
    op.drop_table("articulos")
    op.drop_table("campanas")
