"""Pasaporte (feature 019; `contracts/pasaporte.openapi.yaml`).

Entradas y una salida por audiencia. Lo del corredor no lleva la nota interna, quién resolvió ni
nada de otra cuenta (FR-007, FR-018); lo del panel, sí.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from app.models import AclaracionVinculo
from app.schemas.area_ventajas import ID_MAXIMO, Linea, Parrafo
from app.services.fechas import a_iso
from app.services.pasaporte import Acceso, EnPausa, Historial, Marca, Participacion
from app.services.vinculos import FichaSolicitud, Fila, FilaSolicitud, MiSolicitud, Opcion

Situacion = Literal[
    "por_atender",
    "pendiente",
    "requiere_informacion",
    "aprobada",
    "en_revision",
    "rechazada",
    "todas",
]
Version = Annotated[StrictInt, Field(ge=1, le=ID_MAXIMO)]
ResultadoId = Annotated[StrictInt, Field(ge=1, le=2**53)]
Dorsal = Annotated[Linea, Field(min_length=1, max_length=30)]
# El servicio exige de 3 a 500 y lo explica: aquí solo se acota la entrada.
Motivo = Annotated[Parrafo, Field(max_length=2000)]
Nota = Annotated[Parrafo, Field(max_length=500)]


class _Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SolicitudEntrada(_Entrada):
    clasificacion: str = Field(min_length=1, max_length=100)
    dorsal: Dorsal
    comentario: Annotated[Parrafo, Field(max_length=1000)] = ""


class RespuestaEntrada(_Entrada):
    respuesta: Annotated[Parrafo, Field(min_length=1, max_length=1000)]
    version: Version


class DecisionEntrada(_Entrada):
    decision: Literal["aprobar", "pedir_aclaracion", "rechazar"]
    resultado_id: ResultadoId | None = None
    evidencia: StrictBool | None = None
    motivo: Motivo | None = None
    nota_interna: Nota | None = None
    version: Version


class ConfirmarEntrada(_Entrada):
    resultado_id: ResultadoId
    evidencia: StrictBool
    version: Version


class RetirarEntrada(_Entrada):
    motivo: Motivo
    version: Version


# ── Corredor ─────────────────────────────────────────────────────────────────────────────────


def _aclaracion(a: AclaracionVinculo) -> dict[str, Any]:
    return {
        "pregunta": a.pregunta,
        "pedida_en": a_iso(a.pedida_en),
        "respuesta": a.respuesta,
        "respondida_en": a_iso(a.respondida_en) if a.respondida_en else None,
    }


def opciones_corredor(opciones: list[Opcion]) -> dict[str, Any]:
    """Por edición, en el orden en que llegan."""
    ediciones: dict[int, list[dict[str, Any]]] = {}
    for o in opciones:
        ediciones.setdefault(o.anio, []).append(
            {
                "clasificacion": o.clasificacion,
                "prueba": o.prueba,
                "km": o.km,
                "ya_pedida": o.ya_pedida,
            }
        )
    return {"ediciones": [{"anio": str(a), "pruebas": p} for a, p in ediciones.items()]}


def mi_solicitud(m: MiSolicitud) -> dict[str, Any]:
    s = m.solicitud
    return {
        "id": s.id,
        "anio": s.edicion_anio,
        "prueba": s.prueba,
        "dorsal": s.dorsal,
        "comentario": s.comentario_privado,
        "estado": s.estado,
        "en_revision": m.en_revision,
        "motivo": s.motivo_resolucion if s.estado == "rechazada" else None,
        "aclaraciones": [_aclaracion(a) for a in m.aclaraciones],
        "creado_en": a_iso(s.creado_en),
        "resuelta_en": a_iso(s.resuelta_en) if s.resuelta_en else None,
        "version": s.version,
    }


def _participacion(p: Participacion) -> dict[str, Any]:
    return {
        "id": p.id,
        "anio": p.anio,
        "prueba": p.prueba,
        "km": p.km,
        "desnivel": p.desnivel,
        "dorsal": p.dorsal,
        "tiempo": p.tiempo,
        "puesto": p.puesto,
        "categoria": p.categoria,
        "puesto_categoria": p.puesto_categoria,
        "ritmo": p.ritmo,
        "estado": p.estado,
        "terminada": p.terminada,
        "diploma": p.terminada,
    }


def _en_pausa(e: EnPausa) -> dict[str, Any]:
    return {"id": e.id, "anio": e.anio, "prueba": e.prueba, "dorsal": e.dorsal, "causa": e.causa}


def _marca(m: Marca) -> dict[str, Any]:
    return {
        "prueba": m.prueba,
        "km": m.km,
        "mejor": {"anio": m.mejor.anio, "tiempo": m.mejor.tiempo},
        "evolucion": [
            {"anio": p.anio, "tiempo": p.tiempo, "diferencia": diferencia}
            for p, diferencia in m.evolucion
        ],
    }


def pasaporte_corredor(acceso: Acceso, h: Historial | None) -> dict[str, Any]:
    """Sin historial (cerrado, o «solo socios» sin haberlo sido) no va nada más (R10)."""
    base = {
        "acceso": acceso.valor,
        "disponible": h is not None,
        "puede_solicitar": acceso.solicitar,
    }
    if h is None:
        return base
    r = h.resumen
    return {
        **base,
        "resumen": {
            "ediciones": r.ediciones,
            "pruebas": r.pruebas,
            "km": r.km,
            "sin_km": r.sin_km,
            "desnivel": r.desnivel,
            "sin_desnivel": r.sin_desnivel,
        },
        "participaciones": [_participacion(p) for p in h.participaciones],
        "en_pausa": [_en_pausa(e) for e in h.en_pausa],
        "marcas": [_marca(m) for m in h.marcas],
    }


# ── Panel ────────────────────────────────────────────────────────────────────────────────────


def solicitud_fila(f: FilaSolicitud) -> dict[str, Any]:
    s, c = f.solicitud, f.cuenta
    return {
        "id": s.id,
        "situacion": f.situacion,
        "anio": s.edicion_anio,
        "prueba": s.prueba,
        "dorsal": s.dorsal,
        "cuenta": {
            "id": c.id,
            "nombre": f"{c.nombre} {c.apellidos}".strip(),
            "correo": c.correo,
            "estado": c.estado,
        },
        "creado_en": a_iso(s.creado_en),
        "respondida": f.respondida,
    }


def fila_oficial(f: Fila) -> dict[str, Any]:
    r = f.resultado
    vinculada = None
    if f.solicitud_id is not None:
        vinculada = {"solicitud_id": f.solicitud_id, "cuenta": f.cuenta}
    return {
        "id": r.id,
        "puesto": r.posicion,
        "dorsal": r.dorsal,
        "nombre": r.nombre,
        "tiempo": r.tiempo,
        "categoria": r.categoria,
        "club": r.club,
        "sexo": r.sexo,
        "estado": r.estado,
        "vinculada": vinculada,
    }


def _vinculo(f: FichaSolicitud) -> dict[str, Any] | None:
    v = f.vinculo
    if v is None:
        return None
    return {
        "id": v.id,
        "estado": v.estado,
        "version": v.version,
        "copia": {
            "dorsal": v.dorsal,
            "nombre": v.nombre_oficial,
            "tiempo": v.tiempo,
            "puesto": v.posicion,
            "categoria": v.categoria,
            "estado": v.estado_deportivo,
        },
        "importada_en_origen": a_iso(v.importada_en_origen),
        "aprobado_por": f.administradores.get(v.aprobado_por or 0),
        "aprobado_en": a_iso(v.aprobado_en),
        "en_revision_desde": a_iso(v.en_revision_desde) if v.en_revision_desde else None,
    }


def solicitud_panel(f: FichaSolicitud) -> dict[str, Any]:
    s, c, clasificacion = f.solicitud, f.cuenta, f.clasificacion
    return {
        "id": s.id,
        "situacion": f.situacion,
        "estado": s.estado,
        "version": s.version,
        "anio": s.edicion_anio,
        "prueba": s.prueba,
        "dorsal": s.dorsal,
        "comentario": s.comentario_privado,
        "nota_interna": s.nota_interna,
        "motivo": s.motivo_resolucion,
        "creado_en": a_iso(s.creado_en),
        "resuelta_en": a_iso(s.resuelta_en) if s.resuelta_en else None,
        "resuelta_por": f.administradores.get(s.resuelta_por or 0),
        "cuenta": {
            "id": c.id,
            "nombre": c.nombre,
            "apellidos": c.apellidos,
            "correo": c.correo,
            "telefono": c.telefono or "",
            "estado": c.estado,
        },
        "aclaraciones": [
            {**_aclaracion(a), "pedida_por": f.administradores.get(a.pedida_por or 0)}
            for a in f.aclaraciones
        ],
        "clasificacion": {
            "id": clasificacion.identificador,
            "titulo": clasificacion.titulo,
            "publicada": clasificacion.publicada,
            "importada_en": a_iso(clasificacion.importada_en),
        }
        if clasificacion
        else None,
        "candidata": fila_oficial(f.candidata) if f.candidata else None,
        "otras": [{"id": o.id, "cuenta": o.cuenta, "situacion": o.situacion} for o in f.otras],
        "vinculo": _vinculo(f),
    }


def resumen_pasaporte(
    acceso: str, en_pausa: bool, pendientes: int, en_revision: int
) -> dict[str, Any]:
    """Bloque del resumen: cada número lleva al listado que lo reproduce (FR-047). Feature 025: si
    está en pausa."""

    def indicador(total: int, situacion: str) -> dict[str, Any]:
        return {"total": total, "filtro": {"situacion": situacion}, "listado": "vinculaciones"}

    return {
        "acceso": acceso,
        "en_pausa": en_pausa,
        "pendientes": indicador(pendientes, "pendiente"),
        "en_revision": indicador(en_revision, "en_revision"),
    }
