"""Dependencias del ámbito corredor del Área Peñasagra (feature 013, research R2 y R3).

Paralelas a las del panel (`deps.py`) y con sus propias cookies: la cookie del panel no abre
ninguna ruta del corredor y la del corredor no abre ninguna del panel (FR-013). En escrituras,
el orden es el mismo: Origin (403) → sesión (401) → CSRF (403).
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import SIN_SESION, ajustes, comprobar_csrf, comprobar_origen
from app.core.config import Settings
from app.core.db import get_db
from app.core.seguridad import huella
from app.services import designaciones, limites, membresia, modulos, sesiones_cuenta
from app.services.sesiones_cuenta import SesionCuentaValida

COOKIE_CUENTA = "penasagra_socio"
COOKIE_CSRF_CUENTA = "penasagra_socio_csrf"

NO_ENCONTRADO = "No encontrado."
SIN_VERIFICAR = "Confirma tu correo para continuar."
SIN_MEMBRESIA = "No tienes una membresía activa."
DEMASIADOS_INTENTOS = "Demasiados intentos. Espera unos minutos antes de volver a intentarlo."

# Ventanas de los límites del área (research R23).
VENTANA_CORTA = timedelta(minutes=15)
VENTANA_HORA = timedelta(minutes=60)


def ip_cliente(request: Request) -> str:
    # Uvicorn (--proxy-headers) ya resuelve la IP real a partir de X-Forwarded-For de Caddy.
    return request.client.host if request.client else "desconocido"


def clave_limite(ambito: str, valor: str | int) -> str:
    """Clave de `limites_login` del área: huella de `area:<ámbito>:<valor>` (BASE_COMUN §5)."""
    return huella(f"area:{ambito}:{valor}")


def frenar_si_bloqueado(db: Session, clave: str, maximo: int, ventana: timedelta) -> None:
    """429 con `Retry-After` si la clave ha agotado sus intentos en la ventana (R23)."""
    espera = limites.segundos_de_bloqueo(db, clave, maximo, ventana)
    if espera:
        db.rollback()
        raise HTTPException(
            status_code=429, detail=DEMASIADOS_INTENTOS, headers={"Retry-After": str(espera)}
        )


def contar_uso(db: Session, ambito: str, cuenta_id: int, maximo: int) -> None:
    """Un intento más de esa cuenta en la última hora, valga o no; por encima del máximo, 429."""
    clave = clave_limite(ambito, cuenta_id)
    frenar_si_bloqueado(db, clave, maximo, VENTANA_HORA)
    limites.registrar_fallo(db, clave)
    db.commit()


@contextmanager
def datos_admitidos() -> Iterator[None]:
    """Un dato que el servicio no admite es un 400 con el nombre del campo."""
    try:
        yield
    except membresia.DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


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


def exigir_modulo(db: Session, clave: str, *, escribir: bool = False) -> None:
    """403 con el motivo si el módulo está cerrado o, para escribir, en pausa (feature 025, R2)."""
    motivo = modulos.impedimento(db, clave, escribir=escribir)
    if motivo is not None:
        raise HTTPException(status_code=403, detail=motivo)


def modulo(clave: str) -> Callable[..., None]:
    """Dependencia de un *router* cuyas rutas son de un módulo (feature 025, FR-020 y FR-021).

    Cerrado no se lee ni se escribe, y en pausa no se escribe, salvo lo que `modulos` declara que
    vale siempre. Sin sesión no decide nada: responde la ruta, con su 401 de siempre.
    """

    def comprobar(
        request: Request,
        sesion: SesionCuentaValida | None = Depends(cuenta_actual),
        db: Session = Depends(get_db),
    ) -> None:
        if sesion is None:
            return
        ruta = f"{request.method} {request.scope['route'].path}"
        if ruta in modulos.SALIDAS or ruta in modulos.LECTURAS:
            return
        exigir_modulo(db, clave, escribir=request.method not in ("GET", "HEAD"))

    comprobar.modulo = clave  # para reconocerla al recorrer las rutas (`tests/test_modulos.py`)
    return comprobar


def requiere_verificada(
    sesion: SesionCuentaValida = Depends(requiere_cuenta),
) -> SesionCuentaValida:
    if not sesion.verificada:
        raise HTTPException(status_code=403, detail=SIN_VERIFICAR)
    return sesion


def requiere_socio(
    sesion: SesionCuentaValida = Depends(requiere_cuenta), db: Session = Depends(get_db)
) -> SesionCuentaValida:
    """Funciones de socio (carnet): membresía activa y cuenta activa (feature 014, FR-004).

    El estado se calcula en esta misma petición: en el instante del vencimiento deja de valer
    sin ningún proceso programado (FR-003).
    """
    if not membresia.socio_vigente(db, sesion.cuenta_id):
        raise HTTPException(status_code=403, detail=SIN_MEMBRESIA)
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


def requiere_organizador(
    sesion: SesionCuentaValida = Depends(requiere_escritura_verificada),
    db: Session = Depends(get_db),
) -> SesionCuentaValida:
    """Crear quedadas y subir sus tracks (feature 020, FR-019). Se mira en cada petición (FR-003).

    Lo demás no la usa: una quedada ajena responde 404, no 403, y eso lo decide el servicio (R5).
    """
    if not designaciones.vigente(db, sesion.cuenta_id):
        raise HTTPException(status_code=403, detail=designaciones.SIN_DESIGNACION)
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
