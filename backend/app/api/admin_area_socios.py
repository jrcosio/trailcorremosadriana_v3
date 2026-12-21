"""Panel de socios del Área Peñasagra: `/api/admin/area/socios`, anualidades e invitaciones.

Feature 014 (research R15–R17; contracts/admin-socios.openapi.yaml). Lecturas con
`requiere_admin` y acciones con `requiere_escritura` (Origin → sesión → CSRF). Una cookie de
corredor no abre nada de aquí (401). Con el área apagada, 404 (FR-047).
"""

from fastapi import APIRouter, Depends

from app.api.deps_area import area_activa

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin-socios"], dependencies=[Depends(area_activa)]
)
