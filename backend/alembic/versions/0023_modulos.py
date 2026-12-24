"""El estado de cada módulo del área y lo que necesita su cierre (feature 025).

Añade a `ajustes_area` el estado de los módulos (P46): al instalar, lo necesario para tener una
cuenta y pagar la cuota. En una instalación con contenido, su módulo sigue abierto (FR-019). Admite
además el motivo «copia_restaurada» y correos sin dirección fuera de la cola (data-model.md).

Revision ID: 0023_modulos
Revises: 0022_envios
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0023_modulos"
down_revision: str | Sequence[str] | None = "0022_envios"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DOS = ("abierto", "cerrado")
TRES = ("abierto", "pausa", "cerrado")
# Columna → estados que admite y con cuál nace.
ESTADOS = {
    "registro_estado": (DOS, "abierto"),
    "cuota_estado": (DOS, "abierto"),
    "ventajas_estado": (DOS, "abierto"),
    "entrenamientos_estado": (TRES, "cerrado"),
    "articulos_estado": (TRES, "cerrado"),
    "asociacion_estado": (DOS, "cerrado"),
}
# Lo que ya se está usando, también en borrador, no se cierra al actualizar.
CON_CONTENIDO = {
    "entrenamientos_estado": ("quedadas", "rutas"),
    "articulos_estado": ("campanas",),
    "asociacion_estado": ("publicaciones",),
}
MOTIVOS = (
    "renovada",
    "renovacion_desactivada",
    "renovacion_activada",
    "suspendido",
    "cuenta_no_activa",
    "anualidad_revocada",
    "cobro_resuelto",
    "pago_en_revision",
    "atrasado",
)


def _lista(valores: Sequence[str]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


def _motivos(valores: Sequence[str]) -> None:
    nombre = op.f("ck_avisos_motivo_valido")
    op.drop_constraint(nombre, "avisos", type_="check")
    op.create_check_constraint(nombre, "avisos", f"motivo_omision IN ({_lista(valores)})")


def upgrade() -> None:
    for columna, (valores, al_instalar) in ESTADOS.items():
        op.add_column(
            "ajustes_area",
            sa.Column(columna, sa.String(length=8), nullable=False, server_default=al_instalar),
        )
        op.create_check_constraint(
            op.f(f"ck_ajustes_area_{columna}_valido"),
            "ajustes_area",
            f"{columna} IN ({_lista(valores)})",
        )
    op.add_column(
        "ajustes_area",
        sa.Column("pasaporte_en_pausa", sa.Boolean(), nullable=False, server_default="false"),
    )
    for columna, tablas in CON_CONTENIDO.items():
        hay = " OR ".join(f"EXISTS (SELECT 1 FROM {t})" for t in tablas)  # noqa: S608
        op.execute(f"UPDATE ajustes_area SET {columna} = 'abierto' WHERE {hay}")  # noqa: S608
    _motivos((*MOTIVOS, "copia_restaurada"))
    op.create_check_constraint(
        op.f("ck_correos_direccion_en_cola"),
        "correos",
        # Los de un envío masivo no la llevan nunca: se lee de la cuenta al entregarlos (024, R8).
        "destinatario <> '' OR envio_id IS NOT NULL "
        "OR estado IN ('enviado', 'fallido', 'cancelado')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_correos_direccion_en_cola"), "correos", type_="check")
    # Es lo más parecido: tampoco salió porque ya no era su momento.
    op.execute(
        "UPDATE avisos SET motivo_omision = 'atrasado' WHERE motivo_omision = 'copia_restaurada'"
    )
    _motivos(MOTIVOS)
    op.drop_column("ajustes_area", "pasaporte_en_pausa")
    for columna in reversed(ESTADOS):
        op.drop_column("ajustes_area", columna)  # con su CHECK
