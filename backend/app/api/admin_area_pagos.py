"""Cuotas, pagos e incidencias en el panel: `/api/admin/area/…` (feature 015, research R16).

Lecturas con `requiere_admin` y la única escritura (resolver una incidencia) con
`requiere_escritura` y `version`. No hay ninguna ruta que cree, cambie o borre un pago (FR-045).
Con el área apagada, 404 (FR-057). `GET /pagos/configuracion` dice cómo están los pagos en línea
y los precios de los planes, sin ningún secreto (US9, FR-050).
"""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import ajustes, requiere_admin, requiere_escritura
from app.api.deps_area import area_activa
from app.core.db import get_db
from app.schemas.area_pagos import (
    ResolverIncidencia,
    aviso_panel,
    configuracion_pagos,
    incidencia_panel,
    pago_ficha_panel,
    pago_fila_panel,
    persona,
)
from app.services import membresia, pagos, pedidos, planes
from app.services.fechas import MADRID, a_iso
from app.services.membresia import DatoInvalido
from app.services.sesiones import SesionValida

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin-pagos"], dependencies=[Depends(area_activa)]
)

ID_MAXIMO = 2**63 - 1

EstadoFiltro = Literal[
    "pendiente",
    "procesando",
    "pagado",
    "fallido",
    "expirado",
    "cancelado",
    "reembolsado_parcial",
    "reembolsado",
    "disputado",
    "abierto",
    "en_revision",
    "cobrado",
]
TipoIncidencia = Literal[
    "importe",
    "moneda",
    "plan",
    "finalidad",
    "titular",
    "sesion",
    "pago_desconocido",
    "entorno",
    "cuenta_no_activa",
    "pago_cerrado",
    "concesion_fallida",
    "duplicado",
    "factura",
    "cobro_fallido",
    "reembolso",
    "disputa",
    "suscripcion",
]


def filtros_pagos(
    desde: date | None = None,
    hasta: date | None = None,
    pagado_desde: date | None = None,
    pagado_hasta: date | None = None,
    q: str | None = Query(None, max_length=pagos.BUSQUEDA_MAX),
    cuenta: int | None = Query(None, ge=1, le=ID_MAXIMO),
    finalidad: Literal["cuota_alta", "cuota_renovacion", "cuota", "pedido_articulo"] | None = None,
    plan: Literal["base", "colaborador"] | None = None,
    estado: EstadoFiltro | None = None,
    con_incidencia: bool | None = None,
    renovacion: Literal["manual", "automatica"] | None = None,
) -> pagos.FiltrosPagos:
    """Los filtros del listado y de la exportación (US7, research R16)."""
    return pagos.FiltrosPagos(
        desde=desde,
        hasta=hasta,
        pagado_desde=pagado_desde,
        pagado_hasta=pagado_hasta,
        q=q,
        cuenta=cuenta,
        finalidad=finalidad,
        plan=plan,
        estado=estado,
        con_incidencia=con_incidencia,
        renovacion=renovacion,
    )


@router.get("/pagos")
def listar_pagos(
    filtros: pagos.FiltrosPagos = Depends(filtros_pagos),
    limite: int = Query(25, ge=1, le=pagos.LIMITE_PANEL),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Cuotas y pagos filtrados y paginados en la base, con el total real (FR-041)."""
    try:
        filas, vistas, total = pagos.listar_panel(db, filtros, limite, desplazamiento)
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    return {
        "total": total,
        "pagos": [pago_fila_panel(p, vistas[p.id], persona(c, n)) for p, c, n in filas],
    }


@router.get("/pagos/exportar")
def exportar_pagos(
    filtros: pagos.FiltrosPagos = Depends(filtros_pagos),
    sesion: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> Response:
    """CSV del filtro, auditado (FR-043, research R22).

    Con `requiere_admin`, como las lecturas y como el CSV de socios: la cookie `SameSite=Strict`
    del panel impide que otra web dispare la descarga.
    """
    ahora = membresia.ahora_utc()
    try:
        contenido = pagos.exportar_csv(db, filtros, sesion.administrador_id, ahora)
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    nombre = f"pagos-{ahora.astimezone(MADRID).date().isoformat()}.csv"
    return Response(
        content=contenido.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


# Ruta literal antes de `/pagos/{pago_id}`, como `/pagos/exportar`.
@router.get("/pagos/configuracion")
def ver_configuracion(
    request: Request, _: SesionValida = Depends(requiere_admin), db: Session = Depends(get_db)
) -> dict:
    """Estado de los pagos en línea y, por plan, su precio y si se puede contratar (FR-050).

    Solo el estado («desactivados», «sin_configurar», «activos_pruebas» o «activos_reales»):
    ni la clave, ni el secreto de los avisos, ni partes de ellos.
    """
    s = ajustes(request)
    return configuracion_pagos(
        s.estado_pagos,
        [
            (p, planes.contratable(p, s), planes.contratable(p, s, "automatica"))
            for p in planes.listar(db)
        ],
    )


def _anualidad(ficha: pagos.FichaPanel) -> dict[str, Any] | None:
    a = ficha.anualidad
    if a is None:
        return None
    return {
        "id": a.id,
        "socio_id": a.socio_id,
        "numero_socio": ficha.numero_anualidad,
        "inicio": a_iso(a.inicio),
        "fin": a_iso(a.fin),
        "revocada_en": a_iso(a.revocada_en) if a.revocada_en else None,
    }


@router.get("/pagos/{pago_id}")
def ver_pago(
    pago_id: int = Path(ge=1, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Ficha del pago: referencias de Stripe, anualidad, avisos e incidencias (FR-042)."""
    f = pagos.ficha_panel(db, pago_id)
    quien = persona(f.cuenta, f.numero_socio)
    pedido = pedidos.de_pago(db, pago_id)
    return pago_ficha_panel(
        f.pago,
        f.vista,
        quien,
        _anualidad(f),
        [aviso_panel(e) for e in f.avisos],
        [
            incidencia_panel(i, quien, f.administradores.get(i.resuelta_por or 0))
            for i in f.incidencias
        ],
        f.suscripcion,
        {"id": pedido.pedido.id, "estado_texto": pedido.estado_texto} if pedido else None,
    )


@router.get("/incidencias")
def listar_incidencias(
    estado: Literal["abierta", "resuelta"] | None = None,
    tipo: TipoIncidencia | None = None,
    limite: int = Query(25, ge=1, le=pagos.LIMITE_PANEL),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Incidencias de pago, primero las abiertas (FR-044)."""
    filas, nombres, total = pagos.listar_incidencias(db, estado, tipo, limite, desplazamiento)
    return {
        "total": total,
        "incidencias": [
            incidencia_panel(
                i, persona(c, n) if c is not None else None, nombres.get(i.resuelta_por or 0)
            )
            for i, c, n in filas
        ],
    }


@router.post("/incidencias/{incidencia_id}/resolver")
def resolver_incidencia(
    datos: ResolverIncidencia,
    incidencia_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict:
    """Resuelve una incidencia con una nota; el pago no cambia ni se concede nada (FR-044)."""
    try:
        inc = pagos.resolver_incidencia(
            db, incidencia_id, datos.nota, datos.version, sesion.administrador_id
        )
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    cuenta, numero = pagos.persona_de_incidencia(db, inc)
    nombres = pagos.nombres_administradores(db, [inc.resuelta_por])
    respuesta = incidencia_panel(
        inc,
        persona(cuenta, numero) if cuenta is not None else None,
        nombres.get(inc.resuelta_por or 0),
    )
    db.commit()
    return respuesta
