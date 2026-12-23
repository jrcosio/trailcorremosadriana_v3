"""Empresas colaboradoras y ventajas (feature 018; `contracts/ventajas.openapi.yaml`).

Entradas del panel y una salida por audiencia. Un código solo sale en `directorio` (socio que puede
usarla y vista previa) y en `ventaja_panel` (su editor); los listados dicen si lo hay, no cuál
(FR-028, FR-036).
"""

import re
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Discriminator,
    Field,
    RootModel,
    StrictBool,
    StrictInt,
    Tag,
)

from app.core.referencias import referencia_valida, url_externa_segura
from app.models import PlanSocio
from app.services.cuentas import validar_correo, validar_telefono
from app.services.fechas import a_iso
from app.services.ventajas import (
    ESTADOS_EMPRESA_TEXTO,
    ESTADOS_TEXTO,
    ORDEN_MAX,
    TIPOS_TEXTO,
    FilaEmpresa,
    FilaVentaja,
    GrupoEmpresa,
)

ID_MAXIMO = 2**31 - 1
EstadoEmpresa = Literal["habilitada", "deshabilitada", "archivada", "todas"]
EstadoVentaja = Literal["borrador", "programada", "visible", "oculta", "caducada"]

# Caracteres que no se ven o que PostgreSQL no admite (el nulo), salvo el salto y el tabulador.
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029]")
_IMAGEN = re.compile(r"/media/[0-9a-f]{32}\.(jpg|png|webp)")
_NO_IMAGEN = re.compile(r"\.(pdf|gpx)$", re.IGNORECASE)
_DIA = re.compile(r"\d{4}-\d{2}-\d{2}")


# ── Validación de cada campo (data-model.md «Validación», R17) ───────────────────────────────


def _parrafo(valor: object) -> object:
    """Recorta y unifica los saltos de línea; lo que no es texto lo rechaza Pydantic."""
    if not isinstance(valor, str):
        return valor
    texto = valor.replace("\r\n", "\n").strip()
    if _CONTROL.search(texto):
        raise ValueError("Carácter no admitido")
    return texto


def una_linea(valor: object) -> object:
    texto = _parrafo(valor)
    if isinstance(texto, str) and ("\n" in texto or "\t" in texto):
        raise ValueError("Debe ir en una sola línea")
    return texto


def _nulo(valor: str | None) -> str | None:
    return valor or None


def _logo(valor: str) -> str:
    # Un colaborador de la 009 puede tener cualquier referencia; uno nuevo, solo una imagen (R7).
    if not referencia_valida(valor) or _NO_IMAGEN.search(valor):
        raise ValueError("Logotipo no válido")
    return valor


def _web(valor: str) -> str:
    if not url_externa_segura(valor):
        raise ValueError("Enlace no válido")
    return valor


def _correo(valor: str | None) -> str | None:
    return validar_correo(valor) if valor else None


def _telefono(valor: str | None) -> str | None:
    return validar_telefono(valor) if valor else None


def imagen_subida(valor: str | None) -> str | None:
    """Una imagen de `/media`, o nada; también la usan los artículos (022)."""
    if valor and not _IMAGEN.fullmatch(valor):
        raise ValueError("Imagen no válida")
    return valor or None


def _dia(valor: object) -> object:
    """Solo «AAAA-MM-DD»: Pydantic aceptaría también un número o una fecha con hora."""
    if valor is not None and not (isinstance(valor, str) and _DIA.fullmatch(valor)):
        raise ValueError("Fecha no válida")
    return valor


def _anio(valor: date | None) -> date | None:
    if valor and not 2000 <= valor.year <= 2100:
        raise ValueError("Fecha fuera de rango")
    return valor


Parrafo = Annotated[str, BeforeValidator(_parrafo)]
Linea = Annotated[str, BeforeValidator(una_linea)]
LineaONada = Annotated[str | None, BeforeValidator(una_linea), AfterValidator(_nulo)]
Nombre = Annotated[Linea, Field(min_length=1, max_length=150)]
Logo = Annotated[Linea, Field(min_length=1), AfterValidator(_logo)]
Web = Annotated[Linea, AfterValidator(_web)]
Descripcion = Annotated[Parrafo, Field(max_length=1000)]
Direccion = Annotated[Linea, Field(max_length=200)]
Correo = Annotated[LineaONada, AfterValidator(_correo)]
Telefono = Annotated[LineaONada, AfterValidator(_telefono)]
Orden = Annotated[StrictInt, Field(ge=0, le=ORDEN_MAX)]
Titulo = Annotated[Linea, Field(min_length=1, max_length=120)]
TipoBeneficio = Literal["porcentaje", "importe", "regalo", "condicion"]
Valor = Annotated[Linea, Field(min_length=1, max_length=80)]
Condiciones = Annotated[Parrafo, Field(min_length=1, max_length=2000)]
# El límite va en el texto y no en la unión: Pydantic no sabe medir un nulo.
Codigo = Annotated[
    Annotated[str, Field(max_length=60)] | None, BeforeValidator(una_linea), AfterValidator(_nulo)
]
Ambito = Annotated[
    Annotated[str, Field(max_length=120)] | None, BeforeValidator(una_linea), AfterValidator(_nulo)
]
Imagen = Annotated[LineaONada, AfterValidator(imagen_subida)]
Modalidad = Literal["base", "colaborador"] | None
Dia = Annotated[date, BeforeValidator(_dia), AfterValidator(_anio)]
DiaONada = Annotated[date | None, BeforeValidator(_dia), AfterValidator(_anio)]
Version = Annotated[StrictInt, Field(ge=1)]


# ── Entradas ─────────────────────────────────────────────────────────────────────────────────
# Un campo que no llega no cambia. `Field(default=None)` no se valida, así que un nulo explícito
# se rechaza en los campos que no lo admiten.


class _Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    def recibidos(self, *menos: str) -> dict[str, Any]:
        return {c: getattr(self, c) for c in self.model_fields_set if c not in menos}


class EmpresaExistente(_Entrada):
    entidad_id: Annotated[StrictInt, Field(ge=1, le=ID_MAXIMO)]


class EmpresaNueva(_Entrada):
    nombre: Nombre
    logo: Logo
    web: Web = ""


def _forma(datos: Any) -> str:
    return "existente" if isinstance(datos, dict) and "entidad_id" in datos else "nueva"


class EmpresaAlta(
    RootModel[
        Annotated[
            Annotated[EmpresaExistente, Tag("existente")] | Annotated[EmpresaNueva, Tag("nueva")],
            Discriminator(_forma),
        ]
    ]
):
    """Una de las dos formas. Suelta, FastAPI perdería el discriminador y con él el campo."""


class EmpresaCambios(_Entrada):
    version: Version
    version_web: Version = Field(default=None)
    nombre: Nombre = Field(default=None)
    logo: Logo = Field(default=None)
    web: Web = Field(default=None)
    publicada_web: StrictBool = Field(default=None)
    descripcion: Descripcion = Field(default=None)
    direccion: Direccion = Field(default=None)
    correo: Correo = None
    telefono: Telefono = None
    orden: Orden = Field(default=None)
    habilitada: StrictBool = Field(default=None)
    archivada: StrictBool = Field(default=None)


class VentajaNueva(_Entrada):
    empresa_id: Annotated[StrictInt, Field(ge=1, le=ID_MAXIMO)]
    titulo: Titulo
    descripcion: Descripcion = ""
    tipo_beneficio: TipoBeneficio
    valor: Valor
    condiciones: Condiciones
    codigo: Codigo = None
    ambito: Ambito = None
    imagen: Imagen = None
    modalidad: Modalidad = None
    desde: Dia
    hasta: DiaONada = None
    orden: Orden = Field(default=None)


class VentajaCambios(_Entrada):
    version: Version
    titulo: Titulo = Field(default=None)
    descripcion: Descripcion = Field(default=None)
    tipo_beneficio: TipoBeneficio = Field(default=None)
    valor: Valor = Field(default=None)
    condiciones: Condiciones = Field(default=None)
    codigo: Codigo = None
    ambito: Ambito = None
    imagen: Imagen = None
    modalidad: Modalidad = None
    desde: Dia = Field(default=None)
    hasta: DiaONada = None
    orden: Orden = Field(default=None)
    publicada: StrictBool = Field(default=None)


# ── Salidas ──────────────────────────────────────────────────────────────────────────────────


def _modalidad(plan: PlanSocio | None) -> dict[str, str] | None:
    return {"codigo": plan.codigo, "nombre": plan.nombre} if plan else None


def _de_la_ventaja(f: FilaVentaja) -> dict[str, Any]:
    v = f.ventaja
    return {
        "id": v.id,
        "titulo": v.titulo,
        "tipo_beneficio": v.tipo_beneficio,
        "tipo_texto": TIPOS_TEXTO[v.tipo_beneficio],
        "valor": v.valor,
        "desde": f.desde.isoformat(),
        "hasta": f.hasta.isoformat() if f.hasta else None,
    }


def _detalle(f: FilaVentaja) -> dict[str, Any]:
    v = f.ventaja
    return {
        "descripcion": v.descripcion,
        "condiciones": v.condiciones,
        "ambito": v.ambito,
        "imagen": v.imagen,
        "codigo": v.codigo,
    }


def _de_la_ficha(e: FilaEmpresa | GrupoEmpresa) -> dict[str, Any]:
    return {
        "web": e.entidad.web,
        "descripcion": e.ficha.descripcion,
        "direccion": e.ficha.direccion,
        "correo": e.ficha.contacto_correo,
        "telefono": e.ficha.contacto_telefono,
    }


def directorio(grupos: list[GrupoEmpresa]) -> dict[str, Any]:
    """Esquema Directorio: lo que ve el socio, y la vista previa del panel (FR-017, FR-019)."""
    return {
        "empresas": [
            {
                "id": g.ficha.id,
                "nombre": g.entidad.nombre,
                "logo": g.entidad.logo,
                **_de_la_ficha(g),
                "ventajas": [{**_de_la_ventaja(f), **_detalle(f)} for f in g.ventajas],
            }
            for g in grupos
        ]
    }


def empresa_fila(e: FilaEmpresa) -> dict[str, Any]:
    """Esquema EmpresaFila."""
    return {
        "id": e.ficha.id,
        "nombre": e.entidad.nombre,
        "logo": e.entidad.logo,
        "estado": e.estado,
        "estado_texto": ESTADOS_EMPRESA_TEXTO[e.estado],
        "publicada_web": e.entidad.publicada,
        "orden": e.ficha.orden,
        "ventajas_total": e.total,
        "ventajas_visibles": e.visibles,
    }


def empresa_panel(e: FilaEmpresa) -> dict[str, Any]:
    """Esquema Empresa: con las dos versiones, la de la ficha y la de la web (R2)."""
    archivada_en = e.ficha.archivada_en
    return {
        **empresa_fila(e),
        **_de_la_ficha(e),
        "entidad_id": e.entidad.id,
        "archivada_en": a_iso(archivada_en) if archivada_en else None,
        "version": e.ficha.version,
        "version_web": e.entidad.version,
    }


def ventaja_fila(f: FilaVentaja) -> dict[str, Any]:
    """Esquema VentajaFila: dice si hay código, nunca cuál."""
    return {
        **_de_la_ventaja(f),
        "empresa": {"id": f.ficha.id, "nombre": f.entidad.nombre},
        "modalidad": _modalidad(f.plan),
        "estado": f.estado,
        "estado_texto": ESTADOS_TEXTO[f.estado],
        "motivo": f.motivo,
        "con_codigo": f.ventaja.codigo is not None,
        "orden": f.ventaja.orden,
    }


def ventaja_panel(f: FilaVentaja) -> dict[str, Any]:
    """Esquema Ventaja, para su editor."""
    return {
        **ventaja_fila(f),
        **_detalle(f),
        "publicada": f.ventaja.publicada,
        "version": f.ventaja.version,
    }


def resumen_ventajas(numeros: dict[str, int]) -> dict[str, Any]:
    """Bloque `ventajas` del resumen: cada número con el filtro que lo reproduce (FR-029)."""
    filtros = {
        "empresas_habilitadas": {"estado": "habilitada"},
        "visibles": {"vista": "ventajas", "estado": "visible"},
    }
    return {
        clave: {"total": numeros[clave], "filtro": filtro, "listado": "ventajas"}
        for clave, filtro in filtros.items()
    }
