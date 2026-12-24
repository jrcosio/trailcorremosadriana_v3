"""Si Stripe está bien configurado, antes de cobrar de verdad (feature 025, US8; FR-045, R16).

Solo lee: ni cobra, ni crea, ni cambia nada, aquí o en Stripe. Nunca muestra una clave, ni entera ni
en parte.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import PREFIJO_SECRETO_AVISOS, PREFIJOS_CLAVE_STRIPE, Settings
from app.correo.plantillas import importe_en_euros
from app.models import EventoStripe, PlanSocio
from app.pagos.pasarela import Pasarela
from app.services import planes
from app.services.estado_area import Estado, cuando

MODOS = {False: "de pruebas", True: "real"}
# Cada forma de renovar, el campo de su precio y cómo se llama.
PRECIOS = (
    ("renovacion_manual", "stripe_price_unico", "pago único"),
    ("renovacion_automatica", "stripe_price_recurrente", "renovación automática"),
)


def _claves(ajustes: Settings, e: Estado) -> None:
    real = ajustes.stripe_modo_real
    produccion = not ajustes.es_desarrollo
    e.lineas.append(f"Clave de Stripe: modo {MODOS[real]}")
    e.lineas.append(f"Entorno: {ajustes.entorno}")
    if not ajustes.stripe_secret_key.get_secret_value().startswith(PREFIJOS_CLAVE_STRIPE):
        e.atencion.append("STRIPE_SECRET_KEY no es una clave secreta ni restringida (sk_… o rk_…).")
    elif produccion and not real:
        e.atencion.append("La clave es de pruebas: en este servidor nadie paga de verdad.")
    elif real and not produccion:
        e.atencion.append(
            "La clave es real y este no es el servidor de producción: aquí se cobraría de verdad."
        )
    if ajustes.stripe_webhook_secret.get_secret_value().startswith(PREFIJO_SECRETO_AVISOS):
        e.lineas.append("Secreto de los avisos: configurado")
    else:
        e.atencion.append("STRIPE_WEBHOOK_SECRET no es un secreto de avisos (whsec_…).")
    e.lineas.append(
        "Pagos en la web: activos"
        if ajustes.pagos_disponibles
        else "Pagos en la web: apagados (PAGOS_ACTIVOS o AREA_ACTIVA)"
    )


def _avisos(db: Session, ajustes: Settings, e: Estado) -> None:
    """Un aviso solo se guarda si su firma es buena: es la prueba de que el secreto es el suyo."""
    real = ajustes.stripe_modo_real
    ultimo = db.scalar(
        select(EventoStripe)
        .where(EventoStripe.modo_real.is_(real))
        .order_by(EventoStripe.recibido_en.desc(), EventoStripe.id.desc())
        .limit(1)
    )
    if ultimo is None:
        e.lineas.append(f"Último aviso recibido en modo {MODOS[real]}: ninguno")
        e.atencion.append(
            "Todavía no ha llegado ningún aviso de Stripe en este modo: comprueba el webhook con "
            "un pago de prueba o con «Enviar evento de prueba»."
            if not real
            else "Todavía no ha llegado ningún aviso real de Stripe: revisa el webhook del modo "
            "real antes de abrir los pagos."
        )
    else:
        e.lineas.append(
            f"Último aviso recibido en modo {MODOS[real]}: {ultimo.tipo}, "
            f"{cuando(ultimo.recibido_en)}"
        )
    fallidos = db.scalar(
        select(func.count()).select_from(EventoStripe).where(EventoStripe.estado == "error")
    )
    if fallidos:
        e.atencion.append(
            f"Avisos que no se han podido procesar: {fallidos}. Stripe los repite; si siguen "
            "ahí, lanza conciliar-pagos."
        )


def _plan(plan: PlanSocio, ajustes: Settings, pasarela: Pasarela, e: Estado) -> None:
    if plan.importe_centimos is None:
        e.lineas.append(f"Plan «{plan.nombre}»: sin importe, no se puede contratar")
        return
    euros = importe_en_euros(plan.importe_centimos)
    for admite, campo, forma in PRECIOS:
        if not getattr(plan, admite):
            continue
        titulo = f"Plan «{plan.nombre}», {forma}"
        precio_id = getattr(plan, campo)
        if precio_id is None:
            problema: str | None = "No tiene precio de Stripe: no se puede contratar en la web."
        else:
            problema = planes.problema_del_precio(
                campo, precio_id, plan.importe_centimos, ajustes, pasarela
            )
        if problema is None:
            e.lineas.append(f"{titulo}: {euros}, coincide con Stripe")
        else:
            e.lineas.append(f"{titulo}: {euros}")
            e.atencion.append(f"{titulo}: {problema}")


def mirar(db: Session, ajustes: Settings, pasarela: Pasarela) -> Estado:
    e = Estado()
    _claves(ajustes, e)
    _avisos(db, ajustes, e)
    visibles = planes.listar(db, solo_visibles=True)
    db.expunge_all()
    db.commit()  # sin transacción abierta mientras contesta Stripe
    try:
        for plan in visibles:
            _plan(plan, ajustes, pasarela, e)
    except planes.StripeNoResponde:
        e.atencion.append("Stripe no responde: no se han podido comprobar todos los precios.")
    return e
