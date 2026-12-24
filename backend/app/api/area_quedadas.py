"""Quedadas del corredor: `/api/area/quedadas…` (feature 020; `contracts/quedadas.openapi.yaml`).

Todo exige cuenta con el correo verificado. Qué ve cada persona, si puede apuntarse y si organiza
una quedada lo decide `services/quedadas.py`; lo que no puede ver responde 404 (FR-008, FR-019).
"""

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import SIN_SESION, ajustes
from app.api.deps_area import (
    area_activa,
    contar_uso,
    modulo,
    requiere_escritura_verificada,
    requiere_organizador,
    requiere_verificada,
)
from app.core.db import get_db
from app.schemas.area_quedadas import (
    CancelarEntrada,
    QuedadaEdicion,
    QuedadaEntrada,
    agenda_corredor,
    ficha_corredor,
    mi_plaza,
    nombres_corredor,
    participantes_salida,
)
from app.schemas.area_ventajas import ID_MAXIMO
from app.services import archivos_privados, quedadas
from app.services.auditoria import Actor
from app.services.membresia import DatoInvalido
from app.services.sesiones_cuenta import SesionCuentaValida

router = APIRouter(
    prefix="/api/area",
    tags=["area-quedadas"],
    dependencies=[Depends(area_activa), Depends(modulo("entrenamientos"))],
)

PLAZAS_MAX = 60


def _ficha(db: Session, sesion: SesionCuentaValida, quedada_id: int) -> dict[str, Any]:
    return ficha_corredor(quedadas.ficha(db, sesion.cuenta_id, quedada_id))


def _actor(sesion: SesionCuentaValida) -> Actor:
    return Actor("cuenta", sesion.cuenta_id)


@router.get("/quedadas")
def agenda(
    pasadas: bool = False,
    limite: int = Query(25, ge=1, le=quedadas.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q, filas, total = quedadas.agenda(
        db, sesion.cuenta_id, pasadas=pasadas, limite=limite, desplazamiento=desplazamiento
    )
    return agenda_corredor(q, filas, total, limite, desplazamiento)


@router.post("/quedadas", status_code=201)
def crear(
    datos: QuedadaEntrada,
    sesion: SesionCuentaValida = Depends(requiere_organizador),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        quedada = quedadas.crear(db, _actor(sesion), datos.datos())
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    except quedadas.SinDesignacion as error:
        raise HTTPException(status_code=403, detail=str(error)) from None
    db.commit()
    return _ficha(db, sesion, quedada.id)


@router.get("/quedadas/{quedada_id}")
def ver(
    quedada_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _ficha(db, sesion, quedada_id)


@router.patch("/quedadas/{quedada_id}")
def editar(
    datos: QuedadaEdicion,
    request: Request,
    quedada_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_escritura_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    guardar_edicion(db, request, _actor(sesion), quedada_id, datos)
    return _ficha(db, sesion, quedada_id)


def guardar_edicion(
    db: Session, request: Request, actor: Actor, quedada_id: int, datos: QuedadaEdicion
) -> None:
    """Guarda y, ya confirmado, borra el track que ha dejado de usarse (R3). También el panel."""
    try:
        sobrante = quedadas.editar(db, actor, quedada_id, datos.version, datos.datos())
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    if sobrante is not None:
        archivos_privados.borrar_sustituido(db, request.app.state.almacenamiento, sobrante)


@router.post("/quedadas/{quedada_id}/cancelar")
def cancelar(
    datos: CancelarEntrada,
    request: Request,
    quedada_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_escritura_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    guardar_cancelacion(db, request, _actor(sesion), quedada_id, datos)
    return _ficha(db, sesion, quedada_id)


def guardar_cancelacion(
    db: Session, request: Request, actor: Actor, quedada_id: int, datos: CancelarEntrada
) -> None:
    try:
        quedadas.cancelar(db, ajustes(request), actor, quedada_id, datos.version, datos.motivo)
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()


def _mi_plaza(
    db: Session,
    sesion: SesionCuentaValida,
    quedada_id: int,
    accion: Callable[[Session, int, int], quedadas.MiPlaza],
) -> dict[str, Any]:
    contar_uso(db, "plaza", sesion.cuenta_id, PLAZAS_MAX)
    try:
        plaza = accion(db, sesion.cuenta_id, quedada_id)
    except quedadas.CuentaNoActiva:
        raise HTTPException(status_code=401, detail=SIN_SESION) from None
    except quedadas.SoloSocios as error:
        raise HTTPException(status_code=403, detail=str(error)) from None
    db.commit()
    return mi_plaza(plaza)


@router.put("/quedadas/{quedada_id}/yo")
def apuntarme(
    quedada_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_escritura_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Repetirla devuelve la situación actual (FR-014, FR-016)."""
    return _mi_plaza(db, sesion, quedada_id, quedadas.apuntar)


@router.delete("/quedadas/{quedada_id}/yo")
def cancelar_mi_plaza(
    quedada_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_escritura_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """También un antiguo socio (FR-017)."""
    return _mi_plaza(db, sesion, quedada_id, quedadas.dejar)


@router.get("/quedadas/{quedada_id}/inscritos")
def inscritos(
    quedada_id: int = Path(ge=1, le=ID_MAXIMO),
    limite: int = Query(25, ge=1, le=quedadas.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return nombres_corredor(
        quedadas.nombres(
            db, sesion.cuenta_id, quedada_id, limite=limite, desplazamiento=desplazamiento
        )
    )


@router.get("/quedadas/{quedada_id}/participantes")
def participantes(
    quedada_id: int = Path(ge=1, le=ID_MAXIMO),
    limite: int = Query(25, ge=1, le=quedadas.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_verificada),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Solo para quien la organiza con designación vigente (FR-030)."""
    filas, confirmadas, total = quedadas.participantes(
        db, _actor(sesion), quedada_id, limite=limite, desplazamiento=desplazamiento
    )
    return participantes_salida(filas, confirmadas, total, limite, desplazamiento)
