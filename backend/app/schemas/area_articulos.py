"""Campañas, artículos y pedidos (feature 022; `contracts/articulos.openapi.yaml`).

Una salida por audiencia. Lo que recibe un corredor no lleva datos de nadie más ni unidades; el
precio, la modalidad y la persona nunca se leen de su petición (FR-011).
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    ValidationInfo,
    field_validator,
)

from app.models import Articulo, Auditoria, Campana
from app.models.articulos import (
    PRECIO_MAXIMO_CENTIMOS,
    PRECIO_MINIMO_CENTIMOS,
    VARIANTES_MAXIMAS,
)
from app.schemas.area_cuenta import auditoria_panel
from app.schemas.area_pagos import persona
from app.schemas.area_quedadas import MomentoONulo, Motivo, Version
from app.schemas.area_ventajas import ID_MAXIMO, Linea, Parrafo, imagen_subida, una_linea
from app.services import campanas, pagos, pedidos
from app.services.fechas import a_iso

EstadoCampana = Literal["borrador", "abierta", "cerrada"]
EstadoPedido = Literal[
    "pendiente_pago",
    "en_revision",
    "reservado",
    "en_produccion",
    "disponible",
    "entregado",
    "por_entregar",
    "expirado",
    "cancelado",
]


# ── Entradas (data-model.md «Validación de la entrada») ──────────────────────────────────────


def _foto(valor: str) -> str:
    if imagen_subida(valor) is None:
        raise ValueError("Falta la foto")
    return valor


def _sin_repetir(valores: list[str]) -> list[str]:
    if len({v.casefold() for v in valores}) != len(valores):
        raise ValueError("Variante repetida")
    return valores


def _aceptadas(valor: bool) -> bool:
    if not valor:
        raise ValueError("Hay que aceptar las condiciones")
    return valor


Titulo = Annotated[Linea, Field(min_length=3, max_length=120)]
Descripcion = Annotated[Parrafo, Field(max_length=2000)]
Recogida = Annotated[Parrafo, Field(max_length=300)]
Condiciones = Annotated[Parrafo, Field(max_length=5000)]
Foto = Annotated[Linea, AfterValidator(_foto)]
Variantes = Annotated[
    list[Annotated[Linea, Field(min_length=1, max_length=40)]],
    Field(max_length=VARIANTES_MAXIMAS),
    AfterValidator(_sin_repetir),
]
# El límite va en el texto y no en la unión: Pydantic no sabe medir un nulo.
Variante = Annotated[
    Annotated[str, Field(max_length=40)] | None,
    BeforeValidator(una_linea),
    AfterValidator(lambda v: v or None),
]
Orden = Annotated[StrictInt, Field(ge=0, le=campanas.ORDEN_MAX)]
Id = Annotated[StrictInt, Field(ge=1, le=ID_MAXIMO)]


class _Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CampanaNueva(_Entrada):
    """Un borrador: solo el título es obligatorio (FR-002)."""

    titulo: Titulo
    descripcion: Descripcion = ""
    inicio: MomentoONulo = None
    fin: MomentoONulo = None
    recogida: Recogida = ""
    recogida_fechas: Recogida = ""
    condiciones: Condiciones = ""
    fabricacion: StrictBool = False


class CampanaEdicion(_Entrada):
    """Solo cambia lo que llega; un nulo explícito, solo en las fechas."""

    version: Version
    titulo: Titulo = Field(default=None)
    descripcion: Descripcion = Field(default=None)
    inicio: MomentoONulo = None
    fin: MomentoONulo = None
    recogida: Recogida = Field(default=None)
    recogida_fechas: Recogida = Field(default=None)
    condiciones: Condiciones = Field(default=None)
    fabricacion: StrictBool = Field(default=None)

    def cambios(self) -> dict[str, Any]:
        return {c: getattr(self, c) for c in self.model_fields_set if c != "version"}


class ArticuloNuevo(_Entrada):
    nombre: Titulo
    foto: Foto
    descripcion: Annotated[Parrafo, Field(max_length=1000)] = ""
    modalidad: Literal["gratis", "de_pago"]
    precio_centimos: Annotated[StrictInt, Field(ge=0, le=PRECIO_MAXIMO_CENTIMOS)]
    variantes: Variantes = []
    orden: Orden | None = None
    se_ofrece: StrictBool = True

    @field_validator("precio_centimos")
    @classmethod
    def _segun_modalidad(cls, valor: int, info: ValidationInfo) -> int:
        """Cero si es gratis; al menos el mínimo de Stripe si es de pago (FR-004)."""
        modalidad = info.data.get("modalidad")
        if modalidad == "gratis" and valor != 0:
            raise ValueError("Un artículo gratuito no tiene precio")
        if modalidad == "de_pago" and valor < PRECIO_MINIMO_CENTIMOS:
            raise ValueError("Precio demasiado bajo")
        return valor


class ArticuloEdicion(ArticuloNuevo):
    """El artículo entero: un campo que falte no puede vaciar el dato."""

    descripcion: Annotated[Parrafo, Field(max_length=1000)]
    variantes: Variantes
    orden: Orden
    se_ofrece: StrictBool
    version: Version


class VersionEntrada(_Entrada):
    version: Version


class AvanzarEntrada(_Entrada):
    """A la vez, solo a fabricación o a disponible: entregar es de uno en uno (FR-030)."""

    estado: Literal["en_produccion", "disponible"]
    articulo_id: Id | None = None


class PasoEntrada(_Entrada):
    estado: Literal["en_produccion", "disponible", "entregado"]
    motivo: Motivo | None = None
    version: Version


class MotivoEntrada(_Entrada):
    motivo: Motivo
    version: Version


class PedidoNuevo(_Entrada):
    """Cualquier otro campo (precio, cuenta, cantidad…) da 400."""

    articulo_id: Id
    variante: Variante = None
    version: Version
    condiciones_version: Version
    acepta_condiciones: Annotated[StrictBool, AfterValidator(_aceptadas)]

    def peticion(self) -> pedidos.Peticion:
        return pedidos.Peticion(
            self.articulo_id, self.variante, self.version, self.condiciones_version
        )


# ── Corredor ─────────────────────────────────────────────────────────────────────────────────


def _fecha(valor: datetime | None) -> str | None:
    return a_iso(valor) if valor else None


def _mi_pedido(o: campanas.Oferta) -> dict[str, Any] | None:
    if o.pedido is None:
        return None
    estado = o.pedido.estado_logistico or o.pedido.estado_economico
    return {
        "id": o.pedido.id,
        "estado_texto": pedidos.ESTADOS_TEXTO["en_revision" if o.en_revision else estado],
        "variante": o.pedido.variante,
        "por_abrir": o.por_abrir,
    }


def _articulo_corredor(o: campanas.Oferta) -> dict[str, Any]:
    a = o.articulo
    return {
        "id": a.id,
        "nombre": a.nombre,
        "foto": a.foto,
        "modalidad": a.modalidad,
        "precio_centimos": a.precio_centimos,
        "pedido": _mi_pedido(o),
    }


def catalogo_corredor(ofertas: Sequence[campanas.Oferta]) -> dict[str, Any]:
    """Por campaña, en el orden del catálogo: por el fin del plazo."""
    por_campana: dict[int, dict[str, Any]] = {}
    for o in ofertas:
        c = o.campana
        fila = por_campana.setdefault(
            c.id,
            {
                "id": c.id,
                "titulo": c.titulo,
                "descripcion": c.descripcion,
                "fin": _fecha(c.fin),
                "articulos": [],
            },
        )
        fila["articulos"].append(_articulo_corredor(o))
    return {"campanas": list(por_campana.values())}


def articulo_ficha(o: campanas.Oferta, pagos_disponibles: bool) -> dict[str, Any]:
    c = o.campana
    return {
        **_articulo_corredor(o),
        "descripcion": o.articulo.descripcion,
        "variantes": list(o.articulo.variantes),
        "version": o.articulo.version,
        "pagos_disponibles": pagos_disponibles,
        "campana": {
            "titulo": c.titulo,
            "fin": _fecha(c.fin),
            "recogida": c.recogida,
            "recogida_fechas": c.recogida_fechas,
            "condiciones": c.condiciones,
            "condiciones_version": c.condiciones_version,
        },
    }


def _pasos(v: pedidos.Vista) -> list[dict[str, Any]]:
    """La línea de progreso; fabricar solo aparece si la campaña lo encarga (FR-029)."""
    p = v.pedido
    if p.estado_logistico is None:
        return []
    momentos = {
        "reservado": p.confirmado_en,
        "en_produccion": None,
        "disponible": p.disponible_en,
        "entregado": p.entregado_en,
    }
    if not v.campana.fabricacion and p.estado_logistico != "en_produccion":
        del momentos["en_produccion"]
    estados = list(momentos)
    actual = estados.index(p.estado_logistico)
    return [
        {
            "texto": pedidos.ESTADOS_TEXTO[e],
            "hecho": n <= actual,
            "actual": n == actual,
            "en": _fecha(momentos[e]),
        }
        for n, e in enumerate(estados)
    ]


def pedido_corredor(v: pedidos.Vista, ahora: datetime) -> dict[str, Any]:
    p, pago = v.pedido, v.pago
    abierto = pago is not None and pagos.abierto(pago)
    se_ofrece = v.articulo.se_ofrece and campanas.en_plazo(v.campana, ahora)
    return {
        "id": p.id,
        "articulo": p.articulo_nombre,
        "articulo_id": p.articulo_id if se_ofrece else None,
        "foto": v.articulo.foto,
        "variante": p.variante,
        "modalidad": p.modalidad,
        "precio_centimos": p.precio_centimos,
        "estado": v.estado,
        "estado_texto": v.estado_texto,
        "pasos": _pasos(v),
        "campana": v.campana.titulo,
        "recogida": v.campana.recogida,
        "recogida_fechas": v.campana.recogida_fechas,
        "condiciones": p.condiciones,
        "creado_en": _fecha(p.creado_en),
        "anulable": v.anulable_por_el_socio(ahora),
        "pago": {
            "id": pago.id,
            "estado": pago.estado,
            "abierto": abierto,
            "checkout_url": pago.checkout_url if abierto else None,
            "url_recibo": pago.url_recibo,
        }
        if pago
        else None,
    }


# ── Panel ────────────────────────────────────────────────────────────────────────────────────


def _campana(c: Campana, ahora: datetime) -> dict[str, Any]:
    situacion = campanas.situacion_de(c, ahora)
    return {
        "id": c.id,
        "titulo": c.titulo,
        "situacion": situacion,
        "situacion_texto": campanas.SITUACIONES_TEXTO[situacion],
        "inicio": _fecha(c.inicio),
        "fin": _fecha(c.fin),
    }


def campana_fila(f: campanas.Fila, ahora: datetime) -> dict[str, Any]:
    return {**_campana(f.campana, ahora), "articulos": f.articulos, "unidades": f.unidades}


def articulo_panel(a: Articulo, con_pedidos: int) -> dict[str, Any]:
    return {
        "id": a.id,
        "nombre": a.nombre,
        "foto": a.foto,
        "descripcion": a.descripcion,
        "modalidad": a.modalidad,
        "precio_centimos": a.precio_centimos,
        "variantes": list(a.variantes),
        "orden": a.orden,
        "se_ofrece": a.se_ofrece,
        "pedidos": con_pedidos,
        "version": a.version,
    }


def campana_panel(f: campanas.Ficha, pagos_disponibles: bool, ahora: datetime) -> dict[str, Any]:
    c = f.campana
    return {
        **_campana(c, ahora),
        "articulos": [articulo_panel(a, n) for a, n in f.articulos],
        "unidades": sum(u.unidades for u in f.unidades),
        "descripcion": c.descripcion,
        "recogida": c.recogida,
        "recogida_fechas": c.recogida_fechas,
        "condiciones": c.condiciones,
        "fabricacion": c.fabricacion,
        "version": c.version,
        "tabla_unidades": [
            {
                "articulo_id": u.articulo_id,
                "articulo": u.articulo,
                "variante": u.variante,
                "unidades": u.unidades,
                "corte": u.corte,
                "ajustes": u.ajustes,
                "por_estado": u.por_estado,
            }
            for u in f.unidades
        ],
        "pendientes_pago": f.pendientes_pago,
        "cobros_en_revision": f.en_revision,
        "falta": list(f.falta),
        "pagos_disponibles": pagos_disponibles,
        "cerrada_en": _fecha(c.cerrada_en),
        "cerrada_por": f.cerrada_por,
    }


def pedido_fila(v: pedidos.Vista) -> dict[str, Any]:
    p = v.pedido
    return {
        "id": p.id,
        "persona": persona(v.cuenta, v.numero_socio) if v.cuenta else None,
        "campana": v.campana.titulo,
        "articulo": p.articulo_nombre,
        "variante": p.variante,
        "modalidad": p.modalidad,
        "precio_centimos": p.precio_centimos,
        "estado": v.estado,
        "estado_texto": v.estado_texto,
        "creado_en": _fecha(p.creado_en),
        "entregado_en": _fecha(p.entregado_en),
        "siguientes": [
            {
                "estado": e,
                "texto": pedidos.ESTADOS_TEXTO[e],
                "exige_motivo": p.estado_logistico == "entregado",
            }
            for e in v.siguientes
        ],
        "version": p.version,
    }


def pedido_panel(
    v: pedidos.Vista,
    vista_pago: pagos.VistaPago | None,
    historial: Sequence[Auditoria],
    administradores: dict[int, str],
) -> dict[str, Any]:
    p, pago = v.pedido, v.pago
    return {
        **pedido_fila(v),
        "campana_id": v.campana.id,
        "condiciones": p.condiciones,
        "ajuste": v.ajuste,
        "confirmado_en": _fecha(p.confirmado_en),
        "disponible_en": _fecha(p.disponible_en),
        "cancelado_en": _fecha(p.cancelado_en),
        "anulable": v.anulable,
        "admisible": v.admisible,
        "pago": {
            "id": pago.id,
            "estado_texto": vista_pago.texto(pago),
            "importe_centimos": pago.importe_centimos,
            "reembolsado_centimos": pago.reembolsado_centimos,
        }
        if pago and vista_pago
        else None,
        "historial": [auditoria_panel(f, administradores) for f in historial],
    }
