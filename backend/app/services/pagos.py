"""Pagos de la cuota con Stripe alojado (feature 015).

La decisión de pago se toma solo aquí, en el servidor, con el cobro confirmado por Stripe: ni la
página de retorno, ni un parámetro, ni un botón activan nada (FR-013). Los servicios reciben la
pasarela como argumento y nunca la construyen (research R2).

Reúne los textos y valores derivados comunes al área y al panel (data-model «Valores derivados»
y «Estado en palabras»), la apertura de incidencias, Mi membresía y el inicio del pago (US1).
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import case, exists, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Anualidad, Cuenta, IncidenciaPago, Pago, PlanSocio
from app.models.pagos import ESTADOS_ABIERTOS, FINALIDADES_CUOTA
from app.pagos.pasarela import ErrorPasarela, OperacionRechazada, Pasarela
from app.pagos.pasarela import resumir_error as _resumir
from app.services import auditoria, membresia, planes
from app.services.errores import Conflicto
from app.services.fechas import MADRID
from app.services.membresia import EstadoMembresia

registro = logging.getLogger(__name__)

# Estado en palabras, igual en el área y en el panel (data-model; BASE_COMUN §3).
NO_INICIADO = "No iniciado"
PENDIENTE_DE_PAGO = "Pendiente de pago"
PAGADO = "Pagado"
PAGADO_EN_REVISION = "Pagado · en revisión"
PAGADO_REVISADO = "Pagado · revisado por la asociación"
ESTADOS_PAGO_TEXTO = {
    "procesando": "Procesando",
    "fallido": "No se pudo iniciar",
    "expirado": "Caducado",
    "cancelado": "Anulado",
    "reembolsado_parcial": "Reembolsado en parte",
    "reembolsado": "Reembolsado",
    "disputado": "En disputa",
}

# Texto de cada tipo de incidencia en el panel (data-model «Tipos»).
TEXTOS_INCIDENCIA = {
    "importe": "Importe distinto",
    "moneda": "Moneda distinta",
    "plan": "Modalidad distinta",
    "finalidad": "Concepto distinto",
    "titular": "Titular distinto",
    "sesion": "Operación distinta",
    "pago_desconocido": "Pago desconocido",
    "entorno": "Entorno distinto",
    "cuenta_no_activa": "Cuenta no activa",
    "pago_cerrado": "Cobro de un pago cerrado",
    "concesion_fallida": "Anualidad no concedida",
    "duplicado": "Cobro duplicado",
}

FINALIDAD_TEXTO = {"cuota_alta": "Alta", "cuota_renovacion": "Renovación"}


def concepto(nombre_plan: str | None, finalidad: str) -> str:
    """«Cuota anual de socio · Base · Alta» (data-model «Valores derivados»)."""
    if finalidad in FINALIDADES_CUOTA:
        partes = ["Cuota anual de socio", nombre_plan, FINALIDAD_TEXTO[finalidad]]
        return " · ".join(p for p in partes if p)
    return "Pago"


def abierto(pago: Pago) -> bool:
    """Pendiente o procesando con sesión de Stripe: se puede continuar o anular (FR-030)."""
    return pago.estado in ESTADOS_ABIERTOS and pago.stripe_checkout_id is not None


def en_revision(pago: Pago, con_anualidad: bool) -> bool:
    """Pagado sin anualidad enlazada: nunca se presenta como alta (FR-040)."""
    return pago.estado == "pagado" and not con_anualidad


def estado_en_palabras(
    pago: Pago, con_anualidad: bool, incidencias_abiertas: int, incidencias_total: int
) -> str:
    if pago.estado == "pendiente":
        return PENDIENTE_DE_PAGO if pago.stripe_checkout_id else NO_INICIADO
    if pago.estado == "pagado":
        if con_anualidad:
            return PAGADO
        # Revisado solo cuando la asociación ha resuelto todas sus incidencias.
        if incidencias_total and not incidencias_abiertas:
            return PAGADO_REVISADO
        return PAGADO_EN_REVISION
    return ESTADOS_PAGO_TEXTO.get(pago.estado, pago.estado)


@dataclass(frozen=True)
class VistaPago:
    """Lo que hace falta, además del pago, para presentarlo (área y panel)."""

    plan: PlanSocio | None
    con_anualidad: bool
    incidencias_abiertas: int
    incidencias_total: int

    def texto(self, pago: Pago) -> str:
        return estado_en_palabras(
            pago, self.con_anualidad, self.incidencias_abiertas, self.incidencias_total
        )


def vistas(db: Session, pagos: Iterable[Pago]) -> dict[int, VistaPago]:
    """Plan, anualidad e incidencias de varios pagos con tres consultas, sin una por pago."""
    pagos = list(pagos)
    ids = [p.id for p in pagos]
    if not ids:
        return {}
    planes = {
        p.id: p
        for p in db.scalars(
            select(PlanSocio).where(PlanSocio.id.in_({p.plan_id for p in pagos if p.plan_id}))
        )
    }
    con_anualidad = set(db.scalars(select(Anualidad.pago_id).where(Anualidad.pago_id.in_(ids))))
    recuento = {
        fila.pago_id: (fila.abiertas, fila.total)
        for fila in db.execute(
            select(
                IncidenciaPago.pago_id,
                func.count().label("total"),
                func.count(case((IncidenciaPago.estado == "abierta", 1))).label("abiertas"),
            )
            .where(IncidenciaPago.pago_id.in_(ids))
            .group_by(IncidenciaPago.pago_id)
        )
    }
    return {
        p.id: VistaPago(
            plan=planes.get(p.plan_id) if p.plan_id else None,
            con_anualidad=p.id in con_anualidad,
            incidencias_abiertas=recuento.get(p.id, (0, 0))[0],
            incidencias_total=recuento.get(p.id, (0, 0))[1],
        )
        for p in pagos
    }


def resumir_error(exc: BaseException) -> str:
    """Tipo y mensaje recortado a 300 caracteres, sin secretos (`motivo_fallo`, `ultimo_error`)."""
    return _resumir(exc)


def abrir_incidencia(
    db: Session,
    *,
    tipo: str,
    detalle: str,
    pago_id: int | None = None,
    cuenta_id: int | None = None,
    evento_id: int | None = None,
    datos: dict[str, Any] | None = None,
) -> int | None:
    """Abre una incidencia para la administración (US8) dentro de la transacción en curso.

    Si el mismo pago ya tiene una abierta del mismo tipo, no se crea otra (un aviso repetido no
    la duplica, `uq_incidencias_pago_abierta`) y devuelve `None`. `detalle` y `datos` nunca
    llevan datos personales ni secretos: importes, códigos e identificadores de Stripe.
    """
    sentencia = (
        insert(IncidenciaPago)
        .values(
            tipo=tipo,
            detalle=detalle[:500],
            pago_id=pago_id,
            cuenta_id=cuenta_id,
            evento_id=evento_id,
            datos=datos or {},
        )
        .on_conflict_do_nothing(
            index_elements=[IncidenciaPago.pago_id, IncidenciaPago.tipo],
            index_where=text("estado = 'abierta' AND pago_id IS NOT NULL"),
        )
        .returning(IncidenciaPago.id)
    )
    incidencia_id = db.scalar(sentencia)
    if incidencia_id is not None:
        auditoria.registrar(
            db,
            "sistema",
            None,
            "incidencia.abierta",
            "incidencia",
            incidencia_id,
            datos={"tipo": tipo, "pago_id": pago_id},
        )
    return incidencia_id


# ── Mi membresía e inicio del pago (US1, research R5 y R15) ───────────────────────────────

# Textos de data-model «Validación», en ese orden.
PAGOS_NO_DISPONIBLES = (
    "El alta en línea está temporalmente indisponible. La asociación puede registrar tu cuota "
    "a mano."
)
SIN_VERIFICAR = "Confirma tu correo para poder pagar la cuota."
CUENTA_NO_ACTIVA = "La cuenta no está activa."
MEMBRESIA_SUSPENDIDA = "Tu membresía está suspendida. Contacta con la asociación."
YA_PAGADA = "Ya tienes pagada la cuota hasta el {fecha}."
PAGO_ABIERTO = "Tienes un pago sin terminar. Continúalo o anúlalo antes de empezar otro."
PAGO_YA_NO_ABIERTO = "Este pago ya no está abierto."
NO_SE_PUDO_INICIAR = "No se ha podido iniciar el pago. Inténtalo de nuevo."
# Un pago sin sesión de Stripe se sustituye o se da por fallido (research R5, FR-011).
SUSTITUIDO = "Sustituido antes de abrir el pago en Stripe"
SIN_SESION_A_TIEMPO = "Stripe no abrió el pago en 23 horas"
# Stripe olvida las claves de idempotencia a las 24 horas: se deja una de margen.
REUTILIZABLE = timedelta(hours=23)
RUTA_RESULTADO = "/area-penasagra/pagos/resultado"


class PagoNoIniciado(Exception):
    """Stripe no respondió o rechazó la operación: 503 «No se ha podido iniciar el pago»."""


@dataclass(frozen=True)
class Inicio:
    """Respuesta de `POST /yo/checkout`: solo el pago y la página de Stripe (FR-012)."""

    pago_id: int
    checkout_url: str


@dataclass(frozen=True)
class DatosMembresia:
    """Todo lo que necesita Mi membresía (`GET /yo/membresia`), sin serializar."""

    estado: EstadoMembresia
    planes: list[tuple[PlanSocio, bool, str | None]]
    pagos_disponibles: bool
    motivo_no_disponible: str | None
    bloqueo: dict[str, Any] | None
    pago_abierto: Pago | None
    vista_abierto: VistaPago | None
    finalidad: str
    inicio_previsto: datetime | None
    cuenta: Cuenta


def _dia(instante: datetime) -> str:
    return instante.astimezone(MADRID).strftime("%d/%m/%Y")


def pagado_por_delante(db: Session, socio_id: int | None, ahora: datetime) -> datetime | None:
    """Fin de lo ya pagado si hay una anualidad no revocada que aún no ha empezado (FR-006)."""
    if socio_id is None:
        return None
    no_revocadas = (Anualidad.socio_id == socio_id, Anualidad.revocada_en.is_(None))
    if not db.scalar(select(exists().where(*no_revocadas, Anualidad.inicio > ahora))):
        return None
    return db.scalar(select(func.max(Anualidad.fin)).where(*no_revocadas))


def bloqueo(
    cuenta: Cuenta, e: EstadoMembresia, por_delante: datetime | None
) -> dict[str, Any] | None:
    """Por qué esta cuenta no puede iniciar un pago ahora, con su texto (R15)."""
    if not cuenta.verificada:
        return {"motivo": "sin_verificar", "texto": SIN_VERIFICAR, "hasta": None}
    if cuenta.estado != "activa":
        return {"motivo": "cuenta_no_activa", "texto": CUENTA_NO_ACTIVA, "hasta": None}
    if e.estado == "suspendida":
        return {"motivo": "suspendida", "texto": MEMBRESIA_SUSPENDIDA, "hasta": None}
    if por_delante is not None:
        texto = YA_PAGADA.format(fecha=_dia(por_delante))
        return {"motivo": "anualidad_futura", "texto": texto, "hasta": por_delante}
    return None


def finalidad_de(e: EstadoMembresia) -> str:
    """Alta si la cuenta nunca fue socia; renovación si ya tiene fila en `socios` (FR-010)."""
    return "cuota_alta" if e.socio_id is None else "cuota_renovacion"


def _cuota_abierta(db: Session, cuenta_id: int, bloquear: bool = False) -> Pago | None:
    """El pago de cuota pendiente o procesando de la cuenta, con sesión o sin ella.

    Como mucho hay uno (`uq_pagos_cuota_abierta`).
    """
    consulta = select(Pago).where(
        Pago.cuenta_id == cuenta_id,
        Pago.estado.in_(ESTADOS_ABIERTOS),
        Pago.finalidad.in_(FINALIDADES_CUOTA),
    )
    return db.scalar(consulta.with_for_update() if bloquear else consulta)


def datos_membresia(
    db: Session, cuenta: Cuenta, ajustes: Settings, ahora: datetime | None = None
) -> DatosMembresia:
    """Estado, modalidades, disponibilidad, bloqueo, pago abierto, inicio y condiciones (R15)."""
    ahora = ahora or membresia.ahora_utc()
    e = membresia.estado(db, cuenta.id, ahora)
    visibles = planes.listar(db, solo_visibles=True)
    abierto_ = _cuota_abierta(db, cuenta.id)
    if abierto_ is not None and not abierto(abierto_):
        abierto_ = None  # sin sesión: aún no hay nada que continuar
    return DatosMembresia(
        estado=e,
        planes=[(p, *planes.contratable(p, ajustes)) for p in visibles],
        pagos_disponibles=ajustes.pagos_disponibles,
        motivo_no_disponible=None if ajustes.pagos_disponibles else PAGOS_NO_DISPONIBLES,
        bloqueo=bloqueo(cuenta, e, pagado_por_delante(db, e.socio_id, ahora)),
        pago_abierto=abierto_,
        vista_abierto=vistas(db, [abierto_])[abierto_.id] if abierto_ else None,
        finalidad=finalidad_de(e),
        inicio_previsto=e.inicio_siguiente,
        cuenta=cuenta,
    )


def _cerrar_sin_sesion(db: Session, pago: Pago, cuenta_id: int, ahora: datetime) -> None:
    """Retira un pago que Stripe no llegó a abrir antes de empezar otro (research R5)."""
    if ahora - pago.creado_en >= REUTILIZABLE:
        pago.estado, pago.motivo_fallo = "fallido", SIN_SESION_A_TIEMPO
        auditoria.registrar(
            db,
            "sistema",
            None,
            "pago.fallido",
            "pago",
            pago.id,
            datos={"motivo": SIN_SESION_A_TIEMPO},
        )
    else:
        pago.estado, pago.motivo_fallo = "cancelado", SUSTITUIDO
        auditoria.registrar(
            db, "cuenta", cuenta_id, "pago.anulado", "pago", pago.id, datos={"causa": "sustituido"}
        )
    db.flush()


def _reutilizable(pago: Pago, plan: PlanSocio, ahora: datetime) -> bool:
    """Mismo plan, mismo precio e importe, sin sesión y con menos de 23 horas (FR-011)."""
    return (
        pago.estado == "pendiente"
        and pago.stripe_checkout_id is None
        and pago.plan_id == plan.id
        and pago.stripe_price_id == plan.stripe_price_unico
        and pago.importe_centimos == plan.importe_centimos
        and ahora - pago.creado_en < REUTILIZABLE
    )


def _preparar(
    db: Session, cuenta_id: int, codigo_plan: str, renovacion: str, ajustes: Settings, ahora
) -> Pago:
    """Transacción A: comprobaciones en el orden de data-model «Validación» y el pago local.

    Con la cuenta bloqueada (FR-007). Devuelve el pago pendiente sin sesión que se va a abrir en
    Stripe: uno nuevo o el de un intento anterior con el mismo plan (misma clave, FR-011).
    """
    from app.services.cuentas import obtener_cuenta  # `cuentas` importa `membresia`

    if not ajustes.pagos_disponibles:
        raise Conflicto(PAGOS_NO_DISPONIBLES)
    cuenta = obtener_cuenta(db, cuenta_id, bloquear=True)
    if cuenta.estado != "activa":
        raise Conflicto(CUENTA_NO_ACTIVA)
    e = membresia.estado(db, cuenta_id, ahora)
    if e.estado == "suspendida":
        raise Conflicto(MEMBRESIA_SUSPENDIDA)
    plan = planes.por_codigo(db, codigo_plan)
    if plan is None:
        raise Conflicto(planes.MODALIDAD_NO_DISPONIBLE)
    contratable, motivo = planes.contratable(plan, ajustes)
    if not contratable:
        raise Conflicto(motivo or planes.MODALIDAD_NO_DISPONIBLE)
    por_delante = pagado_por_delante(db, e.socio_id, ahora)
    if por_delante is not None:
        raise Conflicto(YA_PAGADA.format(fecha=_dia(por_delante)))
    previo = _cuota_abierta(db, cuenta_id, bloquear=True)
    if previo is not None:
        if previo.stripe_checkout_id is not None or previo.estado != "pendiente":
            raise Conflicto(PAGO_ABIERTO)
        if _reutilizable(previo, plan, ahora):
            return previo
        _cerrar_sin_sesion(db, previo, cuenta_id, ahora)
    pago = Pago(
        cuenta_id=cuenta_id,
        plan_id=plan.id,
        finalidad=finalidad_de(e),
        renovacion=renovacion,
        importe_centimos=plan.importe_centimos,
        moneda="EUR",
        modo_real=ajustes.stripe_modo_real,
        stripe_price_id=plan.stripe_price_unico,
        clave_idempotencia=f"pago-{uuid.uuid4().hex}",
    )
    db.add(pago)
    db.flush()
    auditoria.registrar(
        db,
        "cuenta",
        cuenta_id,
        "pago.iniciado",
        "pago",
        pago.id,
        datos={
            "plan": plan.codigo,
            "finalidad": pago.finalidad,
            "importe_centimos": pago.importe_centimos,
        },
    )
    return pago


def _cliente(db: Session, pasarela: Pasarela, cuenta_id: int) -> str:
    """El cliente de Stripe de la cuenta: solo con su identificador, sin correo ni nombre.

    Se crea una vez con una clave estable y se guarda solo si nadie lo guardó antes (R5).
    """
    guardado = db.scalar(select(Cuenta.stripe_customer_id).where(Cuenta.id == cuenta_id))
    if guardado:
        return guardado
    nuevo = pasarela.crear_cliente(
        clave_idempotencia=f"cuenta-{cuenta_id}-cliente", metadatos={"cuenta_id": str(cuenta_id)}
    )
    db.execute(
        update(Cuenta)
        .where(Cuenta.id == cuenta_id, Cuenta.stripe_customer_id.is_(None))
        .values(stripe_customer_id=nuevo)
    )
    db.commit()
    return db.scalar(select(Cuenta.stripe_customer_id).where(Cuenta.id == cuenta_id)) or nuevo


def _fallido(db: Session, pago_id: int, exc: BaseException) -> None:
    """Stripe rechazó la operación: el pago pasa a `fallido` con el motivo resumido."""
    motivo = resumir_error(exc)
    pago = db.scalar(select(Pago).where(Pago.id == pago_id).with_for_update())
    if pago is not None and pago.estado == "pendiente" and pago.stripe_checkout_id is None:
        pago.estado, pago.motivo_fallo = "fallido", motivo
        auditoria.registrar(
            db, "sistema", None, "pago.fallido", "pago", pago_id, datos={"motivo": motivo}
        )
    db.commit()


def iniciar(
    db: Session,
    cuenta_id: int,
    plan: str,
    renovacion: str,
    pasarela: Pasarela | None,
    ajustes: Settings,
    ahora: datetime | None = None,
) -> Inicio:
    """Inicia el pago de la cuota en dos transacciones con Stripe en medio (research R5).

    A: comprobaciones y pago local pendiente, con commit (FR-008). Después, fuera de toda
    transacción, el cliente y la sesión de Checkout con la clave de idempotencia del pago. C:
    guarda la sesión si el pago sigue pendiente y sin ella. `Conflicto` (409) por estado;
    `PagoNoIniciado` (503) si Stripe falla: caído, el pago queda recuperable; rechazado, fallido.
    """
    ahora = ahora or membresia.ahora_utc()
    if pasarela is None:
        raise Conflicto(PAGOS_NO_DISPONIBLES)
    pago = _preparar(db, cuenta_id, plan, renovacion, ajustes, ahora)
    db.commit()
    pago_id = pago.id
    metadatos = {
        "pago_id": str(pago_id),
        "cuenta_id": str(cuenta_id),
        "finalidad": pago.finalidad,
        "plan": plan,
    }
    resultado = f"{ajustes.origen_publico}{RUTA_RESULTADO}?pago={pago_id}"
    try:
        sesion = pasarela.crear_sesion(
            precio=pago.stripe_price_id or "",
            cliente=_cliente(db, pasarela, cuenta_id),
            referencia=str(pago_id),
            metadatos=metadatos,
            url_exito=resultado,
            url_cancelacion=f"{resultado}&cancelado=1",
            clave_idempotencia=pago.clave_idempotencia,
        )
    except OperacionRechazada as exc:
        db.rollback()
        registro.warning("Stripe rechazó el pago %s: %s", pago_id, resumir_error(exc))
        _fallido(db, pago_id, exc)
        raise PagoNoIniciado from None
    except ErrorPasarela as exc:
        db.rollback()
        registro.warning(
            "Stripe no respondió al iniciar el pago %s: %s", pago_id, resumir_error(exc)
        )
        raise PagoNoIniciado from None
    if not sesion.url:
        raise PagoNoIniciado
    # Transacción C.
    pago = db.scalar(select(Pago).where(Pago.id == pago_id).with_for_update())
    if pago is not None and pago.estado == "pendiente" and pago.stripe_checkout_id is None:
        pago.stripe_checkout_id = sesion.id
        pago.checkout_url = sesion.url
        pago.checkout_expira_en = sesion.expira_en
        db.commit()
        return Inicio(pago_id, sesion.url)
    if pago is not None and abierto(pago) and pago.stripe_checkout_id == sesion.id:
        # Otra petición simultánea con la misma clave ya la guardó: la misma página.
        db.commit()
        return Inicio(pago_id, pago.checkout_url or sesion.url)
    db.rollback()
    # El pago cambió mientras Stripe respondía (se sustituyó): su sesión no debe quedar abierta.
    try:
        pasarela.caducar_sesion(sesion.id)
    except ErrorPasarela as exc:
        registro.warning(
            "No se pudo cerrar la sesión huérfana del pago %s: %s", pago_id, resumir_error(exc)
        )
    raise Conflicto(PAGO_YA_NO_ABIERTO)
