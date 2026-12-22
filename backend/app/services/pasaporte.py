"""El Pasaporte del corredor: quién puede usarlo, su historial y sus marcas (feature 019).

Todo se calcula en cada consulta sobre la clasificación **publicada**: una participación solo existe
mientras su vinculación está vigente y su clasificación, publicada (FR-024, FR-040). Aquí no se
guarda nada; las solicitudes y las decisiones están en `services/vinculos.py`.
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Carrera,
    CarreraEdicion,
    Clasificacion,
    Edicion,
    Resultado,
    SolicitudVinculo,
    VinculoResultado,
)
from app.services import ajustes_area, membresia
from app.services.clasificaciones import puesto_categoria_sql
from app.services.errores import Conflicto, NoEncontrado

# Quien es o ha sido socio. `pendiente` aún no ha pagado su primera cuota (014, 015).
HA_SIDO_SOCIO = ("activa", "caducada", "suspendida")

NO_EXISTE = "La participación no existe."
EN_REVISION = (
    "La organización está revisando esta participación. El diploma volverá cuando la confirme."
)
SIN_PUBLICAR = "La clasificación de esta prueba no está publicada en este momento."
SIN_TERMINAR = "Solo hay diploma de las pruebas terminadas."

TIEMPO = re.compile(r"(\d{1,2}):([0-5]\d):([0-5]\d)")
# Estados que contradicen un puesto (R7). Es texto libre del CSV, así que se busca la palabra en
# cualquier sitio: «Descalificado (art. 7)», «DNF km 20». «Finalizado», «Finisher» o nada, no.
NO_TERMINADA = re.compile(
    r"\b(?:nc|np|dnf|dns|dsq|dq|ret|retir\w*|abandon\w*|eliminad[oa]|cuarentena|sin salida"
    r"|des(?:calific|clasific)\w*|no (?:clasific|present|finaliz|termin|complet)\w*"
    r"|fuera de (?:control|tiempo))\b"
)
# «00:00:00» es un tiempo que no se tomó: falta, como una celda vacía (FR-030).
TIEMPO_A_CERO = re.compile(r"[0:., ]*")


# ── Acceso (FR-001 y FR-002; R10) ────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Acceso:
    valor: str
    consultar: bool
    solicitar: bool

    @property
    def abierto(self) -> bool:
        return self.valor != "cerrado"


def abierto(db: Session) -> bool:
    return ajustes_area.leer(db).pasaporte_acceso != "cerrado"


def acceso(
    db: Session,
    cuenta_id: int,
    ahora: datetime,
    estado: membresia.EstadoMembresia | None = None,
) -> Acceso:
    """Qué puede hacer esta cuenta. Con `estado` ya calculado no se vuelve a consultar."""
    valor = ajustes_area.leer(db).pasaporte_acceso
    if valor != "socios":
        return Acceso(valor, valor == "cuentas", valor == "cuentas")
    actual = (estado or membresia.estado(db, cuenta_id, ahora)).estado
    return Acceso(valor, actual in HA_SIDO_SOCIO, actual == "activa")


# ── Participaciones (FR-024 a FR-027) ────────────────────────────────────────────────────────


def segundos(tiempo: str) -> int | None:
    """`H:MM:SS` a segundos; cualquier otro formato no se interpreta (R9)."""
    m = TIEMPO.fullmatch(tiempo.strip())
    return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) if m else None


def tiempo_conocido(tiempo: str) -> str:
    """El tiempo tal como se publicó, o nada si solo tiene ceros."""
    return "" if TIEMPO_A_CERO.fullmatch(tiempo) else tiempo


def _sin_tildes(texto: str) -> str:
    separado = unicodedata.normalize("NFD", texto)
    return "".join(c for c in separado if unicodedata.category(c) != "Mn").lower()


def terminada(posicion: int | None, estado: str) -> bool:
    """Puesto oficial y ningún estado que lo contradiga (FR-027; R7)."""
    limpio = " ".join(_sin_tildes(estado).replace(".", "").split())
    return posicion is not None and not NO_TERMINADA.search(limpio)


@dataclass(frozen=True)
class Participacion:
    id: int
    anio: int
    prueba: str
    carrera_id: int
    carrera_slug: str
    km: float | None
    desnivel: int | None
    dorsal: str
    nombre: str
    tiempo: str
    segundos: int | None
    puesto: int | None
    categoria: str
    puesto_categoria: int | None
    estado: str
    terminada: bool

    @property
    def ritmo(self) -> float | None:
        """Segundos por kilómetro, sin redondear (FR-025)."""
        if not self.terminada or not self.segundos or not self.km:
            return None
        return self.segundos / self.km


@dataclass(frozen=True)
class EnPausa:
    """Una vinculación que ahora no cuenta: solo lo que ya sabía quien la pidió (FR-031)."""

    id: int
    anio: int
    prueba: str
    dorsal: str
    causa: str


@dataclass(frozen=True)
class Resumen:
    ediciones: int
    pruebas: int
    km: float | None
    sin_km: int
    desnivel: int | None
    sin_desnivel: int


@dataclass(frozen=True)
class Marca:
    prueba: str
    km: float
    mejor: Participacion
    # De la más antigua a la más reciente, con la diferencia en segundos respecto a la anterior.
    evolucion: Sequence[tuple[Participacion, int | None]]


@dataclass(frozen=True)
class Historial:
    participaciones: Sequence[Participacion]
    en_pausa: Sequence[EnPausa]
    resumen: Resumen
    marcas: Sequence[Marca]


def _leer(
    db: Session, cuenta_id: int, vinculo_id: int | None = None
) -> list[Participacion | EnPausa]:
    """Las vinculaciones de la cuenta, de la más reciente a la más antigua."""
    consulta = (
        select(
            VinculoResultado,
            SolicitudVinculo,
            Resultado,
            Clasificacion.publicada,
            CarreraEdicion,
            Carrera,
            Edicion.anio,
            puesto_categoria_sql(),
        )
        .join(SolicitudVinculo, SolicitudVinculo.id == VinculoResultado.solicitud_id)
        .outerjoin(Resultado, Resultado.id == VinculoResultado.resultado_id)
        .outerjoin(Clasificacion, Clasificacion.id == Resultado.clasificacion_id)
        .outerjoin(CarreraEdicion, CarreraEdicion.id == VinculoResultado.carrera_edicion_id)
        .outerjoin(Carrera, Carrera.id == CarreraEdicion.carrera_id)
        .outerjoin(Edicion, Edicion.id == CarreraEdicion.edicion_id)
        .where(VinculoResultado.cuenta_id == cuenta_id)
        .order_by(
            SolicitudVinculo.edicion_anio.desc(),
            CarreraEdicion.km.desc().nulls_last(),
            VinculoResultado.id,
        )
    )
    if vinculo_id is not None:
        consulta = consulta.where(VinculoResultado.id == vinculo_id)
    filas: list[Participacion | EnPausa] = []
    for v, s, r, publicada, prueba, carrera, anio, puesto_categoria in db.execute(consulta):
        if v.estado != "vigente" or r is None or prueba is None or not publicada:
            causa = "sin_publicar" if v.estado == "vigente" and r is not None else "en_revision"
            filas.append(EnPausa(v.id, s.edicion_anio, s.prueba, v.dorsal, causa))
            continue
        tiempo = tiempo_conocido(r.tiempo)
        filas.append(
            Participacion(
                id=v.id,
                anio=anio,
                prueba=carrera.nombre,
                carrera_id=carrera.id,
                carrera_slug=carrera.slug,
                # Cero es el valor inicial de la ficha de la prueba: desconocido (R9).
                km=float(prueba.km) or None,
                desnivel=prueba.desnivel or None,
                dorsal=r.dorsal,
                nombre=r.nombre,
                tiempo=tiempo,
                segundos=segundos(tiempo),
                puesto=r.posicion,
                categoria=r.categoria,
                puesto_categoria=puesto_categoria,
                estado=r.estado,
                terminada=terminada(r.posicion, r.estado),
            )
        )
    return filas


# ── Resumen y marcas (FR-028 y FR-029) ───────────────────────────────────────────────────────


def _resumen(terminadas: Sequence[Participacion]) -> Resumen:
    km = [p.km for p in terminadas if p.km is not None]
    desnivel = [p.desnivel for p in terminadas if p.desnivel is not None]
    return Resumen(
        ediciones=len({p.anio for p in terminadas}),
        pruebas=len(terminadas),
        km=round(sum(km), 2) if km else None,
        sin_km=len(terminadas) - len(km),
        desnivel=sum(desnivel) if desnivel else None,
        sin_desnivel=len(terminadas) - len(desnivel),
    )


def _marcas(terminadas: Sequence[Participacion]) -> list[Marca]:
    """Misma prueba y misma distancia publicada, con dos o más tiempos comparables."""
    grupos: dict[tuple[int, float], list[Participacion]] = {}
    for p in terminadas:
        if p.km is not None and p.segundos is not None:
            grupos.setdefault((p.carrera_id, p.km), []).append(p)
    marcas = []
    for (_, km), suyas in grupos.items():
        if len(suyas) < 2:
            continue
        en_orden = sorted(suyas, key=lambda p: p.anio)
        evolucion = [
            (p, None if i == 0 else (p.segundos or 0) - (en_orden[i - 1].segundos or 0))
            for i, p in enumerate(en_orden)
        ]
        # A igual tiempo, la primera vez que lo hizo.
        mejor = min(en_orden, key=lambda p: (p.segundos or 0, p.anio))
        marcas.append(Marca(en_orden[-1].prueba, km, mejor, evolucion))
    return marcas


def historial(db: Session, cuenta_id: int) -> Historial:
    filas = _leer(db, cuenta_id)
    participaciones = [f for f in filas if isinstance(f, Participacion)]
    terminadas = [p for p in participaciones if p.terminada]
    return Historial(
        participaciones=participaciones,
        en_pausa=[f for f in filas if isinstance(f, EnPausa)],
        resumen=_resumen(terminadas),
        marcas=_marcas(terminadas),
    )


def para_diploma(db: Session, cuenta_id: int, vinculo_id: int) -> Participacion:
    """La participación de esta cuenta, si ahora mismo puede tener diploma (FR-032).

    A quien no es su titular se le responde como si no existiera.
    """
    filas = _leer(db, cuenta_id, vinculo_id)
    if not filas:
        raise NoEncontrado(NO_EXISTE)
    fila = filas[0]
    if isinstance(fila, EnPausa):
        raise Conflicto(SIN_PUBLICAR if fila.causa == "sin_publicar" else EN_REVISION)
    if not fila.terminada:
        raise Conflicto(SIN_TERMINAR)
    return fila
