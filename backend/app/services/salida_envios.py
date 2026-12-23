"""Cómo salen los envíos masivos (feature 024, research R4 a R9).

Lo usa solo la cola de correo (`correo.procesar_lote`), en este orden: `empezar` genera los correos
de los que han llegado a su hora; `reclamar` toma uno, si el horario y el ritmo lo permiten;
`preparar` lo comprueba y lo compone en el último momento, y `terminar` cierra lo acabado.

Un reinicio en cualquier punto no pierde ni repite a nadie: los correos nacen todos a la vez, en la
transacción que empieza el envío, y la clave única impide que una persona tenga dos.
"""

from dataclasses import replace
from datetime import datetime, timedelta

from sqlalchemy import exists, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.correo import plantillas
from app.models import Correo, Cuenta, Envio
from app.services import audiencias, baja, correo, envios, horario

VENTANA = timedelta(seconds=60)
# Cerrojo de transacción de «contar y reclamar»: dos procesos no pueden pasarse del ritmo a la vez.
CERROJO_RITMO = 240_024


def _se_puede(s: Settings, ahora: datetime) -> bool:
    """Con el área apagada no sale nada: su enlace de baja no funcionaría (FR-020, FR-036)."""
    return s.area_encendida and horario.abierto(ahora)


# ── Empezar (R4) ─────────────────────────────────────────────────────────────────────────────


def _generar(db: Session, e: Envio, ahora: datetime) -> int:
    """Un correo por persona, con la misma regla con la que se contaron (FR-015, FR-021).

    Sin dirección ni texto: los de verdad son los que haya al entregarlo (R8).
    """
    clave = func.concat("envio:", e.id, ":", Cuenta.id)
    quienes = audiencias.destinatarios(
        envios.audiencia_de(e),
        ahora,
        Cuenta.id,
        literal(""),
        literal(envios.PLANTILLA),
        clave,
        literal(e.id),
        literal(ahora),
    ).order_by(Cuenta.id)
    columnas = ["cuenta_id", "destinatario", "plantilla", "clave_unica", "envio_id"]
    return db.execute(
        insert(Correo)
        .from_select([*columnas, "disponible_en"], quienes)
        .on_conflict_do_nothing(index_elements=[Correo.clave_unica]),
        execution_options={"preserve_rowcount": True},
    ).rowcount


def empezar(db: Session, s: Settings, ahora: datetime) -> None:
    """Los programados que han llegado a su hora, cada uno en su transacción: o todo o nada."""
    if not _se_puede(s, ahora):
        return
    while True:
        e = db.scalar(
            select(Envio)
            .where(Envio.estado == "programado", Envio.programado_para <= ahora)
            .order_by(Envio.programado_para, Envio.id)
            .limit(1)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if e is None:
            db.commit()
            return
        avisos = [f.aviso for f in envios.lo_que_falta(db, e) if f.aviso]
        if avisos:
            # Ha cambiado algo desde que se programó: que lo decida una persona (FR-026).
            envios.devolver(e, avisos[0])
            envios.auditar(db, e, "devuelto", aviso=avisos[0])
        else:
            e.estado = "enviando"
            e.iniciado_en = ahora
            e.version += 1
            db.flush()
            envios.auditar(db, e, "iniciado", destinatarios=_generar(db, e, ahora))
        db.commit()


# ── Reclamar (R5 y R6) ───────────────────────────────────────────────────────────────────────


def reclamar(db: Session, s: Settings, ahora: datetime) -> correo.Reclamado | None:
    """El siguiente, o ninguno si no hay, no es hora o ya se ha llegado al ritmo máximo.

    Cuentan los intentos de cualquier correo en los últimos 60 segundos, pero solo esperan los de
    los envíos (FR-024).
    """
    if not _se_puede(s, ahora):
        return None
    db.execute(select(func.pg_advisory_xact_lock(CERROJO_RITMO)))
    recientes = db.scalar(select(func.count()).where(Correo.intentado_en > ahora - VENTANA)) or 0
    reclamados = []
    if recientes < s.correo_max_por_minuto:
        reclamados = correo.tomar(db, ahora, 1, Correo.envio_id.is_not(None))
        for fila in reclamados:
            fila.intentado_en = ahora
    tomado = [correo.Reclamado.de(fila) for fila in reclamados]
    db.commit()
    return tomado[0] if tomado else None


# ── Comprobar y componer en el último momento (R8) ───────────────────────────────────────────


def preparar(db: Session, s: Settings, correo_id: int, ahora: datetime) -> correo.Preparado:
    """El mensaje para esa persona, o por qué ya no se le escribe (FR-025)."""
    e, cuenta_id = db.execute(
        select(Envio, Correo.cuenta_id)
        .join(Correo, Correo.envio_id == Envio.id)
        .where(Correo.id == correo_id)
    ).one()
    if e.estado != "enviando":
        return correo.Preparado(motivo=envios.DETENIDO)
    if cuenta_id is None:
        return correo.Preparado(motivo=audiencias.CUENTA_NO_ACTIVA)
    motivo = audiencias.motivo_de(db, envios.audiencia_de(e), cuenta_id, ahora)
    if motivo is not None:
        return correo.Preparado(motivo=motivo)
    cuenta = db.get_one(Cuenta, cuenta_id)
    codigo = baja.codigo(s, cuenta_id)
    datos = envios.datos_del_correo(db, s, e, cuenta.nombre, codigo)
    mensaje = plantillas.renderizar(envios.PLANTILLA, cuenta.correo, datos)
    if e.categoria == "novedades":
        # Baja en un clic desde el programa de correo (FR-028, RFC 8058).
        cabeceras = (
            ("List-Unsubscribe", f"<{baja.enlace_un_clic(s, codigo)}>"),
            ("List-Unsubscribe-Post", "List-Unsubscribe=One-Click"),
        )
        mensaje = replace(mensaje, cabeceras=cabeceras)
    return correo.Preparado(mensaje)


# ── Terminar (R9) ────────────────────────────────────────────────────────────────────────────


def terminar(db: Session, ahora: datetime) -> None:
    """Cierra los que ya no tienen correos por salir, lo cerrara quien lo cerrara.

    En uno detenido puede quedar alguno: el que se estaba entregando y falló, o el de un proceso
    que murió. Tampoco sale.
    """
    db.execute(
        update(Correo)
        .where(
            Correo.envio_id.in_(select(Envio.id).where(Envio.estado == "detenido")),
            or_(
                Correo.estado == "pendiente",
                (Correo.estado == "enviando") & (Correo.reclamado_hasta < ahora),
            ),
        )
        .values(estado="cancelado", motivo_omision=envios.DETENIDO, reclamado_hasta=None)
    )
    por_salir = exists().where(
        Correo.envio_id == Envio.id, Correo.estado.in_(("pendiente", "enviando"))
    )
    db.execute(
        update(Envio)
        .where(Envio.estado == "enviando", ~por_salir)
        .values(estado="enviado", terminado_en=ahora, version=Envio.version + 1)
    )
    db.commit()
