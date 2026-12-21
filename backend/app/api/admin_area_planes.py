"""Planes de socio en el panel: `/api/admin/area/planes` (feature 014, research R14).

Lecturas con `requiere_admin` y el cambio con `requiere_escritura` y `version` (409). No hay
alta ni borrado de planes (FR-037): `POST`, `PUT` y `DELETE` dan 405. Con el área apagada, 404
(FR-047). La 015 añade el precio de pago único, comprobado en Stripe antes de guardar (US9,
research R14): 409 con el motivo y 503 si Stripe no contesta.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import ajustes, requiere_admin, requiere_escritura
from app.api.deps_area import area_activa
from app.core.db import get_db
from app.pagos import obtener_pasarela
from app.pagos.pasarela import Pasarela
from app.schemas.area_membresia import PlanCambioEntrada, plan_panel
from app.services import membresia, planes
from app.services.sesiones import SesionValida

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin-planes"], dependencies=[Depends(area_activa)]
)


@router.get("/planes")
def listar_planes(
    request: Request, _: SesionValida = Depends(requiere_admin), db: Session = Depends(get_db)
) -> dict:
    """Base y Colaborador, en ese orden, visibles u ocultos."""
    s = ajustes(request)
    return {"planes": [plan_panel(p, s) for p in planes.listar(db)]}


@router.get("/planes/{plan_id}")
def ver_plan(
    plan_id: int,
    request: Request,
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict:
    return plan_panel(planes.obtener(db, plan_id), ajustes(request))


@router.patch("/planes/{plan_id}")
def editar_plan(
    plan_id: int,
    datos: PlanCambioEntrada,
    request: Request,
    sesion: SesionValida = Depends(requiere_escritura),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict:
    """Guarda los campos recibidos (FR-038); 409 si otra persona lo cambió antes.

    Si queda un precio de pago único nuevo, o cambia el importe de un plan con precio, se
    comprueba antes en Stripe (FR-049): 409 con el motivo, sin guardar nada.
    """
    cambios = datos.cambios()
    try:
        planes.comprobar_precio(db, plan_id, cambios, datos.version, ajustes(request), pasarela)
        plan = planes.actualizar(db, plan_id, cambios, datos.version, sesion.administrador_id)
    except membresia.DatoInvalido as error:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(error)) from None
    except planes.StripeNoResponde as error:
        db.rollback()
        raise HTTPException(status_code=503, detail=str(error)) from None
    db.commit()
    return plan_panel(plan, ajustes(request))
