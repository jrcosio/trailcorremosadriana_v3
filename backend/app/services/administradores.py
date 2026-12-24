"""Gestión de cuentas de administración (solo mediante el comando de operador)."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.seguridad import (
    hash_password,
    validar_password,
    validar_usuario,
    verificar_password,
)
from app.models import Administrador
from app.services import sesiones


class AdminYaExiste(Exception):
    pass


class AdminNoEncontrado(Exception):
    pass


def buscar(db: Session, usuario: str) -> Administrador | None:
    return db.scalar(select(Administrador).where(Administrador.usuario == usuario))


def _obtener(db: Session, usuario: str) -> Administrador:
    admin = buscar(db, validar_usuario(usuario))
    if admin is None:
        raise AdminNoEncontrado(usuario)
    return admin


def crear(db: Session, usuario: str, password: str) -> Administrador:
    """Crea una cuenta activa. Nunca modifica una existente (FR-002)."""
    normalizado = validar_usuario(usuario)
    validar_password(password, normalizado)
    if buscar(db, normalizado) is not None:
        raise AdminYaExiste(normalizado)
    admin = Administrador(usuario=normalizado, hash_password=hash_password(password))
    db.add(admin)
    db.commit()
    return admin


def confirmar_acceso(db: Session, admin: Administrador, comprobada: str, password: str) -> bool:
    """Bloquea la cuenta y dice si la contraseña recién comprobada sigue siendo la suya (025, R12).

    Mientras se comprobaba, otra orden ha podido cambiarla o desactivar la cuenta y cerrar todas sus
    sesiones: la que se abriera ahora con la antigua se quedaría abierta.
    """
    db.refresh(admin, with_for_update=True)
    return admin.activo and (
        admin.hash_password == comprobada or verificar_password(admin.hash_password, password)
    )


def restablecer_password(db: Session, usuario: str, password: str) -> int:
    """Cambia la contraseña y revoca todas las sesiones de la cuenta (FR-005)."""
    admin = _obtener(db, usuario)
    validar_password(password, admin.usuario)
    admin.hash_password = hash_password(password)
    admin.password_cambiada_en = datetime.now(UTC)
    revocadas = sesiones.revocar_todas(db, admin.id, confirmar=False)
    db.commit()
    return revocadas


def desactivar(db: Session, usuario: str) -> int:
    admin = _obtener(db, usuario)
    admin.activo = False
    revocadas = sesiones.revocar_todas(db, admin.id, confirmar=False)
    db.commit()
    return revocadas


def activar(db: Session, usuario: str) -> None:
    admin = _obtener(db, usuario)
    admin.activo = True
    db.commit()


def repetir_retirada(admin: Administrador, activo: bool, hash_actual: str) -> dict[str, int]:
    """Al restaurar una copia: quien ya no podía entrar en el panel, y con qué contraseña (025).

    Una cuenta que se activó después de la copia se queda desactivada: activarla es una decisión.
    """
    retirado, cambiada = admin.activo and not activo, admin.hash_password != hash_actual
    if retirado:
        admin.activo = False
    if cambiada:
        admin.hash_password, admin.password_cambiada_en = hash_actual, datetime.now(UTC)
    return {"accesos": int(retirado), "claves": int(cambiada)}


def revocar_sesiones(db: Session, usuario: str) -> int:
    admin = _obtener(db, usuario)
    return sesiones.revocar_todas(db, admin.id)


def listar(db: Session) -> list[Administrador]:
    return list(db.scalars(select(Administrador).order_by(Administrador.usuario)))
