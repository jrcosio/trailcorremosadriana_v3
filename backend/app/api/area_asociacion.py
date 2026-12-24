"""Boletín, documentos y transparencia del corredor: `/api/area/asociacion…` (feature 023).

Solo lectura y con el correo verificado. Qué existe para cada persona lo decide
`services/publicaciones.py:visible_sql`; lo que no puede ver responde como si no existiera (FR-003).
"""

from typing import Any, Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.deps_area import area_activa, modulo, requiere_verificada
from app.core.db import get_db
from app.models.publicaciones import EJERCICIO_MAXIMO, EJERCICIO_MINIMO
from app.schemas.area_asociacion import pagina, publicacion_corredor, seccion_corredor
from app.schemas.area_ventajas import ID_MAXIMO
from app.services import publicaciones
from app.services.sesiones_cuenta import SesionCuentaValida

router = APIRouter(
    prefix="/api/area",
    tags=["area-asociacion"],
    dependencies=[Depends(area_activa), Depends(modulo("asociacion"))],
)


@router.get("/asociacion")
def ver_seccion(
    ejercicio: int | None = Query(None, ge=EJERCICIO_MINIMO, le=EJERCICIO_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return seccion_corredor(publicaciones.seccion(db, sesion.cuenta_id, ejercicio))


# Antes que el detalle: si no, «publicaciones» se leería como un identificador.
@router.get("/asociacion/publicaciones")
def ver_mas(
    tipo: Literal["boletin", "documento"],
    ejercicio: int = Query(ge=EJERCICIO_MINIMO, le=EJERCICIO_MAXIMO),
    limite: int = Query(publicaciones.POR_PAGINA, ge=1, le=publicaciones.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return pagina(
        publicaciones.listar(db, sesion.cuenta_id, tipo, ejercicio, limite, desplazamiento)
    )


@router.get("/asociacion/{publicacion_id}")
def ver(
    publicacion_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return publicacion_corredor(publicaciones.ficha(db, sesion.cuenta_id, publicacion_id))
