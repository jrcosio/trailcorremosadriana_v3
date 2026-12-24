"""Membresía del Área Peñasagra: fechas, estado calculado y concesión de anualidades.

Feature 014 (research R1–R7, R15 y R16). El estado nunca se guarda: se calcula en cada petición
a partir de las anualidades **no revocadas** y de la suspensión del socio, con un `ahora`
explícito. Hay dos implementaciones de la misma regla: en Python para una cuenta (área, ficha y
carnet) y en SQL para el listado, los filtros, la exportación y el resumen. Una prueba las
compara (SC-006).

Como en `cuentas`, las operaciones no hacen `commit`: lo hace la ruta.
"""

import calendar
import csv
import io
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Select,
    and_,
    case,
    exists,
    func,
    literal,
    or_,
    select,
    text,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.models import Anualidad, Cuenta, PlanSocio, Socio
from app.models.membresia import MEDIOS, ORIGENES
from app.models.pagos import ESTADOS_ABIERTOS, FINALIDADES_CUOTA, Pago
from app.services import auditoria
from app.services.errores import Conflicto, NoEncontrado
from app.services.fechas import MADRID, a_iso

ESTADOS = ("sin_membresia", "pendiente", "activa", "caducada", "suspendida")
DURACION_MESES = 12


def ahora_utc() -> datetime:
    return datetime.now(UTC)


def con_bloqueo(consulta: Select) -> Select:
    """`FOR UPDATE` que relee la fila aunque ya esté en la sesión.

    Las sesiones no caducan los objetos al confirmar: sin `populate_existing`, una fila ya cargada
    volvería del bloqueo con sus valores de antes (la 015 lo resolvió así para los pagos).
    """
    return consulta.with_for_update().execution_options(populate_existing=True)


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
    return db.scalar(con_bloqueo(consulta) if bloquear else consulta)


def pago_de_cuota_abierto(db: Session, cuenta_id: int, renovacion: str | None = None) -> int | None:
    """El pago de cuota abierto de la cuenta (pendiente o procesando con sesión de Stripe).

    Feature 015 (data-model «Valores derivados», FR-030). Devuelve su identificador, que el
    inicio usa para «Consultar el estado» (US3). Un pago sin sesión (Stripe falló al crearla) no
    cuenta: la persona aún no ha podido pagar nada. Como mucho hay uno (`uq_pagos_cuota_abierta`).
    Con `renovacion`, solo si es de ese modo (feature 016).
    """
    consulta = select(Pago.id).where(
        Pago.cuenta_id == cuenta_id,
        Pago.estado.in_(ESTADOS_ABIERTOS),
        Pago.finalidad.in_(FINALIDADES_CUOTA),
        Pago.stripe_checkout_id.is_not(None),
    )
    if renovacion is not None:
        consulta = consulta.where(Pago.renovacion == renovacion)
    return db.scalar(consulta)


def estado(db: Session, cuenta_id: int, ahora: datetime | None = None) -> EstadoMembresia:
    """Estado de la membresía de una cuenta en `ahora` (por defecto, este instante).

    `pendiente` (feature 015, research R9 y FR-060): sin fila en `socios` y con un pago de cuota
    abierto. Quien ya fue socio conserva `activa` o `caducada` mientras paga la renovación, y
    `estados_sql` no cambia: recorre `socios`, donde una cuenta pendiente aún no está.
    """
    ahora = ahora or ahora_utc()
    socio = socio_de_cuenta(db, cuenta_id)
    if socio is None:
        pendiente = pago_de_cuota_abierto(db, cuenta_id) is not None
        return EstadoMembresia("pendiente" if pendiente else "sin_membresia")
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
# Lo más que puede distar el inicio facturado del fin de la anualidad anterior (feature 016).
AJUSTE_PERIODO = timedelta(seconds=1)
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
    periodo: tuple[datetime, datetime] | None = None,
    ahora: datetime | None = None,
) -> Anualidad:
    """Único punto que crea anualidades (FR-010); lo reutilizan las features 015 y 016.

    1. Bloquea la cuenta y exige que esté activa (puede estar sin verificar o con la invitación
       pendiente, P22).
    2. La primera vez crea el socio con el número siguiente y su carnet.
    3. Calcula `[inicio, fin)`: empieza ahora, o al terminar la última no revocada si aún no ha
       terminado (renovación anticipada encadenada). Si el panel mostró otro inicio, 409.
       Con `periodo` (feature 016, research R7), las fechas son las de la factura de Stripe.
    4. Guarda la anualidad, la modalidad elegida para renovar y la auditoría. No hace `commit`.
    """
    from app.services import carnets, renovacion  # importan este módulo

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
    if periodo is not None and origen != "stripe":
        raise DatoInvalido(_revisa("origen"))
    _bloquear_cuenta(db, cuenta_id)
    if origen != "stripe":
        # Feature 016 (FR-030): sin esto, se le cobraría además el año que ya ha pagado.
        renovacion.exigir_sin_automatica(db, cuenta_id)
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
    if periodo is None:
        inicio = inicio_siguiente or ahora
        fin = sumar_meses(inicio, DURACION_MESES)
    else:
        inicio, fin = _ms(periodo[0]), _ms(periodo[1])
        if mayor_fin is not None and abs(inicio - mayor_fin) <= AJUSTE_PERIODO:
            # Stripe trabaja en segundos: sin esto quedaría un hueco de milisegundos (R7).
            inicio = mayor_fin
    anualidad = Anualidad(
        socio_id=socio.id,
        plan_id=plan_socio.id,
        inicio=inicio,
        fin=fin,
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


# ── Listado, filtros y exportación (US5, research R15 y R22) ─────────────────────────────

BUSQUEDA_MAX = 100
LIMITE_MAX = 100
CADUCAN_MAX = 366
# Un número de socio cabe en un `integer`; una búsqueda de más cifras solo se compara como texto.
NUMERO_CIFRAS_MAX = 9


@dataclass(frozen=True)
class FiltrosSocios:
    """Filtros del listado y de la exportación (contracts/admin-socios.openapi.yaml)."""

    q: str | None = None
    estado: str | None = None
    estado_cuenta: str | None = None
    plan: str | None = None
    renovacion: str | None = None
    origen_alta: str | None = None
    alta_desde: date | None = None
    alta_hasta: date | None = None
    vence_desde: date | None = None
    vence_hasta: date | None = None
    caducan_en_dias: int | None = None
    # Feature 015 · US7 (research R16): socios con alguna anualidad manual o de cortesía
    # registrada en el periodo; lo usa el indicador «Por administración» del resumen.
    admin_desde: date | None = None
    admin_hasta: date | None = None

    def comprobar(self) -> None:
        """Un intervalo al revés no tiene sentido: 400 nombrando el campo final."""
        if self.alta_desde and self.alta_hasta and self.alta_desde > self.alta_hasta:
            raise DatoInvalido(_revisa("alta hasta"))
        if self.vence_desde and self.vence_hasta and self.vence_desde > self.vence_hasta:
            raise DatoInvalido(_revisa("vencimiento hasta"))
        if self.admin_desde and self.admin_hasta and self.admin_desde > self.admin_hasta:
            raise DatoInvalido(_revisa("registradas por la administración hasta"))


def _texto_busqueda() -> ColumnElement[str]:
    """La misma expresión que el índice trigrama `ix_cuentas_busqueda` de la 013."""
    return func.lower(Cuenta.nombre + " " + Cuenta.apellidos + " " + Cuenta.correo)


def _dia_madrid(columna) -> ColumnElement[date]:
    return func.date(func.timezone("Europe/Madrid", columna))


def _subconsulta_socios(ahora: datetime):
    return consulta_socios(ahora).add_columns(_texto_busqueda().label("texto")).subquery()


def _socios_filtrados(filtros: FiltrosSocios, ahora: datetime):
    """Subconsulta del listado con los filtros aplicados, todo en la base (FR-031)."""
    sub = _subconsulta_socios(ahora)
    return sub, _condiciones(sub, filtros, ahora)


def _condiciones(sub, filtros: FiltrosSocios, ahora: datetime) -> list[ColumnElement[bool]]:
    """Las condiciones de un filtro sobre la subconsulta; las comparten el listado y el resumen."""
    condiciones: list[ColumnElement[bool]] = []
    texto = (filtros.q or "").strip().lower()[:BUSQUEDA_MAX]
    if texto:
        # `%`, `_` y `\` se buscan como texto, no como comodines (como en la 013).
        escapado = texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        por_texto = sub.c.texto.like(f"%{escapado}%", escape="\\")
        if texto.isascii() and texto.isdigit() and len(texto) <= NUMERO_CIFRAS_MAX:
            por_texto = or_(por_texto, sub.c.numero == int(texto))
        condiciones.append(por_texto)
    if filtros.estado:
        condiciones.append(sub.c.estado == filtros.estado)
    if filtros.estado_cuenta:
        condiciones.append(sub.c.estado_cuenta == filtros.estado_cuenta)
    if filtros.plan:
        condiciones.append(sub.c.plan_codigo == filtros.plan)
    if filtros.renovacion:
        condiciones.append(sub.c.renovacion == filtros.renovacion)
    if filtros.origen_alta:
        condiciones.append(sub.c.origen_alta == filtros.origen_alta)
    if filtros.alta_desde:
        condiciones.append(_dia_madrid(sub.c.alta) >= filtros.alta_desde)
    if filtros.alta_hasta:
        condiciones.append(_dia_madrid(sub.c.alta) <= filtros.alta_hasta)
    if filtros.vence_desde:
        condiciones.append(_dia_madrid(sub.c.vencimiento) >= filtros.vence_desde)
    if filtros.vence_hasta:
        condiciones.append(_dia_madrid(sub.c.vencimiento) <= filtros.vence_hasta)
    if filtros.caducan_en_dias:
        limite = ahora + timedelta(days=filtros.caducan_en_dias)
        condiciones.append(sub.c.estado == "activa")
        condiciones.append(sub.c.vencimiento <= limite)
    if filtros.admin_desde or filtros.admin_hasta:
        registradas = _registradas_por_administracion(filtros.admin_desde, filtros.admin_hasta)
        condiciones.append(exists().where(Anualidad.socio_id == sub.c.id, *registradas))
    return condiciones


def _registradas_por_administracion(
    desde: date | None, hasta: date | None
) -> list[ColumnElement[bool]]:
    """Anualidades manuales o de cortesía registradas en el periodo (día en Europe/Madrid).

    Feature 015 · US7 (research R16). Una revocada no cuenta: se anuló por error.
    """
    condiciones = [Anualidad.origen.in_(("manual", "cortesia")), Anualidad.revocada_en.is_(None)]
    if desde:
        condiciones.append(_dia_madrid(Anualidad.creado_en) >= desde)
    if hasta:
        condiciones.append(_dia_madrid(Anualidad.creado_en) <= hasta)
    return condiciones


def resumen_administracion(
    db: Session, desde: date, hasta: date, ahora: datetime | None = None
) -> dict[str, Any]:
    """Indicador «Por administración» del bloque de cuotas (feature 015 · US7, FR-046).

    El total sale del mismo filtro que `GET /socios?admin_desde=…&admin_hasta=…`, así que el
    enlace abre un listado con el mismo total (SC-007); el importe suma esas anualidades.
    """
    ahora = ahora or ahora_utc()
    filtros = FiltrosSocios(admin_desde=desde, admin_hasta=hasta)
    sub, condiciones = _socios_filtrados(filtros, ahora)
    total = db.scalar(select(func.count()).select_from(sub).where(*condiciones)) or 0
    importe = db.scalar(
        select(func.coalesce(func.sum(Anualidad.importe_centimos), 0)).where(
            *_registradas_por_administracion(desde, hasta)
        )
    )
    return {"total": total, "importe_centimos": int(importe or 0), "filtro": parametros(filtros)}


def listar_socios(
    db: Session,
    filtros: FiltrosSocios,
    limite: int = 25,
    desplazamiento: int = 0,
    ahora: datetime | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Página de socios por número ascendente (único: orden estable) y el total del filtro."""
    filtros.comprobar()
    ahora = ahora or ahora_utc()
    sub, condiciones = _socios_filtrados(filtros, ahora)
    total = db.scalar(select(func.count()).select_from(sub).where(*condiciones)) or 0
    filas = db.execute(
        select(sub).where(*condiciones).order_by(sub.c.numero).limit(limite).offset(desplazamiento)
    ).all()
    return [dict(f._mapping) for f in filas], total


# ── Resumen del área (US8, research R15) ─────────────────────────────────────────────────

PERIODO_DIAS = 30
FECHAS_AL_REVES = "La fecha «desde» no puede ser posterior a «hasta»."


def periodo_por_defecto(ahora: datetime) -> tuple[date, date]:
    """Los últimos 30 días en Europe/Madrid, hoy incluido."""
    hoy = ahora.astimezone(MADRID).date()
    return hoy - timedelta(days=PERIODO_DIAS - 1), hoy


def parametros(filtros: FiltrosSocios) -> dict[str, str | int]:
    """Los parámetros de `GET /socios` que reproducen un filtro (fechas en ISO)."""
    return {
        clave: valor.isoformat() if isinstance(valor, date) else valor
        for clave, valor in asdict(filtros).items()
        if valor is not None
    }


def filtros_del_resumen(desde: date, hasta: date) -> dict[str, FiltrosSocios]:
    """Cada indicador del resumen es un filtro del listado (tabla de R15)."""
    vigentes = {"estado": "activa", "estado_cuenta": "activa"}
    periodo = {"alta_desde": desde, "alta_hasta": hasta}
    return {
        "vigentes": FiltrosSocios(**vigentes),
        "caducan_7": FiltrosSocios(**vigentes, caducan_en_dias=7),
        "caducan_30": FiltrosSocios(**vigentes, caducan_en_dias=30),
        "caducados": FiltrosSocios(estado="caducada"),
        "suspendidos": FiltrosSocios(estado="suspendida"),
        "stripe": FiltrosSocios(origen_alta="stripe", **periodo),
        "manual": FiltrosSocios(origen_alta="manual", **periodo),
        "cortesia": FiltrosSocios(origen_alta="cortesia", **periodo),
    }


def resumen(db: Session, desde: date, hasta: date, ahora: datetime | None = None) -> dict[str, Any]:
    """Bloque `socios` del resumen (FR-041): cada total con el filtro que lo reproduce.

    Los totales salen de una sola consulta con las mismas condiciones que el listado, así que
    el enlace de cada indicador abre un listado con el mismo total (SC-006).
    """
    if desde > hasta:
        raise DatoInvalido(FECHAS_AL_REVES)
    ahora = ahora or ahora_utc()
    filtros = filtros_del_resumen(desde, hasta)
    sub = _subconsulta_socios(ahora)
    totales = (
        db.execute(
            select(
                *(
                    func.count().filter(and_(*_condiciones(sub, f, ahora))).label(clave)
                    for clave, f in filtros.items()
                )
            ).select_from(sub)
        )
        .one()
        ._mapping
    )
    indicador = {
        clave: {"total": totales[clave], "filtro": parametros(f)} for clave, f in filtros.items()
    }
    return {
        "vigentes": indicador["vigentes"],
        "caducan_7": indicador["caducan_7"],
        "caducan_30": indicador["caducan_30"],
        "caducados": indicador["caducados"],
        "suspendidos": indicador["suspendidos"],
        "periodo": {"desde": desde.isoformat(), "hasta": hasta.isoformat()},
        "altas": {o: indicador[o] for o in ("stripe", "manual", "cortesia")},
    }


# Textos del CSV, los mismos que el panel (frontend/src/components/admin/area/lib/formato.ts).
ESTADOS_TEXTO = {
    "sin_membresia": "Sin membresía",
    "pendiente": "Pendiente de pago",
    "activa": "Activa",
    "caducada": "Caducada",
    "suspendida": "Suspendida",
}
ESTADOS_CUENTA_TEXTO = {"activa": "Activa", "suspendida": "Suspendida", "baja": "Dada de baja"}
RENOVACION_TEXTO = {"manual": "Manual", "automatica": "Automática"}
ORIGENES_TEXTO = {
    "stripe": "Pago en línea",
    "manual": "Registrada por administración",
    "cortesia": "Cortesía",
}
COLUMNAS_CSV = (
    "Número",
    "Nombre",
    "Apellidos",
    "Correo",
    "Modalidad",
    "Estado de la membresía",
    "Estado de la cuenta",
    "Alta inicial",
    "Vencimiento",
    "Renovación",
    "Origen del alta",
)
# Lo que una hoja de cálculo tomaría por el principio de una fórmula (FR-033, SC-007).
INICIOS_DE_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def celda_segura(valor: str) -> str:
    """Una celda que empezaría una fórmula lleva un apóstrofo delante y se lee como texto."""
    return "'" + valor if valor.startswith(INICIOS_DE_FORMULA) else valor


def _dia(instante: datetime | None) -> str:
    return instante.astimezone(MADRID).strftime("%d/%m/%Y") if instante else ""


def _fila_csv(f: dict[str, Any]) -> list[str]:
    return [
        celda_segura(v)
        for v in (
            f"{f['numero']:04d}",
            f["nombre"],
            f["apellidos"],
            f["correo"],
            f["plan_nombre"],
            ESTADOS_TEXTO.get(f["estado"], f["estado"]),
            ESTADOS_CUENTA_TEXTO.get(f["estado_cuenta"], f["estado_cuenta"]),
            _dia(f["alta"]),
            _dia(f["vencimiento"]),
            RENOVACION_TEXTO.get(f["renovacion"], f["renovacion"]),
            ORIGENES_TEXTO.get(f["origen_alta"], f["origen_alta"] or ""),
        )
    ]


def exportar_csv(
    db: Session,
    filtros: FiltrosSocios,
    administrador_id: int | None,
    ahora: datetime | None = None,
) -> str:
    """CSV del filtro, sin paginar, y exactamente un `socios.exportados` (R22).

    UTF-8 con BOM, `;` y CRLF, para que una hoja de cálculo en español lo abra con las tildes
    correctas. La auditoría guarda los filtros y el número de filas; de `q`, solo que la hubo.
    """
    filtros.comprobar()
    ahora = ahora or ahora_utc()
    sub, condiciones = _socios_filtrados(filtros, ahora)
    filas = db.execute(select(sub).where(*condiciones).order_by(sub.c.numero)).all()
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    escritor.writerow(COLUMNAS_CSV)
    for fila in filas:
        escritor.writerow(_fila_csv(dict(fila._mapping)))
    datos: dict[str, Any] = {
        k: v.isoformat() if isinstance(v, date) else v
        for k, v in asdict(filtros).items()
        if v is not None and k != "q"
    }
    if (filtros.q or "").strip():
        datos["busqueda"] = True
    auditoria.registrar(
        db,
        "administrador",
        administrador_id,
        "socios.exportados",
        "exportacion",
        "socios",
        datos={"filtros": datos, "filas": len(filas)},
    )
    return "\ufeff" + salida.getvalue()


# ── Suspender, reactivar y regenerar el carnet (US6, research R6, R8 y R13) ─────────────────

SOCIO_NO_EXISTE = "El socio no existe."
YA_SUSPENDIDA = "La membresía ya está suspendida."
NO_SUSPENDIDA = "La membresía no está suspendida."


def validar_motivo(valor: str | None) -> str:
    """Motivo de 3 a 500 caracteres tras recortar; si no, 400 nombrando el campo (FR-034)."""
    motivo = (valor or "").strip()
    if not MOTIVO_MIN <= len(motivo) <= MOTIVO_MAX:
        raise DatoInvalido(_revisa("motivo"))
    return motivo


def _socio_para_accion(
    db: Session, socio_id: int, motivo: str, version: int | None
) -> tuple[Socio, str]:
    """Valida el motivo, bloquea al socio y comprueba la versión leída (409 sin sobrescribir).

    Una cuenta dada de baja no admite acciones (como en la 013): su carnet ya está revocado.
    Bloquea antes la cuenta, como todo lo que puede tocar su renovación (016, research R8).
    """
    from app.services.cuentas import obtener_cuenta  # `cuentas` importa este módulo

    motivo_n = validar_motivo(motivo)
    cuenta_id = db.scalar(select(Socio.cuenta_id).where(Socio.id == socio_id))
    if cuenta_id is None:
        raise NoEncontrado(SOCIO_NO_EXISTE)
    cuenta = obtener_cuenta(db, cuenta_id, bloquear=True)
    socio = db.scalars(con_bloqueo(select(Socio).where(Socio.id == socio_id))).one()
    if version is not None and socio.version != version:
        raise Conflicto()
    if cuenta.estado == "baja":
        raise Conflicto(CUENTA_DE_BAJA)
    return socio, motivo_n


def suspender(
    db: Session,
    socio_id: int,
    motivo: str,
    version: int,
    admin_id: int,
    ahora: datetime | None = None,
) -> Socio:
    """Suspende la membresía: la siguiente comprobación del carnet ya da «no activa» (R1).

    Desactiva también su renovación automática (feature 016, decisión P28).
    """
    socio, motivo_n = _socio_para_accion(db, socio_id, motivo, version)
    if socio.suspendido_en is not None:
        raise Conflicto(YA_SUSPENDIDA)
    _aplicar_suspension(db, socio, ("administrador", admin_id), motivo_n, ahora)
    return socio


def repetir_suspension(
    db: Session, socio: Socio, motivo: str, causa: str, ahora: datetime | None = None
) -> int:
    """La membresía que ya estaba suspendida, al restaurar una copia anterior (025, R14)."""
    if socio.suspendido_en is not None:
        return 0
    _aplicar_suspension(db, socio, ("sistema", None), motivo, ahora, causa=causa)
    return 1


def _aplicar_suspension(
    db: Session,
    socio: Socio,
    actor: tuple[str, int | None],
    motivo: str,
    ahora: datetime | None,
    **datos: Any,
) -> None:
    from app.services import renovacion

    socio.suspendido_en = ahora or ahora_utc()
    socio.motivo_suspension = motivo
    socio.version += 1
    auditoria.registrar(
        db, *actor, "socio.suspendido", "socio", socio.id, motivo=motivo, datos=datos
    )
    db.flush()
    renovacion.desactivar_por_sistema(db, socio.cuenta_id, "suspension", ahora=ahora)


def reactivar(db: Session, socio_id: int, motivo: str, version: int, admin_id: int) -> Socio:
    """Quita la suspensión; no crea anualidades ni toca sus fechas (FR-034)."""
    socio, motivo_n = _socio_para_accion(db, socio_id, motivo, version)
    if socio.suspendido_en is None:
        raise Conflicto(NO_SUSPENDIDA)
    socio.suspendido_en = None
    socio.motivo_suspension = None
    socio.version += 1
    auditoria.registrar(
        db, "administrador", admin_id, "socio.reactivado", "socio", socio.id, motivo=motivo_n
    )
    db.flush()
    return socio


def regenerar_carnet(db: Session, socio_id: int, motivo: str, admin_id: int, secreto: str) -> Socio:
    """Revoca el carnet vigente y emite otro: el QR anterior deja de valer al instante (FR-035)."""
    from app.services import carnets  # `carnets` importa este módulo

    socio, motivo_n = _socio_para_accion(db, socio_id, motivo, None)
    carnets.regenerar(db, socio, secreto, "administrador", admin_id, causa="panel", motivo=motivo_n)
    db.flush()
    return socio


# ── Revocar una anualidad (US9, research R7) ────────────────────────────────────────────────

ANUALIDAD_NO_EXISTE = "La anualidad no existe."
YA_REVOCADA = "La anualidad ya está revocada."


def revocar_anualidad(
    db: Session, anualidad_id: int, motivo: str, admin_id: int, ahora: datetime | None = None
) -> Anualidad:
    """Marca la anualidad como revocada con su motivo; nunca se borra (FR-009, FR-036).

    Con el socio bloqueado, como al conceder: deja de contar para el estado y para el inicio de
    la siguiente en la misma transacción. El socio conserva su número y su carnet. Si aún no había
    terminado, se desactiva su renovación automática (feature 016, FR-034).
    """
    from app.services import renovacion

    ahora = ahora or ahora_utc()
    socio_id = db.scalar(select(Anualidad.socio_id).where(Anualidad.id == anualidad_id))
    if socio_id is None:
        raise NoEncontrado(ANUALIDAD_NO_EXISTE)
    socio, motivo_n = _socio_para_accion(db, socio_id, motivo, None)
    anualidad = db.scalar(select(Anualidad).where(Anualidad.id == anualidad_id).with_for_update())
    if anualidad is None:
        raise NoEncontrado(ANUALIDAD_NO_EXISTE)
    if anualidad.revocada_en is not None:
        raise Conflicto(YA_REVOCADA)
    _revocar(db, anualidad, motivo_n, ahora, admin_id)
    if anualidad.fin > ahora:
        renovacion.desactivar_por_sistema(db, socio.cuenta_id, "revocacion", ahora=ahora)
    return anualidad


def _revocar(
    db: Session, anualidad: Anualidad, motivo: str, ahora: datetime, admin_id: int | None
) -> None:
    anualidad.revocada_en = ahora
    anualidad.motivo_revocacion = motivo
    anualidad.revocada_por = admin_id
    auditoria.registrar(
        db,
        "administrador" if admin_id is not None else "sistema",
        admin_id,
        "anualidad.revocada",
        "socio",
        anualidad.socio_id,
        motivo=motivo,
        datos={"anualidad_id": anualidad.id},
    )
    db.flush()


def revocar_por_reembolso(
    db: Session, pago_id: int, motivo: str, ahora: datetime
) -> Anualidad | None:
    """El importe de la cuota se ha devuelto entero: la anualidad deja de contar (016, P30).

    La hace el sistema, con la cuenta bloqueada. `None` si no concedió ninguna o ya no contaba.
    """
    anualidad = db.scalar(
        con_bloqueo(
            select(Anualidad).where(Anualidad.pago_id == pago_id, Anualidad.revocada_en.is_(None))
        )
    )
    if anualidad is not None:
        _revocar(db, anualidad, motivo, ahora, None)
    return anualidad
