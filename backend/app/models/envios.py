"""Envíos masivos de correo (feature 024, data-model.md).

Un envío es lo que se escribe; cada persona que lo recibe es una fila de `correos` con su
`envio_id` (research R1). Los recuentos salen de contar esas filas: aquí no se guarda ninguno.
"""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

AHORA = func.now()

CATEGORIAS_ENVIO = ("novedades", "informacion")
AUDIENCIAS_ENVIO = ("socios", "modalidad", "antiguos", "cuentas")
# Las que admite la información a los socios (P43) y las publicaciones reservadas a ellos.
AUDIENCIAS_DE_SOCIOS = ("socios", "modalidad")
ESTADOS_ENVIO = ("borrador", "programado", "enviando", "enviado", "detenido", "cancelado")
AVISOS_ENVIO = ("informacion_desactivada", "publicacion_no_disponible")
ASUNTO_MAXIMO = 150
CUERPO_MAXIMO = 10_000


def _lista(valores: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


class Envio(Base):
    __tablename__ = "envios"
    __table_args__ = (
        CheckConstraint("length(asunto) >= 1", name="asunto_no_vacio"),
        CheckConstraint(f"length(cuerpo) <= {CUERPO_MAXIMO}", name="cuerpo_maximo"),
        CheckConstraint(f"categoria IN ({_lista(CATEGORIAS_ENVIO)})", name="categoria_valida"),
        CheckConstraint(f"audiencia IN ({_lista(AUDIENCIAS_ENVIO)})", name="audiencia_valida"),
        CheckConstraint(
            "(audiencia = 'modalidad') = (plan_id IS NOT NULL)", name="modalidad_con_plan"
        ),
        CheckConstraint(
            f"categoria <> 'informacion' OR audiencia IN ({_lista(AUDIENCIAS_DE_SOCIOS)})",
            name="informacion_a_socios",
        ),
        CheckConstraint(f"estado IN ({_lista(ESTADOS_ENVIO)})", name="estado_valido"),
        CheckConstraint("estado = 'borrador' OR length(cuerpo) >= 1", name="completo"),
        CheckConstraint(
            "(estado = 'borrador') = (programado_para IS NULL)", name="programado_con_fecha"
        ),
        CheckConstraint(
            "(estado IN ('enviando', 'enviado', 'detenido')) = (iniciado_en IS NOT NULL)",
            name="iniciado_con_fecha",
        ),
        CheckConstraint(
            "(estado IN ('enviado', 'detenido', 'cancelado')) = (terminado_en IS NOT NULL)",
            name="terminado_con_fecha",
        ),
        CheckConstraint(
            f"aviso IS NULL OR (estado = 'borrador' AND aviso IN ({_lista(AVISOS_ENVIO)}))",
            name="aviso_valido",
        ),
        Index("ix_envios_estado_programado_para", "estado", "programado_para"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    asunto: Mapped[str] = mapped_column(String(ASUNTO_MAXIMO), nullable=False)
    cuerpo: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    categoria: Mapped[str] = mapped_column(String(12), nullable=False, server_default="novedades")
    audiencia: Mapped[str] = mapped_column(String(10), nullable=False, server_default="socios")
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("planes_socio.id", ondelete="RESTRICT"))
    publicacion_id: Mapped[int | None] = mapped_column(
        ForeignKey("publicaciones.id", ondelete="SET NULL"), index=True
    )
    estado: Mapped[str] = mapped_column(String(10), nullable=False, server_default="borrador")
    programado_para: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    iniciado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    terminado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Por qué volvió a borrador cuando ya iba a salir (FR-026).
    aviso: Mapped[str | None] = mapped_column(String(25))
    autor_id: Mapped[int | None] = mapped_column(
        ForeignKey("administradores.id", ondelete="SET NULL")
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )
