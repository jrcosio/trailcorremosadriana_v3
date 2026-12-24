"""Envíos masivos en el panel: `/api/admin/area/envios` (feature 024).

Lecturas con `requiere_admin`; escrituras con `requiere_escritura` (Origin → sesión → CSRF). Con el
área apagada, 404. Aquí no sale ningún correo: lo hace el servicio de correo (R3).
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import ajustes, requiere_admin, requiere_escritura
from app.api.deps_area import area_activa, contar_uso, datos_admitidos
from app.core.db import get_db
from app.schemas.area_avisos import correo_compuesto
from app.schemas.area_envios import (
    Categoria,
    EnviarEntrada,
    EnvioEdicion,
    EnvioNuevo,
    Estado,
    Grupo,
    ProgramarEntrada,
    PruebaEntrada,
    VersionEntrada,
    fallidos,
    ficha,
    fila,
    prevision,
)
from app.schemas.area_quedadas import MomentoONulo
from app.schemas.area_ventajas import ID_MAXIMO
from app.services import envios
from app.services.audiencias import Audiencia
from app.services.membresia import BUSQUEDA_MAX
from app.services.sesiones import SesionValida

# Pruebas por hora y administrador (FR-006).
PRUEBAS_MAX = 10

router = APIRouter(
    prefix="/api/admin/area/envios",
    tags=["area-admin-envios"],
    dependencies=[Depends(area_activa)],
)

EnvioId = Annotated[int, Path(ge=1, le=ID_MAXIMO)]
Lectura = Annotated[SesionValida, Depends(requiere_admin)]
Escritura = Annotated[SesionValida, Depends(requiere_escritura)]
Base = Annotated[Session, Depends(get_db)]
Limite = Annotated[int, Query(ge=1, le=envios.LIMITE_MAX)]
Desplazamiento = Annotated[int, Query(ge=0, le=ID_MAXIMO)]


def _ficha(db: Session, envio_id: int) -> dict[str, Any]:
    return ficha(envios.ficha(db, envio_id))


@router.get("")
def listar(
    _: Lectura,
    db: Base,
    q: Annotated[str | None, Query(max_length=BUSQUEDA_MAX)] = None,
    estado: Estado | None = None,
    categoria: Categoria | None = None,
    limite: Limite = 25,
    desplazamiento: Desplazamiento = 0,
) -> dict[str, Any]:
    filas, total = envios.listar(
        db,
        q=q,
        estado=estado,
        categoria=categoria,
        limite=limite,
        desplazamiento=desplazamiento,
    )
    return {"envios": [fila(f) for f in filas], "total": total}


@router.post("", status_code=201)
def crear(datos: EnvioNuevo, sesion: Escritura, db: Base) -> dict[str, Any]:
    with datos_admitidos():
        envio_id = envios.crear(db, datos.model_dump(), sesion.administrador_id)
    db.commit()
    return _ficha(db, envio_id)


@router.get("/audiencia")
def prever(
    request: Request,
    _: Lectura,
    db: Base,
    categoria: Categoria,
    audiencia: Grupo,
    plan_id: Annotated[int | None, Query(ge=1, le=ID_MAXIMO)] = None,
    cuando: Annotated[MomentoONulo, Query()] = None,
) -> dict[str, Any]:
    """Lo que se lee mientras se elige y antes de confirmar (FR-012, FR-020)."""
    with datos_admitidos():
        a = Audiencia(categoria, audiencia, plan_id)
        return prevision(envios.prever(db, ajustes(request), a, cuando))


@router.get("/{envio_id}")
def ver(envio_id: EnvioId, _: Lectura, db: Base) -> dict[str, Any]:
    return _ficha(db, envio_id)


@router.patch("/{envio_id}")
def editar(envio_id: EnvioId, datos: EnvioEdicion, sesion: Escritura, db: Base) -> dict[str, Any]:
    with datos_admitidos():
        envios.editar(db, envio_id, datos.version, datos.cambios(), sesion.administrador_id)
    db.commit()
    return _ficha(db, envio_id)


@router.delete("/{envio_id}", status_code=204)
def borrar(
    envio_id: EnvioId,
    version: Annotated[int, Query(ge=1, le=ID_MAXIMO)],
    sesion: Escritura,
    db: Base,
) -> None:
    envios.borrar(db, envio_id, version, sesion.administrador_id)
    db.commit()


@router.get("/{envio_id}/vista-previa")
def vista_previa(envio_id: EnvioId, request: Request, _: Lectura, db: Base) -> dict[str, Any]:
    return correo_compuesto(*envios.vista_previa(db, ajustes(request), envio_id))


@router.get("/{envio_id}/fallidos")
def ver_fallidos(
    envio_id: EnvioId,
    _: Lectura,
    db: Base,
    limite: Limite = 25,
    desplazamiento: Desplazamiento = 0,
) -> dict[str, Any]:
    return fallidos(*envios.fallidos(db, envio_id, limite, desplazamiento))


@router.post("/{envio_id}/prueba", status_code=202)
def probar(
    envio_id: EnvioId, datos: PruebaEntrada, request: Request, sesion: Escritura, db: Base
) -> dict[str, bool]:
    contar_uso(db, "prueba-envio", sesion.administrador_id, PRUEBAS_MAX)
    envios.probar(db, ajustes(request), envio_id, datos.correo, sesion.administrador_id)
    db.commit()
    return {"ok": True}


@router.post("/{envio_id}/enviar")
def enviar(envio_id: EnvioId, datos: EnviarEntrada, sesion: Escritura, db: Base) -> dict[str, Any]:
    envios.programar(db, envio_id, datos.version, datos.destinatarios, sesion.administrador_id)
    db.commit()
    return _ficha(db, envio_id)


@router.post("/{envio_id}/programar")
def programar(
    envio_id: EnvioId, datos: ProgramarEntrada, sesion: Escritura, db: Base
) -> dict[str, Any]:
    with datos_admitidos():
        envios.programar(
            db,
            envio_id,
            datos.version,
            datos.destinatarios,
            sesion.administrador_id,
            datos.cuando,
        )
    db.commit()
    return _ficha(db, envio_id)


@router.post("/{envio_id}/borrador")
def a_borrador(
    envio_id: EnvioId, datos: VersionEntrada, sesion: Escritura, db: Base
) -> dict[str, Any]:
    envios.a_borrador(db, envio_id, datos.version, sesion.administrador_id)
    db.commit()
    return _ficha(db, envio_id)


@router.post("/{envio_id}/cancelar")
def cancelar(
    envio_id: EnvioId, datos: VersionEntrada, sesion: Escritura, db: Base
) -> dict[str, Any]:
    envios.cancelar(db, envio_id, datos.version, sesion.administrador_id)
    db.commit()
    return _ficha(db, envio_id)


@router.post("/{envio_id}/detener")
def detener(
    envio_id: EnvioId, datos: VersionEntrada, sesion: Escritura, db: Base
) -> dict[str, Any]:
    envios.detener(db, envio_id, datos.version, sesion.administrador_id)
    db.commit()
    return _ficha(db, envio_id)


@router.post("/{envio_id}/reintentar")
def reintentar(
    envio_id: EnvioId, datos: VersionEntrada, sesion: Escritura, db: Base
) -> dict[str, Any]:
    envios.reintentar(db, envio_id, datos.version, sesion.administrador_id)
    db.commit()
    return _ficha(db, envio_id)


@router.post("/{envio_id}/duplicar", status_code=201)
def duplicar(envio_id: EnvioId, sesion: Escritura, db: Base) -> dict[str, Any]:
    copia = envios.duplicar(db, envio_id, sesion.administrador_id)
    db.commit()
    return _ficha(db, copia)
