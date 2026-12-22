"""El Pasaporte del corredor: `/api/area/…` (feature 019; `contracts/pasaporte.openapi.yaml`).

Todo exige cuenta con el correo verificado. El ajuste «acceso al Pasaporte» decide además quién
consulta y quién solicita (research R10). Lo de otra cuenta responde 404 (FR-044).
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Response
from sqlalchemy.orm import Session

from app.api.deps import SIN_SESION
from app.api.deps_area import (
    VENTANA_HORA,
    area_activa,
    clave_limite,
    frenar_si_bloqueado,
    requiere_escritura_verificada,
    requiere_verificada,
)
from app.core.db import get_db
from app.schemas.area_pasaporte import (
    RespuestaEntrada,
    SolicitudEntrada,
    mi_solicitud,
    opciones_corredor,
    pasaporte_corredor,
)
from app.schemas.area_ventajas import ID_MAXIMO
from app.services import diploma, limites, membresia, pasaporte, vinculos
from app.services.membresia import DatoInvalido
from app.services.sesiones_cuenta import SesionCuentaValida

router = APIRouter(prefix="/api/area", tags=["area-pasaporte"], dependencies=[Depends(area_activa)])

CERRADO = "El Pasaporte estará disponible próximamente."
SOLO_SOCIOS = "El Pasaporte es para los socios de la asociación."
SOLICITAR_SOCIOS = "Para solicitar una vinculación necesitas una membresía activa."
ENVIOS_MAX = 10
DESCARGAS_MAX = 30


def _acceso(db: Session, sesion: SesionCuentaValida) -> pasaporte.Acceso:
    return pasaporte.acceso(db, sesion.cuenta_id, membresia.ahora_utc())


def puede_consultar(
    sesion: SesionCuentaValida = Depends(requiere_verificada), db: Session = Depends(get_db)
) -> SesionCuentaValida:
    acceso = _acceso(db, sesion)
    if not acceso.consultar:
        raise HTTPException(status_code=403, detail=SOLO_SOCIOS if acceso.abierto else CERRADO)
    return sesion


def _exigir_solicitar(db: Session, sesion: SesionCuentaValida) -> None:
    acceso = _acceso(db, sesion)
    if not acceso.solicitar:
        raise HTTPException(status_code=403, detail=SOLICITAR_SOCIOS if acceso.abierto else CERRADO)


def puede_solicitar(
    sesion: SesionCuentaValida = Depends(requiere_verificada), db: Session = Depends(get_db)
) -> SesionCuentaValida:
    _exigir_solicitar(db, sesion)
    return sesion


def puede_enviar(
    sesion: SesionCuentaValida = Depends(requiere_escritura_verificada),
    db: Session = Depends(get_db),
) -> SesionCuentaValida:
    _exigir_solicitar(db, sesion)
    return sesion


def _contar(db: Session, ambito: str, cuenta_id: int, maximo: int) -> None:
    """Un intento más en la última hora, valga o no; por encima del máximo, 429 (FR-009, FR-035)."""
    clave = clave_limite(ambito, cuenta_id)
    frenar_si_bloqueado(db, clave, maximo, VENTANA_HORA)
    limites.registrar_fallo(db, clave)
    db.commit()


@router.get("/pasaporte/opciones")
def opciones(
    sesion: SesionCuentaValida = Depends(puede_solicitar), db: Session = Depends(get_db)
) -> dict[str, Any]:
    return opciones_corredor(vinculos.opciones(db, sesion.cuenta_id))


@router.get("/yo/pasaporte")
def mi_pasaporte(
    sesion: SesionCuentaValida = Depends(requiere_verificada), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Responde también a quien no puede consultarlo, para que la pantalla explique por qué."""
    acceso = _acceso(db, sesion)
    historial = pasaporte.historial(db, sesion.cuenta_id) if acceso.consultar else None
    return pasaporte_corredor(acceso, historial)


@router.get("/yo/vinculos")
def mis_solicitudes(
    sesion: SesionCuentaValida = Depends(puede_consultar), db: Session = Depends(get_db)
) -> dict[str, Any]:
    return {
        "solicitudes": [mi_solicitud(m) for m in vinculos.mis_solicitudes(db, sesion.cuenta_id)]
    }


@router.post("/yo/vinculos", status_code=201)
def solicitar(
    datos: SolicitudEntrada,
    sesion: SesionCuentaValida = Depends(puede_enviar),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _contar(db, "vinculo", sesion.cuenta_id, ENVIOS_MAX)
    try:
        m = vinculos.solicitar(
            db, sesion.cuenta_id, datos.clasificacion, datos.dorsal, datos.comentario
        )
    except DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    except vinculos.CuentaNoActiva:
        raise HTTPException(status_code=401, detail=SIN_SESION) from None
    db.commit()
    return mi_solicitud(m)


@router.post("/yo/vinculos/{solicitud_id}/respuesta")
def responder(
    datos: RespuestaEntrada,
    solicitud_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(puede_enviar),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _contar(db, "vinculo", sesion.cuenta_id, ENVIOS_MAX)
    m = vinculos.responder(db, sesion.cuenta_id, solicitud_id, datos.respuesta, datos.version)
    db.commit()
    return mi_solicitud(m)


@router.get("/yo/participaciones/{vinculo_id}/diploma", response_class=Response)
def descargar_diploma(
    vinculo_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(puede_consultar),
    db: Session = Depends(get_db),
) -> Response:
    """Lo comprueba todo en cada descarga y no guarda nada (FR-032, FR-035)."""
    p = pasaporte.para_diploma(db, sesion.cuenta_id, vinculo_id)
    _contar(db, "diploma", sesion.cuenta_id, DESCARGAS_MAX)
    return Response(
        diploma.generar(p),
        media_type="application/pdf",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="diploma-{p.anio}-{p.carrera_slug}.pdf"',
        },
    )
