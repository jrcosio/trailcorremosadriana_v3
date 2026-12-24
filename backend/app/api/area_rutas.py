"""Biblioteca de rutas del corredor: `/api/area/rutas…` (feature 021).

Todo exige cuenta con el correo verificado. Quién la ve, qué rutas existen para cada persona y quién
gestiona cada una lo decide `services/rutas.py` (FR-001 a FR-005, FR-021).
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.area_archivos import SUBIDAS_MAX
from app.api.deps_area import (
    area_activa,
    contar_uso,
    modulo,
    requiere_escritura_verificada,
    requiere_organizador,
    requiere_verificada,
)
from app.core.db import get_db
from app.schemas.area_quedadas import track
from app.schemas.area_rutas import (
    Dificultad,
    RutaEdicion,
    RutaEntrada,
    Tramo,
    VersionEntrada,
    ruta_corredor,
    ruta_fila,
)
from app.schemas.area_ventajas import ID_MAXIMO
from app.services import archivos_privados, rutas
from app.services.auditoria import Actor
from app.services.membresia import DatoInvalido
from app.services.sesiones_cuenta import SesionCuentaValida

router = APIRouter(
    prefix="/api/area",
    tags=["area-rutas"],
    dependencies=[Depends(area_activa), Depends(modulo("entrenamientos"))],
)


def _ficha(db: Session, sesion: SesionCuentaValida, ruta_id: int) -> dict[str, Any]:
    try:
        return ruta_corredor(rutas.ficha(db, sesion.cuenta_id, ruta_id))
    except rutas.SinBiblioteca as error:
        raise HTTPException(status_code=403, detail=str(error)) from None


def _actor(sesion: SesionCuentaValida) -> Actor:
    return Actor("cuenta", sesion.cuenta_id)


@router.get("/rutas")
def biblioteca(
    dificultad: Dificultad | None = None,
    distancia: Tramo | None = None,
    mias: bool = False,
    limite: int = Query(25, ge=1, le=rutas.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        q, filas, total = rutas.listar(
            db,
            sesion.cuenta_id,
            dificultad=dificultad,
            distancia=distancia,
            mias=mias,
            limite=limite,
            desplazamiento=desplazamiento,
        )
    except rutas.SinBiblioteca as error:
        raise HTTPException(status_code=403, detail=str(error)) from None
    return {
        "elementos": [ruta_fila(r) for r in filas],
        "total": total,
        "limite": limite,
        "desplazamiento": desplazamiento,
        "organizador": q.organizador,
    }


@router.post("/rutas", status_code=201)
def crear(
    datos: RutaEntrada,
    sesion: SesionCuentaValida = Depends(requiere_organizador),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _ficha(db, sesion, guardar_nueva(db, _actor(sesion), datos))


def guardar_nueva(db: Session, actor: Actor, datos: RutaEntrada) -> int:
    try:
        ruta = rutas.crear(db, actor, datos.datos())
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    except rutas.SinDesignacion as error:
        raise HTTPException(status_code=403, detail=str(error)) from None
    db.commit()
    return ruta.id


@router.get("/rutas/{ruta_id}")
def ver(
    ruta_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _ficha(db, sesion, ruta_id)


@router.patch("/rutas/{ruta_id}")
def editar(
    datos: RutaEdicion,
    request: Request,
    ruta_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_escritura_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    guardar_edicion(db, request, _actor(sesion), ruta_id, datos)
    return _ficha(db, sesion, ruta_id)


def guardar_edicion(
    db: Session, request: Request, actor: Actor, ruta_id: int, datos: RutaEdicion
) -> None:
    """Guarda y, ya confirmado, borra el track que ha dejado de usarse. También el panel."""
    try:
        sobrante = rutas.editar(db, actor, ruta_id, datos.version, datos.datos())
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    if sobrante is not None:
        archivos_privados.borrar_sustituido(db, request.app.state.almacenamiento, sobrante)


@router.post("/rutas/{ruta_id}/retirar")
def retirar(
    datos: VersionEntrada,
    ruta_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_escritura_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rutas.retirar(db, _actor(sesion), ruta_id, datos.version)
    db.commit()
    return _ficha(db, sesion, ruta_id)


@router.post("/rutas/{ruta_id}/publicar")
def publicar(
    datos: VersionEntrada,
    ruta_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_escritura_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rutas.publicar(db, _actor(sesion), ruta_id, datos.version)
    db.commit()
    return _ficha(db, sesion, ruta_id)


@router.post("/rutas/{ruta_id}/copiar-track", status_code=201)
def copiar_track(
    request: Request,
    ruta_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_organizador),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Cuenta como una subida más: crea un archivo igual (FR-020)."""
    contar_uso(db, "archivo", sesion.cuenta_id, SUBIDAS_MAX)
    try:
        copia = rutas.copiar_track(db, request.app.state.almacenamiento, _actor(sesion), ruta_id)
    except rutas.SinDesignacion as error:
        raise HTTPException(status_code=403, detail=str(error)) from None
    return track(copia)
