"""Artículos exclusivos del socio: `/api/area/campanas`, `/articulos` y `/yo/pedidos` (feature 022).

El catálogo exige cuota vigente en cada petición y, si no la hay, responde lo mismo exista o no lo
que se pide (FR-007). Mis pedidos, solo la sesión: quien ya no es socio conserva lo suyo (US9).
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import ajustes
from app.api.deps_area import (
    SIN_MEMBRESIA,
    area_activa,
    contar_uso,
    datos_admitidos,
    modulo,
    requiere_cuenta,
    requiere_escritura_cuenta,
    requiere_escritura_verificada,
    requiere_socio,
)
from app.core.db import get_db
from app.pagos import obtener_pasarela
from app.pagos.pasarela import Pasarela
from app.schemas.area_articulos import (
    PedidoNuevo,
    articulo_ficha,
    catalogo_corredor,
    pedido_corredor,
)
from app.schemas.area_ventajas import ID_MAXIMO
from app.services import campanas, pagos, pedidos
from app.services.membresia import ahora_utc
from app.services.sesiones_cuenta import SesionCuentaValida

router = APIRouter(
    prefix="/api/area",
    tags=["area-articulos"],
    dependencies=[Depends(area_activa), Depends(modulo("articulos"))],
)

# FR-020: peticiones y anulaciones, juntas.
PEDIDOS_POR_HORA = 20
PEDIDO_ID_MAXIMO = 2**63 - 1


@router.get("/campanas")
def catalogo(
    sesion: SesionCuentaValida = Depends(requiere_socio), db: Session = Depends(get_db)
) -> dict[str, Any]:
    return catalogo_corredor(campanas.catalogo(db, sesion.cuenta_id))


@router.get("/articulos/{articulo_id}")
def ver_articulo(
    request: Request,
    articulo_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_socio),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    disponibles = pasarela is not None and ajustes(request).pagos_disponibles
    return articulo_ficha(campanas.oferta(db, sesion.cuenta_id, articulo_id), disponibles)


@router.get("/yo/pedidos")
def mis_pedidos(
    limite: int = Query(20, ge=1, le=pedidos.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_cuenta),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    filas, total = pedidos.mis_pedidos(db, sesion.cuenta_id, limite, desplazamiento)
    ahora = ahora_utc()
    return {"total": total, "pedidos": [pedido_corredor(v, ahora) for v in filas]}


@router.post("/yo/pedidos", status_code=201)
def pedir(
    datos: PedidoNuevo,
    request: Request,
    response: Response,
    sesion: SesionCuentaValida = Depends(requiere_escritura_verificada),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """201 si crea el pedido; 200 si ya lo tenía vivo con la misma variante (FR-013)."""
    contar_uso(db, "pedido", sesion.cuenta_id, PEDIDOS_POR_HORA)
    try:
        with datos_admitidos():
            hecho = pedidos.pedir(
                db, sesion.cuenta_id, datos.peticion(), pasarela, ajustes(request)
            )
    except pedidos.SinMembresia:
        db.rollback()
        raise HTTPException(status_code=403, detail=SIN_MEMBRESIA) from None
    except pagos.PagoNoIniciado:
        db.rollback()
        raise HTTPException(status_code=503, detail=pagos.NO_SE_PUDO_INICIAR) from None
    if not hecho.creado:
        response.status_code = 200
    vista = pedidos.mio(db, sesion.cuenta_id, hecho.pedido_id)
    return {"pedido": pedido_corredor(vista, ahora_utc()), "checkout_url": hecho.checkout_url}


@router.post("/yo/pedidos/{pedido_id}/anular")
def anular(
    pedido_id: int = Path(ge=1, le=PEDIDO_ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_escritura_cuenta),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Un regalo propio en plazo (P39). El pago sin terminar se anula en `/yo/pagos/{id}/anular`."""
    contar_uso(db, "pedido", sesion.cuenta_id, PEDIDOS_POR_HORA)
    pedidos.anular_propio(db, sesion.cuenta_id, pedido_id)
    db.commit()
    return pedido_corredor(pedidos.mio(db, sesion.cuenta_id, pedido_id), ahora_utc())
