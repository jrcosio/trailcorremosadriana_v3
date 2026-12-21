"""Pagos de la cuota en el área del corredor: `/api/area/yo/…` (feature 015, research R15).

Mi membresía, iniciar el pago, Mis pagos, el estado de un pago y anularlo (P26). Lecturas con
`requiere_cuenta` y escrituras con Origin, sesión y CSRF. Con el área apagada, 404 (FR-057).
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import SIN_SESION, ajustes
from app.api.deps_area import (
    VENTANA_HORA,
    area_activa,
    clave_limite,
    frenar_si_bloqueado,
    requiere_cuenta,
    requiere_escritura_verificada,
)
from app.core.db import get_db
from app.models import Cuenta
from app.pagos import obtener_pasarela
from app.pagos.pasarela import Pasarela
from app.schemas.area_membresia import membresia_corredor
from app.schemas.area_pagos import InicioPago, membresia_pagos, pago_corredor, plan_membresia
from app.services import limites, pagos
from app.services.sesiones_cuenta import SesionCuentaValida

router = APIRouter(prefix="/api/area", tags=["area-pagos"], dependencies=[Depends(area_activa)])

# BASE_COMUN §5: 10 inicios de pago por cuenta y hora.
INICIOS_POR_HORA = 10


@router.get("/yo/membresia")
def mi_membresia(
    request: Request,
    sesion: SesionCuentaValida = Depends(requiere_cuenta),
    db: Session = Depends(get_db),
) -> dict:
    """Todo lo que necesita Mi membresía en una llamada (US1, FR-001 y FR-002, P27)."""
    cuenta = db.get(Cuenta, sesion.cuenta_id)
    if cuenta is None:
        raise HTTPException(status_code=401, detail=SIN_SESION)
    d = pagos.datos_membresia(db, cuenta, ajustes(request))
    return membresia_pagos(
        membresia=membresia_corredor(d.estado),
        pagos_disponibles=d.pagos_disponibles,
        motivo_no_disponible=d.motivo_no_disponible,
        bloqueo=d.bloqueo,
        planes=[plan_membresia(p, c, m) for p, c, m in d.planes],
        pago_abierto=(
            pago_corredor(d.pago_abierto, d.vista_abierto)
            if d.pago_abierto and d.vista_abierto
            else None
        ),
        finalidad=d.finalidad,
        inicio_previsto=d.inicio_previsto,
        cuenta=d.cuenta,
    )


@router.post("/yo/checkout", status_code=201)
def iniciar_pago(
    datos: InicioPago,
    request: Request,
    sesion: SesionCuentaValida = Depends(requiere_escritura_verificada),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict:
    """Registra el pago pendiente y abre la página de Stripe (US1, research R5).

    El navegador solo envía la modalidad y la renovación: el importe y el precio salen del plan
    (FR-003). El límite cuenta cada intento, también los rechazados, antes de la transacción.
    """
    clave = clave_limite("pago", sesion.cuenta_id)
    frenar_si_bloqueado(db, clave, INICIOS_POR_HORA, VENTANA_HORA)
    limites.registrar_fallo(db, clave)
    db.commit()
    try:
        inicio = pagos.iniciar(
            db, sesion.cuenta_id, datos.plan, datos.renovacion, pasarela, ajustes(request)
        )
    except pagos.PagoNoIniciado:
        db.rollback()
        raise HTTPException(status_code=503, detail=pagos.NO_SE_PUDO_INICIAR) from None
    return {"pago_id": inicio.pago_id, "checkout_url": inicio.checkout_url}
