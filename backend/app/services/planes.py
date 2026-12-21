"""Planes de socio: Base y Colaborador (feature 014, research R14).

La migración siembra los dos sin importe (FR-037). No hay alta ni borrado. Ningún plan es
contratable en línea hasta la feature 015, que sustituirá `PAGO_EN_LINEA` (FR-040).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PlanSocio
from app.services.errores import NoEncontrado

PAGO_EN_LINEA = False
IMPORTE_PENDIENTE = "Importe pendiente de aprobación."
PAGO_NO_DISPONIBLE = "El pago en línea aún no está disponible."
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


def contratable(plan: PlanSocio) -> tuple[bool, str | None]:
    """Visible, con importe, con referencia de precio y con el pago en línea activo (FR-040).

    Nunca se inventa un importe: sin él, el motivo es «Importe pendiente de aprobación.».
    """
    if plan.importe_centimos is None:
        return False, IMPORTE_PENDIENTE
    if not (PAGO_EN_LINEA and plan.visible and plan.stripe_price_unico):
        return False, PAGO_NO_DISPONIBLE
    return True, None
