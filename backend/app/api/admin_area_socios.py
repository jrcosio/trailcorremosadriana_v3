"""Panel de socios del Área Peñasagra: resumen, socios, anualidades e invitaciones.

Feature 014 (research R15–R17; contracts/admin-socios.openapi.yaml). Lecturas con
`requiere_admin` y acciones con `requiere_escritura` (Origin → sesión → CSRF). Una cookie de
corredor no abre nada de aquí (401). Con el área apagada, 404 (FR-047).
"""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.admin_area_cuentas import completar_cancelaciones, ficha_de_cuenta
from app.api.deps import ajustes, requiere_admin, requiere_escritura
from app.api.deps_area import area_activa
from app.core.db import get_db
from app.models import Administrador, Anualidad, Socio
from app.pagos import obtener_pasarela
from app.pagos.pasarela import Pasarela
from app.schemas.area_avisos import avisos_socio, proceso_panel, resumen_avisos
from app.schemas.area_cuenta import auditoria_panel, resumen_area
from app.schemas.area_membresia import (
    AltaAnualidadEntrada,
    InvitarEntrada,
    MotivoEntrada,
    MotivoVersionEntrada,
    anualidad_panel,
    socio_ficha,
    socio_fila,
)
from app.schemas.area_pasaporte import resumen_pasaporte
from app.schemas.area_quedadas import resumen_quedadas
from app.schemas.area_renovacion import suscripcion_panel
from app.schemas.area_ventajas import resumen_ventajas
from app.services import (
    ajustes_area,
    auditoria,
    avisos,
    avisos_panel,
    carnets,
    conciliacion,
    correo,
    cuentas,
    lotes,
    membresia,
    pagos,
    quedadas,
    renovacion,
    ventajas,
    vinculos,
)
from app.services.cuentas import obtener_cuenta
from app.services.errores import NoEncontrado
from app.services.fechas import MADRID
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
        # Feature 016 (FR-046): la renovación automática y su aceptación.
        suscripcion_panel(renovacion.resumen_panel(db, cuenta, estado, ahora)),
        # Feature 017 (FR-028): sus avisos y los que se le pueden reenviar.
        avisos_socio(avisos_panel.de_socio(db, socio, cuenta, ahora)),
    )


def filtros_socios(
    q: str | None = Query(None, max_length=membresia.BUSQUEDA_MAX),
    estado: Literal["sin_membresia", "pendiente", "activa", "caducada", "suspendida"] | None = None,
    estado_cuenta: Literal["activa", "suspendida", "baja"] | None = None,
    plan: Literal["base", "colaborador"] | None = None,
    renovacion: Literal["manual", "automatica"] | None = None,
    origen_alta: Literal["stripe", "manual", "cortesia"] | None = None,
    alta_desde: date | None = None,
    alta_hasta: date | None = None,
    vence_desde: date | None = None,
    vence_hasta: date | None = None,
    caducan_en_dias: int | None = Query(None, ge=1, le=membresia.CADUCAN_MAX),
    admin_desde: date | None = None,
    admin_hasta: date | None = None,
) -> membresia.FiltrosSocios:
    """Los filtros del listado y de la exportación (US5, research R15).

    Feature 015 · US7: `admin_desde`/`admin_hasta`, para el indicador «Por administración».
    """
    return membresia.FiltrosSocios(
        q=q,
        estado=estado,
        estado_cuenta=estado_cuenta,
        plan=plan,
        renovacion=renovacion,
        origen_alta=origen_alta,
        alta_desde=alta_desde,
        alta_hasta=alta_hasta,
        vence_desde=vence_desde,
        vence_hasta=vence_hasta,
        caducan_en_dias=caducan_en_dias,
        admin_desde=admin_desde,
        admin_hasta=admin_hasta,
    )


@router.get("/resumen")
def resumen(
    request: Request,
    desde: date | None = None,
    hasta: date | None = None,
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Resumen del área: lo de la 013, el bloque `socios` con su periodo (US8, R15) y el bloque
    `cuotas` del mismo periodo (feature 015 · US7, FR-046).

    Sin fechas, los últimos 30 días; con una sola, la otra se toma del periodo por defecto.
    """
    ahora = membresia.ahora_utc()
    por_defecto = membresia.periodo_por_defecto(ahora)
    inicio, fin = desde or por_defecto[0], hasta or por_defecto[1]
    try:
        socios = membresia.resumen(db, inicio, fin, ahora)
        cuotas = pagos.resumen_cuotas(db, inicio, fin, ajustes(request).estado_pagos, ahora)
        articulos = pagos.resumen_articulos(db, inicio, fin)
    except membresia.DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    return {
        **resumen_area(
            cuentas.contar_cuentas(db), correo.contar_por_estado(db), correo.estado_proceso(db)
        ),
        "socios": socios,
        "cuotas": cuotas,
        # Feature 022 (FR-040): las ventas, aparte de las cuotas.
        "articulos": articulos,
        # Feature 018 · US7 (FR-029).
        "ventajas": resumen_ventajas(ventajas.resumen(db, ahora)),
        # Feature 019 (FR-047).
        "pasaporte": resumen_pasaporte(
            ajustes_area.leer(db).pasaporte_acceso,
            ajustes_area.leer(db).pasaporte_en_pausa,
            vinculos.contar(db, "pendiente"),
            vinculos.contar(db, "en_revision"),
        ),
        # Feature 020 (FR-039).
        "quedadas": resumen_quedadas(
            quedadas.contar(db, "proximas", ahora), quedadas.contar(db, "sin_organizador", ahora)
        ),
        # Feature 017 · US8 (FR-037–FR-039).
        "avisos": resumen_avisos(
            avisos_panel.contar(db, "pendiente"), avisos_panel.contar(db, "fallido")
        ),
        "procesos": [
            proceso_panel(s)
            for s in lotes.salud(db, ajustes_area.leer(db).horas_alerta, ajustes(request), ahora)
        ],
    }


@router.get("/socios")
def listar_socios(
    filtros: membresia.FiltrosSocios = Depends(filtros_socios),
    limite: int = Query(25, ge=1, le=membresia.LIMITE_MAX),
    desplazamiento: int = Query(0, ge=0),
    _: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Listado paginado y filtrado en la base, por número ascendente (FR-031)."""
    try:
        filas, total = membresia.listar_socios(db, filtros, limite, desplazamiento)
    except membresia.DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    return {
        "elementos": [socio_fila(f) for f in filas],
        "total": total,
        "limite": limite,
        "desplazamiento": desplazamiento,
    }


@router.get("/socios/exportar")
def exportar_socios(
    filtros: membresia.FiltrosSocios = Depends(filtros_socios),
    sesion: SesionValida = Depends(requiere_admin),
    db: Session = Depends(get_db),
) -> Response:
    """CSV del filtro, auditado (FR-033, research R22).

    Con `requiere_admin`, como las lecturas: la cookie `SameSite=Strict` del panel impide que
    otra web dispare la descarga.
    """
    ahora = membresia.ahora_utc()
    try:
        contenido = membresia.exportar_csv(db, filtros, sesion.administrador_id, ahora)
    except membresia.DatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    nombre = f"socios-{ahora.astimezone(MADRID).date().isoformat()}.csv"
    return Response(
        content=contenido.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


@router.get("/socios/{socio_id}")
def ver_socio(
    socio_id: int, _: SesionValida = Depends(requiere_admin), db: Session = Depends(get_db)
) -> dict:
    return ficha_socio(db, socio_id)


def _accion_socio(db: Session, socio_id: int, hacer) -> dict:
    """Ejecuta una acción con motivo: 400 si el motivo no vale; 404 y 409 los da el servicio."""
    try:
        hacer()
    except membresia.DatoInvalido as error:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.commit()
    return ficha_socio(db, socio_id)


@router.post("/socios/{socio_id}/suspender")
def suspender_socio(
    socio_id: int,
    datos: MotivoVersionEntrada,
    request: Request,
    sesion: SesionValida = Depends(requiere_escritura),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict:
    """Suspende la membresía con motivo y versión (US6, FR-034, research R6).

    Desactiva su renovación automática y para los cargos en Stripe (016, P28).
    """
    ficha = _accion_socio(
        db,
        socio_id,
        lambda: membresia.suspender(
            db, socio_id, datos.motivo, datos.version, sesion.administrador_id
        ),
    )
    completar_cancelaciones(request, db, pasarela, ficha["cuenta_id"])
    return ficha_socio(db, socio_id)


@router.post("/socios/{socio_id}/reactivar")
def reactivar_socio(
    socio_id: int,
    datos: MotivoVersionEntrada,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict:
    """Quita la suspensión; no crea anualidades (FR-034)."""
    return _accion_socio(
        db,
        socio_id,
        lambda: membresia.reactivar(
            db, socio_id, datos.motivo, datos.version, sesion.administrador_id
        ),
    )


@router.post("/socios/{socio_id}/carnet/regenerar")
def regenerar_carnet(
    socio_id: int,
    datos: MotivoEntrada,
    request: Request,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict:
    """Emite otro carnet y el anterior deja de valer al instante (FR-035, research R8)."""
    return _accion_socio(
        db,
        socio_id,
        lambda: membresia.regenerar_carnet(
            db, socio_id, datos.motivo, sesion.administrador_id, ajustes(request).secreto_carnet
        ),
    )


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
    avisos.confirmar(db, anualidad, ajustes(request), membresia.ahora_utc())
    db.commit()
    return ficha_socio(db, socio_id)


@router.post("/anualidades/{anualidad_id}/revocar")
def revocar_anualidad(
    anualidad_id: int,
    datos: MotivoEntrada,
    request: Request,
    sesion: SesionValida = Depends(requiere_escritura),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict:
    """Revoca una anualidad con motivo y devuelve la ficha del socio (US9, FR-036, R7).

    Si no había terminado, desactiva su renovación automática (016, FR-034).
    """
    try:
        anualidad = membresia.revocar_anualidad(
            db, anualidad_id, datos.motivo, sesion.administrador_id
        )
    except membresia.DatoInvalido as error:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(error)) from None
    socio_id = anualidad.socio_id
    db.commit()
    completar_cancelaciones(request, db, pasarela, db.get_one(Socio, socio_id).cuenta_id)
    return ficha_socio(db, socio_id)


@router.post("/socios/{socio_id}/resincronizar")
def resincronizar_socio(
    socio_id: int,
    request: Request,
    sesion: SesionValida = Depends(requiere_escritura),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict:
    """Aplica a la ficha lo que dice Stripe ahora y devuelve los cambios (016 · US8, FR-047)."""
    try:
        cambios = conciliacion.resincronizar(
            db, socio_id, sesion.administrador_id, pasarela, ajustes(request)
        )
    except conciliacion.StripeNoResponde:
        raise HTTPException(status_code=503, detail=conciliacion.STRIPE_NO_RESPONDE) from None
    db.expire_all()
    return {"cambios": cambios, "socio": ficha_socio(db, socio_id)}


@router.post("/cuentas/invitar", status_code=201, response_model=None)
def invitar(
    datos: InvitarEntrada,
    request: Request,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict | JSONResponse:
    """Crea la cuenta de una persona y la invita por correo (US10, decisión P22, research R12).

    Si el correo ya tiene cuenta, 409 con su `cuenta_id` para que el panel enlace a la ficha
    (FR-042): al panel sí se le puede decir; las respuestas públicas siguen siendo uniformes.
    """
    try:
        cuenta = cuentas.crear_e_invitar(
            db, ajustes(request), cuentas.Invitacion(**datos.model_dump()), sesion.administrador_id
        )
    except cuentas.DatoInvalido as error:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(error)) from None
    except cuentas.CorreoOcupado as error:
        db.rollback()
        return JSONResponse({"error": str(error), "cuenta_id": error.cuenta_id}, status_code=409)
    db.commit()
    return ficha_de_cuenta(db, cuenta)


@router.post("/cuentas/{cuenta_id}/reenviar-invitacion")
def reenviar_invitacion(
    cuenta_id: int,
    request: Request,
    sesion: SesionValida = Depends(requiere_escritura),
    db: Session = Depends(get_db),
) -> dict:
    """Envía un enlace nuevo y el anterior deja de valer (FR-045); 409 si no está pendiente."""
    cuenta = cuentas.reenviar_invitacion_desde_panel(
        db, ajustes(request), cuenta_id, sesion.administrador_id
    )
    db.commit()
    return ficha_de_cuenta(db, cuenta)
