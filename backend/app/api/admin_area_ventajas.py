"""Empresas colaboradoras y ventajas en el panel: `/api/admin/area/…` (feature 018).

Lecturas con `requiere_admin`; escrituras con `requiere_escritura` (Origin → sesión → CSRF). Con el
área apagada, 404 (FR-031). No se borra nada: una empresa se archiva y una ventaja se despublica.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.api.deps import requiere_admin, requiere_escritura
from app.api.deps_area import area_activa
from app.core.db import get_db
from app.schemas.area_ventajas import (
    ID_MAXIMO,
    EmpresaAlta,
    EmpresaCambios,
    EmpresaExistente,
    EstadoEmpresa,
    EstadoVentaja,
    VentajaCambios,
    VentajaNueva,
    directorio,
    empresa_fila,
    empresa_panel,
    ventaja_fila,
    ventaja_panel,
)
from app.services import membresia, ventajas
from app.services.membresia import DatoInvalido
from app.services.sesiones import SesionValida

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin-ventajas"], dependencies=[Depends(area_activa)]
)

FALTA_VERSION_WEB = "Revisa el campo «versión»."


# ── Empresas ─────────────────────────────────────────────────────────────────────────────────


@router.get("/empresas")
def listar_empresas(
    q: str | None = Query(None, max_length=membresia.BUSQUEDA_MAX),
    estado: EstadoEmpresa | None = None,
    limite: int = Query(25, ge=1, le=ventajas.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Empresas del área; sin `estado`, las archivadas no salen (FR-027)."""
    filas, total = ventajas.listar_empresas(
        db,
        membresia.ahora_utc(),
        q=q,
        estado=estado,
        limite=limite,
        desplazamiento=desplazamiento,
    )
    return {
        "elementos": [empresa_fila(f) for f in filas],
        "total": total,
        "limite": limite,
        "desplazamiento": desplazamiento,
    }


@router.get("/empresas/disponibles")
def colaboradores_disponibles(
    _: SesionValida = Depends(requiere_admin), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Colaboradores de la web que aún no están en el área (FR-001)."""
    filas, total = ventajas.disponibles(db)
    return {
        "elementos": [
            {"entidad_id": e.id, "nombre": e.nombre, "logo": e.logo, "publicada_web": e.publicada}
            for e in filas
        ],
        "total": total,
    }


def _empresa(db: Session, ficha_id: int) -> dict[str, Any]:
    return empresa_panel(ventajas.obtener_empresa(db, ficha_id, membresia.ahora_utc()))


@router.post("/empresas", status_code=201)
def crear_empresa(
    datos: EmpresaAlta,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Un colaborador de la web, o uno nuevo sin publicar en ella; siempre sin habilitar."""
    alta, admin_id = datos.root, sesion.administrador_id
    if isinstance(alta, EmpresaExistente):
        ficha_id = ventajas.anadir_colaborador(db, alta.entidad_id, admin_id)
    else:
        ficha_id = ventajas.crear_colaborador(db, alta.nombre, alta.logo, alta.web, admin_id)
    db.commit()
    return _empresa(db, ficha_id)


@router.get("/empresas/{empresa_id}")
def ver_empresa(
    empresa_id: int = Path(ge=1, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _empresa(db, empresa_id)


@router.patch("/empresas/{empresa_id}")
def cambiar_empresa(
    datos: EmpresaCambios,
    empresa_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Guarda los campos recibidos, o ninguno; 409 si otra persona ha cambiado la empresa."""
    cambios = datos.recibidos("version", "version_web")
    if ventajas.CAMPOS_WEB.keys() & cambios and datos.version_web is None:
        raise HTTPException(status_code=400, detail=FALTA_VERSION_WEB)
    ventajas.actualizar_empresa(
        db,
        empresa_id,
        cambios,
        datos.version,
        datos.version_web,
        sesion.administrador_id,
        membresia.ahora_utc(),
    )
    db.commit()
    return _empresa(db, empresa_id)


# ── Ventajas ─────────────────────────────────────────────────────────────────────────────────


@router.get("/ventajas")
def listar_ventajas(
    empresa: int | None = Query(None, ge=1, le=ID_MAXIMO),
    estado: EstadoVentaja | None = None,
    q: str | None = Query(None, max_length=membresia.BUSQUEDA_MAX),
    limite: int = Query(25, ge=1, le=ventajas.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Ventajas en el orden del directorio, con su estado de este instante (FR-028)."""
    filas, total = ventajas.listar_ventajas(
        db,
        membresia.ahora_utc(),
        empresa=empresa,
        estado=estado,
        q=q,
        limite=limite,
        desplazamiento=desplazamiento,
    )
    return {
        "elementos": [ventaja_fila(f) for f in filas],
        "total": total,
        "limite": limite,
        "desplazamiento": desplazamiento,
    }


def _ventaja(db: Session, ventaja_id: int) -> dict[str, Any]:
    return ventaja_panel(ventajas.obtener_ventaja(db, ventaja_id, membresia.ahora_utc()))


@router.post("/ventajas", status_code=201)
def crear_ventaja(
    datos: VentajaNueva,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Una ventaja en borrador: publicarla es otra acción (FR-014)."""
    try:
        ventaja_id = ventajas.crear_ventaja(
            db, datos.empresa_id, datos.recibidos("empresa_id"), sesion.administrador_id
        )
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    return _ventaja(db, ventaja_id)


@router.get("/ventajas/{ventaja_id}")
def ver_ventaja(
    ventaja_id: int = Path(ge=1, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _ventaja(db, ventaja_id)


@router.patch("/ventajas/{ventaja_id}")
def cambiar_ventaja(
    datos: VentajaCambios,
    ventaja_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Guarda los campos recibidos y publica o despublica; no manda ningún correo (FR-034)."""
    try:
        ventajas.actualizar_ventaja(
            db, ventaja_id, datos.recibidos("version"), datos.version, sesion.administrador_id
        )
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    return _ventaja(db, ventaja_id)


@router.get("/ventajas/{ventaja_id}/vista-previa")
def vista_previa(
    ventaja_id: int = Path(ge=1, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """La ventaja guardada con la forma que recibe el socio, y si ahora se ve (FR-017)."""
    fila = ventajas.obtener_ventaja(db, ventaja_id, membresia.ahora_utc())
    del_panel = ventaja_fila(fila)
    return {
        "directorio": directorio(ventajas.agrupar([fila])),
        **{c: del_panel[c] for c in ("estado", "estado_texto", "motivo", "modalidad")},
    }
