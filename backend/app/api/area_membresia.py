"""Membresía y carnet del corredor: `/api/area/planes` y `/api/area/yo/carnet` (feature 014).

Contrato: `contracts/area-membresia.openapi.yaml`. Con el área apagada, 404 (FR-047). La cookie
del panel no abre ninguna de estas rutas.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import ajustes
from app.api.deps_area import SIN_MEMBRESIA, area_activa, requiere_cuenta, requiere_socio
from app.core.db import get_db
from app.models import Cuenta
from app.schemas.area_membresia import carnet_corredor, plan_area
from app.services import carnets, membresia, modulos, planes
from app.services.sesiones_cuenta import SesionCuentaValida

router = APIRouter(prefix="/api/area", tags=["area-membresia"], dependencies=[Depends(area_activa)])


@router.get("/planes")
def planes_del_area(
    request: Request,
    _: SesionCuentaValida = Depends(requiere_cuenta),
    db: Session = Depends(get_db),
) -> dict:
    """Modalidades visibles para «Hazte socio» y «Renovar», sin referencias de precio (FR-022).

    `contratable` sigue las reglas de la 015 (research R14); si no, lleva su motivo.
    """
    s = modulos.ajustes_de_cuota(db, ajustes(request))
    return {"planes": [plan_area(p, s) for p in planes.listar(db, solo_visibles=True)]}


@router.get("/yo/carnet")
def mi_carnet(
    request: Request,
    sesion: SesionCuentaValida = Depends(requiere_socio),
    db: Session = Depends(get_db),
) -> dict:
    """Carnet del socio vigente con el QR como trazado SVG (US2, FR-017–FR-019, research R8).

    Con el socio bloqueado se vuelve a calcular el estado (la membresía pudo cambiar desde la
    dependencia). Si no hay carnet vigente, se emite; si su huella no corresponde a la clave
    actual, se regenera y se audita como acción del sistema. El token solo viaja en el QR.
    """
    s = ajustes(request)
    secreto = s.secreto_carnet
    ahora = membresia.ahora_utc()
    socio = membresia.socio_de_cuenta(db, sesion.cuenta_id, bloquear=True)
    estado = membresia.estado(db, sesion.cuenta_id, ahora)
    cuenta = db.get(Cuenta, sesion.cuenta_id)
    if socio is None or cuenta is None or cuenta.estado != "activa" or estado.estado != "activa":
        db.rollback()
        raise HTTPException(status_code=403, detail=SIN_MEMBRESIA)
    carnet = carnets.vigente_de(db, socio.id, bloquear=True)
    token = carnets.token_vigente(secreto, carnet) if carnet else None
    if carnet is None:
        carnet = carnets.emitir(db, socio.id, secreto)
    elif token is None:
        carnet = carnets.regenerar(
            db, socio, secreto, "sistema", None, causa="secreto", ahora=ahora
        )
    if token is None:
        token = carnets.derivar_token(secreto, carnet.id)
    db.commit()
    db.refresh(carnet)
    qr = carnets.trazado_qr(carnets.url_verificador(s, token))
    return carnet_corredor(cuenta, estado, carnet, qr)
