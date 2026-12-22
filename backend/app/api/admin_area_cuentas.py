"""Panel del Área Peñasagra: `/api/admin/area/*` (US8, R17; contracts/admin-area.openapi.yaml).

Lecturas con `requiere_admin` y acciones con `requiere_escritura` (Origin → sesión → CSRF).
Una cookie de corredor no abre nada de aquí (401). Con el área apagada, todas las rutas
responden 404 (FR-047).
"""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import ajustes, requiere_admin, requiere_escritura
from app.api.deps_area import area_activa
from app.core.db import get_db
from app.models import Administrador, Cuenta
from app.pagos import obtener_pasarela
from app.pagos.pasarela import Pasarela
from app.schemas.area_cuenta import (
    AccionCuentaEntrada,
    auditoria_panel,
    cuenta_panel,
    cuenta_panel_ficha,
)
from app.schemas.area_membresia import membresia_cuenta
from app.services import auditoria, cuentas, membresia, renovacion, sesiones_cuenta
from app.services.sesiones import SesionValida

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin"], dependencies=[Depends(area_activa)]
)

FECHAS_AL_REVES = "La fecha «desde» no puede ser posterior a «hasta»."


def _pagina(elementos: list[dict[str, Any]], total: int, limite: int, desde: int) -> dict:
    return {"elementos": elementos, "total": total, "limite": limite, "desplazamiento": desde}


def ficha_de_cuenta(db: Session, cuenta: Cuenta) -> dict[str, Any]:
    ultimas = auditoria.ultimas_de(db, "cuenta", cuenta.id)
    invito = db.get(Administrador, cuenta.invitada_por) if cuenta.invitada_por else None
    return cuenta_panel_ficha(
        cuenta,
        sesiones_cuenta.contar_activas(db, cuenta.id),
        ultimas,
        auditoria.nombres_administradores(db, ultimas),
        # Feature 014 (US1): estado de la membresía e inicio de una anualidad registrada ahora.
        membresia_cuenta(membresia.estado(db, cuenta.id)),
        # Feature 014 (US10): quién creó la cuenta e invitó a la persona.
        invito.usuario if invito else None,
    )


# El resumen del área pasó a `admin_area_socios.py` con el bloque de socios (014 · US8).


@router.get("/cuentas")
def listar_cuentas(
    q: str | None = Query(None, max_length=cuentas.BUSQUEDA_MAX),
    estado: Literal["activa", "suspendida", "baja"] | None = None,
    verificada: bool | None = None,
    limite: int = Query(25, ge=1, le=100),
    desplazamiento: int = Query(0, ge=0),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict:
    filas, total = cuentas.listar_cuentas(
        db,
        q=q,
        estado=estado,
        verificada=verificada,
        limite=limite,
        desplazamiento=desplazamiento,
    )
    return _pagina([cuenta_panel(c) for c in filas], total, limite, desplazamiento)


@router.get("/cuentas/{cuenta_id}")
def ficha_cuenta(
    cuenta_id: int, _: SesionValida = Depends(requiere_admin), db: Session = Depends(get_db)
) -> dict:
    return ficha_de_cuenta(db, cuentas.obtener_cuenta(db, cuenta_id))


def completar_cancelaciones(
    request: Request, db: Session, pasarela: Pasarela | None, cuenta_id: int
) -> None:
    """Tras el `commit`, para en Stripe los cargos de una renovación desactivada (016, R9).

    Si Stripe falla, la acción ya está hecha y la ficha dice que queda pendiente (FR-038).
    """
    fabrica = sessionmaker(bind=request.app.state.engine, expire_on_commit=False)
    renovacion.completar_en_segundo_plano(fabrica, pasarela, cuenta_id)
    db.expire_all()


def _accion(db: Session, hacer) -> dict:
    """Ejecuta una acción con motivo: 400 si el motivo no vale; 404 y 409 los da el servicio."""
    try:
        cuenta = hacer()
    except cuentas.DatoInvalido as error:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    return ficha_de_cuenta(db, cuenta)


@router.post("/cuentas/{cuenta_id}/suspender")
def suspender(
    cuenta_id: int,
    datos: AccionCuentaEntrada,
    request: Request,
    sesion: SesionValida = Depends(requiere_escritura),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict:
    """Suspende la cuenta y desactiva su renovación automática (016, FR-034)."""
    ficha = _accion(
        db,
        lambda: cuentas.suspender(
            db, cuenta_id, sesion.administrador_id, datos.motivo, datos.version
        ),
    )
    completar_cancelaciones(request, db, pasarela, cuenta_id)
    return ficha


@router.post("/cuentas/{cuenta_id}/reactivar")
def reactivar(
    cuenta_id: int,
    datos: AccionCuentaEntrada,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict:
    return _accion(
        db,
        lambda: cuentas.reactivar(
            db, cuenta_id, sesion.administrador_id, datos.motivo, datos.version
        ),
    )


@router.post("/cuentas/{cuenta_id}/reenviar-verificacion")
def reenviar_verificacion(
    cuenta_id: int,
    request: Request,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict:
    cuentas.reenviar_desde_panel(db, ajustes(request), cuenta_id, sesion.administrador_id)
    db.commit()
    return {"ok": True}


@router.get("/auditoria")
def listar_auditoria(
    entidad: str | None = Query(None, max_length=40),
    entidad_id: str | None = Query(None, max_length=40),
    actor_tipo: Literal["administrador", "cuenta", "sistema"] | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    limite: int = Query(25, ge=1, le=100),
    desplazamiento: int = Query(0, ge=0),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict:
    if desde and hasta and desde > hasta:
        raise HTTPException(status_code=400, detail=FECHAS_AL_REVES)
    filas, total = auditoria.listar(
        db,
        entidad=entidad or None,
        entidad_id=entidad_id or None,
        actor_tipo=actor_tipo,
        desde=desde,
        hasta=hasta,
        limite=limite,
        desplazamiento=desplazamiento,
    )
    nombres = auditoria.nombres_administradores(db, filas)
    return _pagina([auditoria_panel(f, nombres) for f in filas], total, limite, desplazamiento)
