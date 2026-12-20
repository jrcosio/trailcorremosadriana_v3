"""Dependencias del ámbito corredor del Área Peñasagra (feature 013, research R2 y R3).

Paralelas a las del panel (`deps.py`) y con sus propias cookies: la cookie del panel no abre
ninguna ruta del corredor y la del corredor no abre ninguna del panel (FR-013). En escrituras,
el orden es el mismo: Origin (403) → sesión (401) → CSRF (403).
"""

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import SIN_SESION, ajustes, comprobar_csrf, comprobar_origen
from app.core.config import Settings
from app.core.db import get_db
from app.services import sesiones_cuenta
from app.services.sesiones_cuenta import SesionCuentaValida

COOKIE_CUENTA = "penasagra_socio"
COOKIE_CSRF_CUENTA = "penasagra_socio_csrf"

NO_ENCONTRADO = "No encontrado."
SIN_VERIFICAR = "Confirma tu correo para continuar."


def area_activa(request: Request) -> None:
    """Con `AREA_ACTIVA` distinta de «si», todo el área responde 404 (FR-047)."""
    if not ajustes(request).area_encendida:
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)


def cuenta_actual(request: Request, db: Session = Depends(get_db)) -> SesionCuentaValida | None:
    return sesiones_cuenta.validar(db, request.cookies.get(COOKIE_CUENTA))


def requiere_cuenta(
    sesion: SesionCuentaValida | None = Depends(cuenta_actual),
) -> SesionCuentaValida:
    if sesion is None:
        raise HTTPException(status_code=401, detail=SIN_SESION)
    return sesion


def requiere_verificada(
    sesion: SesionCuentaValida = Depends(requiere_cuenta),
) -> SesionCuentaValida:
    if not sesion.verificada:
        raise HTTPException(status_code=403, detail=SIN_VERIFICAR)
    return sesion


def requiere_escritura_cuenta(
    request: Request, db: Session = Depends(get_db)
) -> SesionCuentaValida:
    """Escritura con sesión de corredor: Origin → sesión → CSRF."""
    comprobar_origen(request)
    sesion = sesiones_cuenta.validar(db, request.cookies.get(COOKIE_CUENTA))
    if sesion is None:
        raise HTTPException(status_code=401, detail=SIN_SESION)
    comprobar_csrf(request, sesion)  # solo usa `csrf_hash`
    return sesion


def requiere_escritura_verificada(
    sesion: SesionCuentaValida = Depends(requiere_escritura_cuenta),
) -> SesionCuentaValida:
    if not sesion.verificada:
        raise HTTPException(status_code=403, detail=SIN_VERIFICAR)
    return sesion


def poner_cookies(response: Response, token: str, csrf: str, segundos: int, s: Settings) -> None:
    """Sesión HttpOnly y CSRF legible; SameSite=Strict y Secure según la configuración."""
    for nombre, valor, http_only in (
        (COOKIE_CUENTA, token, True),
        (COOKIE_CSRF_CUENTA, csrf, False),
    ):
        response.set_cookie(
            nombre,
            valor,
            max_age=segundos,
            path="/",
            secure=s.cookie_secure,
            httponly=http_only,
            samesite="strict",
        )


def poner_cookie_csrf(response: Response, csrf: str, segundos: int, s: Settings) -> None:
    response.set_cookie(
        COOKIE_CSRF_CUENTA,
        csrf,
        max_age=segundos,
        path="/",
        secure=s.cookie_secure,
        httponly=False,
        samesite="strict",
    )


def borrar_cookies(response: Response, s: Settings) -> None:
    for nombre, http_only in ((COOKIE_CUENTA, True), (COOKIE_CSRF_CUENTA, False)):
        response.delete_cookie(
            nombre, path="/", secure=s.cookie_secure, httponly=http_only, samesite="strict"
        )
