"""Reembolsos y disputas de los pagos (feature 016, US7, research R16).

Los reembolsos se hacen en Stripe; aquí solo se reflejan. Se copia siempre el estado actual del
cobro, nunca se suma, así que repetir o desordenar los avisos no cambia el resultado (FR-040).
Un reembolso total revoca la anualidad de ese pago; uno parcial y una disputa solo abren una
incidencia (decisión P30). Si el pago es de un artículo, qué pasa con su pedido lo dice
`pedidos.por_reembolso` (decisión P41, feature 022).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.correo.plantillas import importe_en_euros
from app.models import IncidenciaPago, Pago
from app.models.pagos import ESTADOS_COBRADOS, FINALIDAD_PEDIDO
from app.pagos.pasarela import DISPUTA_GANADA, DISPUTA_PERDIDA, CobroPasarela
from app.services import auditoria, membresia, pagos, pedidos, renovacion

MOTIVO_REVOCACION = "Reembolso total de la cuota en Stripe."
REEMBOLSO_FALLIDO = (
    "Un reembolso no ha llegado a hacerse: ahora constan devueltos {devuelto} de {cobrado}."
)
NO_RESTAURADA = " La anualidad revocada no se restaura sola."
REEMBOLSO_TOTAL = "Se ha reembolsado todo el importe ({cobrado}). {efecto}"
REEMBOLSO_PARCIAL = "Se han reembolsado {devuelto} de {cobrado}. {efecto}"
ANUALIDAD_IGUAL = "La anualidad no ha cambiado: revócala si procede."
ANUALIDAD_REVOCADA = "La anualidad que concedió queda revocada."
SIN_ANUALIDAD = "No había ninguna anualidad que revocar."
DISPUTA_ABIERTA = (
    "La persona o su banco han disputado el cobro. Responde en Stripe; {lo_pagado} no ha cambiado."
)
DISPUTA_CERRADA = {
    True: "Se ha perdido la disputa: el banco ha devuelto el dinero. {efecto}",
    False: "La disputa se ha cerrado a favor de la asociación. El pago vuelve a como estaba.",
}
ANUALIDAD_TRAS_DISPUTA = "La anualidad no ha cambiado; revócala si procede."
PEDIDO_TRAS_DISPUTA = "El pedido no ha cambiado: decide con la persona qué hacer con él."


def estado_de(cobrado: int, reembolsado: int, disputa: str | None) -> str:
    """El estado económico de un pago cobrado: manda la disputa abierta o perdida (FR-040)."""
    if disputa is not None and disputa not in DISPUTA_GANADA:
        return "disputado"
    if reembolsado > 0 and reembolsado >= cobrado:
        return "reembolsado"
    return "reembolsado_parcial" if reembolsado > 0 else "pagado"


def _anotar(
    db: Session,
    pago: Pago,
    tipo: str,
    detalle: str,
    datos: dict[str, Any],
    evento_id: int | None,
    *,
    crear: bool = True,
) -> None:
    """Actualiza la incidencia abierta de ese tipo o, si no la hay, la abre."""
    abierta = db.scalar(
        membresia.con_bloqueo(
            select(IncidenciaPago).where(
                IncidenciaPago.pago_id == pago.id,
                IncidenciaPago.tipo == tipo,
                IncidenciaPago.estado == "abierta",
            )
        )
    )
    if abierta is not None:
        abierta.detalle, abierta.datos = detalle, datos
        abierta.version += 1
        db.flush()
    elif crear:
        pagos.abrir_incidencia(
            db,
            tipo=tipo,
            detalle=detalle,
            pago_id=pago.id,
            cuenta_id=pago.cuenta_id,
            evento_id=evento_id,
            datos=datos,
        )


def _aplicar_reembolso(
    db: Session,
    pago: Pago,
    reembolsado: int,
    ajustes: Settings,
    ahora: datetime,
    evento_id: int | None,
) -> None:
    antes, cobrado = pago.reembolsado_centimos, pago.cobrado_centimos
    pago.reembolsado_centimos = reembolsado
    db.flush()
    total = reembolsado >= cobrado
    de_articulo = pago.finalidad == FINALIDAD_PEDIDO
    anualidad = None
    if de_articulo:
        efecto = pedidos.por_reembolso(db, pago, ahora, total)
    elif total:
        anualidad = membresia.revocar_por_reembolso(db, pago.id, MOTIVO_REVOCACION, ahora)
        efecto = ANUALIDAD_REVOCADA if anualidad is not None else SIN_ANUALIDAD
    else:
        efecto = ANUALIDAD_IGUAL
    if total:
        detalle = REEMBOLSO_TOTAL.format(cobrado=importe_en_euros(cobrado), efecto=efecto)
    else:
        plantilla = REEMBOLSO_FALLIDO if reembolsado < antes else REEMBOLSO_PARCIAL
        detalle = plantilla.format(
            devuelto=importe_en_euros(reembolsado),
            cobrado=importe_en_euros(cobrado),
            efecto=efecto,
        )
        if de_articulo and reembolsado < antes:
            detalle += f" {efecto}"
        elif antes >= cobrado:
            detalle += NO_RESTAURADA
    datos = {"esperado": cobrado, "recibido": reembolsado}
    if pago.stripe_payment_intent_id:
        datos["payment_intent"] = pago.stripe_payment_intent_id
    _anotar(db, pago, "reembolso", detalle, datos, evento_id)
    auditoria.registrar(
        db,
        "sistema",
        None,
        "pago.reembolsado",
        "pago",
        pago.id,
        datos={"antes_centimos": antes, "reembolsado_centimos": reembolsado},
    )
    if anualidad is not None and anualidad.fin > ahora:
        renovacion.desactivar_por_sistema(db, pago.cuenta_id, "reembolso", ajustes, ahora)


def _aplicar_disputa(db: Session, pago: Pago, cobro: CobroPasarela, evento_id: int | None) -> None:
    antes = pago.disputa_estado
    pago.disputa_estado = cobro.disputa
    cerrada = cobro.disputa == DISPUTA_PERDIDA or cobro.disputa in DISPUTA_GANADA
    perdida = cobro.disputa == DISPUTA_PERDIDA
    de_articulo = pago.finalidad == FINALIDAD_PEDIDO
    detalle = DISPUTA_CERRADA[perdida] if cerrada else DISPUTA_ABIERTA
    detalle = detalle.format(
        lo_pagado="el pedido" if de_articulo else "la anualidad",
        efecto=PEDIDO_TRAS_DISPUTA if de_articulo else ANUALIDAD_TRAS_DISPUTA,
    )
    datos = {"disputa": cobro.disputa, "recibido": cobro.disputado_centimos}
    if pago.stripe_payment_intent_id:
        datos["payment_intent"] = pago.stripe_payment_intent_id
    _anotar(
        db,
        pago,
        "disputa",
        detalle,
        datos,
        evento_id,
        # Ganarla no pide nada a nadie: solo se actualiza la que siga abierta.
        crear=perdida or not cerrada,
    )
    auditoria.registrar(
        db,
        "sistema",
        None,
        "pago.disputa",
        "pago",
        pago.id,
        datos={"antes": antes, "estado": cobro.disputa},
    )


def aplicar(
    db: Session,
    cobro: CobroPasarela,
    ajustes: Settings,
    ahora: datetime | None = None,
    evento_id: int | None = None,
) -> int | None:
    """Pone al día lo reembolsado y la disputa de un pago. Sin novedades, no cambia nada.

    No hace `commit`. Devuelve el pago, o `None` si el cobro no es de la web (FR-045).
    """
    ahora = ahora or membresia.ahora_utc()
    pago = pagos.bloquear_pago(
        db,
        Pago.stripe_payment_intent_id == cobro.payment_intent,
        Pago.modo_real == cobro.modo_real,
    )
    if pago is None or pago.estado not in ESTADOS_COBRADOS:
        return None
    if pago.sincronizado_en is not None and cobro.consultado_en < pago.sincronizado_en:
        return pago.id  # ya se aplicó un estado más reciente (R5)
    pago.sincronizado_en = cobro.consultado_en
    if cobro.reembolsado_centimos != pago.reembolsado_centimos:
        _aplicar_reembolso(db, pago, cobro.reembolsado_centimos, ajustes, ahora, evento_id)
    if cobro.disputa is not None and cobro.disputa != pago.disputa_estado:
        _aplicar_disputa(db, pago, cobro, evento_id)
    pago.estado = estado_de(pago.cobrado_centimos, pago.reembolsado_centimos, pago.disputa_estado)
    db.flush()
    return pago.id
