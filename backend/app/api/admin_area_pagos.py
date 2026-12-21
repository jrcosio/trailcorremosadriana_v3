"""Cuotas, pagos e incidencias en el panel: `/api/admin/area/…` (feature 015, research R16).

Lecturas con `requiere_admin` y la única escritura (resolver una incidencia) con
`requiere_escritura` y `version`. No hay ninguna ruta que cree, cambie o borre un pago (FR-045).
Con el área apagada, 404 (FR-057).
"""

from fastapi import APIRouter, Depends

from app.api.deps_area import area_activa

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin-pagos"], dependencies=[Depends(area_activa)]
)
