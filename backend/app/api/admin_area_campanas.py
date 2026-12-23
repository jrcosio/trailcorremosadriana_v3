"""Campañas y sus artículos en el panel: `/api/admin/area/campanas` y `/articulos` (feature 022).

Lecturas con `requiere_admin`; escrituras con `requiere_escritura` (Origin → sesión → CSRF). Con el
área apagada, 404. El fichero del encargo no lleva ningún dato personal (FR-027).
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import ajustes, requiere_admin, requiere_escritura
from app.api.deps_area import area_activa, datos_admitidos
from app.core.db import get_db
from app.pagos import obtener_pasarela
from app.pagos.pasarela import Pasarela
from app.schemas.area_articulos import (
    ArticuloEdicion,
    ArticuloNuevo,
    AvanzarEntrada,
    CampanaEdicion,
    CampanaNueva,
    EstadoCampana,
    VersionEntrada,
    articulo_panel,
    campana_fila,
    campana_panel,
)
from app.schemas.area_ventajas import ID_MAXIMO
from app.services import campanas, pedidos
from app.services.membresia import ahora_utc
from app.services.sesiones import SesionValida

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin-campanas"], dependencies=[Depends(area_activa)]
)


def _ficha(db: Session, request: Request, campana_id: int) -> dict[str, Any]:
    ahora = ahora_utc()
    ficha = campanas.ficha(db, campana_id, ahora)
    return campana_panel(ficha, ajustes(request).pagos_disponibles, ahora)


def _articulo(db: Session, articulo_id: int) -> dict[str, Any]:
    return articulo_panel(*campanas.articulo(db, articulo_id))


@router.get("/campanas")
def listar(
    estado: EstadoCampana | None = None,
    limite: int = Query(25, ge=1, le=campanas.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    filas, total = campanas.listar(db, estado, limite, desplazamiento)
    ahora = ahora_utc()
    return {"total": total, "campanas": [campana_fila(f, ahora) for f in filas]}


@router.post("/campanas", status_code=201)
def crear(
    datos: CampanaNueva,
    request: Request,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    with datos_admitidos():
        campana_id = campanas.crear(db, datos.model_dump(), sesion.administrador_id)
    db.commit()
    return _ficha(db, request, campana_id)


@router.get("/campanas/{campana_id}")
def ver(
    request: Request,
    campana_id: int = Path(ge=1, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _ficha(db, request, campana_id)


@router.patch("/campanas/{campana_id}")
def editar(
    datos: CampanaEdicion,
    request: Request,
    campana_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    with datos_admitidos():
        campanas.editar(db, campana_id, datos.version, datos.cambios(), sesion.administrador_id)
    db.commit()
    return _ficha(db, request, campana_id)


@router.delete("/campanas/{campana_id}", status_code=204)
def borrar(
    campana_id: int = Path(ge=1, le=ID_MAXIMO),
    version: int = Query(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> None:
    campanas.borrar(db, campana_id, version, sesion.administrador_id)
    db.commit()


@router.post("/campanas/{campana_id}/abrir")
def abrir(
    datos: VersionEntrada,
    request: Request,
    campana_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    campanas.abrir(db, campana_id, datos.version, sesion.administrador_id)
    db.commit()
    return _ficha(db, request, campana_id)


@router.post("/campanas/{campana_id}/cerrar")
def cerrar(
    datos: VersionEntrada,
    request: Request,
    campana_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Resuelve en Stripe los pagos a medias, fija el corte y cierra (research R8)."""
    try:
        campanas.cerrar(
            db, campana_id, datos.version, sesion.administrador_id, pasarela, ajustes(request)
        )
    except campanas.CierreSinComprobar:
        db.rollback()
        raise HTTPException(status_code=503, detail=campanas.CIERRE_SIN_COMPROBAR) from None
    return _ficha(db, request, campana_id)


@router.get("/campanas/{campana_id}/exportar")
def exportar(
    campana_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> Response:
    """CSV del encargo, auditado. Con `requiere_admin`, como los demás ficheros del panel."""
    contenido = campanas.exportar(db, campana_id, sesion.administrador_id)
    db.commit()
    return Response(
        content=contenido.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="encargo-campana-{campana_id}.csv"'},
    )


@router.post("/campanas/{campana_id}/avanzar")
def avanzar(
    datos: AvanzarEntrada,
    request: Request,
    campana_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """Todos los pedidos de la campaña o de un artículo a los que les toque ese paso (FR-030)."""
    cambiados = pedidos.avanzar(
        db,
        ajustes(request),
        sesion.administrador_id,
        campana_id,
        datos.estado,
        datos.articulo_id,
    )
    db.commit()
    return {"cambiados": cambiados}


@router.post("/campanas/{campana_id}/articulos", status_code=201)
def crear_articulo(
    datos: ArticuloNuevo,
    campana_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    articulo_id = campanas.crear_articulo(
        db, campana_id, datos.model_dump(), sesion.administrador_id
    )
    db.commit()
    return _articulo(db, articulo_id)


@router.patch("/articulos/{articulo_id}")
def editar_articulo(
    datos: ArticuloEdicion,
    articulo_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    valores = datos.model_dump(exclude={"version"})
    campanas.editar_articulo(db, articulo_id, datos.version, valores, sesion.administrador_id)
    db.commit()
    return _articulo(db, articulo_id)


@router.delete("/articulos/{articulo_id}", status_code=204)
def borrar_articulo(
    articulo_id: int = Path(ge=1, le=ID_MAXIMO),
    version: int = Query(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> None:
    campanas.borrar_articulo(db, articulo_id, version, sesion.administrador_id)
    db.commit()
