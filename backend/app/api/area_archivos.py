"""Archivos reservados: subida y descarga del corredor y del panel (feature 020, R2, R13 y R14).

`/media` no los conoce. Aquí se decide quién puede leer cada uno preguntando, en cada descarga, al
recurso del que cuelga. Si algo falla se responde 404, exista o no (FR-042).
"""

from collections.abc import Callable
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.archivos import leer_subida
from app.api.deps import requiere_admin, requiere_escritura
from app.api.deps_area import (
    NO_ENCONTRADO,
    area_activa,
    contar_uso,
    exigir_modulo,
    requiere_organizador,
    requiere_verificada,
)
from app.api.media import CSP, nombre_seguro
from app.core.db import get_db
from app.models import ArchivoPrivado
from app.schemas.area_asociacion import documento
from app.schemas.area_quedadas import ARCHIVO_ID_MAXIMO, track
from app.services import archivos_privados, modulos, publicaciones, quedadas, rutas
from app.services.archivos import ArchivoRechazado
from app.services.auditoria import Actor
from app.services.sesiones import SesionValida
from app.services.sesiones_cuenta import SesionCuentaValida

router = APIRouter(prefix="/api", tags=["area-archivos"], dependencies=[Depends(area_activa)])

SUBIDAS_MAX = 20

# Para qué se sube (021, R5). Un track de ruta no se puede adjuntar a una quedada, ni al revés.
Para = Literal["quedada", "ruta"]
# Un documento y una foto de la asociación, solo la administración (023, R2).
ParaPanel = Literal["quedada", "ruta", "publicacion", "foto"]

# Quién puede leer un archivo según de qué cuelgue.
PERMISOS: dict[str, Callable[[Session, ArchivoPrivado, int], bool]] = {
    "quedada": quedadas.puede_descargar,
    "ruta": rutas.puede_descargar,
    "publicacion": publicaciones.puede_descargar,
}
# De qué módulo es lo que cuelga de cada uno: cerrado, su archivo tampoco se descarga (025, R3).
MODULO = {"quedada": "entrenamientos", "ruta": "entrenamientos", "publicacion": "asociacion"}
# Cómo se llama el que se guardó sin nombre. Una foto, siempre (023, R3).
SIN_NOMBRE = {archivos_privados.PDF: "documento", archivos_privados.JPEG: "foto"}


def _subido(archivo: ArchivoPrivado, para: ParaPanel) -> dict[str, Any]:
    """Lo que necesita el formulario para enseñarlo antes de guardar."""
    if para == "foto":
        return {"id": archivo.id, "tamano": archivo.tamano, **(archivo.analisis or {})}
    if para == "publicacion":
        return documento(archivo)
    return {**track(archivo), "analisis": archivo.analisis} if para == "ruta" else track(archivo)


async def _guardar(request: Request, db: Session, actor: Actor, para: ParaPanel) -> dict[str, Any]:
    datos, nombre = await leer_subida(request)
    try:
        archivo = await run_in_threadpool(
            archivos_privados.subir,
            db,
            request.app.state.almacenamiento,
            datos,
            nombre,
            para,
            actor,
        )
    except ArchivoRechazado as exc:
        raise HTTPException(status_code=exc.estado, detail=exc.mensaje) from exc
    return _subido(archivo, para)


def _entregar(request: Request, archivo: ArchivoPrivado) -> Response:
    """Idéntico al original, como adjunto y sin dejar copia en ninguna memoria (FR-044).

    Sin `ETag`: un 304 confirmaría que existe a quien ya no puede verlo.
    """
    datos = request.app.state.almacenamiento.leer(archivo.clave)
    if datos is None:
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)
    extension = archivo.clave.rsplit(".", 1)[-1]
    nombre = nombre_seguro(archivo.nombre_original) or SIN_NOMBRE.get(archivo.tipo, "recorrido")
    return Response(
        content=datos,
        media_type=archivo.tipo,
        headers={
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": CSP,
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="{nombre}.{extension}"',
        },
    )


@router.post("/area/archivos", status_code=201)
async def subir(
    request: Request,
    para: Para = "quedada",
    sesion: SesionCuentaValida = Depends(requiere_organizador),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    await run_in_threadpool(exigir_modulo, db, MODULO[para], escribir=True)
    await run_in_threadpool(contar_uso, db, "archivo", sesion.cuenta_id, SUBIDAS_MAX)
    return await _guardar(request, db, Actor("cuenta", sesion.cuenta_id), para)


# `HEAD` va aparte y fuera del esquema: con las dos en una ruta, OpenAPI repite su identificador.
@router.head("/area/archivos/{archivo_id}", include_in_schema=False)
@router.get("/area/archivos/{archivo_id}", response_class=Response)
def descargar(
    request: Request,
    archivo_id: int = Path(ge=1, le=ARCHIVO_ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_verificada),
    db: Session = Depends(get_db),
) -> Response:
    archivo = archivos_privados.obtener(db, archivo_id)
    puede = PERMISOS.get(archivo.recurso_tipo) if archivo and archivo.recurso_id else None
    if archivo is None or puede is None or not puede(db, archivo, sesion.cuenta_id):
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)
    if modulos.impedimento(db, MODULO[archivo.recurso_tipo]) is not None:
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)
    return _entregar(request, archivo)


@router.post("/admin/area/archivos", status_code=201)
async def subir_desde_el_panel(
    request: Request,
    para: ParaPanel = "quedada",
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return await _guardar(request, db, Actor("administrador", sesion.administrador_id), para)


@router.head("/admin/area/archivos/{archivo_id}", include_in_schema=False)
@router.get("/admin/area/archivos/{archivo_id}", response_class=Response)
def descargar_desde_el_panel(
    request: Request,
    archivo_id: int = Path(ge=1, le=ARCHIVO_ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> Response:
    """La administración, sin mirar la audiencia; un archivo suelto no es de nadie todavía."""
    archivo = archivos_privados.obtener(db, archivo_id)
    if archivo is None or archivo.recurso_id is None:
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)
    return _entregar(request, archivo)
