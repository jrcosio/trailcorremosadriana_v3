"""Ámbito corredor del Área Peñasagra: `/api/area/*` (contracts/area-cuenta.openapi.yaml).

Con el área apagada, todas las rutas responden 404 (dependencia `area_activa`, FR-047).
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import ajustes, requiere_origen
from app.api.deps_area import (
    COOKIE_CSRF_CUENTA,
    VENTANA_HORA,
    area_activa,
    clave_limite,
    cuenta_actual,
    frenar_si_bloqueado,
    ip_cliente,
    poner_cookie_csrf,
)
from app.core.db import get_db
from app.core.seguridad import huella, huellas_iguales
from app.schemas.area_cuenta import RegistroEntrada
from app.services import cuentas, limites, sesiones_cuenta
from app.services.sesiones_cuenta import SesionCuentaValida

router = APIRouter(prefix="/api/area", tags=["area"], dependencies=[Depends(area_activa)])


def _invalido(db: Session, error: cuentas.DatoInvalido) -> HTTPException:
    db.rollback()
    return HTTPException(status_code=400, detail=str(error))


@router.post("/cuentas", status_code=201, dependencies=[Depends(requiere_origen)])
def crear_cuenta(datos: RegistroEntrada, request: Request, db: Session = Depends(get_db)) -> dict:
    """US1 (R4): la misma respuesta exista o no el correo; el límite cuenta todos los intentos."""
    s = ajustes(request)
    clave = clave_limite("registro", ip_cliente(request))
    frenar_si_bloqueado(db, clave, s.area_registro_max, VENTANA_HORA)
    limites.registrar_fallo(db, clave)
    db.commit()
    try:
        cuentas.registrar(db, s, cuentas.Registro(**datos.model_dump()))
    except cuentas.DatoInvalido as error:
        raise _invalido(db, error) from None
    db.commit()
    return {"ok": True, "mensaje": cuentas.MENSAJE_REGISTRO}


@router.get("/sesion")
def estado_sesion(
    request: Request,
    response: Response,
    sesion: SesionCuentaValida | None = Depends(cuenta_actual),
    db: Session = Depends(get_db),
) -> dict:
    """Estado de la sesión de corredor; reemite la cookie CSRF si falta o no corresponde (R1)."""
    s = ajustes(request)
    pendientes = not s.condiciones_version
    if sesion is None:
        return {"autenticada": False, "condiciones_pendientes": pendientes}
    actual = request.cookies.get(COOKIE_CSRF_CUENTA) or ""
    if not actual or not huellas_iguales(huella(actual), sesion.csrf_hash):
        csrf = sesiones_cuenta.renovar_csrf(db, sesion.sesion_id)
        restante = max(1, int((sesion.expira_en - datetime.now(UTC)).total_seconds()))
        poner_cookie_csrf(response, csrf, restante, s)
    return {
        "autenticada": True,
        "cuenta": {"nombre": sesion.nombre, "verificada": sesion.verificada},
        "condiciones_pendientes": pendientes,
    }
