"""Pagos de la cuota en el área del corredor: `/api/area/yo/…` (feature 015, research R15).

Mi membresía, iniciar el pago, Mis pagos, el estado de un pago y anularlo (P26). Lecturas con
`requiere_cuenta` y escrituras con Origin, sesión y CSRF. Con el área apagada, 404 (FR-057).
"""

from fastapi import APIRouter, Depends

from app.api.deps_area import area_activa

router = APIRouter(prefix="/api/area", tags=["area-pagos"], dependencies=[Depends(area_activa)])
