"""Horario de los avisos y días de calendario (feature 017, decisión P32; research R5).

Los recordatorios y el aviso de caducidad salen de 9:00 a 21:00, hora peninsular. Los «días antes»
son días del calendario peninsular: «1 día antes» es la víspera, no las 24 horas previas.
"""

from datetime import UTC, date, datetime, time, timedelta

from app.services.fechas import MADRID

DESDE = time(9)
HASTA = time(21)


def dia_peninsular(instante: datetime) -> date:
    return instante.astimezone(MADRID).date()


def apertura(dia: date) -> datetime:
    """Las 9:00 peninsulares de ese día. Ningún cambio de hora cae a esa hora."""
    return datetime.combine(dia, DESDE, tzinfo=MADRID).astimezone(UTC)


def abierto(ahora: datetime) -> bool:
    return DESDE <= ahora.astimezone(MADRID).time() < HASTA


def siguiente_apertura(ahora: datetime) -> datetime:
    """`ahora`, si se puede enviar ya; si no, las 9:00 siguientes."""
    if abierto(ahora):
        return ahora
    dia = dia_peninsular(ahora)
    if ahora.astimezone(MADRID).time() >= HASTA:
        dia += timedelta(days=1)
    return apertura(dia)


def cierre(ahora: datetime) -> datetime:
    """Las 21:00 peninsulares de ese día. Ningún cambio de hora cae a esa hora."""
    return datetime.combine(dia_peninsular(ahora), HASTA, tzinfo=MADRID).astimezone(UTC)


def dias_hasta(ahora: datetime, fecha: datetime) -> int:
    """Días de calendario que faltan."""
    return (dia_peninsular(fecha) - dia_peninsular(ahora)).days
