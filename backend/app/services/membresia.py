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
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import ColumnElement, Select, case, exists, func, literal, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.models import Anualidad, Cuenta, PlanSocio, Socio
from app.models.membresia import MEDIOS, ORIGENES
from app.services import auditoria
from app.services.errores import Conflicto
from app.services.fechas import MADRID, a_iso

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


# ── Concesión de anualidades (R3, R4 y R16) ───────────────────────────────────────────────


class DatoInvalido(ValueError):
    """Dato de una anualidad que no cumple las reglas: la ruta responde 400 con este mensaje."""


class _SinComprobar:
    """Marca de `inicio_previsto` cuando el llamador no mostró ningún inicio (pago de la 015)."""


SIN_COMPROBAR: Any = _SinComprobar()
MOTIVO_MIN = 3
MOTIVO_MAX = 500
IMPORTE_MAX = 100_000_000
CUENTA_SUSPENDIDA = "La cuenta está suspendida."
CUENTA_DE_BAJA = "La cuenta está dada de baja."
INICIO_CAMBIADO = (
    "La membresía ha cambiado mientras registrabas la anualidad: revisa la fecha de inicio."
)
SOLAPE = "La anualidad se solapa con otra del socio. Recarga la ficha y vuelve a intentarlo."


def _revisa(etiqueta: str) -> str:
    return f"Revisa el campo «{etiqueta}»."


def _validar(
    db: Session,
    *,
    plan: str,
    origen: str,
    importe_centimos: int,
    medio: str | None,
    motivo: str | None,
    cobrado_el: date | None,
    pago_id: int | None,
    ahora: datetime,
) -> tuple[PlanSocio, str | None]:
    """Reglas de data-model «Validación»: 400 nombrando el campo; las CHECK las repiten."""
    plan_socio = db.scalar(select(PlanSocio).where(PlanSocio.codigo == plan))
    if plan_socio is None:
        raise DatoInvalido(_revisa("modalidad"))
    if origen not in ORIGENES:
        raise DatoInvalido(_revisa("origen"))
    if not isinstance(importe_centimos, int) or not 0 <= importe_centimos <= IMPORTE_MAX:
        raise DatoInvalido(_revisa("importe"))
    motivo_n = (motivo or "").strip() or None
    if origen == "stripe":
        # Feature 015: solo con el pago confirmado; nunca desde el panel (P15).
        if pago_id is None or medio is not None or cobrado_el is not None:
            raise DatoInvalido(_revisa("origen"))
    else:
        if pago_id is not None:
            raise DatoInvalido(_revisa("origen"))
        if origen == "manual":
            if medio not in MEDIOS:
                raise DatoInvalido(_revisa("medio de pago"))
            if importe_centimos <= 0:
                raise DatoInvalido(_revisa("importe"))
        else:  # cortesia
            if medio is not None:
                raise DatoInvalido(_revisa("medio de pago"))
            if importe_centimos != 0:
                raise DatoInvalido(_revisa("importe"))
            if cobrado_el is not None:
                raise DatoInvalido(_revisa("fecha de cobro"))
        if motivo_n is None or not MOTIVO_MIN <= len(motivo_n) <= MOTIVO_MAX:
            raise DatoInvalido(_revisa("motivo"))
    # P23: la fecha real del cobro es informativa y puede ser antigua, pero no futura.
    if cobrado_el is not None and cobrado_el > ahora.astimezone(MADRID).date():
        raise DatoInvalido(_revisa("fecha de cobro"))
    if motivo_n is not None and len(motivo_n) > MOTIVO_MAX:
        raise DatoInvalido(_revisa("motivo"))
    return plan_socio, motivo_n


def _bloquear_cuenta(db: Session, cuenta_id: int) -> Cuenta:
    """La fila de la cuenta ordena las concesiones simultáneas, exista o no el socio (R3)."""
    from app.services.cuentas import obtener_cuenta  # `cuentas` importa este módulo

    cuenta = obtener_cuenta(db, cuenta_id, bloquear=True)
    if cuenta.estado == "suspendida":
        raise Conflicto(CUENTA_SUSPENDIDA)
    if cuenta.estado != "activa":
        raise Conflicto(CUENTA_DE_BAJA)
    return cuenta


def _nuevo_numero(db: Session) -> int:
    """Siguiente número de socio. El `UPDATE` bloquea el contador hasta el `commit`; si la
    transacción se deshace, el incremento también: no quedan huecos (P16, R4)."""
    return db.scalar(
        text("UPDATE contadores SET valor = valor + 1 WHERE nombre = 'socios' RETURNING valor")
    )


def conceder_anualidad(
    db: Session,
    cuenta_id: int,
    *,
    plan: str,
    origen: str,
    importe_centimos: int,
    secreto: str,
    medio: str | None = None,
    motivo: str | None = None,
    cobrado_el: date | None = None,
    registrada_por: int | None = None,
    pago_id: int | None = None,
    inicio_previsto: Any = SIN_COMPROBAR,
    ahora: datetime | None = None,
) -> Anualidad:
    """Único punto que crea anualidades (FR-010); lo reutilizan las features 015 y 016.

    1. Bloquea la cuenta y exige que esté activa (puede estar sin verificar o con la invitación
       pendiente, P22).
    2. La primera vez crea el socio con el número siguiente y su carnet.
    3. Calcula `[inicio, fin)`: empieza ahora, o al terminar la última no revocada si aún no ha
       terminado (renovación anticipada encadenada). Si el panel mostró otro inicio, 409.
    4. Guarda la anualidad, la modalidad elegida para renovar y la auditoría. No hace `commit`.
    """
    from app.services import carnets  # `carnets` importa este módulo

    ahora = _ms(ahora or ahora_utc())
    plan_socio, motivo_n = _validar(
        db,
        plan=plan,
        origen=origen,
        importe_centimos=importe_centimos,
        medio=medio,
        motivo=motivo,
        cobrado_el=cobrado_el,
        pago_id=pago_id,
        ahora=ahora,
    )
    _bloquear_cuenta(db, cuenta_id)
    actor_tipo = "administrador" if registrada_por is not None else "sistema"
    socio = socio_de_cuenta(db, cuenta_id, bloquear=True)
    if socio is None:
        socio = Socio(cuenta_id=cuenta_id, numero=_nuevo_numero(db), plan_id=plan_socio.id)
        db.add(socio)
        db.flush()
        carnets.emitir(db, socio.id, secreto)
        auditoria.registrar(
            db,
            actor_tipo,
            registrada_por,
            "socio.creado",
            "socio",
            socio.id,
            datos={"numero": socio.numero, "cuenta_id": cuenta_id},
        )
    mayor_fin = db.scalar(
        select(func.max(Anualidad.fin)).where(
            Anualidad.socio_id == socio.id, Anualidad.revocada_en.is_(None)
        )
    )
    inicio_siguiente = mayor_fin if mayor_fin is not None and mayor_fin > ahora else None
    if inicio_previsto is not SIN_COMPROBAR:
        previsto = _ms(inicio_previsto) if inicio_previsto is not None else None
        if previsto != inicio_siguiente:
            raise Conflicto(INICIO_CAMBIADO)
    inicio = inicio_siguiente or ahora
    anualidad = Anualidad(
        socio_id=socio.id,
        plan_id=plan_socio.id,
        inicio=inicio,
        fin=sumar_meses(inicio, DURACION_MESES),
        origen=origen,
        medio=medio,
        importe_centimos=importe_centimos,
        motivo=motivo_n,
        cobrado_el=cobrado_el,
        registrada_por=registrada_por,
        pago_id=pago_id,
    )
    db.add(anualidad)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as error:
        # Exclusión de solapes (23P01): la base es la última garantía (R5).
        if getattr(error.orig, "sqlstate", None) == "23P01":
            raise Conflicto(SOLAPE) from None
        raise
    socio.plan_id = plan_socio.id
    auditoria.registrar(
        db,
        actor_tipo,
        registrada_por,
        "anualidad.registrada",
        "socio",
        socio.id,
        motivo=motivo_n,
        datos={
            "anualidad_id": anualidad.id,
            "plan": plan_socio.codigo,
            "origen": origen,
            "medio": medio,
            "importe_centimos": importe_centimos,
            "inicio": a_iso(anualidad.inicio),
            "fin": a_iso(anualidad.fin),
            "cobrado_el": cobrado_el.isoformat() if cobrado_el else None,
        },
    )
    db.flush()
    return anualidad


# ── Consulta de socios para el panel (R15) ────────────────────────────────────────────────


def consulta_socios(ahora: datetime) -> Select:
    """Filas del listado y de la ficha con el estado y la modalidad calculados en la base.

    Las columnas llevan los nombres que espera `schemas.area_membresia.socio_fila`.
    """
    plan_mostrado = aliased(PlanSocio)
    return (
        select(
            Socio.id.label("id"),
            Socio.cuenta_id.label("cuenta_id"),
            Socio.numero.label("numero"),
            Cuenta.nombre.label("nombre"),
            Cuenta.apellidos.label("apellidos"),
            Cuenta.correo.label("correo"),
            plan_mostrado.codigo.label("plan_codigo"),
            plan_mostrado.nombre.label("plan_nombre"),
            expr_estado(ahora).label("estado"),
            Cuenta.estado.label("estado_cuenta"),
            Socio.creado_en.label("alta"),
            expr_vencimiento(ahora).label("vencimiento"),
            Socio.renovacion.label("renovacion"),
            expr_origen_alta().label("origen_alta"),
            Socio.motivo_suspension.label("motivo_suspension"),
        )
        .join(Cuenta, Cuenta.id == Socio.cuenta_id)
        .join(plan_mostrado, plan_mostrado.id == expr_plan_mostrado(ahora))
    )


def fila_socio(db: Session, socio_id: int, ahora: datetime) -> dict[str, Any] | None:
    fila = db.execute(consulta_socios(ahora).where(Socio.id == socio_id)).first()
    return dict(fila._mapping) if fila else None
