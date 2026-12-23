"""Biblioteca de rutas: permiso, catálogo, edición, retirada y track (feature 021, research.md).

La ven los socios vigentes y los organizadores (P35): lo decide `Quien.ve_biblioteca`, y lo usan
el catálogo, la ficha, la descarga y el enlace desde una quedada. Una ruta retirada solo existe
para su autor y para la administración (FR-005).

Una quedada que parte de una ruta no comparte nada con ella: los datos los copia el formulario y el
track, `copiar_track`, en un archivo nuevo (R1). Nada de aquí toca una quedada.

Orden de bloqueo: cuenta → ruta → archivo (R8). Como en `quedadas`, las operaciones no hacen
`commit`: lo hace la ruta de la API. La excepción es `copiar_track`, igual que una subida.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, and_, collate, false, func, or_, select
from sqlalchemy.orm import Session

from app.models import ArchivoPrivado, Cuenta, Quedada, Ruta
from app.services import archivos_privados, auditoria, designaciones, quedadas
from app.services.auditoria import Actor
from app.services.carnets import titular
from app.services.errores import Conflicto, NoEncontrado
from app.services.membresia import ahora_utc, con_bloqueo
from app.services.quedadas import Quien, SinDesignacion, bloquear_cuenta, nombre_completo, quien
from app.storage import Almacenamiento

LIMITE_MAX = 100
ENTIDAD = "ruta"
RECURSO = "ruta"
QUEDADAS_MAX = 10
ORGANIZACION = "Organización"

NO_EXISTE = "La ruta no existe."
SIN_BIBLIOTECA = "La biblioteca de rutas es para los socios con la cuota al día."
SIN_TRACK = "Esta ruta no tiene track, o ya no está disponible. Vuelve a elegirla."
YA_RETIRADA = "Esta ruta ya está retirada. Recarga la página."
YA_PUBLICADA = "Esta ruta ya está publicada. Recarga la página."

ESTADOS_PANEL = ("publicadas", "retiradas", "todas")
# Los tramos no se solapan: 10 km está en el primero y 20, en el segundo (R10).
TRAMOS: dict[str, ColumnElement[bool]] = {
    "hasta-10": Ruta.distancia_km <= 10,
    "10-20": and_(Ruta.distancia_km > 10, Ruta.distancia_km <= 20),
    "mas-20": Ruta.distancia_km > 20,
}
# La base ordena por códigos («Ándara» tras «Zarzosa»); las reglas del español las trae ICU (R9).
ALFABETICO = (collate(Ruta.titulo, "es-x-icu"), Ruta.id)


class SinBiblioteca(Exception):
    """Ni socio vigente ni organizador: 403, exista o no la ruta (FR-002)."""


@dataclass(frozen=True)
class DatosRuta:
    """Todo lo que se escribe en el formulario, ya validado campo a campo."""

    titulo: str
    descripcion: str
    punto_salida: str
    distancia_km: Decimal
    desnivel_m: int
    dificultad: str
    wikiloc_url: str | None
    gpx_id: int | None


CAMPOS = tuple(DatosRuta.__dataclass_fields__)


@dataclass(frozen=True)
class Proximas:
    """Quedadas que la usan: las primeras y cuántas hay en total (FR-029)."""

    primeras: Sequence[Quedada]
    total: int


@dataclass(frozen=True)
class Ficha:
    ruta: Ruta
    autor: str
    gpx: ArchivoPrivado | None
    quedadas: Proximas
    editable: bool
    organizador: bool


@dataclass(frozen=True)
class Autor:
    cuenta_id: int
    nombre: str
    vigente: bool


@dataclass(frozen=True)
class FilaPanel:
    ruta: Ruta
    # Nulo: la creó la administración.
    autor: Autor | None


@dataclass(frozen=True)
class FichaPanel(FilaPanel):
    gpx: ArchivoPrivado | None
    quedadas: Proximas


# ── Quién ve qué (R2) ────────────────────────────────────────────────────────────────────────


def _es_suya_sql(q: Quien) -> ColumnElement[bool]:
    return Ruta.autor_cuenta_id == q.cuenta_id if q.organizador else false()


def _visible_sql(q: Quien) -> ColumnElement[bool]:
    """Qué rutas existen para esta persona. La única regla: ficha y descarga."""
    if not q.ve_biblioteca:
        return false()
    return or_(Ruta.estado == "publicada", _es_suya_sql(q))


def _exigir_biblioteca(q: Quien) -> None:
    if not q.ve_biblioteca:
        raise SinBiblioteca(SIN_BIBLIOTECA)


def puede_descargar(db: Session, archivo: ArchivoPrivado, cuenta_id: int) -> bool:
    """Se pregunta en cada descarga (FR-013). Los dos enlaces tienen que coincidir (020, R2)."""
    q = quien(db, cuenta_id, ahora_utc())
    return (
        archivo.recurso_id is not None
        and db.scalar(
            select(Ruta.id).where(
                Ruta.id == archivo.recurso_id, Ruta.gpx_id == archivo.id, _visible_sql(q)
            )
        )
        is not None
    )


# ── Biblioteca y ficha (US2 y US4) ───────────────────────────────────────────────────────────


def _filtros(dificultad: str | None, distancia: str | None) -> list[ColumnElement[bool]]:
    condiciones = []
    if dificultad is not None:
        condiciones.append(Ruta.dificultad == dificultad)
    if distancia is not None:
        condiciones.append(TRAMOS[distancia])
    return condiciones


def _contar(db: Session, condiciones: Sequence[ColumnElement[bool]]) -> int:
    return db.scalar(select(func.count()).select_from(Ruta).where(*condiciones)) or 0


def listar(
    db: Session,
    cuenta_id: int,
    *,
    dificultad: str | None = None,
    distancia: str | None = None,
    mias: bool = False,
    limite: int = 25,
    desplazamiento: int = 0,
) -> tuple[Quien, list[Ruta], int]:
    """Las publicadas o, con `mias`, las propias, también retiradas (FR-003 a FR-005)."""
    q = quien(db, cuenta_id, ahora_utc())
    _exigir_biblioteca(q)
    cuales = _es_suya_sql(q) if mias else Ruta.estado == "publicada"
    condiciones = [cuales, *_filtros(dificultad, distancia)]
    filas = db.scalars(
        select(Ruta).where(*condiciones).order_by(*ALFABETICO).limit(limite).offset(desplazamiento)
    ).all()
    return q, list(filas), _contar(db, condiciones)


def _track(db: Session, ruta: Ruta) -> ArchivoPrivado | None:
    return None if ruta.gpx_id is None else archivos_privados.obtener(db, ruta.gpx_id)


def _proximas(
    db: Session, ruta_id: int, ahora: datetime, visible: ColumnElement[bool] | None = None
) -> Proximas:
    condiciones = [
        Quedada.ruta_id == ruta_id,
        Quedada.estado == "publicada",
        Quedada.inicio > ahora,
    ]
    if visible is not None:
        condiciones.append(visible)
    primeras = db.scalars(
        select(Quedada).where(*condiciones).order_by(Quedada.inicio, Quedada.id).limit(QUEDADAS_MAX)
    ).all()
    total = db.scalar(select(func.count()).select_from(Quedada).where(*condiciones))
    return Proximas(primeras, total or 0)


def _autor_visible(db: Session, ruta: Ruta) -> str:
    """Abreviado y solo si acepta figurar en este momento (FR-007).

    El filtro va en la consulta: un nombre sin consentimiento no sale de la base.
    """
    fila = db.execute(
        select(Cuenta.nombre, Cuenta.apellidos).where(
            Cuenta.id == ruta.autor_cuenta_id, Cuenta.visible_en_listados
        )
    ).first()
    return titular(*fila) if fila else ORGANIZACION


def ficha(db: Session, cuenta_id: int, ruta_id: int) -> Ficha:
    ahora = ahora_utc()
    q = quien(db, cuenta_id, ahora)
    _exigir_biblioteca(q)
    ruta = db.scalar(select(Ruta).where(Ruta.id == ruta_id, _visible_sql(q)))
    if ruta is None:
        raise NoEncontrado(NO_EXISTE)
    return Ficha(
        ruta=ruta,
        autor=_autor_visible(db, ruta),
        gpx=_track(db, ruta),
        quedadas=_proximas(db, ruta_id, ahora, quedadas.visible_sql(q)),
        editable=q.organizador and ruta.autor_cuenta_id == cuenta_id,
        organizador=q.organizador,
    )


# ── Crear, editar, retirar y volver a publicar (US1 y US5) ───────────────────────────────────


def _auditar(db: Session, actor: Actor, accion: str, ruta_id: int, **datos: Any) -> None:
    auditoria.registrar(db, actor.tipo, actor.id, f"ruta.{accion}", ENTIDAD, ruta_id, None, datos)


def _valores(datos: DatosRuta) -> dict[str, Any]:
    """Todo menos el track, que solo se enlaza después de comprobar de quién es."""
    return {campo: getattr(datos, campo) for campo in CAMPOS if campo != "gpx_id"}


def _poner_track(db: Session, ruta: Ruta, archivo_id: int, actor: Actor) -> None:
    archivos_privados.adjuntar(db, archivo_id, RECURSO, ruta.id, actor)
    ruta.gpx_id = archivo_id


def _exigir_organizador(db: Session, cuenta_id: int) -> None:
    """Con la cuenta bloqueada: una revocación o una baja llegan antes o después (020, R7)."""
    bloquear_cuenta(db, cuenta_id)
    if not designaciones.vigente(db, cuenta_id):
        raise SinDesignacion(designaciones.SIN_DESIGNACION)


def crear(db: Session, actor: Actor, datos: DatosRuta) -> Ruta:
    """Se publica al guardarla (FR-009)."""
    de_cuenta = actor.tipo == "cuenta"
    if de_cuenta:
        _exigir_organizador(db, actor.id)
    ruta = Ruta(
        autor_cuenta_id=actor.id if de_cuenta else None,
        autor_admin_id=None if de_cuenta else actor.id,
        **_valores(datos),
    )
    db.add(ruta)
    db.flush()
    if datos.gpx_id is not None:
        _poner_track(db, ruta, datos.gpx_id, actor)
    _auditar(db, actor, "creada", ruta.id)
    db.flush()
    return ruta


def _para_gestionar(db: Session, actor: Actor, ruta_id: int, version: int) -> Ruta:
    """La ruta, bloqueada, si quien lo pide es su autor o la administración (FR-021).

    Antes, la cuenta de su autor, sea quien sea el actor, como en las quedadas: así una baja o una
    revocación llegan antes o después, nunca en medio (R8). `autor_cuenta_id` no cambia nunca.
    """
    autor_id = db.scalar(select(Ruta.autor_cuenta_id).where(Ruta.id == ruta_id))
    if autor_id is not None:
        bloquear_cuenta(db, autor_id)
    if actor.tipo == "cuenta" and (autor_id != actor.id or not designaciones.vigente(db, actor.id)):
        raise NoEncontrado(NO_EXISTE)
    ruta = db.scalar(con_bloqueo(select(Ruta).where(Ruta.id == ruta_id)))
    if ruta is None:
        raise NoEncontrado(NO_EXISTE)
    if ruta.version != version:
        raise Conflicto()
    return ruta


def editar(db: Session, actor: Actor, ruta_id: int, version: int, datos: DatosRuta) -> int | None:
    """También una retirada: se corrige antes de volver a publicarla (R11).

    Devuelve el track que ya no se usa, si lo hay: la ruta de la API lo borra tras confirmar.
    """
    ruta = _para_gestionar(db, actor, ruta_id, version)
    cambios = [campo for campo in CAMPOS if getattr(datos, campo) != getattr(ruta, campo)]
    if not cambios:
        return None
    for campo, valor in _valores(datos).items():
        setattr(ruta, campo, valor)
    sobrante = None
    if "gpx_id" in cambios:
        sobrante = ruta.gpx_id
        if datos.gpx_id is None:
            ruta.gpx_id = None
        else:
            _poner_track(db, ruta, datos.gpx_id, actor)
        if sobrante is not None:
            archivos_privados.soltar(db, sobrante)
    ruta.version += 1
    _auditar(db, actor, "editada", ruta_id, campos=cambios)
    db.flush()
    return sobrante


def _cambiar_estado(
    db: Session, actor: Actor, ruta_id: int, version: int, estado: str, repetida: str
) -> None:
    ruta = _para_gestionar(db, actor, ruta_id, version)
    if ruta.estado == estado:
        raise Conflicto(repetida)
    ruta.estado = estado
    ruta.version += 1
    _auditar(db, actor, estado, ruta_id)
    db.flush()


def retirar(db: Session, actor: Actor, ruta_id: int, version: int) -> None:
    """Sale de la biblioteca y del selector. Ninguna quedada cambia y es reversible (FR-021)."""
    _cambiar_estado(db, actor, ruta_id, version, "retirada", YA_RETIRADA)


def publicar(db: Session, actor: Actor, ruta_id: int, version: int) -> None:
    _cambiar_estado(db, actor, ruta_id, version, "publicada", YA_PUBLICADA)


# ── El track, para una quedada (US3, R1) ─────────────────────────────────────────────────────


def copiar_track(
    db: Session, almacenamiento: Almacenamiento, actor: Actor, ruta_id: int
) -> ArchivoPrivado:
    """Una copia suelta y de quien la pide, que se adjunta a su quedada como si la hubiera subido.

    La ruta queda retenida mientras se lee el archivo: sustituir su track, que lo borra, espera
    (R8).
    """
    if actor.tipo == "cuenta":
        _exigir_organizador(db, actor.id)
    ruta = db.scalar(
        select(Ruta)
        .where(Ruta.id == ruta_id, Ruta.estado == "publicada")
        .with_for_update(read=True)
    )
    if ruta is None:
        raise NoEncontrado(NO_EXISTE)
    origen = _track(db, ruta)
    copia = (
        archivos_privados.copiar(db, almacenamiento, origen, quedadas.RECURSO, actor)
        if origen
        else None
    )
    if copia is None:
        raise NoEncontrado(SIN_TRACK)
    return copia


# ── Panel (US5, R17) ─────────────────────────────────────────────────────────────────────────


def _con_autor():
    return select(Ruta, Cuenta, designaciones.vigente_sql(Ruta.autor_cuenta_id)).outerjoin(
        Cuenta, Cuenta.id == Ruta.autor_cuenta_id
    )


def _autor(cuenta: Cuenta | None, vigente: bool) -> Autor | None:
    if cuenta is None:
        return None
    return Autor(cuenta.id, nombre_completo(cuenta.nombre, cuenta.apellidos), vigente)


def listar_panel(
    db: Session,
    *,
    estado: str = "publicadas",
    q: str | None = None,
    dificultad: str | None = None,
    distancia: str | None = None,
    limite: int = 25,
    desplazamiento: int = 0,
) -> tuple[list[FilaPanel], int]:
    condiciones = _filtros(dificultad, distancia)
    if estado != "todas":
        condiciones.append(Ruta.estado == ("publicada" if estado == "publicadas" else "retirada"))
    texto = (q or "").strip().lower()
    if texto:
        donde = Ruta.titulo + " " + Ruta.punto_salida
        condiciones.append(func.lower(donde).contains(texto, autoescape=True))
    filas = db.execute(
        _con_autor().where(*condiciones).order_by(*ALFABETICO).limit(limite).offset(desplazamiento)
    ).all()
    return [FilaPanel(ruta, _autor(cuenta, vigente)) for ruta, cuenta, vigente in filas], _contar(
        db, condiciones
    )


def ficha_panel(db: Session, ruta_id: int) -> FichaPanel:
    fila = db.execute(_con_autor().where(Ruta.id == ruta_id)).first()
    if fila is None:
        raise NoEncontrado(NO_EXISTE)
    ruta, cuenta, vigente = fila
    return FichaPanel(
        ruta, _autor(cuenta, vigente), _track(db, ruta), _proximas(db, ruta_id, ahora_utc())
    )
