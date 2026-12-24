"""Ajustes del área que cambia la asociación (feature 017, US7; research R14).

Feature 019 (R10): quién puede usar el Pasaporte. Feature 024 (P43): si se puede escribir a todos
los socios, también a quien no ha aceptado las novedades. Feature 025 (P46): el estado de cada
módulo (`services/modulos.py`).
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AjustesArea
from app.models.avisos import ESTADOS_MODULO
from app.services import auditoria
from app.services.errores import Conflicto
from app.services.membresia import DatoInvalido, con_bloqueo

DIAS_MIN, DIAS_MAX, DIAS_CUANTOS = 1, 90, 5
HORAS_MIN, HORAS_MAX = 2, 72
ACCESOS_PASAPORTE = ("cerrado", "cuentas", "socios")

ERRORES = {
    "dias_aviso": f"Revisa el campo «días de aviso»: números enteros de {DIAS_MIN} a {DIAS_MAX}, "
    "sin repetir y cinco como máximo.",
    "aviso_caducidad": "Revisa el campo «aviso de caducidad».",
    "horas_alerta": f"Revisa el campo «horas para la alerta»: un número entero de {HORAS_MIN} a "
    f"{HORAS_MAX}.",
    "pasaporte_acceso": "Revisa el campo «acceso al Pasaporte».",
    "informacion_a_socios": "Revisa el campo «información a los socios».",
    "registro_estado": "Revisa el campo «cuentas nuevas».",
    "cuota_estado": "Revisa el campo «contratación de la cuota».",
    "ventajas_estado": "Revisa el campo «ventajas».",
    "entrenamientos_estado": "Revisa el campo «entrenamientos».",
    "articulos_estado": "Revisa el campo «artículos exclusivos».",
    "asociacion_estado": "Revisa el campo «asociación».",
    "pasaporte_en_pausa": "Revisa el campo «Pasaporte en pausa».",
}
SI_O_NO = ("aviso_caducidad", "informacion_a_socios", "pasaporte_en_pausa")


def leer(db: Session) -> AjustesArea:
    """La única fila; la crea la migración."""
    return db.get_one(AjustesArea, 1)


def _entero(valor: Any, minimo: int, maximo: int) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool) and minimo <= valor <= maximo


def _validar(campo: str, valor: Any) -> Any:
    if campo in SI_O_NO:
        if isinstance(valor, bool):
            return valor
    elif campo == "horas_alerta":
        if _entero(valor, HORAS_MIN, HORAS_MAX):
            return valor
    elif campo == "pasaporte_acceso":
        if valor in ACCESOS_PASAPORTE:
            return valor
    elif campo in ESTADOS_MODULO:
        if valor in ESTADOS_MODULO[campo]:
            return valor
    elif (
        isinstance(valor, list)
        and all(_entero(d, DIAS_MIN, DIAS_MAX) for d in valor)
        and len(valor) == len(set(valor)) <= DIAS_CUANTOS
    ):
        return sorted(valor, reverse=True)
    raise DatoInvalido(ERRORES[campo])


def guardar(db: Session, cambios: dict[str, Any], version: int, admin_id: int) -> AjustesArea:
    """Guarda lo que cambia, con versión y auditoría (FR-032, FR-041). Sin `commit`.

    Los avisos ya creados siguen su curso: los días solo cuentan al crear otros (FR-034).
    """
    limpios = {campo: _validar(campo, valor) for campo, valor in cambios.items()}
    a = db.scalars(con_bloqueo(select(AjustesArea).where(AjustesArea.id == 1))).one()
    if a.version != version:
        raise Conflicto()
    diferencias = {
        campo: [getattr(a, campo), valor]
        for campo, valor in limpios.items()
        if getattr(a, campo) != valor
    }
    if diferencias:
        for campo, (_, valor) in diferencias.items():
            setattr(a, campo, valor)
        a.version += 1
        auditoria.registrar(
            db,
            "administrador",
            admin_id,
            "ajustes.modificados",
            "ajustes_area",
            a.id,
            datos={"cambios": diferencias},
        )
        db.flush()
        db.refresh(a)
    return a
