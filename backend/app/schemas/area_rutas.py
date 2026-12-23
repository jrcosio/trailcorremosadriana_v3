"""Biblioteca de rutas (feature 021; `contracts/rutas.openapi.yaml`).

Lo que recibe un corredor no lleva apellidos, correos ni identificadores de cuentas (FR-032): del
autor solo sale la abreviatura, o «Organización». El panel ve quién la creó.
"""

import re
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictInt

from app.models import Quedada, Ruta
from app.schemas.area_quedadas import ArchivoId, Distancia, Version, track
from app.schemas.area_ventajas import Linea, LineaONada, Parrafo
from app.services.fechas import a_iso
from app.services.rutas import DatosRuta, Ficha, FichaPanel, FilaPanel, Proximas

Dificultad = Literal["baja", "media", "alta"]
Tramo = Literal["hasta-10", "10-20", "mas-20"]
EstadoPanel = Literal["publicadas", "retiradas", "todas"]

# Una sola expresión, y no una biblioteca que analice la dirección: con usuario, puerto o barra
# invertida, el navegador y Python no entienden el mismo dominio (research R6).
_WIKILOC = re.compile(r"(?ai:https://(?:[a-z0-9-]+\.)*wikiloc\.com)(?:[/?#][^\s\\]*)?")


def _wikiloc(valor: str | None) -> str | None:
    if valor and (len(valor) > 300 or not _WIKILOC.fullmatch(valor)):
        raise ValueError("Enlace no válido")
    return valor


Wikiloc = Annotated[LineaONada, AfterValidator(_wikiloc)]


class _Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RutaEntrada(_Entrada):
    """Los límites de cada campo están en data-model.md «Validación de la entrada»."""

    titulo: Annotated[Linea, Field(min_length=3, max_length=120)]
    descripcion: Annotated[Parrafo, Field(min_length=3, max_length=1000)]
    punto_salida: Annotated[Linea, Field(min_length=3, max_length=200)]
    distancia_km: Distancia
    desnivel_m: Annotated[StrictInt, Field(ge=0, le=20000)]
    dificultad: Dificultad
    wikiloc_url: Wikiloc = None
    gpx_id: ArchivoId | None = None

    def datos(self) -> DatosRuta:
        return DatosRuta(**self.model_dump(exclude={"version"}))


class RutaEdicion(RutaEntrada):
    """El formulario entero: un campo que falte no puede vaciar el dato ni quitar el track."""

    wikiloc_url: Wikiloc
    gpx_id: ArchivoId | None
    version: Version


class VersionEntrada(_Entrada):
    version: Version


# ── Salidas ──────────────────────────────────────────────────────────────────────────────────


def ruta_fila(r: Ruta) -> dict[str, Any]:
    return {
        "id": r.id,
        "titulo": r.titulo,
        "punto_salida": r.punto_salida,
        "distancia_km": float(r.distancia_km),
        "desnivel_m": r.desnivel_m,
        "dificultad": r.dificultad,
        "estado": r.estado,
        "tiene_track": r.gpx_id is not None,
    }


def _quedada(q: Quedada) -> dict[str, Any]:
    return {
        "id": q.id,
        "titulo": q.titulo,
        "inicio": a_iso(q.inicio),
        "punto_encuentro": q.punto_encuentro,
    }


def _detalle(f: Ficha | FichaPanel) -> dict[str, Any]:
    proximas: Proximas = f.quedadas
    return {
        **ruta_fila(f.ruta),
        "descripcion": f.ruta.descripcion,
        "wikiloc_url": f.ruta.wikiloc_url,
        "gpx": track(f.gpx) if f.gpx else None,
        "perfil": (f.gpx.analisis or {}).get("perfil") if f.gpx else None,
        "quedadas": [_quedada(q) for q in proximas.primeras],
        "total_quedadas": proximas.total,
    }


def ruta_corredor(f: Ficha) -> dict[str, Any]:
    return {
        **_detalle(f),
        "autor": f.autor,
        "editable": f.editable,
        "organizador": f.organizador,
        "version": f.ruta.version if f.editable else None,
    }


def _autor(f: FilaPanel) -> dict[str, Any]:
    a = f.autor
    return {
        "autor": {"cuenta_id": a.cuenta_id, "nombre": a.nombre, "vigente": a.vigente} if a else None
    }


def ruta_fila_panel(f: FilaPanel) -> dict[str, Any]:
    return {**ruta_fila(f.ruta), **_autor(f)}


def ruta_panel(f: FichaPanel) -> dict[str, Any]:
    return {
        **_detalle(f),
        **_autor(f),
        "version": f.ruta.version,
        "creado_en": a_iso(f.ruta.creado_en),
        "actualizado_en": a_iso(f.ruta.actualizado_en),
    }
