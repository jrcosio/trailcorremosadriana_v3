"""Ayudante de las pruebas de los avisos (feature 017, research R18).

`Avisador` es el servidor con el reloj en la mano: `lote` es la tarea de cada hora y `enviar`, el
`worker`. Nada depende de la hora real.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.correo.transporte import TransporteMemoria
from app.services import avisos, correo
from app.services.fechas import MADRID
from tests.conftest import consultar

HORA = timedelta(hours=1)
DIA = timedelta(days=1)


def madrid(anio: int, mes: int, dia: int, hora: int = 12, minuto: int = 0) -> datetime:
    """Una hora peninsular como instante UTC."""
    return datetime(anio, mes, dia, hora, minuto, tzinfo=MADRID).astimezone(UTC)


class Avisador:
    def __init__(self, base: str) -> None:
        self.base = base
        self.engine = create_engine(base)
        self.fabrica = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.transporte = TransporteMemoria()
        self.ajustes = Settings(area_activa="si", database_url=base)

    def cerrar(self) -> None:
        self.engine.dispose()

    def lote(self, ahora: datetime) -> avisos.ResultadoAvisos:
        return avisos.procesar(self.fabrica, self.ajustes, ahora)

    def enviar(self, ahora: datetime) -> correo.ResultadoLote:
        return correo.procesar_lote(
            self.fabrica, self.transporte, ahora, limite=500, reloj=lambda: ahora
        )

    def hora(self, ahora: datetime) -> int:
        """La tarea y después el `worker`. Devuelve cuántos correos han salido."""
        self.lote(ahora)
        return self.enviar(ahora).enviados

    def recorrer(self, desde: datetime, hasta: datetime) -> list[tuple[datetime, str]]:
        """Hora a hora; devuelve cuándo salió cada correo y su asunto."""
        salidas = []
        ahora = desde
        while ahora <= hasta:
            antes = len(self.transporte.enviados)
            self.hora(ahora)
            salidas += [(ahora, m.asunto) for m in self.transporte.enviados[antes:]]
            ahora += HORA
        return salidas

    def filas(self, sql: str, **p) -> list[dict[str, Any]]:
        return [dict(f._mapping) for f in consultar(self.base, sql, **p)]

    def avisos(self) -> list[dict[str, Any]]:
        return self.filas("SELECT * FROM avisos ORDER BY id")

    def resumen(self) -> list[tuple]:
        """Tipo, días, estado y motivo de cada aviso, en orden de creación."""
        return [(a["tipo"], a["dias"], a["estado"], a["motivo_omision"]) for a in self.avisos()]

    def en_base(self, hacer) -> Any:
        with Session(self.engine, expire_on_commit=False) as db:
            resultado = hacer(db)
            db.commit()
            return resultado

    def configurar(self, **valores) -> None:
        cambios = ", ".join(f"{c} = :{c}" for c in valores)
        consultar(self.base, f"UPDATE ajustes_area SET {cambios}", **valores)  # noqa: S608
