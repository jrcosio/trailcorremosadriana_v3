"""Renovación automática de la cuota con suscripciones de Stripe (feature 016).

Reglas del módulo (specs/016-renovacion-automatica/research.md):

- Una suscripción nunca concede nada: solo la factura pagada crea la anualidad, con el periodo que
  factura Stripe (FR-010, R6). El fin de Checkout y los avisos de suscripción solo la vinculan.
- Lo que se aplica es siempre el estado actual del objeto, consultado fuera de la transacción; una
  respuesta más antigua que la última aplicada se descarta (R5).
- Orden de bloqueo: plan → cuenta → suscripción → pago (R8). Nunca hay una transacción abierta
  mientras se espera a Stripe.
- Lo que desactiva la asociación o el sistema queda escrito, con `cancelacion_pendiente`, en la
  misma transacción que el hecho que lo causa, y después se cancela en Stripe (R9).

`pagos` y este módulo se necesitan mutuamente: aquí se importa `pagos` y allí, este módulo dentro
de cada función.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.correo.plantillas import importe_en_euros
from app.models import (
    AceptacionRenovacion,
    Anualidad,
    Cuenta,
    IncidenciaPago,
    Pago,
    PlanSocio,
    Socio,
    Suscripcion,
)
from app.models.pagos import ESTADOS_COBRADOS
from app.pagos.pasarela import (
    FACTURA_ABIERTA,
    FACTURA_DE_ALTA,
    FACTURA_INCOBRABLE,
    FACTURA_PAGADA,
    SESION_CADUCADA,
    SESION_COMPLETADA,
    SUSCRIPCION_ACTIVA,
    SUSCRIPCION_CANCELADA,
    SUSCRIPCION_CON_IMPAGO,
    SUSCRIPCION_INCOMPLETA,
    SUSCRIPCION_SIN_PAGAR,
    ErrorPasarela,
    FacturaPasarela,
    ObjetoInexistente,
    OperacionRechazada,
    Pasarela,
    SesionNoCaducable,
    SesionPago,
    SuscripcionPasarela,
)
from app.services import auditoria, correo, membresia, pagos
from app.services.errores import Conflicto
from app.services.fechas import MADRID, a_iso
from app.services.membresia import EstadoMembresia, con_bloqueo

registro = logging.getLogger(__name__)

RUTA_MEMBRESIA = "/area-penasagra/membresia"
RETORNO = f"{RUTA_MEMBRESIA}?actualizar=1"
SISTEMA: tuple[str, int | None] = ("sistema", None)

# Una sesión de Stripe puede estar abierta 24 horas y no debe terminarse pasado el fin (R4).
MARGEN_MINIMO = timedelta(hours=48)
MARGEN_REANUDAR = timedelta(hours=1)
# Stripe trabaja en segundos y las anualidades, en milisegundos (R7).
TOLERANCIA = timedelta(seconds=2)
# Un año de calendario, bisiesto o no (FR-011).
ANIO = (timedelta(days=365), timedelta(days=366))
# Como mucho una consulta cada cinco segundos por cuenta (FR-026).
REFRESCO = timedelta(seconds=5)

YA_ACTIVA = (
    "Ya tienes activada la renovación automática: el próximo cargo será el {fecha}. Desactívala "
    "antes si prefieres pagar de otra forma."
)
COBRANDO = "Se está cobrando tu renovación automática. Espera a que termine antes de pagar."
CON_IMPAGO = (
    "No se ha podido cobrar tu renovación automática. Cambia la tarjeta o desactívala antes de "
    "pagar de otra forma."
)
SIN_MARGEN = (
    "Tu cuota termina el {fin} y ya no da tiempo a programar la renovación automática. Podrás "
    "activarla cuando termine, o pagar ahora con la renovación manual."
)
DEMASIADO_PRONTO = (
    "Ya tienes pagada la cuota hasta el {fin}. Podrás activar la renovación automática a partir "
    "del {desde}."
)
SIN_TERMINAR = (
    "Tienes una activación sin terminar. Continúala o descártala antes de empezar otra operación."
)
NADA_QUE_DESACTIVAR = "No tienes ninguna renovación automática activa."
NADA_QUE_DESCARTAR = "Ya no hay ninguna activación sin terminar."
NO_REANUDABLE = (
    "Esta renovación ya no se puede volver a activar. Contrátala de nuevo en Mi membresía."
)
HA_CAMBIADO = "Tu renovación ha cambiado mientras tanto. Revisa cómo está ahora."
NO_SE_PUDO_CAMBIAR = "Stripe no responde. No ha cambiado nada: inténtalo de nuevo."
SIN_PORTAL = "No tienes ningún método de pago guardado."
PORTAL_NO_DISPONIBLE = "Ahora no se puede abrir la gestión del método de pago. Inténtalo más tarde."
BAJA_CON_CARGOS = (
    "No hemos podido cancelar los cargos futuros de tu renovación automática, así que no hemos "
    "dado de baja la cuenta. Inténtalo de nuevo en unos minutos."
)
SOCIO_CON_RENOVACION = (
    "El socio tiene activada la renovación automática y se le cobrará la cuota. Tiene que "
    "desactivarla antes en Mi membresía."
)
SOCIO_CON_IMPAGO = (
    "El socio tiene un cobro automático sin resolver. Tiene que desactivar antes la renovación en "
    "Mi membresía."
)
SOCIO_PAGANDO = (
    "La persona tiene un pago automático sin terminar. Espera a que lo pague o lo anule."
)
COBRO_RECUPERADO = "Stripe cobró después la factura. Resuelta por el sistema."
COBRO_NO_REALIZADO = "Stripe no ha podido cobrar la renovación"

# Por qué se desactivó, para la persona y el panel (data-model «Motivos»).
MOTIVOS_TEXTO = {
    "persona": "La desactivaste tú.",
    "suspension": "La asociación suspendió la membresía.",
    "cuenta_suspendida": "La asociación suspendió la cuenta.",
    "cambio_cuota": "La cuota ha cambiado y hay que aceptar el importe nuevo.",
    "reembolso": "Se ha devuelto el importe de la cuota.",
    "revocacion": "La asociación anuló la anualidad.",
    "baja": "La cuenta se dio de baja.",
    "impago": "No se ha podido cobrar la renovación.",
    "sustituida": "Hay otra renovación u otro año ya pagado.",
    "duplicada": "Ya había otra renovación activa.",
    "stripe": "Se canceló desde Stripe.",
}
ESTADOS_TEXTO = {
    "ninguna": "Sin renovación automática",
    "activa": "Activa",
    "desactivada": "Desactivada",
    "cobro_fallido": "Cobro fallido",
    "cobrando": "Cobrando la renovación",
    "sin_terminar": "Sin terminar",
    "terminada": "Terminada",
}
# Con la membresía ya caducada solo se explican las que la persona no decidió ni se esperaba.
MOTIVOS_TRAS_CADUCAR = ("impago", "cambio_cuota", "stripe")


class RenovacionNoCambiada(Exception):
    """Stripe no lo ha confirmado: 503 y no cambia nada (FR-022, FR-037)."""


class PortalNoDisponible(Exception):
    """El portal no se abre: Stripe falla o permite algo que la web no admite (FR-025, R14)."""


def _dia(instante: datetime) -> str:
    return instante.astimezone(MADRID).strftime("%d/%m/%Y")


# ── Lecturas y bloqueos ──────────────────────────────────────────────────────────────────────


def _una(db: Session, cuenta_id: int, situacion: str, bloquear: bool) -> Suscripcion | None:
    consulta = select(Suscripcion).where(
        Suscripcion.cuenta_id == cuenta_id, Suscripcion.situacion == situacion
    )
    return db.scalar(con_bloqueo(consulta) if bloquear else consulta)


def vigente(db: Session, cuenta_id: int, bloquear: bool = False) -> Suscripcion | None:
    """La renovación vigente de la cuenta, también si ya se detendrá al final del periodo."""
    return _una(db, cuenta_id, "vigente", bloquear)


def pendiente(db: Session, cuenta_id: int, bloquear: bool = False) -> Suscripcion | None:
    """La contratación sin terminar de la cuenta: con pago inicial o de activación diferida."""
    return _una(db, cuenta_id, "pendiente", bloquear)


def _bloquear(db: Session, suscripcion_id: int) -> tuple[Suscripcion, Cuenta, PlanSocio]:
    """Plan (compartido) → cuenta → suscripción, releyendo las tres filas (R8).

    El plan va primero porque así lo hace un cambio de cuota: o ve la suscripción ya vigente, o
    aquí se ve la cuota nueva (P29). Nunca se escapa una renovación con el importe anterior.
    """
    from app.services.cuentas import obtener_cuenta  # `cuentas` importa este módulo

    cuenta_id, plan_id = db.execute(
        select(Suscripcion.cuenta_id, Suscripcion.plan_id).where(Suscripcion.id == suscripcion_id)
    ).one()
    plan = db.scalars(
        select(PlanSocio)
        .where(PlanSocio.id == plan_id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    ).one()
    cuenta = obtener_cuenta(db, cuenta_id, bloquear=True)
    s = db.scalars(con_bloqueo(select(Suscripcion).where(Suscripcion.id == suscripcion_id))).one()
    return s, cuenta, plan


def _auditar(
    db: Session,
    accion: str,
    s: Suscripcion,
    actor: tuple[str, int | None] = SISTEMA,
    motivo: str | None = None,
    **datos,
) -> None:
    """Sobre el socio, para que se vea en su ficha; antes de serlo, sobre la cuenta (FR-052)."""
    socio_id = db.scalar(select(Socio.id).where(Socio.cuenta_id == s.cuenta_id))
    entidad = ("cuenta", s.cuenta_id) if socio_id is None else ("socio", socio_id)
    datos = {"suscripcion_id": s.id, **datos}
    auditoria.registrar(db, actor[0], actor[1], accion, *entidad, motivo=motivo, datos=datos)


def _actualizar_preferencia(db: Session, cuenta_id: int) -> None:
    """`socios.renovacion` refleja si habrá más cargos. No sube la versión de la ficha (R13)."""
    activa = exists().where(
        Suscripcion.cuenta_id == cuenta_id,
        Suscripcion.situacion == "vigente",
        Suscripcion.cancelar_al_final.is_(False),
    )
    modo = "automatica" if db.scalar(select(activa)) else "manual"
    db.execute(
        update(Socio)
        .where(Socio.cuenta_id == cuenta_id, Socio.renovacion != modo)
        .values(renovacion=modo)
    )


def fin_de_lo_pagado(
    db: Session, cuenta_id: int, *, sin_suscripcion: int | None = None
) -> datetime | None:
    """El mayor fin de las anualidades no revocadas de la cuenta.

    Con `sin_suscripcion`, sin contar las que concedió esa renovación: lo pagado por otra vía.
    """
    consulta = (
        select(func.max(Anualidad.fin))
        .join(Socio, Socio.id == Anualidad.socio_id)
        .outerjoin(Pago, Pago.id == Anualidad.pago_id)
        .where(Socio.cuenta_id == cuenta_id, Anualidad.revocada_en.is_(None))
    )
    if sin_suscripcion is not None:
        consulta = consulta.where(Pago.suscripcion_id.is_distinct_from(sin_suscripcion))
    return db.scalar(consulta)


# ── Correos (R21, FR-017, FR-022, FR-027, FR-034 y FR-035) ───────────────────────────────────


def _correo(
    db: Session, cuenta: Cuenta, plantilla: str, clave: str, ajustes: Settings | None, **datos
) -> None:
    """Uno por `clave`. A una cuenta suspendida o de baja no se le escribe sobre su cuota."""
    from app.services.cuentas import enlace

    if cuenta.estado != "activa" or not cuenta.correo:
        return
    ajustes = ajustes or get_settings()
    datos = {
        "nombre": cuenta.nombre,
        "membresia": enlace(ajustes, "membresia"),
        "area": enlace(ajustes, ""),
        **datos,
    }
    correo.encolar(db, cuenta.correo, plantilla, datos, cuenta_id=cuenta.id, clave_unica=clave)


def _avisar_activada(
    db: Session, s: Suscripcion, cuenta: Cuenta, plan: PlanSocio, clave: str, ajustes: Settings
) -> None:
    if s.periodo_fin is None:
        return
    _correo(
        db,
        cuenta,
        "renovacion_activada",
        clave,
        ajustes,
        modalidad=plan.nombre,
        importe_centimos=s.importe_centimos,
        proximo_cargo=a_iso(s.periodo_fin),
    )


def _avisar_fin(
    db: Session, s: Suscripcion, cuenta: Cuenta, ajustes: Settings | None, ahora: datetime
) -> None:
    plan = db.get(PlanSocio, s.plan_id)
    fin = fin_de_lo_pagado(db, s.cuenta_id)
    hasta = a_iso(fin) if fin is not None and fin > ahora else None
    clave = f"suscripcion-{s.id}-desactivada-{s.version}"
    if s.motivo_fin == "cambio_cuota" and plan is not None and plan.importe_centimos is not None:
        _correo(
            db,
            cuenta,
            "cuota_cambiada",
            clave,
            ajustes,
            modalidad=plan.nombre,
            importe_anterior_centimos=s.importe_centimos,
            importe_centimos=plan.importe_centimos,
            hasta=hasta,
        )
        return
    _correo(db, cuenta, "renovacion_cancelada", clave, ajustes, motivo=s.motivo_fin, hasta=hasta)


# ── Contratar (US1 y US6; R3, R4) ────────────────────────────────────────────────────────────


def impedimento(s: Suscripcion | None, ahora: datetime) -> str | None:
    """Por qué no se puede pagar de otra forma con esta renovación, si la hay (FR-030)."""
    if s is None:
        return None
    if s.estado_stripe in SUSCRIPCION_CON_IMPAGO:
        return CON_IMPAGO
    if s.cancelar_al_final:
        return None
    if s.periodo_fin is None or s.periodo_fin <= ahora:
        return COBRANDO
    return YA_ACTIVA.format(fecha=_dia(s.periodo_fin))


def fuera_de_margen(primer_cargo_en: datetime | None, ahora: datetime) -> str | None:
    """Por qué no se puede programar el primer cargo en esa fecha (FR-008, R4)."""
    if primer_cargo_en is None:
        return None
    fin = _dia(primer_cargo_en)
    if primer_cargo_en - ahora < MARGEN_MINIMO:
        return SIN_MARGEN.format(fin=fin)
    if primer_cargo_en > membresia.sumar_meses(ahora, 12):
        # Al día siguiente, para no prometer una hora que aún no ha llegado.
        desde = membresia.sumar_meses(primer_cargo_en, -12) + timedelta(days=1)
        return DEMASIADO_PRONTO.format(fin=fin, desde=_dia(desde))
    return None


def exigir_sin_automatica(db: Session, cuenta_id: int) -> None:
    """Antes de registrar una anualidad manual o de cortesía, con la cuenta bloqueada (FR-030)."""
    s = vigente(db, cuenta_id)
    if s is not None and s.estado_stripe in SUSCRIPCION_CON_IMPAGO:
        raise Conflicto(SOCIO_CON_IMPAGO)
    if s is not None and not s.cancelar_al_final:
        raise Conflicto(SOCIO_CON_RENOVACION)
    if membresia.pago_de_cuota_abierto(db, cuenta_id, renovacion="automatica") is not None:
        raise Conflicto(SOCIO_PAGANDO)


def crear(
    db: Session,
    cuenta: Cuenta,
    plan: PlanSocio,
    primer_cargo_en: datetime | None,
    ajustes: Settings,
) -> Suscripcion:
    """La renovación sin terminar, con lo que se va a aceptar. No hace `commit`."""
    s = Suscripcion(
        cuenta_id=cuenta.id,
        plan_id=plan.id,
        importe_centimos=plan.importe_centimos,
        moneda="EUR",
        stripe_price_id=plan.stripe_price_recurrente,
        modo_real=ajustes.stripe_modo_real,
        clave_idempotencia=f"suscripcion-{uuid.uuid4().hex}",
        primer_cargo_en=primer_cargo_en,
    )
    db.add(s)
    db.flush()
    return s


def aceptar(
    db: Session, s: Suscripcion, cuenta: Cuenta, ahora: datetime, origen: str = "web"
) -> AceptacionRenovacion:
    """Guarda el consentimiento, siempre en una fila nueva (FR-004, R2)."""
    aceptacion = AceptacionRenovacion(
        cuenta_id=cuenta.id,
        suscripcion_id=s.id,
        plan_id=s.plan_id,
        importe_centimos=s.importe_centimos,
        moneda=s.moneda,
        periodicidad="anual",
        condiciones_version=cuenta.condiciones_version or "pendiente",
        origen=origen,
        aceptada_en=ahora,
    )
    db.add(aceptacion)
    db.flush()
    _auditar(
        db,
        "renovacion.aceptada",
        s,
        ("cuenta", cuenta.id),
        importe_centimos=s.importe_centimos,
        periodicidad="anual",
        origen=origen,
    )
    return aceptacion


def reutilizable(
    s: Suscripcion, plan: PlanSocio, primer_cargo_en: datetime | None, ahora: datetime
) -> bool:
    """La misma contratación que Stripe no llegó a abrir: misma clave de idempotencia (FR-032)."""
    return (
        s.situacion == "pendiente"
        and s.stripe_checkout_id is None
        and s.plan_id == plan.id
        and s.stripe_price_id == plan.stripe_price_recurrente
        and s.importe_centimos == plan.importe_centimos
        and s.primer_cargo_en == primer_cargo_en
        and ahora - s.creado_en < pagos.REUTILIZABLE
    )


def descartar_sin_terminar(db: Session, s: Suscripcion | None, causa: str) -> None:
    """Una contratación anulada, caducada o rechazada no deja ninguna renovación (FR-007)."""
    if s is None or s.situacion != "pendiente":
        return
    s.situacion = "descartada"
    s.version += 1
    _auditar(db, "renovacion.descartada", s, causa=causa)
    db.flush()


def abrir_sesion(
    pasarela: Pasarela,
    s: Suscripcion,
    pago_id: int | None,
    cliente: str,
    metadatos: dict[str, str],
    resultado: str,
    ajustes: Settings,
) -> SesionPago:
    """La página de Stripe de una suscripción; con lo ya pagado por delante, sin cobrar hoy (R4)."""
    if s.primer_cargo_en is None:
        return pasarela.crear_sesion_suscripcion(
            precio=s.stripe_price_id,
            cliente=cliente,
            referencia=str(pago_id),
            metadatos=metadatos,
            url_exito=resultado,
            url_cancelacion=f"{resultado}&cancelado=1",
            clave_idempotencia=s.clave_idempotencia,
        )
    aviso = (
        f"Hoy no se cobra nada: ya tienes pagada la cuota hasta el {_dia(s.primer_cargo_en)}. Ese "
        f"día se hará el primer cargo de {importe_en_euros(s.importe_centimos)}, que se repetirá "
        "cada año hasta que lo desactives."
    )
    return pasarela.crear_sesion_suscripcion(
        precio=s.stripe_price_id,
        cliente=cliente,
        referencia=f"s-{s.id}",
        metadatos=metadatos,
        url_exito=f"{ajustes.origen_publico}{RETORNO}",
        url_cancelacion=f"{ajustes.origen_publico}{RUTA_MEMBRESIA}",
        clave_idempotencia=s.clave_idempotencia,
        primer_cargo_en=s.primer_cargo_en,
        aviso=aviso,
    )


def por_cerrar(db: Session, cuenta_id: int) -> bool:
    """Hay algo en Stripe que cerrar antes de empezar otra operación (FR-032, R9)."""
    return bool(
        db.scalar(
            select(
                exists().where(
                    Suscripcion.cuenta_id == cuenta_id,
                    or_(
                        Suscripcion.cancelacion_pendiente,
                        (Suscripcion.situacion == "pendiente")
                        & Suscripcion.primer_cargo_en.is_not(None)
                        & Suscripcion.stripe_checkout_id.is_not(None),
                    ),
                )
            )
        )
    )


def cerrar_previas(
    db: Session, cuenta_id: int, pasarela: Pasarela, ajustes: Settings, ahora: datetime
) -> None:
    """Completa las cancelaciones pendientes y cierra la activación sin terminar. Hace `commit`.

    Lanza `ErrorPasarela` si Stripe no lo confirma: no se empieza otra con cargos sin parar.
    """
    completar_de_cuenta(db, cuenta_id, pasarela)
    s = pendiente(db, cuenta_id)
    if s is not None and s.primer_cargo_en is not None and s.stripe_checkout_id is not None:
        _cerrar_activacion(db, s.id, s.stripe_checkout_id, pasarela, ajustes, ahora, "sustituida")


def _cerrar_activacion(
    db: Session,
    suscripcion_id: int,
    sesion_id: str,
    pasarela: Pasarela,
    ajustes: Settings,
    ahora: datetime,
    causa: str,
) -> None:
    """Cierra en Stripe una activación diferida. Si ya se había completado, la aplica."""
    db.commit()
    try:
        pasarela.caducar_sesion(sesion_id)
    except SesionNoCaducable:
        sesion = pasarela.obtener_sesion(sesion_id)
        if sesion.estado == SESION_COMPLETADA:
            aplicar_sesion(db, sesion, pasarela, ajustes, ahora)
            db.commit()
            return
    s, _, _ = _bloquear(db, suscripcion_id)
    if s.stripe_checkout_id == sesion_id:
        descartar_sin_terminar(db, s, causa)
    db.commit()


def descartar(
    db: Session,
    cuenta_id: int,
    pasarela: Pasarela | None,
    ajustes: Settings,
    ahora: datetime | None = None,
) -> None:
    """La persona descarta la activación sin terminar (FR-019). Hace `commit`."""
    ahora = ahora or membresia.ahora_utc()
    s = pendiente(db, cuenta_id)
    if s is None or s.primer_cargo_en is None:
        raise Conflicto(NADA_QUE_DESCARTAR)
    if s.stripe_checkout_id is None:
        s, _, _ = _bloquear(db, s.id)
        descartar_sin_terminar(db, s, "persona")
        db.commit()
        return
    if pasarela is None:
        raise RenovacionNoCambiada
    suscripcion_id = s.id
    try:
        _cerrar_activacion(
            db, suscripcion_id, s.stripe_checkout_id, pasarela, ajustes, ahora, "persona"
        )
    except ErrorPasarela as exc:
        db.rollback()
        registro.warning("Stripe no cerró la activación %s: %s", suscripcion_id, _resumir(exc))
        raise RenovacionNoCambiada from None
    if db.scalar(select(Suscripcion.situacion).where(Suscripcion.id == suscripcion_id)) != (
        "descartada"
    ):
        raise Conflicto(HA_CAMBIADO)  # se había completado en otra pestaña


def _resumir(exc: BaseException) -> str:
    return pagos.resumir_error(exc)


# ── Estado de la suscripción (US2; R5, R9, R12) ──────────────────────────────────────────────


def _localizar(db: Session, estado: SuscripcionPasarela) -> int | None:
    """La renovación local: por su identificador o, si aún no está vinculada, por los metadatos."""
    local = db.scalar(select(Suscripcion.id).where(Suscripcion.stripe_subscription_id == estado.id))
    if local is not None:
        return local
    suscripcion_id = pagos.entero(estado.metadatos.get("suscripcion_id"))
    cuenta_id = pagos.entero(estado.metadatos.get("cuenta_id"))
    if suscripcion_id is None or cuenta_id is None or estado.cliente is None:
        return None
    return db.scalar(
        select(Suscripcion.id)
        .join(Cuenta, Cuenta.id == Suscripcion.cuenta_id)
        .where(
            Suscripcion.id == suscripcion_id,
            Suscripcion.cuenta_id == cuenta_id,
            Suscripcion.modo_real == estado.modo_real,
            Suscripcion.stripe_subscription_id.is_(None),
            Cuenta.stripe_customer_id == estado.cliente,
        )
    )


def _desconocida(db: Session, estado: SuscripcionPasarela, evento_id: int | None) -> None:
    """De un cliente nuestro, pero no contratada en la web: una sola incidencia (Edge Cases)."""
    if estado.cancelada or estado.estado in SUSCRIPCION_INCOMPLETA or estado.cliente is None:
        return
    cuenta = db.scalar(
        con_bloqueo(select(Cuenta).where(Cuenta.stripe_customer_id == estado.cliente))
    )
    if cuenta is None:
        return
    ya = exists().where(
        IncidenciaPago.tipo == "suscripcion",
        IncidenciaPago.datos["suscripcion"].astext == estado.id,
    )
    if db.scalar(select(ya)):
        return
    pagos.abrir_incidencia(
        db,
        tipo="suscripcion",
        detalle="Stripe tiene una suscripción de esta cuenta que no se contrató en la web. No se "
        "le concede nada: cancélala en Stripe si no corresponde.",
        cuenta_id=cuenta.id,
        evento_id=evento_id,
        datos={"suscripcion": estado.id, "estado": estado.estado},
    )


def _motivo_de_fin(
    db: Session, s: Suscripcion, cuenta: Cuenta, plan: PlanSocio, *, con_cuota: bool
) -> str | None:
    """Por qué una renovación activa tiene que terminar, o `None` si puede seguir.

    Se comprueba cada vez que se vincula o se actualiza: así una operación que estaba abierta al
    suspender, al cambiar la cuota o al pagar de otra forma sigue la misma regla (FR-034, FR-035).
    """
    if cuenta.estado == "baja":
        return "baja"
    if cuenta.estado != "activa":
        return "cuenta_suspendida"
    if db.scalar(
        select(exists().where(Socio.cuenta_id == cuenta.id, Socio.suspendido_en.is_not(None)))
    ):
        return "suspension"
    otro_anio = fin_de_lo_pagado(db, cuenta.id, sin_suscripcion=s.id)
    if (
        otro_anio is not None
        and s.periodo_fin is not None
        and otro_anio > s.periodo_fin + TOLERANCIA
    ):
        return "sustituida"
    if con_cuota and plan.importe_centimos not in (None, s.importe_centimos):
        return "cambio_cuota"
    return None


def _terminar(
    db: Session,
    s: Suscripcion,
    cuenta: Cuenta,
    motivo: str,
    ajustes: Settings | None,
    ahora: datetime,
    *,
    por_cancelar: bool,
    avisar: bool,
    actor: tuple[str, int | None] = SISTEMA,
) -> None:
    """No habrá más cargos. `por_cancelar`: falta confirmarlo en Stripe (R9). Sin `commit`."""
    if s.motivo_fin != motivo or s.desactivada_en is None:
        s.desactivada_en = ahora
    s.situacion, s.motivo_fin = "terminada", motivo
    s.cancelacion_pendiente = por_cancelar
    s.proximo_intento_en = None
    s.version += 1
    db.flush()
    _actualizar_preferencia(db, s.cuenta_id)
    _auditar(db, "renovacion.desactivada", s, actor, motivo=MOTIVOS_TEXTO[motivo], causa=motivo)
    if avisar:
        _avisar_fin(db, s, cuenta, ajustes, ahora)
    db.flush()


def _vincular(
    db: Session,
    s: Suscripcion,
    estado: SuscripcionPasarela,
    cuenta: Cuenta,
    ajustes: Settings,
    ahora: datetime,
    evento_id: int | None,
) -> None:
    """Stripe confirma que la contratación se terminó: pasa a vigente, si no hay otra (FR-006)."""
    otra = vigente(db, cuenta.id, bloquear=True)
    s.stripe_subscription_id = estado.id
    if otra is not None and not otra.cancelar_al_final:
        _terminar(db, s, cuenta, "duplicada", ajustes, ahora, por_cancelar=True, avisar=False)
        pagos.abrir_incidencia(
            db,
            tipo="suscripcion",
            detalle="La cuenta ha acabado con dos renovaciones automáticas. Se ha cancelado la "
            "última; revisa si se cobró algo por ella.",
            cuenta_id=cuenta.id,
            evento_id=evento_id,
            datos={"suscripcion": estado.id, "vigente": otra.stripe_subscription_id},
        )
        return
    if otra is not None:
        # La anterior ya no iba a renovarse: la nueva la sustituye.
        _terminar(db, otra, cuenta, "sustituida", ajustes, ahora, por_cancelar=True, avisar=False)
    s.situacion = "vigente"
    s.version += 1
    db.flush()
    _actualizar_preferencia(db, cuenta.id)
    _auditar(
        db,
        "renovacion.activada",
        s,
        importe_centimos=s.importe_centimos,
        primer_cargo_en=a_iso(s.primer_cargo_en) if s.primer_cargo_en else None,
    )


def _aceptada_en_la_web(db: Session, s: Suscripcion) -> bool:
    """Hay una aceptación posterior a la desactivación: la reanudó desde Mi membresía."""
    return bool(
        db.scalar(
            select(
                exists().where(
                    AceptacionRenovacion.suscripcion_id == s.id,
                    AceptacionRenovacion.aceptada_en >= s.desactivada_en,
                )
            )
        )
    )


def _reanudar(
    db: Session,
    s: Suscripcion,
    cuenta: Cuenta,
    plan: PlanSocio,
    ajustes: Settings,
    ahora: datetime,
) -> None:
    """Stripe dice que ya no se detendrá: se acepta si cumple lo de FR-024; si no, se para (R12)."""
    if no_reanudable(db, s, cuenta, plan):
        motivo = _motivo_de_fin(db, s, cuenta, plan, con_cuota=True) or "sustituida"
        _terminar(db, s, cuenta, motivo, ajustes, ahora, por_cancelar=True, avisar=True)
        return
    if not _aceptada_en_la_web(db, s):
        aceptar(db, s, cuenta, ahora, origen="portal")
    s.cancelar_al_final = False
    s.motivo_fin = s.desactivada_en = None
    s.version += 1
    db.flush()
    _actualizar_preferencia(db, s.cuenta_id)
    _auditar(db, "renovacion.reanudada", s, ("cuenta", cuenta.id))
    _avisar_activada(db, s, cuenta, plan, f"suscripcion-{s.id}-activada-{s.version}", ajustes)


def _desactivar_al_final(
    db: Session, s: Suscripcion, cuenta: Cuenta, ajustes: Settings, ahora: datetime
) -> None:
    """La persona la detuvo, en la web o en el portal: se conserva hasta el fin (FR-022)."""
    s.cancelar_al_final = True
    s.motivo_fin, s.desactivada_en = "persona", ahora
    s.version += 1
    db.flush()
    _actualizar_preferencia(db, s.cuenta_id)
    _auditar(db, "renovacion.desactivada", s, ("cuenta", cuenta.id), causa="persona")
    _avisar_fin(db, s, cuenta, ajustes, ahora)


def _ya_cobrada(db: Session, s: Suscripcion) -> bool:
    return bool(
        db.scalar(
            select(exists().where(Pago.suscripcion_id == s.id, Pago.estado.in_(ESTADOS_COBRADOS)))
        )
    )


def sincronizar_suscripcion(
    db: Session,
    estado: SuscripcionPasarela,
    ajustes: Settings,
    ahora: datetime | None = None,
    evento_id: int | None = None,
) -> Suscripcion | None:
    """Aplica el estado actual de Stripe a la renovación local. Nunca concede nada (FR-010).

    No hace `commit`. Devuelve la renovación, o `None` si no es de las contratadas en la web.
    """
    ahora = ahora or membresia.ahora_utc()
    local_id = _localizar(db, estado)
    if local_id is None:
        _desconocida(db, estado, evento_id)
        return None
    s, cuenta, plan = _bloquear(db, local_id)
    if s.sincronizada_en is not None and estado.consultada_en < s.sincronizada_en:
        return s  # ya se aplicó un estado más reciente (R5)
    if estado.estado in SUSCRIPCION_INCOMPLETA:
        return s  # Checkout aún no la ha cobrado: no hay ningún acuerdo que aplicar
    s.sincronizada_en = estado.consultada_en
    con_impago = s.estado_stripe in SUSCRIPCION_CON_IMPAGO
    s.estado_stripe = estado.estado
    s.periodo_fin = estado.periodo_fin or s.periodo_fin
    if estado.estado not in SUSCRIPCION_CON_IMPAGO:
        s.proximo_intento_en = None
    nueva = s.situacion in ("pendiente", "descartada")
    if nueva:
        _vincular(db, s, estado, cuenta, ajustes, ahora, evento_id)

    if s.situacion == "terminada":
        if not estado.cancelada:
            s.cancelacion_pendiente = True  # aquí terminó: en Stripe no puede seguir
        db.flush()
        return s
    if estado.cancelada:
        ya_detenida = s.cancelar_al_final
        impago = estado.motivo_cancelacion == "payment_failed"
        # Puede quedar una factura abierta que ya nadie tiene que pagar (FR-033).
        con_factura = (
            con_impago or impago or (not ya_detenida and _sin_anualidad(db, cuenta.id, ahora))
        )
        motivo = (s.motivo_fin or "persona") if ya_detenida else ("impago" if impago else "stripe")
        _terminar(
            db,
            s,
            cuenta,
            motivo,
            ajustes,
            ahora,
            por_cancelar=con_factura,
            avisar=not ya_detenida,
        )
    elif estado.estado == SUSCRIPCION_SIN_PAGAR:
        # Stripe se ha rendido, pero la deja viva: aquí termina y se cancela (FR-029).
        _terminar(
            db,
            s,
            cuenta,
            "impago",
            ajustes,
            ahora,
            por_cancelar=True,
            avisar=not s.cancelar_al_final,
        )
    elif estado.cancelar_al_final and not s.cancelar_al_final:
        _desactivar_al_final(db, s, cuenta, ajustes, ahora)
    elif s.cancelar_al_final and not estado.cancelar_al_final:
        _reanudar(db, s, cuenta, plan, ajustes, ahora)
    if s.situacion == "vigente" and not s.cancelar_al_final:
        # Con el primer cobro sin aplicar, la cuota se mira después de conceder lo pagado.
        con_cuota = s.primer_cargo_en is not None or _ya_cobrada(db, s)
        motivo_fin = _motivo_de_fin(db, s, cuenta, plan, con_cuota=con_cuota)
        if motivo_fin is not None:
            _terminar(db, s, cuenta, motivo_fin, ajustes, ahora, por_cancelar=True, avisar=True)
        elif nueva and s.primer_cargo_en is not None:
            _avisar_activada(db, s, cuenta, plan, f"suscripcion-{s.id}-activada", ajustes)
    db.flush()
    return s


# ── La factura (US2 y US5; R6, R15) ──────────────────────────────────────────────────────────


def _discrepancias(
    s: Suscripcion, cuenta: Cuenta, factura: FacturaPasarela
) -> list[tuple[str, object, object]]:
    """Las comprobaciones de FR-011, con lo esperado y lo recibido."""
    fallos: list[tuple[str, object, object]] = []
    if factura.cliente != cuenta.stripe_customer_id:
        fallos.append(
            (
                "titular",
                {"cuenta_id": cuenta.id, "cliente": cuenta.stripe_customer_id},
                {"cliente": factura.cliente},
            )
        )
    if (factura.cobrado_centimos, factura.total_centimos) != (s.importe_centimos,) * 2:
        fallos.append(("importe", s.importe_centimos, factura.cobrado_centimos))
    if (factura.moneda or "").lower() != pagos.MONEDA:
        fallos.append(("moneda", pagos.MONEDA, factura.moneda))
    if any(linea.precio != s.stripe_price_id for linea in factura.lineas):
        fallos.append(("plan", s.stripe_price_id, [linea.precio for linea in factura.lineas]))
    if not _una_cuota_anual(factura):
        recibido = {
            "lineas": len(factura.lineas),
            "cantidad": [linea.cantidad for linea in factura.lineas],
            "prorrateo": any(linea.prorrateo for linea in factura.lineas),
            "dias": [(linea.fin - linea.inicio).days for linea in factura.lineas],
        }
        fallos.append(("factura", "una cuota anual sin prorrateo", recibido))
    return fallos


def _una_cuota_anual(factura: FacturaPasarela) -> bool:
    if len(factura.lineas) != 1:
        return False
    [linea] = factura.lineas
    anual = ANIO[0] <= linea.fin - linea.inicio <= ANIO[1]
    return anual and linea.cantidad == 1 and not linea.prorrateo


def _pago_de_factura(db: Session, s: Suscripcion, factura: FacturaPasarela) -> Pago | None:
    """Con la cuenta bloqueada: el pago de esa factura o, si es la del alta, el que lo inició."""
    pago = db.scalar(con_bloqueo(select(Pago).where(Pago.stripe_invoice_id == factura.id)))
    if pago is None and factura.motivo == FACTURA_DE_ALTA:
        pago = db.scalar(
            con_bloqueo(
                select(Pago)
                .where(Pago.suscripcion_id == s.id, Pago.stripe_invoice_id.is_(None))
                .order_by(Pago.id)
                .limit(1)
            )
        )
    return pago


def _pago_de_renovacion(db: Session, s: Suscripcion, factura: FacturaPasarela, **campos) -> Pago:
    """Un cargo que no empezó la persona. Una factura, un pago: lo garantiza la base (FR-013)."""
    e = membresia.estado(db, s.cuenta_id)
    pago = Pago(
        cuenta_id=s.cuenta_id,
        socio_id=e.socio_id,
        plan_id=s.plan_id,
        suscripcion_id=s.id,
        finalidad=pagos.finalidad_de(e),
        renovacion="automatica",
        importe_centimos=s.importe_centimos,
        moneda=s.moneda,
        modo_real=s.modo_real,
        stripe_price_id=s.stripe_price_id,
        stripe_invoice_id=factura.id,
        clave_idempotencia=f"factura-{factura.id}",
        **campos,
    )
    db.add(pago)
    db.flush()
    return pago


def aplicar_factura(
    db: Session,
    factura: FacturaPasarela,
    ajustes: Settings,
    ahora: datetime | None = None,
    evento_id: int | None = None,
) -> int | None:
    """Un pago y una anualidad por factura pagada, con el periodo facturado (FR-010–FR-015).

    Antes hay que sincronizar su suscripción, que es lo que la vincula. No hace `commit`. Devuelve
    el pago, o `None` si la factura no es de una renovación de la web o no cobra nada.
    """
    ahora = ahora or membresia.ahora_utc()
    local_id = db.scalar(
        select(Suscripcion.id).where(
            Suscripcion.stripe_subscription_id == factura.suscripcion,
            Suscripcion.modo_real == factura.modo_real,
        )
    )
    if factura.suscripcion is None or local_id is None:
        return None
    s, cuenta, plan = _bloquear(db, local_id)
    pago = _pago_de_factura(db, s, factura)
    if pago is not None and pago.estado in ESTADOS_COBRADOS:
        return pago.id
    if factura.estado != FACTURA_PAGADA:
        return _anotar_impago(db, s, cuenta, plan, pago, factura, ajustes, evento_id)
    if factura.cobrado_centimos <= 0:
        return pago.id if pago is not None else None  # no es una cuota (FR-015)

    fallos = _discrepancias(s, cuenta, factura)
    cobro = {
        "estado": "pagado",
        "cobrado_centimos": factura.cobrado_centimos,
        "pagado_en": ahora,
        "stripe_payment_intent_id": factura.payment_intent,
    }
    estado_previo = None
    if pago is None:
        pago = _pago_de_renovacion(db, s, factura, **cobro)
    else:
        # Un cobro que falló y después se consigue no es un pago cerrado: es el mismo cargo.
        recuperado = pago.estado == "fallido" and pago.stripe_invoice_id == factura.id
        estado_previo = None if recuperado else pago.estado
        for campo, valor in {
            **cobro,
            "stripe_invoice_id": factura.id,
            "motivo_fallo": None,
        }.items():
            setattr(pago, campo, valor)
        db.flush()
    pagos.cerrar_incidencia(db, pago.id, "cobro_fallido", COBRO_RECUPERADO, ahora)

    alta = membresia.socio_de_cuenta(db, s.cuenta_id) is None
    periodo = (factura.lineas[0].inicio, factura.lineas[0].fin) if not fallos else None
    anualidad = pagos.concluir_cobro(
        db,
        pago,
        fallos,
        estado_previo,
        ajustes,
        ahora,
        evento_id,
        operacion={"factura": factura.id},
        periodo=periodo,
    )
    motivo = None
    if anualidad is not None:
        _actualizar_preferencia(db, s.cuenta_id)
        if s.situacion == "vigente" and not s.cancelar_al_final:
            motivo = _motivo_de_fin(db, s, cuenta, plan, con_cuota=True)
        proximo = None
        if s.situacion == "vigente" and not s.cancelar_al_final and motivo is None:
            proximo = (anualidad.fin, s.importe_centimos)
        pagos.encolar_confirmacion(db, ajustes, pago, anualidad, alta, proximo)
    if motivo is not None:
        _terminar(db, s, cuenta, motivo, ajustes, ahora, por_cancelar=True, avisar=True)
    db.flush()
    return pago.id


def _anotar_impago(
    db: Session,
    s: Suscripcion,
    cuenta: Cuenta,
    plan: PlanSocio,
    pago: Pago | None,
    factura: FacturaPasarela,
    ajustes: Settings,
    evento_id: int | None,
) -> int | None:
    """Un cobro de renovación que no se ha conseguido: una vez por factura (FR-027, R15).

    La primera factura no cuenta: la tarjeta rechazada al contratar la resuelve Checkout. Tampoco
    la de una renovación ya terminada, que se anula.
    """
    fallida = (
        factura.estado in (FACTURA_ABIERTA, FACTURA_INCOBRABLE)
        and factura.intentos > 0
        and factura.motivo != FACTURA_DE_ALTA
        and s.situacion == "vigente"
    )
    if not fallida:
        return pago.id if pago is not None else None
    s.proximo_intento_en = factura.proximo_intento_en
    if pago is not None:
        return pago.id
    pago = _pago_de_renovacion(db, s, factura, estado="fallido", motivo_fallo=COBRO_NO_REALIZADO)
    pagos.abrir_incidencia(
        db,
        tipo="cobro_fallido",
        detalle=pagos.DETALLES_INCIDENCIA["cobro_fallido"],
        pago_id=pago.id,
        cuenta_id=s.cuenta_id,
        evento_id=evento_id,
        datos={"esperado": s.importe_centimos, "factura": factura.id},
    )
    _auditar(db, "pago.cobro_fallido", s, pago_id=pago.id)
    proximo = factura.proximo_intento_en
    _correo(
        db,
        cuenta,
        "cobro_fallido",
        f"factura-{factura.id}-fallida",
        ajustes,
        modalidad=plan.nombre,
        importe_centimos=s.importe_centimos,
        proximo_intento=a_iso(proximo) if proximo else None,
    )
    db.flush()
    return pago.id


def aplicar_sesion(
    db: Session, sesion: SesionPago, pasarela: Pasarela, ajustes: Settings, ahora: datetime
) -> None:
    """Una sesión de suscripción completada, consultada por el servidor (FR-013).

    Pide la factura antes que la suscripción: así, si está pagada, la suscripción ya consta activa.
    No hace `commit`; lanza `ErrorPasarela` si Stripe falla.
    """
    if sesion.suscripcion is None:
        return
    db.commit()  # ninguna transacción abierta mientras se espera a Stripe
    factura = pasarela.obtener_factura(sesion.factura) if sesion.factura else None
    estado = pasarela.obtener_suscripcion(sesion.suscripcion)
    sincronizar_suscripcion(db, estado, ajustes, ahora)
    if factura is not None:
        aplicar_factura(db, factura, ajustes, ahora)


def descartar_caducada(db: Session, sesion: SesionPago) -> bool:
    """La sesión de una activación diferida ha caducado: no queda nada pendiente. Sin `commit`."""
    suscripcion_id = db.scalar(
        select(Suscripcion.id).where(
            Suscripcion.stripe_checkout_id == sesion.id, Suscripcion.primer_cargo_en.is_not(None)
        )
    )
    if suscripcion_id is None:
        return False
    s, _, _ = _bloquear(db, suscripcion_id)
    descartar_sin_terminar(db, s, "caducada")
    return True


# ── Cancelar en Stripe lo que aquí ya terminó (R9, FR-033, FR-038) ───────────────────────────


def _cancelaciones(db: Session, cuenta_id: int | None = None, limite: int | None = None):
    consulta = (
        select(Suscripcion.id).where(Suscripcion.cancelacion_pendiente).order_by(Suscripcion.id)
    )
    if cuenta_id is not None:
        consulta = consulta.where(Suscripcion.cuenta_id == cuenta_id)
    return list(db.scalars(consulta.limit(limite) if limite else consulta))


def _parar(pasarela: Pasarela, stripe_id: str) -> None:
    """Primero la suscripción y después sus facturas abiertas, que Stripe no anula sola (R9)."""
    try:
        pasarela.cancelar_suscripcion(stripe_id)
    except ObjetoInexistente:
        return
    for factura in pasarela.listar_facturas(stripe_id, estado=FACTURA_ABIERTA):
        pasarela.anular_factura(factura.id)


def _cancelar_en_stripe(db: Session, pasarela: Pasarela, suscripcion_id: int) -> None:
    """Completa una cancelación pendiente. Hace `commit`; `ErrorPasarela` si Stripe falla."""
    s = db.get(Suscripcion, suscripcion_id, populate_existing=True)
    if s is None or not s.cancelacion_pendiente:
        return
    stripe_id = s.stripe_subscription_id
    db.commit()
    try:
        if stripe_id is not None:
            _parar(pasarela, stripe_id)
    except ErrorPasarela as exc:
        db.rollback()
        db.execute(
            update(Suscripcion)
            .where(Suscripcion.id == suscripcion_id)
            .values(ultimo_error=_resumir(exc))
        )
        db.commit()
        raise
    s, _, _ = _bloquear(db, suscripcion_id)
    if s.cancelacion_pendiente:
        s.cancelacion_pendiente = False
        s.ultimo_error = None
        s.estado_stripe = SUSCRIPCION_CANCELADA
        _auditar(db, "renovacion.cancelada_en_stripe", s)
    db.commit()


def completar_de_cuenta(db: Session, cuenta_id: int, pasarela: Pasarela) -> None:
    """Las cancelaciones pendientes de una cuenta. Hace `commit`; `ErrorPasarela` si falla."""
    for suscripcion_id in _cancelaciones(db, cuenta_id):
        _cancelar_en_stripe(db, pasarela, suscripcion_id)


def _completar_si_puede(db: Session, cuenta_id: int, pasarela: Pasarela) -> None:
    """Lo mismo sin fallar: si Stripe no responde, queda para la conciliación (FR-038)."""
    try:
        completar_de_cuenta(db, cuenta_id, pasarela)
    except ErrorPasarela as exc:
        registro.warning("Queda una cancelación pendiente en Stripe: %s", _resumir(exc))


def completar_en_segundo_plano(
    fabrica: Callable[[], Session],
    pasarela: Pasarela | None,
    cuenta_id: int | None = None,
    limite: int | None = None,
) -> None:
    """Tras el `commit` de una ruta: ningún fallo cambia lo que ya se ha respondido (FR-038)."""
    try:
        completar_cancelaciones(fabrica, pasarela, cuenta_id, limite)
    except Exception:
        registro.exception("No se han podido completar las cancelaciones pendientes")


def completar_cancelaciones(
    fabrica: Callable[[], Session],
    pasarela: Pasarela | None,
    cuenta_id: int | None = None,
    limite: int | None = None,
) -> tuple[int, int]:
    """Intenta las cancelaciones pendientes; un fallo no impide las demás. Completadas y errores."""
    hechas = errores = 0
    with fabrica() as db:
        pendientes = _cancelaciones(db, cuenta_id, limite)
    if pasarela is None:
        return 0, len(pendientes)
    for suscripcion_id in pendientes:
        with fabrica() as db:
            try:
                _cancelar_en_stripe(db, pasarela, suscripcion_id)
                hechas += 1
            except Exception as exc:  # tampoco uno inesperado (FR-050)
                db.rollback()
                errores += 1
                registro.warning(
                    "La renovación %s sigue pendiente de cancelar en Stripe: %s",
                    suscripcion_id,
                    _resumir(exc),
                )
    return hechas, errores


# ── La persona desactiva o vuelve a activar (US3; R9, R12, R13) ──────────────────────────────


def _sin_anualidad(db: Session, cuenta_id: int, ahora: datetime) -> bool:
    """Ninguna anualidad cubre este instante: si está vigente, se está cobrando el año nuevo."""
    return not db.scalar(
        select(
            exists()
            .where(Socio.cuenta_id == cuenta_id, Anualidad.socio_id == Socio.id)
            .where(
                Anualidad.revocada_en.is_(None), Anualidad.inicio <= ahora, Anualidad.fin > ahora
            )
        )
    )


def no_reanudable(
    db: Session,
    s: Suscripcion,
    cuenta: Cuenta,
    plan: PlanSocio,
    ahora: datetime | None = None,
) -> bool:
    """FR-024: solo la que detuvo la persona, por el mismo importe y sin otro año pagado.

    Con `ahora` (desde Mi membresía) exige además que esté al corriente, que el plan admita la
    automática, una hora hasta el fin del periodo y ningún pago a medias, que cobraría el mismo
    año. Lo hecho en el portal ya está hecho (R12).
    """
    en_la_web = ahora is not None and (
        s.estado_stripe != SUSCRIPCION_ACTIVA
        or not plan.renovacion_automatica
        or s.periodo_fin is None
        or s.periodo_fin - ahora <= MARGEN_REANUDAR
        or membresia.pago_de_cuota_abierto(db, cuenta.id) is not None
    )
    return (
        s.situacion != "vigente"
        or not s.cancelar_al_final
        or s.motivo_fin != "persona"
        or en_la_web
        or _motivo_de_fin(db, s, cuenta, plan, con_cuota=True) is not None
    )


def _reservar(db: Session, cuenta_id: int, version: int) -> tuple[Suscripcion, Cuenta, PlanSocio]:
    """La renovación vigente, bloqueada y con la versión que vio la persona (FR-023)."""
    s = vigente(db, cuenta_id)
    if s is None:
        raise Conflicto(NADA_QUE_DESACTIVAR)
    s, cuenta, plan = _bloquear(db, s.id)
    if s.version != version or s.situacion != "vigente":
        raise Conflicto(HA_CAMBIADO)
    return s, cuenta, plan


def _estado_real(pasarela: Pasarela, stripe_id: str, exc: OperacionRechazada):
    """Stripe rechazó el cambio: si es porque ya está cancelada, eso es lo que hay que aplicar."""
    estado = pasarela.obtener_suscripcion(stripe_id)
    if not estado.cancelada:
        raise exc
    return estado


def _devolver_version(db: Session, suscripcion_id: int, version: int) -> None:
    """No ha cambiado nada: quien lo reintente sigue teniendo la versión buena (R13).

    Si entretanto llegó un aviso que sí cambió algo, la versión ya es otra y no se toca.
    """
    db.execute(
        update(Suscripcion)
        .where(Suscripcion.id == suscripcion_id, Suscripcion.version == version + 1)
        .values(version=version)
    )
    db.commit()


def cambiar_modo(
    db: Session,
    cuenta_id: int,
    modo: str,
    version: int,
    pasarela: Pasarela | None,
    ajustes: Settings,
    ahora: datetime | None = None,
) -> None:
    """Desactiva la siguiente renovación (`manual`) o la vuelve a activar (`automatica`).

    La versión se comprueba y se consume antes de llamar a Stripe: de dos peticiones, la segunda
    recibe 409 (R13). Si Stripe falla se devuelve, para que se pueda reintentar. Solo se da por
    hecho lo que Stripe confirma (FR-022). Hace `commit`.
    """
    ahora = ahora or membresia.ahora_utc()
    s, cuenta, plan = _reservar(db, cuenta_id, version)
    # Con un cobro en marcha o fallido no hay periodo que conservar: se cancela ya (FR-033).
    al_instante = s.estado_stripe in SUSCRIPCION_CON_IMPAGO or _sin_anualidad(db, cuenta_id, ahora)
    if modo == "manual":
        if s.cancelar_al_final and not al_instante:
            raise Conflicto(NADA_QUE_DESACTIVAR)
    elif membresia.pago_de_cuota_abierto(db, cuenta_id) is not None:
        raise Conflicto(pagos.PAGO_ABIERTO)
    elif no_reanudable(db, s, cuenta, plan, ahora):
        raise Conflicto(NO_REANUDABLE)
    if pasarela is None:
        raise RenovacionNoCambiada
    if modo == "automatica":
        aceptar(db, s, cuenta, ahora)
    s.version += 1
    suscripcion_id, stripe_id = s.id, s.stripe_subscription_id or ""
    db.commit()
    try:
        if modo == "manual" and al_instante:
            pasarela.cancelar_suscripcion(stripe_id)
        else:
            try:
                estado = pasarela.cambiar_cancelacion(stripe_id, cancelar=modo == "manual")
            except OperacionRechazada as exc:
                estado = _estado_real(pasarela, stripe_id, exc)
            sincronizar_suscripcion(db, estado, ajustes, ahora)
            db.commit()
            _completar_si_puede(db, cuenta_id, pasarela)
            return
    except ErrorPasarela as exc:
        db.rollback()
        registro.warning("Stripe no cambió la renovación %s: %s", suscripcion_id, _resumir(exc))
        _devolver_version(db, suscripcion_id, version)
        raise RenovacionNoCambiada from None
    # Cancelada en Stripe; falta anular la factura abierta, que se completa ahora o después.
    s, cuenta, _ = _bloquear(db, suscripcion_id)
    if s.situacion == "vigente":
        _terminar(
            db,
            s,
            cuenta,
            "persona",
            ajustes,
            ahora,
            por_cancelar=True,
            avisar=not s.cancelar_al_final,
            actor=("cuenta", cuenta_id),
        )
    elif s.motivo_fin == "stripe":
        # El aviso de esta misma cancelación llegó antes, sin decir quién la pidió.
        s.motivo_fin, s.cancelacion_pendiente = "persona", True
        s.version += 1
        _auditar(db, "renovacion.desactivada", s, ("cuenta", cuenta_id), causa="persona")
    db.commit()
    _completar_si_puede(db, cuenta_id, pasarela)


# ── Portal de Stripe (US4; R14, FR-025) ──────────────────────────────────────────────────────


def abrir_portal(db: Session, cuenta_id: int, pasarela: Pasarela | None, ajustes: Settings) -> str:
    """La dirección del portal de la propia cuenta. No se guarda ni se escribe en ningún sitio."""
    cliente = db.scalar(select(Cuenta.stripe_customer_id).where(Cuenta.id == cuenta_id))
    if cliente is None or not _tuvo_renovacion(db, cuenta_id):
        raise Conflicto(SIN_PORTAL)
    if pasarela is None:
        raise PortalNoDisponible
    db.commit()
    try:
        portal = pasarela.abrir_portal(
            cliente=cliente, url_vuelta=f"{ajustes.origen_publico}{RETORNO}"
        )
    except ErrorPasarela as exc:
        registro.warning("No se ha podido abrir el portal: %s", _resumir(exc))
        raise PortalNoDisponible from None
    if portal.no_admitido:
        registro.error(
            "El portal de Stripe no se ofrece porque su configuración permite: %s",
            ", ".join(portal.no_admitido),
        )
        raise PortalNoDisponible
    return portal.url


def _tuvo_renovacion(db: Session, cuenta_id: int) -> bool:
    return bool(
        db.scalar(
            select(
                exists().where(
                    Suscripcion.cuenta_id == cuenta_id,
                    Suscripcion.stripe_subscription_id.is_not(None),
                )
            )
        )
    )


# ── Desactivada por la asociación o por el sistema (US10; R9–R11) ────────────────────────────


def desactivar_por_sistema(
    db: Session,
    cuenta_id: int,
    motivo: str,
    ajustes: Settings | None = None,
    ahora: datetime | None = None,
) -> bool:
    """En la transacción del hecho que lo causa y con la cuenta ya bloqueada (FR-034, FR-038).

    La cancelación en Stripe queda pendiente y se intenta después del `commit`. Si la persona ya la
    había detenido, también termina: tras una suspensión o una revocación no se reanuda (FR-036).
    """
    from app.services.cuentas import obtener_cuenta

    s = vigente(db, cuenta_id, bloquear=True)
    if s is None:
        return False
    cuenta = obtener_cuenta(db, cuenta_id, bloquear=True)
    _terminar(
        db,
        s,
        cuenta,
        motivo,
        ajustes,
        ahora or membresia.ahora_utc(),
        por_cancelar=True,
        avisar=not s.cancelar_al_final,
    )
    return True


def ceder_ante_lo_pagado(db: Session, cuenta_id: int, ajustes: Settings, ahora: datetime) -> None:
    """Acaba de pagar otro año por su cuenta: la renovación activa lo cobraría dos veces (R11).

    Con la cuenta bloqueada y sin `commit`. Pasa si reanudó en el portal con un pago a medias. La
    que ya había detenido se queda como está: no habrá ningún cargo más.
    """
    s = vigente(db, cuenta_id, bloquear=True)
    if s is None or s.cancelar_al_final or s.periodo_fin is None:
        return
    otro_anio = fin_de_lo_pagado(db, cuenta_id, sin_suscripcion=s.id)
    if otro_anio is not None and otro_anio > s.periodo_fin + TOLERANCIA:
        desactivar_por_sistema(db, cuenta_id, "sustituida", ajustes, ahora)


def _activas_del_plan(plan_id: int) -> tuple:
    return (
        Suscripcion.plan_id == plan_id,
        Suscripcion.situacion == "vigente",
        Suscripcion.cancelar_al_final.is_(False),
    )


def activas_por_plan(db: Session) -> dict[int, int]:
    """Cuántos socios se verían afectados por un cambio de cuota de cada plan (FR-035)."""
    filas = db.execute(
        select(Suscripcion.plan_id, func.count())
        .where(Suscripcion.situacion == "vigente", Suscripcion.cancelar_al_final.is_(False))
        .group_by(Suscripcion.plan_id)
    )
    return {plan_id: total for plan_id, total in filas}


def desactivar_por_cuota(
    db: Session, plan: PlanSocio, ajustes: Settings | None = None, ahora: datetime | None = None
) -> int:
    """La cuota ha cambiado: terminan las renovaciones aceptadas por otro importe (P29, R11).

    En la transacción que cambia el plan, con su fila bloqueada. Sin importe no hay cuota nueva
    que aceptar y no se toca ninguna.
    """
    if plan.importe_centimos is None:
        return 0
    afectadas = db.execute(
        select(Suscripcion.id, Suscripcion.cuenta_id)
        .where(*_activas_del_plan(plan.id), Suscripcion.importe_centimos != plan.importe_centimos)
        .order_by(Suscripcion.cuenta_id)
    ).all()
    total = 0
    for suscripcion_id, _ in afectadas:
        s, cuenta, _ = _bloquear(db, suscripcion_id)
        if s.situacion != "vigente" or s.cancelar_al_final:
            continue  # cambió mientras se esperaba el bloqueo
        _terminar(
            db,
            s,
            cuenta,
            "cambio_cuota",
            ajustes,
            ahora or membresia.ahora_utc(),
            por_cancelar=True,
            avisar=True,
        )
        total += 1
    return total


def cancelar_por_baja(
    db: Session,
    cuenta_id: int,
    pasarela: Pasarela | None,
    ajustes: Settings,
    ahora: datetime | None = None,
) -> None:
    """Antes de la baja, y solo si Stripe lo confirma, para todos los cargos futuros (R10, FR-037).

    Cierra la contratación sin terminar, cancela la vigente y completa lo pendiente. Hace `commit`.
    `RenovacionNoCambiada` si Stripe no lo confirma: la baja no se hace.
    """
    ahora = ahora or membresia.ahora_utc()
    s = pendiente(db, cuenta_id)
    if s is not None and s.stripe_checkout_id is None:
        # Stripe falló al abrir la página: nadie ha podido pagar ni hay nada que cerrar allí.
        s, _, _ = _bloquear(db, s.id)
        if s.stripe_checkout_id is None:
            descartar_sin_terminar(db, s, "baja")
            db.commit()
            s = None
    sin_terminar = (s.id, s.stripe_checkout_id) if s is not None else None
    if (
        sin_terminar is None
        and vigente(db, cuenta_id) is None
        and not _cancelaciones(db, cuenta_id)
    ):
        return
    if pasarela is None:
        raise RenovacionNoCambiada
    try:
        if sin_terminar is not None and sin_terminar[1] is not None:
            _cerrar_contratacion(db, sin_terminar[0], sin_terminar[1], pasarela, ajustes, ahora)
        activa = vigente(db, cuenta_id)  # también la que se acabara de completar
        if activa is not None:
            suscripcion_id, stripe_id = activa.id, activa.stripe_subscription_id or ""
            db.commit()
            _parar(pasarela, stripe_id)
            s, cuenta, _ = _bloquear(db, suscripcion_id)
            if s.situacion == "vigente":
                s.estado_stripe = SUSCRIPCION_CANCELADA
                _terminar(
                    db,
                    s,
                    cuenta,
                    "baja",
                    ajustes,
                    ahora,
                    por_cancelar=False,
                    avisar=False,
                    actor=("cuenta", cuenta_id),
                )
            db.commit()
        completar_de_cuenta(db, cuenta_id, pasarela)
    except ErrorPasarela as exc:
        db.rollback()
        registro.warning("La baja espera a cancelar los cargos en Stripe: %s", _resumir(exc))
        raise RenovacionNoCambiada from None


def _cerrar_contratacion(
    db: Session,
    suscripcion_id: int,
    sesion_id: str,
    pasarela: Pasarela,
    ajustes: Settings,
    ahora: datetime,
) -> None:
    pago_id = db.scalar(select(Pago.id).where(Pago.stripe_checkout_id == sesion_id))
    if pago_id is None:
        _cerrar_activacion(db, suscripcion_id, sesion_id, pasarela, ajustes, ahora, "baja")
        return
    db.commit()
    pagos.cerrar_en_stripe(db, pago_id, sesion_id, pasarela, ajustes, ahora, SISTEMA, "baja")


# ── Lo que ve la persona (US3; data-model «Estado del bloque Renovación») ─────────────────────


@dataclass(frozen=True)
class EstadoRenovacion:
    """El bloque Renovación de una cuenta en un instante."""

    estado: str = "ninguna"
    suscripcion: Suscripcion | None = None
    plan: PlanSocio | None = None
    proximo_cargo_en: datetime | None = None
    acciones: tuple[str, ...] = ()
    # Hasta cuándo llega lo que cobró. Tras un impago o una devolución no es el fin del periodo de
    # Stripe, que ya es el nuevo o ya no vale (R15).
    periodo_fin: datetime | None = None

    @property
    def modo(self) -> str:
        return "automatica" if self.estado in ("activa", "cobrando", "cobro_fallido") else "manual"

    @property
    def motivo_texto(self) -> str | None:
        if self.estado != "desactivada" or self.suscripcion is None:
            return None
        return MOTIVOS_TEXTO.get(self.suscripcion.motivo_fin or "")

    @property
    def motivo_panel(self) -> str | None:
        """El mismo motivo, escrito para la administración."""
        if self.estado != "desactivada" or self.suscripcion is None:
            return None
        return motivo_panel(self.suscripcion.motivo_fin)


def motivo_panel(motivo: str | None) -> str | None:
    return "La desactivó la persona." if motivo == "persona" else MOTIVOS_TEXTO.get(motivo or "")


@dataclass(frozen=True)
class ResumenPanel:
    """El bloque de la ficha del socio (FR-046)."""

    estado: str
    suscripcion: Suscripcion
    plan: PlanSocio | None
    aceptacion: AceptacionRenovacion | None
    proximo_cargo_en: datetime | None
    periodo_fin: datetime | None
    cancelacion_pendiente: bool


def resumen_panel(
    db: Session, cuenta: Cuenta, e: EstadoMembresia, ahora: datetime | None = None
) -> ResumenPanel | None:
    """La renovación actual o la última que hubo; `None` si nunca contrató ninguna."""
    r = estado_renovacion(db, cuenta, e, ahora)
    s, estado = r.suscripcion, r.estado
    if s is None:
        estado = "terminada"
        s = db.scalar(
            select(Suscripcion)
            .where(Suscripcion.cuenta_id == cuenta.id, Suscripcion.situacion == "terminada")
            .order_by(Suscripcion.desactivada_en.desc(), Suscripcion.id.desc())
            .limit(1)
        )
    if s is None:
        return None
    aceptacion = db.scalar(
        select(AceptacionRenovacion)
        .where(AceptacionRenovacion.suscripcion_id == s.id)
        .order_by(AceptacionRenovacion.aceptada_en.desc(), AceptacionRenovacion.id.desc())
        .limit(1)
    )
    return ResumenPanel(
        estado=estado,
        suscripcion=s,
        plan=db.get(PlanSocio, s.plan_id),
        aceptacion=aceptacion,
        proximo_cargo_en=r.proximo_cargo_en,
        periodo_fin=r.periodo_fin,
        # De cualquiera de sus renovaciones: mientras quede una, Stripe puede cobrarle.
        cancelacion_pendiente=bool(_cancelaciones(db, cuenta.id)),
    )


def _en_revision(db: Session, s: Suscripcion) -> bool:
    """El último cargo se cobró pero no concedió anualidad: no se está cobrando, se revisa."""
    return bool(
        db.scalar(
            select(
                exists().where(
                    Pago.suscripcion_id == s.id,
                    Pago.estado.in_(ESTADOS_COBRADOS),
                    ~exists().where(Anualidad.pago_id == Pago.id),
                )
            )
        )
    )


def _ultima_terminada(
    db: Session, cuenta_id: int, e: EstadoMembresia, ahora: datetime
) -> Suscripcion | None:
    """La renovación terminada que aún hay que explicar, si la hay."""
    s = db.scalar(
        select(Suscripcion)
        .where(
            Suscripcion.cuenta_id == cuenta_id,
            Suscripcion.situacion == "terminada",
            Suscripcion.motivo_fin.not_in(("duplicada", "baja")),
        )
        .order_by(Suscripcion.desactivada_en.desc(), Suscripcion.id.desc())
        .limit(1)
    )
    if s is None or e.estado not in ("activa", "suspendida", "caducada"):
        return None
    if e.estado == "caducada" and s.motivo_fin not in MOTIVOS_TRAS_CADUCAR:
        return None
    # Si después renovó de otra forma, ya no viene al caso.
    renovada = exists().where(
        Anualidad.socio_id == e.socio_id,
        Anualidad.revocada_en.is_(None),
        Anualidad.creado_en > s.desactivada_en,
        ~exists().where(Pago.id == Anualidad.pago_id, Pago.suscripcion_id == s.id),
    )
    return None if db.scalar(select(renovada)) else s


def estado_renovacion(
    db: Session, cuenta: Cuenta, e: EstadoMembresia, ahora: datetime | None = None
) -> EstadoRenovacion:
    """El bloque Renovación, con las acciones que proceden y ninguna más (FR-019, FR-020)."""
    ahora = ahora or membresia.ahora_utc()
    s = vigente(db, cuenta.id)
    portal = ("metodo_pago",) if cuenta.stripe_customer_id else ()
    if s is not None:
        base = EstadoRenovacion(suscripcion=s, plan=db.get(PlanSocio, s.plan_id))
        if s.estado_stripe in SUSCRIPCION_CON_IMPAGO:
            return replace(base, estado="cobro_fallido", acciones=(*portal, "desactivar"))
        if not s.cancelar_al_final:
            if _sin_anualidad(db, cuenta.id, ahora) and not _en_revision(db, s):
                return replace(base, estado="cobrando", acciones=(*portal, "desactivar"))
            return replace(
                base,
                estado="activa",
                proximo_cargo_en=s.periodo_fin,
                periodo_fin=s.periodo_fin,
                acciones=(*portal, "desactivar"),
            )
    p = pendiente(db, cuenta.id)
    if p is not None and p.primer_cargo_en is not None and p.stripe_checkout_id is not None:
        if p.checkout_expira_en is None or p.checkout_expira_en > ahora:
            return EstadoRenovacion(
                "sin_terminar",
                p,
                db.get(PlanSocio, p.plan_id),
                p.primer_cargo_en,
                ("continuar", "descartar"),
            )
    if s is None:
        s = _ultima_terminada(db, cuenta.id, e, ahora)
        if s is None:
            # Ya no hay nada que explicar, pero su tarjeta sigue en Stripe (FR-025).
            return EstadoRenovacion(acciones=portal if _tuvo_renovacion(db, cuenta.id) else ())
    plan = db.get(PlanSocio, s.plan_id)
    reanudable = plan is not None and not no_reanudable(db, s, cuenta, plan, ahora)
    acciones = (*portal, "reanudar") if reanudable else portal
    pagado = fin_de_lo_pagado(db, cuenta.id)
    fin = min(pagado, s.periodo_fin or pagado) if pagado is not None else None
    return EstadoRenovacion("desactivada", s, plan, None, acciones, fin)


# ── Consultar a Stripe al volver (US4; FR-026) ───────────────────────────────────────────────


def _toca_consultar(db: Session, suscripcion_id: int, ahora: datetime) -> bool:
    """Reserva la consulta: de dos peticiones a la vez, solo una la consigue."""
    reservada = db.scalar(
        update(Suscripcion)
        .where(
            Suscripcion.id == suscripcion_id,
            Suscripcion.consultado_en.is_(None) | (Suscripcion.consultado_en < ahora - REFRESCO),
        )
        .values(consultado_en=ahora)
        .returning(Suscripcion.id)
    )
    db.commit()
    return reservada is not None


def actualizar(
    db: Session,
    cuenta_id: int,
    pasarela: Pasarela | None,
    ajustes: Settings,
    ahora: datetime | None = None,
) -> None:
    """Pone al día la renovación con lo que diga Stripe, sin esperar al aviso (FR-026).

    Si Stripe no responde, se queda lo guardado. Hace `commit`.
    """
    ahora = ahora or membresia.ahora_utc()
    if pasarela is None:
        return
    for s in (pendiente(db, cuenta_id), vigente(db, cuenta_id)):
        if s is None or (s.situacion == "pendiente" and s.stripe_checkout_id is None):
            continue
        if not _toca_consultar(db, s.id, ahora):
            continue
        try:
            revisar(db, s, pasarela, ajustes, ahora)
        except ErrorPasarela as exc:
            db.rollback()
            registro.warning("Stripe no respondió sobre la renovación %s: %s", s.id, _resumir(exc))
    _completar_si_puede(db, cuenta_id, pasarela)


def revisar(
    db: Session, s: Suscripcion, pasarela: Pasarela, ajustes: Settings, ahora: datetime
) -> None:
    """Aplica a una renovación lo que dice Stripe ahora. Hace `commit`; `ErrorPasarela` si falla."""
    if s.situacion == "pendiente":
        sesion_id = s.stripe_checkout_id or ""
        db.commit()
        sesion = pasarela.obtener_sesion(sesion_id)
        if sesion.estado == SESION_COMPLETADA:
            aplicar_sesion(db, sesion, pasarela, ajustes, ahora)
        elif sesion.estado == SESION_CADUCADA:
            descartar_caducada(db, sesion)
        db.commit()
        return
    stripe_id = s.stripe_subscription_id or ""
    db.commit()
    facturas = pasarela.listar_facturas(stripe_id)
    estado = pasarela.obtener_suscripcion(stripe_id)
    sincronizar_suscripcion(db, estado, ajustes, ahora)
    db.commit()
    for factura in facturas:
        aplicar_factura(db, factura, ajustes, ahora)
        db.commit()
