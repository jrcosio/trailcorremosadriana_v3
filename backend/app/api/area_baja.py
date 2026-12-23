"""Baja de las novedades desde un correo: `/api/area/comunicaciones/baja` (feature 024, R14).

Sin sesión: autoriza el código del enlace. `GET` nunca cambia nada. Los `POST` no piden Origin ni
CSRF ni tienen límite por dirección de red, a propósito: la baja en un clic (RFC 8058) la hace el
proveedor de correo, desde pocas direcciones y para muchas personas, y un código no se puede
adivinar. Con el área apagada, 404.
"""

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import ajustes
from app.api.deps_area import area_activa
from app.core.db import get_db
from app.services import baja

router = APIRouter(
    prefix="/api/area/comunicaciones/baja",
    tags=["area-baja"],
    dependencies=[Depends(area_activa)],
)
Codigo = Query(max_length=100)


def _salida(e: baja.Estado) -> dict[str, Any]:
    return {"correo": e.correo, "recibe": e.recibe}


@router.get("")
def ver(request: Request, token: str = Codigo, db: Session = Depends(get_db)) -> dict[str, Any]:
    return _salida(baja.ver(db, ajustes(request), token))


@router.post("")
def confirmar(
    request: Request, token: str = Codigo, db: Session = Depends(get_db)
) -> dict[str, Any]:
    estado = baja.dar(db, ajustes(request), token)
    db.commit()
    return _salida(estado)


@router.get("/un-clic")
def abrir(request: Request, token: str = Codigo) -> RedirectResponse:
    """Un programa sin baja en un clic abre la dirección: se le lleva a la página."""
    destino = baja.enlace(ajustes(request), quote(token, safe=""))
    return RedirectResponse(destino, 303, headers={"Referrer-Policy": "no-referrer"})


@router.post("/un-clic")
def un_clic(request: Request, token: str = Codigo, db: Session = Depends(get_db)) -> dict[str, Any]:
    """El cuerpo, `List-Unsubscribe=One-Click`, se ignora."""
    return confirmar(request, token, db)
