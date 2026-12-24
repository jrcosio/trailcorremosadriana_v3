"""Directorio de ventajas del socio: `/api/area/yo/ventajas` (feature 018 · US3)."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps_area import SIN_MEMBRESIA, area_activa, modulo, requiere_socio
from app.core.db import get_db
from app.schemas.area_ventajas import directorio
from app.services import membresia, ventajas
from app.services.sesiones_cuenta import SesionCuentaValida

router = APIRouter(
    prefix="/api/area",
    tags=["area-ventajas"],
    dependencies=[Depends(area_activa), Depends(modulo("ventajas"))],
)


@router.get("/yo/ventajas")
def mis_ventajas(
    sesion: SesionCuentaValida = Depends(requiere_socio), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Las ventajas que esta persona puede disfrutar ahora, por empresa (FR-016).

    La membresía y las fechas se miran con el mismo instante. A quien no es socio vigente se le
    deniega sin ningún dato de las ventajas (FR-025).
    """
    grupos = ventajas.directorio(db, sesion.cuenta_id, membresia.ahora_utc())
    if grupos is None:
        raise HTTPException(status_code=403, detail=SIN_MEMBRESIA)
    return directorio(grupos)
