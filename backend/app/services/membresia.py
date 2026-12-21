"""Membresía del Área Peñasagra: fechas, estado calculado y concesión de anualidades.

Feature 014 (research R1–R7, R15 y R16). El estado nunca se guarda: se calcula en cada petición
a partir de las anualidades **no revocadas** y de la suspensión del socio, con un `ahora`
explícito. Hay dos implementaciones de la misma regla: en Python para una cuenta (área, ficha y
carnet) y en SQL para el listado, los filtros, la exportación y el resumen. Una prueba las
compara (SC-006).

Como en `cuentas`, las operaciones no hacen `commit`: lo hace la ruta.
"""

import calendar
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import ColumnElement, Select, case, exists, func, literal, select
from sqlalchemy.orm import Session, aliased

from app.models import Anualidad, Cuenta, PlanSocio, Socio

ESTADOS = ("sin_membresia", "pendiente", "activa", "caducada", "suspendida")
DURACION_MESES = 12


def ahora_utc() -> datetime:
    return datetime.now(UTC)


def _ms(instante: datetime) -> datetime:
    """Al milisegundo: los instantes de las anualidades viajan en ISO con milisegundos (R16)."""
    return instante.replace(microsecond=instante.microsecond // 1000 * 1000)


# ── Fechas (R2) ────────────────────────────────────────────────────────────────────────────


def sumar_meses(instante: datetime, meses: int) -> datetime:
    """Meses de calendario en UTC, conservando la hora (FR-006).

    Si el día no existe en el mes de destino se usa el último de ese mes: 31-03 + 1 → 30-04 y
    29-02 + 12 → 28-02. El cálculo en UTC evita que el cambio de hora desplace el fin.
    """
    utc = instante.astimezone(UTC)
    total = utc.month - 1 + meses
    anio = utc.year + total // 12
    mes = total % 12 + 1
    dia = min(utc.day, calendar.monthrange(anio, mes)[1])
    return utc.replace(year=anio, month=mes, day=dia)


# ── Estado en Python (R1) ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class PlanResumen:
    codigo: str
    nombre: str


@dataclass(frozen=True)
class EstadoMembresia:
    """Estado de la membresía de una cuenta en un instante (data-model «Valores derivados»)."""

    estado: str
    socio_id: int | None = None
    numero: int | None = None
    plan: PlanResumen | None = None
    renovacion: str | None = None
    # Fin de la cadena contigua que contiene `ahora`; solo con una anualidad vigente.
    vigente_hasta: datetime | None = None
    # Mayor fin ≤ ahora, solo con estado `caducada` («Caducó el …»).
    caducada_en: datetime | None = None
    # Inicio que tendría una anualidad concedida ahora; nulo = «ahora» (R16).
    inicio_siguiente: datetime | None = None
    # `vigente_hasta`, o el mayor fin ≤ ahora, o nulo (listado, filtros y CSV).
    vencimiento: datetime | None = None
    suspendido_en: datetime | None = None


def _vigente_hasta(no_revocadas: Sequence[Anualidad], ahora: datetime) -> datetime | None:
    """El menor `fin > ahora` sin otra no revocada que empiece en ese fin (R2)."""
    if not any(a.inicio <= ahora < a.fin for a in no_revocadas):
        return None
    inicios = {a.inicio for a in no_revocadas}
    finales = [a.fin for a in no_revocadas if a.fin > ahora and a.fin not in inicios]
    return min(finales) if finales else None


def calcular(
    socio: Socio | None,
    anualidades: Sequence[Anualidad],
    planes: dict[int, PlanSocio],
    ahora: datetime,
) -> EstadoMembresia:
    """Estado a partir de las filas ya leídas; no consulta la base (R1)."""
    if socio is None:
        return EstadoMembresia("sin_membresia")
    no_revocadas = [a for a in anualidades if a.revocada_en is None]
    vigente = next((a for a in no_revocadas if a.inicio <= ahora < a.fin), None)
    pasadas = [a.fin for a in no_revocadas if a.fin <= ahora]
    mayor_fin = max((a.fin for a in no_revocadas), default=None)
    vigente_hasta = _vigente_hasta(no_revocadas, ahora)
    if vigente is not None:
        plan_id = vigente.plan_id
    elif no_revocadas:
        plan_id = max(no_revocadas, key=lambda a: (a.inicio, a.id)).plan_id
    else:
        plan_id = socio.plan_id
    plan = planes.get(plan_id)
    if not no_revocadas:
        estado = "sin_membresia"
    elif socio.suspendido_en is not None:
        estado = "suspendida"
    elif vigente is not None:
        estado = "activa"
    else:
        estado = "caducada"
    return EstadoMembresia(
        estado=estado,
        socio_id=socio.id,
        numero=socio.numero,
        plan=PlanResumen(plan.codigo, plan.nombre) if plan else None,
        renovacion=socio.renovacion,
        vigente_hasta=vigente_hasta,
        caducada_en=max(pasadas) if estado == "caducada" and pasadas else None,
        inicio_siguiente=mayor_fin if mayor_fin is not None and mayor_fin > ahora else None,
        vencimiento=vigente_hasta if vigente is not None else max(pasadas, default=None),
        suspendido_en=socio.suspendido_en,
    )


def planes_por_id(db: Session) -> dict[int, PlanSocio]:
    return {p.id: p for p in db.scalars(select(PlanSocio)).all()}


def anualidades_de(db: Session, socio_id: int) -> list[Anualidad]:
    return list(
        db.scalars(
            select(Anualidad).where(Anualidad.socio_id == socio_id).order_by(Anualidad.inicio)
        ).all()
    )


def socio_de_cuenta(db: Session, cuenta_id: int, bloquear: bool = False) -> Socio | None:
    consulta = select(Socio).where(Socio.cuenta_id == cuenta_id)
    return db.scalar(consulta.with_for_update() if bloquear else consulta)


def estado(db: Session, cuenta_id: int, ahora: datetime | None = None) -> EstadoMembresia:
    """Estado de la membresía de una cuenta en `ahora` (por defecto, este instante)."""
    ahora = ahora or ahora_utc()
    socio = socio_de_cuenta(db, cuenta_id)
    if socio is None:
        return EstadoMembresia("sin_membresia")
    return calcular(socio, anualidades_de(db, socio.id), planes_por_id(db), ahora)


def socio_vigente(db: Session, cuenta_id: int, ahora: datetime | None = None) -> bool:
    """Carnet, verificador y funciones de socio: membresía activa **y** cuenta activa (FR-004)."""
    cuenta_estado = db.scalar(select(Cuenta.estado).where(Cuenta.id == cuenta_id))
    return cuenta_estado == "activa" and estado(db, cuenta_id, ahora).estado == "activa"


# ── Estado en SQL (R1 y R15) ──────────────────────────────────────────────────────────────
# Subconsultas correlacionadas sobre `socios` (índice por `anualidades.socio_id`). Reciben
# `ahora` como parámetro para que el listado, el resumen y las pruebas usen el mismo instante.


def _no_revocadas(*columnas) -> Select:
    return select(*columnas).where(Anualidad.socio_id == Socio.id, Anualidad.revocada_en.is_(None))


def expr_vigente(ahora: datetime) -> ColumnElement[bool]:
    return exists(_no_revocadas(literal(1)).where(Anualidad.inicio <= ahora, Anualidad.fin > ahora))


def expr_estado(ahora: datetime) -> ColumnElement[str]:
    hay = exists(_no_revocadas(literal(1)))
    return case(
        (~hay, "sin_membresia"),
        (Socio.suspendido_en.is_not(None), "suspendida"),
        (expr_vigente(ahora), "activa"),
        else_="caducada",
    )


def expr_vigente_hasta(ahora: datetime) -> ColumnElement[datetime]:
    siguiente = aliased(Anualidad)
    sin_continuacion = ~exists(
        select(literal(1)).where(
            siguiente.socio_id == Anualidad.socio_id,
            siguiente.revocada_en.is_(None),
            siguiente.inicio == Anualidad.fin,
        )
    )
    menor_fin = (
        _no_revocadas(func.min(Anualidad.fin))
        .where(Anualidad.fin > ahora, sin_continuacion)
        .scalar_subquery()
    )
    return case((expr_vigente(ahora), menor_fin), else_=None)


def expr_vencimiento(ahora: datetime) -> ColumnElement[datetime]:
    ultimo_pasado = _no_revocadas(func.max(Anualidad.fin)).where(Anualidad.fin <= ahora)
    return case(
        (expr_vigente(ahora), expr_vigente_hasta(ahora)),
        else_=ultimo_pasado.scalar_subquery(),
    )


def expr_plan_mostrado(ahora: datetime) -> ColumnElement[int]:
    """`plan_id` de la vigente; si no, de la última no revocada; si no, el del socio."""
    de_la_vigente = (
        _no_revocadas(Anualidad.plan_id)
        .where(Anualidad.inicio <= ahora, Anualidad.fin > ahora)
        .limit(1)
        .scalar_subquery()
    )
    de_la_ultima = (
        _no_revocadas(Anualidad.plan_id)
        .order_by(Anualidad.inicio.desc(), Anualidad.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    return func.coalesce(de_la_vigente, de_la_ultima, Socio.plan_id)


def expr_origen_alta() -> ColumnElement[str]:
    """Origen de la primera anualidad del socio (menor `id`), revocada o no."""
    return (
        select(Anualidad.origen)
        .where(Anualidad.socio_id == Socio.id)
        .order_by(Anualidad.id)
        .limit(1)
        .scalar_subquery()
    )


def expr_caducada_en(ahora: datetime) -> ColumnElement[datetime]:
    ultimo_pasado = _no_revocadas(func.max(Anualidad.fin)).where(Anualidad.fin <= ahora)
    return case((expr_estado(ahora) == "caducada", ultimo_pasado.scalar_subquery()), else_=None)


def estados_sql(db: Session, ahora: datetime) -> dict[int, dict]:
    """Estado, vencimiento, plan mostrado y origen de cada socio calculados en la base.

    Lo usan las pruebas para comparar con `calcular` (T013) y el resumen.
    """
    filas = db.execute(
        select(
            Socio.id,
            expr_estado(ahora),
            expr_vigente_hasta(ahora),
            expr_vencimiento(ahora),
            expr_plan_mostrado(ahora),
            expr_origen_alta(),
            expr_caducada_en(ahora),
        )
    ).all()
    return {
        f[0]: {
            "estado": f[1],
            "vigente_hasta": f[2],
            "vencimiento": f[3],
            "plan_id": f[4],
            "origen_alta": f[5],
            "caducada_en": f[6],
        }
        for f in filas
    }
