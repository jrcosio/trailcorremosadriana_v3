"""Sesiones de corredor, paralelas a las del panel (feature 013, research R1).

Caducidad absoluta de `AREA_SESION_DIAS` (30) desde que se entra, sin renovación con el uso
(decisión P19). Solo se guardan las huellas del token y del CSRF. Una sesión vale si no está
revocada, no ha caducado y su cuenta sigue `activa`: suspender o dar de baja corta el acceso en
la siguiente petición.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.seguridad import huella, nuevo_token
from app.models import Cuenta, SesionCuenta
from app.services.inventario import RASTRO

ACTUALIZAR_USO_CADA = timedelta(minutes=5)


@dataclass(frozen=True)
class SesionCuentaValida:
    sesion_id: int
    cuenta_id: int
    csrf_hash: str
    expira_en: datetime
    nombre: str
    verificada: bool


def _ahora() -> datetime:
    return datetime.now(UTC)


def crear(db: Session, cuenta_id: int, dias: int) -> tuple[str, str, datetime]:
    """Crea la sesión y devuelve (token, csrf, expira_en). No hace `commit`."""
    token, csrf = nuevo_token(), nuevo_token()
    expira = _ahora() + timedelta(days=dias)
    db.add(
        SesionCuenta(
            cuenta_id=cuenta_id, token_hash=huella(token), csrf_hash=huella(csrf), expira_en=expira
        )
    )
    return token, csrf, expira


def validar(db: Session, token: str | None) -> SesionCuentaValida | None:
    if not token or len(token) > 128:
        return None
    ahora = _ahora()
    fila = db.execute(
        select(SesionCuenta, Cuenta.nombre, Cuenta.correo_verificado_en)
        .join(Cuenta, Cuenta.id == SesionCuenta.cuenta_id)
        .where(
            SesionCuenta.token_hash == huella(token),
            SesionCuenta.revocada_en.is_(None),
            SesionCuenta.expira_en > ahora,
            Cuenta.estado == "activa",
        )
    ).first()
    if fila is None:
        return None
    sesion, nombre, verificado_en = fila
    if ahora - sesion.ultimo_uso_en > ACTUALIZAR_USO_CADA:
        sesion.ultimo_uso_en = ahora
        db.commit()
    return SesionCuentaValida(
        sesion.id,
        sesion.cuenta_id,
        sesion.csrf_hash,
        sesion.expira_en,
        nombre,
        verificado_en is not None,
    )


def renovar_csrf(db: Session, sesion_id: int) -> str:
    csrf = nuevo_token()
    db.execute(
        update(SesionCuenta).where(SesionCuenta.id == sesion_id).values(csrf_hash=huella(csrf))
    )
    db.commit()
    return csrf


def revocar(db: Session, sesion_id: int) -> None:
    db.execute(
        update(SesionCuenta)
        .where(SesionCuenta.id == sesion_id, SesionCuenta.revocada_en.is_(None))
        .values(revocada_en=_ahora())
    )


def revocar_todas(db: Session, cuenta_id: int, excepto: int | None = None) -> int:
    """Revoca las sesiones abiertas de la cuenta (salvo `excepto`). No hace `commit`."""
    condiciones = [SesionCuenta.cuenta_id == cuenta_id, SesionCuenta.revocada_en.is_(None)]
    if excepto is not None:
        condiciones.append(SesionCuenta.id != excepto)
    resultado = db.execute(update(SesionCuenta).where(*condiciones).values(revocada_en=_ahora()))
    return resultado.rowcount or 0


def contar_activas(db: Session, cuenta_id: int) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(SesionCuenta)
            .where(
                SesionCuenta.cuenta_id == cuenta_id,
                SesionCuenta.revocada_en.is_(None),
                SesionCuenta.expira_en > _ahora(),
            )
        )
        or 0
    )


def limpiar_antiguas(db: Session, ahora: datetime | None = None) -> int:
    """Borra las sesiones caducadas o revocadas hace más de 30 días (P47). Devuelve cuántas."""
    limite = (ahora or _ahora()) - RASTRO
    borradas = db.execute(
        delete(SesionCuenta).where(
            or_(SesionCuenta.expira_en < limite, SesionCuenta.revocada_en < limite)
        )
    )
    return borradas.rowcount
