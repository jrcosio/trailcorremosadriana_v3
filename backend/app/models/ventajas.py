"""Empresas colaboradoras del área y sus ventajas (feature 018, data-model.md).

`fichas_colaborador` añade a un colaborador de la web (`entidades`, 009) lo que solo ve el área: su
nombre, su logotipo y su enlace no se copian. Lo que hay aquí nunca sale por la API pública
(FR-032). El estado de una ventaja no se guarda: lo calcula `services/ventajas.py` en cada consulta.
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

AHORA = func.now()

TIPOS_BENEFICIO = ("porcentaje", "importe", "regalo", "condicion")


class FichaColaborador(Base):
    """Lo que el área añade a un colaborador de la web; como mucho una por colaborador (FR-006)."""

    __tablename__ = "fichas_colaborador"
    __table_args__ = (
        CheckConstraint("orden >= 0", name="orden_no_negativo"),
        # Recuperar una empresa archivada no puede devolver sus ventajas a la vista (R9).
        CheckConstraint("archivada_en IS NULL OR NOT habilitada", name="archivada_sin_habilitar"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    entidad_id: Mapped[int] = mapped_column(
        ForeignKey("entidades.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    descripcion: Mapped[str] = mapped_column(String(1000), nullable=False, server_default="")
    direccion: Mapped[str] = mapped_column(String(200), nullable=False, server_default="")
    contacto_correo: Mapped[str | None] = mapped_column(String(254))
    contacto_telefono: Mapped[str | None] = mapped_column(String(25))
    # Orden en el directorio del socio; el de la web es `entidades.orden`.
    orden: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    habilitada: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    archivada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )


class Ventaja(Base):
    """Un beneficio de una empresa para los socios. No se borra ni cambia de empresa (FR-018)."""

    __tablename__ = "ventajas"
    __table_args__ = (
        CheckConstraint(
            "tipo_beneficio IN ('porcentaje', 'importe', 'regalo', 'condicion')",
            name="tipo_beneficio_valido",
        ),
        CheckConstraint("length(titulo) >= 1", name="titulo_obligatorio"),
        CheckConstraint("length(valor) >= 1", name="valor_obligatorio"),
        CheckConstraint("length(condiciones) >= 1", name="condiciones_obligatorias"),
        CheckConstraint("length(codigo) >= 1", name="codigo_no_vacio"),
        CheckConstraint("fin > inicio", name="fin_posterior"),
        CheckConstraint("orden >= 0", name="orden_no_negativo"),
        Index("ix_ventajas_ficha_id_orden", "ficha_id", "orden"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    ficha_id: Mapped[int] = mapped_column(
        ForeignKey("fichas_colaborador.id", ondelete="RESTRICT"), nullable=False
    )
    titulo: Mapped[str] = mapped_column(String(120), nullable=False)
    descripcion: Mapped[str] = mapped_column(String(1000), nullable=False, server_default="")
    tipo_beneficio: Mapped[str] = mapped_column(String(10), nullable=False)
    # Texto libre que se muestra tal cual: «10 %», «5 € por compra», «Un café» (FR-013).
    valor: Mapped[str] = mapped_column(String(80), nullable=False)
    condiciones: Mapped[str] = mapped_column(String(2000), nullable=False)
    # Reservado: solo sale hacia un socio que puede usarla o hacia su editor (FR-036).
    codigo: Mapped[str | None] = mapped_column(String(60))
    ambito: Mapped[str | None] = mapped_column(String(120))
    imagen: Mapped[str | None] = mapped_column(String(2200))
    # Modalidad que puede usarla; nula, todas.
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("planes_socio.id", ondelete="RESTRICT"))
    # [inicio, fin): medianoches peninsulares (research R4). `fin` nulo: no caduca.
    inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    publicada: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    orden: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )
