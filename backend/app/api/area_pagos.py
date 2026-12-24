"""Pagos de la cuota en el área del corredor: `/api/area/yo/…` (feature 015, research R15).

Mi membresía, iniciar el pago, Mis pagos, el estado de un pago y anularlo (P26). Lecturas con
`requiere_cuenta` y escrituras con Origin, sesión y CSRF. Con el área apagada, 404 (FR-057).

La 016 añade la renovación automática: contratarla, desactivarla, volver a activarla, descartar
una activación y el portal de Stripe (`contracts/area-renovacion.openapi.yaml`).
"""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query, Request
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import SIN_SESION, ajustes
from app.api.deps_area import (
    SIN_VERIFICAR,
    VENTANA_HORA,
    area_activa,
    clave_limite,
    frenar_si_bloqueado,
    requiere_cuenta,
    requiere_escritura_cuenta,
    requiere_escritura_verificada,
)
from app.core.db import get_db
from app.models import Cuenta, Pago
from app.models.pagos import FINALIDAD_PEDIDO
from app.pagos import obtener_pasarela
from app.pagos.pasarela import Pasarela
from app.schemas.area_articulos import pedido_corredor
from app.schemas.area_membresia import membresia_corredor
from app.schemas.area_pagos import (
    InicioPago,
    automatica_corredor,
    membresia_pagos,
    membresia_resultado,
    pago_corredor,
    pago_resultado,
    plan_membresia,
)
from app.schemas.area_renovacion import CambioRenovacion, renovacion_corredor
from app.services import limites, membresia, modulos, pagos, pedidos, renovacion
from app.services.errores import Conflicto
from app.services.sesiones_cuenta import SesionCuentaValida

router = APIRouter(prefix="/api/area", tags=["area-pagos"], dependencies=[Depends(area_activa)])

# BASE_COMUN §5: 10 inicios de pago por cuenta y hora.
INICIOS_POR_HORA = 10
# Feature 016 (FR-023): cambios de la renovación y aperturas del portal, juntos.
CAMBIOS_POR_HORA = 20
ACEPTACION = "Revisa el campo «aceptación de la renovación automática»."
# Identificadores de `pagos.id` (BigInteger): fuera de rango, 400 y no un error de la base.
ID_MAXIMO = 2**63 - 1


def fabrica_de(request: Request) -> sessionmaker[Session]:
    """Sesiones propias para lo que se hace después de responder (`BackgroundTasks`)."""
    return sessionmaker(bind=request.app.state.engine, expire_on_commit=False)


def resultado(db: Session, pago: Pago) -> dict:
    """Esquema ResultadoPago: número y vigencia solo si el pago concedió una anualidad.

    Si es de un artículo, su pedido, que es de lo que habla la pantalla (022, FR-039).
    """
    vista = pagos.vistas(db, [pago])[pago.id]
    bloque = None
    if vista.con_anualidad:
        bloque = membresia_resultado(membresia.estado(db, pago.cuenta_id))
        if bloque is not None:
            # Convergencia T109 (FR-010): alta o renovación según lo ocurrido al confirmarse.
            bloque["alta"] = pagos.concedio_alta(db, pago)
    pedido = pedidos.de_pago(db, pago.id) if pago.finalidad == FINALIDAD_PEDIDO else None
    return pago_resultado(
        pago, vista, bloque, pedido_corredor(pedido, membresia.ahora_utc()) if pedido else None
    )


@router.get("/yo/membresia")
def mi_membresia(
    request: Request,
    actualizar: bool = False,
    sesion: SesionCuentaValida = Depends(requiere_cuenta),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict:
    """Todo lo que necesita Mi membresía en una llamada (US1, FR-001 y FR-002, P27).

    Con `actualizar`, al volver de Stripe, consulta antes la renovación (016, FR-026).
    """
    if actualizar:
        renovacion.actualizar(db, sesion.cuenta_id, pasarela, ajustes(request))
    cuenta = db.get(Cuenta, sesion.cuenta_id)
    if cuenta is None:
        raise HTTPException(status_code=401, detail=SIN_SESION)
    # Con la contratación cerrada, lo mismo que con la pasarela apagada (025, FR-022).
    d = pagos.datos_membresia(db, cuenta, modulos.ajustes_de_cuota(db, ajustes(request)))
    return membresia_pagos(
        membresia=membresia_corredor(d.estado, d.pago_abierto.id if d.pago_abierto else None),
        pagos_disponibles=d.pagos_disponibles,
        motivo_no_disponible=d.motivo_no_disponible,
        bloqueo=d.bloqueo,
        planes=[plan_membresia(p) for p in d.planes],
        pago_abierto=(
            pago_corredor(d.pago_abierto, d.vista_abierto)
            if d.pago_abierto and d.vista_abierto
            else None
        ),
        finalidad=d.finalidad,
        inicio_previsto=d.inicio_previsto,
        cuenta=d.cuenta,
        renovacion=renovacion_corredor(d.renovacion),
        automatica=automatica_corredor(d.automatica),
    )


def _exigir_aceptacion(modo: str, acepta: bool | None) -> None:
    """La casilla, obligatoria con la automática y fuera de lugar con la manual (FR-003)."""
    if (modo == "automatica" and acepta is not True) or (modo == "manual" and acepta is not None):
        raise HTTPException(status_code=400, detail=ACEPTACION)


def _exigir_contratacion(db: Session) -> None:
    """Cerrada, no empieza nada: ni siquiera cierra el pago que ya estaba abierto (025, R4)."""
    if modulos.estado(db, "cuota") != modulos.ABIERTO:
        raise Conflicto(pagos.PAGOS_NO_DISPONIBLES)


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
    _exigir_contratacion(db)
    _exigir_aceptacion(datos.renovacion, datos.acepta_renovacion)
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


def _contar_cambio(db: Session, cuenta_id: int) -> None:
    clave = clave_limite("renovacion", cuenta_id)
    frenar_si_bloqueado(db, clave, CAMBIOS_POR_HORA, VENTANA_HORA)
    limites.registrar_fallo(db, clave)
    db.commit()


def _bloque_renovacion(db: Session, cuenta_id: int) -> dict:
    db.expire_all()
    cuenta = db.get_one(Cuenta, cuenta_id)
    return renovacion_corredor(
        renovacion.estado_renovacion(db, cuenta, membresia.estado(db, cuenta_id))
    )


@router.post("/yo/renovacion")
def cambiar_renovacion(
    datos: CambioRenovacion,
    request: Request,
    sesion: SesionCuentaValida = Depends(requiere_escritura_cuenta),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict:
    """Desactiva la siguiente renovación o la vuelve a activar (016 · US3, FR-022–FR-024).

    Desactivarla no exige el correo verificado: nadie puede quedarse sin poder parar un cargo.
    """
    _exigir_aceptacion(datos.modo, datos.acepta_renovacion)
    if datos.modo == "automatica" and not sesion.verificada:
        raise HTTPException(status_code=403, detail=SIN_VERIFICAR)
    if datos.modo == "automatica":  # desactivarla es una salida: vale siempre
        _exigir_contratacion(db)
    _contar_cambio(db, sesion.cuenta_id)
    try:
        renovacion.cambiar_modo(
            db, sesion.cuenta_id, datos.modo, datos.version, pasarela, ajustes(request)
        )
    except renovacion.RenovacionNoCambiada:
        db.rollback()
        raise HTTPException(status_code=503, detail=renovacion.NO_SE_PUDO_CAMBIAR) from None
    return _bloque_renovacion(db, sesion.cuenta_id)


@router.post("/yo/renovacion/descartar")
def descartar_activacion(
    request: Request,
    sesion: SesionCuentaValida = Depends(requiere_escritura_cuenta),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict:
    """Descarta una activación sin terminar, cerrándola antes en Stripe (016 · US6, FR-019)."""
    _contar_cambio(db, sesion.cuenta_id)
    try:
        renovacion.descartar(db, sesion.cuenta_id, pasarela, ajustes(request))
    except renovacion.RenovacionNoCambiada:
        db.rollback()
        raise HTTPException(status_code=503, detail=renovacion.NO_SE_PUDO_CAMBIAR) from None
    return _bloque_renovacion(db, sesion.cuenta_id)


@router.post("/yo/portal")
def abrir_portal(
    request: Request,
    sesion: SesionCuentaValida = Depends(requiere_escritura_cuenta),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict:
    """El portal de Stripe de la propia cuenta (016 · US4, FR-025).

    La dirección da acceso a quien la tenga: no se guarda ni se registra, y ninguna respuesta de
    la API se guarda en caché (`no-store`).
    """
    _contar_cambio(db, sesion.cuenta_id)
    try:
        url = renovacion.abrir_portal(db, sesion.cuenta_id, pasarela, ajustes(request))
    except renovacion.PortalNoDisponible:
        db.rollback()
        raise HTTPException(status_code=503, detail=renovacion.PORTAL_NO_DISPONIBLE) from None
    return {"portal_url": url}


@router.get("/yo/pagos")
def mis_pagos(
    limite: int = Query(20, ge=1, le=pagos.LIMITE_PAGINA),
    desplazamiento: int = Query(0, ge=0, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_cuenta),
    db: Session = Depends(get_db),
) -> dict:
    """Mis pagos, del más reciente al más antiguo, también sin ser socio (US5, FR-038, FR-039)."""
    filas, total = pagos.listar_propios(db, sesion.cuenta_id, limite, desplazamiento)
    return {"total": total, "pagos": [pago_corredor(p, v) for p, v in filas]}


@router.get("/yo/pagos/{pago_id}")
def estado_pago(
    request: Request,
    tareas: BackgroundTasks,
    pago_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_cuenta),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict:
    """Estado de un pago propio para la página de resultado (US3, research R10).

    404 si es de otra cuenta o no existe, sin decir cuál (FR-028). Si sigue abierto, el servidor
    puede consultar Stripe (como mucho cada 5 s por pago) y aplicar el cobro con las reglas de una
    sola vez; la petición en sí no activa nada (FR-013, FR-029).
    """
    pago, pedir_recibo = pagos.consultar(db, sesion.cuenta_id, pago_id, pasarela, ajustes(request))
    if pedir_recibo and pasarela is not None:
        tareas.add_task(pagos.completar_recibo, fabrica_de(request), pasarela, pago.id)
    return resultado(db, pago)


@router.post("/yo/pagos/{pago_id}/anular")
def anular_pago(
    request: Request,
    tareas: BackgroundTasks,
    pago_id: int = Path(ge=1, le=ID_MAXIMO),
    sesion: SesionCuentaValida = Depends(requiere_escritura_cuenta),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict:
    """Anula un pago propio sin terminar, cerrándolo antes en Stripe (US6, P26, research R11).

    404 si es de otra cuenta o no existe; 409 si ya no está pendiente; 503 si Stripe no lo cierra
    (sigue abierto). Si Stripe dice que ya se cobró, devuelve el pago confirmado (US6.3).
    """
    try:
        pago, pedir_recibo = pagos.anular(db, sesion.cuenta_id, pago_id, pasarela, ajustes(request))
    except pagos.PagoNoAnulado:
        db.rollback()
        raise HTTPException(status_code=503, detail=pagos.NO_SE_PUDO_ANULAR) from None
    if pedir_recibo and pasarela is not None:
        tareas.add_task(pagos.completar_recibo, fabrica_de(request), pasarela, pago.id)
    return resultado(db, pago)
