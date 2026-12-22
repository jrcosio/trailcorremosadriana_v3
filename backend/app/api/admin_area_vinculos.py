"""Vinculaciones del Pasaporte en el panel: `/api/admin/area/vinculos…` (feature 019).

Lecturas con `requiere_admin`; decisiones con `requiere_escritura` (Origin → sesión → CSRF). Con el
área apagada, 404. Funciona con cualquier valor del acceso al Pasaporte (FR-003).
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.api.deps import requiere_admin, requiere_escritura
from app.api.deps_area import area_activa
from app.core.db import get_db
from app.schemas.area_pasaporte import (
    ConfirmarEntrada,
    DecisionEntrada,
    RetirarEntrada,
    Situacion,
    fila_oficial,
    solicitud_fila,
    solicitud_panel,
)
from app.schemas.area_ventajas import ID_MAXIMO
from app.services import membresia, vinculos
from app.services.membresia import DatoInvalido
from app.services.sesiones import SesionValida

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin-vinculos"], dependencies=[Depends(area_activa)]
)


def _ficha(db: Session, solicitud_id: int) -> dict[str, Any]:
    return solicitud_panel(vinculos.ficha(db, solicitud_id))


@router.get("/vinculos")
def listar(
    q: str | None = Query(None, max_length=membresia.BUSQUEDA_MAX),
    situacion: Situacion = "por_atender",
    limite: int = Query(25, ge=1, le=vinculos.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Sin `situacion`, lo que espera a la administración, lo más antiguo primero (FR-014)."""
    filas, total = vinculos.listar(
        db, situacion=situacion, q=q, limite=limite, desplazamiento=desplazamiento
    )
    return {
        "elementos": [solicitud_fila(f) for f in filas],
        "total": total,
        "limite": limite,
        "desplazamiento": desplazamiento,
    }


@router.get("/vinculos/{solicitud_id}")
def ver(
    solicitud_id: int = Path(ge=1, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _ficha(db, solicitud_id)


@router.get("/vinculos/{solicitud_id}/filas")
def buscar_filas(
    solicitud_id: int = Path(ge=1, le=ID_MAXIMO),
    q: str = Query(min_length=1, max_length=membresia.BUSQUEDA_MAX),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Otras filas de la misma clasificación (FR-015, FR-038)."""
    filas, total = vinculos.buscar_filas(db, solicitud_id, q)
    return {"filas": [fila_oficial(f) for f in filas], "total": total}


@router.patch("/vinculos/{solicitud_id}")
def decidir(
    datos: DecisionEntrada,
    solicitud_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Aprobar, pedir una aclaración o rechazar (FR-016, FR-018 a FR-020)."""
    quien, nota = sesion.administrador_id, datos.nota_interna or None
    try:
        if datos.decision == "aprobar":
            vinculos.aprobar(
                db, solicitud_id, datos.version, quien, datos.resultado_id, datos.evidencia, nota
            )
        elif datos.decision == "pedir_aclaracion":
            vinculos.pedir_aclaracion(db, solicitud_id, datos.version, quien, datos.motivo, nota)
        else:
            vinculos.rechazar(db, solicitud_id, datos.version, quien, datos.motivo, nota)
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    return _ficha(db, solicitud_id)


@router.get("/vinculos-resultado")
def recuento(
    _: SesionValida = Depends(requiere_admin), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Para el aviso de Clasificaciones: en revisión, y vigentes por clasificación (FR-039)."""
    en_revision, vigentes = vinculos.recuento(db)
    return {"en_revision": en_revision, "vigentes": vigentes}


@router.post("/vinculos-resultado/{vinculo_id}/confirmar")
def confirmar(
    datos: ConfirmarEntrada,
    vinculo_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """La fila nueva que corresponde tras una corrección (US7)."""
    try:
        solicitud_id = vinculos.confirmar(
            db,
            vinculo_id,
            datos.version,
            sesion.administrador_id,
            datos.resultado_id,
            datos.evidencia,
        )
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    return _ficha(db, solicitud_id)


@router.post("/vinculos-resultado/{vinculo_id}/retirar")
def retirar(
    datos: RetirarEntrada,
    vinculo_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Quita la vinculación, vigente o en revisión, con un motivo (FR-022)."""
    try:
        solicitud_id = vinculos.retirar(
            db, vinculo_id, datos.version, sesion.administrador_id, datos.motivo
        )
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    return _ficha(db, solicitud_id)
