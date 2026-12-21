"""Planes de socio: Base y Colaborador (feature 014, research R14).

La migración siembra los dos sin importe (FR-037). No hay alta ni borrado. Un plan es
contratable en línea con las reglas de la feature 015 (research R14): importe, visibilidad,
renovación manual, pagos disponibles y precio único. El panel edita nombre, descripción,
importe, visibilidad y renovación manual con control de versión (US7); cambiar el importe no toca
las anualidades, que guardan su propia copia (FR-039).
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import PlanSocio
from app.services import auditoria
from app.services.errores import Conflicto, NoEncontrado
from app.services.membresia import IMPORTE_MAX, DatoInvalido

IMPORTE_PENDIENTE = "Importe pendiente de aprobación."
MODALIDAD_NO_DISPONIBLE = "Esta modalidad no está disponible."
ALTA_INDISPONIBLE = "El alta en línea está temporalmente indisponible."
PLAN_NO_EXISTE = "El plan no existe."
ORDEN = {"base": 0, "colaborador": 1}


def listar(db: Session, solo_visibles: bool = False) -> list[PlanSocio]:
    consulta = select(PlanSocio)
    if solo_visibles:
        consulta = consulta.where(PlanSocio.visible.is_(True))
    return sorted(db.scalars(consulta).all(), key=lambda p: ORDEN.get(p.codigo, 99))


def obtener(db: Session, plan_id: int, bloquear: bool = False) -> PlanSocio:
    consulta = select(PlanSocio).where(PlanSocio.id == plan_id)
    plan = db.scalar(consulta.with_for_update() if bloquear else consulta)
    if plan is None:
        raise NoEncontrado(PLAN_NO_EXISTE)
    return plan


def por_codigo(db: Session, codigo: str) -> PlanSocio | None:
    return db.scalar(select(PlanSocio).where(PlanSocio.codigo == codigo))


def contratable(plan: PlanSocio, ajustes: Settings) -> tuple[bool, str | None]:
    """Se puede pagar en línea, y si no, por qué (feature 015, research R14 y FR-005).

    Por este orden: importe (nunca se inventa), visibilidad y renovación manual (la única de la
    015), y pagos disponibles con su precio único de Stripe.
    """
    if plan.importe_centimos is None:
        return False, IMPORTE_PENDIENTE
    if not (plan.visible and plan.renovacion_manual):
        return False, MODALIDAD_NO_DISPONIBLE
    if not (ajustes.pagos_disponibles and plan.stripe_price_unico):
        return False, ALTA_INDISPONIBLE
    return True, None


# ── Edición desde el panel (US7, FR-038 y FR-039) ─────────────────────────────────────────

NOMBRE_MAX = 60
DESCRIPCION_MAX = 1000
# Campo editable → etiqueta del error, la misma que nombra la validación del esquema.
EDITABLES = {
    "nombre": "nombre",
    "descripcion": "descripción",
    "importe_centimos": "importe",
    "visible": "visibilidad",
    "renovacion_manual": "renovación manual",
}


def _revisa(campo: str) -> DatoInvalido:
    return DatoInvalido(f"Revisa el campo «{EDITABLES[campo]}».")


def _validar(campo: str, valor: Any) -> Any:
    """Valor limpio de un campo editable; `DatoInvalido` con su etiqueta si no vale."""
    if campo == "importe_centimos":
        if valor is None:
            return None
        if isinstance(valor, bool) or not isinstance(valor, int) or not 1 <= valor <= IMPORTE_MAX:
            raise _revisa(campo)
        return valor
    if campo in ("visible", "renovacion_manual"):
        if not isinstance(valor, bool):
            raise _revisa(campo)
        return valor
    if not isinstance(valor, str):
        raise _revisa(campo)
    texto = valor.strip()
    if campo == "nombre" and not 1 <= len(texto) <= NOMBRE_MAX:
        raise _revisa(campo)
    if campo == "descripcion" and len(texto) > DESCRIPCION_MAX:
        raise _revisa(campo)
    return texto


def actualizar(
    db: Session, plan_id: int, cambios: dict[str, Any], version: int, admin_id: int
) -> PlanSocio:
    """Guarda los campos recibidos del plan con control de versión (R14).

    Valida antes de bloquear la fila; una versión distinta da `Conflicto` (409) sin tocar
    nada. Solo sube la versión y audita `plan.actualizado` si algo cambia de verdad, con el
    valor anterior y el nuevo de cada campo.
    """
    limpios = {campo: _validar(campo, valor) for campo, valor in cambios.items()}
    plan = obtener(db, plan_id, bloquear=True)
    if plan.version != version:
        raise Conflicto()
    diferencias = {
        campo: [getattr(plan, campo), valor]
        for campo, valor in limpios.items()
        if getattr(plan, campo) != valor
    }
    if not diferencias:
        return plan
    for campo, (_, valor) in diferencias.items():
        setattr(plan, campo, valor)
    plan.version += 1
    auditoria.registrar(
        db,
        "administrador",
        admin_id,
        "plan.actualizado",
        "plan",
        plan.id,
        datos={"codigo": plan.codigo, "cambios": diferencias},
    )
    db.flush()
    return plan
