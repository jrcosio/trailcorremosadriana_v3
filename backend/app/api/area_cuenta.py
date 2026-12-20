"""Ámbito corredor del Área Peñasagra: `/api/area/*` (contracts/area-cuenta.openapi.yaml).

Con el área apagada, todas las rutas responden 404 (dependencia `area_activa`, FR-047).
"""

from fastapi import APIRouter, Depends

from app.api.deps_area import area_activa

router = APIRouter(prefix="/api/area", tags=["area"], dependencies=[Depends(area_activa)])
