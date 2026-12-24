"""Avisos de la cuota: qué toca, una sola vez y solo si procede (feature 017).

Todo correo a una persona sobre su cuota pasa por aquí y deja una fila en `avisos`:

- `procesar` lo lanza la tarea del servidor cada hora y crea los recordatorios y los avisos de
  caducidad que tocan;
- las confirmaciones y los cambios de la renovación los crea quien los causa, en su transacción, con
  `confirmar` y `de_renovacion`;
- el `worker` llama a `antes_de_enviar` en cada intento: entre crear y enviar pueden pasar días.

Lo que procede se decide con `membresia.estado` y `renovacion.estado_renovacion`, los mismos que ve
la persona en Mi membresía (research R4). La base impide repetir un aviso automático (R2).

Orden de bloqueo: cuenta → correo → aviso.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import exists, func, or_, select, union, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased, sessionmaker

from app.core.config import Settings, get_settings
from app.models import (
    AjustesArea,
    Anualidad,
    Aviso,
    Correo,
    Cuenta,
    IncidenciaPago,
    Pago,
    PlanSocio,
    Socio,
    Suscripcion,
)
from app.models.avisos import RECORDATORIOS
from app.models.pagos import FINALIDADES_CUOTA
from app.services import ajustes_area, correo, horario, membresia, renovacion
from app.services.fechas import a_iso
from app.services.membresia import EstadoMembresia
from app.services.renovacion import EstadoRenovacion

registro = logging.getLogger(__name__)

# Los que esperan al horario de envío y se vuelven a comprobar por la fecha (P32).
PROGRAMADOS = (*RECORDATORIOS, "caducada")
CONFIRMACIONES = ("alta", "renovacion")
# Pasado este plazo no se avisa de la caducidad: no se escribe a los antiguos socios (R8).
TOPE_CADUCIDAD = timedelta(days=30)
# Con la renovación en alguno de estos estados, nadie da la membresía por caducada (FR-007).
RENOVANDOSE = ("activa", "cobrando", "cobro_fallido")

TIPOS_TEXTO = {
    "alta": "Confirmación de alta",
    "renovacion": "Confirmación de renovación",
    "vencimiento": "Fin de la cuota",
    "proximo_cargo": "Próximo cargo",
    "caducada": "Membresía caducada",
    "cobro_fallido": "Cobro fallido",
    "renovacion_activada": "Renovación automática activada",
    "renovacion_desactivada": "Renovación automática desactivada",
    "cuota_cambiada": "Cambio de cuota",
}
ESTADOS_TEXTO = {
    "pendiente": "En cola",
    "enviado": "Enviado",
    "fallido": "Fallido",
    "omitido": "Omitido",
}
MOTIVOS_TEXTO = {
    "renovada": "Ya había renovado",
    "renovacion_desactivada": "La renovación automática se desactivó",
    "renovacion_activada": "Activó la renovación automática",
    "suspendido": "La membresía estaba suspendida",
    "cuenta_no_activa": "La cuenta ya no estaba activa",
    "anualidad_revocada": "La anualidad se revocó",
    "cobro_resuelto": "El cobro ya se había resuelto",
    "pago_en_revision": "Tenía un pago en revisión",
    "atrasado": "Atrasado: ya tocaba otro más cercano",
    "copia_restaurada": "Se restauró una copia: pudo haberse enviado ya",
}


class NoProcede(Exception):
    """El aviso ya no describe la situación de la persona. `motivo` es el de la omisión."""

    def __init__(self, motivo: str) -> None:
        super().__init__(motivo)
        self.motivo = motivo


# ── Qué procede ahora (research R4) ──────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Situacion:
    """Lo que hay que decirle a una cuenta en un instante sobre el fin de su cuota."""

    membresia: EstadoMembresia
    renovacion: EstadoRenovacion
    # `vencimiento`, `proximo_cargo`, `caducada` o nada.
    tipo: str | None = None
    # La fecha de la que se avisa.
    base: datetime | None = None
    # La última de la cadena: la que termina en esa fecha.
    anualidad: Anualidad | None = None
    en_revision: bool = False


def _pago_en_revision(db: Session, cuenta_id: int) -> bool:
    """Ha pagado la cuota pero falta resolver la incidencia (la regla de `pagos.en_revision`)."""
    incidencias = exists().where(IncidenciaPago.pago_id == Pago.id)
    return bool(
        db.scalar(
            select(
                exists().where(
                    Pago.cuenta_id == cuenta_id,
                    Pago.estado == "pagado",
                    Pago.finalidad.in_(FINALIDADES_CUOTA),
                    ~exists().where(Anualidad.pago_id == Pago.id),
                    or_(incidencias.where(IncidenciaPago.estado == "abierta"), ~incidencias),
                )
            )
        )
    )


def _anualidad_hasta(db: Session, e: EstadoMembresia) -> Anualidad | None:
    return db.scalar(
        select(Anualidad).where(
            Anualidad.socio_id == e.socio_id,
            Anualidad.revocada_en.is_(None),
            Anualidad.fin == (e.vigente_hasta or e.caducada_en),
        )
    )


def _fin_de_la_renovacion(db: Session, cuenta_id: int) -> datetime | None:
    return db.scalar(
        select(func.max(Suscripcion.desactivada_en)).where(
            Suscripcion.cuenta_id == cuenta_id, Suscripcion.situacion == "terminada"
        )
    )


def situacion(db: Session, cuenta: Cuenta, ahora: datetime) -> Situacion:
    e = membresia.estado(db, cuenta.id, ahora)
    r = renovacion.estado_renovacion(db, cuenta, e, ahora)
    if e.estado not in ("activa", "caducada"):
        return Situacion(e, r)
    anualidad = _anualidad_hasta(db, e)
    if _pago_en_revision(db, cuenta.id):
        return Situacion(e, r, anualidad=anualidad, en_revision=True)
    tipo, base = None, None
    if e.estado == "activa":
        if r.estado == "activa":
            tipo, base = "proximo_cargo", r.proximo_cargo_en
        elif r.estado != "cobro_fallido":
            tipo, base = "vencimiento", e.vigente_hasta
        if base is None or base <= ahora:
            tipo, base = None, None
    elif r.estado not in RENOVANDOSE and e.inicio_siguiente is None:
        # Con otra anualidad por empezar no ha terminado nada (FR-007) y puede faltar la fecha.
        fines = (e.caducada_en, _fin_de_la_renovacion(db, cuenta.id))
        tipo, base = "caducada", max(f for f in fines if f is not None)
    return Situacion(e, r, tipo, base, anualidad)


def debido_en(base: datetime, dias: int) -> datetime:
    """Cuándo toca avisar con esos días: a las 9:00 de ese día del calendario (R5)."""
    return horario.apertura(horario.dia_peninsular(base) - timedelta(days=dias))


def _tocan(ajustes: AjustesArea, base: datetime, ahora: datetime) -> list[int]:
    """Los días de aviso que ya tocaban, el más cercano al fin primero."""
    return sorted(d for d in ajustes.dias_aviso if debido_en(base, d) <= ahora)


# ── Contenido, siempre desde la base (research R9) ───────────────────────────────────────────


def _comunes(cuenta: Cuenta, ajustes: Settings) -> dict[str, Any]:
    from app.services.cuentas import enlace

    return {
        "nombre": cuenta.nombre,
        "membresia": enlace(ajustes, "membresia"),
        "area": enlace(ajustes, ""),
    }


def _nombre_plan(db: Session, plan_id: int) -> str:
    return db.get_one(PlanSocio, plan_id).nombre


def _contenido_programado(db: Session, a: Aviso, cuenta: Cuenta, ahora: datetime):
    s = situacion(db, cuenta, ahora)
    if s.tipo != a.tipo or s.anualidad is None or s.base is None:
        raise NoProcede(motivo_para_omitir(db, a, cuenta, ahora) or "atrasado")
    if a.tipo == "proximo_cargo":
        suscripcion = s.renovacion.suscripcion
        assert suscripcion is not None
        return "proximo_cargo", {
            "modalidad": _nombre_plan(db, suscripcion.plan_id),
            "importe_centimos": suscripcion.importe_centimos,
            "proximo_cargo": a_iso(s.base),
        }
    hasta = s.base if a.tipo == "vencimiento" else s.membresia.caducada_en
    return a.tipo, {
        "modalidad": _nombre_plan(db, s.anualidad.plan_id),
        "hasta": a_iso(hasta),
    }


def _contenido_confirmacion(db: Session, a: Aviso, cuenta: Cuenta, ajustes: Settings):
    """La cuota pagada en línea dice lo mismo que en la 015 y la 016; la registrada por la
    asociación nunca habla de un pago en línea (FR-013, P15)."""
    from app.services.cuentas import enlace

    anualidad = db.get_one(Anualidad, a.anualidad_id)
    if anualidad.revocada_en is not None:
        raise NoProcede("anualidad_revocada")
    datos = {
        "numero": f"{db.get_one(Socio, anualidad.socio_id).numero:04d}",
        "modalidad": _nombre_plan(db, anualidad.plan_id),
        "hasta": a_iso(anualidad.fin),
        "carnet": enlace(ajustes, ""),
    }
    if anualidad.origen != "stripe":
        manual = anualidad.origen == "manual"
        return "cuota_registrada", {
            **datos,
            "alta": a.tipo == "alta",
            "desde": a_iso(anualidad.inicio),
            "importe_centimos": anualidad.importe_centimos if manual else None,
            "medio": anualidad.medio if manual else None,
            "activar": enlace(ajustes, "recuperar") if cuenta.invitacion_pendiente else None,
        }
    pago = db.get(Pago, anualidad.pago_id) if anualidad.pago_id is not None else None
    s = db.get(Suscripcion, pago.suscripcion_id) if pago and pago.suscripcion_id else None
    continua = s is not None and s.situacion == "vigente" and not s.cancelar_al_final
    return "cuota_alta" if a.tipo == "alta" else "cuota_renovacion", {
        **datos,
        "importe_centimos": anualidad.importe_centimos,
        "pagos": enlace(ajustes, "pagos"),
        "proximo_cargo": a_iso(anualidad.fin) if continua else None,
        "proximo_importe_centimos": s.importe_centimos if s is not None and continua else None,
    }


def _contenido_renovacion(db: Session, a: Aviso, ahora: datetime):
    """Los cuatro correos de la 016, con sus mismos datos (FR-005, FR-006)."""
    s = db.get_one(Suscripcion, a.suscripcion_id)
    plan = db.get_one(PlanSocio, s.plan_id)
    if a.tipo == "cobro_fallido":
        if (motivo := _motivo_del_cobro(db, a)) is not None:
            raise NoProcede(motivo)
        return "cobro_fallido", {
            "modalidad": plan.nombre,
            "importe_centimos": s.importe_centimos,
            "proximo_intento": a_iso(s.proximo_intento_en) if s.proximo_intento_en else None,
        }
    continua = s.situacion == "vigente" and not s.cancelar_al_final
    if a.tipo == "renovacion_activada":
        if not continua or s.periodo_fin is None:
            raise NoProcede("renovacion_desactivada")
        return "renovacion_activada", {
            "modalidad": plan.nombre,
            "importe_centimos": s.importe_centimos,
            "proximo_cargo": a_iso(s.periodo_fin),
        }
    if continua:
        raise NoProcede("renovacion_activada")
    fin = renovacion.fin_de_lo_pagado(db, s.cuenta_id)
    hasta = a_iso(fin) if fin is not None and fin > ahora else None
    if a.tipo == "cuota_cambiada":
        return "cuota_cambiada", {
            "modalidad": plan.nombre,
            "importe_anterior_centimos": s.importe_centimos,
            "importe_centimos": plan.importe_centimos,
            "hasta": hasta,
        }
    return "renovacion_cancelada", {"motivo": s.motivo_fin, "hasta": hasta}


def construir(
    db: Session, a: Aviso, cuenta: Cuenta, ajustes: Settings, ahora: datetime
) -> tuple[str, dict[str, Any]]:
    """Plantilla y datos de un aviso con lo que hay ahora. `NoProcede` si ya no describe nada."""
    if a.tipo in PROGRAMADOS:
        plantilla, datos = _contenido_programado(db, a, cuenta, ahora)
    elif a.tipo in CONFIRMACIONES:
        plantilla, datos = _contenido_confirmacion(db, a, cuenta, ajustes)
    else:
        plantilla, datos = _contenido_renovacion(db, a, ahora)
    return plantilla, {**_comunes(cuenta, ajustes), **datos}


# ── Crear y omitir ───────────────────────────────────────────────────────────────────────────


def crear(
    db: Session,
    cuenta: Cuenta,
    tipo: str,
    ajustes: Settings,
    *,
    clave: str | None,
    debido: datetime,
    ahora: datetime,
    dias: int | None = None,
    anualidad_id: int | None = None,
    pago_id: int | None = None,
    suscripcion_id: int | None = None,
    datos: dict[str, Any] | None = None,
) -> Aviso | None:
    """Crea el aviso y encola su correo en la transacción en curso, sin `commit`.

    `None` si ya existía (FR-010) o si a esa cuenta no se le escribe: está suspendida o de baja. Uno
    de fecha que se omitió y vuelve a proceder regresa a la cola en su misma fila (R6). Sin
    `clave` es un reenvío. `datos` sustituye lo que solo sabe quien lo crea. Si al crearlo ya no
    procede, queda omitido: quien lo causa (un cobro, una baja) sigue adelante.
    """
    if cuenta.estado != "activa" or not cuenta.correo:
        return None
    aviso_id = db.execute(
        insert(Aviso)
        .values(
            cuenta_id=cuenta.id,
            tipo=tipo,
            dias=dias,
            anualidad_id=anualidad_id,
            pago_id=pago_id,
            suscripcion_id=suscripcion_id,
            clave=clave,
            reenvio=clave is None,
            debido_en=debido,
        )
        .on_conflict_do_nothing(index_elements=[Aviso.clave])
        .returning(Aviso.id)
    ).scalar_one_or_none()
    if aviso_id is None:
        aviso_id = _recuperar_omitido(db, tipo, clave, debido, suscripcion_id)
    if aviso_id is None:
        return None
    aviso = db.get_one(Aviso, aviso_id, populate_existing=True)
    try:
        plantilla, contenido = construir(db, aviso, cuenta, ajustes, ahora)
    except NoProcede as exc:
        aviso.estado, aviso.motivo_omision, aviso.resuelto_en = "omitido", exc.motivo, ahora
        db.flush()
        return aviso
    aviso.correo_id = correo.encolar(
        db, cuenta.correo, plantilla, {**contenido, **(datos or {})}, cuenta_id=cuenta.id
    )
    db.flush()
    return aviso


def _recuperar_omitido(
    db: Session, tipo: str, clave: str | None, debido: datetime, suscripcion_id: int | None
) -> int | None:
    """El aviso de fecha que no salió porque entonces no procedía, otra vez pendiente.

    Pasa al reactivar a un socio o al revocar la anualidad que lo había renovado. Es la misma fila:
    la clave sigue siendo única y nadie lo recibe dos veces.
    """
    if tipo not in PROGRAMADOS:
        return None
    return db.execute(
        update(Aviso)
        .where(
            Aviso.clave == clave,
            Aviso.estado == "omitido",
            # Feature 025 (R14): ese pudo salir antes de restaurar la copia.
            Aviso.motivo_omision != "copia_restaurada",
        )
        .values(
            estado="pendiente",
            motivo_omision=None,
            resuelto_en=None,
            correo_id=None,
            debido_en=debido,
            suscripcion_id=suscripcion_id,
        )
        .returning(Aviso.id)
    ).scalar_one_or_none()


def tipo_confirmacion(db: Session, anualidad: Anualidad) -> str:
    """Alta, si es la primera anualidad del socio; si no, renovación.

    Las posteriores no cuentan: la confirmación se puede reenviar mucho después de concederla.
    """
    anterior = exists().where(Anualidad.socio_id == anualidad.socio_id, Anualidad.id < anualidad.id)
    return "renovacion" if db.scalar(select(anterior)) else "alta"


def tipo_de_fin(db: Session, s: Suscripcion) -> str:
    """Con otra cuota hay que aceptar de nuevo: tiene su propio correo (P29)."""
    con_cuota = db.get_one(PlanSocio, s.plan_id).importe_centimos is not None
    cambio = s.motivo_fin == "cambio_cuota" and con_cuota
    return "cuota_cambiada" if cambio else "renovacion_desactivada"


def confirmar(
    db: Session,
    anualidad: Anualidad,
    ajustes: Settings,
    ahora: datetime,
    *,
    sin_proximo_cargo: bool = False,
) -> None:
    """Un solo correo por anualidad concedida, sea cual sea su origen (FR-013).

    `sin_proximo_cargo`: su renovación automática se va a detener en esta misma operación.
    """
    cuenta_id = db.get_one(Socio, anualidad.socio_id).cuenta_id
    crear(
        db,
        db.get_one(Cuenta, cuenta_id),
        tipo_confirmacion(db, anualidad),
        ajustes,
        clave=f"anualidad-{anualidad.id}-confirmacion",
        debido=ahora,
        ahora=ahora,
        anualidad_id=anualidad.id,
        pago_id=anualidad.pago_id,
        datos={"proximo_cargo": None} if sin_proximo_cargo else None,
    )


def de_renovacion(
    db: Session,
    tipo: str,
    s: Suscripcion,
    cuenta: Cuenta,
    ajustes: Settings | None,
    ahora: datetime,
    clave: str,
    pago_id: int | None = None,
) -> None:
    """Un cambio de la renovación automática o un cobro fallido (US9), una vez por `clave`."""
    crear(
        db,
        cuenta,
        tipo,
        ajustes or get_settings(),
        clave=clave,
        debido=ahora,
        ahora=ahora,
        pago_id=pago_id,
        suscripcion_id=s.id,
    )


def _omitir_en_cola(db: Session, a: Aviso, motivo: str, ahora: datetime) -> bool:
    """Retira un aviso de la cola. Si el `worker` ya lo está enviando, lo deja como está."""
    retirado = db.execute(
        update(Correo)
        .where(Correo.id == a.correo_id, Correo.estado == "pendiente")
        .values(estado="cancelado", datos={})
        .returning(Correo.id)
    ).scalar_one_or_none()
    if retirado is None:
        return False
    resolver(db, retirado, "omitido", ahora, motivo)
    return True


def _anotar_perdido(
    db: Session, cuenta: Cuenta, anualidad: Anualidad, tipo: str, dias: int, base: datetime, ahora
) -> int:
    """Deja constancia de un recordatorio que nunca llegó a crearse (ficha §5)."""
    creado = db.execute(
        insert(Aviso)
        .values(
            cuenta_id=cuenta.id,
            tipo=tipo,
            dias=dias,
            anualidad_id=anualidad.id,
            clave=_clave(anualidad, tipo, dias),
            debido_en=debido_en(base, dias),
            estado="omitido",
            motivo_omision="atrasado",
            resuelto_en=ahora,
        )
        .on_conflict_do_nothing(index_elements=[Aviso.clave])
        .returning(Aviso.id)
    ).scalar_one_or_none()
    return int(creado is not None)


def _clave(anualidad: Anualidad, tipo: str, dias: int | None = None) -> str:
    return f"anualidad-{anualidad.id}-{tipo}" + (f"-{dias}" if dias is not None else "")


# ── La pasada de cada hora (US1, US2, US4 y US5) ─────────────────────────────────────────────


@dataclass
class ResultadoAvisos:
    revisados: int = 0
    creados: int = 0
    omitidos: int = 0
    errores: int = 0
    ultimo_error: str | None = None


def _candidatas(db: Session, ajustes: AjustesArea, ahora: datetime) -> Sequence[int]:
    """Cuentas a las que puede tocarles algo. Solo acota: quien decide es `situacion`."""
    activa = select(Cuenta.id).where(Cuenta.id == Socio.cuenta_id, Cuenta.estado == "activa")
    anualidades = (
        select(Socio.cuenta_id)
        .join(Anualidad, Anualidad.socio_id == Socio.id)
        .where(
            Socio.suspendido_en.is_(None),
            Anualidad.revocada_en.is_(None),
            exists(activa.subquery()),
        )
    )
    consultas = []
    if ajustes.dias_aviso:
        ventana = ahora + timedelta(days=max(ajustes.dias_aviso) + 1)
        otra = aliased(Anualidad)
        continua = exists().where(
            otra.socio_id == Anualidad.socio_id,
            otra.revocada_en.is_(None),
            otra.inicio == Anualidad.fin,
        )
        consultas += [
            anualidades.where(Anualidad.fin > ahora, Anualidad.fin <= ventana, ~continua),
            select(Suscripcion.cuenta_id).where(
                Suscripcion.situacion == "vigente",
                Suscripcion.periodo_fin > ahora,
                Suscripcion.periodo_fin <= ventana,
            ),
        ]
    if ajustes.aviso_caducidad:
        desde = ahora - TOPE_CADUCIDAD
        consultas += [
            anualidades.where(Anualidad.fin > desde, Anualidad.fin <= ahora),
            select(Suscripcion.cuenta_id).where(
                Suscripcion.situacion == "terminada", Suscripcion.desactivada_en > desde
            ),
        ]
    if not consultas:
        return []
    ids = union(*consultas).subquery()
    return db.scalars(select(ids.c[0]).order_by(ids.c[0])).all()


def _recordatorios_de(db: Session, anualidad: Anualidad) -> Sequence[Aviso]:
    return db.scalars(
        select(Aviso).where(
            Aviso.anualidad_id == anualidad.id,
            Aviso.tipo.in_(RECORDATORIOS),
            Aviso.reenvio.is_(False),
        )
    ).all()


def _revisar_cuenta(
    db: Session, cuenta_id: int, ajustes: Settings, area: AjustesArea, ahora: datetime
) -> tuple[int, int]:
    """Crea como mucho un aviso, el más cercano, y omite los anteriores (FR-011, research R6).

    Con la cuenta bloqueada: una baja o una renovación a la vez terminan antes de decidir nada.
    """
    from app.services.cuentas import obtener_cuenta  # `cuentas` importa `correo`

    cuenta = obtener_cuenta(db, cuenta_id, bloquear=True)
    if cuenta.estado != "activa":
        return 0, 0
    s = situacion(db, cuenta, ahora)
    if s.tipo is None or s.base is None or s.anualidad is None:
        return 0, 0
    if s.tipo == "caducada":
        if not area.aviso_caducidad or ahora - s.base > TOPE_CADUCIDAD:
            return 0, 0
        dias, debido = None, horario.siguiente_apertura(s.base)
        perdidos = sorted(area.dias_aviso)
    else:
        tocan = _tocan(area, s.base, ahora)
        if not tocan:
            return 0, 0
        dias, debido = tocan[0], debido_en(s.base, tocan[0])
        perdidos = tocan[1:]
    previos = _recordatorios_de(db, s.anualidad)
    if dias is not None and any(
        p.estado != "omitido" and p.dias is not None and p.dias <= dias for p in previos
    ):
        return 0, 0
    suscripcion = s.renovacion.suscripcion if s.tipo == "proximo_cargo" else None
    creado = crear(
        db,
        cuenta,
        s.tipo,
        ajustes,
        clave=_clave(s.anualidad, s.tipo, dias),
        debido=debido,
        ahora=ahora,
        dias=dias,
        anualidad_id=s.anualidad.id,
        suscripcion_id=suscripcion.id if suscripcion is not None else None,
    )
    if creado is None:
        return 0, 0
    omitidos = sum(
        _omitir_en_cola(db, p, "atrasado", ahora)
        for p in previos
        if p.estado == "pendiente" and p.id != creado.id
    )
    # Solo los que faltan entre el último que hubo y este: añadir en los ajustes un día más lejano
    # no llena el histórico de avisos que nadie perdió.
    ultimo = min((p.dias for p in previos if p.dias is not None), default=None)
    fin = s.base if dias is not None else s.anualidad.fin
    tipo = s.tipo if dias is not None else "vencimiento"
    for d in perdidos:
        if ultimo is None or d < ultimo:
            omitidos += _anotar_perdido(db, cuenta, s.anualidad, tipo, d, fin, ahora)
    return 1, omitidos


def procesar(
    fabrica: sessionmaker[Session],
    ajustes: Settings,
    ahora: datetime | None = None,
    *,
    a_cualquier_hora: bool = False,
) -> ResultadoAvisos:
    """Crea los avisos que tocan, cada uno en su transacción (FR-017, FR-022). No envía nada.

    `a_cualquier_hora`: al restaurar una copia de noche hay que anotar ya los que tocaban (025).
    """
    ahora = ahora or membresia.ahora_utc()
    resultado = ResultadoAvisos()
    if not (a_cualquier_hora or horario.abierto(ahora)):
        return resultado
    with fabrica() as db:
        area = ajustes_area.leer(db)
        candidatas = _candidatas(db, area, ahora)
    for cuenta_id in candidatas:
        resultado.revisados += 1
        try:
            with fabrica() as db:
                creados, omitidos = _revisar_cuenta(db, cuenta_id, ajustes, area, ahora)
                db.commit()
            resultado.creados += creados
            resultado.omitidos += omitidos
        except Exception as exc:
            # Solo el tipo: el texto de un error de la base puede llevar datos de la persona.
            resultado.errores += 1
            resultado.ultimo_error = type(exc).__name__
            registro.warning("Aviso no creado: cuenta %s, %s", cuenta_id, type(exc).__name__)
    return resultado


# ── Justo antes de enviar (US3, research R7) ─────────────────────────────────────────────────


@dataclass(frozen=True)
class Decision:
    """Seguir (vacía), omitir con un motivo o aplazar hasta un instante."""

    motivo: str | None = None
    hasta: datetime | None = None


def _motivo_del_cobro(db: Session, a: Aviso) -> str | None:
    pago = db.get_one(Pago, a.pago_id)
    if pago.estado != "fallido":
        return "cobro_resuelto"
    s = db.get_one(Suscripcion, a.suscripcion_id)
    if s.situacion != "vigente" or s.cancelar_al_final:
        return "renovacion_desactivada"
    return None


def motivo_para_omitir(db: Session, a: Aviso, cuenta: Cuenta, ahora: datetime) -> str | None:
    """Por qué un aviso en la cola ha dejado de ser cierto, o `None` si lo sigue siendo (FR-012)."""
    if cuenta.estado != "activa" or not cuenta.correo:
        return "cuenta_no_activa"
    if a.tipo == "cobro_fallido":
        return _motivo_del_cobro(db, a)
    if a.tipo not in PROGRAMADOS:
        return None  # es un hecho: no caduca
    if db.get_one(Anualidad, a.anualidad_id).revocada_en is not None:
        return "anualidad_revocada"
    s = situacion(db, cuenta, ahora)
    if s.membresia.estado == "suspendida":
        return "suspendido"
    if s.en_revision:
        return "pago_en_revision"
    if s.anualidad is None or s.anualidad.id != a.anualidad_id:
        return "renovada"
    if a.tipo == "caducada" and s.membresia.inicio_siguiente is not None:
        return "renovada"
    if s.tipo == a.tipo and s.base is not None:
        if a.reenvio:
            return None
        if a.tipo == "caducada":
            return "atrasado" if ahora - s.base > TOPE_CADUCIDAD else None
        tocan = _tocan(ajustes_area.leer(db), s.base, ahora)
        return "atrasado" if any(a.dias is not None and d < a.dias for d in tocan) else None
    if a.tipo == "caducada" or (a.tipo == "vencimiento" and s.tipo == "proximo_cargo"):
        return "renovacion_activada"
    if a.tipo == "proximo_cargo" and s.tipo == "vencimiento":
        return "renovacion_desactivada"
    return "atrasado"  # la fecha de la que avisaba ya ha pasado


def antes_de_enviar(db: Session, correo_id: int, ahora: datetime) -> Decision:
    """Lo que el `worker` debe hacer con un correo ya reclamado. Sin aviso, enviarlo."""
    a = db.scalar(select(Aviso).where(Aviso.correo_id == correo_id))
    if a is None:
        return Decision()
    motivo = motivo_para_omitir(db, a, db.get_one(Cuenta, a.cuenta_id), ahora)
    if motivo is not None:
        return Decision(motivo=motivo)
    if a.tipo in PROGRAMADOS and not a.reenvio and not horario.abierto(ahora):
        return Decision(hasta=horario.siguiente_apertura(ahora))
    return Decision()


def resolver(
    db: Session, correo_id: int, estado: str, ahora: datetime, motivo: str | None = None
) -> None:
    """El aviso acaba como su correo, en la misma transacción."""
    db.execute(
        update(Aviso)
        .where(Aviso.correo_id == correo_id, Aviso.estado == "pendiente")
        .values(estado=estado, motivo_omision=motivo, resuelto_en=ahora)
    )


def omitir_de_cuenta(db: Session, cuenta_id: int, ahora: datetime) -> None:
    """La cuenta se da de baja: nada de lo que quedaba en la cola sale (FR-043)."""
    db.execute(
        update(Aviso)
        .where(Aviso.cuenta_id == cuenta_id, Aviso.estado == "pendiente")
        .values(estado="omitido", motivo_omision="cuenta_no_activa", resuelto_en=ahora)
    )
