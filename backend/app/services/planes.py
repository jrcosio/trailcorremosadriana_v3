"""Planes de socio: Base y Colaborador (feature 014, research R14).

La migración siembra los dos sin importe (FR-037). No hay alta ni borrado. Un plan es
contratable en línea con las reglas de la feature 015 (research R14): importe, visibilidad,
renovación manual, pagos disponibles y precio único. El panel edita nombre, descripción,
importe, visibilidad y renovación manual con control de versión (US7); cambiar el importe no toca
las anualidades, que guardan su propia copia (FR-039). La 015 añade el precio de pago único,
que se comprueba en Stripe antes de guardarlo (US9, research R14).
"""

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.correo.plantillas import importe_en_euros
from app.models import PlanSocio
from app.pagos.pasarela import (
    ErrorPasarela,
    OperacionRechazada,
    Pasarela,
    PrecioInexistente,
)
from app.services import auditoria
from app.services.errores import Conflicto, NoEncontrado
from app.services.membresia import IMPORTE_MAX, DatoInvalido

IMPORTE_PENDIENTE = "Importe pendiente de aprobación."
MODALIDAD_NO_DISPONIBLE = "Esta modalidad no está disponible."
ALTA_INDISPONIBLE = "El alta en línea está temporalmente indisponible."
PLAN_NO_EXISTE = "El plan no existe."
ORDEN = {"base": 0, "colaborador": 1}


def listar(db: Session, solo_visibles: bool = False) -> list[PlanSocio]:
    consulta = select(PlanSocio)
    if solo_visibles:
        consulta = consulta.where(PlanSocio.visible.is_(True))
    return sorted(db.scalars(consulta).all(), key=lambda p: ORDEN.get(p.codigo, 99))


def obtener(db: Session, plan_id: int, bloquear: bool = False) -> PlanSocio:
    consulta = select(PlanSocio).where(PlanSocio.id == plan_id)
    plan = db.scalar(consulta.with_for_update() if bloquear else consulta)
    if plan is None:
        raise NoEncontrado(PLAN_NO_EXISTE)
    return plan


def por_codigo(db: Session, codigo: str) -> PlanSocio | None:
    return db.scalar(select(PlanSocio).where(PlanSocio.codigo == codigo))


def contratable(plan: PlanSocio, ajustes: Settings) -> tuple[bool, str | None]:
    """Se puede pagar en línea, y si no, por qué (feature 015, research R14 y FR-005).

    Por este orden: importe (nunca se inventa), visibilidad y renovación manual (la única de la
    015), y pagos disponibles con su precio único de Stripe.
    """
    if plan.importe_centimos is None:
        return False, IMPORTE_PENDIENTE
    if not (plan.visible and plan.renovacion_manual):
        return False, MODALIDAD_NO_DISPONIBLE
    if not (ajustes.pagos_disponibles and plan.stripe_price_unico):
        return False, ALTA_INDISPONIBLE
    return True, None


# ── Edición desde el panel (US7, FR-038 y FR-039) ─────────────────────────────────────────

NOMBRE_MAX = 60
DESCRIPCION_MAX = 1000
# Campo editable → etiqueta del error, la misma que nombra la validación del esquema.
EDITABLES = {
    "nombre": "nombre",
    "descripcion": "descripción",
    "importe_centimos": "importe",
    "visible": "visibilidad",
    "renovacion_manual": "renovación manual",
    "stripe_price_unico": "referencia de precio único",
}
# Identificador de un precio de Stripe (research R14). El recurrente llega con la 016.
PRECIO_PATRON = re.compile(r"price_[A-Za-z0-9]{1,90}")


def _revisa(campo: str) -> DatoInvalido:
    return DatoInvalido(f"Revisa el campo «{EDITABLES[campo]}».")


def _validar(campo: str, valor: Any) -> Any:
    """Valor limpio de un campo editable; `DatoInvalido` con su etiqueta si no vale."""
    if campo == "importe_centimos":
        if valor is None:
            return None
        if isinstance(valor, bool) or not isinstance(valor, int) or not 1 <= valor <= IMPORTE_MAX:
            raise _revisa(campo)
        return valor
    if campo in ("visible", "renovacion_manual"):
        if not isinstance(valor, bool):
            raise _revisa(campo)
        return valor
    if campo == "stripe_price_unico":
        # Nulo quita el precio; si no, el identificador exacto, sin espacios alrededor.
        if valor is None:
            return None
        if not isinstance(valor, str) or not PRECIO_PATRON.fullmatch(valor):
            raise _revisa(campo)
        return valor
    if not isinstance(valor, str):
        raise _revisa(campo)
    texto = valor.strip()
    if campo == "nombre" and not 1 <= len(texto) <= NOMBRE_MAX:
        raise _revisa(campo)
    if campo == "descripcion" and len(texto) > DESCRIPCION_MAX:
        raise _revisa(campo)
    return texto


# ── Precio de pago único comprobado en Stripe (feature 015 · US9, research R14, FR-049) ──────

PRECIO_SIN_CLAVE = "Sin la clave de Stripe no se puede comprobar el precio."
PRECIO_SIN_IMPORTE = "Fija antes el importe del plan."
PRECIO_INEXISTENTE = "No existe ese precio en Stripe."
PRECIO_RECHAZADO = "Stripe ha rechazado la comprobación del precio. Revisa la clave."
PRECIO_ARCHIVADO = "El precio está archivado en Stripe."
PRECIO_RECURRENTE = "Es un precio recurrente: aquí va uno de pago único."
PRECIO_NO_EUROS = "El precio no está en euros."
PRECIO_DE_PRUEBAS = "El precio es del modo de pruebas y los pagos están en modo real."
PRECIO_REAL = "El precio es del modo real y los pagos están en modo de pruebas."
PRECIO_SIN_IMPORTE_FIJO = "El precio no tiene un importe fijo."
PRECIO_SIN_RESPUESTA = "No se ha podido comprobar el precio en Stripe. Inténtalo de nuevo."


class StripeNoResponde(Exception):
    """Stripe no contesta al comprobar el precio: la ruta responde 503 y no guarda nada."""


def comprobar_precio(
    db: Session,
    plan_id: int,
    cambios: dict[str, Any],
    version: int,
    ajustes: Settings,
    pasarela: Pasarela | None,
) -> None:
    """Comprobación previa al cambio del plan (R14), fuera de cualquier transacción.

    Solo consulta a Stripe si el plan queda con precio y cambia el precio o el importe: quitar
    el precio (nulo) o editar el nombre no llaman a nadie. Primero valida todo (400), y la
    versión, para no consultar en balde; después cierra la transacción de lectura antes de la
    llamada, como al iniciar un pago (R5). Cada motivo es un `Conflicto` (409) con su texto;
    Stripe caído, `StripeNoResponde` (503).
    """
    limpios = {campo: _validar(campo, valor) for campo, valor in cambios.items()}
    if "stripe_price_unico" not in limpios and "importe_centimos" not in limpios:
        return
    plan = obtener(db, plan_id)
    if plan.version != version:
        raise Conflicto()
    precio_id = limpios.get("stripe_price_unico", plan.stripe_price_unico)
    importe = limpios.get("importe_centimos", plan.importe_centimos)
    if precio_id is None or (
        precio_id == plan.stripe_price_unico and importe == plan.importe_centimos
    ):
        return
    if importe is None:
        raise Conflicto(PRECIO_SIN_IMPORTE)
    if pasarela is None:
        raise Conflicto(PRECIO_SIN_CLAVE)
    db.commit()
    try:
        precio = pasarela.obtener_precio(precio_id)
    except PrecioInexistente:
        raise Conflicto(PRECIO_INEXISTENTE) from None
    except OperacionRechazada:
        raise Conflicto(PRECIO_RECHAZADO) from None
    except ErrorPasarela:
        raise StripeNoResponde(PRECIO_SIN_RESPUESTA) from None
    if not precio.activo:
        raise Conflicto(PRECIO_ARCHIVADO)
    if precio.tipo != "one_time":
        raise Conflicto(PRECIO_RECURRENTE)
    if precio.moneda.lower() != "eur":
        raise Conflicto(PRECIO_NO_EUROS)
    if precio.modo_real != ajustes.stripe_modo_real:
        raise Conflicto(PRECIO_REAL if precio.modo_real else PRECIO_DE_PRUEBAS)
    if precio.importe_centimos is None:
        # Un precio escalonado o de importe libre no cobra una cantidad fija.
        raise Conflicto(PRECIO_SIN_IMPORTE_FIJO)
    if precio.importe_centimos != importe:
        raise Conflicto(
            f"El precio cobra {importe_en_euros(precio.importe_centimos)} "
            f"y el plan, {importe_en_euros(importe)}."
        )


def actualizar(
    db: Session, plan_id: int, cambios: dict[str, Any], version: int, admin_id: int
) -> PlanSocio:
    """Guarda los campos recibidos del plan con control de versión (R14).

    Valida antes de bloquear la fila; una versión distinta da `Conflicto` (409) sin tocar
    nada. Solo sube la versión y audita `plan.actualizado` si algo cambia de verdad, con el
    valor anterior y el nuevo de cada campo.
    """
    limpios = {campo: _validar(campo, valor) for campo, valor in cambios.items()}
    plan = obtener(db, plan_id, bloquear=True)
    if plan.version != version:
        raise Conflicto()
    diferencias = {
        campo: [getattr(plan, campo), valor]
        for campo, valor in limpios.items()
        if getattr(plan, campo) != valor
    }
    if not diferencias:
        return plan
    for campo, (_, valor) in diferencias.items():
        setattr(plan, campo, valor)
    plan.version += 1
    auditoria.registrar(
        db,
        "administrador",
        admin_id,
        "plan.actualizado",
        "plan",
        plan.id,
        datos={"codigo": plan.codigo, "cambios": diferencias},
    )
    db.flush()
    return plan
