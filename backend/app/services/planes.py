"""Planes de socio: Base y Colaborador (feature 014, research R14).

La migración siembra los dos sin importe (FR-037). No hay alta ni borrado. Un plan es
contratable en línea con las reglas de la feature 015 (research R14): importe, visibilidad,
renovación manual, pagos disponibles y precio único. El panel edita nombre, descripción,
importe, visibilidad y renovación manual con control de versión (US7); cambiar el importe no toca
las anualidades, que guardan su propia copia (FR-039). La 015 añade el precio de pago único,
que se comprueba en Stripe antes de guardarlo (US9, research R14); la 016, la renovación automática
con su precio recurrente (R19) y la regla de P29: cambiar el importe desactiva las renovaciones
aceptadas por otro.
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
    PrecioPasarela,
)
from app.services import auditoria
from app.services.errores import Conflicto, NoEncontrado
from app.services.membresia import IMPORTE_MAX, DatoInvalido

IMPORTE_PENDIENTE = "Importe pendiente de aprobación."
MODALIDAD_NO_DISPONIBLE = "Esta modalidad no está disponible."
AUTOMATICA_NO_DISPONIBLE = "Esta modalidad no admite la renovación automática."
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
    if bloquear:
        # `FOR NO KEY UPDATE`: no frena a quien inserta un pago o una anualidad de este plan con
        # su cuenta ya bloqueada, que si no se interbloquearía con P29 (feature 016, R8).
        consulta = consulta.with_for_update(key_share=True)
        consulta = consulta.execution_options(populate_existing=True)
    plan = db.scalar(consulta)
    if plan is None:
        raise NoEncontrado(PLAN_NO_EXISTE)
    return plan


def por_codigo(db: Session, codigo: str) -> PlanSocio | None:
    return db.scalar(select(PlanSocio).where(PlanSocio.codigo == codigo))


def contratable(
    plan: PlanSocio, ajustes: Settings, renovacion: str = "manual"
) -> tuple[bool, str | None]:
    """Se puede pagar en línea con esa renovación, y si no, por qué (015 R14; 016 R19).

    Por este orden: importe (nunca se inventa), visibilidad y renovación admitida, y pagos
    disponibles con su precio de Stripe: el único o el recurrente. Son independientes (FR-001).
    """
    automatica = renovacion == "automatica"
    if plan.importe_centimos is None:
        return False, IMPORTE_PENDIENTE
    if not plan.visible:
        return False, MODALIDAD_NO_DISPONIBLE
    if not (plan.renovacion_automatica if automatica else plan.renovacion_manual):
        return False, AUTOMATICA_NO_DISPONIBLE if automatica else MODALIDAD_NO_DISPONIBLE
    precio = plan.stripe_price_recurrente if automatica else plan.stripe_price_unico
    if not (ajustes.pagos_disponibles and precio):
        return False, ALTA_INDISPONIBLE
    return True, None


def renovaciones(plan: PlanSocio, ajustes: Settings) -> list[str]:
    """Con qué renovaciones se puede contratar en línea ahora: manual, automática o las dos."""
    return [r for r in ("manual", "automatica") if contratable(plan, ajustes, r)[0]]


def en_linea(plan: PlanSocio, ajustes: Settings) -> tuple[bool, str | None]:
    """Se puede contratar en línea de alguna forma; si no, el motivo de la que ofrece el plan."""
    if renovaciones(plan, ajustes):
        return True, None
    solo_automatica = plan.renovacion_automatica and not plan.renovacion_manual
    return contratable(plan, ajustes, "automatica" if solo_automatica else "manual")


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
    "renovacion_automatica": "renovación automática",
    "stripe_price_unico": "referencia de precio único",
    "stripe_price_recurrente": "referencia de precio recurrente",
}
PRECIOS = ("stripe_price_unico", "stripe_price_recurrente")
# Identificador de un precio de Stripe (research R14).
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
    if campo in ("visible", "renovacion_manual", "renovacion_automatica"):
        if not isinstance(valor, bool):
            raise _revisa(campo)
        return valor
    if campo in PRECIOS:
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


# ── Precios comprobados en Stripe (015 · US9, research R14; 016 · US1, research R19) ───────────

PRECIO_SIN_CLAVE = "Sin la clave de Stripe no se puede comprobar el precio."
PRECIO_SIN_IMPORTE = "Fija antes el importe del plan."
PRECIO_RECHAZADO = "Stripe ha rechazado la comprobación del precio. Revisa la clave."
PRECIO_RECURRENTE = "Es un precio recurrente: aquí va uno de pago único."
PRECIO_UNICO = "Es un precio de pago único: aquí va uno recurrente."
PRECIO_NO_ANUAL = "El precio recurrente no es anual."
PRECIO_SIN_RESPUESTA = "No se ha podido comprobar el precio en Stripe. Inténtalo de nuevo."


class StripeNoResponde(Exception):
    """Stripe no contesta al comprobar el precio: la ruta responde 503 y no guarda nada."""


def _problema(campo: str, precio: PrecioPasarela, importe: int, modo_real: bool) -> str | None:
    """Por qué ese precio no vale para el plan, o `None` si cuadra (FR-049 de la 015, FR-048)."""
    recurrente = campo == "stripe_price_recurrente"
    nombre = "precio recurrente" if recurrente else "precio"
    if not precio.activo:
        return f"El {nombre} está archivado en Stripe."
    if precio.tipo != ("recurring" if recurrente else "one_time"):
        return PRECIO_UNICO if recurrente else PRECIO_RECURRENTE
    if recurrente and (precio.intervalo, precio.cada) != ("year", 1):
        return PRECIO_NO_ANUAL
    if precio.moneda.lower() != "eur":
        return f"El {nombre} no está en euros."
    if precio.modo_real != modo_real:
        suyo, de_los_pagos = ("real", "de pruebas") if precio.modo_real else ("de pruebas", "real")
        return f"El {nombre} es del modo {suyo} y los pagos están en modo {de_los_pagos}."
    if precio.importe_centimos is None:
        # Un precio escalonado o de importe libre no cobra una cantidad fija.
        return f"El {nombre} no tiene un importe fijo."
    if precio.importe_centimos != importe:
        return (
            f"El {nombre} cobra {importe_en_euros(precio.importe_centimos)} "
            f"y el plan, {importe_en_euros(importe)}."
        )
    return None


def problema_del_precio(
    campo: str, precio_id: str, importe: int, ajustes: Settings, pasarela: Pasarela
) -> str | None:
    """Consulta el precio en Stripe y dice por qué no vale para el plan, o `None` si cuadra.

    `StripeNoResponde` si no contesta. No cambia nada.
    """
    try:
        precio = pasarela.obtener_precio(precio_id)
    except PrecioInexistente:
        nombre = "precio recurrente" if campo == "stripe_price_recurrente" else "precio"
        return f"No existe ese {nombre} en Stripe."
    except OperacionRechazada:
        return PRECIO_RECHAZADO
    except ErrorPasarela:
        raise StripeNoResponde(PRECIO_SIN_RESPUESTA) from None
    return _problema(campo, precio, importe, ajustes.stripe_modo_real)


def comprobar_precio(
    db: Session,
    plan_id: int,
    cambios: dict[str, Any],
    version: int,
    ajustes: Settings,
    pasarela: Pasarela | None,
) -> None:
    """Comprobación previa al cambio del plan (R14), fuera de cualquier transacción.

    Consulta a Stripe cada precio con el que quede el plan si cambia ese precio o el importe:
    quitarlos (nulo) o editar el nombre no llaman a nadie. Primero valida todo (400), y la
    versión, para no consultar en balde; después cierra la transacción de lectura antes de la
    llamada, como al iniciar un pago (R5). Cada motivo es un `Conflicto` (409) con su texto;
    Stripe caído, `StripeNoResponde` (503).
    """
    limpios = {campo: _validar(campo, valor) for campo, valor in cambios.items()}
    if not {"importe_centimos", *PRECIOS} & limpios.keys():
        return
    plan = obtener(db, plan_id)
    if plan.version != version:
        raise Conflicto()
    importe = limpios.get("importe_centimos", plan.importe_centimos)
    otro_importe = importe != plan.importe_centimos
    por_comprobar = {
        campo: precio_id
        for campo in PRECIOS
        if (precio_id := limpios.get(campo, getattr(plan, campo))) is not None
        and (otro_importe or precio_id != getattr(plan, campo))
    }
    if not por_comprobar:
        return
    if importe is None:
        raise Conflicto(PRECIO_SIN_IMPORTE)
    if pasarela is None:
        raise Conflicto(PRECIO_SIN_CLAVE)
    db.commit()
    for campo, precio_id in por_comprobar.items():
        problema = problema_del_precio(campo, precio_id, importe, ajustes, pasarela)
        if problema:
            raise Conflicto(problema)


def actualizar(
    db: Session, plan_id: int, cambios: dict[str, Any], version: int, admin_id: int
) -> PlanSocio:
    """Guarda los campos recibidos del plan con control de versión (R14).

    Valida antes de bloquear la fila; una versión distinta da `Conflicto` (409) sin tocar
    nada. Solo sube la versión y audita `plan.actualizado` si algo cambia de verdad, con el
    valor anterior y el nuevo de cada campo. Si cambia la cuota, termina las renovaciones
    automáticas aceptadas por el importe anterior (feature 016, decisión P29).
    """
    from app.services import renovacion  # importa `pagos`, que importa este módulo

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
    if "importe_centimos" in diferencias:
        renovacion.desactivar_por_cuota(db, plan)
    return plan
