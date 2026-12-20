"""Esquemas del Área Peñasagra (feature 013, research R24).

Nunca se devuelve la entidad: ni `hash_password`, ni huellas, ni enlaces. `CuentaYo` es el
contrato de `GET /api/area/yo`, que amplían las features siguientes sin quitar ni renombrar
campos (la 014 rellena `membresia`).
"""

from typing import Any

from pydantic import BaseModel, Field

from app.models import Cuenta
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


def _fecha(valor) -> str | None:
    return a_iso(valor) if valor else None


def cuenta_resumen(cuenta: Cuenta) -> dict[str, Any]:
    return {"nombre": cuenta.nombre, "verificada": cuenta.verificada}


def cuenta_yo(cuenta: Cuenta) -> dict[str, Any]:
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
        "membresia": {"estado": "sin_membresia"},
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
