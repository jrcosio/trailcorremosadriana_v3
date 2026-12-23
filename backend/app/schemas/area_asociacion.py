"""Boletín, documentos y resúmenes (feature 023; `contracts/asociacion.openapi.yaml`).

Una salida por audiencia. Lo que recibe un corredor no dice quién lo escribió, en qué estado está ni
para quién es (FR-027); con esa misma salida se hace la vista previa del panel (FR-013).
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, field_validator

from app.models import ArchivoPrivado, Publicacion
from app.models.publicaciones import (
    CUERPO_MAXIMO,
    EJERCICIO_MAXIMO,
    EJERCICIO_MINIMO,
    IMPORTE_MAXIMO_CENTIMOS,
    PARTIDAS_MAXIMAS,
)
from app.schemas.area_quedadas import ArchivoId, Motivo, Version
from app.schemas.area_ventajas import Dia, Linea, Parrafo
from app.services.fechas import a_iso
from app.services.publicaciones import Detalle, FichaPanel, Fila, Pagina, Seccion

Tipo = Literal["boletin", "documento", "resumen_economico"]
Categoria = Literal["estatutos", "acta", "convocatoria", "memoria", "otro"]
Estado = Literal["borrador", "publicada", "retirada"]
Audiencia = Literal["socios", "cuentas"]
Titulo = Annotated[Linea, Field(min_length=3, max_length=200)]
Ejercicio = Annotated[StrictInt, Field(ge=EJERCICIO_MINIMO, le=EJERCICIO_MAXIMO)]
Extracto = Annotated[Parrafo, Field(max_length=500)]
Cuerpo = Annotated[Parrafo, Field(max_length=CUERPO_MAXIMO)]
Descripcion = Annotated[Linea, Field(max_length=200)]


class _Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PartidaEntrada(_Entrada):
    concepto: Annotated[Linea, Field(min_length=2, max_length=120)]
    importe_centimos: Annotated[StrictInt, Field(ge=0, le=IMPORTE_MAXIMO_CENTIMOS)]


Conceptos = Annotated[list[PartidaEntrada], Field(max_length=PARTIDAS_MAXIMAS)]


class _ConConceptos(_Entrada):
    @field_validator("partidas", check_fields=False)
    @classmethod
    def _sin_repetir(cls, valor: list[PartidaEntrada]) -> list[PartidaEntrada]:
        """Dos filas iguales no dirían cuál es cuál."""
        if len({p.concepto.casefold() for p in valor}) < len(valor):
            raise ValueError("Concepto repetido")
        return valor

    def _datos(self, campos: set[str]) -> dict[str, Any]:
        datos = {c: getattr(self, c) for c in campos}
        if "partidas" in datos:
            datos["partidas"] = [(p.concepto, p.importe_centimos) for p in datos["partidas"]]
        return datos


class PublicacionNueva(_ConConceptos):
    """Solo hacen falta el tipo y el título: lo demás se pide al publicar (FR-011)."""

    tipo: Tipo
    titulo: Titulo
    fecha: Dia = Field(default=None)
    ejercicio: Ejercicio | None = None
    categoria: Categoria | None = None
    extracto: Extracto = ""
    cuerpo: Cuerpo = ""
    audiencia: Audiencia = "socios"
    adjunto_id: ArchivoId | None = None
    foto_id: ArchivoId | None = None
    foto_alt: Descripcion = ""
    partidas: Conceptos = []

    def datos(self) -> dict[str, Any]:
        return self._datos(set(type(self).model_fields))


class PublicacionEdicion(_ConConceptos):
    """Solo cambia lo que llega; un nulo explícito, solo donde se puede quitar."""

    version: Version
    confirma_audiencia: StrictBool = False
    titulo: Titulo = Field(default=None)
    fecha: Dia = Field(default=None)
    ejercicio: Ejercicio | None = None
    categoria: Categoria | None = None
    extracto: Extracto = Field(default=None)
    cuerpo: Cuerpo = Field(default=None)
    audiencia: Audiencia = Field(default=None)
    adjunto_id: ArchivoId | None = None
    foto_id: ArchivoId | None = None
    foto_alt: Descripcion = Field(default=None)
    partidas: Conceptos = Field(default=None)

    def cambios(self) -> dict[str, Any]:
        return self._datos(self.model_fields_set - {"version", "confirma_audiencia"})


class PublicarEntrada(_Entrada):
    version: Version
    confirma_audiencia: StrictBool = False


class RetirarEntrada(_Entrada):
    version: Version
    motivo: Motivo


# ── Corredor ─────────────────────────────────────────────────────────────────────────────────


def documento(a: ArchivoPrivado) -> dict[str, Any]:
    return {"id": a.id, "nombre": a.nombre_original or "documento.pdf", "tamano": a.tamano}


def _archivo(a: ArchivoPrivado | None) -> dict[str, Any] | None:
    return None if a is None else documento(a)


def _comun(p: Publicacion) -> dict[str, Any]:
    return {
        "id": p.id,
        "tipo": p.tipo,
        "categoria": p.categoria,
        "titulo": p.titulo,
        "fecha": p.fecha.isoformat(),
        "ejercicio": p.ejercicio,
    }


def _contenido(d: Detalle) -> dict[str, Any]:
    p, foto = d.publicacion, d.foto
    return {
        "extracto": p.extracto,
        "cuerpo": p.cuerpo,
        "archivo": _archivo(d.adjunto),
        "foto": foto and {"id": foto.id, "alt": p.foto_alt, **(foto.analisis or {})},
        "partidas": [
            {"concepto": concepto, "importe_centimos": importe} for concepto, importe in d.partidas
        ],
        "total_centimos": sum(importe for _, importe in d.partidas),
    }


def _fila(f: Fila) -> dict[str, Any]:
    return {
        **_comun(f.publicacion),
        "extracto": f.publicacion.extracto,
        "tiene_texto": f.tiene_texto,
        "archivo": _archivo(f.adjunto),
    }


def pagina(p: Pagina) -> dict[str, Any]:
    return {"elementos": [_fila(f) for f in p.filas], "total": p.total}


def publicacion_corredor(d: Detalle) -> dict[str, Any]:
    return {
        **_comun(d.publicacion),
        "tiene_texto": bool(d.publicacion.cuerpo),
        **_contenido(d),
    }


def seccion_corredor(s: Seccion) -> dict[str, Any]:
    return {
        "es_socio": s.es_socio,
        "ejercicios": list(s.ejercicios),
        "ejercicio": s.ejercicio,
        "resumen": publicacion_corredor(s.resumen) if s.resumen else None,
        "boletin": pagina(s.boletin),
        "documentos": pagina(s.documentos),
    }


# ── Panel ────────────────────────────────────────────────────────────────────────────────────


def fila_panel(p: Publicacion) -> dict[str, Any]:
    return {**_comun(p), "audiencia": p.audiencia, "estado": p.estado}


def ficha_panel(f: FichaPanel) -> dict[str, Any]:
    p = f.detalle.publicacion
    return {
        **fila_panel(p),
        **_contenido(f.detalle),
        "falta": list(f.falta),
        "publicada_en": a_iso(p.publicada_en) or None,
        "retirada_en": a_iso(p.retirada_en) or None,
        "motivo_retirada": p.motivo_retirada,
        "autor": f.autor,
        "version": p.version,
        "creado_en": a_iso(p.creado_en),
        "actualizado_en": a_iso(p.actualizado_en),
    }
