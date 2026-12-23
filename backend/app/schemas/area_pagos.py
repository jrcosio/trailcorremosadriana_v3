"""Esquemas de los pagos de la cuota (feature 015, research R15 y R16).

Una función de serialización por audiencia, con exactamente las claves de los contratos
(`contracts/area-pagos.openapi.yaml` y `contracts/admin-pagos.openapi.yaml`). Nunca se devuelve
la entidad, el cliente de Stripe, la clave de idempotencia, el motivo interno de un fallo al
corredor ni ningún dato de tarjeta (FR-054).
"""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import Cuenta, EventoStripe, IncidenciaPago, Pago, PlanSocio
from app.services import pagos as servicio
from app.services import renovacion
from app.services.auditoria import EL_SISTEMA
from app.services.fechas import a_iso
from app.services.membresia import EstadoMembresia


def _fecha(valor: datetime | None) -> str | None:
    return a_iso(valor) if valor else None


def _plan(plan: PlanSocio | None) -> dict[str, str] | None:
    return {"codigo": plan.codigo, "nombre": plan.nombre} if plan else None


# ── Entrada ────────────────────────────────────────────────────────────────────────────────


class InicioPago(BaseModel):
    """`POST /api/area/yo/checkout`. Cualquier otro campo (importe, cuenta, finalidad, estado…)
    da 400 con su nombre: el importe sale siempre del plan, nunca del navegador (FR-003)."""

    model_config = ConfigDict(extra="forbid")

    plan: Literal["base", "colaborador"]
    renovacion: Literal["manual", "automatica"]
    # Feature 016 (FR-003): obligatoria con la automática; la comprueba la ruta.
    acepta_renovacion: bool | None = Field(default=None, strict=True)


class ResolverIncidencia(BaseModel):
    """`POST /api/admin/area/incidencias/{id}/resolver` (FR-044)."""

    model_config = ConfigDict(extra="forbid")

    nota: str = Field(max_length=2000)
    version: int = Field(ge=1)


# ── Área del corredor ──────────────────────────────────────────────────────────────────────


def pago_corredor(pago: Pago, vista: servicio.VistaPago) -> dict[str, Any]:
    """Esquema PagoCorredor: sin referencias de Stripe salvo la página para continuar."""
    abierto = servicio.abierto(pago)
    return {
        "id": pago.id,
        "finalidad": pago.finalidad,
        "concepto": vista.concepto(pago),
        "plan": _plan(vista.plan),
        "renovacion": pago.renovacion,
        "importe_centimos": pago.importe_centimos,
        "reembolsado_centimos": pago.reembolsado_centimos,
        "moneda": pago.moneda,
        "estado": pago.estado,
        "estado_texto": vista.texto(pago),
        "abierto": abierto,
        "en_revision": vista.en_revision(pago),
        "creado_en": _fecha(pago.creado_en),
        "pagado_en": _fecha(pago.pagado_en),
        "url_recibo": pago.url_recibo,
        "checkout_url": pago.checkout_url if abierto else None,
    }


def pago_resultado(
    pago: Pago,
    vista: servicio.VistaPago,
    membresia: Mapping[str, Any] | None,
    pedido: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Esquema ResultadoPago: el pago y, solo si concedió una anualidad, número y vigencia.

    De un artículo, su pedido (feature 022).
    """
    return {
        **pago_corredor(pago, vista),
        "membresia": dict(membresia) if membresia else None,
        "pedido": dict(pedido) if pedido else None,
    }


def plan_membresia(opcion: servicio.OpcionPlan) -> dict[str, Any]:
    """Esquema PlanMembresia: sin las referencias de precio."""
    plan = opcion.plan
    return {
        "codigo": plan.codigo,
        "nombre": plan.nombre,
        "descripcion": plan.descripcion,
        "importe_centimos": plan.importe_centimos,
        "moneda": plan.moneda,
        "contratable": bool(opcion.renovaciones),
        "motivo_no_contratable": opcion.motivo,
        "renovaciones": list(opcion.renovaciones),
    }


def automatica_corredor(a: servicio.Automatica) -> dict[str, Any]:
    """Esquema Automatica: lo que hay que saber antes de contratarla (feature 016, FR-002)."""
    return {
        "disponible": a.disponible,
        "motivo": a.motivo,
        "primer_cargo_en": _fecha(a.primer_cargo_en),
        "siguiente_cargo_en": _fecha(a.siguiente_cargo_en),
    }


def membresia_pagos(
    *,
    membresia: Mapping[str, Any],
    pagos_disponibles: bool,
    motivo_no_disponible: str | None,
    bloqueo: Mapping[str, Any] | None,
    planes: Sequence[Mapping[str, Any]],
    pago_abierto: Mapping[str, Any] | None,
    finalidad: str,
    inicio_previsto: datetime | None,
    cuenta: Cuenta,
    renovacion: Mapping[str, Any],
    automatica: Mapping[str, Any],
) -> dict[str, Any]:
    """Esquema MiMembresia: todo lo que necesita Mi membresía en una llamada (R15, P27)."""
    return {
        "membresia": dict(membresia),
        "pagos_disponibles": pagos_disponibles,
        "motivo_no_disponible": motivo_no_disponible,
        "bloqueo": {**bloqueo, "hasta": _fecha(bloqueo.get("hasta"))} if bloqueo else None,
        "planes": [dict(p) for p in planes],
        "pago_abierto": dict(pago_abierto) if pago_abierto else None,
        "finalidad": finalidad,
        "inicio_previsto": _fecha(inicio_previsto),
        "condiciones": {
            "version": cuenta.condiciones_version,
            "aceptadas_en": _fecha(cuenta.condiciones_aceptadas_en),
        },
        "renovacion": dict(renovacion),
        "automatica": dict(automatica),
    }


def membresia_resultado(e: EstadoMembresia) -> dict[str, Any] | None:
    """Bloque `membresia` del resultado: solo con número y vigencia."""
    if e.numero is None or e.vigente_hasta is None:
        return None
    return {"numero": e.numero, "vigente_hasta": _fecha(e.vigente_hasta)}


# ── Panel ──────────────────────────────────────────────────────────────────────────────────


def persona(cuenta: Cuenta, numero_socio: int | None) -> dict[str, Any]:
    """Esquema Persona. Una cuenta dada de baja ya está anonimizada (feature 013)."""
    return {
        "cuenta_id": cuenta.id,
        "nombre": servicio.nombre_persona(cuenta),
        "numero_socio": numero_socio,
        "estado_cuenta": cuenta.estado,
    }


def pago_fila_panel(
    pago: Pago, vista: servicio.VistaPago, quien: Mapping[str, Any]
) -> dict[str, Any]:
    """Esquema PagoFila."""
    return {
        "id": pago.id,
        "persona": dict(quien),
        "plan": _plan(vista.plan),
        "finalidad": pago.finalidad,
        "concepto": vista.concepto(pago),
        "renovacion": pago.renovacion,
        "importe_centimos": pago.importe_centimos,
        "cobrado_centimos": pago.cobrado_centimos,
        "moneda": pago.moneda,
        "reembolsado_centimos": pago.reembolsado_centimos,
        "estado": pago.estado,
        "estado_texto": vista.texto(pago),
        "creado_en": _fecha(pago.creado_en),
        "pagado_en": _fecha(pago.pagado_en),
        "incidencia_abierta": vista.incidencias_abiertas > 0,
        # US8: también en la lista, para no colorear como cobrado lo que está en revisión.
        "en_revision": vista.en_revision(pago),
        "modo_real": pago.modo_real,
    }


def aviso_panel(evento: EventoStripe) -> dict[str, Any]:
    """Esquema AvisoStripe: el registro mínimo, sin cuerpo ni firma (FR-015)."""
    return {
        "id": evento.id,
        "stripe_event_id": evento.stripe_event_id,
        "tipo": evento.tipo,
        "estado": evento.estado,
        "intentos": evento.intentos,
        "recibido_en": _fecha(evento.recibido_en),
        "procesado_en": _fecha(evento.procesado_en),
        "ultimo_error": evento.ultimo_error,
    }


def _datos_incidencia(datos: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Lo esperado y lo recibido sin el cliente de Stripe (`cus_…`), que no sale de la API.

    La incidencia `titular` lo guarda para la investigación del operador; el panel recibe la
    cuenta y el resto de referencias (research R15, FR-054; convergencia T106).
    """
    if datos is None:
        return None
    return {
        clave: {k: v for k, v in valor.items() if k != "cliente"}
        if isinstance(valor, Mapping)
        else valor
        for clave, valor in datos.items()
        if clave != "cliente"
    }


def incidencia_panel(
    inc: IncidenciaPago, quien: Mapping[str, Any] | None, resuelta_por: str | None
) -> dict[str, Any]:
    """Esquema Incidencia. La del cobro recuperado la cierra el sistema (016, FR-028)."""
    if resuelta_por is None and inc.nota_resolucion == renovacion.COBRO_RECUPERADO:
        resuelta_por = EL_SISTEMA
    return {
        "id": inc.id,
        "pago_id": inc.pago_id,
        "persona": dict(quien) if quien else None,
        "tipo": inc.tipo,
        "tipo_texto": servicio.TEXTOS_INCIDENCIA.get(inc.tipo, inc.tipo),
        "detalle": inc.detalle,
        "datos": _datos_incidencia(inc.datos),
        "estado": inc.estado,
        "nota_resolucion": inc.nota_resolucion,
        "resuelta_por": resuelta_por,
        "resuelta_en": _fecha(inc.resuelta_en),
        "creado_en": _fecha(inc.creado_en),
        "version": inc.version,
    }


def pago_ficha_panel(
    pago: Pago,
    vista: servicio.VistaPago,
    quien: Mapping[str, Any],
    anualidad: Mapping[str, Any] | None,
    avisos: Sequence[Mapping[str, Any]],
    incidencias: Sequence[Mapping[str, Any]],
    suscripcion: str | None,
    pedido: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Esquema PagoFicha: referencias de Stripe útiles para soporte, sin el cliente (FR-042)."""
    return {
        **pago_fila_panel(pago, vista, quien),
        "stripe": {
            "checkout": pago.stripe_checkout_id,
            "payment_intent": pago.stripe_payment_intent_id,
            "precio": pago.stripe_price_id,
            "checkout_expira_en": _fecha(pago.checkout_expira_en),
            # Feature 016: para localizarlos en Stripe.
            "factura": pago.stripe_invoice_id,
            "suscripcion": suscripcion,
        },
        "disputa": servicio.DISPUTAS_TEXTO.get(pago.disputa_estado or "", None)
        or ("Abierta" if pago.disputa_estado else None),
        "anualidad": dict(anualidad) if anualidad else None,
        # Feature 022: el pedido de un artículo, con el mismo texto que en su ficha.
        "pedido": dict(pedido) if pedido else None,
        "avisos": [dict(a) for a in avisos],
        "incidencias": [dict(i) for i in incidencias],
        "url_recibo": pago.url_recibo,
        "motivo_fallo": pago.motivo_fallo,
    }


def configuracion_pagos(
    estado_pagos: str,
    planes: Sequence[tuple[PlanSocio, tuple[bool, str | None], tuple[bool, str | None]]],
) -> dict[str, Any]:
    """Esquema Configuracion: el estado de los pagos y los planes con precio, sin secretos.

    De cada plan, si se puede contratar con pago único y con renovación automática (016).
    """
    return {
        "estado_pagos": estado_pagos,
        "planes": [
            {
                "codigo": plan.codigo,
                "nombre": plan.nombre,
                "importe_centimos": plan.importe_centimos,
                "stripe_price_unico": plan.stripe_price_unico,
                "contratable": manual[0],
                "motivo_no_contratable": manual[1],
                "stripe_price_recurrente": plan.stripe_price_recurrente,
                "contratable_automatica": automatica[0],
                "motivo_no_contratable_automatica": automatica[1],
            }
            for plan, manual, automatica in planes
        ],
    }
