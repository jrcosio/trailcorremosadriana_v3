"""Envíos masivos de correo (feature 024; `contracts/comunicaciones.openapi.yaml`).

Ninguna salida lleva la dirección de nadie: de quien falla se dice el nombre (FR-034).
"""

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StrictInt

from app.models.envios import ASUNTO_MAXIMO, CUERPO_MAXIMO
from app.schemas.area_quedadas import Momento, Version
from app.schemas.area_ventajas import ID_MAXIMO, Linea, Parrafo, una_linea
from app.services.cuentas import validar_correo
from app.services.envios import AVISOS_TEXTO, Cifras, Ficha, Fila, Prevision
from app.services.fechas import a_iso

Estado = Literal["borrador", "programado", "enviando", "enviado", "detenido", "cancelado"]
Categoria = Literal["novedades", "informacion"]
Grupo = Literal["socios", "modalidad", "antiguos", "cuentas"]
Asunto = Annotated[Linea, Field(min_length=3, max_length=ASUNTO_MAXIMO)]
Cuerpo = Annotated[Parrafo, Field(max_length=CUERPO_MAXIMO)]
Identificador = Annotated[StrictInt, Field(ge=1, le=ID_MAXIMO)]
Numero = Annotated[StrictInt, Field(ge=0, le=ID_MAXIMO)]
Direccion = Annotated[str, BeforeValidator(una_linea), AfterValidator(validar_correo)]


class _Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EnvioNuevo(_Entrada):
    """Basta con el asunto: lo demás se pide al enviarlo (FR-002)."""

    asunto: Asunto
    cuerpo: Cuerpo = ""
    categoria: Categoria = "novedades"
    audiencia: Grupo = "socios"
    plan_id: Identificador | None = None
    publicacion_id: Identificador | None = None


class EnvioEdicion(_Entrada):
    """Solo cambia lo que llega; un nulo explícito, solo donde se puede quitar."""

    version: Version
    asunto: Asunto = Field(default=None)
    cuerpo: Cuerpo = Field(default=None)
    categoria: Categoria = Field(default=None)
    audiencia: Grupo = Field(default=None)
    plan_id: Identificador | None = None
    publicacion_id: Identificador | None = None

    def cambios(self) -> dict[str, Any]:
        return {c: getattr(self, c) for c in self.model_fields_set - {"version"}}


class VersionEntrada(_Entrada):
    version: Version


class EnviarEntrada(VersionEntrada):
    # Las personas que ha leído quien confirma (FR-013).
    destinatarios: Numero


class ProgramarEntrada(EnviarEntrada):
    cuando: Momento


class PruebaEntrada(_Entrada):
    correo: Direccion


def _por_motivo(pares: tuple[tuple[str, int], ...]) -> list[dict[str, Any]]:
    return [{"motivo": motivo, "cuantos": n} for motivo, n in pares]


def prevision(p: Prevision) -> dict[str, Any]:
    """Esquema Recuento."""
    return {
        "destinatarios": p.recuento.destinatarios,
        "excluidos": _por_motivo(p.recuento.excluidos),
        "sale_en": a_iso(p.sale_en),
        "espera": p.espera,
        "sigue_en": a_iso(p.sigue_en) or None,
    }


def _cifras(c: Cifras) -> dict[str, int]:
    return {
        "destinatarios": c.destinatarios,
        "enviados": c.enviados,
        "pendientes": c.pendientes,
        "fallidos": c.fallidos,
        "omitidos": c.total_omitidos,
    }


def fila(f: Fila) -> dict[str, Any]:
    """Esquema Fila."""
    e = f.envio
    return {
        "id": e.id,
        "asunto": e.asunto,
        "categoria": e.categoria,
        "audiencia": e.audiencia,
        "modalidad": f.modalidad,
        "estado": e.estado,
        "programado_para": a_iso(e.programado_para) or None,
        "sale_en": a_iso(f.sale_en) or None,
        "iniciado_en": a_iso(e.iniciado_en) or None,
        "terminado_en": a_iso(e.terminado_en) or None,
        "actualizado_en": a_iso(e.actualizado_en),
        "cifras": _cifras(f.cifras),
    }


def ficha(f: Ficha) -> dict[str, Any]:
    """Esquema Ficha."""
    e, p = f.envio, f.publicacion
    return {
        **fila(f),
        "cuerpo": e.cuerpo,
        "plan_id": e.plan_id,
        "publicacion": None
        if p is None
        else {"id": p.id, "titulo": p.titulo, "audiencia": p.audiencia, "estado": p.estado},
        "falta": list(f.falta),
        "aviso": AVISOS_TEXTO[e.aviso] if e.aviso else None,
        "omitidos": _por_motivo(f.cifras.omitidos),
        "autor": f.autor,
        "creado_en": a_iso(e.creado_en),
        "version": e.version,
    }


def fallidos(filas: list[tuple[int | None, str, str]], total: int) -> dict[str, Any]:
    return {
        "fallidos": [{"cuenta_id": c, "nombre": nombre, "error": e} for c, nombre, e in filas],
        "total": total,
    }
