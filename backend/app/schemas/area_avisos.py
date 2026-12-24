"""Avisos, ajustes, plantillas y salud en el panel (feature 017; `contracts/admin-avisos`).

Ninguna respuesta lleva la dirección ni el contenido de un correo enviado (FR-026).
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.correo.plantillas import Bloque, Enlace, Parrafo
from app.models import AjustesArea
from app.models.avisos import ESTADOS_MODULO
from app.schemas.area_pagos import persona
from app.services import horario
from app.services.avisos import ESTADOS_TEXTO, MOTIVOS_TEXTO, TIPOS_TEXTO
from app.services.avisos_panel import AvisosDeSocio, FilaAviso
from app.services.fechas import a_iso
from app.services.lotes import Salud

TipoAviso = Literal[
    "alta",
    "renovacion",
    "vencimiento",
    "proximo_cargo",
    "caducada",
    "cobro_fallido",
    "renovacion_activada",
    "renovacion_desactivada",
    "cuota_cambiada",
]
EstadoAviso = Literal["pendiente", "fallido", "enviado", "omitido"]


class ReenviarEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tipo: TipoAviso


class AjustesEntrada(BaseModel):
    """Los ajustes recibidos y la versión leída. Los límites los aplica `ajustes_area` (FR-033)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    dias_aviso: list[int] | None = Field(default=None, max_length=100)
    aviso_caducidad: bool | None = None
    horas_alerta: int | None = None
    pasaporte_acceso: str | None = Field(default=None, max_length=20)
    informacion_a_socios: bool | None = None
    # Feature 025 (FR-018): el estado de cada módulo.
    registro_estado: str | None = Field(default=None, max_length=20)
    cuota_estado: str | None = Field(default=None, max_length=20)
    ventajas_estado: str | None = Field(default=None, max_length=20)
    entrenamientos_estado: str | None = Field(default=None, max_length=20)
    articulos_estado: str | None = Field(default=None, max_length=20)
    asociacion_estado: str | None = Field(default=None, max_length=20)
    pasaporte_en_pausa: bool | None = None
    version: int = Field(ge=1)

    def cambios(self) -> dict[str, Any]:
        """Solo lo que llegó en la petición (un nulo explícito cuenta, y no vale)."""
        return {c: getattr(self, c) for c in self.model_fields_set if c != "version"}


def aviso_panel(f: FilaAviso) -> dict[str, Any]:
    """Esquema Aviso."""
    a, correo = f.aviso, f.correo
    pendiente = a.estado == "pendiente"
    return {
        "id": a.id,
        "tipo": a.tipo,
        "tipo_texto": TIPOS_TEXTO[a.tipo],
        "dias": a.dias,
        "persona": {
            **persona(f.cuenta, f.socio.numero if f.socio else None),
            "socio_id": f.socio.id if f.socio else None,
        },
        "estado": a.estado,
        "estado_texto": ESTADOS_TEXTO[a.estado],
        "debido_en": a_iso(a.debido_en),
        "creado_en": a_iso(a.creado_en),
        "resuelto_en": a_iso(a.resuelto_en) if a.resuelto_en else None,
        "intentos": correo.intentos if correo else 0,
        "proximo_intento_en": a_iso(correo.disponible_en) if correo and pendiente else None,
        "error": correo.ultimo_error if correo and a.estado in ("pendiente", "fallido") else None,
        "motivo_texto": MOTIVOS_TEXTO[a.motivo_omision] if a.motivo_omision else None,
        "reenvio": a.reenvio,
    }


def avisos_socio(d: AvisosDeSocio) -> dict[str, Any]:
    """Esquema AvisosSocio."""
    return {
        "ultimos": [aviso_panel(f) for f in d.ultimos],
        "total": d.total,
        "reenviables": [{"tipo": r.tipo, "texto": TIPOS_TEXTO[r.tipo]} for r in d.reenviables],
    }


def ajustes_panel(a: AjustesArea) -> dict[str, Any]:
    """Esquema Ajustes. El horario se muestra, pero es una decisión fija (P32, FR-035)."""
    return {
        "dias_aviso": sorted(a.dias_aviso, reverse=True),
        "aviso_caducidad": a.aviso_caducidad,
        "horas_alerta": a.horas_alerta,
        # Feature 019 (FR-001): quién usa el Pasaporte.
        "pasaporte_acceso": a.pasaporte_acceso,
        # Feature 024 (FR-010): nace desactivada.
        "informacion_a_socios": a.informacion_a_socios,
        # Feature 025 (FR-018): el estado de cada módulo.
        **{campo: getattr(a, campo) for campo in ESTADOS_MODULO},
        "pasaporte_en_pausa": a.pasaporte_en_pausa,
        "horario": {
            "desde": f"{horario.DESDE.hour}:{horario.DESDE.minute:02d}",
            "hasta": f"{horario.HASTA.hour}:{horario.HASTA.minute:02d}",
        },
        "version": a.version,
        "actualizado_en": a_iso(a.actualizado_en),
    }


def _bloque(b: Bloque) -> dict[str, Any]:
    if isinstance(b, Parrafo):
        return {"partes": [_bloque(p) for p in b.partes]}
    return {"texto": b.texto, "url": b.url} if isinstance(b, Enlace) else {"texto": b}


def correo_compuesto(asunto: str, bloques: list[Bloque], pie: list[Bloque]) -> dict[str, Any]:
    """Un correo tal como llegará, para pintarlo en el panel sin HTML."""
    return {
        "asunto": asunto,
        "bloques": [_bloque(b) for b in bloques],
        "pie": [_bloque(b) for b in pie],
    }


def proceso_panel(s: Salud) -> dict[str, Any]:
    """Esquema Proceso."""
    return {
        "nombre": s.nombre,
        "titulo": s.titulo,
        "ultimo_exito_en": a_iso(s.ultimo_exito_en) if s.ultimo_exito_en else None,
        "ultimo_error": s.ultimo_error,
        "retrasado": s.alerta is not None,
        "alerta": s.alerta,
    }


def resumen_avisos(en_cola: int, fallidos: int) -> dict[str, Any]:
    """Bloque `avisos` del resumen: cada número con el filtro que lo reproduce (FR-039)."""
    return {
        "en_cola": {"total": en_cola, "filtro": {"estado": "pendiente"}, "listado": "avisos"},
        "fallidos": {"total": fallidos, "filtro": {"estado": "fallido"}, "listado": "avisos"},
    }
