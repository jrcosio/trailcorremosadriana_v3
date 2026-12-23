"""Tracks GPX fabricados, de distancia y desnivel conocidos (feature 021).

Van en línea recta hacia el norte desde un punto inventado: así la distancia se sabe sin medirla con
el mismo código que se prueba. Un grado de latitud, en una esfera de 6.371,0088 km, son 111,195 km.
"""

import math
import random
from collections.abc import Callable, Sequence

KM_POR_GRADO = 2 * math.pi * 6371.0088 / 360
GPX_11 = ' xmlns="http://www.topografix.com/GPX/1/1"'
GPX_10 = ' xmlns="http://www.topografix.com/GPX/1/0"'

Altitud = Callable[[float], float | None]


def llano(_: float) -> float:
    return 500.0


def montes(cuantos: int, altura: float, km: float, base: float = 200) -> Altitud:
    """Dientes de sierra: `cuantos` montes iguales, con su subida y su bajada."""

    def altitud(x: float) -> float:
        fase = (x / km * cuantos) % 1
        return base + altura * (2 * fase if fase < 0.5 else 2 - 2 * fase)

    return altitud


def puntos(
    km: float,
    altitud: Altitud | None = llano,
    *,
    cada_m: float = 10,
    desde_km: float = 0,
    ruido: float = 0,
    nombre: str = "trkpt",
) -> str:
    azar = random.Random(21)  # noqa: S311 (siempre el mismo ruido: no es un secreto)
    pasos = max(1, round(km * 1000 / cada_m))
    trozos = []
    for i in range(pasos + 1):
        x = km * i / pasos
        m = altitud(x) if altitud else None
        ele = "" if m is None else f"<ele>{m + azar.uniform(-ruido, ruido):.2f}</ele>"
        lat = 43 + (desde_km + x) / KM_POR_GRADO
        trozos.append(f'<{nombre} lat="{lat:.8f}" lon="-4.4">{ele}</{nombre}>')
    return "".join(trozos)


def gpx(tramos: Sequence[str] | str, espacio: str = GPX_11, ruta: bool = False) -> bytes:
    """Un tramo o varios; con `ruta`, planificados (`rte`) en vez de grabados."""
    lista = [tramos] if isinstance(tramos, str) else tramos
    if ruta:
        dentro = "".join(f"<rte><name>Inventada</name>{t}</rte>" for t in lista)
    else:
        dentro = "<trk>" + "".join(f"<trkseg>{t}</trkseg>" for t in lista) + "</trk>"
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="prueba"{espacio}>'
        f"{dentro}</gpx>"
    ).encode()


def camino(km: float, altitud: Altitud | None = llano, **kw) -> bytes:
    return gpx(puntos(km, altitud, **kw))
