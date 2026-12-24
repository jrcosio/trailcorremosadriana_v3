"""Esquemas del Área Peñasagra (feature 013, research R24).

Nunca se devuelve la entidad: ni `hash_password`, ni huellas, ni enlaces. `CuentaYo` es el
contrato de `GET /api/area/yo`, que amplían las features siguientes sin quitar ni renombrar
campos (la 014 rellena `membresia`).
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models import Auditoria, Cuenta, Proceso
from app.services.fechas import a_iso

# Topes de tamaño de la petición. Las reglas exactas (longitudes tras recortar, P20) las aplica
# `services/cuentas.py` con sus mensajes propios; aquí solo se corta lo desmesurado.
_TEXTO_MAX = 400
_PASSWORD_MAX = 1024


class RegistroEntrada(BaseModel):
    nombre: str = Field(max_length=_TEXTO_MAX)
    apellidos: str = Field(max_length=_TEXTO_MAX)
    correo: str = Field(max_length=_TEXTO_MAX)
    password: str = Field(max_length=_PASSWORD_MAX)
    acepta_condiciones: bool


class AccesoEntrada(BaseModel):
    correo: str = Field(max_length=_TEXTO_MAX)
    password: str = Field(max_length=_PASSWORD_MAX)


class TokenEntrada(BaseModel):
    # Un token manipulado o demasiado largo lo rechaza el servicio con «El enlace no es válido…».
    token: str = Field(max_length=_PASSWORD_MAX)


class ReenvioEntrada(BaseModel):
    correo: str | None = Field(default=None, max_length=_TEXTO_MAX)


class CorreoEntrada(BaseModel):
    correo: str = Field(max_length=_TEXTO_MAX)


class RestablecerEntrada(BaseModel):
    token: str = Field(max_length=_PASSWORD_MAX)
    password: str = Field(max_length=_PASSWORD_MAX)


class AceptarInvitacionEntrada(BaseModel):
    """Feature 014 · US10 (P22, R12): contraseña y condiciones con el enlace de invitación."""

    token: str = Field(max_length=_PASSWORD_MAX)
    password: str = Field(max_length=_PASSWORD_MAX)
    acepta_condiciones: bool


def _fecha(valor) -> str | None:
    return a_iso(valor) if valor else None


def cuenta_resumen(cuenta: Cuenta) -> dict[str, Any]:
    return {"nombre": cuenta.nombre, "verificada": cuenta.verificada}


def cuenta_yo(
    cuenta: Cuenta,
    membresia: dict[str, Any],
    renovacion: dict[str, Any] | None,
    pasaporte: dict[str, Any],
    organizador: bool,
    tiene_pedidos: bool,
) -> dict[str, Any]:
    """`GET /api/area/yo`. Feature 014 (US2): `membresia` según el esquema Membresia, calculada
    en la misma petición (FR-003). Feature 016 (FR-021): `renovacion`, o nulo si no la hay. Feature
    019 (R17): `pasaporte`, si está abierto y cuántas solicitudes esperan su respuesta. Feature
    020 (FR-003): `organizador`, si puede organizar quedadas en este momento. Feature 025 (FR-024):
    `tiene_pedidos`, si ha pedido algún artículo."""
    verificada = cuenta.verificada
    return {
        "id": cuenta.id,
        "nombre": cuenta.nombre,
        "apellidos": cuenta.apellidos,
        "correo": cuenta.correo,
        "verificada": verificada,
        "perfil": {
            "nombre": cuenta.nombre,
            "apellidos": cuenta.apellidos,
            "telefono": cuenta.telefono or "",
            "talla_camiseta": cuenta.talla_camiseta,
            "talla_sudadera": cuenta.talla_sudadera,
            "acepta_comunicaciones": cuenta.acepta_comunicaciones,
            "acepta_comunicaciones_en": _fecha(cuenta.acepta_comunicaciones_en),
            "visible_en_listados": cuenta.visible_en_listados,
            "visible_en_listados_en": _fecha(cuenta.visible_en_listados_en),
            "version": cuenta.version,
        },
        "membresia": membresia,
        "renovacion": renovacion,
        "pasaporte": pasaporte,
        "organizador": organizador,
        "tiene_pedidos": tiene_pedidos,
        "puede": {"editar_perfil": verificada, "cambiar_password": verificada},
    }


class PerfilEntrada(BaseModel):
    """US5 (R9): los campos editables completos más `version`. El servicio valida cada valor."""

    nombre: str = Field(max_length=_TEXTO_MAX)
    apellidos: str = Field(max_length=_TEXTO_MAX)
    telefono: str = Field(max_length=_TEXTO_MAX)
    talla_camiseta: str | None = Field(max_length=_TEXTO_MAX)
    talla_sudadera: str | None = Field(max_length=_TEXTO_MAX)
    acepta_comunicaciones: bool
    visible_en_listados: bool
    version: int


class CambioCorreoEntrada(BaseModel):
    correo_nuevo: str = Field(max_length=_TEXTO_MAX)
    password: str = Field(max_length=_PASSWORD_MAX)


class CambioPasswordEntrada(BaseModel):
    actual: str = Field(max_length=_PASSWORD_MAX)
    nueva: str = Field(max_length=_PASSWORD_MAX)


class BajaEntrada(BaseModel):
    password: str = Field(max_length=_PASSWORD_MAX)
    motivo: str | None = Field(default=None, max_length=800)


# ── Panel de administración (US8, R17; contracts/admin-area.openapi.yaml) ─────────────────


class AccionCuentaEntrada(BaseModel):
    """Suspender o reactivar: el motivo (3–500 tras recortar, lo comprueba el servicio)."""

    motivo: str = Field(max_length=_TEXTO_MAX * 2)
    version: int = Field(ge=1)


def cuenta_panel(cuenta: Cuenta) -> dict[str, Any]:
    return {
        "id": cuenta.id,
        "nombre": cuenta.nombre,
        "apellidos": cuenta.apellidos,
        "correo": cuenta.correo,
        "estado": cuenta.estado,
        "verificada": cuenta.verificada,
        "creado_en": _fecha(cuenta.creado_en),
        "ultimo_acceso_en": _fecha(cuenta.ultimo_acceso_en),
        # Feature 014 · US10 (P22): creada desde el panel y sin activar todavía.
        "invitacion_pendiente": cuenta.invitacion_pendiente,
    }


def auditoria_panel(fila: Auditoria, administradores: dict[int, str]) -> dict[str, Any]:
    """Registro de auditoría con el nombre legible del actor."""
    if fila.actor_tipo == "administrador":
        actor = administradores.get(fila.actor_id or 0, f"Administrador n.º {fila.actor_id}")
    elif fila.actor_tipo == "cuenta":
        actor = f"Cuenta n.º {fila.actor_id}"
    else:
        actor = "Sistema"
    return {
        "id": fila.id,
        "creado_en": _fecha(fila.creado_en),
        "actor_tipo": fila.actor_tipo,
        "actor_id": fila.actor_id,
        "actor": actor,
        "accion": fila.accion,
        "entidad": fila.entidad,
        "entidad_id": fila.entidad_id,
        "motivo": fila.motivo,
        "datos": fila.datos or {},
    }


def cuenta_panel_ficha(
    cuenta: Cuenta,
    sesiones_activas: int,
    ultimas: list[Auditoria],
    administradores: dict[int, str],
    membresia: dict[str, Any] | None = None,
    invitada_por: str | None = None,
) -> dict[str, Any]:
    """Ficha del panel: sin `hash_password`, huellas ni enlaces (FR-034, US8 escenario 3).

    Feature 014 (US1): añade el bloque `membresia` (MembresiaCuenta) con el inicio que tendría
    una anualidad registrada ahora. US10 (P22): cuándo y quién la invitó.
    """
    return {
        **cuenta_panel(cuenta),
        "telefono": cuenta.telefono or "",
        "talla_camiseta": cuenta.talla_camiseta,
        "talla_sudadera": cuenta.talla_sudadera,
        "acepta_comunicaciones": cuenta.acepta_comunicaciones,
        "visible_en_listados": cuenta.visible_en_listados,
        "condiciones_version": cuenta.condiciones_version,
        "condiciones_aceptadas_en": _fecha(cuenta.condiciones_aceptadas_en),
        "correo_verificado_en": _fecha(cuenta.correo_verificado_en),
        "suspendida_en": _fecha(cuenta.suspendida_en),
        "motivo_suspension": cuenta.motivo_suspension,
        "baja_en": _fecha(cuenta.baja_en),
        "version": cuenta.version,
        "sesiones_activas": sesiones_activas,
        "ultimas_acciones": [auditoria_panel(f, administradores) for f in ultimas],
        "membresia": membresia,
        "invitada_en": _fecha(cuenta.invitada_en),
        "invitada_por": invitada_por,
    }


def _fecha_texto(valor: Any) -> str | None:
    """Fecha guardada como texto ISO en `procesos.detalle`, en el formato de la API."""
    try:
        return _fecha(datetime.fromisoformat(valor)) if isinstance(valor, str) else None
    except ValueError:
        return None


def resumen_area(
    cuentas: dict[str, int], correos: dict[str, int], proceso: Proceso | None
) -> dict[str, Any]:
    """Resumen del área (lo amplían 014, 015 y 017 con sus propios bloques)."""
    detalle = (proceso.detalle or {}) if proceso else {}
    return {
        "cuentas": cuentas,
        "correos": {
            "pendientes": correos.get("pendiente", 0) + correos.get("enviando", 0),
            "fallidos": correos.get("fallido", 0),
        },
        "worker": {
            "ultimo_intento_en": _fecha(proceso.ultimo_intento_en) if proceso else None,
            "ultimo_exito_en": _fecha(proceso.ultimo_exito_en) if proceso else None,
            "ultimo_envio_en": _fecha_texto(detalle.get("ultimo_envio_en")),
            "ultimo_error": proceso.ultimo_error if proceso else None,
        },
    }
