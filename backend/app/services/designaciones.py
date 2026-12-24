"""Quién puede organizar quedadas (feature 020 · US1, research R5).

Lo decide la asociación, con independencia de la cuota. Una designación vale mientras no se revoque
**y** la cuenta esté activa; las revocadas se conservan. Como en `membresia`, las operaciones no
hacen `commit`: lo hace la ruta.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.orm import Session, aliased

from app.models import Administrador, Cuenta, DesignacionOrganizador, Quedada
from app.services import auditoria
from app.services.errores import Conflicto, NoEncontrado
from app.services.membresia import ahora_utc, con_bloqueo, validar_motivo

LIMITE_MAX = 100
ENTIDAD = "cuenta"
SIN_DESIGNACION = "Para organizar quedadas te tiene que designar la asociación."
CUENTA_NO_EXISTE = "La cuenta no existe."
CUENTA_NO_ACTIVA = "Solo se puede designar a una cuenta activa."
CUENTA_SIN_VERIFICAR = "Esa cuenta aún no ha confirmado su correo."
YA_ES_ORGANIZADORA = "Esa cuenta ya puede organizar quedadas."
DESIGNACION_NO_EXISTE = "La designación no existe."
YA_REVOCADA = "Esa designación ya está revocada. Recarga la página."
MOTIVO_BAJA = "Baja de la cuenta"
MOTIVO_COPIA = "Ya no constaba al restaurar una copia de seguridad"


@dataclass(frozen=True)
class FilaDesignacion:
    designacion: DesignacionOrganizador
    cuenta: Cuenta
    concedida_por: str | None
    revocada_por: str | None
    # Quedadas publicadas que aún no han salido y organiza esa cuenta.
    proximas: int


def vigente_sql(cuenta_id: ColumnElement[int]) -> ColumnElement[bool]:
    """La misma regla que `vigente`, para usarla en una consulta."""
    return (
        select(DesignacionOrganizador.id)
        .join(Cuenta, Cuenta.id == DesignacionOrganizador.cuenta_id)
        .where(
            DesignacionOrganizador.cuenta_id == cuenta_id,
            DesignacionOrganizador.revocada_en.is_(None),
            Cuenta.estado == "activa",
        )
        .correlate_except(DesignacionOrganizador, Cuenta)
        .exists()
    )


def vigente(db: Session, cuenta_id: int) -> bool:
    return bool(db.scalar(select(vigente_sql(cuenta_id))))


def _fila(db: Session, designacion_id: int) -> FilaDesignacion:
    return _filas(db, DesignacionOrganizador.id == designacion_id, 1, 0)[0]


def designar(db: Session, cuenta_id: int, admin_id: int) -> FilaDesignacion:
    """Con la cuenta bloqueada: dos designaciones a la vez no crean dos (FR-002)."""
    cuenta = db.scalar(con_bloqueo(select(Cuenta).where(Cuenta.id == cuenta_id)))
    if cuenta is None:
        raise NoEncontrado(CUENTA_NO_EXISTE)
    if cuenta.estado != "activa":
        raise Conflicto(CUENTA_NO_ACTIVA)
    if not cuenta.verificada:
        raise Conflicto(CUENTA_SIN_VERIFICAR)
    if vigente(db, cuenta_id):
        raise Conflicto(YA_ES_ORGANIZADORA)
    designacion = DesignacionOrganizador(
        cuenta_id=cuenta_id, concedida_por=admin_id, concedida_en=ahora_utc()
    )
    db.add(designacion)
    auditoria.registrar(db, "administrador", admin_id, "organizador.designado", ENTIDAD, cuenta_id)
    db.flush()
    return _fila(db, designacion.id)


def revocar(db: Session, designacion_id: int, admin_id: int, motivo: str) -> FilaDesignacion:
    """Sus quedadas siguen publicadas y pasan a gestionarse desde el panel (FR-004)."""
    motivo_n = validar_motivo(motivo)
    cuenta_id = db.scalar(
        select(DesignacionOrganizador.cuenta_id).where(DesignacionOrganizador.id == designacion_id)
    )
    if cuenta_id is None:
        raise NoEncontrado(DESIGNACION_NO_EXISTE)
    # Orden de bloqueo: la cuenta, antes. Quien esté creando o editando termina o lo ve revocado.
    db.scalar(con_bloqueo(select(Cuenta).where(Cuenta.id == cuenta_id)))
    designacion = db.scalar(
        con_bloqueo(
            select(DesignacionOrganizador).where(DesignacionOrganizador.id == designacion_id)
        )
    )
    if designacion is None or designacion.revocada_en is not None:
        raise Conflicto(YA_REVOCADA)
    designacion.revocada_en = ahora_utc()
    designacion.revocada_por = admin_id
    designacion.motivo = motivo_n
    auditoria.registrar(
        db,
        "administrador",
        admin_id,
        "organizador.revocado",
        ENTIDAD,
        cuenta_id,
        motivo=motivo_n,
    )
    db.flush()
    return _fila(db, designacion.id)


def cerrar_por_baja(db: Session, cuenta_id: int, ahora: datetime) -> None:
    """Quien llama ya tiene la cuenta bloqueada. La baja ya consta en la auditoría (FR-050)."""
    designacion = db.scalar(
        select(DesignacionOrganizador).where(
            DesignacionOrganizador.cuenta_id == cuenta_id,
            DesignacionOrganizador.revocada_en.is_(None),
        )
    )
    if designacion is not None:
        designacion.revocada_en = ahora
        designacion.motivo = MOTIVO_BAJA


def repetir_revocacion(db: Session, cuenta_id: int, motivo: str | None, causa: str) -> int:
    """A quien ya se le había revocado, al restaurar una copia anterior (025, R14)."""
    designacion = db.scalar(
        select(DesignacionOrganizador).where(
            DesignacionOrganizador.cuenta_id == cuenta_id,
            DesignacionOrganizador.revocada_en.is_(None),
        )
    )
    if designacion is None:
        return 0
    designacion.revocada_en = ahora_utc()
    designacion.motivo = motivo or MOTIVO_COPIA
    auditoria.registrar(
        db,
        "sistema",
        None,
        "organizador.revocado",
        ENTIDAD,
        cuenta_id,
        motivo=designacion.motivo,
        datos={"causa": causa},
    )
    return 1


def _filas(
    db: Session, condicion: ColumnElement[bool], limite: int, desplazamiento: int
) -> list[FilaDesignacion]:
    concede, revoca = aliased(Administrador), aliased(Administrador)
    proximas = (
        select(func.count())
        .select_from(Quedada)
        .where(
            and_(
                Quedada.organizador_id == DesignacionOrganizador.cuenta_id,
                Quedada.estado == "publicada",
                Quedada.inicio > ahora_utc(),
            )
        )
        .correlate(DesignacionOrganizador)
        .scalar_subquery()
    )
    ultima = func.coalesce(DesignacionOrganizador.revocada_en, DesignacionOrganizador.concedida_en)
    filas = db.execute(
        select(DesignacionOrganizador, Cuenta, concede.usuario, revoca.usuario, proximas)
        .join(Cuenta, Cuenta.id == DesignacionOrganizador.cuenta_id)
        .outerjoin(concede, concede.id == DesignacionOrganizador.concedida_por)
        .outerjoin(revoca, revoca.id == DesignacionOrganizador.revocada_por)
        .where(condicion)
        .order_by(ultima.desc(), DesignacionOrganizador.id.desc())
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    return [FilaDesignacion(*f) for f in filas]


def listar(
    db: Session, *, revocadas: bool = False, limite: int = 25, desplazamiento: int = 0
) -> tuple[list[FilaDesignacion], int]:
    """Vigentes o revocadas, lo último primero. Una cuenta suspendida sigue entre las vigentes."""
    sin_revocar = DesignacionOrganizador.revocada_en.is_(None)
    condicion = ~sin_revocar if revocadas else sin_revocar
    total = db.scalar(select(func.count()).select_from(DesignacionOrganizador).where(condicion))
    return _filas(db, condicion, limite, desplazamiento), total or 0
