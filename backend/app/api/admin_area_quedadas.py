"""Quedadas y organizadores en el panel: `/api/admin/area/…` (feature 020 · US1 y US10).

Lecturas con `requiere_admin`; escrituras con `requiere_escritura` (Origin → sesión → CSRF). Con el
área apagada, 404. Las reglas de una quedada son las mismas que para su organizador (FR-036).
"""

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.area_quedadas import guardar_cancelacion, guardar_edicion
from app.api.deps import requiere_admin, requiere_escritura
from app.api.deps_area import area_activa
from app.core.db import get_db
from app.schemas.area_quedadas import (
    CancelarEntrada,
    DesignarEntrada,
    MotivoSoloEntrada,
    QuedadaEdicion,
    QuedadaEntrada,
    SituacionPanel,
    designacion_panel,
    participantes_salida,
    quedada_fila,
    quedada_panel,
)
from app.schemas.area_ventajas import ID_MAXIMO
from app.services import designaciones, membresia, quedadas
from app.services.auditoria import Actor
from app.services.membresia import DatoInvalido
from app.services.sesiones import SesionValida

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin-quedadas"], dependencies=[Depends(area_activa)]
)


def _actor(sesion: SesionValida) -> Actor:
    return Actor("administrador", sesion.administrador_id)


def _ficha(db: Session, quedada_id: int) -> dict[str, Any]:
    return quedada_panel(quedadas.ficha_panel(db, quedada_id))


@router.get("/quedadas")
def listar(
    q: str | None = Query(None, max_length=membresia.BUSQUEDA_MAX),
    situacion: SituacionPanel = "proximas",
    limite: int = Query(25, ge=1, le=quedadas.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    filas, total = quedadas.listar_panel(
        db, situacion=situacion, q=q, limite=limite, desplazamiento=desplazamiento
    )
    return {
        "elementos": [quedada_fila(f) for f in filas],
        "total": total,
        "limite": limite,
        "desplazamiento": desplazamiento,
    }


@router.post("/quedadas", status_code=201)
def crear(
    datos: QuedadaEntrada,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        quedada = quedadas.crear(db, _actor(sesion), datos.datos())
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    return _ficha(db, quedada.id)


@router.get("/quedadas/{quedada_id}")
def ver(
    quedada_id: int = Path(ge=1, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _ficha(db, quedada_id)


@router.patch("/quedadas/{quedada_id}")
def editar(
    datos: QuedadaEdicion,
    request: Request,
    quedada_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    guardar_edicion(db, request, _actor(sesion), quedada_id, datos)
    return _ficha(db, quedada_id)


@router.post("/quedadas/{quedada_id}/cancelar")
def cancelar(
    datos: CancelarEntrada,
    request: Request,
    quedada_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    guardar_cancelacion(db, request, _actor(sesion), quedada_id, datos)
    return _ficha(db, quedada_id)


@router.get("/quedadas/{quedada_id}/participantes")
def participantes(
    quedada_id: int = Path(ge=1, le=ID_MAXIMO),
    limite: int = Query(25, ge=1, le=quedadas.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    filas, confirmadas, total = quedadas.participantes(
        db, _actor(sesion), quedada_id, limite=limite, desplazamiento=desplazamiento
    )
    return participantes_salida(filas, confirmadas, total, limite, desplazamiento)


@router.post("/quedadas/{quedada_id}/participantes/{inscripcion_id}/liberar")
def liberar(
    datos: MotivoSoloEntrada,
    quedada_id: int = Path(ge=1, le=ID_MAXIMO),
    inscripcion_id: int = Path(ge=1, le=2**53),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        quedadas.liberar(db, sesion.administrador_id, quedada_id, inscripcion_id, datos.motivo)
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    return _ficha(db, quedada_id)


@router.get("/organizadores")
def organizadores(
    estado: Literal["vigentes", "revocadas"] = "vigentes",
    limite: int = Query(25, ge=1, le=designaciones.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    filas, total = designaciones.listar(
        db, revocadas=estado == "revocadas", limite=limite, desplazamiento=desplazamiento
    )
    return {
        "elementos": [designacion_panel(f) for f in filas],
        "total": total,
        "limite": limite,
        "desplazamiento": desplazamiento,
    }


@router.post("/organizadores", status_code=201)
def designar(
    datos: DesignarEntrada,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    fila = designaciones.designar(db, datos.cuenta_id, sesion.administrador_id)
    db.commit()
    return designacion_panel(fila)


@router.post("/organizadores/{designacion_id}/revocar")
def revocar(
    datos: MotivoSoloEntrada,
    designacion_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        fila = designaciones.revocar(db, designacion_id, sesion.administrador_id, datos.motivo)
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    return designacion_panel(fila)
