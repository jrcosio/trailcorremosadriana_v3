"""Pasaporte: solicitudes de vinculación, aclaraciones y resultados vinculados (feature 019).

Crea tres tablas y añade una columna a `ajustes_area` (data-model.md):

- `solicitudes_vinculo`: quién pide qué resultado y cómo se resolvió;
- `aclaraciones_vinculo`: las preguntas del revisor y sus respuestas;
- `vinculos_resultado`: la fila oficial adjudicada, con una copia de lo contrastado;
- `ajustes_area.pasaporte_acceso`: quién usa el Pasaporte. Nace `cerrado`.

No siembra nada ni cambia ninguna clasificación (FR-048).

Revision ID: 0017_pasaporte
Revises: 0016_ventajas
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017_pasaporte"
down_revision: str | Sequence[str] | None = "0016_ventajas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AHORA = sa.text("now()")
SOLICITUDES = {
    "estado_valido": "estado IN ('pendiente', 'requiere_informacion', 'aprobada', 'rechazada')",
    "dorsal_no_vacio": "length(dorsal) >= 1",
    "prueba_no_vacia": "length(prueba) >= 1",
    "resuelta_con_fecha": "(estado IN ('aprobada', 'rechazada')) = (resuelta_en IS NOT NULL)",
    "rechazo_con_motivo": "estado <> 'rechazada' OR coalesce(length(motivo_resolucion), 0) >= 1",
}
ACLARACIONES = {
    "pregunta_no_vacia": "length(pregunta) >= 1",
    "respuesta_completa": "(respuesta IS NULL) = (respondida_en IS NULL)"
    " AND coalesce(length(respuesta), 1) >= 1",
}
VINCULOS = {
    "estado_valido": "estado IN ('vigente', 'en_revision')",
    "en_revision_sin_fila": "estado = 'vigente' OR resultado_id IS NULL",
    "en_revision_con_fecha": "(estado = 'en_revision') = (en_revision_desde IS NOT NULL)",
}


def _fecha(nombre: str, nula: bool = False, **kw) -> sa.Column:
    return sa.Column(nombre, sa.DateTime(timezone=True), nullable=nula, **kw)


def _texto(nombre: str, largo: int, nula: bool = False, **kw) -> sa.Column:
    return sa.Column(nombre, sa.String(length=largo), nullable=nula, **kw)


def _entero(nombre: str, nula: bool = False, **kw) -> sa.Column:
    return sa.Column(nombre, sa.Integer(), nullable=nula, **kw)


def _checks(tabla: str, condiciones: dict[str, str]) -> list[sa.CheckConstraint]:
    return [
        sa.CheckConstraint(condicion, name=op.f(f"ck_{tabla}_{nombre}"))
        for nombre, condicion in condiciones.items()
    ]


def _fk(tabla: str, columna: str, destino: str, al_borrar: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [columna],
        [f"{destino}.id"],
        name=op.f(f"fk_{tabla}_{columna}_{destino}"),
        ondelete=al_borrar,
    )


def upgrade() -> None:
    op.create_table(
        "solicitudes_vinculo",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        _entero("cuenta_id"),
        _entero("carrera_edicion_id", True),
        _entero("edicion_anio"),
        _texto("prueba", 150),
        _texto("dorsal", 30),
        _texto("comentario_privado", 1000, server_default=""),
        _texto("estado", 20, server_default="pendiente"),
        _texto("nota_interna", 500, True),
        _texto("motivo_resolucion", 500, True),
        _entero("resuelta_por", True),
        _fecha("resuelta_en", True),
        _entero("version", server_default="1"),
        _fecha("creado_en", server_default=AHORA),
        _fecha("actualizado_en", server_default=AHORA),
        *_checks("solicitudes_vinculo", SOLICITUDES),
        _fk("solicitudes_vinculo", "cuenta_id", "cuentas", "RESTRICT"),
        _fk("solicitudes_vinculo", "carrera_edicion_id", "carreras_edicion", "SET NULL"),
        _fk("solicitudes_vinculo", "resuelta_por", "administradores", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_solicitudes_vinculo")),
    )
    op.create_index(op.f("ix_solicitudes_vinculo_cuenta_id"), "solicitudes_vinculo", ["cuenta_id"])
    op.create_index(
        op.f("ix_solicitudes_vinculo_carrera_edicion_id"),
        "solicitudes_vinculo",
        ["carrera_edicion_id"],
    )
    op.create_index(
        "ix_solicitudes_vinculo_estado_creado_en", "solicitudes_vinculo", ["estado", "creado_en"]
    )
    op.create_index(
        "uq_solicitudes_vinculo_abierta",
        "solicitudes_vinculo",
        ["cuenta_id", "carrera_edicion_id"],
        unique=True,
        postgresql_where=sa.text("estado IN ('pendiente', 'requiere_informacion')"),
    )

    op.create_table(
        "aclaraciones_vinculo",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        _entero("solicitud_id"),
        _texto("pregunta", 500),
        _entero("pedida_por", True),
        _fecha("pedida_en", server_default=AHORA),
        _texto("respuesta", 1000, True),
        _fecha("respondida_en", True),
        *_checks("aclaraciones_vinculo", ACLARACIONES),
        _fk("aclaraciones_vinculo", "solicitud_id", "solicitudes_vinculo", "CASCADE"),
        _fk("aclaraciones_vinculo", "pedida_por", "administradores", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_aclaraciones_vinculo")),
    )
    op.create_index(
        "ix_aclaraciones_vinculo_solicitud_id", "aclaraciones_vinculo", ["solicitud_id"]
    )
    op.create_index(
        "uq_aclaraciones_vinculo_sin_responder",
        "aclaraciones_vinculo",
        ["solicitud_id"],
        unique=True,
        postgresql_where=sa.text("respondida_en IS NULL"),
    )

    op.create_table(
        "vinculos_resultado",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        _entero("cuenta_id"),
        _entero("carrera_edicion_id", True),
        sa.Column("resultado_id", sa.BigInteger(), nullable=True),
        _entero("solicitud_id"),
        _texto("estado", 12, server_default="vigente"),
        _texto("dorsal", 30),
        _texto("nombre_oficial", 200),
        _texto("tiempo", 60, server_default=""),
        _entero("posicion", True),
        _texto("categoria", 150, server_default=""),
        _texto("estado_deportivo", 60, server_default=""),
        _fecha("importada_en_origen"),
        _entero("aprobado_por", True),
        _fecha("aprobado_en"),
        _fecha("en_revision_desde", True),
        _entero("version", server_default="1"),
        _fecha("creado_en", server_default=AHORA),
        _fecha("actualizado_en", server_default=AHORA),
        *_checks("vinculos_resultado", VINCULOS),
        _fk("vinculos_resultado", "cuenta_id", "cuentas", "RESTRICT"),
        _fk("vinculos_resultado", "carrera_edicion_id", "carreras_edicion", "SET NULL"),
        _fk("vinculos_resultado", "resultado_id", "resultados", "SET NULL"),
        _fk("vinculos_resultado", "solicitud_id", "solicitudes_vinculo", "CASCADE"),
        _fk("vinculos_resultado", "aprobado_por", "administradores", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vinculos_resultado")),
        sa.UniqueConstraint("solicitud_id", name=op.f("uq_vinculos_resultado_solicitud_id")),
    )
    op.create_index(
        op.f("ix_vinculos_resultado_carrera_edicion_id"),
        "vinculos_resultado",
        ["carrera_edicion_id"],
    )
    op.create_index(
        "ix_vinculos_resultado_estado", "vinculos_resultado", ["estado", "en_revision_desde"]
    )
    op.create_index(
        "uq_vinculos_resultado_fila",
        "vinculos_resultado",
        ["resultado_id"],
        unique=True,
        postgresql_where=sa.text("resultado_id IS NOT NULL"),
    )
    op.create_index(
        "uq_vinculos_resultado_cuenta_prueba",
        "vinculos_resultado",
        ["cuenta_id", "carrera_edicion_id"],
        unique=True,
    )

    op.add_column("ajustes_area", _texto("pasaporte_acceso", 10, server_default="cerrado"))
    op.create_check_constraint(
        op.f("ck_ajustes_area_pasaporte_acceso_valido"),
        "ajustes_area",
        "pasaporte_acceso IN ('cerrado', 'cuentas', 'socios')",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_ajustes_area_pasaporte_acceso_valido"), "ajustes_area", type_="check"
    )
    op.drop_column("ajustes_area", "pasaporte_acceso")
    op.drop_table("vinculos_resultado")
    op.drop_table("aclaraciones_vinculo")
    op.drop_table("solicitudes_vinculo")
