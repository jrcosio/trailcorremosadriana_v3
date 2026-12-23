"""Boletín, documentos y resúmenes en el panel: `/api/admin/area/publicaciones` (feature 023).

Lecturas con `requiere_admin`; escrituras con `requiere_escritura` (Origin → sesión → CSRF). Con el
área apagada, 404. Los archivos que dejan de usarse se borran después de confirmar (R5 y R12).
"""

from typing import Any

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import requiere_admin, requiere_escritura
from app.api.deps_area import area_activa, datos_admitidos
from app.core.db import get_db
from app.models.publicaciones import EJERCICIO_MAXIMO, EJERCICIO_MINIMO
from app.schemas.area_asociacion import (
    Estado,
    PublicacionEdicion,
    PublicacionNueva,
    PublicarEntrada,
    RetirarEntrada,
    Tipo,
    ficha_panel,
    fila_panel,
    publicacion_corredor,
)
from app.schemas.area_ventajas import ID_MAXIMO
from app.services import archivos_privados, publicaciones
from app.services.membresia import BUSQUEDA_MAX
from app.services.sesiones import SesionValida

router = APIRouter(
    prefix="/api/admin/area/publicaciones",
    tags=["area-admin-publicaciones"],
    dependencies=[Depends(area_activa)],
)


def _ficha(db: Session, publicacion_id: int) -> dict[str, Any]:
    return ficha_panel(publicaciones.ficha_panel(db, publicacion_id))


def _borrar_archivos(db: Session, request: Request, sobrantes: list[int]) -> None:
    for archivo_id in sobrantes:
        archivos_privados.borrar_sustituido(db, request.app.state.almacenamiento, archivo_id)


@router.get("")
def listar(
    q: str | None = Query(None, max_length=BUSQUEDA_MAX),
    tipo: Tipo | None = None,
    estado: Estado | None = None,
    ejercicio: int | None = Query(None, ge=EJERCICIO_MINIMO, le=EJERCICIO_MAXIMO),
    limite: int = Query(25, ge=1, le=publicaciones.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    filas, total, ejercicios = publicaciones.listar_panel(
        db,
        q=q,
        tipo=tipo,
        estado=estado,
        ejercicio=ejercicio,
        limite=limite,
        desplazamiento=desplazamiento,
    )
    return {
        "publicaciones": [fila_panel(p) for p in filas],
        "total": total,
        "ejercicios": ejercicios,
    }


@router.post("", status_code=201)
def crear(
    datos: PublicacionNueva,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    with datos_admitidos():
        publicacion_id = publicaciones.crear(db, datos.datos(), sesion.administrador_id)
    db.commit()
    return _ficha(db, publicacion_id)


@router.get("/{publicacion_id}")
def ver(
    publicacion_id: int = Path(ge=1, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _ficha(db, publicacion_id)


@router.patch("/{publicacion_id}")
def editar(
    datos: PublicacionEdicion,
    request: Request,
    publicacion_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    with datos_admitidos():
        sobrantes = publicaciones.editar(
            db,
            publicacion_id,
            datos.version,
            datos.cambios(),
            sesion.administrador_id,
            datos.confirma_audiencia,
        )
    db.commit()
    _borrar_archivos(db, request, sobrantes)
    return _ficha(db, publicacion_id)


@router.delete("/{publicacion_id}", status_code=204)
def borrar(
    request: Request,
    publicacion_id: int = Path(ge=1, le=ID_MAXIMO),
    version: int = Query(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> None:
    archivos = publicaciones.borrar(db, publicacion_id, version, sesion.administrador_id)
    db.commit()
    _borrar_archivos(db, request, archivos)


@router.get("/{publicacion_id}/vista-previa")
def vista_previa(
    publicacion_id: int = Path(ge=1, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Exactamente lo que recibirá su audiencia, en cualquier estado (FR-013)."""
    return publicacion_corredor(publicaciones.detalle(db, publicacion_id))


@router.post("/{publicacion_id}/publicar")
def publicar(
    datos: PublicarEntrada,
    publicacion_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    with datos_admitidos():
        publicaciones.publicar(
            db, publicacion_id, datos.version, sesion.administrador_id, datos.confirma_audiencia
        )
    db.commit()
    return _ficha(db, publicacion_id)


@router.post("/{publicacion_id}/retirar")
def retirar(
    datos: RetirarEntrada,
    publicacion_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    with datos_admitidos():
        publicaciones.retirar(
            db, publicacion_id, datos.version, datos.motivo, sesion.administrador_id
        )
    db.commit()
    return _ficha(db, publicacion_id)
