"""Pedidos en el panel: `/api/admin/area/pedidos…` (feature 022 · US8 y US10).

Ninguna ruta devuelve dinero: los reembolsos se hacen en Stripe y aquí se reflejan (FR-023).
"""

from typing import Any

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import ajustes, requiere_admin, requiere_escritura
from app.api.deps_area import area_activa, datos_admitidos
from app.core.db import get_db
from app.schemas.area_articulos import (
    EstadoPedido,
    MotivoEntrada,
    PasoEntrada,
    pedido_fila,
    pedido_panel,
)
from app.schemas.area_ventajas import ID_MAXIMO
from app.services import membresia, pagos, pedidos
from app.services.sesiones import SesionValida

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin-pedidos"], dependencies=[Depends(area_activa)]
)

PEDIDO_ID_MAXIMO = 2**63 - 1


def _ficha(db: Session, pedido_id: int) -> dict[str, Any]:
    vista = pedidos.ver(db, pedido_id)
    pago = pagos.vistas(db, [vista.pago])[vista.pago.id] if vista.pago else None
    return pedido_panel(vista, pago, *pedidos.historial(db, pedido_id))


@router.get("/pedidos")
def listar(
    q: str | None = Query(None, max_length=membresia.BUSQUEDA_MAX),
    campana: int | None = Query(None, ge=1, le=ID_MAXIMO),
    articulo: int | None = Query(None, ge=1, le=ID_MAXIMO),
    cuenta: int | None = Query(None, ge=1, le=ID_MAXIMO),
    estado: EstadoPedido | None = None,
    limite: int = Query(25, ge=1, le=pedidos.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    filtros = pedidos.FiltrosPedidos(q, campana, articulo, cuenta, estado)
    filas, total = pedidos.listar(db, filtros, limite, desplazamiento)
    return {"total": total, "pedidos": [pedido_fila(v) for v in filas]}


@router.get("/pedidos/{pedido_id}")
def ver(
    pedido_id: int = Path(ge=1, le=PEDIDO_ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _ficha(db, pedido_id)


@router.patch("/pedidos/{pedido_id}")
def cambiar_paso(
    datos: PasoEntrada,
    request: Request,
    pedido_id: int = Path(ge=1, le=PEDIDO_ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    with datos_admitidos():
        pedidos.cambiar_paso(
            db,
            ajustes(request),
            sesion.administrador_id,
            pedido_id,
            datos.version,
            datos.estado,
            datos.motivo,
        )
    db.commit()
    return _ficha(db, pedido_id)


@router.post("/pedidos/{pedido_id}/anular")
def anular(
    datos: MotivoEntrada,
    pedido_id: int = Path(ge=1, le=PEDIDO_ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    with datos_admitidos():
        pedidos.anular(db, sesion.administrador_id, pedido_id, datos.version, datos.motivo)
    db.commit()
    return _ficha(db, pedido_id)


@router.post("/pedidos/{pedido_id}/admitir")
def admitir(
    datos: MotivoEntrada,
    request: Request,
    pedido_id: int = Path(ge=1, le=PEDIDO_ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    with datos_admitidos():
        pedidos.admitir(
            db, ajustes(request), sesion.administrador_id, pedido_id, datos.version, datos.motivo
        )
    db.commit()
    return _ficha(db, pedido_id)
