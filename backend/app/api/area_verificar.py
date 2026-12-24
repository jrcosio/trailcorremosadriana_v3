"""Verificador público del carnet: `GET /api/area/verificar/{token}` (feature 014, research R9).

Sin sesión. Siempre 200 con uno de dos cuerpos, `noindex` y `no-referrer`; el token nunca llega a
un registro (research R10). Con el área apagada, 404 (FR-047).

Todas las respuestas de la ruta, también los 404 y los 429, llevan `X-Robots-Tag: noindex` y
`Referrer-Policy: no-referrer`; `Cache-Control: no-store` lo pone el middleware de `/api/*`.
"""

import math
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import ajustes, ip_cliente
from app.api.deps_area import NO_ENCONTRADO, VENTANA_CORTA, area_activa, clave_limite
from app.core.db import get_db
from app.schemas.area_membresia import verificacion
from app.services import carnets, limites

CABECERAS = {"X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer"}
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
# Solo cuentan los resultados no activos y los códigos mal formados (FR-028).
VERIFICAR_CARNET_MAX = 30


def _con_cabeceras(error: HTTPException) -> HTTPException:
    return HTTPException(
        status_code=error.status_code,
        detail=error.detail,
        headers={**(error.headers or {}), **CABECERAS},
    )


def area_activa_verificador(request: Request) -> None:
    """`area_activa` con las cabeceras del verificador también en su 404."""
    try:
        area_activa(request)
    except HTTPException as error:
        raise _con_cabeceras(error) from None


router = APIRouter(
    prefix="/api/area", tags=["area-verificar"], dependencies=[Depends(area_activa_verificador)]
)


def texto_espera(segundos: int) -> str:
    """«Demasiadas comprobaciones. Prueba de nuevo en N minutos.» (research R9)."""
    minutos = max(1, math.ceil(segundos / 60))
    unidad = "minuto" if minutos == 1 else "minutos"
    return f"Demasiadas comprobaciones. Prueba de nuevo en {minutos} {unidad}."


@router.get("/verificar/{token}")
def verificar_carnet(
    token: str, request: Request, response: Response, db: Session = Depends(get_db)
) -> dict:
    """Estado actual del carnet: `activo` con el titular abreviado y la vigencia, o `no_activo`.

    1. El límite se comprueba antes de consultar: durante el bloqueo, también un carnet
       vigente da 429 (FR-028).
    2. Un código mal formado da 404 y cuenta en el límite.
    3. Caducado, suspendido, revocado, regenerado, de una cuenta suspendida o dada de baja y
       desconocido dan exactamente el mismo cuerpo y cuentan en el límite (FR-026).
    """
    clave = clave_limite("verificar-carnet", ip_cliente(request))
    espera = limites.segundos_de_bloqueo(db, clave, VERIFICAR_CARNET_MAX, VENTANA_CORTA)
    if espera:
        db.rollback()
        raise HTTPException(
            status_code=429,
            detail=texto_espera(espera),
            headers={"Retry-After": str(espera), **CABECERAS},
        )
    if not TOKEN.fullmatch(token):
        limites.registrar_fallo(db, clave)
        db.commit()
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO, headers=CABECERAS)
    resultado = carnets.verificar(db, ajustes(request).secreto_carnet, token)
    if resultado.resultado != "activo":
        limites.registrar_fallo(db, clave)
    db.commit()
    response.headers.update(CABECERAS)
    return verificacion(resultado)
