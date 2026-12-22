"""Quedadas, inscripciones, organizadores y archivos privados (feature 020).

Crea cuatro tablas (data-model.md):

- `archivos_privados`: tracks y documentos reservados, fuera de lo que sirve `/media`;
- `designaciones_organizador`: a quién ha autorizado la asociación a convocar, con su historial;
- `quedadas`: cada salida, publicada o cancelada;
- `inscripciones_quedada`: la plaza de cada cuenta.

No siembra nada ni cambia ninguna tabla existente (FR-051).

Revision ID: 0018_quedadas
Revises: 0017_pasaporte
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0018_quedadas"
down_revision: str | Sequence[str] | None = "0017_pasaporte"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AHORA = sa.text("now()")
ARCHIVOS = {
    "clave_formato": r"clave ~ '^privado/[0-9a-f]{32}\.(jpg|png|webp|pdf|gpx)$'",
    "tipo_admitido": "tipo IN ('image/jpeg', 'image/png', 'image/webp', 'application/pdf',"
    " 'application/gpx+xml')",
    "tamano_positivo": "tamano > 0",
    "recurso_valido": "recurso_tipo IN ('quedada', 'ruta', 'publicacion')",
    "un_solo_autor": "subido_por_cuenta IS NULL OR subido_por_admin IS NULL",
}
DESIGNACIONES = {
    "revocada_con_motivo_y_fecha": "(revocada_en IS NULL) = (motivo IS NULL)",
}
QUEDADAS = {
    "titulo_no_vacio": "length(titulo) >= 1",
    "responsable_no_vacio": "length(responsable) >= 1",
    "punto_encuentro_no_vacio": "length(punto_encuentro) >= 1",
    "recorrido_no_vacio": "length(recorrido) >= 1",
    "ritmo_no_vacio": "length(ritmo) >= 1",
    "limite_antes_de_salir": "limite_inscripcion <= inicio",
    "distancia_valida": "distancia_km > 0 AND distancia_km <= 300",
    "desnivel_valido": "desnivel_m BETWEEN 0 AND 20000",
    "dificultad_valida": "dificultad IN ('baja', 'media', 'alta')",
    "aforo_valido": "aforo BETWEEN 1 AND 500",
    "audiencia_valida": "audiencia IN ('socios', 'cuentas')",
    "estado_valido": "estado IN ('publicada', 'cancelada')",
    "cancelada_con_motivo_y_fecha": "(estado = 'cancelada') = (cancelada_en IS NOT NULL)"
    " AND (estado = 'cancelada') = (motivo_cancelacion IS NOT NULL)",
}
INSCRIPCIONES = {
    "estado_valido": "estado IN ('confirmada', 'cancelada')",
    "cancelada_con_fecha": "(estado = 'cancelada') = (cancelada_en IS NOT NULL)",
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
        "archivos_privados",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        _texto("clave", 72),
        _texto("tipo", 64),
        _entero("tamano"),
        _texto("sha256", 64),
        _texto("nombre_original", 255, True),
        _texto("recurso_tipo", 20),
        _entero("recurso_id", True),
        _entero("subido_por_cuenta", True),
        _entero("subido_por_admin", True),
        _fecha("creado_en", server_default=AHORA),
        *_checks("archivos_privados", ARCHIVOS),
        _fk("archivos_privados", "subido_por_cuenta", "cuentas", "SET NULL"),
        _fk("archivos_privados", "subido_por_admin", "administradores", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_archivos_privados")),
        sa.UniqueConstraint("clave", name=op.f("uq_archivos_privados_clave")),
    )
    op.create_index(
        "ix_archivos_privados_recurso", "archivos_privados", ["recurso_tipo", "recurso_id"]
    )
    op.create_index(
        "ix_archivos_privados_sueltos",
        "archivos_privados",
        ["creado_en"],
        postgresql_where=sa.text("recurso_id IS NULL"),
    )

    op.create_table(
        "designaciones_organizador",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        _entero("cuenta_id"),
        _entero("concedida_por", True),
        _fecha("concedida_en", server_default=AHORA),
        _entero("revocada_por", True),
        _fecha("revocada_en", True),
        _texto("motivo", 500, True),
        *_checks("designaciones_organizador", DESIGNACIONES),
        _fk("designaciones_organizador", "cuenta_id", "cuentas", "RESTRICT"),
        _fk("designaciones_organizador", "concedida_por", "administradores", "SET NULL"),
        _fk("designaciones_organizador", "revocada_por", "administradores", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_designaciones_organizador")),
    )
    op.create_index(
        "ix_designaciones_organizador_cuenta_id", "designaciones_organizador", ["cuenta_id"]
    )
    op.create_index(
        "uq_designaciones_organizador_vigente",
        "designaciones_organizador",
        ["cuenta_id"],
        unique=True,
        postgresql_where=sa.text("revocada_en IS NULL"),
    )

    op.create_table(
        "quedadas",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        _entero("organizador_id", True),
        _texto("responsable", 120),
        _texto("titulo", 120),
        _texto("descripcion", 2000, server_default=""),
        _fecha("inicio"),
        _fecha("limite_inscripcion", True),
        _texto("punto_encuentro", 200),
        _texto("recorrido", 1000),
        sa.Column("distancia_km", sa.Numeric(precision=5, scale=2), nullable=False),
        _entero("desnivel_m"),
        _texto("dificultad", 10),
        _texto("ritmo", 120),
        _texto("recomendaciones", 1000, server_default=""),
        _entero("aforo", True),
        sa.Column("gpx_id", sa.BigInteger(), nullable=True),
        _texto("audiencia", 10, server_default="socios"),
        _texto("estado", 10, server_default="publicada"),
        _texto("motivo_cancelacion", 500, True),
        _fecha("cancelada_en", True),
        _entero("version", server_default="1"),
        _fecha("creado_en", server_default=AHORA),
        _fecha("actualizado_en", server_default=AHORA),
        *_checks("quedadas", QUEDADAS),
        _fk("quedadas", "organizador_id", "cuentas", "SET NULL"),
        _fk("quedadas", "gpx_id", "archivos_privados", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quedadas")),
        sa.UniqueConstraint("gpx_id", name=op.f("uq_quedadas_gpx_id")),
    )
    op.create_index(op.f("ix_quedadas_organizador_id"), "quedadas", ["organizador_id"])
    op.create_index("ix_quedadas_inicio_id", "quedadas", ["inicio", "id"])

    op.create_table(
        "inscripciones_quedada",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        _entero("quedada_id"),
        _entero("cuenta_id"),
        _texto("estado", 10, server_default="confirmada"),
        _fecha("creada_en", server_default=AHORA),
        _fecha("cancelada_en", True),
        *_checks("inscripciones_quedada", INSCRIPCIONES),
        _fk("inscripciones_quedada", "quedada_id", "quedadas", "RESTRICT"),
        _fk("inscripciones_quedada", "cuenta_id", "cuentas", "RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inscripciones_quedada")),
    )
    op.create_index(
        op.f("ix_inscripciones_quedada_cuenta_id"), "inscripciones_quedada", ["cuenta_id"]
    )
    op.create_index(
        "uq_inscripciones_quedada_persona",
        "inscripciones_quedada",
        ["quedada_id", "cuenta_id"],
        unique=True,
    )
    op.create_index(
        "ix_inscripciones_quedada_confirmadas",
        "inscripciones_quedada",
        ["quedada_id"],
        postgresql_where=sa.text("estado = 'confirmada'"),
    )


def downgrade() -> None:
    op.drop_table("inscripciones_quedada")
    op.drop_table("quedadas")
    op.drop_table("designaciones_organizador")
    op.drop_table("archivos_privados")
