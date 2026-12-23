"""Quedadas, organizadores y archivos privados (feature 020; `contracts/quedadas.openapi.yaml`).

Una salida por audiencia. Lo que recibe un corredor que no organiza la quedada no lleva apellidos,
correos ni identificadores de nadie (FR-031); el listado operativo, solo el nombre y su plaza.
"""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StrictInt

from app.models import ArchivoPrivado, Quedada, Ruta
from app.schemas.area_ventajas import ID_MAXIMO, Linea, Parrafo
from app.services.designaciones import FilaDesignacion
from app.services.fechas import a_instante, a_iso
from app.services.quedadas import (
    DatosQuedada,
    Ficha,
    FichaPanel,
    FilaAgenda,
    FilaPanel,
    MiPlaza,
    Nombres,
    Organizador,
    Participante,
    Quien,
)

ARCHIVO_ID_MAXIMO = 2**53
SituacionPanel = Literal["proximas", "pasadas", "canceladas", "sin_organizador", "todas"]
Version = Annotated[StrictInt, Field(ge=1, le=ID_MAXIMO)]
# El servicio exige de 3 a 500 y lo explica: aquí solo se acota la entrada.
Motivo = Annotated[Parrafo, Field(max_length=2000)]

_LOCAL = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")


def _hora_peninsular(valor: object) -> object:
    """`AAAA-MM-DDTHH:MM`, sin zona: la hora a la que hay que estar allí (research R10).

    Un año a medio escribir («0027») es una fecha correcta para el calendario, y como límite
    pasaba: se rechaza lo que no cabe entre 2000 y 2100, igual que en las ventajas (018).
    """
    if not isinstance(valor, str) or not _LOCAL.fullmatch(valor):
        raise ValueError("Fecha y hora no válidas")
    if not 2000 <= int(valor[:4]) <= 2100:
        raise ValueError("Fecha fuera de rango")
    return a_instante(valor)


def _numero(valor: object) -> object:
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        raise ValueError("Número no válido")
    return valor


Momento = Annotated[datetime, BeforeValidator(_hora_peninsular)]
Distancia = Annotated[Decimal, BeforeValidator(_numero), Field(gt=0, le=300, decimal_places=2)]


def _nulo(validador: Any) -> Any:
    return lambda v: None if v is None else validador(v)


MomentoONulo = Annotated[datetime | None, BeforeValidator(_nulo(_hora_peninsular))]
Aforo = Annotated[StrictInt, Field(ge=1, le=500)]
ArchivoId = Annotated[StrictInt, Field(ge=1, le=ARCHIVO_ID_MAXIMO)]
RutaId = Annotated[StrictInt, Field(ge=1, le=ID_MAXIMO)]


class _Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuedadaEntrada(_Entrada):
    """Los límites de cada campo están en data-model.md «Validación de la entrada»."""

    titulo: Annotated[Linea, Field(min_length=3, max_length=120)]
    descripcion: Annotated[Parrafo, Field(max_length=2000)] = ""
    inicio: Momento
    limite_inscripcion: MomentoONulo = None
    punto_encuentro: Annotated[Linea, Field(min_length=3, max_length=200)]
    responsable: Annotated[Linea, Field(min_length=2, max_length=120)]
    recorrido: Annotated[Parrafo, Field(min_length=3, max_length=1000)]
    distancia_km: Distancia
    desnivel_m: Annotated[StrictInt, Field(ge=0, le=20000)]
    dificultad: Literal["baja", "media", "alta"]
    ritmo: Annotated[Linea, Field(min_length=2, max_length=120)]
    recomendaciones: Annotated[Parrafo, Field(max_length=1000)] = ""
    aforo: Aforo | None = None
    audiencia: Literal["socios", "cuentas"] = "socios"
    gpx_id: ArchivoId | None = None
    ruta_id: RutaId | None = None

    def datos(self) -> DatosQuedada:
        return DatosQuedada(**self.model_dump(exclude={"version"}))


class QuedadaEdicion(QuedadaEntrada):
    """El formulario entero: un campo que falte no puede vaciar el dato ni quitar el track."""

    descripcion: Annotated[Parrafo, Field(max_length=2000)]
    limite_inscripcion: MomentoONulo
    recomendaciones: Annotated[Parrafo, Field(max_length=1000)]
    aforo: Aforo | None
    audiencia: Literal["socios", "cuentas"]
    gpx_id: ArchivoId | None
    ruta_id: RutaId | None
    version: Version


class CancelarEntrada(_Entrada):
    motivo: Motivo
    version: Version


class MotivoSoloEntrada(_Entrada):
    motivo: Motivo


class DesignarEntrada(_Entrada):
    cuenta_id: Annotated[StrictInt, Field(ge=1, le=ID_MAXIMO)]


# ── Corredor ─────────────────────────────────────────────────────────────────────────────────


def _base(q: Quedada, inscritos: int, situacion: str) -> dict[str, Any]:
    return {
        "id": q.id,
        "titulo": q.titulo,
        "inicio": a_iso(q.inicio),
        "punto_encuentro": q.punto_encuentro,
        "distancia_km": float(q.distancia_km),
        "desnivel_m": q.desnivel_m,
        "dificultad": q.dificultad,
        "inscritos": inscritos,
        "aforo": q.aforo,
        "situacion": situacion,
    }


def _resto(q: Quedada) -> dict[str, Any]:
    return {
        "descripcion": q.descripcion,
        "limite_inscripcion": a_iso(q.limite_inscripcion) if q.limite_inscripcion else None,
        "responsable": q.responsable,
        "recorrido": q.recorrido,
        "ritmo": q.ritmo,
        "recomendaciones": q.recomendaciones,
        "audiencia": q.audiencia,
        "motivo_cancelacion": q.motivo_cancelacion,
    }


def track(a: ArchivoPrivado) -> dict[str, Any]:
    return {"id": a.id, "nombre": a.nombre_original or "recorrido.gpx", "tamano": a.tamano}


def _ruta(r: Ruta | None) -> dict[str, Any] | None:
    """De qué ruta partió (021): `disponible` dice si sigue en la biblioteca."""
    if r is None:
        return None
    return {"id": r.id, "titulo": r.titulo, "disponible": r.estado == "publicada"}


def agenda_corredor(
    q: Quien, filas: list[FilaAgenda], total: int, limite: int, desplazamiento: int
) -> dict[str, Any]:
    return {
        "elementos": [
            {
                **_base(f.quedada, f.inscritos, f.situacion),
                "apuntado": f.apuntado,
                "organizo": f.organizo,
            }
            for f in filas
        ],
        "total": total,
        "limite": limite,
        "desplazamiento": desplazamiento,
        "socio": q.socio,
        "organizador": q.organizador,
    }


def mi_plaza(p: MiPlaza) -> dict[str, Any]:
    return {
        "apuntado": p.apuntado,
        "inscritos": p.inscritos,
        "aforo": p.aforo,
        "situacion": p.situacion,
        "motivo_no": p.motivo_no,
        "puede_apuntarse": p.puede_apuntarse,
        "puede_cancelar": p.puede_cancelar,
    }


def ficha_corredor(f: Ficha) -> dict[str, Any]:
    return {
        **_base(f.quedada, f.plaza.inscritos, f.plaza.situacion),
        **mi_plaza(f.plaza),
        **_resto(f.quedada),
        "ve_inscritos": f.ve_inscritos,
        "gpx": track(f.gpx) if f.gpx else None,
        "ruta": _ruta(f.ruta),
        "organizo": f.organizo,
        "editable": f.editable,
        "version": f.quedada.version if f.organizo else None,
    }


def nombres_corredor(n: Nombres) -> dict[str, Any]:
    return {
        "inscritos": n.inscritos,
        "nombres": list(n.nombres),
        "sin_nombre": n.inscritos - n.con_nombre,
        "total": n.con_nombre,
    }


def participantes_salida(
    filas: list[Participante], confirmadas: int, total: int, limite: int, desplazamiento: int
) -> dict[str, Any]:
    """El mismo listado para quien la organiza y para el panel (FR-030)."""
    return {
        "elementos": [
            {
                "id": p.inscripcion.id,
                "nombre": p.nombre,
                "estado": p.inscripcion.estado,
                "inscrita_en": a_iso(p.inscripcion.creada_en),
                "cancelada_en": a_iso(p.inscripcion.cancelada_en)
                if p.inscripcion.cancelada_en
                else None,
            }
            for p in filas
        ],
        "confirmadas": confirmadas,
        "total": total,
        "limite": limite,
        "desplazamiento": desplazamiento,
    }


# ── Panel ────────────────────────────────────────────────────────────────────────────────────


def _organizador(o: Organizador | None) -> dict[str, Any] | None:
    if o is None:
        return None
    return {"cuenta_id": o.cuenta_id, "nombre": o.nombre, "vigente": o.vigente}


def quedada_fila(f: FilaPanel) -> dict[str, Any]:
    return {
        **_base(f.quedada, f.inscritos, f.situacion),
        "responsable": f.quedada.responsable,
        "organizador": _organizador(f.organizador),
    }


def quedada_panel(f: FichaPanel) -> dict[str, Any]:
    q = f.quedada
    return {
        **_base(q, f.inscritos, f.situacion),
        **_resto(q),
        "gpx": track(f.gpx) if f.gpx else None,
        "ruta": _ruta(f.ruta),
        "organizador": _organizador(f.organizador),
        "cancelada_en": a_iso(q.cancelada_en) if q.cancelada_en else None,
        "editable": f.editable,
        "version": q.version,
        "creado_en": a_iso(q.creado_en),
        "actualizado_en": a_iso(q.actualizado_en),
    }


def designacion_panel(f: FilaDesignacion) -> dict[str, Any]:
    d, c = f.designacion, f.cuenta
    return {
        "id": d.id,
        "cuenta": {
            "id": c.id,
            "nombre": f"{c.nombre} {c.apellidos}".strip(),
            "correo": c.correo,
            "estado": c.estado,
        },
        "concedida_en": a_iso(d.concedida_en),
        "concedida_por": f.concedida_por,
        "revocada_en": a_iso(d.revocada_en) if d.revocada_en else None,
        "revocada_por": f.revocada_por,
        "motivo": d.motivo,
        "proximas": f.proximas,
    }


def resumen_quedadas(proximas: int, sin_organizador: int) -> dict[str, Any]:
    """Bloque del resumen: cada número lleva al listado que lo reproduce (FR-039)."""

    def indicador(total: int, situacion: str) -> dict[str, Any]:
        return {"total": total, "filtro": {"situacion": situacion}, "listado": "quedadas"}

    return {
        "proximas": indicador(proximas, "proximas"),
        "sin_organizador": indicador(sin_organizador, "sin_organizador"),
    }
