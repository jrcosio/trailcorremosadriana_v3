"""Rutas en el panel: `/api/admin/area/rutas…` (feature 021 · US5).

Lecturas con `requiere_admin`; escrituras con `requiere_escritura` (Origin → sesión → CSRF). Con el
área apagada, 404. Las reglas son las mismas que para su autor, y vale para cualquier ruta (FR-030).
"""

from typing import Any

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.area_rutas import guardar_edicion, guardar_nueva
from app.api.deps import requiere_admin, requiere_escritura
from app.api.deps_area import area_activa
from app.core.db import get_db
from app.schemas.area_quedadas import track
from app.schemas.area_rutas import (
    Dificultad,
    EstadoPanel,
    RutaEdicion,
    RutaEntrada,
    Tramo,
    VersionEntrada,
    ruta_fila_panel,
    ruta_panel,
)
from app.schemas.area_ventajas import ID_MAXIMO
from app.services import membresia, rutas
from app.services.auditoria import Actor
from app.services.sesiones import SesionValida

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin-rutas"], dependencies=[Depends(area_activa)]
)


def _actor(sesion: SesionValida) -> Actor:
    return Actor("administrador", sesion.administrador_id)


def _ficha(db: Session, ruta_id: int) -> dict[str, Any]:
    return ruta_panel(rutas.ficha_panel(db, ruta_id))


@router.get("/rutas")
def listar(
    q: str | None = Query(None, max_length=membresia.BUSQUEDA_MAX),
    estado: EstadoPanel = "publicadas",
    dificultad: Dificultad | None = None,
    distancia: Tramo | None = None,
    limite: int = Query(25, ge=1, le=rutas.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    filas, total = rutas.listar_panel(
        db,
        estado=estado,
        q=q,
        dificultad=dificultad,
        distancia=distancia,
        limite=limite,
        desplazamiento=desplazamiento,
    )
    return {
        "elementos": [ruta_fila_panel(f) for f in filas],
        "total": total,
        "limite": limite,
        "desplazamiento": desplazamiento,
    }


@router.post("/rutas", status_code=201)
def crear(
    datos: RutaEntrada,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _ficha(db, guardar_nueva(db, _actor(sesion), datos))


@router.get("/rutas/{ruta_id}")
def ver(
    ruta_id: int = Path(ge=1, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _ficha(db, ruta_id)


@router.patch("/rutas/{ruta_id}")
def editar(
    datos: RutaEdicion,
    request: Request,
    ruta_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    guardar_edicion(db, request, _actor(sesion), ruta_id, datos)
    return _ficha(db, ruta_id)


@router.post("/rutas/{ruta_id}/retirar")
def retirar(
    datos: VersionEntrada,
    ruta_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rutas.retirar(db, _actor(sesion), ruta_id, datos.version)
    db.commit()
    return _ficha(db, ruta_id)


@router.post("/rutas/{ruta_id}/publicar")
def publicar(
    datos: VersionEntrada,
    ruta_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rutas.publicar(db, _actor(sesion), ruta_id, datos.version)
    db.commit()
    return _ficha(db, ruta_id)


@router.post("/rutas/{ruta_id}/copiar-track", status_code=201)
def copiar_track(
    request: Request,
    ruta_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Sin límite por hora, como sus subidas (020)."""
    return track(rutas.copiar_track(db, request.app.state.almacenamiento, _actor(sesion), ruta_id))
