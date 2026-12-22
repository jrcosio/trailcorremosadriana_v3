"""Esquemas de la membresía, el carnet, el verificador y los planes (feature 014, research R17).

Una función de serialización por audiencia, con exactamente las claves de los contratos
(`contracts/area-membresia.openapi.yaml` y `contracts/admin-socios.openapi.yaml`). Nunca se
devuelve la entidad: ni `token_hash`, ni el token del carnet fuera del QR, ni las referencias de
precio en el área del corredor.
"""

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.core.config import Settings
from app.models import Anualidad, Carnet, Cuenta, PlanSocio
from app.services import economia
from app.services import planes as servicio_planes
from app.services.auditoria import EL_SISTEMA
from app.services.carnets import Verificacion
from app.services.fechas import a_iso
from app.services.membresia import EstadoMembresia, PlanResumen


def _fecha(valor: datetime | None) -> str | None:
    return a_iso(valor) if valor else None


def _plan_resumen(plan: PlanResumen | PlanSocio | None) -> dict[str, str] | None:
    return {"codigo": plan.codigo, "nombre": plan.nombre} if plan else None


# ── Área del corredor ──────────────────────────────────────────────────────────────────────


def membresia_corredor(e: EstadoMembresia, pago_abierto_id: int | None = None) -> dict[str, Any]:
    """Campo `membresia` de `GET /api/area/yo` (esquema Membresia).

    Feature 015 · US3 (FR-030): `pago_abierto_id` es el pago de cuota sin terminar, también al
    renovar, para que el inicio ofrezca «Consultar el estado».
    """
    return {
        "estado": e.estado,
        "numero": e.numero,
        "plan": _plan_resumen(e.plan),
        "renovacion": e.renovacion,
        "vigente_hasta": _fecha(e.vigente_hasta),
        "caducada_en": _fecha(e.caducada_en),
        "pago_abierto_id": pago_abierto_id,
    }


def plan_area(plan: PlanSocio, ajustes: Settings) -> dict[str, Any]:
    """Modalidad para «Hazte socio» y «Renovar» (PlanArea): sin las referencias de precio."""
    contratable, motivo = servicio_planes.en_linea(plan, ajustes)
    return {
        "codigo": plan.codigo,
        "nombre": plan.nombre,
        "descripcion": plan.descripcion,
        "importe_centimos": plan.importe_centimos,
        "moneda": plan.moneda,
        "renovacion_manual": plan.renovacion_manual,
        "renovacion_automatica": plan.renovacion_automatica,
        "contratable": contratable,
        "motivo_no_contratable": motivo,
    }


def carnet_corredor(
    cuenta: Cuenta, e: EstadoMembresia, carnet: Carnet, qr: Mapping[str, Any]
) -> dict[str, Any]:
    """Carnet del socio vigente (esquema Carnet). El token solo viaja dentro del QR (FR-019)."""
    return {
        "numero": e.numero,
        "nombre": cuenta.nombre,
        "apellidos": cuenta.apellidos,
        "plan": _plan_resumen(e.plan),
        "estado": e.estado,
        "vigente_hasta": _fecha(e.vigente_hasta),
        "emitido_en": _fecha(carnet.creado_en),
        "qr": {"tamano": qr["tamano"], "trazado": qr["trazado"]},
    }


def verificacion(v: Verificacion) -> dict[str, Any]:
    """Uno de los dos cuerpos del verificador, sin ninguna otra clave (FR-026, P24)."""
    if v.resultado == "activo":
        return {"resultado": "activo", "titular": v.titular, "valido_hasta": _fecha(v.valido_hasta)}
    return {"resultado": "no_activo"}


# ── Panel de administración ────────────────────────────────────────────────────────────────


class InvitarEntrada(BaseModel):
    """Feature 014 · US10 (P22, R12): crear la cuenta de una persona e invitarla. Los límites
    reales (80 y 120 caracteres, correo válido) los aplica `cuentas.crear_e_invitar`."""

    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(max_length=400)
    apellidos: str = Field(max_length=400)
    correo: str = Field(max_length=400)


class MotivoEntrada(BaseModel):
    """Regenerar el carnet: el motivo (3–500 tras recortar, lo comprueba el servicio)."""

    model_config = ConfigDict(extra="forbid")

    motivo: str = Field(max_length=1000)


class MotivoVersionEntrada(MotivoEntrada):
    """Suspender o reactivar la membresía: el motivo y la versión leída de la ficha (R6)."""

    version: int = Field(ge=1)


class PlanCambioEntrada(BaseModel):
    """Editar un plan (US7, R14): los campos recibidos y la versión leída del editor.

    Estricto: el importe es un entero de céntimos (ni texto ni decimales) y las casillas,
    booleanos. `codigo` y `moneda` no se aceptan (400 nombrando el campo). El precio de pago
    único, desde la 015 (US9, research R14); la renovación automática y su precio recurrente,
    desde la 016 (FR-048). Los límites de cada valor los aplica `planes`.
    """

    model_config = ConfigDict(extra="forbid", strict=True)

    nombre: str | None = Field(default=None, max_length=1000)
    descripcion: str | None = Field(default=None, max_length=5000)
    importe_centimos: int | None = None
    visible: bool | None = None
    renovacion_manual: bool | None = None
    renovacion_automatica: bool | None = None
    stripe_price_unico: str | None = Field(default=None, max_length=200)
    stripe_price_recurrente: str | None = Field(default=None, max_length=200)
    version: int = Field(ge=1)

    def cambios(self) -> dict[str, Any]:
        """Solo los campos que llegaron en la petición (un nulo explícito cuenta)."""
        return {c: getattr(self, c) for c in self.model_fields_set if c != "version"}


class AltaAnualidadEntrada(BaseModel):
    """Alta manual o de cortesía (R16). Las reglas cruzadas (medio, importe y motivo según el
    origen; fecha de cobro no futura) las aplica `membresia.conceder_anualidad`."""

    model_config = ConfigDict(extra="forbid")

    plan: Literal["base", "colaborador"]
    # `stripe` no se acepta desde el panel (P15).
    origen: Literal["manual", "cortesia"]
    medio: Literal["efectivo", "bizum", "transferencia"] | None = None
    importe_centimos: int = Field(ge=0)
    motivo: str = Field(max_length=1000)
    cobrado_el: date | None = None
    # El `inicio_siguiente` que mostró el panel; nulo = «empezará ahora» (FR-013).
    inicio_previsto: AwareDatetime | None


def membresia_cuenta(e: EstadoMembresia) -> dict[str, Any]:
    """Bloque `membresia` de la ficha de la cuenta (MembresiaCuenta, US1)."""
    return {
        "socio_id": e.socio_id,
        "numero": e.numero,
        "estado": e.estado,
        "vigente_hasta": _fecha(e.vigente_hasta),
        "inicio_siguiente": _fecha(e.inicio_siguiente),
    }


def _nombre_admin(admin_id: int | None, administradores: Mapping[int, str]) -> str | None:
    if admin_id is None:
        return None
    return administradores.get(admin_id, f"Administrador n.º {admin_id}")


def anualidad_panel(
    a: Anualidad,
    planes: Mapping[int, PlanSocio],
    administradores: Mapping[int, str],
    ahora: datetime,
) -> dict[str, Any]:
    """Anualidad de la ficha del socio, con su origen propio (P15: nunca «pago confirmado»).

    La de una cuota reembolsada entera la revoca el sistema (016, decisión P30).
    """
    revocada_por = _nombre_admin(a.revocada_por, administradores)
    if revocada_por is None and a.motivo_revocacion == economia.MOTIVO_REVOCACION:
        revocada_por = EL_SISTEMA
    return {
        "id": a.id,
        "plan": _plan_resumen(planes.get(a.plan_id)),
        "inicio": _fecha(a.inicio),
        "fin": _fecha(a.fin),
        "origen": a.origen,
        "medio": a.medio,
        "importe_centimos": a.importe_centimos,
        "moneda": a.moneda,
        "motivo": a.motivo,
        "cobrado_el": a.cobrado_el.isoformat() if a.cobrado_el else None,
        "registrada_por": _nombre_admin(a.registrada_por, administradores),
        "registrada_en": _fecha(a.creado_en),
        "vigente": a.revocada_en is None and a.inicio <= ahora < a.fin,
        "revocada_en": _fecha(a.revocada_en),
        "motivo_revocacion": a.motivo_revocacion,
        "revocada_por": revocada_por,
        # Feature 015 · US7.9: el pago de Stripe que la concedió, para «Ver pago».
        "pago_id": a.pago_id,
    }


def socio_fila(fila: Mapping[str, Any]) -> dict[str, Any]:
    """Fila del listado de socios (SocioFila) a partir de una fila calculada en la base.

    `fila` trae `id`, `cuenta_id`, `numero`, `nombre`, `apellidos`, `correo`, `plan_codigo`,
    `plan_nombre`, `estado`, `estado_cuenta`, `alta`, `vencimiento`, `renovacion` y
    `origen_alta`. Una cuenta dada de baja ya está anonimizada (feature 013).
    """
    return {
        "id": fila["id"],
        "cuenta_id": fila["cuenta_id"],
        "numero": fila["numero"],
        "nombre": fila["nombre"],
        "apellidos": fila["apellidos"],
        "correo": fila["correo"],
        "plan": {"codigo": fila["plan_codigo"], "nombre": fila["plan_nombre"]},
        "estado": fila["estado"],
        "estado_cuenta": fila["estado_cuenta"],
        "alta": _fecha(fila["alta"]),
        "vencimiento": _fecha(fila["vencimiento"]),
        "renovacion": fila["renovacion"],
        "origen_alta": fila["origen_alta"],
    }


def socio_ficha(
    fila: Mapping[str, Any],
    cuenta: Cuenta,
    e: EstadoMembresia,
    version: int,
    anualidades: list[dict[str, Any]],
    carnet: Carnet | None,
    ultimas: list[dict[str, Any]],
    suscripcion: dict[str, Any] | None,
    avisos: dict[str, Any],
) -> dict[str, Any]:
    """Ficha del socio (SocioFicha): la fila más contacto, estado, historial y carnet."""
    return {
        **socio_fila(fila),
        "telefono": cuenta.telefono or None,
        "verificada": cuenta.verificada,
        "invitacion_pendiente": cuenta.invitacion_pendiente,
        "vigente_hasta": _fecha(e.vigente_hasta),
        "inicio_siguiente": _fecha(e.inicio_siguiente),
        "suspendido_en": _fecha(e.suspendido_en),
        "motivo_suspension": fila.get("motivo_suspension"),
        "version": version,
        "anualidades": anualidades,
        "carnet_emitido_en": _fecha(carnet.creado_en) if carnet else None,
        "ultimas_acciones": ultimas,
        "suscripcion": suscripcion,
        "avisos": avisos,
    }


def plan_panel(plan: PlanSocio, ajustes: Settings, renovaciones_activas: int) -> dict[str, Any]:
    """Plan en el panel (PlanPanel), con las referencias de precio.

    `renovaciones_activas`: a cuántos socios afecta cambiar el importe (feature 016, P29).
    """
    contratable, motivo = servicio_planes.contratable(plan, ajustes)
    automatica, motivo_automatica = servicio_planes.contratable(plan, ajustes, "automatica")
    return {
        "id": plan.id,
        "codigo": plan.codigo,
        "nombre": plan.nombre,
        "descripcion": plan.descripcion,
        "importe_centimos": plan.importe_centimos,
        "moneda": plan.moneda,
        "visible": plan.visible,
        "renovacion_manual": plan.renovacion_manual,
        "renovacion_automatica": plan.renovacion_automatica,
        "stripe_price_unico": plan.stripe_price_unico,
        "stripe_price_recurrente": plan.stripe_price_recurrente,
        "contratable": contratable,
        "motivo_no_contratable": motivo,
        "contratable_automatica": automatica,
        "motivo_no_contratable_automatica": motivo_automatica,
        "renovaciones_activas": renovaciones_activas,
        "version": plan.version,
        "actualizado_en": _fecha(plan.actualizado_en),
    }
