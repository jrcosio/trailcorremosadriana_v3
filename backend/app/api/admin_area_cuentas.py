"""Panel del Área Peñasagra: `/api/admin/area/*` (contracts/admin-area.openapi.yaml).

Lecturas con `requiere_admin` y acciones con `requiere_escritura`. Con el área apagada, todas
las rutas responden 404 (FR-047).
"""

from fastapi import APIRouter, Depends

from app.api.deps_area import area_activa

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin"], dependencies=[Depends(area_activa)]
)
