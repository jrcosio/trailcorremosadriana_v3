"""Artículos exclusivos: campañas, artículos y pedidos (feature 022, data-model.md).

Un socio, una unidad de cada artículo (decisión P42): lo garantiza `uq_pedidos_vivo` aunque la
lógica falle. Un pedido guarda copia de lo que se aceptó, así que editar el artículo o la campaña
no lo cambia. El estado económico y el de preparación son independientes.
"""

from datetime import datetime

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

AHORA = func.now()

ESTADOS_CAMPANA = ("borrador", "abierta", "cerrada")
MODALIDADES = ("gratis", "de_pago")
ESTADOS_ECONOMICOS = ("pendiente_pago", "confirmado", "expirado", "cancelado")
# Ocupan la unidad del socio (FR-012).
ESTADOS_VIVOS = ("pendiente_pago", "confirmado")
ESTADOS_LOGISTICOS = ("reservado", "en_produccion", "disponible", "entregado")
# El mínimo es el de Stripe para un cobro en euros (research R2).
PRECIO_MINIMO_CENTIMOS = 50
PRECIO_MAXIMO_CENTIMOS = 999_999
VARIANTES_MAXIMAS = 30


def _lista(valores: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


CHECK_MODALIDAD = f"modalidad IN ({_lista(MODALIDADES)})"
CHECK_PRECIO = (
    "(modalidad = 'gratis' AND precio_centimos = 0)"
    " OR (modalidad = 'de_pago' AND precio_centimos BETWEEN"
    f" {PRECIO_MINIMO_CENTIMOS} AND {PRECIO_MAXIMO_CENTIMOS})"
)


class Campana(Base):
    __tablename__ = "campanas"
    __table_args__ = (
        CheckConstraint("length(titulo) >= 1", name="titulo_no_vacio"),
        CheckConstraint(f"estado IN ({_lista(ESTADOS_CAMPANA)})", name="estado_valido"),
        CheckConstraint("inicio < fin", name="plazo_valido"),
        # Fuera de borrador no le puede faltar nada de lo que lee el socio (FR-003).
        CheckConstraint(
            "estado = 'borrador' OR (inicio IS NOT NULL AND fin IS NOT NULL"
            " AND length(descripcion) > 0 AND length(recogida) > 0"
            " AND length(recogida_fechas) > 0 AND length(condiciones) > 0)",
            name="completa",
        ),
        CheckConstraint(
            "(estado = 'cerrada') = (cerrada_en IS NOT NULL)", name="cerrada_con_fecha"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    titulo: Mapped[str] = mapped_column(String(120), nullable=False)
    descripcion: Mapped[str] = mapped_column(String(2000), nullable=False, server_default="")
    inicio: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recogida: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
    recogida_fechas: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
    condiciones: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    # Sube cada vez que cambia el texto: quien confirma acepta el que ha leído (research R11).
    condiciones_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    fabricacion: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    estado: Mapped[str] = mapped_column(String(10), nullable=False, server_default="borrador")
    cerrada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cerrada_por: Mapped[int | None] = mapped_column(
        ForeignKey("administradores.id", ondelete="SET NULL")
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )


class Articulo(Base):
    __tablename__ = "articulos"
    __table_args__ = (
        CheckConstraint("length(nombre) >= 1", name="nombre_no_vacio"),
        CheckConstraint("foto LIKE '/media/%'", name="foto_subida"),
        CheckConstraint(CHECK_MODALIDAD, name="modalidad_valida"),
        CheckConstraint(CHECK_PRECIO, name="precio_valido"),
        CheckConstraint(f"cardinality(variantes) <= {VARIANTES_MAXIMAS}", name="variantes_validas"),
        CheckConstraint("orden >= 0", name="orden_no_negativo"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    # Solo se borra una campaña en borrador, que no tiene pedidos (FR-002).
    campana_id: Mapped[int] = mapped_column(
        ForeignKey("campanas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    foto: Mapped[str] = mapped_column(String(200), nullable=False)
    descripcion: Mapped[str] = mapped_column(String(1000), nullable=False, server_default="")
    modalidad: Mapped[str] = mapped_column(String(10), nullable=False)
    precio_centimos: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    variantes: Mapped[list[str]] = mapped_column(
        ARRAY(String(40)), nullable=False, server_default=text("'{}'")
    )
    orden: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    se_ofrece: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )


class Pedido(Base):
    __tablename__ = "pedidos"
    __table_args__ = (
        CheckConstraint("length(articulo_nombre) >= 1", name="articulo_no_vacio"),
        CheckConstraint("length(variante) >= 1", name="variante_no_vacia"),
        CheckConstraint("length(condiciones) >= 1", name="condiciones_no_vacias"),
        CheckConstraint(CHECK_MODALIDAD, name="modalidad_valida"),
        CheckConstraint(CHECK_PRECIO, name="precio_valido"),
        CheckConstraint(
            f"estado_economico IN ({_lista(ESTADOS_ECONOMICOS)})", name="economico_valido"
        ),
        CheckConstraint(
            f"estado_logistico IN ({_lista(ESTADOS_LOGISTICOS)})", name="logistico_valido"
        ),
        # Solo se prepara lo confirmado (data-model «Transiciones»).
        CheckConstraint(
            "(estado_economico = 'confirmado') = (estado_logistico IS NOT NULL)",
            name="logistico_si_confirmado",
        ),
        # Un regalo no tiene pago ni lo espera; una compra siempre lleva el suyo.
        CheckConstraint("(modalidad = 'gratis') = (pago_id IS NULL)", name="pago_si_de_pago"),
        CheckConstraint(
            "modalidad = 'de_pago' OR estado_economico IN ('confirmado', 'cancelado')",
            name="regalo_sin_espera",
        ),
        CheckConstraint(
            "estado_economico <> 'confirmado' OR confirmado_en IS NOT NULL",
            name="confirmado_con_fecha",
        ),
        CheckConstraint(
            "estado_logistico IS DISTINCT FROM 'entregado' OR entregado_en IS NOT NULL",
            name="entregado_con_fecha",
        ),
        # Una unidad de cada artículo por socio (P42, FR-012).
        Index(
            "uq_pedidos_vivo",
            "cuenta_id",
            "articulo_id",
            unique=True,
            postgresql_where=text(f"estado_economico IN ({_lista(ESTADOS_VIVOS)})"),
        ),
        Index(
            "ix_pedidos_cuenta_id_creado_en",
            "cuenta_id",
            text("creado_en DESC"),
            text("id DESC"),
        ),
        Index("ix_pedidos_articulo_id_estado_economico", "articulo_id", "estado_economico"),
    )

    # Es el número que ve el socio (FR-017).
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="RESTRICT"), nullable=False
    )
    articulo_id: Mapped[int] = mapped_column(
        ForeignKey("articulos.id", ondelete="RESTRICT"), nullable=False
    )
    # Copia de lo aceptado (FR-014).
    articulo_nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    variante: Mapped[str | None] = mapped_column(String(40))
    modalidad: Mapped[str] = mapped_column(String(10), nullable=False)
    precio_centimos: Mapped[int] = mapped_column(Integer, nullable=False)
    condiciones: Mapped[str] = mapped_column(Text, nullable=False)
    estado_economico: Mapped[str] = mapped_column(String(15), nullable=False)
    estado_logistico: Mapped[str | None] = mapped_column(String(15))
    # Si entró en el encargo al cerrar; nulo hasta entonces (research R9).
    en_corte: Mapped[bool | None] = mapped_column(Boolean)
    pago_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("pagos.id", ondelete="RESTRICT"), unique=True
    )
    confirmado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disponible_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    entregado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )
