"""Quién recibe un envío masivo y, si no lo recibe, por qué (feature 024, research R2).

`motivo_sql` es la única regla. Con ella se cuenta antes de confirmar (`contar`), se generan los
correos (`destinatarios`) y se comprueba cada uno justo antes de entregarlo (`motivo_de`): el número
que se confirma y lo que se envía no pueden decir cosas distintas (FR-012, FR-025).

La vigencia y la modalidad son las del listado de socios (`membresia.expr_estado` y
`expr_plan_mostrado`). Este módulo no sabe de correos: solo responde a quién.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, Select, case, func, literal, select, true
from sqlalchemy.orm import Session

from app.models import Cuenta, Socio
from app.services import membresia

CUENTA_NO_ACTIVA = "cuenta_no_activa"
SIN_VERIFICAR = "sin_verificar"
FUERA = "fuera_de_audiencia"
SIN_CONSENTIMIENTO = "sin_consentimiento"
# En el orden en que se comprueban: de quien cumple varios se dice el primero.
MOTIVOS = (CUENTA_NO_ACTIVA, SIN_VERIFICAR, FUERA, SIN_CONSENTIMIENTO)


@dataclass(frozen=True)
class Audiencia:
    """A quién va: el tipo de envío, el grupo y, si procede, la modalidad."""

    categoria: str
    grupo: str
    plan_id: int | None = None


@dataclass(frozen=True)
class Recuento:
    destinatarios: int
    # Solo los motivos con alguna persona, en el orden de `MOTIVOS`.
    excluidos: tuple[tuple[str, int], ...]


def _en_grupo(a: Audiencia, ahora: datetime) -> ColumnElement[bool]:
    estado = membresia.expr_estado(ahora)
    if a.grupo == "cuentas":
        return true()
    if a.grupo == "antiguos":
        return estado == "caducada"
    if a.grupo == "modalidad":
        return (estado == "activa") & (membresia.expr_plan_mostrado(ahora) == a.plan_id)
    return estado == "activa"


def motivo_sql(a: Audiencia, ahora: datetime) -> ColumnElement[str | None]:
    """Nulo si la persona lo recibe; si no, el primer motivo. Sobre `cuentas` y su `socios`."""
    motivos = [
        (Cuenta.estado != "activa", literal(CUENTA_NO_ACTIVA)),
        (Cuenta.correo_verificado_en.is_(None), literal(SIN_VERIFICAR)),
        (~_en_grupo(a, ahora), literal(FUERA)),
    ]
    if a.categoria == "novedades":
        motivos.append((~Cuenta.acepta_comunicaciones, literal(SIN_CONSENTIMIENTO)))
    return case(*motivos, else_=None)


def _con_socio(consulta: Select) -> Select:
    return consulta.select_from(Cuenta).outerjoin(Socio, Socio.cuenta_id == Cuenta.id)


def contar(db: Session, a: Audiencia, ahora: datetime) -> Recuento:
    """Cuántas personas del grupo lo reciben y cuántas no, por motivo.

    Quien no es del grupo no cuenta como excluido, y una cuenta dada de baja ya no es de nadie.
    """
    motivo = motivo_sql(a, ahora).label("motivo")
    filas = db.execute(
        _con_socio(select(motivo, func.count()))
        .where(Cuenta.estado != "baja", _en_grupo(a, ahora))
        .group_by(motivo)
    ).all()
    por_motivo = {m: n for m, n in filas}
    return Recuento(
        por_motivo.get(None, 0),
        tuple((m, por_motivo[m]) for m in MOTIVOS if m in por_motivo),
    )


def destinatarios(a: Audiencia, ahora: datetime, *columnas: ColumnElement) -> Select:
    """Las cuentas que lo reciben, para generar sus correos con un solo `INSERT … SELECT`."""
    return _con_socio(select(*columnas)).where(motivo_sql(a, ahora).is_(None))


def motivo_de(db: Session, a: Audiencia, cuenta_id: int, ahora: datetime) -> str | None:
    """Por qué esa persona ya no lo recibe, o nulo si sigue procediendo (FR-025)."""
    fila = db.execute(
        _con_socio(select(motivo_sql(a, ahora))).where(Cuenta.id == cuenta_id)
    ).first()
    return CUENTA_NO_ACTIVA if fila is None else fila[0]
