"""Quedadas: agenda, plazas, edición, cancelación y panel (feature 020, research R4 a R16).

Una sola regla decide qué quedadas existen para cada persona (`visible_sql`) y una sola situación
explica por qué no puede apuntarse (`situacion_de`). El recuento de plazas se cuenta siempre: no se
guarda.

Orden de bloqueo: cuenta → quedada → inscripción o archivo (R7). La cuenta, con `FOR KEY SHARE`: es
lo que toma la clave foránea de una inscripción o de un correo, y no estorba a otras altas. Como en
`membresia`, las operaciones no hacen `commit`: lo hace la ruta.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, and_, false, func, or_, select, true, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import ArchivoPrivado, Cuenta, InscripcionQuedada, Quedada, Ruta
from app.services import archivos_privados, auditoria, correo, designaciones, membresia
from app.services.auditoria import Actor
from app.services.carnets import titular
from app.services.cuentas import enlace
from app.services.errores import Conflicto, NoEncontrado
from app.services.fechas import a_iso
from app.services.membresia import DatoInvalido, ahora_utc, con_bloqueo, validar_motivo

LIMITE_MAX = 100
ENTIDAD = "quedada"
RECURSO = "quedada"
# Quién consta como responsable cuando el organizador se da de baja (R15).
LA_ASOCIACION = "Trail Peñasagra"
CUENTA_DE_BAJA = "Cuenta dada de baja"
SITUACIONES_PANEL = ("proximas", "pasadas", "canceladas", "sin_organizador", "todas")

NO_EXISTE = "La quedada no existe."
SOLO_SOCIOS = "Para apuntarte necesitas una membresía activa."
CANCELADA = "Esta quedada está cancelada."
REALIZADA = "Esta quedada ya ha salido."
CERRADA = "El plazo para apuntarse ha terminado."
COMPLETA = "La quedada está completa: no quedan plazas."
MOTIVOS = {"cancelada": CANCELADA, "realizada": REALIZADA, "cerrada": CERRADA, "completa": COMPLETA}
SALIDA_PASADA = "Revisa el campo «fecha y hora de salida»: tiene que ser posterior a este momento."
LIMITE_TARDE = "Revisa el campo «límite de inscripción»: no puede ser posterior a la salida."
LIMITE_PASADO = "Revisa el campo «límite de inscripción»: tiene que ser posterior a este momento."
RUTA_NO_DISPONIBLE = (
    "Revisa el campo «ruta de la biblioteca»: ya no está disponible. Elige otra o quítala."
)
PLAZA_NO_EXISTE = "La inscripción no existe."
PLAZA_LIBRE = "Esa plaza ya no está confirmada. Recarga la página."


class CuentaNoActiva(Exception):
    """La cuenta se dio de baja o se suspendió mientras lo pedía: la ruta responde 401."""


class SoloSocios(Exception):
    """Solo se apuntan los socios, también si la quedada está abierta a cuentas: 403 (FR-012)."""


class SinDesignacion(Exception):
    """Se revocó la designación mientras creaba la quedada: la ruta responde 403."""


@dataclass(frozen=True)
class DatosQuedada:
    """Todo lo que se escribe en el formulario, ya validado campo a campo."""

    titulo: str
    descripcion: str
    inicio: datetime
    limite_inscripcion: datetime | None
    punto_encuentro: str
    responsable: str
    recorrido: str
    distancia_km: Decimal
    desnivel_m: int
    dificultad: str
    ritmo: str
    recomendaciones: str
    aforo: int | None
    audiencia: str
    gpx_id: int | None
    # De qué ruta de la biblioteca partió. Solo un enlace: los datos son de la quedada (021, R7).
    ruta_id: int | None = None


CAMPOS = tuple(DatosQuedada.__dataclass_fields__)


@dataclass(frozen=True)
class Quien:
    """Lo que hace falta saber de una persona para decidir qué ve. Una vez por petición (R4)."""

    cuenta_id: int
    socio: bool
    organizador: bool

    @property
    def ve_biblioteca(self) -> bool:
        """La biblioteca de rutas es de los socios y de quienes organizan (021, decisión P35)."""
        return self.socio or self.organizador

    def organiza(self, quedada: Quedada) -> bool:
        return self.organizador and quedada.organizador_id == self.cuenta_id


@dataclass(frozen=True)
class MiPlaza:
    apuntado: bool
    inscritos: int
    aforo: int | None
    situacion: str
    motivo_no: str | None
    puede_apuntarse: bool
    puede_cancelar: bool


@dataclass(frozen=True)
class FilaAgenda:
    quedada: Quedada
    inscritos: int
    situacion: str
    apuntado: bool
    organizo: bool


@dataclass(frozen=True)
class Ficha:
    quedada: Quedada
    plaza: MiPlaza
    organizo: bool
    # Nombres y track: por la audiencia o por organizarla, no por tener plaza (FR-008).
    ve_inscritos: bool
    gpx: ArchivoPrivado | None
    ruta: Ruta | None
    editable: bool


@dataclass(frozen=True)
class Nombres:
    inscritos: int
    nombres: Sequence[str]
    con_nombre: int


@dataclass(frozen=True)
class Participante:
    inscripcion: InscripcionQuedada
    nombre: str


@dataclass(frozen=True)
class Organizador:
    cuenta_id: int
    nombre: str
    vigente: bool


@dataclass(frozen=True)
class FilaPanel:
    quedada: Quedada
    inscritos: int
    situacion: str
    organizador: Organizador | None


@dataclass(frozen=True)
class FichaPanel(FilaPanel):
    gpx: ArchivoPrivado | None
    ruta: Ruta | None
    editable: bool


# ── Reglas (R4 y R8) ─────────────────────────────────────────────────────────────────────────


def quien(db: Session, cuenta_id: int, ahora: datetime) -> Quien:
    return Quien(
        cuenta_id,
        membresia.socio_vigente(db, cuenta_id, ahora),
        designaciones.vigente(db, cuenta_id),
    )


def _con_permiso_sql(q: Quien) -> ColumnElement[bool]:
    """Por la audiencia o por organizarla: ve también los nombres y el track (FR-007, FR-008)."""
    por_audiencia = true() if q.socio else Quedada.audiencia == "cuentas"
    organiza = Quedada.organizador_id == q.cuenta_id if q.organizador else false()
    return or_(por_audiencia, organiza)


def _con_plaza_sql(cuenta_id: int) -> ColumnElement[bool]:
    return (
        select(InscripcionQuedada.id)
        .where(
            InscripcionQuedada.quedada_id == Quedada.id,
            InscripcionQuedada.cuenta_id == cuenta_id,
            InscripcionQuedada.estado == "confirmada",
        )
        .correlate(Quedada)
        .exists()
    )


def visible_sql(q: Quien) -> ColumnElement[bool]:
    """Qué quedadas existen para esta persona. La única regla: agenda, ficha y altas (R4)."""
    return or_(_con_permiso_sql(q), _con_plaza_sql(q.cuenta_id))


def _cumple(db: Session, quedada_id: int, condicion: ColumnElement[bool]) -> bool:
    return db.scalar(select(Quedada.id).where(Quedada.id == quedada_id, condicion)) is not None


def situacion_de(quedada: Quedada, inscritos: int, ahora: datetime) -> str:
    """La primera que se cumpla. En el instante exacto del límite ya no se admite (FR-015)."""
    if quedada.estado == "cancelada":
        return "cancelada"
    if ahora >= quedada.inicio:
        return "realizada"
    if ahora >= (quedada.limite_inscripcion or quedada.inicio):
        return "cerrada"
    if quedada.aforo is not None and inscritos >= quedada.aforo:
        return "completa"
    return "abierta"


def _editable(quedada: Quedada, ahora: datetime) -> bool:
    return quedada.estado == "publicada" and ahora < quedada.inicio


def _plaza(
    quedada: Quedada, inscritos: int, apuntado: bool, socio: bool, ahora: datetime
) -> MiPlaza:
    ahora_esta = situacion_de(quedada, inscritos, ahora)
    motivo = None
    if not apuntado:
        motivo = ahora_esta if ahora_esta != "abierta" else None if socio else "solo_socios"
    return MiPlaza(
        apuntado=apuntado,
        inscritos=inscritos,
        aforo=quedada.aforo,
        situacion=ahora_esta,
        motivo_no=motivo,
        puede_apuntarse=not apuntado and motivo is None,
        puede_cancelar=apuntado and _editable(quedada, ahora),
    )


def _recuentos(db: Session, ids: Sequence[int]) -> dict[int, int]:
    """Plazas confirmadas de cada quedada, en una consulta (R19)."""
    filas = db.execute(
        select(InscripcionQuedada.quedada_id, func.count())
        .where(InscripcionQuedada.quedada_id.in_(ids), InscripcionQuedada.estado == "confirmada")
        .group_by(InscripcionQuedada.quedada_id)
    ).all()
    return {i: n for i, n in filas}


def _inscritos(db: Session, quedada_id: int) -> int:
    return _recuentos(db, [quedada_id]).get(quedada_id, 0)


def _mi_inscripcion(db: Session, quedada_id: int, cuenta_id: int) -> InscripcionQuedada | None:
    return db.scalar(
        select(InscripcionQuedada).where(
            InscripcionQuedada.quedada_id == quedada_id,
            InscripcionQuedada.cuenta_id == cuenta_id,
        )
    )


def _apuntada(inscripcion: InscripcionQuedada | None) -> bool:
    return inscripcion is not None and inscripcion.estado == "confirmada"


# ── Agenda y ficha (US3) ─────────────────────────────────────────────────────────────────────


def agenda(
    db: Session, cuenta_id: int, *, pasadas: bool, limite: int = 25, desplazamiento: int = 0
) -> tuple[Quien, list[FilaAgenda], int]:
    """Próximas, la más cercana primero, o pasadas, la más reciente primero (FR-006)."""
    ahora = ahora_utc()
    q = quien(db, cuenta_id, ahora)
    cuando = Quedada.inicio <= ahora if pasadas else Quedada.inicio > ahora
    condiciones = (visible_sql(q), cuando)
    total = db.scalar(select(func.count()).select_from(Quedada).where(*condiciones)) or 0
    orden = (Quedada.inicio.desc(), Quedada.id.desc()) if pasadas else (Quedada.inicio, Quedada.id)
    filas = db.execute(
        select(Quedada, _con_plaza_sql(cuenta_id))
        .where(*condiciones)
        .order_by(*orden)
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    inscritos = _recuentos(db, [quedada.id for quedada, _ in filas])
    return (
        q,
        [
            FilaAgenda(
                quedada,
                inscritos.get(quedada.id, 0),
                situacion_de(quedada, inscritos.get(quedada.id, 0), ahora),
                apuntado,
                q.organiza(quedada),
            )
            for quedada, apuntado in filas
        ],
        total,
    )


def _track(db: Session, quedada: Quedada) -> ArchivoPrivado | None:
    if quedada.gpx_id is None:
        return None
    return archivos_privados.obtener(db, quedada.gpx_id)


def _ruta(db: Session, quedada: Quedada) -> Ruta | None:
    return None if quedada.ruta_id is None else db.get(Ruta, quedada.ruta_id)


def _ruta_visible(db: Session, quedada: Quedada, q: Quien, organizo: bool) -> Ruta | None:
    """Quien la organiza la ve siempre, para no perderla al guardar.

    Los demás, solo si pueden abrirla: a quien no ve la biblioteca no se le cuenta ni su título
    (021, FR-028).
    """
    ruta = _ruta(db, quedada)
    if ruta is None or organizo:
        return ruta
    return ruta if ruta.estado == "publicada" and q.ve_biblioteca else None


def ficha(db: Session, cuenta_id: int, quedada_id: int) -> Ficha:
    ahora = ahora_utc()
    q = quien(db, cuenta_id, ahora)
    fila = db.execute(
        select(Quedada, _con_permiso_sql(q)).where(Quedada.id == quedada_id, visible_sql(q))
    ).first()
    if fila is None:
        raise NoEncontrado(NO_EXISTE)
    quedada, con_permiso = fila
    apuntado = _apuntada(_mi_inscripcion(db, quedada_id, cuenta_id))
    descargable = con_permiso and quedada.estado == "publicada"
    organizo = q.organiza(quedada)
    return Ficha(
        quedada=quedada,
        plaza=_plaza(quedada, _inscritos(db, quedada_id), apuntado, q.socio, ahora),
        organizo=organizo,
        ve_inscritos=con_permiso,
        gpx=_track(db, quedada) if descargable else None,
        ruta=_ruta_visible(db, quedada, q, organizo),
        editable=organizo and _editable(quedada, ahora),
    )


def puede_descargar(db: Session, archivo: ArchivoPrivado, cuenta_id: int) -> bool:
    """Se pregunta en cada descarga (FR-042). Los dos enlaces tienen que coincidir (R2)."""
    q = quien(db, cuenta_id, ahora_utc())
    return archivo.recurso_id is not None and _cumple(
        db,
        archivo.recurso_id,
        and_(Quedada.gpx_id == archivo.id, Quedada.estado == "publicada", _con_permiso_sql(q)),
    )


# ── Plazas (US4, R6 y R7) ────────────────────────────────────────────────────────────────────


def bloquear_cuenta(db: Session, cuenta_id: int) -> str | None:
    """El estado de la cuenta, que no puede cambiar hasta el final: la baja y la suspensión esperan.

    `FOR KEY SHARE`: compatible consigo mismo y con lo que toma una clave foránea (R7).
    """
    return db.scalar(
        select(Cuenta.estado)
        .where(Cuenta.id == cuenta_id)
        .with_for_update(read=True, key_share=True)
    )


def _bloquear_quedada(db: Session, quedada_id: int) -> Quedada:
    quedada = db.scalar(con_bloqueo(select(Quedada).where(Quedada.id == quedada_id)))
    if quedada is None:
        raise NoEncontrado(NO_EXISTE)
    return quedada


def _para_mi_plaza(
    db: Session, cuenta_id: int, quedada_id: int
) -> tuple[Quedada, InscripcionQuedada | None, Quien, datetime]:
    if bloquear_cuenta(db, cuenta_id) != "activa":
        raise CuentaNoActiva
    quedada = _bloquear_quedada(db, quedada_id)
    # La hora se toma con el bloqueo: quien esperó en la cola no entra con la de su llegada (R6).
    ahora = ahora_utc()
    return (
        quedada,
        _mi_inscripcion(db, quedada_id, cuenta_id),
        quien(db, cuenta_id, ahora),
        ahora,
    )


def apuntar(db: Session, cuenta_id: int, quedada_id: int) -> MiPlaza:
    """La última plaza es de una sola persona: la quedada está bloqueada mientras se cuenta."""
    quedada, mia, q, ahora = _para_mi_plaza(db, cuenta_id, quedada_id)
    if not _cumple(db, quedada_id, visible_sql(q)):
        raise NoEncontrado(NO_EXISTE)
    inscritos = _inscritos(db, quedada_id)
    plaza = _plaza(quedada, inscritos, _apuntada(mia), q.socio, ahora)
    if plaza.apuntado:
        return plaza
    if plaza.motivo_no == "solo_socios":
        raise SoloSocios(SOLO_SOCIOS)
    if plaza.motivo_no is not None:
        raise Conflicto(MOTIVOS[plaza.motivo_no])
    if mia is None:
        db.add(InscripcionQuedada(quedada_id=quedada_id, cuenta_id=cuenta_id, creada_en=ahora))
    else:
        mia.estado, mia.creada_en, mia.cancelada_en = "confirmada", ahora, None
    db.flush()
    return _plaza(quedada, inscritos + 1, True, q.socio, ahora)


def dejar(db: Session, cuenta_id: int, quedada_id: int) -> MiPlaza:
    """Cancela la plaza propia, también la de un antiguo socio (FR-017)."""
    quedada, mia, q, ahora = _para_mi_plaza(db, cuenta_id, quedada_id)
    # Quien la canceló puede haber dejado de verla: repetir la orden no da error (FR-014).
    if mia is None and not _cumple(db, quedada_id, visible_sql(q)):
        raise NoEncontrado(NO_EXISTE)
    if _apuntada(mia):
        if not _editable(quedada, ahora):
            raise Conflicto(CANCELADA if quedada.estado == "cancelada" else REALIZADA)
        mia.estado, mia.cancelada_en = "cancelada", ahora
        db.flush()
    return _plaza(quedada, _inscritos(db, quedada_id), False, q.socio, ahora)


# ── Crear, editar y cancelar (US2, US6 y US9) ────────────────────────────────────────────────


def _auditar(
    db: Session,
    actor: Actor,
    accion: str,
    quedada_id: int,
    motivo: str | None = None,
    **datos: Any,
) -> None:
    auditoria.registrar(
        db, actor.tipo, actor.id, f"quedada.{accion}", ENTIDAD, quedada_id, motivo, datos
    )


def crear(db: Session, actor: Actor, datos: DatosQuedada) -> Quedada:
    """Se publica al guardarla (FR-020). La del panel no tiene organizador (FR-036)."""
    organizador_id = actor.id if actor.tipo == "cuenta" else None
    if organizador_id is not None:
        bloquear_cuenta(db, organizador_id)
        if not designaciones.vigente(db, organizador_id):
            raise SinDesignacion(designaciones.SIN_DESIGNACION)
    ahora = ahora_utc()
    _comprobar_fechas(datos, ahora)
    if datos.limite_inscripcion is not None and datos.limite_inscripcion <= ahora:
        raise DatoInvalido(LIMITE_PASADO)
    _comprobar_ruta(db, datos.ruta_id)
    quedada = Quedada(organizador_id=organizador_id, **_valores(datos))
    db.add(quedada)
    db.flush()
    if datos.gpx_id is not None:
        _poner_track(db, quedada, datos.gpx_id, actor)
    _auditar(db, actor, "creada", quedada.id)
    db.flush()
    return quedada


def _valores(datos: DatosQuedada) -> dict[str, Any]:
    """Todo menos el track, que solo se enlaza después de comprobar de quién es."""
    return {campo: getattr(datos, campo) for campo in CAMPOS if campo != "gpx_id"}


def _comprobar_fechas(datos: DatosQuedada, ahora: datetime) -> None:
    if datos.inicio <= ahora:
        raise DatoInvalido(SALIDA_PASADA)
    if datos.limite_inscripcion is not None and datos.limite_inscripcion > datos.inicio:
        raise DatoInvalido(LIMITE_TARDE)


def _comprobar_ruta(db: Session, ruta_id: int | None) -> None:
    """Solo se elige una publicada. La que ya tenía se conserva aunque se retire (021, FR-019)."""
    if ruta_id is not None and not db.scalar(
        select(Ruta.id).where(Ruta.id == ruta_id, Ruta.estado == "publicada")
    ):
        raise DatoInvalido(RUTA_NO_DISPONIBLE)


def _poner_track(db: Session, quedada: Quedada, archivo_id: int, actor: Actor) -> None:
    archivos_privados.adjuntar(db, archivo_id, RECURSO, quedada.id, actor)
    quedada.gpx_id = archivo_id


def _para_gestionar(db: Session, actor: Actor, quedada_id: int) -> tuple[Quedada, datetime]:
    """La quedada, bloqueada, si quien lo pide la organiza o es la administración (FR-019).

    Antes se bloquea la cuenta de su organizador, sea quien sea el actor: así una baja o una
    revocación llegan antes o después, nunca en medio (R7). `organizador_id` no cambia nunca.
    """
    organizador_id = db.scalar(select(Quedada.organizador_id).where(Quedada.id == quedada_id))
    if organizador_id is not None:
        bloquear_cuenta(db, organizador_id)
    if actor.tipo == "cuenta" and (
        organizador_id != actor.id or not designaciones.vigente(db, actor.id)
    ):
        raise NoEncontrado(NO_EXISTE)
    return _bloquear_quedada(db, quedada_id), ahora_utc()


def _exigir_editable(quedada: Quedada, version: int, ahora: datetime) -> None:
    if quedada.estado == "cancelada":
        raise Conflicto(CANCELADA)
    if ahora >= quedada.inicio:
        raise Conflicto(REALIZADA)
    if quedada.version != version:
        raise Conflicto()


def _aforo_corto(inscritos: int) -> str:
    if inscritos == 1:
        return "Hay 1 persona apuntada: tiene que haber al menos 1 plaza."
    return f"Hay {inscritos} personas apuntadas: tiene que haber al menos {inscritos} plazas."


def editar(
    db: Session, actor: Actor, quedada_id: int, version: int, datos: DatosQuedada
) -> int | None:
    """Conserva las plazas y no avisa a nadie (FR-024).

    Devuelve el track que ya no se usa, si lo hay: la ruta lo borra tras confirmar (R3).
    """
    quedada, ahora = _para_gestionar(db, actor, quedada_id)
    _exigir_editable(quedada, version, ahora)
    _comprobar_fechas(datos, ahora)
    if datos.aforo is not None:
        inscritos = _inscritos(db, quedada_id)
        if datos.aforo < inscritos:
            raise Conflicto(_aforo_corto(inscritos))
    cambios = [campo for campo in CAMPOS if getattr(datos, campo) != getattr(quedada, campo)]
    if not cambios:
        return None
    if "ruta_id" in cambios:
        _comprobar_ruta(db, datos.ruta_id)
    for campo, valor in _valores(datos).items():
        setattr(quedada, campo, valor)
    sobrante = None
    if "gpx_id" in cambios:
        sobrante = quedada.gpx_id
        if datos.gpx_id is None:
            quedada.gpx_id = None
        else:
            _poner_track(db, quedada, datos.gpx_id, actor)
        if sobrante is not None:
            archivos_privados.soltar(db, sobrante)
    quedada.version += 1
    _auditar(db, actor, "editada", quedada_id, campos=cambios)
    db.flush()
    return sobrante


def cancelar(
    db: Session, s: Settings, actor: Actor, quedada_id: int, version: int, motivo: str
) -> None:
    """Conserva el listado, cierra las altas y prepara un correo por plaza (FR-032 a FR-034)."""
    motivo_n = validar_motivo(motivo)
    quedada, ahora = _para_gestionar(db, actor, quedada_id)
    _exigir_editable(quedada, version, ahora)
    quedada.estado = "cancelada"
    quedada.motivo_cancelacion = motivo_n
    quedada.cancelada_en = ahora
    quedada.version += 1
    _auditar(db, actor, "cancelada", quedada_id, motivo_n)
    # Con las cuentas bloqueadas: si alguna se está dando de baja, se espera y ya no entra. Leer
    # antes su dirección dejaría en la cola un correo que la baja no llegó a cancelar.
    apuntadas = db.execute(
        select(Cuenta.id, Cuenta.correo, Cuenta.nombre)
        .join(InscripcionQuedada, InscripcionQuedada.cuenta_id == Cuenta.id)
        .where(
            InscripcionQuedada.quedada_id == quedada_id,
            InscripcionQuedada.estado == "confirmada",
            Cuenta.estado != "baja",
        )
        .order_by(Cuenta.id)
        .with_for_update(read=True, key_share=True, of=Cuenta)
    ).all()
    for cuenta_id, direccion, nombre in apuntadas:
        correo.encolar(
            db,
            direccion,
            "quedada_cancelada",
            {
                "nombre": nombre,
                "titulo": quedada.titulo,
                "inicio": a_iso(quedada.inicio),
                "motivo": motivo_n,
                "quedada": enlace(s, f"entrenamientos/{quedada_id}"),
                "area": enlace(s, ""),
            },
            cuenta_id=cuenta_id,
            clave_unica=f"quedada:{quedada_id}:cancelada:{cuenta_id}",
        )
    db.flush()


# ── Quién va (US6 y US7) ─────────────────────────────────────────────────────────────────────


def nombres(
    db: Session, cuenta_id: int, quedada_id: int, *, limite: int = 25, desplazamiento: int = 0
) -> Nombres:
    """Cuántos van y, abreviados, solo quienes aceptan figurar (FR-029, FR-031).

    El filtro va en la consulta: el nombre de quien no ha consentido no sale de la base.
    """
    q = quien(db, cuenta_id, ahora_utc())
    if not _cumple(db, quedada_id, _con_permiso_sql(q)):
        raise NoEncontrado(NO_EXISTE)
    total, con_nombre = db.execute(
        select(func.count(), func.count().filter(Cuenta.visible_en_listados))
        .select_from(InscripcionQuedada)
        .join(Cuenta, Cuenta.id == InscripcionQuedada.cuenta_id)
        .where(
            InscripcionQuedada.quedada_id == quedada_id, InscripcionQuedada.estado == "confirmada"
        )
    ).one()
    filas = db.execute(
        select(Cuenta.nombre, Cuenta.apellidos)
        .join(InscripcionQuedada, InscripcionQuedada.cuenta_id == Cuenta.id)
        .where(
            InscripcionQuedada.quedada_id == quedada_id,
            InscripcionQuedada.estado == "confirmada",
            Cuenta.visible_en_listados,
        )
        .order_by(InscripcionQuedada.creada_en, InscripcionQuedada.id)
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    return Nombres(total, [titular(nombre, apellidos) for nombre, apellidos in filas], con_nombre)


def nombre_completo(nombre: str, apellidos: str) -> str:
    return f"{nombre} {apellidos}".strip() or CUENTA_DE_BAJA


def participantes(
    db: Session, actor: Actor, quedada_id: int, *, limite: int = 25, desplazamiento: int = 0
) -> tuple[list[Participante], int, int]:
    """El listado operativo, con las plazas canceladas al final: filas, confirmadas y total.

    Solo para quien la organiza y la administración. Sin correo ni teléfono (FR-030).
    """
    organizador_id = db.execute(
        select(Quedada.organizador_id).where(Quedada.id == quedada_id)
    ).first()
    ajena = actor.tipo == "cuenta" and (
        organizador_id is None
        or organizador_id[0] != actor.id
        or not designaciones.vigente(db, actor.id)
    )
    if organizador_id is None or ajena:
        raise NoEncontrado(NO_EXISTE)
    total = db.scalar(
        select(func.count())
        .select_from(InscripcionQuedada)
        .where(InscripcionQuedada.quedada_id == quedada_id)
    )
    filas = db.execute(
        select(InscripcionQuedada, Cuenta.nombre, Cuenta.apellidos)
        .join(Cuenta, Cuenta.id == InscripcionQuedada.cuenta_id)
        .where(InscripcionQuedada.quedada_id == quedada_id)
        .order_by(
            InscripcionQuedada.estado.desc(),  # confirmada, cancelada
            InscripcionQuedada.creada_en,
            InscripcionQuedada.id,
        )
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    return (
        [Participante(i, nombre_completo(nombre, apellidos)) for i, nombre, apellidos in filas],
        _inscritos(db, quedada_id),
        total or 0,
    )


# ── Panel (US10, R16) ────────────────────────────────────────────────────────────────────────


def _condiciones(situacion: str, ahora: datetime) -> list[ColumnElement[bool]]:
    """Próximas, pasadas y canceladas no se solapan y suman todas (SC-010)."""
    publicada = Quedada.estado == "publicada"
    if situacion == "todas":
        return []
    if situacion == "canceladas":
        return [~publicada]
    if situacion == "pasadas":
        return [publicada, Quedada.inicio <= ahora]
    proximas = [publicada, Quedada.inicio > ahora]
    if situacion == "sin_organizador":
        # Las que creó el panel no tienen organizador ni lo esperan.
        return [
            *proximas,
            Quedada.organizador_id.is_not(None),
            ~designaciones.vigente_sql(Quedada.organizador_id),
        ]
    return proximas


def contar(db: Session, situacion: str, ahora: datetime | None = None) -> int:
    """El total del listado con ese filtro, para el resumen (FR-039)."""
    condiciones = _condiciones(situacion, ahora or ahora_utc())
    return db.scalar(select(func.count()).select_from(Quedada).where(*condiciones)) or 0


def _organizador(quedada: Quedada, cuenta: Cuenta | None, vigente: bool) -> Organizador | None:
    if quedada.organizador_id is None or cuenta is None:
        return None
    return Organizador(cuenta.id, nombre_completo(cuenta.nombre, cuenta.apellidos), vigente)


def _con_organizador():
    return select(Quedada, Cuenta, designaciones.vigente_sql(Quedada.organizador_id)).outerjoin(
        Cuenta, Cuenta.id == Quedada.organizador_id
    )


def listar_panel(
    db: Session,
    *,
    situacion: str = "proximas",
    q: str | None = None,
    limite: int = 25,
    desplazamiento: int = 0,
) -> tuple[list[FilaPanel], int]:
    ahora = ahora_utc()
    condiciones = _condiciones(situacion, ahora)
    texto = (q or "").strip().lower()
    if texto:
        donde = Quedada.titulo + " " + Quedada.punto_encuentro + " " + Quedada.responsable
        condiciones.append(func.lower(donde).contains(texto, autoescape=True))
    total = db.scalar(select(func.count()).select_from(Quedada).where(*condiciones)) or 0
    if situacion in ("proximas", "sin_organizador"):
        orden = (Quedada.inicio, Quedada.id)
    else:
        orden = (Quedada.inicio.desc(), Quedada.id.desc())
    filas = db.execute(
        _con_organizador().where(*condiciones).order_by(*orden).limit(limite).offset(desplazamiento)
    ).all()
    inscritos = _recuentos(db, [quedada.id for quedada, _, _ in filas])
    return [
        FilaPanel(
            quedada,
            inscritos.get(quedada.id, 0),
            situacion_de(quedada, inscritos.get(quedada.id, 0), ahora),
            _organizador(quedada, cuenta, vigente),
        )
        for quedada, cuenta, vigente in filas
    ], total


def ficha_panel(db: Session, quedada_id: int) -> FichaPanel:
    ahora = ahora_utc()
    fila = db.execute(_con_organizador().where(Quedada.id == quedada_id)).first()
    if fila is None:
        raise NoEncontrado(NO_EXISTE)
    quedada, cuenta, vigente = fila
    inscritos = _inscritos(db, quedada_id)
    return FichaPanel(
        quedada,
        inscritos,
        situacion_de(quedada, inscritos, ahora),
        _organizador(quedada, cuenta, vigente),
        _track(db, quedada),
        _ruta(db, quedada),
        _editable(quedada, ahora),
    )


def liberar(db: Session, admin_id: int, quedada_id: int, inscripcion_id: int, motivo: str) -> None:
    """Libera la plaza de quien no puede hacerlo, como una cuenta suspendida (FR-037)."""
    motivo_n = validar_motivo(motivo)
    quedada = _bloquear_quedada(db, quedada_id)
    ahora = ahora_utc()
    inscripcion = db.scalar(
        con_bloqueo(
            select(InscripcionQuedada).where(
                InscripcionQuedada.id == inscripcion_id,
                InscripcionQuedada.quedada_id == quedada_id,
            )
        )
    )
    if inscripcion is None:
        raise NoEncontrado(PLAZA_NO_EXISTE)
    if not _editable(quedada, ahora):
        raise Conflicto(CANCELADA if quedada.estado == "cancelada" else REALIZADA)
    if inscripcion.estado != "confirmada":
        raise Conflicto(PLAZA_LIBRE)
    inscripcion.estado = "cancelada"
    inscripcion.cancelada_en = ahora
    _auditar(
        db,
        Actor("administrador", admin_id),
        "plaza_liberada",
        quedada_id,
        motivo_n,
        inscripcion=inscripcion_id,
    )
    db.flush()


# ── Baja de la cuenta (R15) ──────────────────────────────────────────────────────────────────


def por_baja(db: Session, cuenta_id: int, ahora: datetime) -> None:
    """Quien llama ya tiene la cuenta bloqueada con `FOR UPDATE` (R7).

    Las plazas de quedadas próximas quedan libres; las demás inscripciones se conservan, ya sin
    nombre. Sus quedadas siguen en pie, con la asociación como responsable, y suben de versión:
    quien tuviera el formulario abierto no puede volver a guardar el nombre.
    """
    designaciones.cerrar_por_baja(db, cuenta_id, ahora)
    db.execute(
        update(Quedada)
        .where(Quedada.organizador_id == cuenta_id)
        .values(responsable=LA_ASOCIACION, version=Quedada.version + 1)
    )
    proximas = select(Quedada.id).where(Quedada.estado == "publicada", Quedada.inicio > ahora)
    db.execute(
        update(InscripcionQuedada)
        .where(
            InscripcionQuedada.cuenta_id == cuenta_id,
            InscripcionQuedada.estado == "confirmada",
            InscripcionQuedada.quedada_id.in_(proximas),
        )
        .values(estado="cancelada", cancelada_en=ahora)
    )
