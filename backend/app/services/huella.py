"""Los textos que la baja vacía en las tablas que se conservan (feature 025, US7; research R9).

De una persona dada de baja quedan sus cuotas, sus pagos y sus pedidos, sin su nombre. Tampoco puede
quedar lo que alguien escribió de ella, ni cómo llamó a sus archivos (FR-031). Qué se hizo, quién y
cuándo no cambia: ni fechas, ni importes, ni las acciones de la auditoría.
"""

from sqlalchemy import String, and_, cast, or_, select, update
from sqlalchemy.orm import Session

from app.models import (
    Anualidad,
    ArchivoPrivado,
    Auditoria,
    DesignacionOrganizador,
    IncidenciaPago,
    InscripcionQuedada,
    Pago,
    Pedido,
    Socio,
)
from app.services import economia, renovacion

# Donde la base exige un texto. No dice que hubo una baja: el panel lo enseña tras «Motivo:».
RETIRADO = "Ya no se conserva."


def vaciar(db: Session, cuenta_id: int) -> None:
    """Quien llama ya tiene la cuenta bloqueada y vacía sus propios campos. No hace `commit`.

    Va antes de registrar la baja: el motivo que deja quien se va sí se conserva.
    Lo que escribió el sistema se queda: son frases fijas que no hablan de nadie.
    """
    db.execute(
        update(Socio)
        .where(Socio.cuenta_id == cuenta_id, Socio.motivo_suspension.is_not(None))
        .values(motivo_suspension=RETIRADO)
    )
    suyas = Anualidad.socio_id.in_(select(Socio.id).where(Socio.cuenta_id == cuenta_id))
    db.execute(
        update(Anualidad).where(suyas, Anualidad.motivo.is_not(None)).values(motivo=RETIRADO)
    )
    db.execute(
        update(Anualidad)
        .where(suyas, Anualidad.motivo_revocacion != economia.MOTIVO_REVOCACION)
        .values(motivo_revocacion=RETIRADO)
    )
    db.execute(
        update(DesignacionOrganizador)
        .where(
            DesignacionOrganizador.cuenta_id == cuenta_id,
            DesignacionOrganizador.motivo.is_not(None),
        )
        .values(motivo=RETIRADO)
    )
    sus_pagos = select(Pago.id).where(Pago.cuenta_id == cuenta_id)
    db.execute(
        update(IncidenciaPago)
        .where(
            (IncidenciaPago.cuenta_id == cuenta_id) | IncidenciaPago.pago_id.in_(sus_pagos),
            IncidenciaPago.nota_resolucion != renovacion.COBRO_RECUPERADO,
        )
        .values(nota_resolucion=RETIRADO)
    )
    _vaciar_motivos_auditados(db, cuenta_id)
    # Los que nadie llegó a usar los borra la limpieza diaria, con su contenido.
    db.execute(
        update(ArchivoPrivado)
        .where(ArchivoPrivado.subido_por_cuenta == cuenta_id)
        .values(nombre_original=None)
    )


def _vaciar_motivos_auditados(db: Session, cuenta_id: int) -> None:
    """Son los mismos textos de su ficha, y pueden decir su nombre. La fila se queda.

    Es lo único que la aplicación cambia de la auditoría. Los del sistema también se vacían: su
    causa consta en `datos`.
    """
    socio = select(cast(Socio.id, String)).where(Socio.cuenta_id == cuenta_id)
    pedidos = select(cast(Pedido.id, String)).where(Pedido.cuenta_id == cuenta_id)
    plazas = select(cast(InscripcionQuedada.id, String)).where(
        InscripcionQuedada.cuenta_id == cuenta_id
    )
    de_ella = or_(
        and_(Auditoria.entidad == "cuenta", Auditoria.entidad_id == str(cuenta_id)),
        and_(Auditoria.entidad == "socio", Auditoria.entidad_id.in_(socio)),
        and_(Auditoria.entidad == "pedido", Auditoria.entidad_id.in_(pedidos)),
        and_(
            Auditoria.accion == "quedada.plaza_liberada",
            Auditoria.datos["inscripcion"].astext.in_(plazas),
        ),
    )
    db.execute(update(Auditoria).where(de_ella, Auditoria.motivo.is_not(None)).values(motivo=None))
