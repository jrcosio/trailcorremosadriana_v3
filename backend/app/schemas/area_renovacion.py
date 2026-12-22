"""Esquemas de la renovación automática (feature 016).

Contratos: `contracts/area-renovacion.openapi.yaml` y `contracts/admin-renovacion.openapi.yaml`.
Al corredor nunca le llega un identificador de Stripe (FR-051).
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import PlanSocio
from app.services.fechas import a_iso
from app.services.renovacion import ESTADOS_TEXTO, EstadoRenovacion, ResumenPanel, motivo_panel


def _fecha(valor: datetime | None) -> str | None:
    return a_iso(valor) if valor else None


def _plan(plan: PlanSocio | None) -> dict[str, str] | None:
    return {"codigo": plan.codigo, "nombre": plan.nombre} if plan else None


class CambioRenovacion(BaseModel):
    """`POST /api/area/yo/renovacion`: desactivar la siguiente renovación o volver a activarla."""

    model_config = ConfigDict(extra="forbid")

    modo: Literal["manual", "automatica"]
    acepta_renovacion: bool | None = Field(default=None, strict=True)
    version: int = Field(ge=1)


def renovacion_corredor(r: EstadoRenovacion) -> dict[str, Any]:
    """Esquema Renovacion: el bloque de Mi membresía, con solo las acciones que proceden."""
    s = r.suscripcion
    # Con un cobro en marcha o fallido, el periodo de Stripe ya es el nuevo, aún sin pagar.
    con_periodo = s is not None and r.estado in ("activa", "desactivada")
    return {
        "modo": r.modo,
        "estado": r.estado,
        "plan": _plan(r.plan),
        "importe_centimos": s.importe_centimos if s else None,
        "proximo_cargo_en": _fecha(r.proximo_cargo_en),
        "periodo_fin": _fecha(s.periodo_fin) if s and con_periodo else None,
        "proximo_intento_en": (
            _fecha(s.proximo_intento_en) if s and r.estado == "cobro_fallido" else None
        ),
        "motivo": s.motivo_fin if s and r.estado == "desactivada" else None,
        "motivo_texto": r.motivo_texto,
        "desactivada_en": _fecha(s.desactivada_en) if s and r.estado == "desactivada" else None,
        "checkout_url": s.checkout_url if s and r.estado == "sin_terminar" else None,
        "version": s.version if s else 0,
        "acciones": list(r.acciones),
    }


def suscripcion_panel(r: ResumenPanel | None) -> dict[str, Any] | None:
    """Esquema SuscripcionPanel, con la referencia de Stripe para soporte (FR-046)."""
    if r is None:
        return None
    s = r.suscripcion
    return {
        "estado": r.estado,
        "estado_texto": ESTADOS_TEXTO[r.estado],
        "plan": _plan(r.plan),
        "importe_centimos": s.importe_centimos,
        "aceptada_en": _fecha(r.aceptacion.aceptada_en if r.aceptacion else s.creado_en),
        "condiciones_version": r.aceptacion.condiciones_version if r.aceptacion else None,
        "proximo_cargo_en": _fecha(r.proximo_cargo_en),
        "periodo_fin": _fecha(s.periodo_fin) if r.estado in ("activa", "desactivada") else None,
        "motivo_texto": motivo_panel(s.motivo_fin),
        "desactivada_en": _fecha(s.desactivada_en),
        "cancelacion_pendiente": r.cancelacion_pendiente,
        "stripe_subscription_id": s.stripe_subscription_id,
    }
