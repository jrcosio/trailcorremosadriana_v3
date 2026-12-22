"""Avisos de Stripe: `POST /api/stripe/webhook` (feature 015, research R6).

Sin sesión, Origin ni CSRF: la autenticidad la da la firma `Stripe-Signature` sobre el cuerpo en
bruto (FR-014). Las demás rutas los conservan. Con el área apagada, 404 (FR-057); con
`PAGOS_ACTIVOS=no` sigue procesando, para no perder un cobro ya iniciado (FR-048).

El manejador es asíncrono porque necesita el cuerpo tal como llegó; la base de datos se usa en el
grupo de hilos, como en las demás rutas (BASE_COMUN §6). Solo responde 2xx después del `commit`
(FR-022): ante cualquier fallo deshace, deja el aviso en `error` y responde 500 para que Stripe lo
repita (FR-018).

Los avisos de facturas, suscripciones, reembolsos y disputas (feature 016) solo dicen qué ha
cambiado: antes de procesarlos se pide a Stripe su estado actual, fuera de la transacción.
"""

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, sessionmaker
from starlette.concurrency import run_in_threadpool

from app.api.deps import ajustes
from app.api.deps_area import area_activa
from app.core.config import Settings
from app.core.db import get_db
from app.pagos import obtener_pasarela
from app.pagos.pasarela import (
    AVISO_SESION_COMPLETADA,
    AVISOS_FACTURA,
    AvisoPasarela,
    FirmaInvalida,
    Pasarela,
)
from app.services import pagos, renovacion

router = APIRouter(prefix="/api/stripe", tags=["stripe"], dependencies=[Depends(area_activa)])
registro = logging.getLogger(__name__)

# Cancelaciones pendientes que se intentan con cada aviso (016, FR-038): pocas y baratas.
CANCELACIONES_POR_AVISO = 5


def _error(estado: int, mensaje: str) -> JSONResponse:
    return JSONResponse({"error": mensaje}, status_code=estado)


async def _cuerpo_acotado(request: Request) -> bytes | None:
    """El cuerpo en bruto, o `None` si pasa de 256 KiB (sin leer más de la cuenta)."""
    declarado = request.headers.get("content-length", "")
    if declarado.isdigit() and int(declarado) > pagos.CUERPO_MAXIMO_AVISO:
        return None
    cuerpo = bytearray()
    async for trozo in request.stream():
        cuerpo += trozo
        if len(cuerpo) > pagos.CUERPO_MAXIMO_AVISO:
            return None
    return bytes(cuerpo)


def _procesar(db: Session, aviso: AvisoPasarela, pasarela: Pasarela, s: Settings) -> int | None:
    objetos = pagos.consultar_objetos(db, aviso, pasarela, s)
    pago_id = pagos.procesar_aviso(db, aviso, s, objetos=objetos)
    db.commit()
    return pago_id


def _registrar_fallo(db: Session, aviso: AvisoPasarela, exc: Exception) -> None:
    db.rollback()
    registro.error(
        "No se ha podido procesar el aviso %s (%s): %s",
        aviso.id,
        aviso.tipo,
        pagos.resumir_error(exc),
    )
    try:
        pagos.registrar_error_aviso(db, aviso, exc)
    except Exception as otro:  # la respuesta sigue siendo 500: Stripe lo repetirá
        db.rollback()
        registro.error("Tampoco se ha podido anotar el error: %s", pagos.resumir_error(otro))


@router.post("/webhook")
async def recibir_aviso(
    request: Request,
    tareas: BackgroundTasks,
    db: Session = Depends(get_db),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
):
    """Verifica la firma y aplica el aviso una sola vez (US2, FR-013–FR-022)."""
    cuerpo = await _cuerpo_acotado(request)
    if cuerpo is None:
        return _error(413, pagos.AVISO_DEMASIADO_GRANDE)
    if pasarela is None:
        # Stripe repite el aviso; se aplicará cuando se configure.
        return _error(503, pagos.PAGOS_NO_CONFIGURADOS)
    try:
        aviso = pasarela.verificar_aviso(cuerpo, request.headers.get("stripe-signature"))
    except FirmaInvalida:
        # Sin ningún efecto: ni registro del aviso, ni incidencia, ni cambios (FR-014).
        return _error(400, pagos.FIRMA_NO_VALIDA)
    try:
        pago_id = await run_in_threadpool(_procesar, db, aviso, pasarela, ajustes(request))
    except Exception as exc:
        await run_in_threadpool(_registrar_fallo, db, aviso, exc)
        return _error(500, pagos.AVISO_NO_PROCESADO)
    # Después de responder y con sesiones propias: el recibo, si aún falta (R10), y lo que haya
    # que cancelar en Stripe como consecuencia del aviso (016, R9).
    fabrica = sessionmaker(bind=request.app.state.engine, expire_on_commit=False)
    if pago_id is not None and aviso.tipo in (AVISO_SESION_COMPLETADA, *AVISOS_FACTURA):
        tareas.add_task(pagos.completar_recibo, fabrica, pasarela, pago_id)
    tareas.add_task(
        renovacion.completar_en_segundo_plano, fabrica, pasarela, limite=CANCELACIONES_POR_AVISO
    )
    return {"recibido": True}
