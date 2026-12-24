"""La limpieza diaria: borra lo que ha cumplido su plazo (feature 025, US10; research R10 y R11).

Cada parte se confirma por separado: si una falla, las demás se hacen igual y el fallo queda a la
vista en el panel (FR-036). Los plazos están en `inventario.py`. No toca anualidades, pagos,
renovaciones, pedidos ni auditoría.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, delete, exists, func, select, text, update
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models import (
    Base,
    Correo,
    Cuenta,
    EventoStripe,
    IncidenciaPago,
    SesionCuenta,
    TokenCuenta,
)
from app.services import (
    archivos_privados,
    auditoria,
    clasificaciones,
    cuentas,
    limites,
    membresia,
    sesiones,
    sesiones_cuenta,
)
from app.services.inventario import RASTRO, REGISTRO_MESES
from app.storage import Almacenamiento, AlmacenamientoNoDisponible

registro = logging.getLogger(__name__)

# Los contadores del área duran hasta una hora; el del panel, lo que se haya configurado.
VENTANA_AREA = timedelta(minutes=60)
HORAS_SIN_USAR = 24
# Una cuenta que alguien está tocando se deja para mañana, sin hacer esperar a nadie (R11).
ESPERA_CUENTA = "300ms"
# En lo demás: si algo tiene bloqueada una fila tanto tiempo, la parte falla y se ve en el panel.
ESPERA = "10s"
CERRADOS = ("enviado", "fallido", "cancelado")

TITULOS = {
    "sesiones": "sesiones",
    "enlaces": "enlaces",
    "limites": "contadores de intentos",
    "cuentas": "cuentas sin confirmar",
    "correos": "direcciones de correos",
    "avisos_stripe": "avisos de Stripe",
    "subidas": "archivos sin usar",
}


@dataclass
class Resultado:
    borrado: dict[str, int] = field(default_factory=dict)
    # Las partes que no se han podido hacer.
    fallos: list[str] = field(default_factory=list)


class Incompleta(Exception):
    """Una parte que ha podido con unos y no con otros: lo hecho, hecho está."""

    def __init__(self, cuantos: int):
        super().__init__(cuantos)
        self.cuantos = cuantos


@dataclass(frozen=True)
class Encargo:
    """Lo que necesita cada parte. `cerrar` confirma o, en una simulación, deshace."""

    db: Session
    ajustes: Settings
    almacenamiento: Almacenamiento
    ahora: datetime
    simular: bool

    def cerrar(self) -> None:
        if self.simular:
            self.db.rollback()
        else:
            self.db.commit()


def _esperar_como_mucho(db: Session, cuanto: str) -> None:
    """Para la transacción en curso."""
    db.execute(text(f"SET LOCAL lock_timeout = '{cuanto}'"))


def _hace_meses(ahora: datetime, meses: int) -> datetime:
    return membresia.sumar_meses(ahora, -meses)


def _sesiones(e: Encargo) -> int:
    return sesiones.limpiar_antiguas(e.db, e.ahora) + sesiones_cuenta.limpiar_antiguas(
        e.db, e.ahora
    )


def _enlaces(e: Encargo) -> int:
    return cuentas.limpiar_enlaces(e.db, e.ahora)


def _limites(e: Encargo) -> int:
    ventana = max(timedelta(minutes=e.ajustes.login_ventana_minutos), VENTANA_AREA)
    return limites.limpiar_caducados(e.db, ventana, e.ahora)


# ── Cuentas que nunca confirmaron su correo (P48, FR-035, R11) ───────────────────────────────


def _algo_asociado() -> list[ColumnElement[bool]]:
    """Una condición por cada clave foránea que apunta a `cuentas`.

    Sale de los modelos: una tabla nueva cuenta sin tocar nada aquí. No cuentan las sesiones ni los
    enlaces, que se van con la cuenta, ni los correos ya cerrados, que pierden su dirección. Uno que
    todavía espera sí: mañana se verá.
    """
    solas = {SesionCuenta.__tablename__, TokenCuenta.__tablename__, Correo.__tablename__}
    condiciones: list[ColumnElement[bool]] = [
        exists().where(Correo.cuenta_id == Cuenta.id, Correo.estado.not_in(CERRADOS))
    ]
    for tabla in Base.metadata.sorted_tables:
        if tabla.name in solas:
            continue
        condiciones += [
            exists().where(columna == Cuenta.id)
            for columna in tabla.columns
            if any(fk.column.table.name == Cuenta.__tablename__ for fk in columna.foreign_keys)
        ]
    return condiciones


def _sin_confirmar(limite: datetime) -> list[ColumnElement[bool]]:
    return [
        Cuenta.correo_verificado_en.is_(None),
        Cuenta.estado == "activa",
        Cuenta.invitada_en.is_(None),
        Cuenta.creado_en < limite,
        ~exists().where(TokenCuenta.cuenta_id == Cuenta.id, TokenCuenta.creado_en >= limite),
        *(~c for c in _algo_asociado()),
    ]


def _borrar_cuenta(e: Encargo, cuenta_id: int, condiciones: list[ColumnElement[bool]]) -> bool:
    """Bloquea la cuenta y vuelve a mirar: puede haberse confirmado mientras tanto."""
    _esperar_como_mucho(e.db, ESPERA_CUENTA)
    e.db.execute(select(Cuenta.id).where(Cuenta.id == cuenta_id).with_for_update())
    # Otra consulta, y no la misma: ve lo que se confirmó mientras se esperaba el bloqueo.
    if e.db.scalar(select(Cuenta.id).where(Cuenta.id == cuenta_id, *condiciones)) is None:
        return False
    # Los correos se quedan sin cuenta al borrarla: antes pierden su dirección y sus datos.
    e.db.execute(
        update(Correo).where(Correo.cuenta_id == cuenta_id).values(destinatario="", datos={})
    )
    e.db.execute(delete(Cuenta).where(Cuenta.id == cuenta_id))
    auditoria.registrar(
        e.db,
        "sistema",
        None,
        "cuenta.eliminada",
        "cuenta",
        cuenta_id,
        datos={"motivo": "sin_confirmar"},
    )
    e.db.flush()
    return True


def _cuentas(e: Encargo) -> int:
    condiciones = _sin_confirmar(e.ahora - RASTRO)
    candidatas = e.db.scalars(select(Cuenta.id).where(*condiciones).order_by(Cuenta.id)).all()
    e.db.rollback()
    borradas = 0
    for cuenta_id in candidatas:
        try:
            borrada = _borrar_cuenta(e, cuenta_id, condiciones)
        except OperationalError as exc:
            e.db.rollback()
            if getattr(exc.orig, "sqlstate", None) != "55P03":  # lock_not_available
                raise
            continue
        if borrada:
            e.cerrar()
            borradas += 1
        else:
            e.db.rollback()
    return borradas


# ── Correos y avisos de Stripe (P47) ─────────────────────────────────────────────────────────


def _correos(e: Encargo) -> int:
    ultima_vez = func.greatest(
        Correo.creado_en, Correo.disponible_en, Correo.intentado_en, Correo.enviado_en
    )
    return e.db.execute(
        update(Correo)
        .where(
            Correo.estado.in_(CERRADOS),
            Correo.destinatario != "",
            ultima_vez < _hace_meses(e.ahora, REGISTRO_MESES),
        )
        .values(destinatario="", datos={})
    ).rowcount


def _avisos_stripe(e: Encargo) -> int:
    """Una incidencia abierta conserva su aviso; una resuelta conserva su texto y lo suelta."""
    limite = _hace_meses(e.ahora, REGISTRO_MESES)
    antiguos = select(EventoStripe.id).where(
        EventoStripe.recibido_en < limite,
        ~exists().where(
            IncidenciaPago.evento_id == EventoStripe.id, IncidenciaPago.estado == "abierta"
        ),
    )
    ids = e.db.scalars(antiguos).all()
    if not ids:
        return 0
    e.db.execute(
        update(IncidenciaPago).where(IncidenciaPago.evento_id.in_(ids)).values(evento_id=None)
    )
    return e.db.execute(delete(EventoStripe).where(EventoStripe.id.in_(ids))).rowcount


def _subidas(e: Encargo) -> int:
    borradas = clasificaciones.limpiar_caducadas(e.db, e.ahora)
    e.cerrar()
    sueltos = [a.id for a in archivos_privados.huerfanos(e.db, HORAS_SIN_USAR, e.ahora)]
    if e.simular:
        return borradas + len(sueltos)
    fallos = 0
    for archivo_id in sueltos:
        try:
            borradas += archivos_privados.borrar(e.db, e.almacenamiento, archivo_id)
        except AlmacenamientoNoDisponible:  # uno que no se deja no impide los demás
            fallos += 1
    if fallos:
        raise Incompleta(borradas)
    return borradas


# ── La orden ─────────────────────────────────────────────────────────────────────────────────

PARTES: dict[str, Callable[[Encargo], int]] = {
    "sesiones": _sesiones,
    "enlaces": _enlaces,
    "limites": _limites,
    "cuentas": _cuentas,
    "correos": _correos,
    "avisos_stripe": _avisos_stripe,
    "subidas": _subidas,
}


def limpiar(
    fabrica: sessionmaker[Session],
    ajustes: Settings,
    almacenamiento: Almacenamiento,
    ahora: datetime,
    simular: bool = False,
) -> Resultado:
    """Hace cada parte en su propia sesión. Con `simular`, cuenta lo que borraría y lo deshace."""
    resultado = Resultado()
    for nombre, hacer in PARTES.items():
        try:
            with fabrica() as db:
                e = Encargo(db, ajustes, almacenamiento, ahora, simular)
                _esperar_como_mucho(db, ESPERA)
                cuantos = hacer(e)
                e.cerrar()
        except Exception as exc:  # un fallo en una parte no impide las demás (FR-036)
            if isinstance(exc, DBAPIError) and exc.connection_invalidated:
                raise
            # Solo el tipo: el texto de un error de la base puede llevar datos de la fila.
            registro.error("Limpieza de %s sin terminar: %s", nombre, type(exc).__name__)
            resultado.borrado[nombre] = exc.cuantos if isinstance(exc, Incompleta) else 0
            resultado.fallos.append(nombre)
        else:
            resultado.borrado[nombre] = cuantos
    return resultado


def en_una_linea(r: Resultado) -> str:
    return ", ".join(f"{TITULOS[n]}: {cuantos}" for n, cuantos in r.borrado.items())
