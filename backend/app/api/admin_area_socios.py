"""Panel de socios del Área Peñasagra: `/api/admin/area/socios`, anualidades e invitaciones.

Feature 014 (research R15–R17; contracts/admin-socios.openapi.yaml). Lecturas con
`requiere_admin` y acciones con `requiere_escritura` (Origin → sesión → CSRF). Una cookie de
corredor no abre nada de aquí (401). Con el área apagada, 404 (FR-047).
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import ajustes, requiere_admin, requiere_escritura
from app.api.deps_area import area_activa
from app.core.db import get_db
from app.models import Administrador, Anualidad, Socio
from app.schemas.area_cuenta import auditoria_panel
from app.schemas.area_membresia import AltaAnualidadEntrada, anualidad_panel, socio_ficha
from app.services import auditoria, carnets, membresia
from app.services.cuentas import obtener_cuenta
from app.services.errores import NoEncontrado
from app.services.sesiones import SesionValida

router = APIRouter(
    prefix="/api/admin/area", tags=["area-admin-socios"], dependencies=[Depends(area_activa)]
)

SOCIO_NO_EXISTE = "El socio no existe."


def _nombres(db: Session, ids: set[int | None]) -> dict[int, str]:
    validos = {i for i in ids if i is not None}
    if not validos:
        return {}
    consulta = select(Administrador.id, Administrador.usuario).where(Administrador.id.in_(validos))
    return {i: u for i, u in db.execute(consulta).all()}


def ficha_socio(db: Session, socio_id: int) -> dict[str, Any]:
    """Ficha del socio (SocioFicha): datos, estado, historial completo, carnet y auditoría."""
    ahora = membresia.ahora_utc()
    socio = db.get(Socio, socio_id)
    fila = membresia.fila_socio(db, socio_id, ahora) if socio else None
    if socio is None or fila is None:
        raise NoEncontrado(SOCIO_NO_EXISTE)
    cuenta = obtener_cuenta(db, socio.cuenta_id)
    todas = membresia.anualidades_de(db, socio.id)
    planes = membresia.planes_por_id(db)
    estado = membresia.calcular(socio, todas, planes, ahora)
    administradores = _nombres(
        db, {a.registrada_por for a in todas} | {a.revocada_por for a in todas}
    )
    historial = [
        anualidad_panel(a, planes, administradores, ahora)
        for a in sorted(todas, key=lambda a: (a.inicio, a.id), reverse=True)
    ]
    ultimas = auditoria.ultimas_de(db, "socio", socio.id)
    nombres = auditoria.nombres_administradores(db, ultimas)
    return socio_ficha(
        fila,
        cuenta,
        estado,
        socio.version,
        historial,
        carnets.vigente_de(db, socio.id),
        [auditoria_panel(f, nombres) for f in ultimas],
    )


@router.get("/socios/{socio_id}")
def ver_socio(
    socio_id: int, _: SesionValida = Depends(requiere_admin), db: Session = Depends(get_db)
) -> dict:
    return ficha_socio(db, socio_id)


@router.post("/cuentas/{cuenta_id}/anualidades", status_code=201)
def registrar_anualidad(
    cuenta_id: int,
    datos: AltaAnualidadEntrada,
    request: Request,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict:
    """Alta manual o de cortesía (US1, P15): nunca se presenta como un pago en línea."""
    try:
        anualidad: Anualidad = membresia.conceder_anualidad(
            db,
            cuenta_id,
            plan=datos.plan,
            origen=datos.origen,
            importe_centimos=datos.importe_centimos,
            medio=datos.medio,
            motivo=datos.motivo,
            cobrado_el=datos.cobrado_el,
            registrada_por=sesion.administrador_id,
            inicio_previsto=datos.inicio_previsto,
            secreto=ajustes(request).secreto_carnet,
        )
    except membresia.DatoInvalido as error:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(error)) from None
    socio_id = anualidad.socio_id
    db.commit()
    return ficha_socio(db, socio_id)
