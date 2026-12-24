"""Envíos masivos de correo (feature 024).

Crea `envios` y añade a `correos` el envío al que pertenece cada uno, por qué se omitió y cuándo se
intentó, y a `ajustes_area`, el permiso para la información a los socios, apagado (data-model.md).
No cambia ninguna fila existente ni siembra ningún envío (FR-039).

Revision ID: 0022_envios
Revises: 0021_asociacion
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0022_envios"
down_revision: str | Sequence[str] | None = "0021_asociacion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AHORA = sa.text("now()")
ENVIOS = {
    "asunto_no_vacio": "length(asunto) >= 1",
    "cuerpo_maximo": "length(cuerpo) <= 10000",
    "categoria_valida": "categoria IN ('novedades', 'informacion')",
    "audiencia_valida": "audiencia IN ('socios', 'modalidad', 'antiguos', 'cuentas')",
    "modalidad_con_plan": "(audiencia = 'modalidad') = (plan_id IS NOT NULL)",
    "informacion_a_socios": ("categoria <> 'informacion' OR audiencia IN ('socios', 'modalidad')"),
    "estado_valido": (
        "estado IN ('borrador', 'programado', 'enviando', 'enviado', 'detenido', 'cancelado')"
    ),
    "completo": "estado = 'borrador' OR length(cuerpo) >= 1",
    "programado_con_fecha": "(estado = 'borrador') = (programado_para IS NULL)",
    "iniciado_con_fecha": (
        "(estado IN ('enviando', 'enviado', 'detenido')) = (iniciado_en IS NOT NULL)"
    ),
    "terminado_con_fecha": (
        "(estado IN ('enviado', 'detenido', 'cancelado')) = (terminado_en IS NOT NULL)"
    ),
    "aviso_valido": (
        "aviso IS NULL OR (estado = 'borrador'"
        " AND aviso IN ('informacion_desactivada', 'publicacion_no_disponible'))"
    ),
}
CORREOS = {
    "motivo_valido": (
        "motivo_omision IN ('cuenta_no_activa', 'sin_verificar', 'fuera_de_audiencia',"
        " 'sin_consentimiento', 'detenido')"
    ),
    "omision_completa": (
        "(motivo_omision IS NOT NULL) = (envio_id IS NOT NULL AND estado = 'cancelado')"
    ),
}


def _fecha(nombre: str, nula: bool = False) -> sa.Column:
    defecto = None if nula else AHORA
    return sa.Column(nombre, sa.DateTime(timezone=True), nullable=nula, server_default=defecto)


def _fk(columna: str, destino: str, al_borrar: str) -> sa.ForeignKeyConstraint:
    nombre = op.f(f"fk_envios_{columna}_{destino}")
    return sa.ForeignKeyConstraint([columna], [f"{destino}.id"], name=nombre, ondelete=al_borrar)


def upgrade() -> None:
    op.create_table(
        "envios",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("asunto", sa.String(length=150), nullable=False),
        sa.Column("cuerpo", sa.Text(), nullable=False, server_default=""),
        sa.Column("categoria", sa.String(length=12), nullable=False, server_default="novedades"),
        sa.Column("audiencia", sa.String(length=10), nullable=False, server_default="socios"),
        sa.Column("plan_id", sa.Integer(), nullable=True),
        sa.Column("publicacion_id", sa.Integer(), nullable=True),
        sa.Column("estado", sa.String(length=10), nullable=False, server_default="borrador"),
        _fecha("programado_para", True),
        _fecha("iniciado_en", True),
        _fecha("terminado_en", True),
        sa.Column("aviso", sa.String(length=25), nullable=True),
        sa.Column("autor_id", sa.Integer(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        _fecha("creado_en"),
        _fecha("actualizado_en"),
        *(sa.CheckConstraint(c, name=op.f(f"ck_envios_{n}")) for n, c in ENVIOS.items()),
        _fk("plan_id", "planes_socio", "RESTRICT"),
        _fk("publicacion_id", "publicaciones", "SET NULL"),
        _fk("autor_id", "administradores", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_envios")),
    )
    op.create_index("ix_envios_estado_programado_para", "envios", ["estado", "programado_para"])
    op.create_index(op.f("ix_envios_publicacion_id"), "envios", ["publicacion_id"])

    op.add_column("correos", sa.Column("envio_id", sa.Integer(), nullable=True))
    op.add_column("correos", sa.Column("motivo_omision", sa.String(length=20), nullable=True))
    op.add_column("correos", _fecha("intentado_en", True))
    op.create_foreign_key(
        op.f("fk_correos_envio_id_envios"),
        "correos",
        "envios",
        ["envio_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    for nombre, condicion in CORREOS.items():
        op.create_check_constraint(op.f(f"ck_correos_{nombre}"), "correos", condicion)
    op.create_index(
        "ix_correos_envio_id_estado",
        "correos",
        ["envio_id", "estado"],
        postgresql_where=sa.text("envio_id IS NOT NULL"),
    )
    op.create_index(
        "ix_correos_intentado_en",
        "correos",
        ["intentado_en"],
        postgresql_where=sa.text("intentado_en IS NOT NULL"),
    )

    op.add_column(
        "ajustes_area",
        sa.Column(
            "informacion_a_socios", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
    )


def downgrade() -> None:
    # Sin su envío, lo que espera en la cola saldría como un correo corriente y sin texto.
    op.execute(
        "UPDATE correos SET estado = 'cancelado', motivo_omision = 'detenido', datos = '{}'::jsonb,"
        " reclamado_hasta = NULL WHERE envio_id IS NOT NULL AND estado IN ('pendiente', 'enviando')"
    )
    # Al subir otra vez, los envíos se numeran desde 1: con las claves de antes, esas personas se
    # quedarían sin su correo, y en silencio.
    op.execute("UPDATE correos SET clave_unica = NULL WHERE envio_id IS NOT NULL")
    op.drop_column("ajustes_area", "informacion_a_socios")
    op.drop_index("ix_correos_intentado_en", table_name="correos")
    op.drop_index("ix_correos_envio_id_estado", table_name="correos")
    for nombre in reversed(CORREOS):
        op.drop_constraint(op.f(f"ck_correos_{nombre}"), "correos", type_="check")
    op.drop_constraint(op.f("fk_correos_envio_id_envios"), "correos", type_="foreignkey")
    for columna in ("intentado_en", "motivo_omision", "envio_id"):
        op.drop_column("correos", columna)
    op.drop_table("envios")
