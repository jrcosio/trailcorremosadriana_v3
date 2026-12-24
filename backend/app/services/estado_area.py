"""Cómo está el área, para quien la opera desde la terminal (feature 025, US4; FR-041, R16).

Lo mismo que el resumen del panel, sin entrar en él: una línea por dato y, al final, lo que
necesita atención. Sin nombres ni direcciones.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Aviso, Correo, IncidenciaPago
from app.services import ajustes_area, lotes, modulos
from app.services.fechas import MADRID

UN_DIA = timedelta(days=1)


@dataclass
class Estado:
    lineas: list[str] = field(default_factory=list)
    atencion: list[str] = field(default_factory=list)


def cuando(instante: datetime | None) -> str:
    if instante is None:
        return "nunca"
    return f"{instante.astimezone(MADRID):%d/%m/%Y a las %H:%M}"


def _n(cuantos: int, uno: str, varios: str) -> str:
    return f"{cuantos} {uno if cuantos == 1 else varios}"


def _contar(db: Session, *condiciones) -> int:
    return db.scalar(select(func.count()).where(*condiciones)) or 0


def mirar(db: Session, ajustes: Settings, ahora: datetime) -> Estado:
    e = Estado()
    horas = ajustes_area.leer(db).horas_alerta
    for s in lotes.salud(db, horas, ajustes, ahora):
        if s.nombre == lotes.CONCILIACION and not ajustes.pagos_configurados:
            e.lineas.append(f"{s.titulo}: no hace falta, Stripe no está configurado")
            continue
        e.lineas.append(f"{s.titulo}: última vez bien, {cuando(s.ultimo_exito_en)}")
        if s.alerta is not None:
            e.atencion.append(f"{s.titulo}: {s.alerta}")
        elif s.ultimo_error is not None:
            e.atencion.append(f"{s.titulo}: la última vez terminó con error ({s.ultimo_error}).")

    # Los de los envíos masivos esperan su turno y su horario: no indican ningún atasco.
    en_cola = Correo.estado.in_(("pendiente", "enviando"))
    normales = _contar(db, en_cola, Correo.envio_id.is_(None))
    masivos = _contar(db, en_cola, Correo.envio_id.is_not(None))
    e.lineas.append(f"Correos en la cola: {normales}, y {masivos} de envíos masivos")
    limite = ahora - timedelta(hours=horas)
    atascados = _contar(
        db,
        en_cola,
        Correo.envio_id.is_(None),
        Correo.creado_en < limite,
        # Un recordatorio puede esperar a las 9:00: se le cuenta desde que podía salir. Con cada
        # intento fallido esa hora avanza, así que ahí manda el haberlo intentado.
        or_(Correo.intentos > 0, Correo.disponible_en < limite),
    )
    if atascados:
        e.atencion.append(
            f"{_n(atascados, 'correo lleva', 'correos llevan')} más de {horas} h en la cola. "
            "Mira por qué en el registro del servicio «worker»."
        )

    # Un aviso fallido se reintenta en el panel. De los demás correos solo cuentan los de hoy: a
    # quien no le llegó su enlace ya habrá pedido otro.
    avisos = _contar(db, Aviso.estado == "fallido")
    otros = _contar(
        db,
        Correo.estado == "fallido",
        Correo.intentado_en >= ahora - UN_DIA,
        ~select(Aviso.id).where(Aviso.correo_id == Correo.id).exists(),
    )
    e.lineas.append(f"Fallidos: avisos de la cuota, {avisos}; otros correos en un día, {otros}")
    if avisos:
        e.atencion.append(
            f"{_n(avisos, 'aviso fallido', 'avisos fallidos')} por reintentar en el panel, "
            "«Avisos»."
        )
    if otros:
        e.atencion.append(
            f"{_n(otros, 'correo ha fallado', 'correos han fallado')} en las últimas 24 horas."
        )

    abiertas = _contar(db, IncidenciaPago.estado == "abierta")
    e.lineas.append(f"Incidencias de pago abiertas: {abiertas}")
    if abiertas:
        e.atencion.append(
            f"{_n(abiertas, 'incidencia de pago abierta', 'incidencias de pago abiertas')}: "
            "se revisa en el panel, «Pagos»."
        )

    for clave, estado in modulos.estados(db).items():
        leido = "en pausa" if estado == modulos.PAUSA else estado
        e.lineas.append(f"Módulo «{modulos.MODULOS[clave].titulo}»: {leido}")
    return e
