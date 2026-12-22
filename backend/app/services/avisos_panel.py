"""Los avisos en el panel: ver, reintentar y reenviar (feature 017 · US6; research R16 y R17).

Aparte de `avisos`, que decide qué toca y qué procede: aquí solo se consulta y se vuelve a pedir.
Las dos acciones bloquean la cuenta antes de mirar nada, así que dos pulsaciones a la vez no mandan
dos correos.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Select, exists, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Aviso, Correo, Cuenta, Pago, Socio
from app.models.avisos import ESTADOS_AVISO, RECORDATORIOS
from app.services import auditoria, avisos, correo, horario, membresia
from app.services.avisos import MOTIVOS_TEXTO, NoProcede
from app.services.cuentas import obtener_cuenta
from app.services.errores import Conflicto, NoEncontrado
from app.services.fechas import MADRID
from app.services.membresia import DatoInvalido

LIMITE_MAX = 100
ULTIMOS = 10
# El mayor plazo que se puede configurar: antes no se recuerda nada, tampoco a mano (R16).
DIAS_REENVIO = 90

AVISO_NO_EXISTE = "El aviso no existe."
SOCIO_NO_EXISTE = "El socio no existe."
NO_FALLIDO = "Este aviso ya no está fallido."
A_LA_COLA = "El aviso vuelve a la cola y saldrá en unos momentos."
A_LA_COLA_DE_DIA = "El aviso vuelve a la cola y saldrá a partir de las 9:00, hora peninsular."
YA_NO_PROCEDE = "No se ha enviado porque ya no procede. {motivo}."
CUENTA_NO_ACTIVA = "La cuenta no está activa: no se le puede enviar ningún aviso."
REENVIO_EN_COLA = "Ya hay un reenvío de este aviso en la cola. Espera a que salga."
NO_PROCEDE_AHORA = "Ese aviso ya no procede."


# ── Listado (FR-025, FR-026) ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class FiltrosAvisos:
    tipo: str | None = None
    socio: int | None = None
    q: str | None = None
    # Días peninsulares en que tocaba, ambos incluidos.
    desde: date | None = None
    hasta: date | None = None


@dataclass(frozen=True)
class FilaAviso:
    aviso: Aviso
    cuenta: Cuenta
    socio: Socio | None
    correo: Correo | None


def _medianoche(dia: date) -> datetime:
    return datetime.combine(dia, time(0), tzinfo=MADRID).astimezone(UTC)


def _condiciones(f: FiltrosAvisos) -> list[ColumnElement[bool]]:
    if f.desde and f.hasta and f.desde > f.hasta:
        raise DatoInvalido(membresia.FECHAS_AL_REVES)
    condiciones: list[ColumnElement[bool]] = []
    if f.tipo:
        condiciones.append(Aviso.tipo == f.tipo)
    if f.socio:
        condiciones.append(Socio.id == f.socio)
    if f.desde:
        condiciones.append(Aviso.debido_en >= _medianoche(f.desde))
    if f.hasta:
        condiciones.append(Aviso.debido_en < _medianoche(f.hasta + timedelta(days=1)))
    texto = (f.q or "").strip().lower()[: membresia.BUSQUEDA_MAX]
    if texto:
        # La misma expresión que el índice trigrama de la 013; `%`, `_` y `\` como texto.
        escapado = texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        persona = func.lower(Cuenta.nombre + " " + Cuenta.apellidos + " " + Cuenta.correo)
        por_texto = persona.like(f"%{escapado}%", escape="\\")
        if texto.isascii() and texto.isdigit() and len(texto) <= membresia.NUMERO_CIFRAS_MAX:
            por_texto = or_(por_texto, Socio.numero == int(texto))
        condiciones.append(por_texto)
    return condiciones


def _con_persona(consulta: Select) -> Select:
    return consulta.join(Cuenta, Cuenta.id == Aviso.cuenta_id).outerjoin(
        Socio, Socio.cuenta_id == Aviso.cuenta_id
    )


def _filas(db: Session, consulta: Select) -> list[FilaAviso]:
    filas = db.execute(consulta.outerjoin(Correo, Correo.id == Aviso.correo_id)).all()
    return [FilaAviso(a, c, s, m) for a, c, s, m in filas]


def listar(
    db: Session,
    filtros: FiltrosAvisos,
    estado: str | None = None,
    limite: int = 25,
    desplazamiento: int = 0,
) -> tuple[list[FilaAviso], dict[str, int]]:
    """Una página y los totales por estado con los demás filtros, para las pestañas (R17).

    En la cola, primero lo que toca antes; en el resto, lo más reciente.
    """
    condiciones = _condiciones(filtros)
    por_estado = db.execute(
        _con_persona(select(Aviso.estado, func.count())).where(*condiciones).group_by(Aviso.estado)
    ).all()
    totales = {e: 0 for e in ESTADOS_AVISO} | {e: n for e, n in por_estado}
    consulta = _con_persona(select(Aviso, Cuenta, Socio, Correo)).where(*condiciones)
    if estado:
        consulta = consulta.where(Aviso.estado == estado)
    orden = (Aviso.debido_en, Aviso.id)
    if estado != "pendiente":
        orden = (Aviso.debido_en.desc(), Aviso.id.desc())
    filas = _filas(db, consulta.order_by(*orden).limit(limite).offset(desplazamiento))
    return filas, totales


def contar(db: Session, estado: str) -> int:
    """El total de una pestaña sin más filtros: el número que enlaza el resumen (SC-008)."""
    return db.scalar(select(func.count()).select_from(Aviso).where(Aviso.estado == estado)) or 0


def _fila(db: Session, aviso_id: int) -> FilaAviso:
    consulta = _con_persona(select(Aviso, Cuenta, Socio, Correo)).where(Aviso.id == aviso_id)
    filas = _filas(db, consulta.execution_options(populate_existing=True))
    if not filas:
        raise NoEncontrado(AVISO_NO_EXISTE)
    return filas[0]


# ── Reintentar un fallido (FR-027) ───────────────────────────────────────────────────────────


def _auditar(db: Session, admin_id: int, accion: str, a: Aviso, socio_id: int | None, **datos):
    entidad, entidad_id = ("socio", socio_id) if socio_id else ("cuenta", a.cuenta_id)
    auditoria.registrar(
        db,
        "administrador",
        admin_id,
        accion,
        entidad,
        entidad_id,
        datos={"aviso_id": a.id, "tipo": a.tipo, **datos},
    )


def _a_la_cola(db: Session, a: Aviso, destinatario: str, plantilla: str, datos: dict[str, Any]):
    """La misma fila de `correos`, a cero y con la dirección de hoy (R9)."""
    fila = db.get(Correo, a.correo_id) if a.correo_id is not None else None
    if fila is None:
        a.correo_id = correo.encolar(db, destinatario, plantilla, datos, cuenta_id=a.cuenta_id)
    else:
        fila.destinatario, fila.plantilla, fila.datos = destinatario, plantilla, datos
        fila.estado, fila.intentos, fila.ultimo_error = "pendiente", 0, None
        fila.disponible_en, fila.reclamado_hasta = func.now(), None
    a.estado, a.resuelto_en = "pendiente", None


def reintentar(
    db: Session, aviso_id: int, admin_id: int, ajustes: Settings, ahora: datetime | None = None
) -> tuple[FilaAviso, str]:
    """Vuelve a la cola con los datos de hoy, o queda omitido si ya no procede. Sin `commit`."""
    ahora = ahora or membresia.ahora_utc()
    cuenta = obtener_cuenta(db, _fila(db, aviso_id).cuenta.id, bloquear=True)
    fila = _fila(db, aviso_id)
    a = fila.aviso
    if a.estado != "fallido":
        raise Conflicto(NO_FALLIDO)
    motivo = avisos.motivo_para_omitir(db, a, cuenta, ahora)
    if motivo is None:
        try:
            plantilla, datos = avisos.construir(db, a, cuenta, ajustes, ahora)
        except NoProcede as exc:
            motivo = exc.motivo
    if motivo is not None:
        a.estado, a.motivo_omision, a.resuelto_en = "omitido", motivo, ahora
        # Su correo deja de contar como fallido en el resumen: ya no hay nada que resolver.
        if fila.correo is not None:
            fila.correo.estado, fila.correo.datos = "cancelado", {}
        mensaje = YA_NO_PROCEDE.format(motivo=MOTIVOS_TEXTO[motivo])
    else:
        _a_la_cola(db, a, cuenta.correo, plantilla, datos)
        espera = a.tipo in avisos.PROGRAMADOS and not a.reenvio and not horario.abierto(ahora)
        mensaje = A_LA_COLA_DE_DIA if espera else A_LA_COLA
    socio_id = fila.socio.id if fila.socio else None
    _auditar(db, admin_id, "aviso.reintentado", a, socio_id, resultado=motivo or "en_cola")
    db.flush()
    return _fila(db, aviso_id), mensaje


# ── Reenviar desde la ficha (FR-028, FR-029) ─────────────────────────────────────────────────


@dataclass(frozen=True)
class Reenviable:
    tipo: str
    dias: int | None = None
    anualidad_id: int | None = None
    pago_id: int | None = None
    suscripcion_id: int | None = None


def _de_la_renovacion(db: Session, s: avisos.Situacion) -> Reenviable | None:
    """Lo último que se le dijo de su renovación automática, si sigue siendo cierto."""
    suscripcion = s.renovacion.suscripcion
    if suscripcion is None:
        return None
    de_esta = Reenviable("", suscripcion_id=suscripcion.id)
    if s.renovacion.estado == "cobro_fallido":
        pago_id = db.scalar(
            select(func.max(Pago.id)).where(
                Pago.suscripcion_id == suscripcion.id, Pago.estado == "fallido"
            )
        )
        return replace(de_esta, tipo="cobro_fallido", pago_id=pago_id) if pago_id else None
    if s.renovacion.estado == "desactivada":
        return replace(de_esta, tipo=avisos.tipo_de_fin(db, suscripcion))
    if s.renovacion.estado == "activa":
        # Solo si se le mandó: quien la contrató pagando recibió la confirmación de la cuota.
        enviado = exists().where(
            Aviso.suscripcion_id == suscripcion.id, Aviso.tipo == "renovacion_activada"
        )
        if db.scalar(select(enviado)):
            return replace(de_esta, tipo="renovacion_activada")
    return None


def reenviables(db: Session, cuenta: Cuenta, ahora: datetime) -> list[Reenviable]:
    """Los avisos que describen la situación de la cuenta ahora mismo, y ninguno más (R16)."""
    if cuenta.estado != "activa" or not cuenta.correo:
        return []
    s = avisos.situacion(db, cuenta, ahora)
    lista = []
    if s.tipo is not None and s.base is not None and s.anualidad is not None:
        dias = horario.dias_hasta(ahora, s.base) if s.tipo in RECORDATORIOS else None
        if dias is None or dias <= DIAS_REENVIO:
            con_cargo = s.tipo == "proximo_cargo" and s.renovacion.suscripcion is not None
            suscripcion_id = s.renovacion.suscripcion.id if con_cargo else None
            lista.append(Reenviable(s.tipo, dias, s.anualidad.id, suscripcion_id=suscripcion_id))
    if s.membresia.estado == "activa" and s.anualidad is not None:
        a = s.anualidad
        lista.append(
            Reenviable(avisos.tipo_confirmacion(db, a), anualidad_id=a.id, pago_id=a.pago_id)
        )
    renovacion = _de_la_renovacion(db, s)
    return [*lista, renovacion] if renovacion is not None else lista


def reenviar(
    db: Session,
    socio_id: int,
    tipo: str,
    admin_id: int,
    ajustes: Settings,
    ahora: datetime | None = None,
) -> Aviso:
    """Crea y encola un reenvío con los datos de hoy, sin tocar los automáticos. Sin `commit`."""
    ahora = ahora or membresia.ahora_utc()
    socio = db.get(Socio, socio_id)
    if socio is None:
        raise NoEncontrado(SOCIO_NO_EXISTE)
    cuenta = obtener_cuenta(db, socio.cuenta_id, bloquear=True)
    if cuenta.estado != "activa":
        raise Conflicto(CUENTA_NO_ACTIVA)
    en_cola = exists().where(
        Aviso.cuenta_id == cuenta.id,
        Aviso.tipo == tipo,
        Aviso.reenvio.is_(True),
        Aviso.estado == "pendiente",
    )
    if db.scalar(select(en_cola)):
        raise Conflicto(REENVIO_EN_COLA)
    elegido = next((r for r in reenviables(db, cuenta, ahora) if r.tipo == tipo), None)
    if elegido is None:
        raise Conflicto(NO_PROCEDE_AHORA)
    creado = avisos.crear(
        db,
        cuenta,
        tipo,
        ajustes,
        clave=None,
        debido=ahora,
        ahora=ahora,
        dias=elegido.dias,
        anualidad_id=elegido.anualidad_id,
        pago_id=elegido.pago_id,
        suscripcion_id=elegido.suscripcion_id,
    )
    if creado is None or creado.estado != "pendiente":
        raise Conflicto(NO_PROCEDE_AHORA)
    _auditar(db, admin_id, "aviso.reenviado", creado, socio.id)
    db.flush()
    return creado


@dataclass(frozen=True)
class AvisosDeSocio:
    ultimos: Sequence[FilaAviso]
    total: int
    reenviables: Sequence[Reenviable]


def de_socio(db: Session, socio: Socio, cuenta: Cuenta, ahora: datetime) -> AvisosDeSocio:
    """El histórico de la ficha: los últimos, cuántos hay y lo que se puede reenviar (US6.4)."""
    filas, totales = listar(db, FiltrosAvisos(socio=socio.id), limite=ULTIMOS)
    return AvisosDeSocio(filas, sum(totales.values()), reenviables(db, cuenta, ahora))
