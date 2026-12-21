"""Membresía y carnet del corredor: `/api/area/planes` y `/api/area/yo/carnet` (feature 014).

Contrato: `contracts/area-membresia.openapi.yaml`. Con el área apagada, 404 (FR-047). La cookie
del panel no abre ninguna de estas rutas.
"""

from fastapi import APIRouter, Depends

from app.api.deps_area import area_activa

router = APIRouter(prefix="/api/area", tags=["area-membresia"], dependencies=[Depends(area_activa)])
