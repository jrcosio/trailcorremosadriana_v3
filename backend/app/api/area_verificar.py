"""Verificador público del carnet: `GET /api/area/verificar/{token}` (feature 014, research R9).

Sin sesión. Siempre 200 con uno de dos cuerpos, `noindex` y `no-referrer`; el token nunca llega a
un registro (research R10). Con el área apagada, 404 (FR-047).
"""

from fastapi import APIRouter, Depends

from app.api.deps_area import area_activa

router = APIRouter(prefix="/api/area", tags=["area-verificar"], dependencies=[Depends(area_activa)])
