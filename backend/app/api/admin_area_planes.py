"""Planes de socio en el panel: `/api/admin/area/planes` (feature 014, research R14).

Lecturas con `requiere_admin` y el cambio con `requiere_escritura` y `version` (409). Con el
área apagada, 404 (FR-047).
"""

from fastapi import APIRouter, Depends

from app.api.deps_area import area_activa

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin-planes"], dependencies=[Depends(area_activa)]
)
