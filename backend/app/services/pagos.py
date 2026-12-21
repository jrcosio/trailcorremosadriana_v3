"""Pagos de la cuota con Stripe alojado (feature 015).

La decisión de pago se toma solo aquí, en el servidor, con el cobro confirmado por Stripe: ni la
página de retorno, ni un parámetro, ni un botón activan nada (FR-013). Los servicios reciben la
pasarela como argumento y nunca la construyen (research R2).

Esta primera parte reúne los textos y valores derivados comunes al área y al panel (data-model
«Valores derivados» y «Estado en palabras») y la apertura de incidencias.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import case, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Anualidad, IncidenciaPago, Pago, PlanSocio
from app.models.pagos import ESTADOS_ABIERTOS, FINALIDADES_CUOTA
from app.pagos.pasarela import resumir_error as _resumir
from app.services import auditoria

# Estado en palabras, igual en el área y en el panel (data-model; BASE_COMUN §3).
NO_INICIADO = "No iniciado"
PENDIENTE_DE_PAGO = "Pendiente de pago"
PAGADO = "Pagado"
PAGADO_EN_REVISION = "Pagado · en revisión"
PAGADO_REVISADO = "Pagado · revisado por la asociación"
ESTADOS_PAGO_TEXTO = {
    "procesando": "Procesando",
    "fallido": "No se pudo iniciar",
    "expirado": "Caducado",
    "cancelado": "Anulado",
    "reembolsado_parcial": "Reembolsado en parte",
    "reembolsado": "Reembolsado",
    "disputado": "En disputa",
}

# Texto de cada tipo de incidencia en el panel (data-model «Tipos»).
TEXTOS_INCIDENCIA = {
    "importe": "Importe distinto",
    "moneda": "Moneda distinta",
    "plan": "Modalidad distinta",
    "finalidad": "Concepto distinto",
    "titular": "Titular distinto",
    "sesion": "Operación distinta",
    "pago_desconocido": "Pago desconocido",
    "entorno": "Entorno distinto",
    "cuenta_no_activa": "Cuenta no activa",
    "pago_cerrado": "Cobro de un pago cerrado",
    "concesion_fallida": "Anualidad no concedida",
    "duplicado": "Cobro duplicado",
}

FINALIDAD_TEXTO = {"cuota_alta": "Alta", "cuota_renovacion": "Renovación"}


def concepto(nombre_plan: str | None, finalidad: str) -> str:
    """«Cuota anual de socio · Base · Alta» (data-model «Valores derivados»)."""
    if finalidad in FINALIDADES_CUOTA:
        partes = ["Cuota anual de socio", nombre_plan, FINALIDAD_TEXTO[finalidad]]
        return " · ".join(p for p in partes if p)
    return "Pago"


def abierto(pago: Pago) -> bool:
    """Pendiente o procesando con sesión de Stripe: se puede continuar o anular (FR-030)."""
    return pago.estado in ESTADOS_ABIERTOS and pago.stripe_checkout_id is not None


def en_revision(pago: Pago, con_anualidad: bool) -> bool:
    """Pagado sin anualidad enlazada: nunca se presenta como alta (FR-040)."""
    return pago.estado == "pagado" and not con_anualidad


def estado_en_palabras(
    pago: Pago, con_anualidad: bool, incidencias_abiertas: int, incidencias_total: int
) -> str:
    if pago.estado == "pendiente":
        return PENDIENTE_DE_PAGO if pago.stripe_checkout_id else NO_INICIADO
    if pago.estado == "pagado":
        if con_anualidad:
            return PAGADO
        # Revisado solo cuando la asociación ha resuelto todas sus incidencias.
        if incidencias_total and not incidencias_abiertas:
            return PAGADO_REVISADO
        return PAGADO_EN_REVISION
    return ESTADOS_PAGO_TEXTO.get(pago.estado, pago.estado)


@dataclass(frozen=True)
class VistaPago:
    """Lo que hace falta, además del pago, para presentarlo (área y panel)."""

    plan: PlanSocio | None
    con_anualidad: bool
    incidencias_abiertas: int
    incidencias_total: int

    def texto(self, pago: Pago) -> str:
        return estado_en_palabras(
            pago, self.con_anualidad, self.incidencias_abiertas, self.incidencias_total
        )


def vistas(db: Session, pagos: Iterable[Pago]) -> dict[int, VistaPago]:
    """Plan, anualidad e incidencias de varios pagos con tres consultas, sin una por pago."""
    pagos = list(pagos)
    ids = [p.id for p in pagos]
    if not ids:
        return {}
    planes = {
        p.id: p
        for p in db.scalars(
            select(PlanSocio).where(PlanSocio.id.in_({p.plan_id for p in pagos if p.plan_id}))
        )
    }
    con_anualidad = set(db.scalars(select(Anualidad.pago_id).where(Anualidad.pago_id.in_(ids))))
    recuento = {
        fila.pago_id: (fila.abiertas, fila.total)
        for fila in db.execute(
            select(
                IncidenciaPago.pago_id,
                func.count().label("total"),
                func.count(case((IncidenciaPago.estado == "abierta", 1))).label("abiertas"),
            )
            .where(IncidenciaPago.pago_id.in_(ids))
            .group_by(IncidenciaPago.pago_id)
        )
    }
    return {
        p.id: VistaPago(
            plan=planes.get(p.plan_id) if p.plan_id else None,
            con_anualidad=p.id in con_anualidad,
            incidencias_abiertas=recuento.get(p.id, (0, 0))[0],
            incidencias_total=recuento.get(p.id, (0, 0))[1],
        )
        for p in pagos
    }


def resumir_error(exc: BaseException) -> str:
    """Tipo y mensaje recortado a 300 caracteres, sin secretos (`motivo_fallo`, `ultimo_error`)."""
    return _resumir(exc)


def abrir_incidencia(
    db: Session,
    *,
    tipo: str,
    detalle: str,
    pago_id: int | None = None,
    cuenta_id: int | None = None,
    evento_id: int | None = None,
    datos: dict[str, Any] | None = None,
) -> int | None:
    """Abre una incidencia para la administración (US8) dentro de la transacción en curso.

    Si el mismo pago ya tiene una abierta del mismo tipo, no se crea otra (un aviso repetido no
    la duplica, `uq_incidencias_pago_abierta`) y devuelve `None`. `detalle` y `datos` nunca
    llevan datos personales ni secretos: importes, códigos e identificadores de Stripe.
    """
    sentencia = (
        insert(IncidenciaPago)
        .values(
            tipo=tipo,
            detalle=detalle[:500],
            pago_id=pago_id,
            cuenta_id=cuenta_id,
            evento_id=evento_id,
            datos=datos or {},
        )
        .on_conflict_do_nothing(
            index_elements=[IncidenciaPago.pago_id, IncidenciaPago.tipo],
            index_where=text("estado = 'abierta' AND pago_id IS NOT NULL"),
        )
        .returning(IncidenciaPago.id)
    )
    incidencia_id = db.scalar(sentencia)
    if incidencia_id is not None:
        auditoria.registrar(
            db,
            "sistema",
            None,
            "incidencia.abierta",
            "incidencia",
            incidencia_id,
            datos={"tipo": tipo, "pago_id": pago_id},
        )
    return incidencia_id
