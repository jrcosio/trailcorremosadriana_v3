"""Avisos, ajustes y plantillas en el panel: `/api/admin/area/…` (feature 017 · US6 y US7).

Lecturas con `requiere_admin`; reintentar, reenviar y cambiar los ajustes, con `requiere_escritura`
(Origin → sesión → CSRF). Con el área apagada, 404 (FR-040). No hay ninguna ruta para redactar un
correo ni para escribir a varias personas (FR-031).
"""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import ajustes, requiere_admin, requiere_escritura
from app.api.deps_area import area_activa
from app.core.db import get_db
from app.correo import ejemplos
from app.correo.plantillas import Bloque, Enlace
from app.models import Socio
from app.schemas.area_avisos import (
    AjustesEntrada,
    EstadoAviso,
    ReenviarEntrada,
    TipoAviso,
    ajustes_panel,
    aviso_panel,
    avisos_socio,
)
from app.services import ajustes_area, avisos_panel, membresia
from app.services.cuentas import obtener_cuenta
from app.services.errores import NoEncontrado
from app.services.membresia import DatoInvalido
from app.services.sesiones import SesionValida

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin-avisos"], dependencies=[Depends(area_activa)]
)

ID_MAXIMO = 2**63 - 1
PLANTILLA_NO_EXISTE = "La plantilla no existe."


@router.get("/avisos")
def listar_avisos(
    estado: EstadoAviso | None = None,
    tipo: TipoAviso | None = None,
    socio: int | None = Query(None, ge=1, le=ID_MAXIMO),
    q: str | None = Query(None, max_length=membresia.BUSQUEDA_MAX),
    desde: date | None = None,
    hasta: date | None = None,
    limite: int = Query(25, ge=1, le=avisos_panel.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Avisos filtrados y paginados en la base, con los totales de cada pestaña (FR-025)."""
    filtros = avisos_panel.FiltrosAvisos(tipo, socio, q, desde, hasta)
    try:
        filas, totales = avisos_panel.listar(db, filtros, estado, limite, desplazamiento)
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    return {
        "elementos": [aviso_panel(f) for f in filas],
        "total": totales[estado] if estado else sum(totales.values()),
        "totales": totales,
        "limite": limite,
        "desplazamiento": desplazamiento,
    }


@router.post("/avisos/{aviso_id}/reintentar")
def reintentar_aviso(
    request: Request,
    aviso_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Un fallido vuelve a la cola con los datos de hoy, o queda omitido (FR-027)."""
    fila, mensaje = avisos_panel.reintentar(db, aviso_id, sesion.administrador_id, ajustes(request))
    db.commit()
    return {"aviso": aviso_panel(fila), "mensaje": mensaje}


@router.post("/socios/{socio_id}/avisos", status_code=201)
def reenviar_aviso(
    datos: ReenviarEntrada,
    request: Request,
    socio_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Reenvía un aviso que procede ahora (FR-029) y devuelve el histórico del socio."""
    avisos_panel.reenviar(db, socio_id, datos.tipo, sesion.administrador_id, ajustes(request))
    db.commit()
    socio = db.get_one(Socio, socio_id)
    cuenta = obtener_cuenta(db, socio.cuenta_id)
    return avisos_socio(avisos_panel.de_socio(db, socio, cuenta, membresia.ahora_utc()))


# ── Ajustes (US7) ────────────────────────────────────────────────────────────────────────────


@router.get("/ajustes")
def ver_ajustes(
    _: SesionValida = Depends(requiere_admin), db: Session = Depends(get_db)
) -> dict[str, Any]:
    return ajustes_panel(ajustes_area.leer(db))


@router.patch("/ajustes")
def cambiar_ajustes(
    datos: AjustesEntrada,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Guarda los ajustes recibidos; 409 si otra persona los ha cambiado (FR-032)."""
    try:
        a = ajustes_area.guardar(db, datos.cambios(), datos.version, sesion.administrador_id)
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    return ajustes_panel(a)


# ── Plantillas, en solo lectura (FR-036) ─────────────────────────────────────────────────────


def _bloque(b: Bloque) -> dict[str, str]:
    return {"texto": b.texto, "url": b.url} if isinstance(b, Enlace) else {"texto": b}


@router.get("/plantillas")
def listar_plantillas(_: SesionValida = Depends(requiere_admin)) -> dict[str, Any]:
    return {
        "plantillas": [
            {"nombre": n, "titulo": e.titulo, "cuando": e.cuando, "asunto": ejemplos.ver(n)[0]}
            for n, e in ejemplos.EJEMPLOS.items()
        ]
    }


@router.get("/plantillas/{nombre}")
def ver_plantilla(nombre: str, _: SesionValida = Depends(requiere_admin)) -> dict[str, Any]:
    ejemplo = ejemplos.EJEMPLOS.get(nombre)
    if ejemplo is None:
        raise NoEncontrado(PLANTILLA_NO_EXISTE)
    asunto, bloques, pie = ejemplos.ver(nombre)
    return {
        "nombre": nombre,
        "titulo": ejemplo.titulo,
        "cuando": ejemplo.cuando,
        "asunto": asunto,
        "bloques": [_bloque(b) for b in bloques],
        "pie": [_bloque(b) for b in pie],
    }
