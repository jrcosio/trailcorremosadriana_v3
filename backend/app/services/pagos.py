"""Pagos de la cuota con Stripe alojado (feature 015).

La decisión de pago se toma solo aquí, en el servidor, con el cobro confirmado por Stripe: ni la
página de retorno, ni un parámetro, ni un botón activan nada (FR-013). Los servicios reciben la
pasarela como argumento y nunca la construyen (research R2).

Reúne los textos y valores derivados comunes al área y al panel (data-model «Valores derivados»
y «Estado en palabras»), la apertura de incidencias, Mi membresía y el inicio del pago (US1).
"""

from __future__ import annotations

import csv
import io
import logging
import uuid
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Select,
    and_,
    case,
    exists,
    func,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import (
    Administrador,
    Anualidad,
    Cuenta,
    EventoStripe,
    IncidenciaPago,
    Pago,
    PlanSocio,
    Proceso,
    Socio,
)
from app.models.pagos import (
    ESTADOS_ABIERTOS,
    ESTADOS_CERRADOS_SIN_COBRO,
    ESTADOS_COBRADOS,
    ESTADOS_PAGO,
    FINALIDADES_CUOTA,
)
from app.pagos.pasarela import (
    AVISO_SESION_CADUCADA,
    AVISO_SESION_COMPLETADA,
    COBRO_PAGADO,
    COBRO_SIN_PAGAR,
    SESION_ABIERTA,
    SESION_CADUCADA,
    SESION_COMPLETADA,
    AvisoPasarela,
    ErrorPasarela,
    OperacionRechazada,
    Pasarela,
    SesionNoCaducable,
    SesionPago,
)
from app.pagos.pasarela import resumir_error as _resumir
from app.services import auditoria, correo, membresia, planes
from app.services.errores import Conflicto, NoEncontrado
from app.services.fechas import MADRID, a_iso
from app.services.membresia import DatoInvalido, EstadoMembresia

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


def en_revision(
    pago: Pago, con_anualidad: bool, incidencias_abiertas: int, incidencias_total: int
) -> bool:
    """«Pagado · en revisión» (data-model «En revisión»): pagado, sin anualidad y sin revisar.

    Sin revisar es con alguna incidencia abierta o con ninguna todavía; revisado, cuando la
    asociación ha resuelto todas. Revisado o no, un cobro sin anualidad nunca se presenta como
    alta (FR-040): eso lo decide la anualidad, no este valor (US8).
    """
    return (
        pago.estado == "pagado"
        and not con_anualidad
        and (incidencias_abiertas > 0 or incidencias_total == 0)
    )


def estado_en_palabras(
    pago: Pago, con_anualidad: bool, incidencias_abiertas: int, incidencias_total: int
) -> str:
    if pago.estado == "pendiente":
        return PENDIENTE_DE_PAGO if pago.stripe_checkout_id else NO_INICIADO
    if pago.estado == "pagado":
        if con_anualidad:
            return PAGADO
        if en_revision(pago, con_anualidad, incidencias_abiertas, incidencias_total):
            return PAGADO_EN_REVISION
        return PAGADO_REVISADO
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

    def en_revision(self, pago: Pago) -> bool:
        return en_revision(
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


def _bloquear(consulta: Select[tuple[Pago]]) -> Select[tuple[Pago]]:
    """`SELECT … FOR UPDATE` que relee la fila aunque el pago ya esté en la sesión (T105).

    Las sesiones no caducan los objetos al confirmar (`expire_on_commit=False`): sin
    `populate_existing`, un pago ya cargado volvería del bloqueo con su estado de antes, y se
    decidiría como si otra petición (el aviso, otra pestaña) no lo hubiera cambiado mientras tanto.
    """
    return consulta.with_for_update().execution_options(populate_existing=True)


def _cuota_abierta(db: Session, cuenta_id: int, bloquear: bool = False) -> Pago | None:
    """El pago de cuota pendiente o procesando de la cuenta, con sesión o sin ella.

    Como mucho hay uno (`uq_pagos_cuota_abierta`).
    """
    consulta = select(Pago).where(
        Pago.cuenta_id == cuenta_id,
        Pago.estado.in_(ESTADOS_ABIERTOS),
        Pago.finalidad.in_(FINALIDADES_CUOTA),
    )
    return db.scalar(_bloquear(consulta) if bloquear else consulta)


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
    modalidades = [(p, *planes.contratable(p, ajustes)) for p in visibles]
    # US9.1 (convergencia T108): con los pagos activos pero ninguna modalidad que se pueda pagar
    # (sin importe o sin precio), el alta en línea está indisponible, con el mismo aviso. Sin
    # modalidades visibles, la pantalla ya dice que no hay ninguna.
    disponibles = ajustes.pagos_disponibles and (
        not modalidades or any(contratable for _, contratable, _ in modalidades)
    )
    return DatosMembresia(
        estado=e,
        planes=modalidades,
        pagos_disponibles=disponibles,
        motivo_no_disponible=None if disponibles else PAGOS_NO_DISPONIBLES,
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


def _marcar_fallido(db: Session, pago_id: int, motivo: str) -> bool:
    """Pasa a `fallido` un pago pendiente que Stripe no llegó a abrir. Hace `commit`."""
    pago = db.scalar(_bloquear(select(Pago).where(Pago.id == pago_id)))
    cambiado = pago is not None and pago.estado == "pendiente" and pago.stripe_checkout_id is None
    if cambiado:
        pago.estado, pago.motivo_fallo = "fallido", motivo
        auditoria.registrar(
            db, "sistema", None, "pago.fallido", "pago", pago_id, datos={"motivo": motivo}
        )
    db.commit()
    return cambiado


def _fallido(db: Session, pago_id: int, exc: BaseException) -> None:
    """Stripe rechazó la operación: el pago pasa a `fallido` con el motivo resumido."""
    _marcar_fallido(db, pago_id, resumir_error(exc))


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
    pago = db.scalar(_bloquear(select(Pago).where(Pago.id == pago_id)))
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


# ── Avisos de Stripe y aplicación del cobro (US2, research R6–R8 y R10) ─────────────────────

PAGOS_NO_CONFIGURADOS = "Los pagos no están configurados."
FIRMA_NO_VALIDA = "Firma no válida."
AVISO_NO_PROCESADO = "No se ha podido procesar el aviso."
AVISO_DEMASIADO_GRANDE = "El aviso es demasiado grande."
# Un aviso de Checkout ocupa unos pocos KiB; más de esto no es de Stripe (FR-014).
CUERPO_MAXIMO_AVISO = 256 * 1024
MONEDA = "eur"

# Texto de cada incidencia que abre un cobro (data-model «Tipos»; sin datos personales).
DETALLES_INCIDENCIA = {
    "sesion": "La operación de Stripe no es la registrada para este pago.",
    "titular": "La cuenta o el cliente de Stripe del cobro no son los de este pago.",
    "importe": "El importe cobrado no coincide con el esperado.",
    "moneda": "El cobro no es en euros.",
    "plan": "La modalidad del cobro no es la de este pago.",
    "finalidad": "El concepto del cobro no es el de este pago.",
    "pago_desconocido": "Stripe ha confirmado un cobro que no corresponde a ningún pago.",
    "entorno": "Ha llegado un aviso del otro entorno de Stripe (pruebas o real).",
    "cuenta_no_activa": "El cobro ha llegado para una cuenta suspendida o dada de baja.",
    "pago_cerrado": "El cobro ha llegado para un pago anulado, caducado o que no se pudo iniciar.",
    "concesion_fallida": "El cobro está registrado, pero la anualidad no se ha podido conceder.",
    "duplicado": "Ha llegado un segundo cobro para un pago ya cobrado.",
}


def _entero(valor: str | None) -> int | None:
    """Identificador numérico de los metadatos o de la referencia; `None` si no lo es."""
    if valor is None or not valor.isdigit() or len(valor) > 18:
        return None
    return int(valor)


def _pago_de_sesion(db: Session, sesion: SesionPago) -> Pago | None:
    """El pago de una sesión, bloqueado: por los metadatos, la referencia o la sesión (R7)."""
    pago_id = _entero(sesion.metadatos.get("pago_id")) or _entero(sesion.referencia)
    if pago_id is not None:
        pago = db.scalar(_bloquear(select(Pago).where(Pago.id == pago_id)))
        if pago is not None:
            return pago
    return db.scalar(_bloquear(select(Pago).where(Pago.stripe_checkout_id == sesion.id)))


def _cobrada(sesion: SesionPago) -> bool:
    return sesion.estado == SESION_COMPLETADA and sesion.estado_cobro == COBRO_PAGADO


def _incidencia(
    db: Session,
    tipo: str,
    pago: Pago | None,
    evento_id: int | None,
    esperado: Any = None,
    recibido: Any = None,
    **referencias: Any,
) -> None:
    datos = {"esperado": esperado, "recibido": recibido, **referencias}
    abrir_incidencia(
        db,
        tipo=tipo,
        detalle=DETALLES_INCIDENCIA[tipo],
        pago_id=pago.id if pago else None,
        cuenta_id=pago.cuenta_id if pago else None,
        evento_id=evento_id,
        datos={k: v for k, v in datos.items() if v is not None},
    )


def _discrepancias(db: Session, pago: Pago, sesion: SesionPago) -> list[tuple[str, Any, Any]]:
    """Las comprobaciones de FR-016 con lo esperado y lo recibido (R7), en ese orden."""
    cuenta = db.get(Cuenta, pago.cuenta_id)
    plan = db.get(PlanSocio, pago.plan_id) if pago.plan_id else None
    fallos: list[tuple[str, Any, Any]] = []
    if pago.stripe_checkout_id is not None and pago.stripe_checkout_id != sesion.id:
        fallos.append(("sesion", pago.stripe_checkout_id, sesion.id))
    cliente = cuenta.stripe_customer_id if cuenta else None
    cuenta_meta = sesion.metadatos.get("cuenta_id")
    if cuenta_meta != str(pago.cuenta_id) or sesion.cliente != cliente:
        fallos.append(
            (
                "titular",
                {"cuenta_id": pago.cuenta_id, "cliente": cliente},
                {"cuenta_id": cuenta_meta, "cliente": sesion.cliente},
            )
        )
    if sesion.importe_centimos != pago.importe_centimos:
        fallos.append(("importe", pago.importe_centimos, sesion.importe_centimos))
    if (sesion.moneda or "").lower() != MONEDA:
        fallos.append(("moneda", MONEDA, sesion.moneda))
    codigo = plan.codigo if plan else None
    if sesion.metadatos.get("plan") != codigo:
        fallos.append(("plan", codigo, sesion.metadatos.get("plan")))
    if sesion.metadatos.get("finalidad") != pago.finalidad:
        fallos.append(("finalidad", pago.finalidad, sesion.metadatos.get("finalidad")))
    return fallos


def _encolar_confirmacion(
    db: Session, ajustes: Settings, pago: Pago, anualidad: Anualidad, alta: bool
) -> None:
    """Un solo correo de alta o de renovación por pago (FR-025, R19)."""
    from app.services.cuentas import enlace  # `cuentas` importa `membresia`

    cuenta = db.get(Cuenta, pago.cuenta_id)
    socio = membresia.socio_de_cuenta(db, pago.cuenta_id)
    plan = db.get(PlanSocio, anualidad.plan_id)
    if cuenta is None or socio is None or plan is None or not cuenta.correo:
        return
    correo.encolar(
        db,
        cuenta.correo,
        "cuota_alta" if alta else "cuota_renovacion",
        {
            "nombre": cuenta.nombre,
            "numero": f"{socio.numero:04d}",
            "modalidad": plan.nombre,
            "hasta": a_iso(anualidad.fin),
            "importe_centimos": anualidad.importe_centimos,
            "carnet": enlace(ajustes, ""),
            "pagos": enlace(ajustes, "pagos"),
            "area": enlace(ajustes, ""),
        },
        cuenta_id=cuenta.id,
        clave_unica=f"pago-{pago.id}-confirmacion",
    )


def _conceder(
    db: Session, pago: Pago, ajustes: Settings, ahora: datetime, evento_id: int | None
) -> Anualidad | None:
    """Concede la anualidad con el único punto de alta de la 014, dentro de un `SAVEPOINT`.

    Una regla de la 014 que lo impide (un solape, por ejemplo) no se arregla repitiendo el aviso:
    se deshace solo el `SAVEPOINT` y queda la incidencia `concesion_fallida` (FR-018).
    """
    plan = db.get(PlanSocio, pago.plan_id) if pago.plan_id else None
    # `datos` lleva la operación de Stripe, como las demás incidencias (data-model).
    sesion = pago.stripe_checkout_id
    if plan is None:
        motivo = "El pago no tiene modalidad."
        _incidencia(db, "concesion_fallida", pago, evento_id, motivo=motivo, sesion=sesion)
        return None
    try:
        with db.begin_nested():
            # Las fechas se calculan ahora, al confirmarse, sin comprobar el inicio que se
            # mostró antes de pagar (R8, US4.4).
            return membresia.conceder_anualidad(
                db,
                pago.cuenta_id,
                plan=plan.codigo,
                origen="stripe",
                importe_centimos=pago.cobrado_centimos or 0,
                secreto=ajustes.secreto_carnet,
                pago_id=pago.id,
                ahora=ahora,
            )
    except (Conflicto, DatoInvalido) as exc:
        motivo = exc.mensaje if isinstance(exc, Conflicto) else str(exc)
        _incidencia(db, "concesion_fallida", pago, evento_id, motivo=motivo, sesion=sesion)
        return None


def aplicar_cobro(
    db: Session,
    sesion: SesionPago,
    ajustes: Settings,
    ahora: datetime | None = None,
    evento_id: int | None = None,
) -> int | None:
    """Aplica un cobro confirmado por Stripe, una sola vez (research R7, FR-016–FR-026).

    La llaman el aviso, la consulta del resultado, la anulación y la revisión de pendientes: el
    bloqueo del pago los ordena y el segundo ve el cobro ya aplicado. Registra siempre el dinero;
    concede la anualidad solo si todo coincide y la cuenta está activa, y si no, abre incidencias.
    No hace `commit`. Devuelve el id del pago, o `None` si la sesión no corresponde a ninguno.
    """
    ahora = ahora or membresia.ahora_utc()
    pago = _pago_de_sesion(db, sesion)
    if pago is None:
        if _cobrada(sesion):
            _incidencia(
                db,
                "pago_desconocido",
                None,
                evento_id,
                recibido=sesion.importe_centimos,
                sesion=sesion.id,
                payment_intent=sesion.payment_intent,
            )
        return None
    if pago.estado in ESTADOS_COBRADOS:
        otra_operacion = sesion.id != pago.stripe_checkout_id or (
            sesion.payment_intent is not None
            and sesion.payment_intent != pago.stripe_payment_intent_id
        )
        if _cobrada(sesion) and otra_operacion:
            _incidencia(
                db,
                "duplicado",
                pago,
                evento_id,
                esperado=pago.stripe_payment_intent_id,
                recibido=sesion.payment_intent,
                sesion=sesion.id,
            )
        return pago.id
    if not _cobrada(sesion):
        # Completada sin cobro: espera (improbable con solo tarjeta, P25).
        misma = pago.stripe_checkout_id in (None, sesion.id)
        completada_sin_cobro = (
            sesion.estado == SESION_COMPLETADA and sesion.estado_cobro == COBRO_SIN_PAGAR
        )
        if misma and completada_sin_cobro and pago.estado == "pendiente":
            pago.estado = "procesando"
            db.flush()
        return pago.id

    fallos = _discrepancias(db, pago, sesion)
    estado_previo = pago.estado
    # El dinero se registra siempre, coincida o no (FR-023, FR-040).
    if pago.stripe_checkout_id is None and not any(t == "sesion" for t, _, _ in fallos):
        pago.stripe_checkout_id = sesion.id  # Stripe creó la sesión pero no llegó a responder
    pago.estado = "pagado"
    pago.cobrado_centimos = sesion.importe_centimos or 0
    pago.pagado_en = ahora
    pago.stripe_payment_intent_id = sesion.payment_intent
    if sesion.url_recibo:
        pago.url_recibo = sesion.url_recibo
    db.flush()
    for tipo, esperado, recibido in fallos:
        _incidencia(db, tipo, pago, evento_id, esperado, recibido, sesion=sesion.id)
    if estado_previo in ESTADOS_CERRADOS_SIN_COBRO:
        _incidencia(db, "pago_cerrado", pago, evento_id, esperado=estado_previo, sesion=sesion.id)

    anualidad = None
    if not fallos:
        cuenta = db.get(Cuenta, pago.cuenta_id)
        if cuenta is None or cuenta.estado != "activa":
            _incidencia(
                db,
                "cuenta_no_activa",
                pago,
                evento_id,
                esperado="activa",
                recibido=cuenta.estado if cuenta else None,
                sesion=sesion.id,
            )
        else:
            alta = membresia.socio_de_cuenta(db, pago.cuenta_id) is None
            anualidad = _conceder(db, pago, ajustes, ahora, evento_id)
            if anualidad is not None:
                pago.socio_id = anualidad.socio_id
                _encolar_confirmacion(db, ajustes, pago, anualidad, alta)
    if anualidad is not None:
        confirmado = {"anualidad_id": anualidad.id, "en_revision": False}
    else:
        abiertas = db.scalars(
            select(IncidenciaPago.tipo).where(
                IncidenciaPago.pago_id == pago.id, IncidenciaPago.estado == "abierta"
            )
        ).all()
        confirmado = {"incidencias": sorted(abiertas), "en_revision": True}
    auditoria.registrar(db, "sistema", None, "pago.confirmado", "pago", pago.id, datos=confirmado)
    db.flush()
    return pago.id


def marcar_caducado(db: Session, sesion: SesionPago, origen: str) -> int | None:
    """La sesión de Stripe caducó: el pago pasa a `expirado` solo si seguía abierto (R10).

    Nunca toca un pago cobrado (FR-020, US2.6). `origen`: `aviso`, `consulta` o `revision`.
    """
    pago = _pago_de_sesion(db, sesion)
    if pago is None:
        return None
    if pago.estado in ESTADOS_ABIERTOS and pago.stripe_checkout_id in (None, sesion.id):
        pago.estado = "expirado"
        auditoria.registrar(
            db, "sistema", None, "pago.caducado", "pago", pago.id, datos={"origen": origen}
        )
        db.flush()
    return pago.id


def _evento_bloqueado(db: Session, aviso: AvisoPasarela) -> EventoStripe:
    """Registra el aviso una sola vez y lo bloquea: los repetidos esperan al primero (SC-003)."""
    db.execute(
        insert(EventoStripe)
        .values(
            stripe_event_id=aviso.id,
            tipo=aviso.tipo[:100],
            objeto_id=aviso.objeto_id,
            modo_real=aviso.modo_real,
        )
        .on_conflict_do_nothing(index_elements=[EventoStripe.stripe_event_id])
    )
    return db.scalars(
        select(EventoStripe)
        .where(EventoStripe.stripe_event_id == aviso.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()


def procesar_aviso(
    db: Session, aviso: AvisoPasarela, ajustes: Settings, ahora: datetime | None = None
) -> int | None:
    """Procesa un aviso con la firma ya verificada, en una transacción (research R6).

    Un aviso ya `procesado` o `ignorado` no hace nada (FR-019). No hace `commit`: la ruta lo
    hace y solo entonces responde 2xx (FR-022). Devuelve el pago del aviso, si lo hay, para pedir
    después el recibo de un cobro (US3, R10).
    """
    ahora = ahora or membresia.ahora_utc()
    evento = _evento_bloqueado(db, aviso)
    if evento.estado in ("procesado", "ignorado"):
        return evento.pago_id
    evento.intentos += 1
    estado = "procesado"
    pago_id = None
    if aviso.modo_real != ajustes.stripe_modo_real:
        # Sin enlazar a ningún pago: el `pago_id` de los metadatos es de otra base (US8.3).
        estado = "ignorado"
        _incidencia(
            db,
            "entorno",
            None,
            evento.id,
            esperado="real" if ajustes.stripe_modo_real else "pruebas",
            recibido="real" if aviso.modo_real else "pruebas",
            evento=aviso.id,
            objeto=aviso.objeto_id,
        )
    elif aviso.tipo == AVISO_SESION_COMPLETADA and aviso.sesion is not None:
        pago_id = aplicar_cobro(db, aviso.sesion, ajustes, ahora, evento_id=evento.id)
    elif aviso.tipo == AVISO_SESION_CADUCADA and aviso.sesion is not None:
        pago_id = marcar_caducado(db, aviso.sesion, "aviso")
    else:
        estado = "ignorado"  # cualquier otro tipo (FR-021)
    evento.estado, evento.procesado_en, evento.pago_id = estado, ahora, pago_id
    evento.ultimo_error = None
    db.flush()
    return pago_id


def registrar_error_aviso(db: Session, aviso: AvisoPasarela, exc: BaseException) -> None:
    """Tras un fallo y su `rollback`, deja el aviso en `error` en otra transacción (R6, FR-018).

    Cuenta el intento y guarda el error resumido, nunca el cuerpo. Un aviso que otro proceso ya
    completó no se toca. Hace `commit`.
    """
    error = resumir_error(exc)
    db.execute(
        insert(EventoStripe)
        .values(
            stripe_event_id=aviso.id,
            tipo=aviso.tipo[:100],
            objeto_id=aviso.objeto_id,
            modo_real=aviso.modo_real,
            estado="error",
            intentos=1,
            ultimo_error=error,
        )
        .on_conflict_do_update(
            index_elements=[EventoStripe.stripe_event_id],
            set_={
                "estado": "error",
                "intentos": EventoStripe.intentos + 1,
                "ultimo_error": error,
            },
            where=EventoStripe.estado.not_in(("procesado", "ignorado")),
        )
    )
    db.commit()


# ── Estado de un pago desde la página de resultado (US3, research R10) ──────────────────────

PAGO_NO_ENCONTRADO = "No encontramos ese pago."
# Como mucho una consulta a Stripe cada cinco segundos por pago, aunque haya varias pestañas.
REFRESCO = timedelta(seconds=5)


def _toca_consultar(db: Session, pago_id: int, ahora: datetime) -> bool:
    """Reserva la consulta a Stripe de este pago (`consultado_en`) y confirma la reserva.

    El `UPDATE … RETURNING` es atómico: de dos peticiones simultáneas, solo una la consigue.
    """
    reservado = db.scalar(
        update(Pago)
        .where(
            Pago.id == pago_id,
            (Pago.consultado_en.is_(None)) | (Pago.consultado_en < ahora - REFRESCO),
        )
        .values(consultado_en=ahora)
        .returning(Pago.id)
    )
    db.commit()
    return reservado is not None


def _aplicar_sesion(
    db: Session, sesion: SesionPago, ajustes: Settings, ahora: datetime, origen: str
) -> None:
    """Lo que dice Stripe de la sesión, con las mismas reglas que el aviso (FR-019, FR-029)."""
    if sesion.estado == SESION_COMPLETADA:
        aplicar_cobro(db, sesion, ajustes, ahora)
    elif sesion.estado == SESION_CADUCADA:
        marcar_caducado(db, sesion, origen)


def concedio_alta(db: Session, pago: Pago) -> bool:
    """Si la anualidad de este pago fue la primera del socio: alta, y si no, renovación.

    Es lo mismo que decidió el correo al confirmarse (FR-010): la finalidad se fija al iniciar el
    pago, pero un alta manual entre medias lo convierte en renovación (convergencia T109). El
    socio nace con su primera anualidad, así que basta con mirar si hay otra anterior.
    """
    anualidad = db.scalar(select(Anualidad).where(Anualidad.pago_id == pago.id))
    if anualidad is None:
        return False
    anterior = exists().where(Anualidad.socio_id == anualidad.socio_id, Anualidad.id < anualidad.id)
    return not db.scalar(select(anterior))


def _sin_recibo(pago: Pago) -> bool:
    return pago.estado in ESTADOS_COBRADOS and not pago.url_recibo and bool(pago.stripe_checkout_id)


def consultar(
    db: Session,
    cuenta_id: int,
    pago_id: int,
    pasarela: Pasarela | None,
    ajustes: Settings,
    ahora: datetime | None = None,
) -> tuple[Pago, bool]:
    """El pago de la cuenta, actualizado con Stripe si sigue abierto (R10, FR-027–FR-029).

    El filtro por cuenta va en la misma sentencia: un pago ajeno o inexistente da el mismo 404
    (FR-028). La petición en sí nunca activa nada; si Stripe no responde, se devuelve el estado
    guardado. Devuelve además si hay que pedir el recibo tras responder (cobrado y sin él).
    """
    ahora = ahora or membresia.ahora_utc()
    consulta = select(Pago).where(Pago.id == pago_id, Pago.cuenta_id == cuenta_id)
    pago = db.scalar(consulta)
    if pago is None:
        raise NoEncontrado(PAGO_NO_ENCONTRADO)
    abierto_ = pago.estado in ESTADOS_ABIERTOS and pago.stripe_checkout_id is not None
    if pasarela is None or not (abierto_ or _sin_recibo(pago)):
        return pago, False
    if not _toca_consultar(db, pago.id, ahora):
        return pago, False
    if abierto_:
        try:
            sesion = pasarela.obtener_sesion(pago.stripe_checkout_id or "")
        except ErrorPasarela as exc:
            registro.warning(
                "Stripe no respondió sobre el pago %s: %s", pago_id, resumir_error(exc)
            )
        else:
            _aplicar_sesion(db, sesion, ajustes, ahora, "consulta")
            db.commit()
        pago = db.scalars(consulta.execution_options(populate_existing=True)).one()
    return pago, _sin_recibo(pago)


def completar_recibo(fabrica: Callable[[], Session], pasarela: Pasarela, pago_id: int) -> None:
    """Pide a Stripe la página del recibo de un pago cobrado y la guarda si aún no la tiene.

    Se ejecuta después de responder (`BackgroundTasks`), con una sesión propia. Si falla, lo
    vuelve a intentar la siguiente consulta del resultado y, en último término, `revisar-pagos`
    (R10 y R12): `url_recibo` nulo en un pago cobrado es el estado persistente que lo indica.
    """
    with fabrica() as db:
        try:
            _pedir_recibo(db, pasarela, pago_id)
        except ErrorPasarela as exc:
            registro.warning(
                "No se ha podido obtener el recibo del pago %s: %s", pago_id, resumir_error(exc)
            )


def _pedir_recibo(db: Session, pasarela: Pasarela, pago_id: int) -> bool:
    """Guarda la página del recibo si el pago cobrado aún no la tiene y Stripe ya la ofrece.

    Sin transacción abierta durante la llamada a Stripe. Lanza `ErrorPasarela` si Stripe falla.
    Devuelve si se ha guardado.
    """
    pago = db.get(Pago, pago_id)
    if pago is None or not _sin_recibo(pago):
        return False
    sesion_id = pago.stripe_checkout_id or ""
    db.rollback()
    sesion = pasarela.obtener_sesion(sesion_id, con_recibo=True)
    url = sesion.url_recibo
    if not url or not url.startswith("https://"):
        return False
    guardado = db.scalar(
        update(Pago)
        .where(Pago.id == pago_id, Pago.url_recibo.is_(None))
        .values(url_recibo=url)
        .returning(Pago.id)
    )
    db.commit()
    return guardado is not None


# ── US5 · Mis pagos (research R15, FR-038 y FR-039) ─────────────────────────────────────────

LIMITE_PAGINA = 100


def listar_propios(
    db: Session, cuenta_id: int, limite: int, desplazamiento: int
) -> tuple[list[tuple[Pago, VistaPago]], int]:
    """Los pagos de la cuenta, del más reciente al más antiguo, con su vista y el total.

    Solo filtra por la cuenta: quien ya no es socio sigue viendo todo su historial (FR-039).
    """
    propios = Pago.cuenta_id == cuenta_id
    total = db.scalar(select(func.count()).select_from(Pago).where(propios)) or 0
    pagina = list(
        db.scalars(
            select(Pago)
            .where(propios)
            .order_by(Pago.creado_en.desc(), Pago.id.desc())
            .limit(limite)
            .offset(desplazamiento)
        )
    )
    v = vistas(db, pagina)
    return [(p, v[p.id]) for p in pagina], total


# ── US6 · Retomar o anular un pago sin terminar (P26, research R11) ─────────────────────────

NO_SE_PUDO_ANULAR = "No se ha podido anular el pago. Inténtalo de nuevo."


class PagoNoAnulado(Exception):
    """Stripe no cerró la sesión: 503 «No se ha podido anular el pago» y sigue abierto (US6.4)."""


def _anulado(db: Session, pago: Pago, actor: tuple[str, int | None], causa: str) -> None:
    pago.estado = "cancelado"
    auditoria.registrar(
        db, actor[0], actor[1], "pago.anulado", "pago", pago.id, datos={"causa": causa}
    )
    db.flush()


def _cerrar_en_stripe(
    db: Session,
    pago_id: int,
    sesion_id: str,
    pasarela: Pasarela,
    ajustes: Settings,
    ahora: datetime,
    actor: tuple[str, int | None],
    causa: str,
) -> None:
    """Paso 2 de R11, sin transacción abierta mientras se llama a Stripe. Hace `commit`.

    Si Stripe cierra la sesión, el pago pasa a `cancelado` (si sigue pendiente). Si responde que
    ya no estaba abierta, se aplica lo que diga la sesión: el cobro con las reglas de una sola vez
    (US6.3) o la caducidad. Lanza `ErrorPasarela` si Stripe no responde o rechaza la petición.
    """
    try:
        pasarela.caducar_sesion(sesion_id)
    except SesionNoCaducable:
        sesion = pasarela.obtener_sesion(sesion_id)
        _aplicar_sesion(db, sesion, ajustes, ahora, "anulacion")
        db.commit()
        return
    pago = db.scalar(_bloquear(select(Pago).where(Pago.id == pago_id)))
    if pago is not None and pago.estado == "pendiente" and pago.stripe_checkout_id == sesion_id:
        _anulado(db, pago, actor, causa)
    db.commit()


def anular(
    db: Session,
    cuenta_id: int,
    pago_id: int,
    pasarela: Pasarela | None,
    ajustes: Settings,
    ahora: datetime | None = None,
) -> tuple[Pago, bool]:
    """Anula un pago propio pendiente: primero en Stripe y solo entonces aquí (FR-034, R11).

    404 si es de otra cuenta o no existe (el mismo que la consulta, FR-028); 409 si ya no está
    pendiente. Sin sesión de Stripe se anula sin llamar a nadie. `PagoNoAnulado` (503) si Stripe
    no lo cierra: el pago sigue abierto y se puede reintentar. Devuelve el pago y si hay que pedir
    su recibo (cuando Stripe dice que ya se cobró).
    """
    ahora = ahora or membresia.ahora_utc()
    consulta = select(Pago).where(Pago.id == pago_id, Pago.cuenta_id == cuenta_id)
    pago = db.scalar(_bloquear(consulta))
    if pago is None:
        raise NoEncontrado(PAGO_NO_ENCONTRADO)
    if pago.estado != "pendiente":
        raise Conflicto(PAGO_YA_NO_ABIERTO)
    actor = ("cuenta", cuenta_id)
    if pago.stripe_checkout_id is None:
        _anulado(db, pago, actor, "anulacion")
        db.commit()
        return pago, False
    sesion_id = pago.stripe_checkout_id
    db.commit()
    if pasarela is None:
        raise PagoNoAnulado
    try:
        _cerrar_en_stripe(db, pago_id, sesion_id, pasarela, ajustes, ahora, actor, "anulacion")
    except ErrorPasarela as exc:
        db.rollback()
        registro.warning("Stripe no cerró el pago %s al anularlo: %s", pago_id, resumir_error(exc))
        raise PagoNoAnulado from None
    pago = db.scalars(consulta.execution_options(populate_existing=True)).one()
    if pago.estado in ESTADOS_ABIERTOS:
        raise PagoNoAnulado  # Stripe la mantiene abierta: no se puede dar por anulado
    return pago, _sin_recibo(pago)


def anular_por_baja(
    db: Session,
    cuenta_id: int,
    pasarela: Pasarela | None,
    ajustes: Settings,
    ahora: datetime | None = None,
) -> None:
    """Tras el `commit` de la baja, intenta anular el pago de cuota pendiente (FR-037, R11).

    Nunca impide la baja: un fallo de Stripe se registra y el pago queda abierto. Si después
    llega el cobro, `aplicar_cobro` abre `cuenta_no_activa` (FR-024).
    """
    ahora = ahora or membresia.ahora_utc()
    pago = _cuota_abierta(db, cuenta_id, bloquear=True)
    if pago is None or pago.estado != "pendiente":
        db.commit()
        return
    actor = ("sistema", None)
    if pago.stripe_checkout_id is None:
        _anulado(db, pago, actor, "baja")
        db.commit()
        return
    pago_id, sesion_id = pago.id, pago.stripe_checkout_id
    db.commit()
    if pasarela is None:
        registro.warning("Sin pagos configurados: el pago %s sigue abierto tras la baja", pago_id)
        return
    try:
        _cerrar_en_stripe(db, pago_id, sesion_id, pasarela, ajustes, ahora, actor, "baja")
    except ErrorPasarela as exc:
        db.rollback()
        registro.warning("Stripe no cerró el pago %s tras la baja: %s", pago_id, resumir_error(exc))


# ── US6 · Revisión de pendientes antiguos: `revisar-pagos` (research R12, FR-036) ──────────

PROCESO_REVISION = "revisar-pagos"
# Recibos que se completan en la revisión (R10): los cobros de los últimos 30 días.
DIAS_RECIBOS = timedelta(days=30)


@dataclass
class Revision:
    """Resumen de una vuelta, sin datos personales: solo cuántos pagos en cada caso."""

    revisados: int = 0
    confirmados: int = 0
    caducados: int = 0
    fallidos: int = 0
    sin_cambios: int = 0
    recibos: int = 0
    errores: int = 0


def _revisar_pago(
    db: Session, pasarela: Pasarela, ajustes: Settings, pago_id: int, ahora: datetime
) -> str:
    """Un pago abierto según su estado real en Stripe; devuelve el campo de `Revision`.

    Lanza `ErrorPasarela` si Stripe falla: el pago queda como estaba.
    """
    pago = db.get(Pago, pago_id)
    if pago is None or pago.estado not in ESTADOS_ABIERTOS:
        return "sin_cambios"
    if pago.stripe_checkout_id is None:
        # Stripe no llegó a abrirlo y su clave de idempotencia ya no vale (R5).
        if ahora - pago.creado_en < REUTILIZABLE:
            return "sin_cambios"
        return "fallidos" if _marcar_fallido(db, pago_id, SIN_SESION_A_TIEMPO) else "sin_cambios"
    sesion_id = pago.stripe_checkout_id
    db.rollback()  # ninguna transacción abierta mientras se espera a Stripe
    sesion = pasarela.obtener_sesion(sesion_id)
    vencida = sesion.expira_en is not None and sesion.expira_en <= ahora
    if sesion.estado == SESION_ABIERTA and vencida:
        # Stripe aún la da por abierta tras su `expires_at`: se cierra antes de darla por caducada.
        try:
            sesion = pasarela.caducar_sesion(sesion_id)
        except SesionNoCaducable:
            sesion = pasarela.obtener_sesion(sesion_id)
    _aplicar_sesion(db, sesion, ajustes, ahora, "revision")
    db.commit()
    nuevo = db.scalar(select(Pago.estado).where(Pago.id == pago_id))
    if nuevo in ESTADOS_COBRADOS:
        return "confirmados"
    return "caducados" if nuevo == "expirado" else "sin_cambios"


def _registrar_revision(db: Session, ahora: datetime, r: Revision) -> None:
    """Deja el último resultado en `procesos` (R12), con el error si algún pago falló."""
    db.execute(
        insert(Proceso)
        .values(nombre=PROCESO_REVISION, detalle={})
        .on_conflict_do_nothing(index_elements=[Proceso.nombre])
    )
    fila = db.get(Proceso, PROCESO_REVISION, with_for_update=True, populate_existing=True)
    if fila is None:  # pragma: no cover - la fila se acaba de insertar
        return
    fila.detalle = asdict(r)
    fila.ultimo_intento_en = ahora
    if r.errores:
        plural = "pago" if r.errores == 1 else "pagos"
        fila.ultimo_error = f"{r.errores} {plural} sin respuesta de Stripe"
    else:
        fila.ultimo_exito_en = ahora
    db.commit()


def revisar_pendientes(
    fabrica: Callable[[], Session],
    pasarela: Pasarela,
    ajustes: Settings,
    horas: float = 24,
    ahora: datetime | None = None,
) -> Revision:
    """Revisa los pagos abiertos con más de `horas` y completa los recibos que falten (R12).

    Cada pago en su propia transacción, partiendo del estado bloqueado: lanzarla dos veces no
    cambia nada más (FR-036, US6.8). Un fallo de Stripe deja ese pago como estaba y sigue.
    """
    ahora = ahora or membresia.ahora_utc()
    r = Revision()
    with fabrica() as db:
        pendientes = list(
            db.scalars(
                select(Pago.id)
                .where(
                    Pago.estado.in_(ESTADOS_ABIERTOS),
                    Pago.creado_en <= ahora - timedelta(hours=horas),
                )
                .order_by(Pago.id)
            )
        )
    for pago_id in pendientes:
        r.revisados += 1
        with fabrica() as db:
            try:
                caso = _revisar_pago(db, pasarela, ajustes, pago_id, ahora)
            except ErrorPasarela as exc:
                db.rollback()
                registro.warning(
                    "Stripe no respondió al revisar el pago %s: %s", pago_id, resumir_error(exc)
                )
                r.errores += 1
                continue
            setattr(r, caso, getattr(r, caso) + 1)
    # Después de los pendientes, para incluir los que se acaban de confirmar (R10).
    with fabrica() as db:
        sin_recibo = list(
            db.scalars(
                select(Pago.id)
                .where(
                    Pago.estado.in_(ESTADOS_COBRADOS),
                    Pago.url_recibo.is_(None),
                    Pago.stripe_checkout_id.is_not(None),
                    Pago.pagado_en >= ahora - DIAS_RECIBOS,
                )
                .order_by(Pago.id)
            )
        )
    for pago_id in sin_recibo:
        with fabrica() as db:
            try:
                if _pedir_recibo(db, pasarela, pago_id):
                    r.recibos += 1
            except ErrorPasarela as exc:
                db.rollback()
                registro.warning(
                    "No se ha podido obtener el recibo del pago %s: %s",
                    pago_id,
                    resumir_error(exc),
                )
                r.errores += 1
    with fabrica() as db:
        _registrar_revision(db, ahora, r)
    return r


# ── US7 · Cuotas, pagos e incidencias en el panel (research R16 y R22) ───────────────────────

PAGO_NO_EXISTE = "El pago no existe."
INCIDENCIA_NO_EXISTE = "La incidencia no existe."
YA_RESUELTA = "La incidencia ya está resuelta."
CUENTA_DE_BAJA = "Cuenta dada de baja"
LIMITE_PANEL = 100
BUSQUEDA_MAX = membresia.BUSQUEDA_MAX
# Un identificador de pago cabe en un `bigint`; uno de socio, en un `integer`.
CIFRAS_ID_MAX = 18
NOTA_MIN = 3
NOTA_MAX = 500
ESTADOS_FILTRO = (*ESTADOS_PAGO, "abierto", "en_revision", "cobrado")


def _revisa(etiqueta: str) -> str:
    return f"Revisa el campo «{etiqueta}»."


def nombre_persona(cuenta: Cuenta) -> str:
    """«Nombre Apellidos», o «Cuenta dada de baja»: la baja ya está anonimizada (feature 013)."""
    if cuenta.estado == "baja":
        return CUENTA_DE_BAJA
    return f"{cuenta.nombre} {cuenta.apellidos}".strip()


@dataclass(frozen=True)
class FiltrosPagos:
    """Filtros del listado y de la exportación (contracts/admin-pagos.openapi.yaml)."""

    desde: date | None = None
    hasta: date | None = None
    pagado_desde: date | None = None
    pagado_hasta: date | None = None
    q: str | None = None
    cuenta: int | None = None
    finalidad: str | None = None
    plan: str | None = None
    estado: str | None = None
    con_incidencia: bool | None = None

    def comprobar(self) -> None:
        """Un intervalo al revés no tiene sentido: 400 nombrando el campo final."""
        if self.desde and self.hasta and self.desde > self.hasta:
            raise DatoInvalido(_revisa("hasta"))
        if self.pagado_desde and self.pagado_hasta and self.pagado_desde > self.pagado_hasta:
            raise DatoInvalido(_revisa("cobrado hasta"))

    def parametros(self) -> dict[str, str | int | bool]:
        """Los parámetros de `GET /pagos` que reproducen este filtro (fechas en ISO)."""
        return {
            clave: valor.isoformat() if isinstance(valor, date) else valor
            for clave, valor in asdict(self).items()
            if valor is not None
        }


def _dia_madrid(columna) -> ColumnElement[date]:
    return func.date(func.timezone("Europe/Madrid", columna))


def _con_anualidad() -> ColumnElement[bool]:
    return exists().where(Anualidad.pago_id == Pago.id)


def _con_incidencias(solo_abiertas: bool) -> ColumnElement[bool]:
    condiciones = [IncidenciaPago.pago_id == Pago.id]
    if solo_abiertas:
        condiciones.append(IncidenciaPago.estado == "abierta")
    return exists().where(*condiciones)


def condicion_estado(estado: str) -> ColumnElement[bool]:
    """Uno de los nueve estados o un derivado de data-model, como lo dice «Estado en palabras».

    `en_revision` es lo que se lee «Pagado · en revisión»: pagado, sin anualidad y sin estar
    revisado (alguna incidencia abierta, o ninguna todavía).
    """
    if estado == "abierto":
        return and_(Pago.estado.in_(ESTADOS_ABIERTOS), Pago.stripe_checkout_id.is_not(None))
    if estado == "cobrado":
        return Pago.estado.in_(ESTADOS_COBRADOS)
    if estado == "en_revision":
        return and_(
            Pago.estado == "pagado",
            ~_con_anualidad(),
            or_(_con_incidencias(True), ~_con_incidencias(False)),
        )
    return Pago.estado == estado


def _condiciones_pagos(f: FiltrosPagos) -> list[ColumnElement[bool]]:
    """Las condiciones de un filtro, todas en la base; las comparten listado, CSV y resumen."""
    condiciones: list[ColumnElement[bool]] = []
    if f.desde:
        condiciones.append(_dia_madrid(Pago.creado_en) >= f.desde)
    if f.hasta:
        condiciones.append(_dia_madrid(Pago.creado_en) <= f.hasta)
    if f.pagado_desde:
        condiciones.append(_dia_madrid(Pago.pagado_en) >= f.pagado_desde)
    if f.pagado_hasta:
        condiciones.append(_dia_madrid(Pago.pagado_en) <= f.pagado_hasta)
    texto = (f.q or "").strip().lower()[:BUSQUEDA_MAX]
    if texto:
        # La misma expresión que el índice trigrama de la 013; `%`, `_` y `\` como texto.
        escapado = texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        persona = func.lower(Cuenta.nombre + " " + Cuenta.apellidos + " " + Cuenta.correo)
        por_texto = persona.like(f"%{escapado}%", escape="\\")
        if texto.isascii() and texto.isdigit() and len(texto) <= CIFRAS_ID_MAX:
            numero = int(texto)
            por_texto = or_(por_texto, Pago.id == numero)
            if len(texto) <= membresia.NUMERO_CIFRAS_MAX:
                por_texto = or_(por_texto, Socio.numero == numero)
        condiciones.append(por_texto)
    if f.cuenta:
        condiciones.append(Pago.cuenta_id == f.cuenta)
    if f.finalidad == "cuota":
        condiciones.append(Pago.finalidad.in_(FINALIDADES_CUOTA))
    elif f.finalidad:
        condiciones.append(Pago.finalidad == f.finalidad)
    if f.plan:
        plan_id = select(PlanSocio.id).where(PlanSocio.codigo == f.plan).scalar_subquery()
        condiciones.append(Pago.plan_id == plan_id)
    if f.estado:
        condiciones.append(condicion_estado(f.estado))
    if f.con_incidencia is not None:
        abiertas = _con_incidencias(True)
        condiciones.append(abiertas if f.con_incidencia else ~abiertas)
    return condiciones


def _filtrada(consulta: Select, filtros: FiltrosPagos) -> Select:
    """La persona (cuenta y número de socio) y las condiciones del filtro."""
    return (
        consulta.join(Cuenta, Cuenta.id == Pago.cuenta_id)
        .outerjoin(Socio, Socio.cuenta_id == Pago.cuenta_id)
        .where(*_condiciones_pagos(filtros))
    )


FilaPanel = tuple[Pago, Cuenta, int | None]


def listar_panel(
    db: Session, filtros: FiltrosPagos, limite: int = 25, desplazamiento: int = 0
) -> tuple[list[FilaPanel], dict[int, VistaPago], int]:
    """Página del listado, del más reciente al más antiguo, con sus vistas y el total real."""
    filtros.comprobar()
    total = db.scalar(_filtrada(select(func.count()).select_from(Pago), filtros)) or 0
    filas = db.execute(
        _filtrada(select(Pago, Cuenta, Socio.numero), filtros)
        .order_by(Pago.creado_en.desc(), Pago.id.desc())
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    pagina = [(p, c, n) for p, c, n in filas]
    return pagina, vistas(db, [p for p, _, _ in pagina]), total


@dataclass(frozen=True)
class FichaPanel:
    """Todo lo que muestra la ficha de un pago en el panel (FR-042)."""

    pago: Pago
    cuenta: Cuenta
    numero_socio: int | None
    vista: VistaPago
    anualidad: Anualidad | None
    numero_anualidad: int | None
    avisos: list[EventoStripe]
    incidencias: list[IncidenciaPago]
    administradores: dict[int, str]


def nombres_administradores(db: Session, ids: Iterable[int | None]) -> dict[int, str]:
    validos = {i for i in ids if i is not None}
    if not validos:
        return {}
    consulta = select(Administrador.id, Administrador.usuario).where(Administrador.id.in_(validos))
    return {i: u for i, u in db.execute(consulta).all()}


def ficha_panel(db: Session, pago_id: int) -> FichaPanel:
    fila = db.execute(
        select(Pago, Cuenta, Socio.numero)
        .join(Cuenta, Cuenta.id == Pago.cuenta_id)
        .outerjoin(Socio, Socio.cuenta_id == Pago.cuenta_id)
        .where(Pago.id == pago_id)
    ).first()
    if fila is None:
        raise NoEncontrado(PAGO_NO_EXISTE)
    pago, cuenta, numero = fila
    enlazada = db.execute(
        select(Anualidad, Socio.numero)
        .join(Socio, Socio.id == Anualidad.socio_id)
        .where(Anualidad.pago_id == pago.id)
    ).first()
    avisos = list(
        db.scalars(
            select(EventoStripe)
            .where(EventoStripe.pago_id == pago.id)
            .order_by(EventoStripe.recibido_en, EventoStripe.id)
        )
    )
    incidencias = list(
        db.scalars(
            select(IncidenciaPago)
            .where(IncidenciaPago.pago_id == pago.id)
            .order_by(IncidenciaPago.creado_en.desc(), IncidenciaPago.id.desc())
        )
    )
    return FichaPanel(
        pago=pago,
        cuenta=cuenta,
        numero_socio=numero,
        vista=vistas(db, [pago])[pago.id],
        anualidad=enlazada[0] if enlazada else None,
        numero_anualidad=enlazada[1] if enlazada else None,
        avisos=avisos,
        incidencias=incidencias,
        administradores=nombres_administradores(db, (i.resuelta_por for i in incidencias)),
    )


# Exportación (R22): las columnas del listado que sirven para la contabilidad, sin correo,
# cliente de Stripe ni PaymentIntent. El importe esperado y el cobrado van en columnas
# separadas, para ver una discrepancia sin abrir la ficha.
COLUMNAS_CSV = (
    "Creado",
    "Cobrado el",
    "Persona",
    "N.º de socio",
    "Modalidad",
    "Concepto",
    "Renovación",
    "Importe esperado (€)",
    "Importe cobrado (€)",
    "Reembolsado (€)",
    "Estado",
    "Incidencia abierta",
    "Referencia de la operación",
)


def _momento(instante: datetime | None) -> str:
    return instante.astimezone(MADRID).strftime("%d/%m/%Y %H:%M") if instante else ""


def _euros_csv(centimos: int | None) -> str:
    """«20,00»: la coma decimal que espera una hoja de cálculo en español, sin el símbolo."""
    if centimos is None:
        return ""
    return f"{centimos // 100},{centimos % 100:02d}"


def _fila_csv(pago: Pago, cuenta: Cuenta, numero: int | None, vista: VistaPago) -> list[str]:
    nombre_plan = vista.plan.nombre if vista.plan else None
    return [
        membresia.celda_segura(v)
        for v in (
            _momento(pago.creado_en),
            _momento(pago.pagado_en),
            nombre_persona(cuenta),
            f"{numero:04d}" if numero is not None else "",
            nombre_plan or "",
            concepto(nombre_plan, pago.finalidad),
            membresia.RENOVACION_TEXTO.get(pago.renovacion or "", ""),
            _euros_csv(pago.importe_centimos),
            _euros_csv(pago.cobrado_centimos),
            _euros_csv(pago.reembolsado_centimos),
            vista.texto(pago),
            "Sí" if vista.incidencias_abiertas else "No",
            pago.stripe_checkout_id or "",
        )
    ]


def exportar_csv(
    db: Session, filtros: FiltrosPagos, administrador_id: int | None, ahora: datetime | None = None
) -> str:
    """CSV del filtro, sin paginar, y exactamente un `pagos.exportados` (FR-043, R22).

    UTF-8 con BOM, `;` y CRLF, como el de socios. La auditoría guarda los filtros y el número
    de filas; de `q`, solo que la hubo. No hace `commit`.
    """
    filtros.comprobar()
    filas = db.execute(
        _filtrada(select(Pago, Cuenta, Socio.numero), filtros).order_by(
            Pago.creado_en.desc(), Pago.id.desc()
        )
    ).all()
    de_cada = vistas(db, [p for p, _, _ in filas])
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    escritor.writerow(COLUMNAS_CSV)
    for pago, cuenta, numero in filas:
        escritor.writerow(_fila_csv(pago, cuenta, numero, de_cada[pago.id]))
    datos: dict[str, Any] = {k: v for k, v in filtros.parametros().items() if k != "q"}
    if (filtros.q or "").strip():
        datos["busqueda"] = True
    auditoria.registrar(
        db,
        "administrador",
        administrador_id,
        "pagos.exportados",
        "exportacion",
        "pagos",
        datos={"filtros": datos, "filas": len(filas)},
    )
    return "\ufeff" + salida.getvalue()


FilaIncidencia = tuple[IncidenciaPago, Cuenta | None, int | None]


def listar_incidencias(
    db: Session, estado: str | None, tipo: str | None, limite: int = 25, desplazamiento: int = 0
) -> tuple[list[FilaIncidencia], dict[int, str], int]:
    """Primero las abiertas y, dentro, de la más reciente a la más antigua (FR-044).

    La persona es la de la incidencia o, si no la tiene, la del pago.
    """
    condiciones = []
    if estado:
        condiciones.append(IncidenciaPago.estado == estado)
    if tipo:
        condiciones.append(IncidenciaPago.tipo == tipo)
    total = db.scalar(select(func.count()).select_from(IncidenciaPago).where(*condiciones)) or 0
    cuenta_id = func.coalesce(IncidenciaPago.cuenta_id, Pago.cuenta_id)
    filas = db.execute(
        select(IncidenciaPago, Cuenta, Socio.numero)
        .outerjoin(Pago, Pago.id == IncidenciaPago.pago_id)
        .outerjoin(Cuenta, Cuenta.id == cuenta_id)
        .outerjoin(Socio, Socio.cuenta_id == Cuenta.id)
        .where(*condiciones)
        .order_by(
            case((IncidenciaPago.estado == "abierta", 0), else_=1),
            IncidenciaPago.creado_en.desc(),
            IncidenciaPago.id.desc(),
        )
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    pagina = [(i, c, n) for i, c, n in filas]
    nombres = nombres_administradores(db, (i.resuelta_por for i, _, _ in pagina))
    return pagina, nombres, total


def persona_de_incidencia(db: Session, inc: IncidenciaPago) -> tuple[Cuenta | None, int | None]:
    cuenta_id = inc.cuenta_id
    if cuenta_id is None and inc.pago_id is not None:
        cuenta_id = db.scalar(select(Pago.cuenta_id).where(Pago.id == inc.pago_id))
    if cuenta_id is None:
        return None, None
    numero = db.scalar(select(Socio.numero).where(Socio.cuenta_id == cuenta_id))
    return db.get(Cuenta, cuenta_id), numero


def resolver_incidencia(
    db: Session,
    incidencia_id: int,
    nota: str | None,
    version: int,
    administrador_id: int | None,
    ahora: datetime | None = None,
) -> IncidenciaPago:
    """Resuelve una incidencia con una nota (FR-044). No cambia el pago ni concede nada.

    404 si no existe; 400 «nota» fuera de 3 a 500 caracteres tras recortar; 409 si ya está
    resuelta o si `version` no coincide. No hace `commit`.
    """
    inc = db.get(IncidenciaPago, incidencia_id, with_for_update=True, populate_existing=True)
    if inc is None:
        raise NoEncontrado(INCIDENCIA_NO_EXISTE)
    texto = (nota or "").strip()
    if not NOTA_MIN <= len(texto) <= NOTA_MAX:
        raise DatoInvalido(_revisa("nota"))
    if inc.estado != "abierta":
        raise Conflicto(YA_RESUELTA)
    if inc.version != version:
        raise Conflicto()
    inc.estado = "resuelta"
    inc.nota_resolucion = texto
    inc.resuelta_por = administrador_id
    inc.resuelta_en = ahora or membresia.ahora_utc()
    inc.version += 1
    auditoria.registrar(
        db,
        "administrador",
        administrador_id,
        "incidencia.resuelta",
        "incidencia",
        inc.id,
        datos={"tipo": inc.tipo, "pago_id": inc.pago_id},
    )
    db.flush()
    return inc


def resumen_cuotas(
    db: Session, desde: date, hasta: date, estado_pagos: str, ahora: datetime | None = None
) -> dict[str, Any]:
    """Bloque `cuotas` del resumen (FR-046): cada total con el filtro que lo reproduce.

    Las cuotas cobradas y las pendientes salen de las mismas condiciones que el listado de
    pagos; «por administración», del listado de socios; las incidencias, de su listado. Solo
    finalidades de cuota, nunca el saldo liquidado por Stripe.
    """
    if desde > hasta:
        raise DatoInvalido(membresia.FECHAS_AL_REVES)
    cobradas = FiltrosPagos(
        finalidad="cuota", estado="cobrado", pagado_desde=desde, pagado_hasta=hasta
    )
    bruto, reembolsado, total_cobradas = db.execute(
        _filtrada(
            select(
                func.coalesce(func.sum(Pago.cobrado_centimos), 0),
                func.coalesce(func.sum(Pago.reembolsado_centimos), 0),
                func.count(),
            ).select_from(Pago),
            cobradas,
        )
    ).one()
    pendientes = FiltrosPagos(finalidad="cuota", estado="abierto")
    total_pendientes = db.scalar(_filtrada(select(func.count()).select_from(Pago), pendientes))
    abiertas = db.scalar(
        select(func.count()).select_from(IncidenciaPago).where(IncidenciaPago.estado == "abierta")
    )
    por_administracion = membresia.resumen_administracion(db, desde, hasta, ahora)
    return {
        "cobradas": {
            "total": total_cobradas,
            "importe_centimos": int(bruto),
            "filtro": cobradas.parametros(),
            "listado": "pagos",
        },
        "reembolsado_centimos": int(reembolsado),
        "neto_centimos": int(bruto) - int(reembolsado),
        "por_administracion": {**por_administracion, "listado": "socios"},
        "pendientes": {
            "total": total_pendientes or 0,
            "filtro": pendientes.parametros(),
            "listado": "pagos",
        },
        "incidencias_abiertas": {
            "total": abiertas or 0,
            "filtro": {"estado": "abierta"},
            "listado": "incidencias",
        },
        "estado_pagos": estado_pagos,
    }
