"""Lo que publica la asociación para sus socios (feature 023, data-model.md).

Nada de esto es público: `noticias` es otra tabla y otro circuito. Quién ve una publicación lo
decide `services/publicaciones.py:visible_sql`, y sus archivos cuelgan de ella en
`archivos_privados`.
"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

AHORA = func.now()

TIPOS_PUBLICACION = ("boletin", "documento", "resumen_economico")
CATEGORIAS = ("estatutos", "acta", "convocatoria", "memoria", "otro")
EJERCICIO_MINIMO, EJERCICIO_MAXIMO = 2000, 2100
CUERPO_MAXIMO = 50_000
PARTIDAS_MAXIMAS = 30
IMPORTE_MAXIMO_CENTIMOS = 1_000_000_000


def _lista(valores: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


# Lo que una publicada no puede perder y se sabe mirando solo su fila (FR-012).
CHECK_COMPLETA = (
    "estado <> 'publicada'"
    " OR (tipo = 'boletin' AND ejercicio IS NOT NULL AND length(cuerpo) > 0)"
    " OR (tipo = 'documento' AND categoria IS NOT NULL)"
    " OR (tipo = 'resumen_economico' AND ejercicio IS NOT NULL)"
)


class Publicacion(Base):
    __tablename__ = "publicaciones"
    __table_args__ = (
        CheckConstraint(f"tipo IN ({_lista(TIPOS_PUBLICACION)})", name="tipo_valido"),
        CheckConstraint(
            f"categoria IS NULL OR (tipo = 'documento' AND categoria IN ({_lista(CATEGORIAS)}))",
            name="categoria_valida",
        ),
        CheckConstraint(
            f"ejercicio BETWEEN {EJERCICIO_MINIMO} AND {EJERCICIO_MAXIMO}", name="ejercicio_valido"
        ),
        CheckConstraint("length(titulo) >= 1", name="titulo_no_vacio"),
        CheckConstraint(f"length(cuerpo) <= {CUERPO_MAXIMO}", name="cuerpo_maximo"),
        CheckConstraint("foto_id IS NULL OR tipo = 'boletin'", name="foto_en_boletin"),
        CheckConstraint("audiencia IN ('socios', 'cuentas')", name="audiencia_valida"),
        CheckConstraint("estado IN ('borrador', 'publicada', 'retirada')", name="estado_valido"),
        CheckConstraint(
            "(estado = 'borrador') = (publicada_en IS NULL)", name="publicada_con_fecha"
        ),
        CheckConstraint(
            "(estado = 'retirada') = (retirada_en IS NOT NULL)"
            " AND (retirada_en IS NULL) = (motivo_retirada IS NULL)",
            name="retirada_con_motivo",
        ),
        CheckConstraint(CHECK_COMPLETA, name="completa"),
        Index("ix_publicaciones_estado_tipo_fecha", "estado", "tipo", "fecha"),
        Index("ix_publicaciones_ejercicio", "ejercicio"),
        # Dos personas publicando a la vez no pueden dejar dos cuentas de un mismo año (R8).
        Index(
            "uq_publicaciones_resumen_publicado",
            "ejercicio",
            unique=True,
            postgresql_where=text("tipo = 'resumen_economico' AND estado = 'publicada'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    categoria: Mapped[str | None] = mapped_column(String(20))
    ejercicio: Mapped[int | None] = mapped_column(Integer)
    titulo: Mapped[str] = mapped_column(String(200), nullable=False)
    # La del documento, no la de publicación: no programa nada (R11).
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    extracto: Mapped[str] = mapped_column(String(500), nullable=False, server_default="")
    cuerpo: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    foto_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("archivos_privados.id", ondelete="SET NULL"), unique=True
    )
    foto_alt: Mapped[str] = mapped_column(String(200), nullable=False, server_default="")
    adjunto_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("archivos_privados.id", ondelete="SET NULL"), unique=True
    )
    audiencia: Mapped[str] = mapped_column(String(10), nullable=False, server_default="socios")
    estado: Mapped[str] = mapped_column(String(10), nullable=False, server_default="borrador")
    publicada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retirada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo_retirada: Mapped[str | None] = mapped_column(String(500))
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


class PartidaEjercicio(Base):
    """Un concepto de un resumen económico. El total no se guarda: se suma (FR-028)."""

    __tablename__ = "partidas_ejercicio"
    __table_args__ = (
        CheckConstraint("length(concepto) >= 1", name="concepto_no_vacio"),
        CheckConstraint(
            f"importe_centimos BETWEEN 0 AND {IMPORTE_MAXIMO_CENTIMOS}", name="importe_valido"
        ),
        CheckConstraint("orden >= 0", name="orden_no_negativo"),
        UniqueConstraint("publicacion_id", "orden", name="uq_partidas_ejercicio_orden"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    publicacion_id: Mapped[int] = mapped_column(
        ForeignKey("publicaciones.id", ondelete="CASCADE"), nullable=False
    )
    concepto: Mapped[str] = mapped_column(String(120), nullable=False)
    importe_centimos: Mapped[int] = mapped_column(Integer, nullable=False)
    orden: Mapped[int] = mapped_column(Integer, nullable=False)
