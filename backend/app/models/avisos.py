"""Avisos de la cuota y ajustes del área (feature 017, data-model.md).

`avisos` es el histórico de lo que se comunica a cada persona sobre su cuota: qué, a qué se refiere,
cuándo tocaba y cómo acabó. El mensaje va en `correos` (013); aquí no hay contenido ni dirección. La
base garantiza que un aviso automático no se repite (`clave`), aunque la lógica falle (FR-010).
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

AHORA = func.now()

TIPOS_AVISO = (
    "alta",
    "renovacion",
    "vencimiento",
    "proximo_cargo",
    "caducada",
    "cobro_fallido",
    "renovacion_activada",
    "renovacion_desactivada",
    "cuota_cambiada",
)
# Los que se envían antes de una fecha; llevan los días de aviso.
RECORDATORIOS = ("vencimiento", "proximo_cargo")
ESTADOS_AVISO = ("pendiente", "enviado", "fallido", "omitido")
MOTIVOS_OMISION = (
    "renovada",
    "renovacion_desactivada",
    "renovacion_activada",
    "suspendido",
    "cuenta_no_activa",
    "anualidad_revocada",
    "cobro_resuelto",
    "pago_en_revision",
    "atrasado",
    # Feature 025 (R14): pudo salir después de hacerse la copia que se ha restaurado.
    "copia_restaurada",
)


# Feature 025 (P46): qué estados admite cada módulo del área (`services/modulos.py`).
_DOS, _TRES = ("abierto", "cerrado"), ("abierto", "pausa", "cerrado")
ESTADOS_MODULO = {
    "registro_estado": _DOS,
    "cuota_estado": _DOS,
    "ventajas_estado": _DOS,
    "entrenamientos_estado": _TRES,
    "articulos_estado": _TRES,
    "asociacion_estado": _DOS,
}


def _lista(valores: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


class Aviso(Base):
    """Una comunicación a una persona sobre su cuota (data-model.md `avisos`)."""

    __tablename__ = "avisos"
    __table_args__ = (
        CheckConstraint(f"tipo IN ({_lista(TIPOS_AVISO)})", name="tipo_valido"),
        CheckConstraint(f"estado IN ({_lista(ESTADOS_AVISO)})", name="estado_valido"),
        CheckConstraint(f"motivo_omision IN ({_lista(MOTIVOS_OMISION)})", name="motivo_valido"),
        CheckConstraint(
            "(estado = 'omitido') = (motivo_omision IS NOT NULL)", name="omision_completa"
        ),
        CheckConstraint(
            "(estado = 'pendiente') = (resuelto_en IS NULL)", name="resolucion_completa"
        ),
        CheckConstraint("reenvio = (clave IS NULL)", name="clave_o_reenvio"),
        CheckConstraint(
            f"(tipo IN ({_lista(RECORDATORIOS)})) = (dias IS NOT NULL)", name="dias_en_recordatorio"
        ),
        CheckConstraint("dias BETWEEN 0 AND 366", name="dias_validos"),
        CheckConstraint(
            "num_nonnulls(anualidad_id, pago_id, suscripcion_id) > 0", name="referencia_presente"
        ),
        Index("ix_avisos_estado_debido_en", "estado", "debido_en", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    tipo: Mapped[str] = mapped_column(String(25), nullable=False)
    # Días de aviso; en un reenvío, los que faltan.
    dias: Mapped[int | None] = mapped_column(SmallInteger)
    anualidad_id: Mapped[int | None] = mapped_column(
        ForeignKey("anualidades.id", ondelete="RESTRICT"), index=True
    )
    pago_id: Mapped[int | None] = mapped_column(ForeignKey("pagos.id", ondelete="RESTRICT"))
    suscripcion_id: Mapped[int | None] = mapped_column(
        ForeignKey("suscripciones.id", ondelete="RESTRICT")
    )
    # Identidad de negocio (research R2); nula solo en los reenvíos.
    clave: Mapped[str | None] = mapped_column(String(120), unique=True)
    reenvio: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    debido_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    estado: Mapped[str] = mapped_column(String(10), nullable=False, server_default="pendiente")
    motivo_omision: Mapped[str | None] = mapped_column(String(25))
    correo_id: Mapped[int | None] = mapped_column(
        ForeignKey("correos.id", ondelete="SET NULL"), unique=True
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA
    )
    resuelto_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AjustesArea(Base):
    """Los ajustes del área: una sola fila, creada por la migración (data-model.md, R14)."""

    __tablename__ = "ajustes_area"
    __table_args__ = (
        CheckConstraint("id = 1", name="fila_unica"),
        CheckConstraint(
            "cardinality(dias_aviso) <= 5 AND 1 <= ALL (dias_aviso) AND 90 >= ALL (dias_aviso)"
            " AND array_position(dias_aviso, NULL) IS NULL",
            name="dias_validos",
        ),
        CheckConstraint("horas_alerta BETWEEN 2 AND 72", name="horas_validas"),
        CheckConstraint(
            "pasaporte_acceso IN ('cerrado', 'cuentas', 'socios')", name="pasaporte_acceso_valido"
        ),
        *(
            CheckConstraint(f"{columna} IN ({_lista(valores)})", name=f"{columna}_valido")
            for columna, valores in ESTADOS_MODULO.items()
        ),
    )

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    dias_aviso: Mapped[list[int]] = mapped_column(
        ARRAY(SmallInteger), nullable=False, server_default=text("'{30,7,1}'")
    )
    aviso_caducidad: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    horas_alerta: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="3")
    # Feature 019 (R10): quién usa el Pasaporte. Nace cerrado hasta que la asociación lo confirme.
    pasaporte_acceso: Mapped[str] = mapped_column(
        String(10), nullable=False, server_default="cerrado"
    )
    # Feature 024 (P43): escribir a los socios sin su consentimiento. Nace apagado hasta que la
    # asociación confirme su base legal.
    informacion_a_socios: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    # Feature 025 (P46, R1): el estado de cada módulo. Al instalar, lo que hace falta para tener una
    # cuenta y pagar la cuota; lo demás lo abre la asociación cuando está listo. El del Pasaporte
    # sale de su acceso y de la pausa.
    registro_estado: Mapped[str] = mapped_column(
        String(8), nullable=False, server_default="abierto"
    )
    cuota_estado: Mapped[str] = mapped_column(String(8), nullable=False, server_default="abierto")
    ventajas_estado: Mapped[str] = mapped_column(
        String(8), nullable=False, server_default="abierto"
    )
    entrenamientos_estado: Mapped[str] = mapped_column(
        String(8), nullable=False, server_default="cerrado"
    )
    articulos_estado: Mapped[str] = mapped_column(
        String(8), nullable=False, server_default="cerrado"
    )
    asociacion_estado: Mapped[str] = mapped_column(
        String(8), nullable=False, server_default="cerrado"
    )
    pasaporte_en_pausa: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=AHORA, onupdate=AHORA
    )
